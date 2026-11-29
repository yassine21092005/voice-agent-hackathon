"""Training cannot reach checkout. All voices are fakes in these tests."""

import asyncio
from unittest.mock import AsyncMock
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from app.clients.elevenlabs import ElevenLabsTTS
from app.clients.base import TTSResult
from app.schemas.studio import Setup
from app.services import studio, studio_live, studio_replay, studio_store
from app.services.spoken_french import spoken_french


def offer():
    return {
        "product": "Lot fictif",
        "unit": "kg",
        "cost": 4,
        "atRisk": 2,
        "expiresAt": "2026-11-25",
        "buyers": [
            {
                "clientId": str(i),
                "name": str(i),
                "orders": 5,
                "options": [
                    {"qty": 2, "price": 6, "total": 12, "discount": 10},
                    {"qty": 1, "price": 6, "total": 6, "discount": 10},
                ],
            }
            for i in range(15)
        ],
    }


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setattr(studio_store, "ROOT", tmp_path)
    monkeypatch.setattr(studio_replay, "jobs", {})
    monkeypatch.setattr(studio_replay, "gate", asyncio.Semaphore(2))


def setup():
    return Setup(productId="p")


def test_financials_seed_caps_empty_and_margin():
    data = offer()
    a = studio.forecast(data, setup())
    assert a == studio.forecast(data, setup())
    assert a.recovered_qty <= 2 and len(a.calls) <= 12
    assert a.net == round(a.margin - a.phone_cost - a.api_cost, 2)
    assert a.interval[0] <= a.interval[1]
    assert studio.forecast({**data, "buyers": []}, setup()).calls == []
    with pytest.raises(ValidationError):
        Setup(productId="p", opening=25, ceiling=10)


async def test_parallel_sessions_and_readback():
    a, b = [studio_live.LiveCall(AsyncMock(), str(i), setup().to_wire(), offer()) for i in range(2)]
    assert a.sample.id != b.sample.id
    assert a.respond(await studio_live.intent("Oui, je vous écoute."))[1] == "offre"
    assert a.respond(await studio_live.intent("oui"))[1] == "relecture"
    assert a.respond("oui")[1] == "relecture"
    a.screened_offer = True
    assert a.respond("oui")[1] == "accepté" and b.sample.outcome == "en cours"
    assert b.respond(await studio_live.intent("non merci, je passe mon tour"))[1] == "refusé"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Rappelez-moi demain.", "rappel"),
        ("Ne me rappelez plus.", "opposition"),
        ("Mauvais numéro", "mauvais numéro"),
        ("Vous êtes un robot ?", "identité"),
        ("Répétez", "répéter"),
        ("C'est trop cher", "prix"),
        ("La moitié", "quantité"),
        ("Non merci", "refusé"),
    ],
)
async def test_reactions(text, expected):
    assert await studio_live.intent(text) == expected


async def test_counteroffers_progress_to_floor_then_smaller_pack_and_close():
    data = offer()
    options = data["buyers"][0]["options"]
    options[1:1] = [
        {"qty": 2, "price": price, "total": 2 * price, "discount": 12}
        for price in (5.8, 5.8, 5.5)
    ]
    call = studio_live.LiveCall(AsyncMock(), "a", setup().to_wire(), data)
    other = studio_live.LiveCall(AsyncMock(), "b", setup().to_wire(), data)
    assert call.respond(await studio_live.intent("Quel est votre prix ?"))[1] == "offre"
    quotes = []
    replies = []
    for text in ("C’est trop cher.", "Encore un peu moins ?", "Un dernier effort ?", "Vous pouvez faire mieux ?"):
        reply, tag = call.respond(await studio_live.intent(text))
        replies.append(reply)
        if tag == "objection":
            quotes.append((call.sample.offer.qty, call.sample.offer.price))
    assert quotes == [(2, 5.8), (2, 5.5), (1, 6)]
    assert len(set(replies)) == 4 and "6,00 € par kilo" in replies[2]
    assert call.sample.outcome == "refusé" and "rappeler" in replies[-1] and "?" not in replies[-1]
    assert other.sample.offer.price == 6 and other.counter_count == 0


async def test_refusal_after_counter_or_floor_never_requests_confirmation():
    call = studio_live.LiveCall(AsyncMock(), "a", setup().to_wire(), offer())
    call.respond("oui")
    call.respond("prix")
    reply, tag = call.respond(await studio_live.intent("Non merci, c’est trop cher."))
    assert tag == "refusé" and "?" not in reply
    data = offer()
    data["buyers"][0]["options"] = [data["buyers"][0]["options"][0]] * 2
    call = studio_live.LiveCall(AsyncMock(), "a", setup().to_wire(), data)
    call.respond("oui")
    assert call.respond("prix")[1] == "refusé"


def test_replay_uses_lea_and_a_distinct_customer_voice():
    tts = ElevenLabsTTS("test")
    assert tts.voice == "OZ0L6eISlOejga3XjDFt"
    for profile in studio.PROFILES:
        assert studio_replay.client_voice(profile, "id", tts) != tts.voice


