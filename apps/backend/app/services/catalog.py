"""Catalogue reads: products (with stock), alternatives, suppliers."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

from app import crud
from app.core.config import DATA_DIR
from app.core.activity import today
from app.core.db import Doc
from app.core.listing import Key, ListQuery, apply_sort, count_by, respond, sort_rows, split_set
from app.core.utils import add_days, cmp, collate_key, normalize, round2, round3, sort_by
from app.services import clients, pricing, purchasing
from app.services.search import search
from app.services.orders import orders_newest_first, requires_callback
from app.services.stock import deliverable, list_movements, stock_levels
from app.services.supplier_events import supplier_history


def _product_summary(p: Doc, levels: dict[str, Doc]) -> Doc:
    level = levels.get(p["id"])
    return {
        **p,
        "available": level["available"] if level else 0,
        "onHand": level["onHand"] if level else 0,
        **({"nextExpiry": level["nextExpiry"]} if level and level.get("nextExpiry") else {}),
    }


PRODUCT_SORTS: dict[str, Key] = {
    "name": lambda p: collate_key(p["name"]),
    "sku": lambda p: p["sku"],
    "category": lambda p: p["category"],
    "tags": lambda p: ",".join(p.get("tags") or []),
    "price": lambda p: p["price"],
    "cost": lambda p: p["cost"],
    "margin": lambda p: (p["price"] - p["cost"]) / p["price"] if p["price"] > 0 else 0,
    "available": lambda p: stock_levels().get(p["id"], {}).get("available", 0),
    "expiry": lambda p: stock_levels().get(p["id"], {}).get("nextExpiry"),
}


def list_products(lq: ListQuery | None = None, q: str | None = None, category: str | None = None, tag: str | None = None,
                  active: str | None = None, available_only: bool = False) -> list[Doc] | Doc:  # fmt: skip
    """GET /api/products — by name. Envelope extras: counts per category (ignoring `category`)."""
    lq = lq or ListQuery()
    levels = stock_levels()
    nq = normalize(q) if q else None
    hits = search(q, ["product"], len(crud.products.rows)) if q else []
    threshold = max(35, hits[0]["score"] - 18) if hits else 35
    matches = {r["id"]: r["score"] for r in hits if r["score"] >= threshold}
    categories = split_set(category)
    base = crud.products.filter(
        lambda p: (not tag or tag in (p.get("tags") or []))
        and (active is None or p["active"] == (active in ("true", "1")))
        and (not available_only or (p["active"] and deliverable(levels.get(p["id"], {}), today()) > 0))
        and (not nq or p["id"] in matches or nq in normalize(f"{p['name']} {p['sku']} {' '.join(p['aliases'])} {p.get('origin') or ''}"))
    )
    base = sort_rows(base, PRODUCT_SORTS["name"])
    if hits:
        base.sort(key=lambda p: -matches.get(p["id"], 0))
    rows = [p for p in base if p["category"] in categories] if categories else base
    rows = apply_sort(rows, lq, PRODUCT_SORTS)
    return respond(rows, lq, lambda p: _product_summary(p, levels), lambda: {"counts": count_by(base, lambda p: p["category"])})


def product_detail(id: str) -> Doc:
    p = crud.products.require(id)
    levels = stock_levels()
    since = add_days(today(), -30)
    qty = revenue = 0.0
    for o in orders_newest_first():  # newest delivery first: stop at the 30-day window
        if o["deliveryDate"] <= since:
            break
        if o["status"] in ("draft", "cancelled") or o["deliveryDate"] > today():
            continue
        for l in o["lines"]:
            if l["productId"] != id:
                continue
            q = l["preparedQty"] if l.get("preparedQty") is not None else l["qty"]
            qty += q
            revenue += q * l["unitPrice"]
    supplier_prices = []
    for sp in crud.supplier_prices.filter(lambda sp: sp["productId"] == id):
        s = crud.suppliers.get(sp["supplierId"])
        supplier_prices.append({**sp, "supplierName": s["name"] if s else "?"})
    return {
        **_product_summary(p, levels),
        "stock": levels[id],
        "supplierPrices": sort_by(supplier_prices, lambda a, b: cmp(a["price"], b["price"])),
        "movements": list_movements(id, 30),
        "sales30d": {"qty": round3(qty), "revenue": round2(revenue)},
    }


@lru_cache(maxsize=4)
def _usual_substitutes(path: Path, modified: int) -> dict[str, str]:
    return dict(re.findall(r"\((prd_\w+)\)\s*→[^\n]+?\((prd_\w+)\)", path.read_text(encoding="utf-8")))


def product_offer(id: str, qty: float, client_id: str | None = None, delivery_date: str | None = None) -> Doc:
    original = crud.products.require(id)
    client = crud.clients.require(client_id) if client_id else {}
    date = delivery_date or (clients.next_delivery_date(client) if client else today())
    levels = stock_levels()

    def quote(p: Doc) -> float:
        return pricing.price_for(client_id, p["id"], qty) if client_id else p["price"]

    price = quote(original)
    available = deliverable(levels.get(id, {}), date) if original["active"] else 0
    callback = requires_callback(client)
    glossary = DATA_DIR / "context" / "03-glossaire-produits.md"
    usual = _usual_substitutes(glossary, glossary.stat().st_mtime_ns).get(id) if glossary.is_file() else None
    require_boneless = "sans aretes uniquement" in normalize(client.get("preferences") or "")
    ranked = []
    for p in crud.products.rows.values():
        if callback or p["id"] == id or not p["active"] or p["category"] != original["category"] or p["unit"] != original["unit"]:
            continue
        if require_boneless and "sans aretes" not in normalize(" ".join([p["name"], *p.get("tags", [])])):
            continue
        supply = deliverable(levels.get(p["id"], {}), date)
        if supply < qty:
            continue
        quoted = quote(p)
        same_caliber = bool(p.get("caliber") and p["caliber"] == original.get("caliber"))
        same_origin = bool(p.get("origin") and p["origin"] == original.get("origin"))
        shared = len(set(original.get("tags", [])) & set(p.get("tags", [])))
        rank = (p["id"] != usual, not same_caliber, -shared, not same_origin, abs(quoted - price), p["sku"])
        why = "Remplacement habituel" if p["id"] == usual else "Même famille"
        if same_caliber:
            why += ", même calibre"
        if same_origin:
            why += ", même origine"
        ranked.append((rank, {**_product_summary(p, levels), "deliverable": supply, "quotedPrice": quoted, "reason": why}))
    ranked.sort(key=lambda item: item[0])
    return {"productId": id, "name": original["name"], "unit": original["unit"], "deliveryDate": date,
            "requested": qty, "deliverable": available, "quotedPrice": price, "requiresCallback": callback,
            "alternatives": [item for _, item in ranked[:2]]}


def alternatives(id: str, qty: float = 1, client_id: str | None = None, delivery_date: str | None = None) -> list[Doc]:
    return product_offer(id, qty, client_id, delivery_date)["alternatives"]


SUPPLIER_SORTS: dict[str, Key] = {
    "name": lambda s: collate_key(s["name"]),
    "city": lambda s: collate_key(s["city"]) if s.get("city") else None,
    "tags": lambda s: ",".join(s.get("tags") or []),
    "lead": lambda s: s["leadTimeDays"],
    "terms": lambda s: s["paymentTermsDays"],
    "min": lambda s: s["minOrderAmount"],
}


def list_suppliers(lq: ListQuery | None = None, tag: str | None = None, q: str | None = None, category: str | None = None) -> list[Doc] | Doc:
    """GET /api/suppliers — by name."""
    lq = lq or ListQuery()
    nq = normalize(q) if q else None
    suppliers = crud.suppliers.filter(
        lambda s: (not tag or tag in (s.get("tags") or []))
        and (not category or category in s["categories"])
        and (not nq or nq in normalize(f"{s['name']} {s['city']} {' '.join(c['name'] for c in s['contacts'])}"))
    )
    return respond(apply_sort(sort_rows(suppliers, SUPPLIER_SORTS["name"]), lq, SUPPLIER_SORTS), lq)


def supplier_detail(id: str) -> Doc:
    s = crud.suppliers.require(id)
    prices = []
    for sp in crud.supplier_prices.filter(lambda sp: sp["supplierId"] == id):
        p = crud.products.get(sp["productId"])
        prices.append({**sp, "productName": p["name"] if p else "?", "unit": p["unit"] if p else ""})
    pos = [po for po in purchasing.pos_newest_first() if po["supplierId"] == id]
    stats = {"count": len(pos), "openCount": 0, "openTotal": 0.0, "draftCount": 0, "doneCount": 0, "doneTotal": 0.0}
    for po in pos:
        if po["status"] in ("sent", "partially_received"):
            stats["openCount"] += 1
            stats["openTotal"] += po["totalHt"]
        if po["status"] == "draft":
            stats["draftCount"] += 1
        elif po["status"] != "cancelled":
            stats["doneCount"] += 1
            stats["doneTotal"] += po["totalHt"]
    stats["openTotal"], stats["doneTotal"] = round2(stats["openTotal"]), round2(stats["doneTotal"])
    return {
        **s,
        **supplier_history(id),
        "prices": prices,
        "purchaseOrders": [purchasing.po_summary(po) for po in pos[:60]],
        "purchaseStats": stats,
    }
