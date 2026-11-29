"""ElevenLabs TTS, streaming endpoint: POST /v1/text-to-speech/{voice}/stream → mp3 chunks (audio/mpeg)."""

import httpx

from app.services.spoken_french import spoken_french

from .base import TTSClient, TTSResult
from .http import body_chunks, http_client, post_stream


LEA_VOICE = "OZ0L6eISlOejga3XjDFt"  # Talia – Warm Soft Guide


class ElevenLabsTTS(TTSClient):
    name = "elevenlabs"

    def __init__(
        self,
        api_key: str,
        model: str = "eleven_flash_v2_5",  # ~100 ms, French OK, cheapest; eleven_v4_turbo = same latency, more expressive
        voice: str = LEA_VOICE,
        language: str = "fr",
        http: httpx.AsyncClient | None = None,
    ):
        self.api_key, self.model, self.voice, self.language, self.http = api_key, model, voice, language, http

    def build_body(self, text: str) -> dict:
        body = {"text": spoken_french(text) if self.language == "fr" else text, "model_id": self.model,
                "voice_settings": {"stability": 0.5, "similarity_boost": 0.75, "style": 0.0, "speed": 1.0}}
        if "multilingual_v2" not in self.model:  # language_code is refused by eleven_multilingual_v2
            body["language_code"] = self.language
        return body

    async def synthesize(self, text: str, voice: str | None = None) -> TTSResult:
        return await self.stream_format(text, voice, "mp3_44100_128")

    async def stream_format(self, text: str, voice: str | None, output_format: str) -> TTSResult:
        res = await post_stream(
            self.http or http_client(),
            f"https://api.elevenlabs.io/v1/text-to-speech/{voice or self.voice}/stream?output_format={output_format}",
            who="elevenlabs tts",
            headers={"xi-api-key": self.api_key},
            json=self.build_body(text),
        )
        return TTSResult("audio/pcm" if output_format.startswith("pcm_") else "audio/mpeg", body_chunks(res))
