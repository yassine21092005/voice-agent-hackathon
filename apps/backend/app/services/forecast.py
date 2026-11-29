"""Demand forecast and shortage risk (GET /api/forecast/...).

The model (no dependency, pure Python):
    demand(T) ≈ a·day + b·week + c·month + d·dow + e·season           (one fit per product and per horizon h)
      day    = demand of the last known delivery day (the origin t = T − h)
      week   = mean of the last 6 delivery days           (Mon–Sat: 6 delivery days = one week)
      month  = mean of the last 26 delivery days
      dow    = mean of the last 4 occurrences of T's weekday known at t
      season = month × (last year around T) / (last year's month level at t)   (one year = 312 delivery days)
That is a HAR model ("heterogeneous autoregressive": one short, one medium and one long memory) plus a
weekday term and a seasonal term. Coefficients are least squares (normal equations, a 5×5 system solved by
Gaussian elimination). The uncertainty band is the 10 % / 90 % quantiles of the product's own past errors.

Shortage risk for a delivery day D (FEFO projection, see `_project`):
    supply(D) = lots still in date on D after today's reservations and the forecast demand of the days before D
                + supplier deliveries expected up to D (purchase orders sent; past the suppliers' known orders,
                  the product's normal arrivals, lowered while recent arrivals are low)
    demand(D) = max(forecast, quantity already ordered for D)
    level     = high if supply < the band's low end (10 %), or arrivals collapse (day before + day under half
                their 3-month median), or the supplier declared a shortage this week · medium if supply < the
                band's high end (90 %) · low otherwise. Days whose supply is ASSUMED (no supplier order known yet:
                the buyer is assumed to cover the forecast) say so (`supplyAssumed`) and stay low unless the supply
                is disrupted. Draft supplier orders never count; they are returned (`pendingOrders`, `pendingQty`).
In the data, rock-fish shortage days come with a normal demand and LOWER arrivals (−35 to −66 %): a co-occurrence,
not a proven cause (no weather data). Replayed the day before, the alerts do not predict shortages (backtest).

Caches: the daily series are rebuilt after any write (`per_data_version`); fitted coefficients are kept until
the data is reloaded (boot, `make reset`), since a few new orders don't move a 3-year fit.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date as Date, timedelta
from threading import Lock
from typing import Any

from app import crud
from app.core.activity import today
from app.core.db import Doc, per_data_version
from app.core.errors import bad_request
from app.core.utils import fr_day, fr_num
from app.services.forecast_model import (
    ARRIVAL_LOW, DAILY_SHARE, FEATURES, MAX_HORIZON, MONTH, NORMAL_WINDOW, YEAR, Model, assumed_factor, delivery_days,
    features, fit, is_closed, is_delivery_day, next_delivery_day, normal_arrivals, prefix_sums, receipt_share,
    recent_supply_ratio, risk_level, supply_buffer,
)
from app.services.stock import _movements, fefo_lots

LEVELS = ("low", "medium", "high")
LEVEL_FR = {"low": "faible", "medium": "moyen", "high": "élevé"}
UNIT_FR = {"kg": "kg", "piece": "pièces", "box": "colis", "dozen": "douzaines", "liter": "litres"}
RESERVING = {"confirmed", "prepared"}


# ───────── History: daily series from the ERP (rebuilt after any write) ─────────


@dataclass
class History:
    today: str
    days: list[str]  # delivery days from the first order to today + MAX_HORIZON (inclusive)
    index: dict[str, int]
    origin: int  # index of the last delivery day ≤ today (last known demand)
    demand: dict[str, list[float]]  # productId → qty ordered per delivery day up to the origin
    ordered: dict[str, dict[str, float]]  # productId → date → qty already ordered (dates after the origin)
    reserved_now: dict[str, float]  # qty reserved by orders to deliver up to today (still in stock)
    arrivals: dict[str, dict[str, float]]  # productId → date → qty received (lots)
    shortage_days: dict[str, set[str]]  # productId → days with a line prepared < 50 % of ordered
    incoming: dict[str, list[Doc]]  # productId → open supplier deliveries [{date, qty, number, draft}]
    known_until: dict[str, str]  # supplierId → last expected date of a sent/received purchase order
    product_suppliers: dict[str, set[str]]  # productId → suppliers that delivered it
    closed: set[int] = field(default_factory=set)
    cs: dict[str, list[float]] = field(default_factory=dict)


@per_data_version
def history() -> History:
    t = today()
    orders = crud.orders.rows.values()
    first = min((o["deliveryDate"] for o in orders), default=t)
    first = min(first, t)
    last_day = Date.fromisoformat(t) + timedelta(days=MAX_HORIZON * 7 // 6 + 7)
    days = delivery_days(first, last_day.isoformat())
    index = {d: i for i, d in enumerate(days)}
    origin = max(i for i, d in enumerate(days) if d <= t) if days and days[0] <= t else 0
    n = origin + 1
    demand: dict[str, list[float]] = {}
    ordered: dict[str, dict[str, float]] = {}
    reserved_now: dict[str, float] = {}
    shortage: dict[str, set[str]] = {}
    for o in orders:
        if o["status"] == "cancelled":
            continue
        d = o["deliveryDate"]
        i = index.get(d)
        past = d <= t
        for line in o["lines"]:
            pid = line["productId"]
            if past and i is not None:
                demand.setdefault(pid, [0.0] * n)[i] += line["qty"]
            elif not past:
                ordered.setdefault(pid, {})
                ordered[pid][d] = ordered[pid].get(d, 0.0) + line["qty"]
            if past and o["status"] in RESERVING:
                prepared = line.get("preparedQty")
                reserved_now[pid] = reserved_now.get(pid, 0.0) + (prepared if prepared is not None else line["qty"])
            if o["status"] in ("delivered", "invoiced"):
                prepared = line.get("preparedQty")
                if prepared is not None and line["qty"] > 0 and prepared < 0.5 * line["qty"]:
                    shortage.setdefault(pid, set()).add(d)
    arrivals: dict[str, dict[str, float]] = {}
    product_suppliers: dict[str, set[str]] = {}
    horizon_start = days[max(0, origin - NORMAL_WINDOW)] if days else t
    for lot in crud.lots.rows.values():
        a = arrivals.setdefault(lot["productId"], {})
        a[lot["receivedAt"]] = a.get(lot["receivedAt"], 0.0) + lot["qtyReceived"]
        if lot.get("supplierId") and lot["receivedAt"] >= horizon_start:
            product_suppliers.setdefault(lot["productId"], set()).add(lot["supplierId"])
    incoming: dict[str, list[Doc]] = {}
    known_until: dict[str, str] = {}
    for po in crud.purchase_orders.rows.values():
        status = po["status"]
        if status == "cancelled":
            continue
        if status != "draft":
            known_until[po["supplierId"]] = max(known_until.get(po["supplierId"], ""), po["expectedDate"])
        if status not in ("draft", "sent", "partially_received"):
            continue
        for line in po["lines"]:
            left = line["qty"] - line.get("receivedQty", 0)
            if left > 0:
                product_suppliers.setdefault(line["productId"], set()).add(po["supplierId"])
                incoming.setdefault(line["productId"], []).append(
                    {"date": po["expectedDate"], "qty": left, "number": po["number"], "draft": status == "draft"})
    for p in crud.products.rows.values():
        if p.get("mainSupplierId"):
            product_suppliers.setdefault(p["id"], set()).add(p["mainSupplierId"])
    closed = {i for i, d in enumerate(days) if is_closed(d)}
    return History(t, days, index, origin, demand, ordered, reserved_now, arrivals, shortage, incoming,
                   known_until, product_suppliers, closed)


def _series(h: History, pid: str) -> tuple[list[float], list[float]]:
    y = h.demand.get(pid) or [0.0] * (h.origin + 1)
    if pid not in h.cs:
        h.cs[pid] = prefix_sums(y)
    return y, h.cs[pid]


# ───────── Fitted models, kept until the data is reloaded ─────────

_models: dict[tuple[str, int], Model] = {}
_models_key: list[Any] = [None, None]
_lock = Lock()


def model(pid: str, horizon: int) -> Model:
    """The fitted model of a product for a horizon (fit on demand, cached until boot / reset)."""
    rows, day = crud.orders.rows, today()
    with _lock:
        if _models_key[0] is not rows or _models_key[1] != day:  # reloaded (boot, reset) or another day
            _models.clear()
            _models_key[:] = [rows, day]
        m = _models.get((pid, horizon))
    if m is None:
        h = history()
        y, cs = _series(h, pid)
        m = fit(y, horizon, YEAR + MONTH + horizon, h.origin, skip=h.closed, cs=cs)
        with _lock:
            _models[(pid, horizon)] = m
    return m


def warm_up_in_background() -> None:
    """Fit the models and compute the backtest in a thread (≈ 3 s), so the first call is fast."""
    import logging
    import threading

    def run() -> None:
        try:
            from app.services.forecast_backtest import backtest

            shortage_outlook(horizon=MAX_HORIZON)
            backtest()
        except Exception:  # a write raced with the warm-up: the first real call will fit instead
            logging.getLogger("api").warning("forecast warm-up skipped", exc_info=True)

    threading.Thread(target=run, name="forecast-warm-up", daemon=True).start()


# ───────── Forecast ─────────


def _require_product(pid: str) -> Doc:
    return crud.products.require(pid)


def _check_date(h: History, d: str) -> int:
    if d < h.today:
        raise bad_request("date_in_past", f"La date {d} est passée (aujourd'hui : {h.today})")
    if not is_delivery_day(d):
        raise bad_request("no_delivery", f"Pas de livraison le dimanche ({d})")
    i = h.index.get(d)
    if i is None or i - h.origin > MAX_HORIZON:
        raise bad_request("too_far", f"Prévision possible jusqu'à {MAX_HORIZON} jours de livraison ({d} trop loin)")
    return i


def _day_forecast(h: History, pid: str, i: int) -> Doc:
    """Forecast of one delivery day (index i > origin): model value, band, quantity already ordered."""
    d = h.days[i]
    ordered = round(h.ordered.get(pid, {}).get(d, 0.0), 2)
    if i in h.closed:
        return {"date": d, "horizon": i - h.origin, "forecast": 0.0, "low": 0.0, "high": 0.0, "ordered": ordered, "closed": True}
    if i <= h.origin:  # today: the orders are known
        y, _ = _series(h, pid)
        v = round(y[i], 2)
        return {"date": d, "horizon": 0, "forecast": v, "low": v, "high": v, "ordered": v}
    hz = i - h.origin
    m = model(pid, hz)
    y, cs = _series(h, pid)
    raw = m.predict(features(y, cs, h.origin, i))
    demand = max(raw, ordered)
    low = max(ordered, raw + m.q10, 0.0)
    high = max(ordered, raw + m.q90, demand)
    return {"date": d, "horizon": hz, "forecast": round(demand, 2), "model": round(raw, 2), "low": round(low, 2),
            "high": round(high, 2), "ordered": ordered}


def forecast_demand(product_id: str, date: str | None = None, horizon: int = 1) -> list[Doc]:
    """Forecast of `horizon` delivery days starting at `date` (default: next delivery day)."""
    _require_product(product_id)
    h = history()
    start = _check_date(h, date or next_delivery_day(h.today))
    end = min(start + max(1, horizon) - 1, h.origin + MAX_HORIZON)
    return [_day_forecast(h, product_id, i) for i in range(start, end + 1)]


# ───────── Shortage risk: FEFO projection of stock, arrivals, demand ─────────


def _normal_arrivals(h: History, pid: str) -> tuple[float, float, bool]:
    """(mean daily arrivals, median of the 2-day arrivals (day before + day), delivered almost every day) over the
    last 3 months."""
    a = h.arrivals.get(pid, {})
    window = h.days[max(0, h.origin - NORMAL_WINDOW + 1): h.origin + 1]
    daily = [a.get(d, 0.0) for d in window if not is_closed(d)]
    return (*normal_arrivals(daily), receipt_share(daily) >= DAILY_SHARE)


def _known_until(h: History, pid: str) -> str:
    """Last date for which this product's suppliers' orders are known (later arrivals are estimated)."""
    dates = [h.known_until[s] for s in h.product_suppliers.get(pid, ()) if s in h.known_until]
    return max(dates) if dates else h.today


def _supplier_alert(pid: str, h: History) -> Doc | None:
    """Most recent supplier "shortage" event for the product in the last 7 days, still open."""
    since = (Date.fromisoformat(h.today) - timedelta(days=7)).isoformat()
    best = None
    for e in crud.supplier_events.rows.values():
        if e.get("type") != "shortage" or e["at"][:10] < since or e.get("status") == "resolved" or e.get("resolvedAt"):
            continue
        if pid in (e.get("productIds") or []) and (best is None or e["at"] > best["at"]):
            best = e
    return best


def _qty(n: float, unit: str) -> str:
    v = round(n) if n >= 10 else round(n, 1)
    return f"{fr_num(v)} {UNIT_FR.get(unit, unit)}"


def _project(pid: str, end: int) -> list[Doc]:
    """Day-by-day FEFO projection from tomorrow to the index `end`: one risk row per delivery day."""
    h = history()
    product = crud.products.require(pid)
    unit = product["unit"]
    shelf = int(product.get("shelfLifeDays") or 3)
    # Stock left after today's reservations, oldest expiry first: [[expiresAt, qty], …].
    lots = [[l["expiresAt"], l["qtyRemaining"]] for l in fefo_lots(pid)]
    _consume(lots, h.reserved_now.get(pid, 0.0))
    arrivals = h.arrivals.get(pid, {})
    mean_daily, median_pair, every_day = _normal_arrivals(h, pid)
    known_until = _known_until(h, pid)
    incoming = h.incoming.get(pid, [])
    tomorrow = h.origin + 1
    y, _ = _series(h, pid)
    recent_demand = y[max(0, h.origin - NORMAL_WINDOW + 1): h.origin + 1]
    mean_demand = sum(recent_demand) / len(recent_demand) if recent_demand else 0.0
    # Usual over-buying (arrivals / demand): the buyer covers the forecast with this margin.
    buffer = supply_buffer(mean_daily, mean_demand)
    # Recent supply: arrivals of the last 6 delivery days vs what they usually are for that demand.
    # Below 70 % the supply is disrupted (weather, quota…): the estimated arrivals are lowered while it lasts.
    last_week = range(max(0, h.origin - 5), h.origin + 1)
    recent = sum(arrivals.get(h.days[k], 0.0) for k in last_week)
    needed = buffer * sum(y[k] for k in last_week)
    alert = _supplier_alert(pid, h)
    ratio_recent = recent_supply_ratio(recent, needed, alert is not None)
    has_history = any(y) or bool(h.ordered.get(pid))
    drafts = [x for x in incoming if x["draft"]]
    rows: list[Doc] = []
    prev_arrival = arrivals.get(h.days[h.origin], 0.0)  # today's receipts
    k_beyond = 0
    for i in range(tomorrow, end + 1):
        d = h.days[i]
        f = _day_forecast(h, pid, i)
        pending_qty = round(sum(x["qty"] for x in drafts if x["date"] <= d), 2)  # drafts: shown, never counted
        if f.get("closed"):
            rows.append({**f, "supply": round(_stock(lots, d), 2), "arrivals": 0.0, "supplyAssumed": False,
                         "coverage": 0.0, "level": "low", "signals": [], "reason": f"Pas de livraison {fr_day(d)}."})
            continue
        demand, low, high = f["forecast"], f["low"], f["high"]
        # Arrivals expected on d: the supplier orders already sent; past them, ASSUMPTION: the buyer covers the
        # forecast as usual, scaled down while recent arrivals are low (the gap closes by half each day).
        assumed = d > known_until
        factor = 1.0
        if assumed:
            k_beyond += 1
            factor = assumed_factor(ratio_recent, k_beyond)
            arrival = factor * max(0.0, buffer * demand - _stock(lots, d))
        else:
            arrival = sum(x["qty"] for x in incoming
                          if not x["draft"] and (x["date"] == d or (i == tomorrow and x["date"] < d)))
        # Nothing left tonight for a new order: stock in date on d (after today's reservations) − already ordered for d.
        stock_out = i == tomorrow and _stock(lots, d) - f["ordered"] <= 1e-9
        if arrival > 0:
            lots.append([(Date.fromisoformat(d) + timedelta(days=shelf)).isoformat(), arrival])
            lots.sort(key=lambda x: x[0])
        supply = _stock(lots, d)
        coverage = supply - demand
        pair = prev_arrival + arrival
        arrival_ratio = pair / median_pair if median_pair > 0 else None
        # Arrivals collapse: REAL arrivals (day before + day) under half their 3-month median, only for products
        # delivered almost every day (DAILY_SHARE: elsewhere a day without arrivals is the normal rhythm). On assumed
        # days there is nothing to measure: a disrupted supply only scales the assumed arrivals down (factor < 1).
        collapse = every_day and not assumed and arrival_ratio is not None and arrival_ratio < ARRIVAL_LOW
        level = risk_level(supply=supply, demand=demand, low=low, high=high, collapse=collapse, alert=alert is not None,
                           assumed=assumed, factor=factor, has_history=has_history)
        row = {
            **f, "supply": round(supply, 2), "arrivals": round(arrival, 2), "supplyAssumed": assumed,
            "coverage": round(coverage, 2), "coverageDays": round(supply / demand, 1) if demand > 0 else None,
            "arrivalsTwoDays": round(pair, 2), "arrivalsNormal": round(median_pair, 2),
            "arrivalRatio": round(arrival_ratio, 2) if arrival_ratio is not None else None,
            "level": level, "hasHistory": has_history,
            # KNOWN shortages (facts, not the forecast): the only ones the voice agent tells a client about.
            "signals": [s for s, on in (("stock_out", stock_out), ("supplier", alert is not None), ("collapse", collapse)) if on],
        }
        if pending_qty:
            row["pendingQty"] = pending_qty
        row["reason"] = _reason(row, unit, alert, collapse, disrupted=assumed and factor < 1)
        rows.append(row)
        prev_arrival = arrival
        _consume(lots, demand, d)
    return rows


def _stock(lots: list[list], d: str) -> float:
    return sum(q for exp, q in lots if exp >= d and q > 0)


def _consume(lots: list[list], qty: float, on: str | None = None) -> None:
    """Take qty out FEFO (skipping lots already expired on `on`); expired lots are dropped."""
    if on:
        lots[:] = [x for x in lots if x[0] >= on]
    for x in lots:
        if qty <= 0:
            break
        take = min(x[1], qty)
        x[1] -= take
        qty -= take
    lots[:] = [x for x in lots if x[1] > 1e-9]


def _reason(r: Doc, unit: str, alert: Doc | None, collapse: bool, disrupted: bool = False) -> str:
    """One French sentence explaining the level (read aloud by the voice agent: keep it short)."""
    day = fr_day(r["date"])
    if not r["hasHistory"] and r["forecast"] == 0:
        return "Pas d'historique de vente : pas de prévision possible."
    # Vocabulary (same in the web page): « disponible » = stock + confirmed arrivals (« supposés » when assumed),
    # « demandé » = forecast demand, with its band « jusqu'à X ». Never « prévus / attendus ».
    supply = f"{_qty(r['supply'], unit)} disponibles" + (" (supposés)" if r["supplyAssumed"] else "")
    demand = f"{_qty(r['forecast'], unit)} demandés (jusqu'à {_qty(r['high'], unit).split(' ')[0]})"
    extra = []
    if collapse:
        extra.append(f"arrivages effondrés ({_qty(r['arrivalsTwoDays'], unit)} la veille et le jour contre "
                     f"{_qty(r['arrivalsNormal'], unit)} d'habitude)")
    if alert:
        extra.append(f"fournisseur en rupture ({alert['title'].removeprefix('Rupture : ')})")
    elif disrupted:
        extra.append("arrivages en forte baisse ces derniers jours")
    if r.get("pendingQty"):
        extra.append(f"commande de {_qty(r['pendingQty'], unit)} en attente de confirmation, non comptée")
    if r["supplyAssumed"]:
        extra.append("en supposant que l'acheteur commande aux fournisseurs comme d'habitude")
    tail = "".join(f", {e}" for e in extra)
    if r["level"] == "high":
        return f"Risque de manque {day} : {supply} · {demand}{tail}."
    if r["level"] == "medium":
        return f"À surveiller {day} : {supply} · {demand}{tail}."
    if r["supplyAssumed"]:
        return f"Pas d'alerte {day} : {demand}{tail}."
    return f"Stock suffisant {day} : {supply} · {demand}{tail}."


def _next_arrival(h: History, pid: str, rows: list[Doc]) -> Doc | None:
    """First supplier delivery to come: a sent purchase order, else the first assumed one (drafts: pendingOrders)."""
    for x in sorted(h.incoming.get(pid, []), key=lambda x: x["date"]):
        if not x["draft"]:
            return {"date": max(x["date"], h.days[h.origin + 1]), "qty": round(x["qty"], 2), "purchaseOrder": x["number"]}
    for r in rows:
        if r.get("arrivals", 0) > 0:
            return {"date": r["date"], "qty": r["arrivals"], "supplyAssumed": bool(r.get("supplyAssumed"))}
    return None


def _incoming_before(h: History, pid: str, date: str) -> Doc | None:
    """Supplier orders SENT (not drafts) still to receive by `date` (overdue ones included): {qty, date of the first}."""
    due = [x for x in h.incoming.get(pid, []) if not x["draft"] and x["date"] <= date]
    if not due:
        return None
    return {"qty": round(sum(x["qty"] for x in due), 2), "date": max(min(x["date"] for x in due), h.days[h.origin + 1])}


def _pending_orders(h: History, pid: str) -> list[Doc]:
    """Draft supplier orders (awaiting confirmation): never counted in the supply, returned so they can be said."""
    return [{"date": max(x["date"], h.days[h.origin + 1]), "qty": round(x["qty"], 2), "purchaseOrder": x["number"]}
            for x in sorted(h.incoming.get(pid, []), key=lambda x: x["date"]) if x["draft"]]


def _risk_doc(h: History, product: Doc, row: Doc, rows: list[Doc]) -> Doc:
    level = row["level"]
    return {
        "productId": product["id"], "productName": product["name"], "unit": product["unit"],
        "category": product["category"], "date": row["date"], "level": level, "levelLabel": LEVEL_FR[level],
        "forecast": row["forecast"], "low": row["low"], "high": row["high"], "ordered": row["ordered"],
        "supply": row["supply"], "coverage": row["coverage"], "coverageDays": row.get("coverageDays"),
        "arrivalsTwoDays": row.get("arrivalsTwoDays"), "arrivalsNormal": row.get("arrivalsNormal"),
        "arrivalRatio": row.get("arrivalRatio"), "supplyAssumed": bool(row.get("supplyAssumed")),
        "reason": row["reason"], "nextArrival": _next_arrival(h, product["id"], rows),
        "pendingOrders": _pending_orders(h, product["id"]),
        "incomingBeforeDate": _incoming_before(h, product["id"], row["date"]),
        # Known shortage (stock_out: nothing left tonight · supplier: shortage declared · collapse: arrivals collapsed,
        # products delivered almost every day), whatever the forecast says. The voice agent only speaks of these.
        "signals": row.get("signals", []), "knownShortage": bool(row.get("signals")),
    }


def shortage_risk(product_id: str, date: str | None = None) -> Doc:
    """Risk that a product runs short on a delivery day (default: the next one)."""
    product = _require_product(product_id)
    h = history()
    d = date or next_delivery_day(h.today)
    i = _check_date(h, d)
    if i <= h.origin:  # today: the trucks are loaded, project tomorrow instead
        i = h.origin + 1
    rows = _project(product_id, i)
    return _risk_doc(h, product, rows[-1], rows)


def _rank(level: str) -> int:
    return LEVELS.index(level)


def _shortfall(item: Doc) -> float:
    """What is missing on the worst day (demand − available, in the product's unit): the bigger gap comes first."""
    day = next((d for d in item["days"] if d["date"] == item["worstDate"]), item["days"][0])
    return day["forecast"] - day["supply"]


def _cover(r: Doc) -> float:
    """Coverage in days for sorting; 0 is a real value (nothing available), only a missing one sorts last."""
    v = r.get("coverageDays")
    return 99.0 if v is None else v


def shortage_outlook(date: str | None = None, horizon: int = 7) -> Doc:
    """Every active product: risk on `date` + one level per day over `horizon` delivery days, riskiest first
    (worst level over the period, then the earliest risky day, then the thinnest coverage, then the biggest gap)."""
    h = history()
    d = date or next_delivery_day(h.today)
    start = max(_check_date(h, d), h.origin + 1)
    end = min(start + max(1, horizon) - 1, h.origin + MAX_HORIZON)
    items = []
    for p in crud.products.rows.values():
        if not p.get("active", True):
            continue
        rows = _project(p["id"], end)
        span = [r for r in rows if r["date"] >= h.days[start]]
        worst = max(span, key=lambda r: (_rank(r["level"]), -_cover(r)))
        doc = _risk_doc(h, p, span[0], rows)
        doc["worstLevel"] = worst["level"]
        doc["worstDate"] = worst["date"]
        doc["worstReason"] = worst["reason"]
        doc["days"] = [{"date": r["date"], "level": r["level"], "coverageDays": r.get("coverageDays"),
                        "forecast": r["forecast"], "low": r["low"], "high": r["high"], "supply": r["supply"],
                        "supplyAssumed": r["supplyAssumed"], "reason": r["reason"], "signals": r.get("signals", [])}
                       for r in span]
        items.append(doc)
    items.sort(key=lambda x: (-_rank(x["worstLevel"]), x["worstDate"], -_rank(x["level"]), _cover(x), -_shortfall(x), x["productName"]))
    return {"today": h.today, "date": h.days[start], "horizon": end - start + 1, "days": h.days[start: end + 1], "items": items}


# ───────── Product page: history, forecast, seasonality ─────────


def available_mornings(product_id: str, days: list[str]) -> list[float]:
    """Stock available on the MORNING of each past delivery day, rebuilt from the lots and the stock movements:
    lots received by that day (receipts land ~2 am, before the day's picking) and still in date that day, at their
    received quantity plus every later movement (sales, waste, adjustments, returns) dated BEFORE that day."""
    if not days:
        return []
    first, last = days[0], days[-1]
    lots = {l["id"]: l for l in crud.lots.rows.values()
            if l["productId"] == product_id and l["receivedAt"] <= last and l["expiresAt"] >= first}
    moves: dict[str, list[tuple[str, float]]] = {}
    for m in _movements.get().by_product.get(product_id, []):  # oldest first
        if m.get("lotId") in lots and m.get("reason") != "receipt":
            moves.setdefault(m["lotId"], []).append((m["at"][:10], m["qty"]))
    out = [0.0] * len(days)
    for lot_id, lot in lots.items():
        lot_moves = moves.get(lot_id, [])
        k, left = 0, lot["qtyReceived"]
        for i, d in enumerate(days):
            while k < len(lot_moves) and lot_moves[k][0] < d:  # movements of the previous days
                left += lot_moves[k][1]
                k += 1
            if lot["receivedAt"] <= d <= lot["expiresAt"]:
                out[i] += max(0.0, left)
    return [round(v, 2) for v in out]


def product_forecast(product_id: str, date: str | None = None, horizon: int = 7) -> Doc:
    """Everything the forecast page shows for one product."""
    product = _require_product(product_id)
    h = history()
    d = date or next_delivery_day(h.today)
    start = max(_check_date(h, d), h.origin + 1)
    end = min(start + max(1, horizon) - 1, h.origin + MAX_HORIZON)
    rows = _project(product_id, end)
    y, _ = _series(h, product_id)
    arrivals = h.arrivals.get(product_id, {})
    shortages = h.shortage_days.get(product_id, set())
    hist_from = max(0, h.origin - 89)
    hist_days = h.days[hist_from: h.origin + 1]
    available = available_mornings(product_id, hist_days)
    hist = [{"date": d, "demand": round(y[hist_from + k], 2), "available": available[k],
             "arrivals": round(arrivals.get(d, 0.0), 2), "shortage": d in shortages} for k, d in enumerate(hist_days)]
    by_month: list[list[float]] = [[] for _ in range(12)]
    by_weekday: list[list[float]] = [[] for _ in range(6)]
    for i in range(h.origin + 1):
        if i in h.closed:
            continue
        day = Date.fromisoformat(h.days[i])
        by_month[day.month - 1].append(y[i])
        by_weekday[day.weekday()].append(y[i])
    m1 = model(product_id, 1)
    risk_row = next((r for r in rows if r["date"] == h.days[start]), rows[0])
    return {
        "today": h.today,
        "product": {"id": product["id"], "name": product["name"], "unit": product["unit"], "category": product["category"]},
        "risk": _risk_doc(h, product, risk_row, rows),
        "days": [r for r in rows if r["date"] >= h.days[start]],
        "history": hist,
        "shortageDays": len(shortages),
        "seasonality": {
            "byMonth": [round(sum(v) / len(v), 2) if v else 0.0 for v in by_month],
            "byWeekday": [round(sum(v) / len(v), 2) if v else 0.0 for v in by_weekday],
        },
        "model": {"features": list(FEATURES), "coefficients": [round(c, 4) for c in m1.coef], "trainingDays": m1.rows,
                  "fallback": m1.fallback, "residualLow": round(m1.q10, 2), "residualHigh": round(m1.q90, 2)},
    }
