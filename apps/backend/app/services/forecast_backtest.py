"""Reproducible backtest of the demand forecast (GET /api/forecast/backtest, or the CLI below).

Protocol: train on the delivery days before `today − 6 months`, test on the last 6 months, 10 products (the
10 most ordered, in order lines). Error = WMAPE = Σ |actual − forecast| / Σ actual over all test days of all
10 products. Each fitted method has its own coefficients per product and per horizon.

    cd apps/backend && DATA_DIR=./data uv run python -m app.services.forecast_backtest   # reads DATA_DIR/seed

Also measures what happens on shortage days for rock fish (category "roche"): demand / forecast and
supplier arrivals (day before + day) compared with the other days.

Alerts (`_alerts`): for every active product and every delivery day D of the test period, the level the live
engine would have given THE DAY BEFORE, replayed with only what the ERP held at that moment, then compared with
what happened (shortage = a delivered line prepared below 50 % of the ordered quantity). See `_alerts`.
"""

from __future__ import annotations

import json
from bisect import bisect_left, bisect_right
from collections import Counter
from datetime import date as Date, timedelta
from threading import Lock
from typing import Any, Iterable

from app.services.forecast_model import (
    ARRIVAL_LOW, DAILY_SHARE, MONTH, NORMAL_WINDOW, WEEK, YEAR, assumed_factor, delivery_days, features, fit,
    is_closed, normal_arrivals, receipt_share, prefix_sums, quantile, recent_supply_ratio, risk_level, supply_buffer,
)

Doc = dict[str, Any]

METHODS: list[tuple[str, str, tuple[int, ...] | None]] = [
    # id, label, fitted feature columns (None = no fit: a plain average)
    ("week", "Moyenne de la semaine", None),
    ("dow", "Même jour de semaine", None),
    ("har", "HAR (jour, semaine, mois)", (0, 1, 2)),
    ("har_dow", "HAR + jour de semaine", (0, 1, 2, 3)),
    ("har_dow_season", "HAR + jour de semaine + saison", (0, 1, 2, 3, 4)),
]
HORIZONS = [(1, "lendemain"), (6, "~1 semaine"), (12, "~2 semaines")]
TOP_N = 10
# What the team measured before this module existed (used by the CLI to show the gap).
ANNOUNCED = {
    ("week", 1): 31.5, ("dow", 1): 30.3, ("har", 1): 30.9, ("har_dow", 1): 28.1,
    ("har_dow_season", 1): 27.3, ("har_dow_season", 6): 26.9, ("har_dow_season", 12): 27.1,
    ("week_total_model", 0): 14.8, ("week_total_last_week", 0): 15.9,
}


def _months_back(iso: str, months: int) -> str:
    d = Date.fromisoformat(iso)
    m = d.month - 1 - months
    y, m = d.year + m // 12, m % 12 + 1
    day = min(d.day, [31, 29 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1])
    return Date(y, m, day).isoformat()


def _baseline(method: str, y: list[float], cs: list[float], t: int, target: int) -> float:
    f = features(y, cs, t, target)
    return f[1] if method == "week" else f[3]


class InsufficientHistory(ValueError):
    """No usable held-out observations for the published error measures."""


