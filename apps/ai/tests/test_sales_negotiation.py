"""The operational sales campaign can quote its approved pack without contacting a real buyer."""

from unittest.mock import AsyncMock

import pytest
from app.schemas import TextEvent
from app.services import campaigns
from app.tools import TOOLS, ToolContext, all_tools


def prospect():
    return campaigns.Call(client_id="client", name="Brasserie Test", type="restaurant", contact=None,
                          contact_role=None, sales_rep=None, preferences="", persona=None, reason="test",
                          orders90d=1, usual_qty=10, suggested_qty=10, price=12, offer_price=10, already_ordered=0)


@pytest.mark.parametrize("last", ["Vous pouvez faire mieux ?", "Non merci, je passe mon tour."])
async def test_campaign_floor_then_new_pack_then_close(monkeypatch, last):
    buyer = prospect()
    campaign = campaigns.Campaign(id="test", product={"id":"p","name":"Lot test","unit":"kg"},
                                  discount_pct=20, delivery_date="2026-11-25", at_risk=25, expires_at="2026-11-26",
                                  concurrency=1, calls=[buyer], reachable=1)
    erp = AsyncMock()
    erp.get.return_value = {"qty": 5, "price": 10.5, "total": 52.5, "discount": 15}
    monkeypatch.setattr(campaigns, "ErpClient", lambda *args: erp)
    monkeypatch.setattr(campaigns, "simulated_client", AsyncMock(side_effect=[
        "Allô ?", "Je vous écoute.", "C’est trop cher.", last,
    ]))
    finish = AsyncMock()
    monkeypatch.setattr(campaigns, "finish", finish)

    async def script(messages, **kwargs):
        yield TextEvent(delta="Bonjour, c’est Léa." if len(messages) == 1 else "Dix kilos à dix euros le kilo.")

    monkeypatch.setattr(campaigns, "run_agent", script)
    await campaigns.run_call(campaign, buyer)
    erp.get.assert_awaited_once()
    said = [line.text for line in buyer.transcript if line.who == "agent"]
    assert "5 kg" in said[-2] and "10,50 € par kilo" in said[-2] and "52,50 € HT" in said[-2]
    assert "rappeler" in said[-1] and "?" not in said[-1]
    assert finish.await_args.args[2] == "declined" and not buyer.confirmed
    assert "smaller_campaign_pack" not in {tool.name for tool in all_tools()}
    erp.post.assert_not_awaited()


async def test_changed_campaign_rate_requires_new_consent_before_drafting():
    buyer = prospect()
    erp = AsyncMock()
    erp.get.return_value = {"qty": 4, "price": 11, "total": 44, "discount": 10}
    ctx = ToolContext(erp=erp, actor="voice_agent", campaign={
        "call": buyer, "remaining": lambda: 10, "clientId": "client", "productId": "p", "unit": "kg",
        "deliveryDate": "2026-11-25", "discountPct": 20, "offerPrice": 10,
    })
    out = await TOOLS["place_campaign_order"].run({"quantity": 4}, ctx)
    assert out["offer"]["price"] == 11 and "accord" in out["error"]
    erp.post.assert_not_awaited()
