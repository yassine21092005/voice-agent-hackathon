from unittest.mock import AsyncMock

import pytest

from app.agent.inbound import CONFIRMED, enquiry, introduction, quick_answer
from app.clients.base import TTSResult
from app.schemas import ChatMessage, TextEvent, ToolResultEvent
from app.services.inbound_speech import DeskSpeech


@pytest.mark.parametrize("text", [
    "Bonjour, combien de kilos de bar et de sole sont disponibles ?",
    "Combien de kilos de bar pour demain sont disponibles ?",
    "Je commande deux kilos de bar.",
    "Combien de kilos de bar sont disponibles ? Et ajoutez-en deux.",
    "Il me faut 1,5 colis de bar. Si elle manque, que pouvez-vous proposer ?",
])
def test_complex_or_non_kg_requests_use_full_agent(text):
    assert enquiry(text) is None


def test_shortcuts_preserve_intent_and_fractional_quantity():
    assert introduction("Bonjour, qui êtes-vous ?").startswith("Je suis Léa")
    assert introduction("Bonjour, je veux commander.") is None
    assert enquiry("Il me faut 1,5 kg de rascasse. Si elle manque, que pouvez-vous proposer ?") == ("rascasse", 1.5)
    assert enquiry("Il me faut un kilo et demi de rascasse. Si elle manque, que pouvez-vous proposer ?") == ("rascasse", 1.5)


async def stock_turn(rows, offer=None, history=()):
    async def call(tool):
        value = rows if tool.name == "search" else offer
        return ToolResultEvent(call_id=tool.id, name=tool.name, ok=value is not None, result=value, ms=1)
    question = "Combien de kilos de poisson sont disponibles ?"
    return [event async for event in quick_answer(question, [*history, ChatMessage(role="user", content=question)], call)]


async def test_ambiguity_is_a_question_and_never_checks_the_wrong_product():
    rows = [{"score":score,"label":name,"id":name} for name, score in [("Bar", 95), ("Sole", 88)]]
    events = await stock_turn(rows)
    assert [e.call.name for e in events if e.type=="tool_call"] == ["search"]
    assert events[-1].delta == "Parlez-vous de Bar ou de Sole ?"
    assert not await stock_turn(rows, history=[ChatMessage(role="assistant",content="Quelle livraison ?")])


@pytest.mark.parametrize("offer,expected", [
    (None, "ne peux pas vérifier"),
    ({"unit":"box"}, "autre unité"),
    ({"unit":"kg","name":"Poisson","deliverable":0,"requested":1,"alternatives":[]}, "en rupture"),
    ({"unit":"kg","name":"Poisson","deliverable":4,"requested":1,"alternatives":[]}, "4 kilos livrables"),
])
async def test_live_erp_read_or_explicit_failure(offer, expected):
    events = await stock_turn([{"score":100,"label":"Poisson","id":"x"}], offer)
    assert [e.call.name for e in events if e.type=="tool_call"] == ["search","get_product_stock"]
    assert isinstance(events[-1], TextEvent) and expected in events[-1].delta
    assert "confirmée" not in events[-1].delta


async def test_only_complete_invariant_clips_are_reused_in_the_same_voice():
    async def synth(text):
        async def frames():
            yield b"first"
            yield b"last"
        return TTSResult("audio/mpeg", frames())

    provider = AsyncMock(name="tts", model="flash",voice="lea",language="fr")
    provider.synthesize.side_effect = synth
    desk = DeskSpeech(provider)
    cut = (await desk.synthesize(CONFIRMED)).chunks
    assert await anext(cut) == b"first"
    await cut.aclose()
    async def play(text):
        return [f async for f in (await desk.synthesize(text)).chunks]
    assert await play(CONFIRMED) == await play(CONFIRMED) == [b"first",b"last"]
    assert provider.synthesize.await_count == 2
    for _ in range(2):
        await play("Stock client : 4 kilos.")
    assert provider.synthesize.await_count == 4
    provider.voice = "another-voice"
    await play(CONFIRMED)
    assert provider.synthesize.await_count == 5