def run(orders: Iterable[Doc], lots: Iterable[Doc], products: Iterable[Doc], today: str,
        movements: Iterable[Doc] | None = None, purchase_orders: Iterable[Doc] | None = None,
        supplier_events: Iterable[Doc] | None = None) -> Doc:
    """The backtest. The alert evaluation needs the stock movements and purchase orders (None → `alerts` is None)."""
    orders = list(orders)
    lots = list(lots)
    products = {p["id"]: p for p in products}
    first = min((o["deliveryDate"] for o in orders), default=today)
    days = delivery_days(first, today)
    index = {d: i for i, d in enumerate(days)}
    n = len(days)
    origin = n - 1
    test_start = next((i for i, d in enumerate(days) if d > _months_back(today, 6)), 0)
    if test_start < max(h for h, _ in HORIZONS):
        raise InsufficientHistory
    closed = {i for i, d in enumerate(days) if is_closed(d)}

    demand: dict[str, list[float]] = {}
    lines = Counter()
    short_lines = Counter()
    shortage_days: dict[str, set[int]] = {}
    for o in orders:
        if o["status"] == "cancelled":
            continue
        i = index.get(o["deliveryDate"])
        for line in o["lines"]:
            pid = line["productId"]
            lines[pid] += 1
            if i is not None:
                demand.setdefault(pid, [0.0] * n)[i] += line["qty"]
            prepared = line.get("preparedQty")
            if o["status"] in ("delivered", "invoiced") and prepared is not None and line["qty"] > 0 and prepared < 0.5 * line["qty"]:
                short_lines[pid] += 1
                if i is not None:
                    shortage_days.setdefault(pid, set()).add(i)

    top = [pid for pid, _ in lines.most_common(TOP_N)]
    err = {(m, h): 0.0 for m, _, _ in METHODS for h, _ in HORIZONS}
    total = {h: 0.0 for h, _ in HORIZONS}
    inside = count = 0
    wk_model = wk_last = wk_total = 0.0
    for pid in top:
        if pid not in demand:
            continue
        y = demand[pid]
        cs = prefix_sums(y)
        models: dict[tuple[str, int], Any] = {}
        for h in sorted({h for h, _ in HORIZONS} | set(range(1, WEEK + 1))):
            for m, _, cols in METHODS:
                if cols is not None and (h in dict(HORIZONS) or m == "har_dow_season"):
                    models[(m, h)] = fit(y, h, YEAR + MONTH + h, test_start - 1, cols, skip=closed, cs=cs)
        for h, _ in HORIZONS:
            for target in range(test_start, origin + 1):
                if target in closed:
                    continue
                t = target - h
                f = features(y, cs, t, target)
                total[h] += y[target]
                for m, _, cols in METHODS:
                    pred = _baseline(m, y, cs, t, target) if cols is None else models[(m, h)].predict([f[c] for c in cols])
                    err[(m, h)] += abs(y[target] - pred)
                    if m == "har_dow_season" and h == 1:
                        mod = models[(m, h)]
                        count += 1
                        inside += pred + mod.q10 <= y[target] <= pred + mod.q90
        # Total of the next 6 delivery days: sum of the 6 horizon models vs the previous week.
        for t in range(test_start - 1, origin - WEEK + 1):
            actual = sum(y[t + 1: t + WEEK + 1])
            pred = sum(models[("har_dow_season", k)].predict(features(y, cs, t, t + k)) for k in range(1, WEEK + 1))
            wk_total += actual
            wk_model += abs(actual - pred)
            wk_last += abs(actual - (cs[t + 1] - cs[t + 1 - WEEK]))

    if not all(total.values()) or not wk_total:
        raise InsufficientHistory
    results = [{
        "method": m, "label": label,
        "errors": [{"horizon": h, "wmape": round(100 * err[(m, h)] / total[h], 1)} for h, _ in HORIZONS],
    } for m, label, _ in METHODS]
    best = min(((r["method"], e["horizon"], e["wmape"]) for r in results for e in r["errors"]), key=lambda x: x[2])
    return {
        "today": today, "trainEnd": days[test_start - 1], "testStart": days[test_start], "testEnd": days[origin],
        "products": [{"id": pid, "name": products.get(pid, {}).get("name", pid)} for pid in top],
        "horizons": [{"horizon": h, "label": label} for h, label in HORIZONS],
        "methods": results,
        "best": {"method": best[0], "horizon": best[1], "wmape": best[2]},
        "weekTotal": {"model": round(100 * wk_model / wk_total, 1), "lastWeek": round(100 * wk_last / wk_total, 1)},
        "intervalCoverage": round(100 * inside / count, 1) if count else None,
        "shortages": _shortage_analysis(demand, shortage_days, lines, short_lines, lots, products, days, index, closed),
        "alerts": None if movements is None or purchase_orders is None else _alerts(
            orders, lots, products, movements, purchase_orders, supplier_events or [], demand, shortage_days,
            days, index, test_start, origin - 1, closed),
    }


