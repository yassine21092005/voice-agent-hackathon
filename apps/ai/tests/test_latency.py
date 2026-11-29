"""Phase 4: voice model selection, the cached filler (and barge-in on it), the per-turn JSONL log."""

import asyncio
import dataclasses
import json

from app.clients import factory
from app.clients.mock_llm import MockLLM
from app.config import LLMSettings
from app.schemas import DoneEvent, TextEvent, ToolCall, ToolCallEvent, ToolResultEvent, Usage
from app.schemas.chat import ChatMessage
from app.services import fillers, voice_session
from app.services.fillers import CachedAudio


class FakeWS:
    def __init__(self):
        self.sent: list[dict] = []

    async def send_text(self, text: str) -> None:
        self.sent.append(json.loads(text))


# ── VOICE_LLM_MODEL ──


def test_voice_model_defaults_to_the_main_client(monkeypatch):
    llm = LLMSettings(provider="mock", model="", api_key="", base_url="", effort="low", voice_model="")
    monkeypatch.setattr(factory, "settings", dataclasses.replace(factory.settings, llm=llm))
    factory.get_llm_client.cache_clear(), factory.get_voice_llm_client.cache_clear()
    try:
        assert factory.get_voice_llm_client() is factory.get_llm_client()
        assert factory.llm_for("chat") is factory.llm_for("voice")
    finally:
        factory.get_llm_client.cache_clear(), factory.get_voice_llm_client.cache_clear()


def test_voice_model_is_a_separate_client_on_the_same_provider(monkeypatch):
    llm = LLMSettings(provider="anthropic", model="claude-sonnet-5-5", api_key="k", base_url="", effort="low", voice_model="claude-haiku-5-5")
    monkeypatch.setattr(factory, "settings", dataclasses.replace(factory.settings, llm=llm))
    factory.get_llm_client.cache_clear(), factory.get_voice_llm_client.cache_clear()
    try:
        assert factory.llm_for("chat").model == "claude-sonnet-5-5"
        assert factory.llm_for("voice").model == "claude-haiku-5-5"
        assert factory.llm_for("voice").provider == "anthropic"
        assert factory.llm_for("command").model == "claude-sonnet-5-5"  # only voice mode switches
    finally:
        factory.get_llm_client.cache_clear(), factory.get_voice_llm_client.cache_clear()


# ── filler + log ──


class FakeTTS:
    name = "fake"

    def __init__(self):
        self.said: list[str] = []

    async def synthesize(self, text, voice=None):
        self.said.append(text)

        async def chunks():
            yield f"<{text}>".encode()

        return type("R", (), {"mime": "audio/test", "chunks": chunks()})()


def scripted_agent(delay: float, tools: bool):
    """run_agent stand-in: optionally a tool round taking `delay`, then one sentence."""

    async def agent(messages, **kwargs):
        if tools:
            call = ToolCall(id="c1", name="check_product", arguments={"query": "loup"})
            yield ToolCallEvent(call=call)
            await asyncio.sleep(delay)
            yield ToolResultEvent(call_id="c1", name="check_product", ok=True, result={}, ms=int(delay * 1000))
        else:
            await asyncio.sleep(delay)
        yield TextEvent(delta="Il en reste huit kilos. ")
        msg = ChatMessage(role="assistant", content="Il en reste huit kilos.")
        yield DoneEvent(message=msg, usage=Usage(input_tokens=120, output_tokens=9, cache_read_input_tokens=7000), ms=1)

    return agent


def setup_session(monkeypatch, agent, filler_delay=0.05):
    tts = FakeTTS()
    monkeypatch.setattr(voice_session, "get_tts_client", lambda: tts)
    monkeypatch.setattr(voice_session, "get_voice_llm_client", MockLLM)
    monkeypatch.setattr(voice_session, "run_agent", agent)
    monkeypatch.setattr(voice_session, "FILLER_DELAY", filler_delay)
    fillers.set_cache([CachedAudio("Je vérifie ce point.", "audio/test", (b"<filler-1>", b"<filler-2>"))])
    conn = voice_session.VoiceConnection(FakeWS())  # type: ignore[arg-type]
    audio: list[bytes] = []

    async def send_bytes(data: bytes) -> None:
        audio.append(data)

    conn.send_bytes = send_bytes  # type: ignore[method-assign]
    return conn, tts, audio


def read_log(folder) -> list[dict]:
    files = list(folder.glob("turns-*.jsonl"))
    return [json.loads(line) for f in files for line in f.read_text(encoding="utf-8").splitlines()]


