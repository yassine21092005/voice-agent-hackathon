"""Run in the AI environment. Synthesizes 2 short, fictional phrases per model, without storing audio or printing keys."""

import asyncio
import json
import time
from app.clients import get_tts_client
from app.clients.elevenlabs import ElevenLabsTTS


async def main():
    base = get_tts_client()
    if not isinstance(base, ElevenLabsTTS):
        raise SystemExit("Configure ElevenLabs to compare real speech.")
    for i, phrase in enumerate(
        ("Je vous écoute. Est-ce un bon moment ?", "La date limite est le 2026-11-25. Le lot est à 12,50 €.")
    ):
        for model in (
            ("eleven_multilingual_v2", "eleven_flash_v2_5") if i else ("eleven_flash_v2_5", "eleven_multilingual_v2")
        ):
            try:
                async with asyncio.timeout(10):
                    tts = ElevenLabsTTS(base.api_key, model, base.voice, base.language)
                    start = time.perf_counter()
                    r = await tts.synthesize(phrase)
                    await anext(r.chunks)
                    first = round(1000 * (time.perf_counter() - start))
                    async for _ in r.chunks:
                        pass
                    print(
                        json.dumps(
                            {
                                "phrase": i + 1,
                                "model": model,
                                "firstMs": first,
                                "totalMs": round(1000 * (time.perf_counter() - start)),
                            }
                        )
                    )
            except Exception as exc:
                print(json.dumps({"model": model, "error": type(exc).__name__}))


if __name__ == "__main__":
    asyncio.run(main())
