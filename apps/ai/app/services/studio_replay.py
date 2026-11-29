"""One queued synthesis per immutable audio fingerprint. The manifest's offsets are actual PCM sample counts."""

import asyncio
import hashlib
import json
import os
import time
import wave

from fastapi import HTTPException
from app.clients import get_tts_client
from app.clients.elevenlabs import ElevenLabsTTS
from .studio import PROFILES
from . import studio_store

# Public premade voice IDs. Each can be replaced with a licensed library voice in the root .env.
DEFAULTS = (
    "QtY3JBOUKEB5xzrRfOKc",  # Maisie, distinct from Léa (Talia) and her legacy Sarah alias
    "TxGEqnHWrfWFTfGW9XjX",
    "pNInz6obpgDQGcFmaJgB",
    "VR6AewLTigWG4xSOukaG",
    "ErXwobaYiN019PkySvjV",
    "MF3mGyEYCl7XYWbV9V6O",
)
ENV_NAMES = ("ENTHUSIASTIC", "NEGOTIATOR", "BUSY", "SKEPTICAL", "LOYAL", "SLOW")
jobs = {}
gate = asyncio.Semaphore(2)
RATE = 16000


def assets(key):
    base = studio_store.ROOT / "audio"
    base.mkdir(exist_ok=True, parents=True)
    return base / (key + ".wav"), base / (key + ".json")


def client_voice(profile, seed, tts):
    index = (
        PROFILES.index(profile) if profile in PROFILES else int(hashlib.sha256(seed.encode()).hexdigest()[:4], 16) % 6
    )
    client_voice = os.getenv("STUDIO_VOICE_" + ENV_NAMES[index]) or DEFAULTS[index]
    if getattr(tts, "voice", None) == client_voice:
        client_voice = DEFAULTS[(index + 1) % 6]
    return client_voice


def spec(sample):
    tts = get_tts_client()
    voice = client_voice(sample.profile, sample.id, tts)
    lines = [x for x in sample.lines if x.text.strip()]
    content = [
        sample.id,
        sample.seed,
        [x.to_wire() for x in lines],
        voice,
        getattr(tts, "voice", None),
        getattr(tts, "model", None),
        tts.build_body("test") if isinstance(tts, ElevenLabsTTS) else tts.name,
        "pcm-v1",
    ]
    key = hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()
    return key, lines, tts, voice


def describe(key):
    audio, manifest = assets(key)
    job = jobs.get(key)
    if job:
        return {k: v for k, v in job.items() if k != "task"}
    if audio.exists() and manifest.exists():
        return json.loads(manifest.read_text())
    return {"status": "absent", "progress": 0, "key": key}


def request(sample, regenerate, owner, host):
    key, lines, tts, voice = spec(sample)
    state = describe(key)
    if state["status"] == "failed" and state.get("until", 0) > time.monotonic():
        return state
    if state["status"] in ("queued", "working") or state["status"] in ("ready", "failed") and not regenerate:
        return state
    if not lines or sum(len(x.text) for x in lines) > 9000 or not isinstance(tts, ElevenLabsTTS):
        return {
            "status": "failed",
            "progress": 0,
            "key": key,
            "message": "Audio indisponible. La transcription reste accessible.",
        }
    if sum(j["status"] in ("queued", "working") for j in jobs.values()) >= 8:
        raise HTTPException(429, "File audio pleine. Réessayez plus tard.")
    studio_store.quota(owner, host, "audio", 12)
    for old in list(jobs):
        if jobs[old]["status"] == "failed" and jobs[old]["until"] < time.monotonic():
            jobs.pop(old)
    jobs[key] = {"key": key, "status": "queued", "progress": 0}
    jobs[key]["task"] = asyncio.create_task(render(key, lines, tts, voice))
    return describe(key)


async def render(key, lines, tts, voice):
    audio, manifest = assets(key)
    tmp = audio.with_suffix(".part")
    offsets = []
    try:
        async with asyncio.timeout(100), gate:
            jobs[key]["status"] = "working"
            samples = 0
            with wave.open(str(tmp), "wb") as track:
                track.setparams((1, 2, RATE, 0, "NONE", ""))
                for i, line in enumerate(lines):
                    offsets.append(samples / RATE)
                    async with asyncio.timeout(10):
                        result = await tts.stream_format(line.text, None if line.who == "agent" else voice, "pcm_16000")
                        chunks = b"".join([c async for c in result.chunks])
                    if not chunks or len(chunks) % 2:
                        raise ValueError("empty audio")
                    track.writeframes(chunks)
                    samples += len(chunks) // 2
                    if i + 1 < len(lines):
                        track.writeframes(b"\0\0" * 3200)
                        samples += 3200
                    jobs[key]["progress"] = round((i + 1) * 100 / len(lines))
            ready = {"status": "ready", "key": key, "progress": 100, "offsets": offsets, "duration": samples / RATE}
            tmp.replace(audio)
            meta = manifest.with_suffix(".tmp")
            meta.write_text(json.dumps(ready))
            meta.replace(manifest)
            jobs.pop(key, None)
    except (Exception, asyncio.CancelledError):
        tmp.unlink(missing_ok=True)
        jobs[key] = {
            "key": key,
            "progress": 0,
            "status": "failed",
            "until": time.monotonic() + 90,
            "message": "Synthèse indisponible. Consultez le texte ou réessayez plus tard.",
        }


def prune():
    folder = studio_store.ROOT / "audio"
    if folder.exists():
        for f in folder.glob("*"):
            if (
                f.suffix in (".wav", ".json", ".part", ".tmp")
                and f.stat().st_mtime < time.time() - studio_store.RETENTION
            ):
                f.unlink(missing_ok=True)
