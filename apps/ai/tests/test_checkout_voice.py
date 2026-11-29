import json
import pytest

from app.agent.checkout import accepted_review, accepted_substitution, classify_intent, recap_text, safe_sentence, stock_reply
from app.schemas import ChatMessage

REVIEW = {"orderId":"ord_a", "reviewToken":"v1", "recap":"Deux kilos de poisson.", "issues":[]}


def history(answer):
    return [ChatMessage(role="tool", name="review_order", content=json.dumps(REVIEW)),
            ChatMessage(role="assistant", content=recap_text(REVIEW)), ChatMessage(role="user", content=answer)]


@pytest.mark.parametrize("answer", ["Pas encore", "oui, mais cinq kilos", "je ne confirme pas", "oui pour la substitution"])
def test_qualified_answers_do_not_confirm(answer):
    assert accepted_review(history(answer)) is None


def test_yes_requires_immediate_unchanged_readback():
    assert accepted_review(history("Oui, je confirme !")) == REVIEW
    interrupted = history("oui")
    interrupted[-2].content = "Relecture interrompue."
    assert accepted_review(interrupted) is None
    assert accepted_review([ChatMessage(role="user", content="oui")]) is None


def test_complaint_and_unverified_commitment():
    assert classify_intent("Je suis furieux, ma livraison est en retard") == "réclamation"
    assert safe_sentence("Votre commande est confirmée.") != "Votre commande est confirmée."


def test_substitution_requires_an_unambiguous_choice():
    offer = {"productId": "original", "requested": 2, "alternatives": [{"id":"a", "name":"Congre"}, {"id":"b","name":"Poissons de soupe"}]}
    msgs = [ChatMessage(role="tool", name="get_product_stock", content=json.dumps(offer)),
            ChatMessage(role="assistant", content="Congre ou Poissons de soupe ?"), ChatMessage(role="user", content="oui")]
    assert accepted_substitution(msgs) is None
    msgs[-1].content = "Le deuxième, merci"
    assert accepted_substitution(msgs) == ("original", "b", 2)
    msgs[-1].content = "Non, pas le congre"
    assert accepted_substitution(msgs) is None


async def test_audit_survives_erp_outage_and_retry(monkeypatch, tmp_path):
    from unittest.mock import AsyncMock
    from contextlib import closing
    from app.services import voice_audit
    monkeypatch.setattr(voice_audit, "PATH", tmp_path / "turns.db")
    delivery = AsyncMock(side_effect=TimeoutError)
    monkeypatch.setattr(voice_audit, "deliver", delivery)
    record = {"turnId": "abc", "transcript": "un kilo", "reason": "rappel"}
    await voice_audit.persist_turn(record)
    with closing(voice_audit.database()) as db:
        assert db.execute("SELECT count(*) FROM pending").fetchone()[0] == 1
    delivery.side_effect = None
    await voice_audit.flush_pending()
    with closing(voice_audit.database()) as db:
        assert db.execute("SELECT count(*) FROM pending").fetchone()[0] == 0
    assert delivery.await_count == 2


def test_interrupted_english_readback_requires_new_consent():
    from app.services.voice_session import Conversation
    r = {**REVIEW, "recapEn":"Two kilos of fish."}
    messages = [ChatMessage(role="tool", name="review_order", content=json.dumps(r)), ChatMessage(role="assistant", content=recap_text(r, True))]
    yes = ChatMessage(role="user", content="Yes, I confirm")
    assert accepted_review(messages + [yes]) == r
    conv = Conversation(id="demo", history=messages)
    conv.invalidate_readback()
    assert accepted_review(conv.history + [yes]) is None


async def test_tts_failure_keeps_written_reply_and_revokes_readback(monkeypatch):
    from unittest.mock import AsyncMock
    from app.schemas import TextEvent
    from app.services import voice_session

    class RateLimitedTTS:
        async def synthesize(self, *args):
            raise TimeoutError("provider rate limit")

    async def review(messages, **kwargs):
        messages.extend(history("oui")[:2])
        yield TextEvent(delta=recap_text(REVIEW))

    sock = AsyncMock()
    audit = AsyncMock()
    monkeypatch.setattr(voice_session, "persist_turn", audit)
    monkeypatch.setattr(voice_session, "get_tts_client", RateLimitedTTS)
    monkeypatch.setattr(voice_session, "run_agent", review)
    conn = voice_session.VoiceConnection(sock)
    conv = voice_session.Conversation("voice-test")
    await conn.run_turn(conv, text="Relisez-moi le panier")
    events = [json.loads(call.args[0]) for call in sock.send_text.await_args_list]
    assert any(ev["type"] == "error" and ev.get("recoverable") for ev in events)
    assert events[-1]["type"] == "agent_done" and events[-1]["text"] == recap_text(REVIEW)
    assert accepted_review(conv.history + [ChatMessage(role="user", content="Oui")]) is None
    assert audit.await_args.args[0]["reason"]


def test_unknown_demand_asks_quantity_before_offering_a_substitute():
    result = {"name":"Rascasse", "unit":"kg", "requested":1, "deliverable":0, "alternatives":[]}
    assert "Quelle quantité" in stock_reply("Combien de kilos de rascasse sont disponibles ?", result)


async def test_rate_limit_skips_followup_synthesis(monkeypatch):
    from unittest.mock import AsyncMock
    from app.clients.http import ProviderError
    from app.services.voice_session import Speaker

    tts = AsyncMock()
    tts.name = "offline-test"
    tts.synthesize.side_effect = ProviderError("provider HTTP 429")
    monkeypatch.setattr(Speaker, "cooldowns", {})
    for _ in range(2):
        speaker = Speaker(tts, AsyncMock(), AsyncMock())
        speaker.speak("Une phrase.")
        await speaker.finish()
        assert speaker.failed and speaker.failure_code == "HTTP 429"
        assert speaker.first_byte_at is None
    assert tts.synthesize.await_count == 1


def test_provider_error_scrubs_echoed_credential(monkeypatch):
    from app.clients.http import provider_error
    monkeypatch.setenv("TTS_API_KEY", "fictional-demo-credential")
    error = provider_error("synthesis", 401, "refused fictional-demo-credential")
    assert "fictional-demo-credential" not in str(error)
    assert "HTTP 401" in str(error)


def test_compound_question_returns_to_model():
    assert stock_reply("Il reste du bar et des crevettes ?", {}) is None