def _shortage_analysis(demand, shortage_days, lines, short_lines, lots, products, days, index, closed) -> list[Doc]:
    """Rock fish: on shortage days, is it the demand (vs a next-day forecast) or the arrivals that differ?"""
    arrivals: dict[str, list[float]] = {}
    n = len(days)
    for lot in lots:
        i = index.get(lot["receivedAt"])
        if i is not None:
            arrivals.setdefault(lot["productId"], [0.0] * n)[i] += lot["qtyReceived"]
    out = []
    for pid, p in products.items():
        if p.get("category") != "roche" or pid not in demand:
            continue
        y = demand[pid]
        cs = prefix_sums(y)
        model = fit(y, 1, YEAR + MONTH + 1, n - 1, skip=closed, cs=cs)
        arr = arrivals.get(pid, [0.0] * n)
        short = shortage_days.get(pid, set())
        stats = {True: [0.0, 0.0, []], False: [0.0, 0.0, []]}  # demand, forecast, arrivals (day before + day)
        for i in range(YEAR + MONTH + 1, n):
            if i in closed:
                continue
            s = stats[i in short]
            s[0] += y[i]
            s[1] += model.predict(features(y, cs, i - 1, i))
            s[2].append(arr[i - 1] + arr[i])
        sd, nd = stats[True], stats[False]
        out.append({
            "productId": pid, "productName": p["name"],
            "shortageDays": len(short), "shortageLinesPct": round(100 * short_lines[pid] / lines[pid], 2) if lines[pid] else 0,
            "demandRatioShortage": round(sd[0] / sd[1], 2) if sd[1] else None,
            "demandRatioNormal": round(nd[0] / nd[1], 2) if nd[1] else None,
            "arrivalsShortage": round(sum(sd[2]) / len(sd[2]), 1) if sd[2] else None,
            "arrivalsNormal": round(sum(nd[2]) / len(nd[2]), 1) if nd[2] else None,
            "arrivalsNormalMedian": round(quantile(nd[2], 0.5), 1) if nd[2] else None,
        })
    out.sort(key=lambda r: -r["shortageLinesPct"])
    return out


# ───────── Alerts replayed the day before ─────────

EVE_CUTOFF = "T04:00"  # the ERP as it stood at 4 am on the eve (truck departure; the seed's snapshot is 3 am)
TRIGGERS = [("collapse", "Arrivages effondrés (livrés presque tous les jours)"), ("supplier", "Rupture déclarée par le fournisseur"),
            ("supply", "Disponible sous la fourchette basse")]
# What each real shortage looked like AFTERWARDS (stock of the eve + what was really received, vs what was ordered).
# Each signal on its own (what the voice agent may say: a KNOWN shortage = stock_out, supplier or collapse_daily).
SIGNALS = [("stock_out", "Stock livrable à zéro le soir même"),
           ("supplier", "Rupture annoncée par le fournisseur"),
           ("collapse_daily", "Arrivages effondrés, produits livrés presque tous les jours"),
           ("collapse_all", "Arrivages effondrés, tous les produits (ancienne règle)"),
           ("forecast", "Prévision seule : disponible sous la fourchette basse"),
           ("known", "Rupture connue : stock à zéro, fournisseur ou arrivages effondrés")]
CAUSES = [("enough", "Stock suffisant au total : manque sur une ligne (qualité, préparation)"),
          ("partial", "Livraison fournisseur incomplète (découverte à la réception)"),
          ("other", "Achat trop juste pour la demande")]


