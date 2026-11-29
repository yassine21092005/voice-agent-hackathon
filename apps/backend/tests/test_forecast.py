"""Forecast & shortage risk. Private SQLite database + the kit's tiny fixture, with synthetic histories.

    cd apps/backend && uv run python -m unittest tests.test_forecast -v
"""
import json
import os
import tempfile
import unittest
from pathlib import Path

_temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)  # Windows: SQLite keeps the file open
os.environ["DB_PATH"] = str(Path(_temp.name) / "forecast.db")

from app.core.activity import Ctx
from app.core.datapack import DEV_FIXTURE, write_pack
from app.core.errors import HttpError
from app.services import forecast, forecast_backtest, orders
from app.services.forecast_model import (
    YEAR, delivery_days, features, fit, least_squares, next_delivery_day, prefix_sums, quantile, solve,
)

TODAY = "2026-11-23"  # the fixture's meta.today (a Monday)
TOMORROW = "2026-11-24"


def weekly(i: int) -> float:
    """A series with a weekday pattern (period 6 = one delivery week) and nothing else."""
    return [10, 14, 8, 16, 9, 20][i % 6]


def noisy(i: int) -> float:
    """Weekday pattern + a deterministic wobble of period 7 (that no feature can capture) → a real error band."""
    return weekly(i) + [3, -2, 4, -4, 1, -3, 2][i % 7]


def weekday_of(d: str) -> int:
    return forecast.Date.fromisoformat(d).weekday()


def by_weekday(i: int, d: str) -> float:
    """Orders that only depend on the weekday of the delivery date."""
    return weekly(weekday_of(d))


def noisy_by_weekday(i: int, d: str) -> float:
    return by_weekday(i, d) + [3, -2, 4, -4, 1, -3, 2][i % 7]


class ModelTests(unittest.TestCase):
    def test_solve_5x5(self):
        a = [[4, 1, 0, 0, 1], [1, 5, 1, 0, 0], [0, 1, 6, 1, 0], [0, 0, 1, 7, 1], [1, 0, 0, 1, 8]]
        x = [1.0, -2.0, 0.5, 3.0, -1.0]
        b = [sum(r[j] * x[j] for j in range(5)) for r in a]
        for got, want in zip(solve(a, b), x):
            self.assertAlmostEqual(got, want, places=9)

    def test_least_squares_recovers_coefficients(self):
        seed, xs, ys = 7, [], []
        w = [0.2, 0.1, 0.3, 0.4, 0.05]
        for _ in range(200):
            row = []
            for _ in range(5):
                seed = (seed * 1103515245 + 12345) % 2**31
                row.append(seed / 2**31 * 50)
            xs.append(row)
            ys.append(sum(a * b for a, b in zip(w, row)))
        for got, want in zip(least_squares(xs, ys), w):
            self.assertAlmostEqual(got, want, places=4)

    def test_quantile(self):
        self.assertEqual(quantile([1, 2, 3, 4, 5], 0.5), 3)
        self.assertAlmostEqual(quantile([0, 10], 0.1), 1.0)
        self.assertEqual(quantile([], 0.9), 0.0)

    def test_features_on_known_series(self):
        y = [float(weekly(i)) for i in range(800)]
        cs = prefix_sums(y)
        day, week, month, dow, season = features(y, cs, 700, 701)
        self.assertEqual(day, y[700])
        self.assertAlmostEqual(week, sum(y[695:701]) / 6)
        self.assertEqual(dow, y[701])  # same weekday, every week identical
        self.assertAlmostEqual(season, month, delta=0.05)  # flat level: last year's ratio is ~1

    def test_fit_forecasts_a_weekday_pattern(self):
        y = [float(weekly(i)) for i in range(900)]
        for h in (1, 6, 12):
            m = fit(y, h, YEAR + 30, 899)
            self.assertFalse(m.fallback)
            cs = prefix_sums(y)
            err = sum(abs(y[t] - m.predict(features(y, cs, t - h, t))) for t in range(800, 900)) / sum(y[800:900])
            self.assertLess(err, 0.01, f"horizon {h}")

    def test_fit_with_little_history_falls_back_to_the_month_mean(self):
        y = [5.0] * 100
        m = fit(y, 1, YEAR + 30, 99)
        self.assertTrue(m.fallback)
        self.assertEqual(m.predict(features(y, prefix_sums(y), 98, 99)), 5.0)

    def test_calendar(self):
        self.assertEqual(delivery_days("2026-11-21", "2026-11-24"), ["2026-11-21", "2026-11-23", "2026-11-24"])
        self.assertEqual(next_delivery_day("2026-11-28"), "2026-11-30")  # Saturday → Monday


