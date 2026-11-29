"""
Order tools: build an order step by step (draft → lines → confirm), edit or cancel it, look at a client's
recent orders and repeat one. Business rules live in the ERP API.
"""

import asyncio

from typing import Literal

from pydantic import Field

from .erp import ErpError, enc, pick
from .history import without_none
from .registry import ToolArgs, ToolContext, tool

Unit = Literal["kg", "piece", "box", "dozen", "liter"]


class OrderLine(ToolArgs):
    product_id: str
    unit: Unit | None = Field(None, description="Unité du produit (kg, piece, box, dozen, liter) : l'ERP refuse une unité qui ne correspond pas")
    qty: float = Field(gt=0, description="Quantité dans l'unité du produit (kg, pièce, caisse…)")
    note: str | None = Field(None, description="ex. « livrer avant 7 h », « bien mûr »")
    substitute_for: str | None = Field(None, description="productId remplacé, si c'est une substitution")

    def to_erp(self) -> dict:
        return self.model_dump(by_alias=True, exclude_none=True)


def summarize_order(o: dict) -> dict:
    """What the model gets back after any order operation: short, with line ids for later edits."""
    return {
        **pick(o, "id", "number", "status", "clientId"),
        "client": (o.get("client") or {}).get("name"),
        **pick(o, "deliveryDate", "totalHt"),
        "lines": [
            {
                "lineId": line["id"],
                **pick(line, "productId", "productName", "qty", "unit", "unitPrice", "available"),
                **({"note": line["note"]} if line.get("note") else {}),
            }
            for line in o["lines"]
        ],
        "warnings": o.get("warnings") or [],
    }


async def create_draft(ctx: ToolContext, client_id: str, delivery_date: str | None, lines: list[OrderLine] | None, note: str | None) -> dict:
    """POST /api/orders (shared by create_draft_order and repeat_order). Returns the ERP's order detail."""
    body = {
        "clientId": client_id,
        "deliveryDate": delivery_date,
        "lines": [line.to_erp() for line in lines] if lines is not None else None,
        "note": note,
        "source": "voice_agent" if ctx.actor == "voice_agent" else "web",
    }
    return await ctx.erp.post("/api/orders", without_none(body))


@tool
async def create_draft_order(
    ctx: ToolContext,
    client_id: str,
    delivery_date: str | None = Field(None, description="YYYY-MM-DD, optionnel"),
    lines: list[OrderLine] | None = None,
    note: str | None = None,
) -> dict:
    """
    Crée une pré-commande (brouillon) pour un client, avec ou sans lignes. Prix résolus par l'ERP (prix client > catalogue).
    Create a draft order. Delivery date defaults to the client's next delivery day.
    """
    return summarize_order(await create_draft(ctx, client_id, delivery_date, lines, note))


@tool
async def add_order_line(
    ctx: ToolContext,
    order_id: str,
    product_id: str,
    unit: Unit | None = None,
    qty: float = Field(gt=0, description="Quantité dans l'unité du produit (kg, pièce, caisse…)"),
    note: str | None = Field(None, description="ex. « livrer avant 7 h », « bien mûr »"),
    substitute_for: str | None = Field(None, description="productId remplacé, si c'est une substitution"),
) -> dict:
    """Ajoute une ligne au brouillon. Add a line to an order."""
    line = OrderLine(product_id=product_id, unit=unit, qty=qty, note=note, substitute_for=substitute_for)
    return summarize_order(await ctx.erp.post(f"/api/orders/{enc(order_id)}/lines", line.to_erp()))


@tool
async def update_order_line(
    ctx: ToolContext,
    order_id: str,
    line_id: str = Field(description="lineId d'une ligne de la commande (renvoyé par create_draft_order, add_order_line, get_order…), ex. lin_ab12cd34"),
    quantity: float | None = Field(None, description="Nouvelle quantité, dans l'unité du produit"),
    note: str | None = Field(None, description="Nouvelle note de ligne"),
) -> dict:
    """
    Change la quantité et/ou la note d'une ligne d'une commande brouillon ou confirmée (changement d'avis du client).
    Donne au moins quantity ou note. Modify the quantity and/or note of an order line.
    """
    if quantity is None and note is None:
        raise ValueError("Précise la nouvelle quantité (quantity) ou la nouvelle note (note)")
    body = without_none({"qty": quantity, "note": note})
    return summarize_order(await ctx.erp.patch(f"/api/orders/{enc(order_id)}/lines/{enc(line_id)}", body))


@tool
async def remove_order_line(ctx: ToolContext, order_id: str, line_id: str = Field(description="lineId de la ligne à retirer, ex. lin_ab12cd34")) -> dict:
    """
    Retire une ligne d'une commande brouillon ou confirmée (le client ne veut plus ce produit).
    Remove a line from an order.
    """
    return summarize_order(await ctx.erp.delete(f"/api/orders/{enc(order_id)}/lines/{enc(line_id)}"))


