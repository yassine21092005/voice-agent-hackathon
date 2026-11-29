"""Read-only tools: find things, look at a client, check stock and prices, suggest substitutes."""

import asyncio
from typing import Literal

from pydantic import Field

from .erp import enc, pick
from .history import compact_event
from .registry import ToolContext, tool


@tool
async def search(
    ctx: ToolContext,
    query: str = Field(description="Ce que l'utilisateur a dit, ex. un nom de client approximatif (« bistrot du port »), un produit tel que dit, « CMD-2026-000123 »"),
    types: list[Literal["client", "product", "supplier", "order"]] | None = Field(
        None, description="Optionnel : restreindre les types"
    ),
) -> list[dict]:
    """
    Recherche floue (accents, fautes, surnoms de produits) dans l'ERP : clients, produits, fournisseurs, commandes.
    Le score (0-100) dit la confiance : plusieurs résultats proches = ambigu, demande lequel.
    Fuzzy search for clients/products/suppliers/orders. Returns ids to use with the other tools.
    """
    results = await ctx.erp.get("/api/search", {"q": query, "types": ",".join(types) if types else None})
    return [{**pick(r, "type", "id", "label", "sublabel"), "score": round(r.get("score") or 0)} for r in results[:8]]


CLIENT_FIELDS = ("id", "name", "type", "status", "city", "deliveryDays", "paymentTermsDays", "creditLimit", "outstanding", "overdue", "contacts", "preferences")  # fmt: skip


@tool
async def get_client(ctx: ToolContext, client_id: str = Field(description="ex. cli_0012")) -> dict:
    """
    Fiche client : statut, conditions, encours, préférences, notes des commerciaux, « l'habituel » (ce qu'il commande d'habitude),
    problèmes ouverts et 5 derniers événements de l'historique (get_client_history pour tout l'historique).
    Client detail incl. usual basket, notes, open issues and latest history events.
    """
    c = await ctx.erp.get(f"/api/clients/{enc(client_id)}")
    stats = c.get("eventStats")
    return {
        **pick(c, *CLIENT_FIELDS),
        "notes": [f"{n['at'][:10]} {n['author']} : {n['text']}" for n in c["notes"][-5:]],
        "usual": [
            pick(u, "productId", "productName", "unit", "avgQty", "lastQty") for u in c["usual"][:10]
        ],
        **pick(c, "openIssues"),
        **({"history": pick(stats, "total", "since", "complaints12m", "returns12m")} if stats else {}),
        "recentEvents": [compact_event(e) for e in (c.get("recentEvents") or [])[:5]],
        "recentOrders": [
            pick(o, "id", "number", "status", "deliveryDate", "totalHt") for o in c["recentOrders"][:5]
        ],
    }


@tool
async def get_product_stock(ctx: ToolContext, product_id: str, qty: float = Field(1, gt=0),
                            client_id: str | None = None, delivery_date: str | None = None) -> dict:
    """Stock livrable, tarif client si identifié, deux remplaçants possibles pour cette quantité et cette date. Utiliser aussi en rupture."""
    if ctx.order_id:
        if ctx.linked_order is None:
            ctx.linked_order = await ctx.erp.get(f"/api/orders/{enc(ctx.order_id)}")
        client_id, delivery_date = ctx.linked_order["clientId"], ctx.linked_order["deliveryDate"]
    offer = await ctx.erp.get(f"/api/products/{enc(product_id)}/offer",
                              {"qty": qty, "clientId": client_id, "deliveryDate": delivery_date})
    return {**pick(offer, "productId", "name", "unit", "deliverable", "requested", "quotedPrice", "requiresCallback", "deliveryDate"),
            "available": offer["deliverable"],
            "alternatives": [pick(p, "id", "name", "unit", "quotedPrice", "deliverable", "reason") for p in offer["alternatives"]]}


@tool
async def find_alternatives(ctx: ToolContext, product_id: str, qty: float = Field(1, gt=0),
                            client_id: str | None = None, delivery_date: str | None = None) -> dict:
    """Deux alternatives livrables et justifiées ou rappel nécessaire. Pour un autre volume ou une autre date."""
    return await get_product_stock.fn(ctx, product_id, qty, client_id, delivery_date)


@tool
async def get_price(
    ctx: ToolContext,
    client_id: str = Field(description="ex. cli_0012"),
    product_id: str = Field(description="ex. prd_0042"),
    qty: float | None = Field(None, description="Quantité (défaut 1) : certaines règles dépendent du volume"),
) -> dict:
    """
    Prix de vente d'un produit pour un client (HT, par unité), tel qu'une ligne de commande le recevrait : prix négocié > règle de prix
    (groupe de clients, groupe/catégorie de produits, quantité minimale) > prix catalogue, avec l'explication. À utiliser pour annoncer un prix.
    Resolved sell price for a client and quantity, with a French explanation.
    """
    return await resolve_price(ctx, client_id, product_id, qty)


