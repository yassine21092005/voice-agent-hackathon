"""Outbound campaigns ("Salle des appels"): which stock must go tonight, and who to call for it.

The AI service runs the calls (apps/ai/app/services/campaigns.py); the ERP only answers two questions, with its own
rules:

  opportunities()  products with stock that can still be delivered tomorrow but expires within 48 h (net of the
                   reservations: the ERP's own "deliverable" promise).
  targets()        the clients to call for one product: active, not blocked, delivered tomorrow, who bought it (or
                   its family) in the last 90 days, with their usual quantity and tonight's campaign price
                   (their own price minus the discount, never below cost + 3 %).

An accepted offer becomes a normal order (draft → review → confirm) at the campaign price: stock is reserved under
the ERP's lock, so 20 agents in parallel can never sell the same kilo twice.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_CEILING
from datetime import date as calendar_date

from app import crud
from app.core.activity import Ctx, log_event, now, today
from app.core.config import DATA_DIR
from app.core.db import Doc, per_data_version, transactional
from app.core.errors import bad_request, conflict
from app.core.utils import add_days, round2, round3, weekday_of
from app.services import pricing
from app.services.clients import is_sale
from app.services.stock import deliverable, stock_levels

HORIZON_DAYS = 2  # "expires within 48 h"
MIN_AT_RISK = 5.0  # below that, not worth a campaign
LOOKBACK_DAYS = 90
FLOOR_MARGIN = 1.03  # a campaign price never goes below cost + 3 %
MAX_DISCOUNT = 40.0


@per_data_version
def promised_clearance() -> dict[str, float]:
    promised = {}
    for order in crud.orders.rows.values():
        if order.get("createdBy") == "campagne-ia" and order["status"] in ("confirmed", "prepared"):
            for line in order["lines"]:
                pid = line["productId"]
                promised[pid] = promised.get(pid, 0.0) + line["qty"]
    return promised


def verify_clearance(order: Doc) -> None:
    """Called inside confirm_order's write transaction, after the basket fingerprint is verified."""
    by_product = {}
    for line in order["lines"]:
        pid = line["productId"]
        product = crud.products.require(pid)
        if line["unitPrice"] < guarded_price(0, product["cost"], 0):
            raise conflict("clearance_price_changed", "Le coût du lot a changé. Faites valider une nouvelle offre.")
        by_product[pid] = by_product.get(pid, 0.0) + line["qty"]
    for pid, requested in by_product.items():
        level = stock_levels().get(pid, {})
        free, _ = _at_risk(level, order["deliveryDate"], add_days(today(), HORIZON_DAYS), pid)
        if requested > free + 1e-9:
            raise conflict("clearance_sold", "La quantité en fin de lot a changé. Revérifiez l’offre.")


def _at_risk(level: Doc, delivery: str, horizon: str, product_id: str = "") -> tuple[float, str | None]:
    """What can still be delivered on `delivery` AND expires by `horizon`: lots already past `delivery` are lost
    anyway (not sellable), and the ERP's promise (deliverable) already takes the reservations off."""
    lots = [lot for lot in level.get("lots", []) if delivery <= lot["expiresAt"] <= horizon]
    expiring = sum(lot["qtyRemaining"] for lot in lots)
    first = min((lot["expiresAt"] for lot in lots), default=None)
    return round3(max(0.0, min(expiring - promised_clearance().get(product_id, 0), deliverable(level, delivery)))), first


def _buyers(product_id: str, category: str, since: str) -> tuple[dict[str, Doc], dict[str, int]]:
    """clientId → {orders, qty, last} for this product; clientId → orders with the same family (for reach)."""
    exact: dict[str, Doc] = {}
    family: dict[str, int] = {}
    for o in crud.orders.rows.values():
        if o["deliveryDate"] < since or not is_sale(o):
            continue
        qty = 0.0
        same_family = False
        for line in o["lines"]:
            if line["productId"] == product_id:
                qty += line["qty"]
            else:
                p = crud.products.get(line["productId"])
                same_family = same_family or bool(p and p["category"] == category)
        if qty > 0:
            s = exact.setdefault(o["clientId"], {"orders": 0, "qty": 0.0, "last": ""})
            s["orders"] += 1
            s["qty"] += qty
            s["last"] = max(s["last"], o["deliveryDate"])
        elif same_family:
            family[o["clientId"]] = family.get(o["clientId"], 0) + 1
    return exact, family