def _alerts(orders, lots, products, movements, purchase_orders, supplier_events, demand, shortage_days,
            days, index, first_test, last_test, closed, detail: list[Doc] | None = None) -> Doc:
    """Level of each active product on each test delivery day D, as `forecast._project` would have computed it on
    the eve t = D − 1 (previous delivery day), from what the ERP held at 4 am on t:
      demand  next-day model fitted on the training period; « already ordered » = orders for D created by then
      stock   lots received up to t, in date on D, at their quantity after every movement dated before D
              (D's receipts and sales happen in D's night, so they are not known)
      supply  stock + the purchase orders for D already sent (ordered quantity, not what was received) · when the
              product's suppliers have no order known for D yet, the engine's assumption (the buyer covers the
              forecast, scaled down if the last week's arrivals were low)
      alert   supplier « shortage » events dated in the 7 days before, not yet resolved at that time
    The level itself is `forecast_model.risk_level`, the live engine's rule. D = today is left out (not delivered).
    `detail` (optional) collects one row per product and day (parity checks)."""
    if last_test < first_test:
        return {"productDays": 0, "shortages": 0, "weeks": 0, "levels": [], "triggers": [], "signals": [], "causes": [],
                "products": []}
    n = len(days)
    cutoff = [d + EVE_CUTOFF for d in days]
    lo_eve = max(0, first_test - 1)

    # Orders for D known at the eve (created before 4 am on t).
    ordered: dict[str, dict[int, float]] = {}
    for o in orders:
        if o["status"] == "cancelled":
            continue
        i = index.get(o["deliveryDate"])
        if i is None or not (first_test <= i <= last_test) or o.get("createdAt", "") >= cutoff[i - 1]:
            continue
        for line in o["lines"]:
            per = ordered.setdefault(line["productId"], {})
            per[i] = per.get(i, 0.0) + line["qty"]

    # Real arrivals per delivery day; suppliers seen per product (receipt indexes, for the 3-month window).
    arrivals: dict[str, list[float]] = {}
    seen: dict[str, dict[str, list[int]]] = {}
    for lot in lots:
        i = index.get(lot["receivedAt"])
        if i is None:
            continue
        pid = lot["productId"]
        arrivals.setdefault(pid, [0.0] * n)[i] += lot["qtyReceived"]
        if lot.get("supplierId"):
            seen.setdefault(pid, {}).setdefault(lot["supplierId"], []).append(i)
    for per in seen.values():
        for v in per.values():
            v.sort()

    # Stock on the eve, in date on D: each lot's quantity after the movements dated before D.
    by_lot: dict[str, list[tuple[str, float]]] = {}
    for m in movements:
        if m.get("reason") != "receipt" and m.get("lotId"):
            by_lot.setdefault(m["lotId"], []).append((m["at"][:10], m["qty"]))
    stock: dict[str, list[float]] = {}
    for lot in lots:
        if lot["expiresAt"] < days[first_test] or lot["receivedAt"] > days[last_test - 1 if last_test > 0 else 0]:
            continue
        moves = sorted(by_lot.get(lot["id"], ()))
        t = max(lo_eve, bisect_left(days, lot["receivedAt"]))
        left, k = lot["qtyReceived"], 0
        row = stock.setdefault(lot["productId"], [0.0] * n)
        while t < last_test and days[t + 1] <= lot["expiresAt"]:
            nxt = days[t + 1]
            while k < len(moves) and moves[k][0] < nxt:
                left += moves[k][1]
                k += 1
            if left > 1e-9:
                row[t + 1] += left
            elif k >= len(moves):
                break
            t += 1

    # Purchase orders known at the eve: per supplier, the latest expected date; per product, what is due on D.
    by_supplier: dict[str, list[tuple[str, str]]] = {}
    incoming: dict[str, dict[int, float]] = {}
    po_all: dict[str, dict[int, float]] = {}  # every purchase order for D, known or not (shortage causes only)
    for po in purchase_orders:
        if po["status"] in ("draft", "cancelled"):
            continue
        created = po.get("createdAt", "")
        by_supplier.setdefault(po["supplierId"], []).append((created, po["expectedDate"]))
        i = index.get(po["expectedDate"])
        if i is None or not (first_test <= i <= last_test):
            continue
        for line in po["lines"]:
            per = po_all.setdefault(line["productId"], {})
            per[i] = per.get(i, 0.0) + line["qty"]
            if created < cutoff[i - 1]:
                per = incoming.setdefault(line["productId"], {})
                per[i] = per.get(i, 0.0) + line["qty"]
    known_at: dict[str, tuple[list[str], list[str]]] = {}
    for s, rows in by_supplier.items():
        rows.sort()
        running, best = [], ""
        for _, exp in rows:
            best = max(best, exp)
            running.append(best)
        known_at[s] = ([c for c, _ in rows], running)

    def known_until(pid: str, t: int) -> str:
        sups = {s for s, idx in seen.get(pid, {}).items()
                if bisect_right(idx, t) > bisect_left(idx, t - NORMAL_WINDOW + 1)}
        if products[pid].get("mainSupplierId"):
            sups.add(products[pid]["mainSupplierId"])
        out = ""
        for s in sups:
            if s in known_at:
                created, running = known_at[s]
                j = bisect_left(created, cutoff[t])
                if j:
                    out = max(out, running[j - 1])
        return out or days[t]

    shortage_events: dict[str, list[Doc]] = {}
    for e in supplier_events:
        if e.get("type") == "shortage":
            for pid in e.get("productIds") or []:
                shortage_events.setdefault(pid, []).append(e)

    def supplier_alert(pid: str, t: int) -> bool:
        since = (Date.fromisoformat(days[t]) - timedelta(days=7)).isoformat()
        for e in shortage_events.get(pid, ()):
            if since <= e["at"][:10] and e["at"] < cutoff[t]:
                resolved = e.get("resolvedAt")  # resolved later than the eve = still open at that time
                if not resolved or resolved >= cutoff[t]:
                    return True
        return False

    levels = {lv: [0, 0] for lv in ("high", "medium", "low")}  # level → [days, followed by a shortage]
    triggers = {k: [0, 0] for k, _ in TRIGGERS}
    causes = {k: [0, 0] for k, _ in CAUSES}  # cause → [shortages, announced (high or medium)]
    # signal → [product × days where it fires, followed by a shortage, the same on days the product was ordered]
    signals = {k: [0, 0, 0, 0] for k, _ in SIGNALS}
    ordered_days = 0
    per_product: dict[str, Doc] = {}
    total_days = total_short = 0
    test_days = [i for i in range(first_test, last_test + 1) if i not in closed]
    for pid, p in products.items():
        if not p.get("active", True) or pid not in demand:
            continue
        y = demand[pid]
        cs = prefix_sums(y)
        model = fit(y, 1, YEAR + MONTH + 1, first_test - 1, skip=closed, cs=cs)
        arr = arrivals.get(pid, [0.0] * n)
        stk = stock.get(pid, [0.0] * n)
        inc = incoming.get(pid, {})
        ordered_all = po_all.get(pid, {})
        ords = ordered.get(pid, {})
        short = shortage_days.get(pid, set())
        stats = {"high": [0, 0], "medium": [0, 0], "low": [0, 0]}
        for D in test_days:
            t = D - 1
            raw = model.predict(features(y, cs, t, D))
            already = ords.get(D, 0.0)
            dem = max(raw, already)
            low = max(already, raw + model.q10, 0.0)
            high = max(already, raw + model.q90, dem)
            window = range(max(0, t - NORMAL_WINDOW + 1), t + 1)
            daily = [arr[k] for k in window if k not in closed]
            mean_daily, median_pair = normal_arrivals(daily)
            every_day = receipt_share(daily) >= DAILY_SHARE
            mean_demand = sum(y[k] for k in window) / len(window)
            buffer = supply_buffer(mean_daily, mean_demand)
            alert = supplier_alert(pid, t)
            assumed = days[D] > known_until(pid, t)
            factor = 1.0
            if assumed:
                week = range(max(0, t - 5), t + 1)
                ratio = recent_supply_ratio(sum(arr[k] for k in week), buffer * sum(y[k] for k in week), alert)
                factor = assumed_factor(ratio, 1)
                arrival = factor * max(0.0, buffer * dem - stk[D])
            else:
                arrival = inc.get(D, 0.0)
            supply = stk[D] + arrival
            collapse_all = not assumed and median_pair > 0 and (arr[t] + arrival) / median_pair < ARRIVAL_LOW
            collapse = collapse_all and every_day  # the engine's rule: only products delivered almost every day
            level = risk_level(supply=supply, demand=dem, low=low, high=high, collapse=collapse, alert=alert,
                               assumed=assumed, factor=factor, has_history=cs[t + 1] > 0 or already > 0)
            hit = D in short
            stock_out = stk[D] - already <= 1e-9  # nothing left tonight for a new order (stock in date on D)
            fired = {"stock_out": stock_out, "supplier": alert, "collapse_daily": collapse, "collapse_all": collapse_all,
                     "forecast": supply < low, "known": stock_out or alert or collapse}
            ordered_day = y[D] > 0  # a client asked for it: the only days the voice agent could say something
            ordered_days += ordered_day
            for key, on in fired.items():
                if on:
                    signals[key][0] += 1
                    signals[key][1] += hit
                    signals[key][2] += ordered_day
                    signals[key][3] += hit and ordered_day
            if detail is not None:
                detail.append({"productId": pid, "date": days[D], "level": level, "supply": supply, "stock": stk[D],
                               "arrival": arrival, "assumed": assumed, "collapse": collapse, "alert": alert,
                               "forecast": dem, "low": low, "high": high, "shortage": hit, "already": already,
                               "incoming": inc.get(D, 0.0), "collapseAll": collapse_all, "ordered": y[D] > 0})
            stats[level][0] += 1
            stats[level][1] += hit
            if hit:
                if stk[D] + arr[D] >= y[D]:
                    cause = "enough"
                elif arr[D] < 0.9 * ordered_all.get(D, 0.0):
                    cause = "partial"
                else:
                    cause = "other"
                causes[cause][0] += 1
                causes[cause][1] += level != "low"
            if level == "high":
                for key, on in (("collapse", collapse), ("supplier", alert), ("supply", supply < low)):
                    if on:
                        triggers[key][0] += 1
                        triggers[key][1] += hit
        n_short = sum(s[1] for s in stats.values())
        for lv in levels:
            levels[lv][0] += stats[lv][0]
            levels[lv][1] += stats[lv][1]
        total_days += len(test_days)
        total_short += n_short
        if n_short or stats["high"][0]:
            per_product[pid] = {
                "productId": pid, "productName": p["name"], "category": p.get("category", ""), "shortages": n_short,
                "high": stats["high"][0], "highHits": stats["high"][1],
                "medium": stats["medium"][0], "mediumHits": stats["medium"][1],
            }

    weeks = len(test_days) / WEEK
    hi, med = levels["high"], levels["medium"]
    pct = lambda a, b: round(100 * a / b, 1) if b else None  # noqa: E731
    return {
        "from": days[first_test], "to": days[last_test], "productDays": total_days, "shortages": total_short,
        "weeks": round(weeks, 1), "baseRate": pct(total_short, total_days),
        "levels": [{"level": lv, "days": c[0], "hits": c[1]} for lv, c in levels.items()],
        "precisionHigh": pct(hi[1], hi[0]),
        "precisionMedium": pct(med[1], med[0]),
        "recall": pct(hi[1] + med[1], total_short),
        "recallHigh": pct(hi[1], total_short),
        "falseHighPerWeek": round((hi[0] - hi[1]) / weeks, 1) if weeks else None,
        "falseMediumPerWeek": round((med[0] - med[1]) / weeks, 1) if weeks else None,
        "triggers": [{"trigger": k, "label": label, "alerts": triggers[k][0], "hits": triggers[k][1]} for k, label in TRIGGERS],
        "signals": [{"signal": k, "label": label, "alerts": signals[k][0], "hits": signals[k][1],
                     "precision": pct(signals[k][1], signals[k][0]), "recall": pct(signals[k][1], total_short),
                     "falsePerWeek": round((signals[k][0] - signals[k][1]) / weeks, 1) if weeks else None,
                     "alertsOrdered": signals[k][2], "precisionOrdered": pct(signals[k][3], signals[k][2]),
                     "falsePerWeekOrdered": round((signals[k][2] - signals[k][3]) / weeks, 1) if weeks else None}
                    for k, label in SIGNALS],
        "orderedDays": ordered_days, "baseRateOrdered": pct(total_short, ordered_days),
        "causes": [{"cause": k, "label": label, "shortages": causes[k][0], "announced": causes[k][1]} for k, label in CAUSES],
        "products": sorted(per_product.values(), key=lambda r: (-r["shortages"], -r["high"], r["productName"])),
    }


