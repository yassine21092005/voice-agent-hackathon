"""Test-only web origin. Never attach this module to a real ERP."""
import asyncio
import json
import os
import time
from contextvars import ContextVar
from pathlib import Path
from fastapi import WebSocket, Request
from fastapi.responses import FileResponse
from app.main import app
from app.services import voice_session as voice
from app.agent.checkout import recap_text
from app.schemas import ChatMessage, ToolCall
from app.tools.erp import ErpClient
from app.config import settings
from app.clients.anthropic import AnthropicLLM
from app.clients import anthropic

if settings.erp_api_url != "http://erp:4000" or os.getenv("VOICE_BENCH_ISOLATED") != "1":
    raise RuntimeError("This runner requires its own Docker network and fixture ERP.")

from app.clients import get_stt_client, get_tts_client, get_voice_llm_client

if (get_stt_client().name, get_tts_client().name, get_voice_llm_client().provider) != ("soniox", "elevenlabs", "anthropic"):
    raise RuntimeError("The live regression benchmark requires Soniox, ElevenLabs and Anthropic.")

BASE = Path(__file__).parent
records = []
intents = {}
reviewed_orders = {}
batch = ContextVar("bench_metrics", default=None)
stream = AnthropicLLM.stream


call_start = ContextVar("call_start", default=None)
sse = anthropic.sse_json


async def measured_sse(response):
    began = call_start.get()
    async for event in sse(response):
        delta = event.get("delta", {})
        if began and event.get("type") == "content_block_delta" and any(
                delta.get(key) for key in ("text", "partial_json", "thinking")):
            batch.get().append(round((time.perf_counter() - began) * 1000))
            began = None
        yield event


async def measured_stream(client, request):
    token = call_start.set(time.perf_counter() if batch.get() is not None else None)
    try:
        async for event in stream(client, request):
            yield event
    finally:
        call_start.reset(token)


anthropic.sse_json = measured_sse
AnthropicLLM.stream = measured_stream


class FixtureConnection(voice.VoiceConnection):
    async def open(self, session_id=None, actor_name=None, order_id=None):
        # Create and actually review a separate disposable basket BEFORE the timed yes.
        if order_id == "bench":
            erp = ErpClient("user")
            assert (await erp.get("/api/meta"))["company"] == "Banc vocal fictif"
            order = await erp.post("/api/orders", {"clientId": "cli_0001", "deliveryDate": "2026-11-24",
                "lines": [{"productId": "prd_0002", "qty": 0.1}], "note": "Voice benchmark"})
            order_id = order["id"]
            review = await erp.get(f"/api/orders/{order_id}/review")
            assert not review["issues"] and review["reviewToken"]
        else:
            review = None
        await super().open(session_id, actor_name, order_id)
        if review:
            reviewed_orders[self.conversation.id] = order_id
            call = ToolCall(id="fixture_readback", name="review_order", arguments={"orderId":order_id})
            self.conversation.history.extend([ChatMessage(role="assistant", tool_calls=[call]),
                ChatMessage(role="tool", name=call.name, tool_call_id=call.id, content=json.dumps(review)),
                ChatMessage(role="assistant", content=recap_text(review))])

    async def run_turn(self, *args, **kwargs):
        token = batch.set([])
        try:
            return await super().run_turn(*args, **kwargs)
        finally:
            batch.reset(token)

    async def send(self, message):
        if getattr(message, "type", None) == "transcript" and message.final and hasattr(voice, "classify_intent"):
            intents[self.conversation.id] = voice.classify_intent(message.text)
        if getattr(message, "type", None) == "agent_done":
            await self.ws.send_json({"type":"bench_model", "firstEvents":batch.get() or []})
        await super().send(message)


@app.websocket("/bench/voice")
async def fixture_voice(ws: WebSocket):
    if hasattr(voice, "VoiceRuntime"):
        if not hasattr(app.state, "voice_runtime"):
            app.state.voice_runtime = voice.VoiceRuntime()
        conn = FixtureConnection(ws, app.state.voice_runtime)
    else:
        conn = FixtureConnection(ws)
    await conn.serve()


@app.get("/bench")
def home():
    return FileResponse(BASE / "replay.html")

@app.get("/bench/fixture/{name}")
def asset(name: str):
    if name not in {"identity", "available", "replacement", "confirm", "ambiguous", "complaint", "player.js"}:
        raise ValueError("Unknown fixture")
    return FileResponse(Path("/fixtures") / (name if name.endswith(".js") else name+".wav"),
                        media_type="text/javascript" if name.endswith(".js") else "audio/wav")

@app.post("/bench/result")
async def result(request: Request):
    row = await request.json()
    if row.get("scenario") == "confirm" and row.get("session") in reviewed_orders:
        order = await ErpClient("voice_agent").get("/api/orders/" + reviewed_orders[row["session"]])
        row["erpStatus"] = order["status"]
        row["valid"] = row["valid"] and order["status"] == "confirmed"
    if row.get("scenario") == "complaint" and row.get("session"):
        # The live turn writes the handoff after agent_done. This check is outside the timed interval.
        erp = ErpClient("voice_agent")
        check_started = time.perf_counter()
        for _ in range(40):
            queued = await erp.get("/api/calls", {"sessionId":row["session"], "pending":"true"})
            if queued:
                break
            await asyncio.sleep(.1)
        row["handoffPersisted"] = bool(queued)
        row["handoffObservedMs"] = round(1000*(time.perf_counter()-check_started)) if queued else None
        row["auditPresent"] = bool(await erp.get("/api/calls", {"sessionId":row["session"]}))
        row["transcriptIntent"] = intents.get(row["session"])
        row["valid"] = row["valid"] and bool(queued)
    records.append(row)
    return {"count":len(records)}

@app.get("/bench/results")
def results():
    return records
