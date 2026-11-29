"""Léa's cached waiting phrases, reserved for a slow tool lookup."""

import random
import traceback
from dataclasses import dataclass

from app.clients import TTSClient

FILLERS = ("Je vérifie ce point.", "Je consulte le dossier.")
DELAY_S = 1.25  # elapsed on a pending ERP lookup


@dataclass(frozen=True)
class CachedAudio:
    text: str
    mime: str
    chunks: tuple[bytes, ...]


_cache: list[CachedAudio] = []


async def warm(tts: TTSClient, phrases: tuple[str, ...] = FILLERS) -> int:
    """Synthesize the phrases with the session's TTS (same voice) and keep the audio. Returns how many are ready.
    A TTS failure only means no filler: the voice agent works without."""
    _cache.clear()
    for text in phrases:
        try:
            result = await tts.synthesize(text)
            chunks = tuple([chunk async for chunk in result.chunks])
            if chunks:
                _cache.append(CachedAudio(text, result.mime, chunks))
        except Exception:
            print(f"[fillers] synthèse impossible pour « {text} » :", flush=True)
            traceback.print_exc()
    return len(_cache)


def pick(used: set[str] | None = None) -> CachedAudio | None:
    """A random cached filler, or None when none is ready (startup still warming, TTS down)."""
    choices = [item for item in _cache if item.text not in (used or ())]
    return random.choice(choices) if choices else None


def set_cache(items: list[CachedAudio]) -> None:
    """Tests: replace the cache."""
    _cache[:] = items