# ───────── Cached for the API ─────────

_cache: dict[str, Any] = {}
_lock = Lock()


def backtest() -> Doc:
    """GET /api/forecast/backtest (computed once per data load: boot or reset)."""
    from app import crud
    from app.core.activity import today

    rows, day = crud.orders.rows, today()
    with _lock:
        if _cache.get("rows") is not rows or _cache.get("day") != day:  # reloaded (boot, reset) or another day
            _cache["value"] = run(rows.values(), crud.lots.rows.values(), crud.products.rows.values(), day,
                                  crud.stock_movements.rows.values(), crud.purchase_orders.rows.values(),
                                  crud.supplier_events.rows.values())
            _cache.update(rows=rows, day=day)
        return _cache["value"]


# ───────── CLI ─────────


def main() -> None:
    import time

    from app.core.config import SEED_DIR

    def read(name: str) -> Any:
        return json.loads((SEED_DIR / f"{name}.json").read_text("utf-8"))

    started = time.perf_counter()
    r = run(read("orders"), read("lots"), read("products"), read("meta")["today"],
            read("stockMovements"), read("purchaseOrders"), read("supplierEvents"))
    print(f"Backtest — entraînement jusqu'au {r['trainEnd']}, test du {r['testStart']} au {r['testEnd']}")
    print("Produits :", ", ".join(p["name"] for p in r["products"]))
    print(f"\n{'Méthode':<34}" + "".join(f"{label:>14}" for _, label in HORIZONS))
    for m in r["methods"]:
        cells = []
        for e in m["errors"]:
            ref = ANNOUNCED.get((m["method"], e["horizon"]))
            cells.append(f"{e['wmape']:5.1f} %" + (f" ({ref:4.1f})" if ref else "       "))
        print(f"{m['label']:<34}" + "".join(f"{c:>14}" for c in cells))
    wt = r["weekTotal"]
    print(f"\nTotal des 6 prochains jours : modèle {wt['model']} % (annoncé 14,8) · semaine précédente {wt['lastWeek']} % (annoncé 15,9)")
    print(f"Part des jours dans la bande 10–90 % (lendemain) : {r['intervalCoverage']} %")
    print("\nRuptures, poissons de roche (demande/prévision ; arrivages veille + jour) :")
    for s in r["shortages"]:
        print(f"  {s['productName']:<42} {s['shortageDays']:>3} j · {s['shortageLinesPct']:>4} % des lignes · "
              f"demande/prév. {s['demandRatioShortage']} (normal {s['demandRatioNormal']}) · "
              f"arrivages {s['arrivalsShortage']} contre {s['arrivalsNormal']}")
    a = r["alerts"]
    if a:
        lv = {x["level"]: x for x in a["levels"]}
        print(f"\nAlertes rejouées la veille, du {a['from']} au {a['to']} ({a['productDays']} produits × jours, "
              f"{a['weeks']} semaines, {a['shortages']} ruptures, soit {a['baseRate']} % des produits × jours) :")
        for key, label in (("high", "élevé"), ("medium", "moyen"), ("low", "faible")):
            print(f"  niveau {label:<7} {lv[key]['days']:>6} produits × jours, dont {lv[key]['hits']:>4} suivis d'une rupture")
        print(f"  Précision des alertes « élevé » : {a['precisionHigh']} %  (« moyen » : {a['precisionMedium']} %)")
        print(f"  Ruptures annoncées (élevé ou moyen) : {a['recall']} %  (élevé seul : {a['recallHigh']} %)")
        print(f"  Fausses alertes par semaine : {a['falseHighPerWeek']} « élevé », {a['falseMediumPerWeek']} « moyen »")
        print("  Déclencheurs des alertes « élevé » (une alerte peut en avoir plusieurs) :")
        for x in a["triggers"]:
            print(f"    {x['label']:<38} {x['alerts']:>5} alertes, {x['hits']:>4} suivies d'une rupture")
        print("  Chaque signal seul (précision · rappel · fausses alertes par semaine) :")
        for x in a["signals"]:
            print(f"    {x['label']:<66} {x['alerts']:>5} alertes · {x['precision']!s:>5} % · {x['recall']!s:>5} % · "
                  f"{x['falsePerWeek']:>5} · produit commandé : {x['alertsOrdered']:>4} alertes, {x['precisionOrdered']} %, "
                  f"{x['falsePerWeekOrdered']} / sem.")
        print(f"  (produit commandé : {a['orderedDays']} produits × jours, taux de rupture {a['baseRateOrdered']} %)")
        print("  Ce qu'étaient les vraies ruptures, vu après coup (annoncées = élevé ou moyen) :")
        for x in a["causes"]:
            print(f"    {x['label']:<70} {x['shortages']:>3}, dont {x['announced']} annoncées")
        print("  Par produit (ruptures · élevé dont justes · moyen dont justes) :")
        for x in a["products"][:15]:
            print(f"    {x['productName']:<42} {x['shortages']:>3} · {x['high']:>4} / {x['highHits']:<3} · {x['medium']:>4} / {x['mediumHits']}")
    print(f"\n({time.perf_counter() - started:.1f} s ; entre parenthèses : chiffres annoncés)")


if __name__ == "__main__":
    main()
