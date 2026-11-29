"""Outbound campaign tools: only offered to the agent of a campaign call (services/campaigns.py), never inbound.

    place_campaign_order  the client said yes to the offer: a draft at TONIGHT'S campaign price, for that quantity
    end_call              the call is over: outcome + one-line summary, written to the client's history in the ERP

The offer itself (product, price, date, what is left) is in ctx.campaign, set by the campaign runner: the model cannot
change the price or sell another product through these tools.
"""

from typing import Literal

from pydantic import Field

from app.schemas.studio import Offer

from .erp import enc
from .history import without_none
from .orders import summarize_order
from .registry import ToolContext, tool

# confirm_order is in the list for the service only: the loop never shows it to the model (it confirms on the "yes").
CAMPAIGN_TOOLS = ("place_campaign_order", "review_order", "confirm_order", "end_call", "request_callback")
OUTCOME_FR = {"sold": "vendu", "declined": "refus", "callback": "à rappeler", "no_answer": "pas de décision", "opposition":"opposition", "mauvais numéro":"mauvais numéro"}


def _campaign(ctx: ToolContext) -> dict:
    if not ctx.campaign:
        raise ValueError("Aucun appel de campagne en cours")
    return ctx.campaign


@tool
async def rehearsal_offers(ctx: ToolContext, product_id: str, ceiling: float, opening: float = 0,
                           markup: float = 3, limit: int = 12) -> dict:
    """Lit les offres autorisées de l’ERP pour un entraînement. Ne crée aucune commande."""
    return await ctx.erp.get("/api/campaigns/rehearsal-plan", {"productId":product_id, "ceiling":ceiling,
                             "opening":opening, "markup":markup, "limit":limit})


async def pack_quote(ctx: ToolContext, quantity: float, *, smaller: bool = False):
    c = _campaign(ctx)
    return await ctx.erp.get("/api/campaigns/pack", {
        "clientId": c["clientId"], "productId": c["productId"], "deliveryDate": c["deliveryDate"],
        "discountPct": c["discountPct"], "quantity": quantity, "smaller": str(smaller).lower(),
    })


@tool
async def smaller_campaign_pack(ctx: ToolContext) -> dict:
    """Calcule un format moins cher au total pour cet appel, une seule fois."""
    c = _campaign(ctx)
    call = c["call"]
    if call.offered_smaller:
        return {"available": False}
    call.offered_smaller = True
    qty = call.qty or call.suggested_qty
    quote = await pack_quote(ctx, qty, smaller=True)
    if not quote or quote["total"] >= round(qty * call.offer_price, 2) or quote["qty"] > c["remaining"]():
        return {"available": False}
    call.quoted_pack = Offer(**quote)
    call.offer_price = c["offerPrice"] = quote["price"]
    return {"available": True, "offer": quote}


@tool
async def place_campaign_order(
    ctx: ToolContext,
    quantity: float = Field(gt=0, description="Quantité acceptée par le client, dans l'unité du produit (kg…)"),
    po_number: str | None = Field(None, description="Numéro de bon de commande donné par le client (hôtels, cantines), s'il en a un"),
) -> dict:
    """
    Le client accepte l'offre de ce soir : crée (ou corrige) le brouillon au PRIX DE CAMPAGNE pour cette quantité,
    livraison demain. Ensuite appelle review_order : le service relit la commande au client et la confirme à son « oui ».
    Si la quantité dépasse ce qui reste sur le lot, la réponse dit combien il reste : propose ce chiffre.
    """
    c = _campaign(ctx)
    call = c["call"]
    remaining = c["remaining"]()
    if remaining <= 0:
        return {"error": "Le lot vient d'être entièrement vendu par les autres appels.", "remaining": 0}
    if quantity > remaining + 1e-9:
        return {"error": f"Il ne reste que {remaining:g} {c['unit']} sur ce lot.", "remaining": remaining}
    quote = await pack_quote(ctx, quantity)
    if not quote:
        return {"error": "Ce format ou ce prix n’est plus disponible. Aucune commande validée."}
    if quote["price"] != c["offerPrice"]:
        call.quoted_pack = Offer(**quote)
        call.offer_price = c["offerPrice"] = quote["price"]
        return {"error": "Le tarif pour cette quantité a changé. Annonce le nouveau total et attends son accord.", "offer": quote}
    note = f"Campagne fin de lot -{c['discountPct']:g} % ({c['campaignId']})" + (f" · Bon n° {po_number}" if po_number else "")
    if call.order_id and call.line_id:
        if po_number:
            await ctx.erp.patch(f"/api/orders/{enc(call.order_id)}", {"note": note})
        order = await ctx.erp.patch(f"/api/orders/{enc(call.order_id)}/lines/{enc(call.line_id)}",
                                    {"qty": quantity, "unitPrice": c["offerPrice"]})
    else:
        body = {
            "clientId": c["clientId"], "deliveryDate": c["deliveryDate"], "note": note, "source": "voice_agent",
            "lines": [{"productId": c["productId"], "unit": c["unit"], "qty": quantity, "unitPrice": c["offerPrice"], "note": note}],
        }  # fmt: skip
        order = await ctx.erp.post("/api/orders", without_none(body))
        call.order_id, call.line_id = order["id"], order["lines"][0]["id"]
    call.qty = quantity
    summary = summarize_order(order)
    # "expiring_soon" points at the oldest lot (FEFO), which a reviewed order skips at delivery: noise for this call.
    summary["warnings"] = [w for w in summary["warnings"] if w.get("code") != "expiring_soon"]
    return {**summary, "offerPrice": c["offerPrice"], "remainingAfter": round(remaining - quantity, 3)}


@tool
async def end_call(
    ctx: ToolContext,
    outcome: Literal["sold", "declined", "callback", "no_answer", "opposition", "mauvais numéro"] = Field(
        description="sold = commande confirmée ; declined = refus ; callback = veut qu'on le rappelle / qu'un commercial passe ; no_answer = pas de décision"
    ),
    summary: str = Field(description="Une phrase en français : ce que le client a dit (raison du refus, besoin, rappel souhaité…)"),
) -> dict:
    """Termine l'appel (APRÈS ta phrase d'au revoir) : enregistre le résultat dans l'historique du client."""
    c = _campaign(ctx)
    call = c["call"]
    call.outcome = "sold" if call.confirmed else ("declined" if outcome == "sold" else outcome)
    call.summary = summary[:400]
    event = {
        "type": "call", "channel": "voice_agent", "author": "Agent de campagne (IA)", "severity": None,
        "title": f"Campagne {c['productName']} -{c['discountPct']:g} % : {OUTCOME_FR[call.outcome]}",
        "description": summary[:1000], "productIds": [c["productId"]], "orderId": call.order_id,
    }  # fmt: skip
    try:
        await ctx.erp.post(f"/api/clients/{enc(c['clientId'])}/events", without_none(event))
    except Exception as e:  # the outcome is kept in the campaign even if the ERP refuses the history line
        print(f"[campaign] historique non enregistré : {e}", flush=True)
    return {"ended": True, "outcome": call.outcome}
