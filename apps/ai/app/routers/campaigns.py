"""/campaigns: outbound call campaigns run by parallel agents (services/campaigns.py). The web page polls GET /campaigns/{id}."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services import campaigns

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


class CampaignStart(BaseModel):
    product_id: str = Field(alias="productId")
    discount_pct: float = Field(15.0, alias="discountPct", ge=0, le=40)
    max_calls: int = Field(12, alias="maxCalls", ge=1, le=60)
    concurrency: int = Field(8, ge=1, le=20)
    minute: int = Field(840, ge=0, le=1439)
    daily_limit: int = Field(60, alias="dailyLimit", ge=1, le=120)


@router.post("")
async def start_campaign(body: CampaignStart) -> dict:
    """Start calling: Jev ranks the prospects, then `concurrency` agents call them in parallel."""
    c = await campaigns.start(body.product_id, body.discount_pct, body.max_calls, body.concurrency, body.minute, body.daily_limit)
    return c.view()


@router.get("")
async def list_campaigns() -> list[dict]:
    """Campaigns of this process, newest first (without transcripts)."""
    return [c.view(full=False) for c in sorted(campaigns.campaigns.values(), key=lambda c: -c.created_at)]


@router.get("/{campaign_id}")
async def get_campaign(campaign_id: str) -> dict:
    c = campaigns.campaigns.get(campaign_id)
    if not c:
        raise HTTPException(404, "Campagne inconnue (le service a peut-être redémarré)")
    return c.view()


@router.post("/{campaign_id}/stop")
async def stop_campaign(campaign_id: str) -> dict:
    if campaign_id not in campaigns.campaigns:
        raise HTTPException(404, "Campagne inconnue")
    return (await campaigns.stop(campaign_id)).view()
