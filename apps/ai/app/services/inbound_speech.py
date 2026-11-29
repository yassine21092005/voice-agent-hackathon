"""Reuse audio only for Léa's exact, public desk phrases. Never store a caller's data or an ERP value."""
import asyncio
from functools import lru_cache

from app.agent.inbound import CACHEABLE
from app.clients.base import STTClient, TTSResult
from app.clients.elevenlabs import ElevenLabsTTS


class DeskSpeech:
    def __init__(self, provider: ElevenLabsTTS):
        self.provider = provider
        self.name = provider.name
        self.audio: dict[tuple, tuple[str, tuple[bytes, ...]]] = {}

    async def synthesize(self, text: str):
        if text not in CACHEABLE:
            return await self.provider.synthesize(text)
        key = (self.provider.model, self.provider.voice, self.provider.language, text)
        if key in self.audio:
            mime, frames = self.audio[key]

            async def replay():
                for frame in frames:
                    yield frame

            return TTSResult(mime, replay())
        result = await self.provider.synthesize(text)

        async def remember():
            frames = []
            size = 0
            try:
                async for frame in result.chunks:
                    size += len(frame)
                    if size <= 192_000:
                        frames.append(frame)
                    yield frame
                # Barge-in, provider errors and oversized clips do not leave partial cached speech.
                if frames and size <= 192_000:
                    self.audio[key] = (result.mime, tuple(frames))
            finally:
                await result.chunks.aclose()

        return TTSResult(result.mime, remember())


@lru_cache(maxsize=1)
def desk_speech(provider):
    return DeskSpeech(provider) if isinstance(provider, ElevenLabsTTS) else provider


class FinalTranscriptStream(STTClient):
    """Deliver the final Soniox result while its WebSocket close handshake completes."""
    name = "soniox"
    streams = True

    def __init__(self, provider, closing: set[asyncio.Task]):
        self.provider = provider
        self.closing = closing

    async def transcribe(self, audio, mime, hint=None):
        return await self.provider.transcribe(audio, mime, hint)

    async def transcribe_stream(self, audio, mime, hint=None):
        updates = self.provider.transcribe_stream(audio, mime, hint)
        final = False
        try:
            async for update in updates:
                final = update.final
                yield update
        finally:
            if final:
                task = asyncio.create_task(updates.aclose())
                self.closing.add(task)
                task.add_done_callback(self._closed)
            else:
                # A barge-in or failure before the final result still closes immediately.
                await updates.aclose()

    def _closed(self, task):
        self.closing.discard(task)
        if not task.cancelled():
            task.exception()  # A close failure cannot invalidate an already final transcript.
