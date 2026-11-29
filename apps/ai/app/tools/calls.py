import uuid

from .registry import ToolContext, tool


@tool
async def request_callback(ctx: ToolContext, reason: str, contact: str = "", order_id: str = "") -> dict:
    """Enregistre un rappel dans la file d'Yves. Inclure établissement/contact connu, commande et motif. Ne promet pas d'heure."""
    turn_id = str(uuid.uuid4())
    saved = await ctx.erp.post("/api/calls", {"turnId": turn_id, "sessionId": ctx.session_id or turn_id,
        "transcript": contact, "reason": reason[:1000], "reply": "", "checks": [order_id] if order_id else [], "timings": {}})
    return {"queued": True, "reference": saved["id"]}


@tool
async def record_voice_turn(ctx: ToolContext, record: dict) -> dict:
    """Journal technique du canal vocal, réservé au service."""
    saved = await ctx.erp.post("/api/calls", record)
    return {"id": saved["id"]}