def _history_pack(series, pid="prd_0001", days=700, lots=(), pos=(), arrivals=None, events=()):
    """The fixture with `days` delivery days of orders for one product (qty = series(i)), plus lots / POs."""
    pack = json.loads(DEV_FIXTURE.read_text("utf-8"))
    dates = [d for d in delivery_days("2023-01-02", TODAY) if not forecast.is_closed(d)][-days:]
    orders = []
    for i, d in enumerate(dates):
        q = series(i, d)
        if q > 0:
            orders.append({"id": f"ord_{i:06d}", "number": f"CMD-{i:06d}", "clientId": "cli_0001", "status": "invoiced",
                           "source": "phone", "deliveryDate": d, "createdAt": f"{d}T01:00:00.000Z", "totalHt": q * 10,
                           "lines": [{"id": f"lin_{i:06d}", "productId": pid, "qty": q, "unitPrice": 10, "preparedQty": q}]})
    all_lots = list(lots)
    for d, q in (arrivals or {}).items():
        all_lots.append({"id": f"lot_a{d}", "productId": pid, "supplierId": "sup_0001", "qtyReceived": q, "qtyRemaining": 0,
                         "receivedAt": d, "expiresAt": d})
    pack.update(orders=orders, lots=all_lots, purchaseOrders=list(pos), invoices=[], payments=[], routeRuns=[],
                supplierEvents=list(events))
    write_pack(pack)
    return dates


def _lot(qty, pid="prd_0001", expires="2026-12-31", received=TODAY):
    return {"id": f"lot_s{qty}", "productId": pid, "supplierId": "sup_0001", "qtyReceived": qty, "qtyRemaining": qty,
            "receivedAt": received, "expiresAt": expires}


def _po(number, pid, qty, date=TOMORROW):
    """A supplier order sent to sup_0001 (it also tells the engine that sup_0001's deliveries for `date` are known)."""
    return {"id": f"po_{number}", "number": number, "supplierId": "sup_0001", "status": "sent", "expectedDate": date,
            "lines": [{"id": f"pol_{number}", "productId": pid, "qty": qty, "unitPrice": 5, "receivedQty": 0}],
            "totalHt": qty * 5, "createdAt": f"{TODAY}T03:00:00.000Z"}