async def test_filler_plays_first_when_the_agent_is_slow(monkeypatch, turn_log_in_tmp):
    conn, tts, audio = setup_session(monkeypatch, scripted_agent(0.2, tools=True))
    await conn.handle_text(json.dumps({"type": "text", "text": "il te reste du loup ?"}))
    await conn.turn
    assert audio == [b"<filler-1>", b"<filler-2>", "<Il en reste huit kilos.>".encode()]  # filler, then the answer
    assert tts.said == ["Il en reste huit kilos."]  # the filler was not synthesized again
    sent = conn.ws.sent
    assert [m["delta"] for m in sent if m["type"] == "agent_text"] == ["Je vérifie ce point. ", "Il en reste huit kilos. "]
    assert [m["type"] for m in sent].count("agent_audio_start") == 1  # one segment
    done = next(m for m in sent if m["type"] == "agent_done")
    assert done["text"] == "Je vérifie ce point. Il en reste huit kilos."  # mock TTS: the browser speaks this
    assert done["timings"]["totalMs"] < 200  # first sound = the filler, before the tool finished

    [rec] = read_log(turn_log_in_tmp)
    assert rec["outcome"] == "done" and rec["filler"] == "Je vérifie ce point."
    assert rec["toolCount"] == 1 and rec["tools"] == ["check_product"]
    assert rec["inputTokens"] == 120 and rec["outputTokens"] == 9 and rec["cacheReadTokens"] == 7000
    assert rec["firstAudioMs"] < rec["answerAudioMs"]
    assert rec["heard"] == "il te reste du loup ?" and rec["said"] == "Il en reste huit kilos."
    assert rec["llm"] == "mock:mock-fr-intents" and rec["turn"] == 1


async def test_no_filler_when_the_agent_answers_fast(monkeypatch, turn_log_in_tmp):
    conn, tts, audio = setup_session(monkeypatch, scripted_agent(0.0, tools=False), filler_delay=0.3)
    await conn.handle_text(json.dumps({"type": "text", "text": "bonsoir"}))
    await conn.turn
    assert audio == ["<Il en reste huit kilos.>".encode()]
    assert all("Un instant" not in m.get("delta", "") for m in conn.ws.sent)
    [rec] = read_log(turn_log_in_tmp)
    assert rec["filler"] is None and rec["firstAudioMs"] == rec["answerAudioMs"]


async def test_slow_model_alone_does_not_trigger_a_filler(monkeypatch, turn_log_in_tmp):
    conn, _, audio = setup_session(monkeypatch, scripted_agent(0.08, tools=False), filler_delay=0.01)
    await conn.handle_text(json.dumps({"type": "text", "text": "Vous êtes qui ?"}))
    await conn.turn
    assert audio == ["<Il en reste huit kilos.>".encode()]


async def test_only_one_slow_lookup_acknowledgement_per_conversation(monkeypatch, turn_log_in_tmp):
    conn, _, _ = setup_session(monkeypatch, scripted_agent(0.06, tools=True), filler_delay=0.01)
    for _ in range(2):
        await conn.handle_text(json.dumps({"type": "text", "text": "Du loup ?"}))
        await conn.turn
    assert [r["filler"] for r in read_log(turn_log_in_tmp)] == ["Je vérifie ce point.", None]


async def test_fast_lookup_then_slow_model_stays_quiet(monkeypatch, turn_log_in_tmp):
    async def agent(messages, **kwargs):
        async for event in scripted_agent(0, tools=True)(messages, **kwargs):
            if isinstance(event, TextEvent):
                await asyncio.sleep(0.06)
            yield event
    conn, _, audio = setup_session(monkeypatch, agent, filler_delay=0.01)
    await conn.handle_text(json.dumps({"type": "text", "text": "Du loup ?"}))
    await conn.turn
    assert audio == ["<Il en reste huit kilos.>".encode()]


async def test_barge_in_cancels_the_filler(monkeypatch, turn_log_in_tmp):
    started = asyncio.Event()

    async def slow_filler_tts_agent(messages, **kwargs):
        yield ToolCallEvent(call=ToolCall(id="c1", name="check_product", arguments={}))
        started.set()
        await asyncio.sleep(5)  # the tool never finishes: the caller talks over the filler
        yield TextEvent(delta="trop tard")

    conn, tts, audio = setup_session(monkeypatch, slow_filler_tts_agent, filler_delay=0.01)

    # a filler whose audio is slow to send, so the barge-in lands in the middle of it
    slow_chunks = tuple(f"<f{i}>".encode() for i in range(50))
    fillers.set_cache([CachedAudio("Je regarde.", "audio/test", slow_chunks)])
    real_send_bytes = conn.send_bytes

    async def slow_send(data: bytes) -> None:
        await asyncio.sleep(0.01)
        await real_send_bytes(data)

    conn.send_bytes = slow_send  # type: ignore[method-assign]

    await conn.handle_text(json.dumps({"type": "text", "text": "il te reste du loup ?"}))
    await started.wait()
    await asyncio.sleep(0.08)  # filler queued and playing
    assert "agent_audio_end" not in [m["type"] for m in conn.ws.sent]
    fillers.set_cache([])  # the next turn plays no filler: any new "<f…>" chunk would come from the cut one
    await conn.handle_text(json.dumps({"type": "text", "text": "non attends"}))  # barge-in (awaits the cleanup)
    played = len(audio)
    assert 0 < played < len(slow_chunks)  # the filler started, then was cut
    assert "agent_audio_end" in [m["type"] for m in conn.ws.sent]  # the interrupted segment was closed
    await asyncio.sleep(0.1)
    assert len(audio) == played  # nothing more of the old filler after the barge-in
    await voice_session.cancel(conn.turn)
    recs = read_log(turn_log_in_tmp)
    assert recs[0]["outcome"] == "interrupted" and recs[0]["filler"] == "Je regarde."