def opportunities() -> list[Doc]:
    """GET /api/campaigns/opportunities — products to clear, biggest value at risk first."""
    t = today()
    delivery, horizon = add_days(t, 1), add_days(t, HORIZON_DAYS)
    since = add_days(t, -LOOKBACK_DAYS)
    buyers: dict[str, set[str]] = {}  # productId → clients who bought it in 90 days (one pass over the orders)
    for o in crud.orders.rows.values():
        if o["deliveryDate"] >= since and is_sale(o):
            for line in o["lines"]:
                buyers.setdefault(line["productId"], set()).add(o["clientId"])
    out = []
    for pid, level in stock_levels().items():
        p = crud.products.get(pid)
        if not p or not p["active"]:
            continue
        qty, first = _at_risk(level, delivery, horizon, pid)
        if qty < MIN_AT_RISK:
            continue
        exact = buyers.get(pid, set())
        out.append({
            "productId": pid, "name": p["name"], "unit": p["unit"], "category": p["category"],
            "atRisk": qty, "expiresAt": first, "free": round3(max(0.0, level["onHand"] - level["reserved"])),
            "price": p["price"], "cost": p["cost"], "valueAtRisk": round2(qty * p["cost"]), "buyers": len(exact),
        })  # fmt: skip
    out.sort(key=lambda o: (o["expiresAt"], -o["valueAtRisk"], o["productId"]))
    return out


@transactional
def contact_slot(ctx: Ctx, key: str, client_id: str, product_id: str, minute: int, per_lot: int, per_day: int) -> Doc:
    """Claim a fictional contact opportunity on the business date, including overlapping campaign runs."""
    crud.clients.require(client_id)
    crud.products.require(product_id)
    existing = crud.campaign_contacts.get(key)
    if existing:
        return {"allowed": False, "reason": "Tentative déjà enregistrée."}
    date = today()
    all_contacts = crud.campaign_contacts.rows.values()
    daily = [r for r in all_contacts if r["date"] == date]
    if any(r["clientId"] == client_id and r.get("outcome") in ("opposition","mauvais numéro") for r in all_contacts):
        return {"allowed": False, "reason": "Opposition ou numéro incorrect."}
    if calendar_date.fromisoformat(date).weekday() >= 5 or not (600 <= minute < 780 or 840 <= minute < 1200):
        return {"allowed": False, "reason": "Hors créneau simulé de prospection."}
    if any(r["clientId"] == client_id for r in daily):
        return {"allowed": False, "reason": "Client déjà contacté sur la journée métier."}
    if len(daily) >= per_day or sum(r["productId"] == product_id for r in daily) >= per_lot:
        return {"allowed": False, "reason": "Plafond de campagne atteint."}
    crud.campaign_contacts.put({"id": key, "clientId": client_id, "productId": product_id, "date": date,
                               "at": now(), "actor": ctx.actor, "outcome": "tentative"})
    log_event(ctx, "campaign.contact", "client", client_id, "Tentative commerciale simulée")
    return {"allowed": True, "reason": ""}


@transactional
def contact_outcome(ctx: Ctx, key: str, outcome: str) -> Doc:
    row = crud.campaign_contacts.require(key)
    if row["outcome"] == "tentative":
        crud.campaign_contacts.put({**row, "outcome": outcome, "actor": ctx.actor})
    return {"allowed": True, "reason": ""}