class RiskTests(unittest.TestCase):
    def test_forecast_of_a_known_series(self):
        _history_pack(by_weekday)
        days = forecast.forecast_demand("prd_0001", TOMORROW, 6)
        self.assertEqual([d["date"] for d in days][:2], [TOMORROW, "2026-11-25"])
        for d in days:
            self.assertAlmostEqual(d["forecast"], weekly(weekday_of(d["date"])), delta=0.3)
            self.assertLessEqual(d["low"], d["forecast"])
            self.assertGreaterEqual(d["high"], d["forecast"])

    def test_levels_follow_the_band(self):
        known = _po("ACH-0", "prd_0002", 5)  # sup_0001's deliveries of tomorrow are known: none for prd_0001
        _history_pack(noisy_by_weekday, pos=[known])
        f = forecast.forecast_demand("prd_0001", TOMORROW)[0]
        self.assertLess(f["low"] + 1, f["forecast"])
        self.assertLess(f["forecast"] + 1, f["high"])
        cases = [  # (supply, expected level)
            (round(f["low"] / 2, 2), "high"),  # under the low end (10 %)
            (round((f["low"] + f["forecast"]) / 2, 2), "medium"),  # between low end and forecast: medium now
            (round((f["forecast"] + f["high"]) / 2, 2), "medium"),  # under the high end (90 %)
            (round(f["high"] * 2, 2), "low"),
        ]
        for qty, level in cases:
            _history_pack(noisy_by_weekday, lots=[_lot(qty)], pos=[known])
            r = forecast.shortage_risk("prd_0001", TOMORROW)
            self.assertEqual(r["level"], level, f"supply {qty} (band {f['low']}–{f['high']})")
            self.assertFalse(r["supplyAssumed"])
        self.assertEqual(r["levelLabel"], "faible")
        self.assertAlmostEqual(r["coverage"], round(qty - r["forecast"], 2), places=1)

    def test_expired_lots_and_purchase_orders_count(self):
        other = _po("ACH-0", "prd_0002", 5)
        _history_pack(by_weekday, lots=[_lot(100, expires=TODAY)], pos=[other])  # out of date tomorrow
        r = forecast.shortage_risk("prd_0001", TOMORROW)
        self.assertEqual((r["supply"], r["level"]), (0, "high"))
        self.assertTrue(r["reason"].startswith("Risque de manque"))
        _history_pack(by_weekday, lots=[_lot(100, expires=TODAY)], pos=[other, _po("ACH-1", "prd_0001", 80)])
        r = forecast.shortage_risk("prd_0001", TOMORROW)
        self.assertEqual((r["supply"], r["level"]), (80, "low"))
        self.assertEqual(r["nextArrival"], {"date": TOMORROW, "qty": 80, "purchaseOrder": "ACH-1"})

    def test_sent_supplier_order_is_reported_but_the_order_review_still_refuses_the_line(self):
        """Out of stock tonight, a SENT supplier order due before the delivery: the forecast reports it
        (incomingBeforeDate) but the checkout only counts stock in date, so the line stays short."""
        draft = dict(_po("ACH-8", "prd_0001", 30), status="draft")
        _history_pack(by_weekday, pos=[_po("ACH-1", "prd_0001", 80), draft])
        r = forecast.shortage_risk("prd_0001", TOMORROW)
        self.assertEqual(r["incomingBeforeDate"], {"qty": 80, "date": TOMORROW})  # the draft is not counted
        o = orders.create_order(Ctx("voice_agent"), {"clientId": "cli_0001", "deliveryDate": TOMORROW,
                                                     "lines": [{"productId": "prd_0001", "qty": 5, "unit": "kg"}]})
        review = orders.review_order(o["id"])
        self.assertTrue(any("livrables pour" in issue for issue in review["issues"]), review["issues"])
        self.assertEqual(review["stockChecks"][0]["deliverable"], 0)

    def test_draft_purchase_orders_are_shown_not_counted(self):
        draft = dict(_po("ACH-9", "prd_0001", 56), status="draft")
        _history_pack(by_weekday, lots=[_lot(3)], pos=[_po("ACH-0", "prd_0002", 5), draft])
        r = forecast.shortage_risk("prd_0001", TOMORROW)
        self.assertEqual((r["supply"], r["level"]), (3, "high"))
        self.assertEqual(r["pendingOrders"], [{"date": TOMORROW, "qty": 56, "purchaseOrder": "ACH-9"}])
        self.assertIn("commande de 56 kg en attente de confirmation", r["reason"])

    def test_assumed_supply_is_flagged(self):
        dates = [d for d in delivery_days("2023-01-02", TODAY) if not forecast.is_closed(d)][-80:]
        normal = {d: 16.0 for d in dates}  # usual arrivals, up to today
        # No supplier order known: tomorrow's supply is assumed (the buyer covers the forecast as usual).
        _history_pack(by_weekday, lots=[_lot(3, received="2026-11-10")], arrivals=normal)
        r = forecast.shortage_risk("prd_0001", TOMORROW)
        self.assertTrue(r["supplyAssumed"])
        self.assertEqual(r["level"], "low")
        self.assertIn("en supposant que l'acheteur commande aux fournisseurs comme d'habitude", r["reason"])
        page = forecast.product_forecast("prd_0001")
        self.assertTrue(all(d["supplyAssumed"] for d in page["days"]))

    def test_supplier_shortage_is_high(self):
        event = {"id": "sev_1", "supplierId": "sup_0001", "at": f"{TODAY}T07:00:00.000Z", "type": "shortage",
                 "title": "Rupture : bar de ligne", "description": "Tempête", "author": "Jean-Pierre",
                 "productIds": ["prd_0001"]}
        _history_pack(by_weekday, lots=[_lot(100)], events=[event])
        r = forecast.shortage_risk("prd_0001", TOMORROW)
        self.assertEqual(r["level"], "high")
        self.assertIn("fournisseur en rupture (bar de ligne)", r["reason"])
        self.assertEqual((r["signals"], r["knownShortage"]), (["supplier"], True))  # 100 kg in stock: no stock_out

    def test_arrival_collapse_is_high(self):
        dates = [d for d in delivery_days("2023-01-02", TODAY) if not forecast.is_closed(d)][-700:]
        normal = {d: 15.0 for d in dates[-80:-3]}  # usual daily arrivals, then nothing for 3 days
        po = _po("ACH-2", "prd_0002", 5)  # the supplier's orders are known for tomorrow: none for prd_0001
        _history_pack(by_weekday, lots=[_lot(18, received="2026-11-10")], pos=[po], arrivals=normal)
        r = forecast.shortage_risk("prd_0001", TOMORROW)  # 18 kg for ~14 kg: fine on stock, not on arrivals
        self.assertGreaterEqual(r["supply"], r["high"])
        self.assertLess(r["arrivalRatio"], 0.5)
        self.assertEqual(r["level"], "high")
        self.assertIn("arrivages effondrés", r["reason"])
        self.assertEqual(r["signals"], ["collapse"])  # received every day for 3 months: a known shortage
        # Two days later no supplier order is known: the assumed supply stays scaled down while it is disrupted.
        later = forecast.shortage_risk("prd_0001", "2026-11-26")
        self.assertTrue(later["supplyAssumed"])
        self.assertEqual(later["level"], "high")

    def test_no_collapse_for_a_product_delivered_one_day_in_two(self):
        """Received every other day (50 % < DAILY_SHARE): 3 days without arrivals is its rhythm, not a collapse."""
        dates = [d for d in delivery_days("2023-01-02", TODAY) if not forecast.is_closed(d)][-700:]
        normal = {d: 30.0 for d in dates[-80:-3:2]}
        po = _po("ACH-2", "prd_0002", 5)
        _history_pack(by_weekday, lots=[_lot(18, received="2026-11-10")], pos=[po], arrivals=normal)
        r = forecast.shortage_risk("prd_0001", TOMORROW)
        self.assertLess(r["arrivalRatio"], 0.5)  # the old rule would have said « high »
        self.assertNotEqual(r["level"], "high")
        self.assertNotIn("arrivages effondrés", r["reason"])
        self.assertEqual((r["signals"], r["knownShortage"]), ([], False))

    def test_nothing_left_tonight_is_a_known_shortage_even_with_an_arrival(self):
        """No stock in date for tomorrow, 30 kg on a sent supplier order: covered by the forecast, but nothing can be
        promised tonight (stock_out), and only for the next delivery day."""
        _history_pack(by_weekday, pos=[_po("ACH-3", "prd_0001", 30)])
        r = forecast.shortage_risk("prd_0001", TOMORROW)
        self.assertEqual(r["signals"], ["stock_out"])
        self.assertTrue(r["knownShortage"])
        later = forecast.product_forecast("prd_0001", horizon=3)["days"]
        self.assertTrue(all("stock_out" not in d["signals"] for d in later[1:]))

    def test_product_without_history(self):
        _history_pack(by_weekday)
        r = forecast.shortage_risk("prd_0002", TOMORROW)
        self.assertEqual((r["forecast"], r["level"]), (0, "low"))
        self.assertIn("Pas d'historique", r["reason"])
        page = forecast.product_forecast("prd_0002")
        self.assertTrue(page["model"]["fallback"])
        self.assertEqual(len(page["seasonality"]["byMonth"]), 12)

    def test_available_on_the_morning_of_past_days(self):
        """Lot of 20 kg received on the 19th (expires the 21st): sold 5 on the 20th, wasted 3 on the 21st."""
        pack = json.loads(DEV_FIXTURE.read_text("utf-8"))
        lot = {"id": "lot_x", "productId": "prd_0001", "supplierId": "sup_0001", "qtyReceived": 20, "qtyRemaining": 12,
               "receivedAt": "2026-11-19", "expiresAt": "2026-11-21"}
        moves = [
            {"id": "mov_1", "at": "2026-11-19T01:55:00.000Z", "productId": "prd_0001", "lotId": "lot_x", "qty": 20, "reason": "receipt"},
            {"id": "mov_2", "at": "2026-11-20T03:10:00.000Z", "productId": "prd_0001", "lotId": "lot_x", "qty": -5, "reason": "sale"},
            {"id": "mov_3", "at": "2026-11-21T03:10:00.000Z", "productId": "prd_0001", "lotId": "lot_x", "qty": -3, "reason": "waste"},
        ]
        pack.update(lots=[lot], stockMovements=moves, orders=[], purchaseOrders=[], invoices=[], payments=[], routeRuns=[])
        write_pack(pack)
        days = ["2026-11-18", "2026-11-19", "2026-11-20", "2026-11-21", "2026-11-23"]
        # 18: not received · 19: 20 · 20: 20 (the sale is that morning's picking) · 21: 15 · 23: expired
        self.assertEqual(forecast.available_mornings("prd_0001", days), [0, 20, 20, 15, 0])

    def test_worst_day_prefers_nothing_available(self):
        """A day with 0 available (coverage 0.0) is worse than a later high-risk day with some stock left."""
        event = {"id": "sev_1", "supplierId": "sup_0001", "at": f"{TODAY}T07:00:00.000Z", "type": "shortage",
                 "title": "Rupture : bar", "description": "Tempête", "author": "J.-P.", "productIds": ["prd_0001"]}
        _history_pack(by_weekday, pos=[_po("ACH-0", "prd_0002", 5)], events=[event])  # nothing tomorrow, high all week
        item = next(i for i in forecast.shortage_outlook(TOMORROW, 3)["items"] if i["productId"] == "prd_0001")
        self.assertEqual(item["days"][0]["supply"], 0)
        self.assertEqual((item["worstLevel"], item["worstDate"]), ("high", TOMORROW))

    def test_outlook_sorted_by_risk_and_bad_dates(self):
        _history_pack(by_weekday, lots=[_lot(2)])
        out = forecast.shortage_outlook(TOMORROW, 7)
        self.assertEqual(out["items"][0]["productId"], "prd_0001")
        self.assertEqual(len(out["items"][0]["days"]), 7)
        self.assertEqual(out["days"][0], TOMORROW)
        for bad, code in (("2026-11-29", "no_delivery"), ("2026-11-01", "date_in_past"), ("2027-02-01", "too_far")):
            with self.assertRaises(HttpError) as e:
                forecast.shortage_risk("prd_0001", bad)
            self.assertEqual(e.exception.code, code)