async def resolve_price(ctx: ToolContext, client_id: str, product_id: str, qty: float | None = None) -> dict:
    """GET /api/prices/resolve, trimmed (shared by get_price and check_product)."""
    query = {"clientId": client_id, "productId": product_id, "qty": format_number(qty) if qty else None}
    r = await ctx.erp.get("/api/prices/resolve", query)
    # A volume rule that would give a better price: worth telling the client.
    volume = next(
        (
            c
            for c in r["candidates"]
            if c.get("source") == "rule" and (c.get("reason") or "").startswith("à partir de") and c["price"] < r["price"]
        ),
        None,
    )
    return {
        **pick(r, "price", "listPrice", "source", "explanation"),
        **({"betterPriceWithVolume": f"{format_number(volume['price'])} € {volume['reason']}"} if volume else {}),
    }


# check_product: candidates whose search score (0-100) is within SCORE_GAP of the best one are "plausible".
SCORE_GAP = 20
SCORE_MIN = 50
MAX_CANDIDATES = 3


@tool
async def check_product(
    ctx: ToolContext,
    query: str = Field(description="Le produit tel que dit au téléphone, ex. « le loup », « saint-pierre », « rascasse »"),
    client_id: str | None = Field(None, description="Si connu : ajoute le prix de CE client (négocié / règles)"),
    quantity: float | None = Field(None, description="Quantité demandée : sert à détecter un stock insuffisant et au prix de volume"),
) -> dict:
    """
    UN SEUL appel pour vérifier un produit demandé : recherche floue, puis stock disponible, arrivages, prix du client
    et, si le stock est insuffisant, produits de remplacement. À préférer à search + get_product_stock + get_price.
    Si « ambiguous » est vrai, plusieurs produits correspondent : pose UNE question au client avant d'ajouter une ligne.
    Les remplaçants ne se proposent qu'avec l'accord du client (voir ses préférences). One-call stock / price / alternatives check.
    """
    found = await ctx.erp.get("/api/search", {"q": query, "types": "product"})
    best = found[0]["score"] if found else 0
    hits = [r for r in found if r["score"] >= max(best - SCORE_GAP, SCORE_MIN)][:MAX_CANDIDATES]

    async def look(hit: dict) -> dict:
        jobs = [ctx.erp.get(f"/api/products/{enc(hit['id'])}")]
        if client_id:
            jobs.append(resolve_price(ctx, client_id, hit["id"], quantity))
        detail, *rest = await asyncio.gather(*jobs)  # stock and price at the same time
        price = rest[0] if rest else None
        stock = detail.get("stock") or {}
        short = detail["available"] < (quantity or 0.001)
        return {
            **pick(detail, "id", "name", "unit", "caliber", "origin"),
            "available": max(detail["available"], 0),  # the ERP goes negative when over-reserved: say "none", not "-4 kg"
            **pick(stock, "incoming"),
            **pick(detail, "nextExpiry"),
            "short": short,
            **({"clientPrice": price} if price else {"listPrice": detail["price"]}),
        }

    products = list(await asyncio.gather(*(look(h) for h in hits)))
    # Alternatives: only for a short product, and only when the match is clear (otherwise the first job is the question).
    # The ERP's offer: deliverable for THIS quantity and date, same family and unit, at most two, each with its reason;
    # requiresCallback when the client's sheet forbids substitutions (then propose nothing).
    if len(products) == 1 and products[0]["short"]:
        offer = await ctx.erp.get(f"/api/products/{enc(products[0]['id'])}/offer", {"qty": quantity or 1, "clientId": client_id})
        products[0]["requested"] = offer["requested"]
        products[0]["deliverable"] = offer["deliverable"]
        if offer.get("requiresCallback"):
            products[0]["requiresCallback"] = True
        products[0]["alternatives"] = [pick(a, "id", "name", "unit", "quotedPrice", "deliverable", "reason") for a in offer["alternatives"]]
    return {
        "query": query,
        "ambiguous": len(products) > 1,
        "products": products,
        **({} if products else {"message": "Aucun produit ne correspond"}),
    }


def format_number(n: float) -> str:
    """5.0 → "5", 2.5 → "2.5" (like JavaScript's String(number))."""
    return str(int(n)) if float(n).is_integer() else str(n)