def test_concurrent_sandbox_stock_and_release():
    from threading import Barrier
    from concurrent.futures import ThreadPoolExecutor

    barrier = Barrier(2)

    def claim(key):
        barrier.wait()
        return studio_store.reserve("one lot", key, 1, 1)

    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.map(claim, ["a", "b"])
    assert a != b
    winner = "a" if a else "b"
    studio_store.release(winner)
    assert studio_store.reserve("one lot", "c", 1, 1)
    assert studio_store.reserve("one lot", "c", 1, 1, confirm=True)
    studio_store.release("c")
    assert not studio_store.reserve("one lot", "d", 1, 1)


async def test_final_offer_fails_closed_when_erp_changed(monkeypatch):
    call = studio_live.LiveCall(AsyncMock(), "a", setup().to_wire(), offer())
    monkeypatch.setattr(studio_live, "current_plan", AsyncMock(return_value={**offer(), "atRisk": 0}))
    _, tag = await call.verify_offer("", "relecture")
    assert tag == "offre bloquée"


def test_tickets_private_single_use_and_cap():
    studio_store.ticket("once", "a", {"x": 1})
    assert studio_store.ticket("once", "b") is None
    assert studio_store.ticket("once", "a") == {"x": 1}
    assert studio_store.ticket("once", "a") is None
    studio_store.quota("a", "host", "live", 1)
    with pytest.raises(HTTPException) as ex:
        studio_store.quota("a", "host", "live", 1)
    assert ex.value.status_code == 429


async def test_callback_agrees_time_and_outcome():
    call = studio_live.LiveCall(AsyncMock(), "a", setup().to_wire(), offer())
    await call.run_turn(None, text="Rappelez-moi demain.")
    assert call.sample.outcome == "en cours" and call.sample.lines[-1].tag == "demande de rappel"
    await call.run_turn(None, text="plutôt à 15 h")
    assert call.sample.outcome == "rappel"


def test_french_normalization():
    s = spoken_french("DLC 2026-11-25, 4.5 kg à 4,05 €, 04 91 22 33 44.")
    assert "25 novembre 2026" in s and "4,5 kilos" in s and "4 euros 5 centimes" in s and "04 91 22 33 44" in s


async def test_replay_cache_deduplicates_and_failed_provider(monkeypatch):
    tts = ElevenLabsTTS("dummy")

    async def synth(text, voice, fmt):
        async def data():
            yield b"\0\0" * 1600

        return TTSResult("audio/pcm", data())

    tts.stream_format = AsyncMock(side_effect=synth)
    monkeypatch.setattr(studio_replay, "get_tts_client", lambda: tts)
    sample = next(x for x in studio.forecast(offer(), setup()).calls if x.lines)
    state = studio_replay.request(sample, False, "a", "h")
    assert studio_replay.request(sample, False, "a", "h") == state
    await studio_replay.jobs[state["key"]]["task"]
    ready = studio_replay.request(sample, False, "a", "h")
    assert ready["status"] == "ready" and ready["offsets"][0] == 0
    assert len(ready["offsets"]) == tts.stream_format.await_count == len(sample.lines)
    tts.stream_format.side_effect = RuntimeError("quota")
    studio_replay.request(sample, True, "a", "h")
    await studio_replay.jobs[state["key"]]["task"]
    assert studio_replay.describe(state["key"])["status"] == "failed"
    assert studio_replay.assets(state["key"])[0].exists()


async def test_long_silence_is_saved_without_audio(monkeypatch):
    ws = AsyncMock()

    async def idle():
        await asyncio.sleep(5)

    ws.receive.side_effect = idle
    monkeypatch.setattr(studio_live, "SILENCE", 0.04)
    call = studio_live.LiveCall(ws, "owner", setup().to_wire(), offer())
    await asyncio.wait_for(call.serve(), 1)
    assert studio_store.history("owner")[0]["outcome"] == "silence"
    assert studio_store.history("elsewhere") == []


async def test_three_parallel_calls_do_not_share_transcripts():
    async def rehearse(i):
        call = studio_live.LiveCall(AsyncMock(), str(i), setup().to_wire(), offer())
        await call.run_turn(None, text="Non merci." if i % 2 else "Mauvais numéro.")
        return call.sample

    samples = await asyncio.gather(*(rehearse(i) for i in range(3)))
    assert [s.outcome for s in samples] == ["mauvais numéro", "refusé", "mauvais numéro"]
    assert len({s.id for s in samples}) == 3


async def test_provider_failure_keeps_written_offer(monkeypatch):
    tts = AsyncMock()
    tts.name = "failing"
    tts.synthesize.side_effect = RuntimeError("HTTP 429")
    monkeypatch.setattr(studio_live, "get_tts_client", lambda: tts)
    call = studio_live.LiveCall(AsyncMock(), "a", setup().to_wire(), offer())
    await call.run_turn(None, text="Oui")
    assert call.sample.lines[-1].tag == "offre" and call.sample.outcome == "en cours"
    assert any("indisponible" in str(m) for m in call.ws.send_text.await_args_list)
