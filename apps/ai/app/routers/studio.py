"""Private training history. A same-site cookie owns the sandbox tickets, transcripts and audio."""

import asyncio
import hashlib
import secrets

from fastapi import APIRouter, HTTPException, Request, Response, WebSocket
from fastapi.responses import FileResponse
from app.schemas.studio import AudioState, Forecast, Moment, Offer, Sample, Setup, Ticket
from app.services import campaigns, studio, studio_replay as replay, studio_store as store
from app.services.studio_live import LiveCall

router = APIRouter(tags=["simulation"])


def owner(req):
    key = req.cookies.get("studio_session", "")
    if len(key) != 43:
        raise HTTPException(401, "Ouvrez d’abord la salle des appels.")
    return hashlib.sha256(key.encode()).hexdigest()


@router.get("/studio/history", response_model=list[Sample])
async def history(req: Request, response: Response):
    if len(req.cookies.get("studio_session", "")) != 43:
        key = secrets.token_urlsafe(32)
        response.set_cookie(
            "studio_session", key, httponly=True, samesite="strict", secure=req.url.scheme == "https", max_age=604800
        )
        return []
    replay.prune()
    return store.history(owner(req))


async def get_plan(body):
    try:
        async with asyncio.timeout(5):
            return await studio.plan(body)
    except Exception:
        raise HTTPException(503, "Offre ERP indisponible. Actualisez la liste des lots.")


@router.post("/studio/forecast", response_model=Forecast)
async def forecast(body: Setup, req: Request):
    identity = owner(req)
    store.quota(identity, req.client.host, "projection", 60)
    result = studio.forecast(await get_plan(body), body)
    store.save(identity, result.calls)
    return result


@router.post("/studio/start", response_model=Ticket)
async def start(body: Setup, req: Request):
    identity = owner(req)
    data = await get_plan(body)
    if not data["buyers"]:
        raise HTTPException(409, "Aucune offre compatible avec le lot et vos limites.")
    store.quota(identity, req.client.host, "appel", 8)
    token = secrets.token_urlsafe(24)
    store.ticket(token, identity, {"setup": body.to_wire(), "plan": {**data, "buyers": data["buyers"][:1]}})
    return {"ticket": token}


@router.websocket("/voice/studio/{ticket}")
async def live(ws: WebSocket, ticket: str):
    try:
        identity = owner(ws)
    except HTTPException:
        await ws.close(code=1008)
        return
    data = store.ticket(ticket, identity)
    if not data:
        await ws.close(code=1008)
        return
    await LiveCall(ws, identity, **data).serve()


def sample_for(identity, id):
    if ":" not in id:
        return Sample(**store.history(identity, id))
    campaign_id, client = id.split(":", 1)
    campaign = campaigns.campaigns.get(campaign_id)
    call = next((c for c in campaign.calls if c.client_id == client), None) if campaign else None
    if not call:
        raise HTTPException(404, "Transcription de campagne introuvable.")
    qty = call.qty or call.suggested_qty
    return Sample(
        id=id,
        product=campaign.product["name"],
        unit=campaign.product["unit"],
        profile=call.type,
        outcome=call.status,
        offer=Offer(
            qty=qty,
            price=call.offer_price,
            total=round(qty * call.offer_price, 2),
            discount=round((1 - call.offer_price / call.price) * 100, 2) if call.price else 0,
        ),
        lines=[Moment(who=l.who, text=l.text) for l in call.transcript if l.who in ("client", "agent")],
    )


@router.get("/studio/example-voice/{profile}/{step}")
async def example_voice(profile: str, step: int, req: Request):
    from app.clients import get_tts_client

    if profile not in studio.PROFILES or step not in (0, 1, 2):
        raise HTTPException(404, "Exemple inconnu.")
    identity = owner(req)
    store.quota(identity, req.client.host, "voix-exemple", 18)
    phrases = ("Oui, je vous écoute.", "Il faut que ça rentre dans mon budget.", "Non merci, je passe mon tour.")
    voice = replay.client_voice(profile, profile, get_tts_client())
    try:
        async with asyncio.timeout(8):
            result = await get_tts_client().synthesize(phrases[step], voice)
            chunks = [chunk async for chunk in result.chunks]
        if not result.mime.startswith("audio/"):
            raise ValueError("mock")
    except Exception:
        raise HTTPException(503, "Exemple vocal indisponible. Le clavier reste disponible.")
    return Response(b"".join(chunks), media_type=result.mime)


@router.get("/studio/sample/{id}", response_model=Sample)
async def sample(id: str, req: Request):
    return sample_for(owner(req), id)


@router.post("/studio/sample/{id}/audio", response_model=AudioState, response_model_exclude_none=True)
async def generate(id: str, req: Request, regenerate: bool = False):
    identity = owner(req)
    return replay.request(sample_for(identity, id), regenerate, identity, req.client.host)


@router.get("/studio/sample/{id}/audio", response_model=AudioState, response_model_exclude_none=True)
async def status(id: str, req: Request):
    key, *_ = replay.spec(sample_for(owner(req), id))
    return replay.describe(key)


@router.get("/studio/sample/{id}/download")
async def download(id: str, req: Request):
    key, *_ = replay.spec(sample_for(owner(req), id))
    audio, _ = replay.assets(key)
    if not audio.is_file():
        raise HTTPException(404, "Audio à préparer.")
    return FileResponse(audio, media_type="audio/wav", filename="conversation.wav")