@tool
async def cancel_order(ctx: ToolContext, order_id: str) -> dict:
    """
    Annule une commande (brouillon, confirmée ou préparée) et libère le stock réservé. Seulement si le client le demande
    clairement, ou pour supprimer un brouillon créé par erreur. Cancel an order.
    """
    return summarize_order(await ctx.erp.post(f"/api/orders/{enc(order_id)}/cancel"))


def spoken_line(line: dict) -> str:
    """"Rascasse rouge de roche 3.5 kg" (one short string per line keeps get_recent_orders small)."""
    qty = line["qty"]
    return f"{line['productName']} {int(qty) if float(qty).is_integer() else qty} {line['unit']}"


@tool
async def get_recent_orders(
    ctx: ToolContext,
    client_id: str,
    limit: int | None = Field(None, description="Nombre de commandes (1 à 10, défaut 5), les plus récentes d'abord (date de livraison)"),
) -> list[dict]:
    """
    Dernières commandes d'un client : id, numéro, date de livraison, statut, lignes résumées (« Rascasse 3.5 kg »), total.
    À utiliser pour « comme d'habitude », « la même chose que mardi », ou pour voir s'il a déjà une commande pour demain.
    Recent orders of a client with a one-line summary of each line.
    """
    n = max(1, min(int(limit or 5), 10))
    summaries = await ctx.erp.get("/api/orders", {"clientId": client_id, "limit": n})
    details = await asyncio.gather(*(ctx.erp.get(f"/api/orders/{enc(s['id'])}") for s in summaries[:n]))
    return [
        {
            **pick(o, "id", "number", "status", "deliveryDate", "totalHt"),
            "lines": [spoken_line(line) for line in o["lines"]],
        }
        for o in details
    ]


@tool
async def repeat_order(
    ctx: ToolContext,
    order_id: str = Field(description="Commande à reproduire (id renvoyé par get_recent_orders)"),
    delivery_date: str | None = Field(None, description="YYYY-MM-DD, optionnel : sinon prochain jour de livraison du client"),
) -> dict:
    """
    Crée un NOUVEAU brouillon avec les mêmes lignes qu'une commande passée (mêmes produits, mêmes quantités), pour le même client.
    Les prix sont recalculés par l'ERP ; les produits devenus inactifs sont écartés et listés dans « skipped ».
    Vérifie ensuite le stock des lignes et relis la commande au client avant de confirmer. Repeat a past order as a new draft.
    """
    source = await ctx.erp.get(f"/api/orders/{enc(order_id)}")
    lines = [OrderLine(product_id=ln["productId"], unit=ln.get("unit"), qty=ln["qty"], note=ln.get("note")) for ln in source["lines"]]
    note = f"Reprise de {source['number']}"
    skipped: list[dict] = []
    try:
        draft = await create_draft(ctx, source["clientId"], delivery_date, lines, note)
    except ErpError:
        # One line was refused (e.g. product no longer active): create the draft, then add the lines one by one.
        draft = await create_draft(ctx, source["clientId"], delivery_date, [], note)
        for ln, src in zip(lines, source["lines"], strict=True):
            try:
                draft = await ctx.erp.post(f"/api/orders/{enc(draft['id'])}/lines", ln.to_erp())
            except ErpError as e:
                skipped.append({"product": src["productName"], "reason": str(e)})
    return {**summarize_order(draft), "repeatedFrom": source["number"], **({"skipped": skipped} if skipped else {})}


@tool
async def review_order(ctx: ToolContext, order_id: str) -> dict:
    """Vérifie le brouillon et fournit la relecture exacte avant l'accord du client."""
    return await ctx.erp.get(f"/api/orders/{enc(order_id)}/review")


@tool
async def confirm_order(ctx: ToolContext, order_id: str) -> dict:
    """Valide uniquement après relecture et accord explicite sur le tour suivant."""
    if not ctx.accepted_review or ctx.accepted_review["orderId"] != order_id:
        raise ValueError("Accord manquant. Relisez la commande puis attendez la réponse du client.")
    return summarize_order(await ctx.erp.post(f"/api/orders/{enc(order_id)}/confirm", {"reviewToken": ctx.accepted_review["reviewToken"]}))


@tool
async def get_order(ctx: ToolContext, order_id: str) -> dict:
    """Détail d'une commande (lignes, statut, total, alertes). Order detail."""
    order = summarize_order(await ctx.erp.get(f"/api/orders/{enc(order_id)}"))
    if ctx.order_id == order_id:
        ctx.linked_order = order
    return order
