"""Standalone regression suite. Always uses a private SQLite database and the kit's tiny fixture."""
import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

_temp = tempfile.TemporaryDirectory()
os.environ["DB_PATH"] = str(Path(_temp.name) / "checkout.db")

from app import crud
from app.core.activity import Ctx
from app.core.datapack import DEV_FIXTURE, write_pack
from app.core.errors import HttpError
from app.services import buyer, calls, catalog, orders

AGENT = Ctx("voice_agent")
STAFF = Ctx("user")


class CheckoutTests(unittest.TestCase):
    def setUp(self):
        pack = json.loads(DEV_FIXTURE.read_text())
        p = pack["products"][0]
        lot = dict(pack["lots"][0], qtyRemaining=2, qtyReceived=2, expiresAt="2026-12-01")
        client = dict(pack["clients"][0], creditLimit=0)
        pack.update(lots=[lot], orders=[], clients=[client], invoices=[], payments=[], routeRuns=[])
        write_pack(pack)
        self.pid, self.client = p["id"], client["id"]

    def draft(self, qty=2):
        return orders.create_order(AGENT, {"clientId": self.client, "lines": [{"productId": self.pid, "qty": qty, "unit": "kg"}]})

    def test_campaign_competing_last_expiring_units(self):
        from app.services import campaigns
        from app.core.utils import add_days
        from app.core.activity import today
        lot = next(iter(crud.lots.rows.values()))
        crud.lots.put({**lot, "expiresAt":add_days(today(), 1)})
        crud.lots.put({**lot, "id":"extra-late", "expiresAt":add_days(today(), 10)})
        agent = Ctx("voice_agent","campagne-ia")
        drafts = [orders.create_order(agent, {"clientId":self.client, "deliveryDate":add_days(today(), 1),
                  "lines":[{"productId":self.pid,"qty":2,"unit":"kg"}]}) for _ in range(2)]
        gate = Barrier(2)
        def attempt(order):
            review=orders.review_order(order["id"])
            gate.wait()
            try:
                orders.confirm_order(agent,order["id"],review["reviewToken"])
                return True
            except HttpError:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(attempt,drafts)),[False,True])
        self.assertGreaterEqual(campaigns.guarded_price(10,8.51,40),8.51*1.03)

    def test_campaign_smaller_pack_is_available_and_above_cost_floor(self):
        from app.core.activity import today
        from app.core.utils import add_days
        from app.services import campaigns
        day = add_days(today(), 1)
        lot = next(iter(crud.lots.rows.values()))
        crud.lots.put({**lot, "expiresAt": day})
        pack = campaigns.campaign_pack(self.client, self.pid, 2, day, 40, True)
        self.assertEqual(pack["qty"], 1)
        self.assertGreaterEqual(pack["price"], campaigns.guarded_price(0, crud.products.require(self.pid)["cost"], 0))
        self.assertEqual(pack, campaigns.campaign_pack(self.client, self.pid, 1, day, 40, False))
        self.assertIsNone(campaigns.campaign_pack(self.client, self.pid, 3, day, 40, False))
        self.assertIsNone(campaigns.campaign_pack(self.client, self.pid, .5, day, 40, True))

    def test_campaign_contact_cap_and_opposition(self):
        from app.services import campaigns
        key="training-contact"
        self.assertFalse(campaigns.contact_slot(AGENT,key,self.client,self.pid,1199+1,4,10)["allowed"])
        self.assertTrue(campaigns.contact_slot(AGENT,key,self.client,self.pid,840,4,10)["allowed"])
        self.assertFalse(campaigns.contact_slot(AGENT,key+"-2",self.client,self.pid,840,4,10)["allowed"])
        campaigns.contact_outcome(AGENT,key,"opposition")
        self.assertIn("Opposition",campaigns.contact_slot(AGENT,key+"-3",self.client,self.pid,840,4,10)["reason"])

    def test_empty_and_shortage(self):
        o = orders.create_order(AGENT, {"clientId": self.client})
        with self.assertRaises(HttpError):
            orders.confirm_order(AGENT, o["id"])
        o = self.draft(3)
        review = orders.review_order(o["id"])
        self.assertTrue(review["issues"])
        with self.assertRaises(HttpError):
            orders.confirm_order(AGENT, o["id"], review["reviewToken"])
        self.assertEqual(crud.orders.require(o["id"])["status"], "draft")
        self.assertEqual(orders.confirm_order(STAFF, o["id"])["status"], "confirmed")

    def test_stock_and_review_are_mandatory(self):
        o = self.draft()
        with self.assertRaises(HttpError):
            orders.confirm_order(AGENT, o["id"])
        review = orders.review_order(o["id"])
        self.assertEqual(review["issues"], [])
        self.assertIn("2 kg", review["recap"])
        self.assertEqual(orders.confirm_order(AGENT, o["id"], review["reviewToken"])["status"], "confirmed")

    def test_recheck_after_stock_or_quantity_change(self):
        o = self.draft()
        review = orders.review_order(o["id"])
        orders.update_line(AGENT, o["id"], o["lines"][0]["id"], {"qty": 1, "unit": "kg"})
        with self.assertRaisesRegex(HttpError, "Relisez"):
            orders.confirm_order(AGENT, o["id"], review["reviewToken"])
        review = orders.review_order(o["id"])
        lot = crud.lots.all()[0]
        crud.lots.put({**lot, "qtyRemaining": 0})
        with self.assertRaisesRegex(HttpError, "livrables"):
            orders.confirm_order(AGENT, o["id"], review["reviewToken"])

    def test_one_winner_for_last_stock(self):
        drafts = [self.draft(), self.draft()]
        agreed = [orders.review_order(o["id"]) for o in drafts]
        barrier = Barrier(2)
        def race(r):
            barrier.wait()
            try:
                return orders.confirm_order(AGENT, r["orderId"], r["reviewToken"])["status"]
            except HttpError as exc:
                return exc.code
        with ThreadPoolExecutor(2) as executor:
            self.assertCountEqual(executor.map(race, agreed), ["confirmed", "review_blocked"])

    def test_duplicate_sku_wrong_units_expiry(self):
        o = self.draft(1.5)
        with self.assertRaisesRegex(HttpError, "unité"):
            orders.add_line(AGENT, o["id"], {"productId": self.pid, "qty": 1, "unit": "piece"})
        orders.add_line(AGENT, o["id"], {"productId": self.pid, "qty": 1, "unit": "kg"})
        self.assertTrue(orders.review_order(o["id"])["issues"])
        lot = crud.lots.all()[0]
        crud.lots.put({**lot, "expiresAt": "2026-11-22"})
        self.assertEqual(catalog.product_offer(self.pid, 1)["deliverable"], 0)

    def test_alternatives_and_callback_rules(self):
        product = crud.products.require(self.pid)
        other = crud.products.put({**product, "id": "test-fish", "name": "Poisson comparable"})
        lot = crud.lots.all()[0]
        crud.lots.put({**lot, "id": "lot-test", "productId": other["id"], "qtyRemaining": 1.33})
        self.assertEqual(catalog.product_offer(self.pid, 1.5)["alternatives"], [])
        offers = catalog.product_offer(self.pid, 1)["alternatives"]
        self.assertEqual([p["id"] for p in offers], ["test-fish"])
        crud.clients.put({**crud.clients.require(self.client), "preferences": "Refuse les substitutions : appeler avant toute modification"})
        offer = catalog.product_offer(self.pid, 1, self.client)
        self.assertTrue(offer["requiresCallback"])
        self.assertEqual(offer["alternatives"], [])

    def test_retry_reuses_reservation_and_delivery_uses_valid_lots(self):
        o = self.draft()
        review = orders.review_order(o["id"])
        for _ in range(2):
            self.assertEqual(orders.confirm_order(AGENT, o["id"], review["reviewToken"])["status"], "confirmed")
        events = [e for e in crud.events.all() if e["type"] == "order.confirmed" and e["entityId"] == o["id"]]
        self.assertEqual(len(events), 1)
        good = crud.lots.all()[0]
        crud.lots.put({**good, "id": "old", "expiresAt": "2025-01-01"})
        orders.deliver_order(STAFF, o["id"])
        self.assertEqual(crud.lots.require("old")["qtyRemaining"], 2)

    def test_lost_lot_rolls_back_checked_delivery(self):
        o = self.draft()
        token = orders.review_order(o["id"])["reviewToken"]
        orders.confirm_order(AGENT, o["id"], token)
        lot = crud.lots.all()[0]
        crud.lots.put({**lot, "qtyRemaining": 1})
        with self.assertRaises(HttpError):
            orders.deliver_order(STAFF, o["id"])
        self.assertEqual(crud.lots.require(lot["id"])["qtyRemaining"], 1)
        self.assertEqual(crud.orders.require(o["id"])["status"], "confirmed")

    def test_buyer_access_is_scoped_expires_and_masks_staff_data(self):
        o, other = self.draft(1), self.draft(1)
        token = buyer.issue(o["id"], STAFF)["token"]
        grant = buyer.access("Bearer " + token)
        self.assertEqual(grant["orderId"], o["id"])
        with self.assertRaises(HttpError):
            buyer.remove_line(grant, other["lines"][0]["id"], STAFF)
        self.assertEqual(len(orders.order_detail(other["id"])["lines"]), 1)
        public = buyer.basket(o)
        self.assertNotIn("creditLimit", public)
        self.assertIsInstance(public["client"], str)
        with self.assertRaises(HttpError):
            buyer.access("")
        crud.buyer_links.put({**grant, "expires": 0})
        with self.assertRaises(HttpError):
            buyer.access("Bearer " + token)

    def test_blocked_client_and_review_evidence(self):
        o = self.draft()
        r = orders.review_order(o["id"])
        self.assertEqual(r["stockChecks"], [{"productId":self.pid, "unit":"kg", "requested":2, "deliverable":2}])
        crud.clients.put({**crud.clients.require(self.client), "status": "blocked"})
        with self.assertRaises(HttpError):
            orders.confirm_order(AGENT, o["id"], r["reviewToken"])

    def test_human_visual_check_and_precision(self):
        crud.clients.put({**crud.clients.require(self.client), "preferences": "Photos du poisson avant validation."})
        self.assertTrue(any("photo" in i for i in orders.review_order(self.draft()["id"])["issues"]))
        with self.assertRaises(HttpError):
            self.draft(0.0001)

    def test_handoff_retry_and_resolution(self):
        record = {"turnId":"turn-1", "sessionId":"test-call", "transcript":"Rappelez-moi", "reply":"",
                  "checks":[], "reason":"Client à rappeler", "timings":{}}
        for _ in range(2):
            calls.record(AGENT, record)
        self.assertEqual(len(calls.recent(True, "test-call", 10)), 1)
        calls.resolve(STAFF, "turn-1")
        self.assertEqual(calls.recent(True, "test-call", 10), [])
        self.assertEqual(calls.recent(False, "test-call", 10)[0]["transcript"], "Rappelez-moi")


if __name__ == "__main__":
    unittest.main()