def rehearsal_plan(product_id: str, ceiling: float, minimum_markup: float, limit: int, opening: float = 0) -> Doc:
    plan = targets(product_id, ceiling, limit)
    product = plan["product"]
    offers = []
    if plan["expiresAt"] and plan["atRisk"] >= MIN_AT_RISK:
        imminent = plan["expiresAt"] == plan["deliveryDate"]
        for buyer in plan["targets"]:
            quantity = min(plan["atRisk"], buyer["suggestedQty"])
            step = 0.5 if product["unit"] == "kg" else 1
            quantity = int(quantity / step) * step
            if quantity < step:
                continue
            options = []
            for qty in dict.fromkeys([quantity, max(step, int(quantity / (2 * step)) * step)]):
                base = pricing.price_for(buyer["clientId"], product_id, qty, plan["deliveryDate"])
                first = max(opening, ceiling * (0.8 if imminent else 0.55))
                previous_price = None
                for discount in (first, (first + ceiling) / 2, ceiling):
                    price = guarded_price(base, product["cost"], discount, minimum_markup)
                    if price == previous_price or price >= base or price <= 0 or price > base * (1 - opening / 100) + 1e-9:
                        continue
                    previous_price = price
                    options.append({"qty": qty, "price": price, "total": round2(qty * price),
                                    "discount": round((1 - price / base) * 100, 2)})
            if options:
                offers.append({"clientId": buyer["clientId"], "name": buyer["name"], "orders": buyer["orders90d"],
                               "options": options})
    return {"product": product["name"], "unit": product["unit"], "cost": product["cost"],
            "atRisk": plan["atRisk"], "expiresAt": plan["expiresAt"], "buyers": offers}


def _persona_file(client: Doc) -> str | None:
    """data/context/clients/c0001-chez-toinou….md for client code C0001 (the sheet the simulated caller plays)."""
    folder = DATA_DIR / "context" / "clients"
    prefix = client["code"].lower() + "-"
    try:
        return next((p.name for p in sorted(folder.iterdir()) if p.name.startswith(prefix)), None)
    except OSError:
        return None


def guarded_price(price: float, cost: float, discount: float, markup: float = 3) -> float:
    """Round upward to the cent so neither the discount ceiling nor the cost floor is crossed."""
    base, purchase = Decimal(str(price)), Decimal(str(cost))
    factor = Decimal(100)
    floor = purchase * (1 + Decimal(str(max(3, markup))) / factor)
    return float(max(floor, base * (1 - Decimal(str(discount)) / factor)).quantize(Decimal(".01"), rounding=ROUND_CEILING))


def campaign_pack(client_id: str, product_id: str, quantity: float, day: str, discount: float, smaller: bool) -> Doc | None:
    """Quote the client's requested quantity, or one smaller available pack at the approved campaign rate."""
    product = crud.products.require(product_id)
    client = crud.clients.require(client_id)
    if client["status"] != "active" or not 0 <= discount <= MAX_DISCOUNT or quantity <= 0:
        return None
    free, _ = _at_risk(stock_levels().get(product_id, {}), day, add_days(today(), HORIZON_DAYS), product_id)
    if smaller:
        step = 0.5 if product["unit"] == "kg" else 1
        quantity = int(min(quantity / 2, free) / step) * step
    if quantity <= 0 or quantity > free:
        return None
    from app.services.orders import check_unit
    check_unit(product, quantity, product["unit"])
    base = pricing.price_for(client_id, product_id, quantity, day)
    price = guarded_price(base, product["cost"], discount)
    if price <= 0 or price > base:
        return None
    return {"qty": quantity, "price": price, "total": round2(quantity * price),
            "discount": round((1 - price / base) * 100, 2)}


