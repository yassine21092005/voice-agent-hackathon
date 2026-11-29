"""Paired provider-only probes, run inside the dev AI image. Outputs durations only."""
import asyncio
import io
import json
import time
import wave
from array import array
from pathlib import Path

from app.clients import get_stt_client, get_tts_client
from app.clients.elevenlabs import ElevenLabsTTS
from app.services.spoken_french import spoken_french


async def main():
    stt, tts = get_stt_client(), get_tts_client()
    assert stt.name == "soniox" and tts.name == "elevenlabs"
    path = Path("/fixtures/identity.wav")
    with wave.open(str(path)) as wav:
        rate = wav.getframerate()
        samples = array("h", wav.readframes(wav.getnframes()))
    end, frame = len(samples), rate//100
    while end>frame and sum(x*x for x in samples[end-frame:end]) < frame*230**2:
        end -= frame
    buf = io.BytesIO()
    with wave.open(buf, "wb") as out:
        out.setparams((1,2,rate,0,"NONE",""))
        out.writeframes(samples[:end].tobytes())
    data = buf.getvalue()
    config = stt.start_request

    async def listen(endpoint):
        def request(hint):
            req = config(hint)
            if not endpoint:
                req.pop("max_endpoint_delay_ms", None)
            return req

        stt.start_request = request
        released = None
        async def speech():
            nonlocal released
            t0 = time.perf_counter()
            stride = rate//5
            for i in range(0,len(data),stride):
                yield data[i:i+stride]
                elapsed = (min(len(data), i+stride)-44)/(2*rate)
                await asyncio.sleep(max(0, t0+elapsed-time.perf_counter()))
            released = time.perf_counter()
        updates = stt.transcribe_stream(speech(), "audio/wav", "Léa")
        try:
            async for update in updates:
                if update.final:
                    final = time.perf_counter()
                    await updates.aclose()
                    return {"ms":round(1000*(final-released)), "closeMs":round(1000*(time.perf_counter()-final)),
                            "intact":"qui" in update.text.lower() and "vous" in update.text.lower()}
        finally:
            await updates.aclose()
        raise RuntimeError("Missing final transcription.")

    async def speak(preset):
        class Probe(ElevenLabsTTS):
            def build_body(self, text):
                body = super().build_body(text)
                if preset != "female_explicit":
                    body.pop("voice_settings",None)
                return body
        voice = "JBFqnCBsd6RMkjVDRZzb" if preset == "legacy_voice" else tts.voice
        provider = Probe(tts.api_key,tts.model,voice,tts.language,tts.http)
        start = time.perf_counter()
        result = await provider.synthesize("Bonjour, je vous écoute.")
        first = None
        clip = bytearray() if rep == 0 and preset == "female_explicit" else None
        async for chunk in result.chunks:
            if clip is not None:
                clip.extend(chunk)
            if first is None and chunk:
                first = round(1000*(time.perf_counter()-start))
        if clip is not None and clip:
            Path("/output/lea.mp3").write_bytes(clip)
        return first

    for rep in range(10):
        row={}
        for endpoint in ([False,True] if rep%2==0 else [True,False]):
            row["endpoint_650" if endpoint else "endpoint_default"] = await listen(endpoint)
        presets=["legacy_voice","female_default","female_explicit"]
        for i in range(3):
            key=presets[(i+rep)%3]
            row[key]=await speak(key)
        start=time.perf_counter()
        for _ in range(1000):
            spoken_french("Les St-Jacques sont à 18,50 € pour 2,5 kg, DLC 2026-11-25.")
        row["normalization_ms_per_sentence"]=(time.perf_counter()-start)
        print(json.dumps(row), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
