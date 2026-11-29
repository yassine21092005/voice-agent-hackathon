"""Local assisted checkout. Every buyer operation derives its order from a short-lived bearer link."""
import asyncio
import time

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import StreamingResponse

from app.core.activity import bus
from app.core.errors import HttpError, conflict
from app.dependencies import CtxDep
from app.schemas.inputs import OrderLineInput, ReviewAcceptance
from app.schemas.views import BasketAccess, BuyerBasket, BuyerProduct, BuyerOffer, OrderReview, Ok
from app.services import buyer, orders

router = APIRouter(tags=["panier accompagné"])


@router.post("/api/orders/{id}/buyer-access", response_model=BasketAccess)
async def buyer_access(id: str, ctx: CtxDep):
    if ctx.actor != "user":
        raise HttpError(403, "staff_only", "Action réservée à l'équipe.")
    return buyer.issue(id, ctx)


def access(authorization: str = Header(default="")) -> dict:
    return buyer.access(authorization)


@router.get("/api/buyer/basket", response_model=BuyerBasket)
async def get_basket(grant: dict = Depends(access)):
    return buyer.basket(orders.order_detail(grant["orderId"]))


@router.get("/api/buyer/products", response_model=list[BuyerProduct])
async def buyer_products(q: str = "", qty: float = Query(1, gt=0, allow_inf_nan=False), grant: dict = Depends(access)):
    return buyer.products(grant, q, qty)


@router.post("/api/buyer/lines", response_model=BuyerBasket)
async def buyer_add(body: OrderLineInput, ctx: CtxDep, grant: dict = Depends(access)):
    return buyer.add_to_basket(grant["orderId"], body, ctx)


@router.delete("/api/buyer/lines/{line_id}", response_model=BuyerBasket)
async def buyer_remove(line_id: str, ctx: CtxDep, grant: dict = Depends(access)):
    return buyer.remove_line(grant, line_id, ctx)


@router.get("/api/buyer/offer/{id}", response_model=BuyerOffer)
async def buyer_offer(id: str, qty: float = Query(1, gt=0, allow_inf_nan=False), grant: dict = Depends(access)):
    return buyer.offer(grant, id, qty)


@router.post("/api/buyer/callback/{request_id}", response_model=Ok)
async def buyer_callback(request_id: str, ctx: CtxDep, grant: dict = Depends(access)):
    buyer.callback(grant, ctx, request_id)
    return {"ok": True}


@router.get("/api/buyer/review", response_model=OrderReview)
async def buyer_review(grant: dict = Depends(access)):
    review = orders.review_order(grant["orderId"])
    return buyer.public_review(review)


@router.post("/api/buyer/confirm", response_model=BuyerBasket)
async def buyer_confirm(body: ReviewAcceptance, ctx: CtxDep, grant: dict = Depends(access)):
    if not body.review_token:
        raise conflict("review_required", "Vérifiez le panier avant de le confirmer.")
    try:
        return buyer.basket(orders.confirm_order(ctx, grant["orderId"], body.review_token))
    except HttpError as e:
        if e.code == "review_blocked":
            raise conflict(e.code, "La disponibilité ou les conditions de la commande ont changé. Relisez le panier.") from None
        raise


@router.get("/api/buyer/stream")
async def buyer_stream(grant: dict = Depends(access)):
    async def events():
        queue = bus.subscribe()
        try:
            yield "event: ready\ndata: {}\n\n"
            while time.time() < grant["expires"]:
                try:
                    event = await asyncio.wait_for(queue.get(), 15)
                    own_order = event["entity"] == "order" and event["entityId"] == grant["orderId"]
                    stock_changed = event["entity"] in {"stock", "product"} or event["type"] in {
                        "order.confirmed", "order.delivered", "order.cancelled", "purchase_order.received"}
                    if own_order or stock_changed:
                        yield "event: change\ndata: {}\n\n"
                except TimeoutError:
                    yield ": ping\n\n"
        finally:
            bus.unsubscribe(queue)
    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control":"no-store"})
