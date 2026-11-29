"""/api/campaigns: what stock to clear tonight and who to call for it (the AI service runs the calls)."""

from fastapi import APIRouter, Query

from app.services import campaigns
from app.dependencies import CtxDep
from app.schemas.campaigns import ContactClaim, ContactResult, Eligibility, Option, RehearsalPlan

router = APIRouter(prefix="/api/campaigns", tags=["campaigns"])


@router.post("/contacts", response_model=Eligibility)
async def claim(body: ContactClaim, ctx: CtxDep):
    return campaigns.contact_slot(ctx, body.key, body.client_id, body.product_id, body.minute, body.per_lot, body.per_day)


@router.post("/contacts/outcome", response_model=Eligibility)
async def outcome(body: ContactResult, ctx: CtxDep):
    return campaigns.contact_outcome(ctx, body.key, body.outcome)


@router.get("/rehearsal-plan", response_model=RehearsalPlan)
async def rehearsal_plan(product_id: str = Query(alias="productId"), ceiling: float = Query(15, ge=0, le=40),
                         markup: float = Query(3, ge=3, le=50), limit: int = Query(12, ge=1, le=60),
                         opening: float = Query(0, ge=0, le=40)):
    from app.core.errors import bad_request
    if opening > ceiling:
        raise bad_request("discount_range", "La remise de départ dépasse le plafond.")
    return campaigns.rehearsal_plan(product_id, ceiling, markup, limit, opening)


@router.get("/pack", response_model=Option | None)
async def campaign_pack(client_id: str = Query(alias="clientId"), product_id: str = Query(alias="productId"),
                        quantity: float = Query(gt=0), delivery_date: str = Query(alias="deliveryDate", pattern=r"^\d{4}-\d{2}-\d{2}$"),
                        discount_pct: float = Query(alias="discountPct", ge=0, le=40), smaller: bool = False):
    return campaigns.campaign_pack(client_id, product_id, quantity, delivery_date, discount_pct, smaller)


@router.get("/opportunities")
async def campaign_opportunities():
    """Products whose free stock expires within 48 h, biggest value at risk first."""
    return campaigns.opportunities()


@router.get("/targets")
async def campaign_targets(
    product_id: str = Query(alias="productId"),
    discount_pct: float = Query(15.0, alias="discountPct", ge=0, le=40),
    limit: int = Query(20, ge=1, le=100),
    delivery_date: str | None = Query(None, alias="deliveryDate", pattern=r"^\d{4}-\d{2}-\d{2}$"),
):
    """Clients to call for one product, with their usual quantity and tonight's campaign price."""
    return campaigns.targets(product_id, discount_pct, limit, delivery_date)