class BacktestTests(unittest.TestCase):
    def test_backtest_ranks_methods(self):
        dates = delivery_days("2023-11-25", "2026-11-24")
        orders = []
        for p in range(10):
            for i, d in enumerate(dates):
                if forecast.is_closed(d):
                    continue
                orders.append({"status": "invoiced", "deliveryDate": d,
                               "lines": [{"productId": f"p{p}", "qty": noisy(i) * (1 + p), "preparedQty": noisy(i) * (1 + p)}]})
        r = forecast_backtest.run(orders, [], [], "2026-11-24")
        self.assertEqual(r["testStart"], "2026-05-25")
        err = {m["method"]: {e["horizon"]: e["wmape"] for e in m["errors"]} for m in r["methods"]}
        self.assertLess(err["har_dow_season"][1], err["week"][1])
        self.assertLess(err["har_dow"][1], err["har"][1])  # the weekday term captures the pattern
        self.assertEqual(r["best"]["method"] in err, True)
        self.assertIsNone(r["alerts"])  # no movements / purchase orders given: no alert replay

    def test_alerts_replayed_the_day_before(self):
        """Flat demand of 10, 12 bought every day (one-day lots, purchase order sent the eve at 3 am). On SHORT the
        supplier sends 2 and nothing came the day before: the eve already knows (collapse) → « high », and it is the
        only shortage. Every other day is covered → « low »."""
        short = "2026-09-15"
        dates = [d for d in delivery_days("2023-11-25", "2026-11-24") if not forecast.is_closed(d)]
        orders, lots, pos = [], [], []
        for k, d in enumerate(dates):
            orders.append({"status": "invoiced", "deliveryDate": d, "createdAt": f"{d}T00:30:00.000Z",
                           "lines": [{"productId": "p0", "qty": 10, "preparedQty": 2 if d == short else 10}]})
            if k:
                bought = 2 if d == short else 12
                pos.append({"supplierId": "s1", "status": "received", "expectedDate": d, "createdAt": f"{dates[k - 1]}T03:00:00.000Z",
                            "lines": [{"productId": "p0", "qty": bought, "receivedQty": bought}]})
            if d not in (short, dates[dates.index(short) - 1]):
                lots.append({"id": f"lot{k}", "productId": "p0", "supplierId": "s1", "qtyReceived": 12, "receivedAt": d, "expiresAt": d})
        products = [{"id": "p0", "name": "Produit", "category": "roche", "mainSupplierId": "s1", "active": True}]
        r = forecast_backtest.run(orders, lots, products, "2026-11-24", movements=[], purchase_orders=pos, supplier_events=[])
        a = r["alerts"]
        lv = {x["level"]: x for x in a["levels"]}
        self.assertEqual(a["shortages"], 1)
        self.assertEqual(sum(x["days"] for x in a["levels"]), a["productDays"])
        self.assertEqual((lv["high"]["days"], lv["high"]["hits"]), (1, 1))
        self.assertEqual(a["precisionHigh"], 100.0)
        self.assertEqual(a["recall"], 100.0)
        self.assertEqual(a["falseHighPerWeek"], 0.0)
        partial = next(c for c in a["causes"] if c["cause"] == "partial")  # 2 ordered, nothing received
        self.assertEqual((partial["shortages"], partial["announced"]), (1, 1))
        sig = {s["signal"]: s for s in a["signals"]}
        # Received every day: the collapse counts (old and new rule alike), right once out of once.
        for key in ("collapse_daily", "collapse_all"):
            self.assertEqual((sig[key]["alerts"], sig[key]["hits"], sig[key]["precision"]), (1, 1, 100.0))
        self.assertEqual(sig["supplier"]["alerts"], 0)
        # One-day lots: nothing is ever left in the evening, so « stock à zéro » fires every day (and is right once).
        self.assertEqual((sig["stock_out"]["alerts"], sig["stock_out"]["hits"]), (a["productDays"], 1))
        self.assertEqual(a["orderedDays"], a["productDays"])


if __name__ == "__main__":
    unittest.main()