def targets(product_id: str, discount_pct: float = 15.0, limit: int = 20, delivery_date: str | None = None) -> Doc:
    """GET /api/campaigns/targets — who to call for this product, best prospects first."""
    p = crud.products.require(product_id)
    if not 0 <= discount_pct <= MAX_DISCOUNT:
        raise bad_request("invalid_discount", f"Remise entre 0 et {MAX_DISCOUNT:g} %")
    t = today()
    date = delivery_date or add_days(t, 1)
    day = weekday_of(date)
    level = stock_levels().get(product_id, {})
    horizon = add_days(t, HORIZON_DAYS)
    at_risk, first = _at_risk(level, date, horizon, product_id)
    # Traceability of the lots on offer: what a chef asks first (when was it landed, from whom, fresh or frozen).
    lots = []
    for lot in sorted(level.get("lots", []), key=lambda l: l["expiresAt"]):
        if date <= lot["expiresAt"] <= horizon:
            s = crud.suppliers.get(lot.get("supplierId") or "") or {}
            lots.append({"id": lot["id"], "receivedAt": lot.get("receivedAt"), "expiresAt": lot["expiresAt"],
                         "qtyRemaining": round3(lot["qtyRemaining"]), "supplier": s.get("name"), "supplierCity": s.get("city")})
    exact, family = _buyers(product_id, p["category"], add_days(t, -LOOKBACK_DAYS))

    already: dict[str, float] = {}  # clients who already have this product for that date
    for o in crud.orders.rows.values():
        if o["deliveryDate"] == date and o["status"] in ("draft", "confirmed", "prepared"):
            for line in o["lines"]:
                if line["productId"] == product_id:
                    already[o["clientId"]] = already.get(o["clientId"], 0) + line["qty"]

    rows = []
    for cid in {*exact, *family}:
        c = crud.clients.get(cid)
        if not c or c["status"] != "active" or (c.get("deliveryDays") and day not in c["deliveryDays"]):
            continue
        stats = exact.get(cid)
        usual = round3(stats["qty"] / stats["orders"]) if stats else None
        # Suggest the usual quantity (or a small first try for a family buyer), in half-kilos, within what is at risk.
        suggested = usual if usual else 3.0
        suggested = max(0.5, round(min(suggested, max(at_risk, 0.5)) * 2) / 2) if p["unit"] == "kg" else max(1.0, round(suggested))
        price = pricing.price_for(cid, product_id, suggested, date)
        offer = guarded_price(price, p["cost"], discount_pct)
        if offer > price or offer <= 0:
            continue  # No genuine discount can be offered within the cost guardrail.
        contact = (c.get("contacts") or [{}])[0]
        rows.append({
            "clientId": cid, "code": c["code"], "name": c["name"], "type": c["type"], "city": c.get("city"),
            "contact": contact.get("name"), "contactRole": contact.get("role"), "salesRep": c.get("salesRep"),
            "preferences": c.get("preferences") or "", "persona": _persona_file(c),
            "reason": "achète ce produit" if stats else "achète la même famille",
            "orders90d": stats["orders"] if stats else 0, "familyOrders90d": family.get(cid, 0),
            "usualQty": usual, "lastOrderedAt": stats["last"] if stats else None, "suggestedQty": suggested,
            "price": round2(price), "offerPrice": offer, "alreadyOrdered": round3(already.get(cid, 0)),
        })  # fmt: skip
    # Best prospects first: buyers of the product (by how often), then family buyers.
    last_contact = {}
    for contact in crud.campaign_contacts.rows.values():
        cid = contact["clientId"]
        last_contact[cid] = max(last_contact.get(cid, ""), contact["at"])
    rows.sort(key=lambda r: (bool(r["alreadyOrdered"]), last_contact.get(r["clientId"], ""),
                             -(r["orders90d"] * 100 + r["familyOrders90d"]),
                             -(r["usualQty"] or 0) * r["price"], r["name"], r["clientId"]))
    return {
        "product": {"id": p["id"], "name": p["name"], "unit": p["unit"], "category": p["category"], "price": p["price"],
                    "cost": p["cost"], "origin": p.get("origin"), "caliber": p.get("caliber"), "frozen": p["category"] == "surgeles"},
        "deliveryDate": date, "discountPct": discount_pct, "atRisk": at_risk, "expiresAt": first, "lots": lots,
        "targets": rows[:limit], "reachable": len(rows),
    }  # fmt: skip