async def test_reconnect_resumes_only_after_the_first_socket_disconnects(monkeypatch):
    from app.services import voice_session as desk
    registry = {}
    monkeypatch.setattr(desk, "conversations", registry)
    monkeypatch.setattr(desk, "stt_hint", AsyncMock(return_value=None))
    first, second = desk.VoiceConnection(AsyncMock()), desk.VoiceConnection(AsyncMock())
    await first.open()
    original = first.conversation
    original.history.append(ChatMessage(role="user", content="Mon brouillon personnel."))
    await second.open(original.id)
    assert second.conversation.id != original.id and second.conversation.history == []
    first.ws.receive.return_value = {"type": "websocket.disconnect"}
    await first.serve()
    assert not original.connected
    await second.open(original.id)
    assert second.conversation is original and second.conversation.connected


async def test_final_soniox_words_do_not_wait_for_the_close_handshake():
    import asyncio
    from app.clients.base import STTUpdate
    from app.services.inbound_speech import FinalTranscriptStream
    from app.services.utterance import Utterance
    from app.services import vocabulary
    from unittest.mock import patch

    closing, started, release = set(), asyncio.Event(), asyncio.Event()

    async def provider(audio, mime, hint):
        try:
            async for frame in audio:
                yield STTUpdate("trois", stable="")
            yield STTUpdate("treize kilos", final=True, stable="treize kilos")
        finally:
            started.set()
            await release.wait()

    upstream = AsyncMock()
    upstream.transcribe_stream = provider
    with patch.object(vocabulary, "company_terms", AsyncMock(return_value=[])):
        turn = Utterance(FinalTranscriptStream(upstream, closing), "audio/wav", None, AsyncMock())
        turn.feed(b"recording")
        try:
            assert await asyncio.wait_for(turn.text(), .5) == "treize kilos"
            await asyncio.wait_for(started.wait(), .5)
            assert len(closing) == 1
        finally:
            release.set()
            await asyncio.gather(*closing)
        assert not closing and not upstream.transcribe.called


async def test_inbound_soniox_disconnect_uses_the_original_recording_for_fallback():
    from unittest.mock import patch
    from app.services import vocabulary
    from app.services.inbound_speech import FinalTranscriptStream
    from app.services.utterance import Utterance

    async def failing_stream(audio, mime, hint):
        from app.clients.base import STTUpdate
        async for _ in audio:
            yield STTUpdate("Trois")
            raise ConnectionResetError

    provider = AsyncMock()
    provider.transcribe_stream = failing_stream
    provider.transcribe.return_value = "Treize kilos."
    pending = set()
    with patch.object(vocabulary, "company_terms", AsyncMock(return_value=[])):
        utterance = Utterance(FinalTranscriptStream(provider, pending), "audio/wav", None, AsyncMock())
        utterance.feed(b"original recorded bytes")
        assert await utterance.text() == "Treize kilos."
    assert not pending
    provider.transcribe.assert_awaited_once_with(b"original recorded bytes", "audio/wav", None)


async def test_hangup_during_outbox_delivery_still_persists_the_complaint(monkeypatch):
    import asyncio
    from app.services import voice_session as desk
    began, release = asyncio.Event(), asyncio.Event()
    saved = []

    async def persist(record, actor):
        began.set()
        await release.wait()
        saved.append(record["reason"])

    monkeypatch.setattr(desk, "persist_turn", persist)
    conn = desk.VoiceConnection(AsyncMock())
    turn = asyncio.create_task(conn.save_audit({"reason":"Réclamation à suivre."}, None))
    await began.wait()
    turn.cancel()
    with pytest.raises(asyncio.CancelledError):
        await turn
    assert len(conn.pending_audits) == 1
    release.set()
    await asyncio.gather(*conn.pending_audits)
    assert saved == ["Réclamation à suivre."] and not conn.pending_audits
