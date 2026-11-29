"""Account-limited read models and actions for the assisted buyer basket."""
import hashlib
import secrets
import time

from app import crud
from app.core.activity import log_event
from app.core.db import transactional
from app.core.errors import HttpError, conflict
from app.services import calls, catalog, orders, pricing
from app.services.stock import deliverable, stock_levels


@transactional
def issue(id, ctx):
    order = crud.orders.require(id)
    token = secrets.token_urlsafe(32)
    crud.buyer_links.put({"id": hashlib.sha256(token.encode()).hexdigest(), "orderId": id, "expires": time.time() + 12 * 3600})
    log_event(ctx, "order.access_created", "order", id, f"Vue client ouverte pour {order['number']}")
    return {"token": token}

 
def access(authorization: str) -> dict:
    scheme, _, token = authorization.partition(" ")
    grant = crud.buyer_links.get(hashlib.sha256(token.encode()).hexdigest()) if scheme == "Bearer" else None
    if not grant or grant["expires"] <= time.time():
        raise HttpError(403, "invalid_access", "Le lien du panier a expiré ou est invalide.")
    return grant


def basket(o):
    return {"number": o["number"], "client": o["client"]["name"], "deliveryDate": o["deliveryDate"], "status": o["status"],
            "totalHt": o["totalHt"], "totalTtc": orders.order_total_ttc(o["lines"]),
            "lines": [{"id": l["id"], "name": l["productName"], "unit": l["unit"], "qty": l["qty"], "unitPrice": l["unitPrice"]} for l in o["lines"]]}


def products(grant, q, qty):
    order = crud.orders.require(grant["orderId"])
    levels = stock_levels()
    return [{**p, "available": deliverable(levels[p["id"]], order["deliveryDate"]),
             "price": pricing.price_for(order["clientId"], p["id"], qty)}
            for p in catalog.list_products(q=q, active="true")]


@transactional
def add_to_basket(id, body, ctx):
    order = crud.orders.require(id)
    if order["status"] != "draft":
        raise conflict("invalid_transition", "Ce panier est déjà validé.")
    if not body.unit:
        raise conflict("unit_required", "Précisez l'unité.")
    # A buyer selects only product and quantity. Prices and commercial overrides are staff-owned.
    saved = orders.add_line(ctx, id, {"productId": body.product_id, "qty": body.qty, "unit": body.unit, "substituteFor": body.substitute_for})
    return basket(saved)


@transactional
def remove_line(grant, line_id, ctx):
    id = grant["orderId"]
    if crud.orders.require(id)["status"] != "draft":
        raise conflict("invalid_transition", "Ce panier est déjà validé.")
    return basket(orders.delete_line(ctx, id, line_id))


def offer(grant, product_id, qty):
    order = crud.orders.require(grant["orderId"])
    offer = catalog.product_offer(product_id, qty, order["clientId"], order["deliveryDate"])
    return {"requiresCallback": offer["requiresCallback"],
            "alternatives": [{**p, "available": p["deliverable"], "price": p["quotedPrice"]} for p in offer["alternatives"]]}


def callback(grant, ctx, request_id):
    o = crud.orders.require(grant["orderId"])
    c = crud.clients.require(o["clientId"])
    return calls.record(ctx, {"turnId": o["id"] + "-" + request_id, "sessionId": o["id"], "transcript": c["name"], "reply": "",
                              "reason": f"Rappel demandé pour {o['number']}.", "checks": [o["id"]], "timings": {}})


def public_review(review):
    issues = [s if "livrables pour" in s or s == "Ajoutez au moins une ligne." else "L’équipe doit vérifier cette commande avant validation." for s in review["issues"]]
    return {**review, "issues": list(dict.fromkeys(issues))}
