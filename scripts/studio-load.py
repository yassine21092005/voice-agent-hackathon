"""In the AI environment: python scripts/studio-load.py http://localhost:4100 http://backend:4000 2."""

import asyncio
import json
import sys
import time
from urllib.parse import urlsplit
import httpx
from websockets.asyncio.client import connect


async def participant(i, ai, product_id):
    async with httpx.AsyncClient(base_url=ai, timeout=10) as http:
        await http.get("/studio/history")
        res = await http.post("/studio/start", json={"productId": product_id})
        res.raise_for_status()
        key = res.json()["ticket"]
        cookie = http.cookies.get("studio_session")
        url = ai.replace("http", "ws", 1) + "/voice/studio/" + key
        async with connect(url, additional_headers={"Cookie": "studio_session=" + cookie}) as ws:
            start = None
            first = None
            result = {}
            async with asyncio.timeout(25):
                async for raw in ws:
                    if isinstance(raw, bytes):
                        if start is not None and first is None:
                            first = round((time.perf_counter() - start) * 1000)
                        continue
                    m = json.loads(raw)
                    if m["type"] == "agent_done" and start is None:
                        start = time.perf_counter()
                        await ws.send(
                            json.dumps({"type": "text", "text": "Mauvais numéro." if i % 2 else "Non merci."})
                        )
                    elif m["type"] == "studio":
                        result = m["sample"]
            return {
                "id": result["id"],
                "outcome": result["outcome"],
                "receivedAudioMs": first,
                "turns": len(result["lines"]),
            }


async def main():
    ai, erp = sys.argv[1:3]
    if not all(urlsplit(u).hostname in {"localhost", "127.0.0.1", "backend", "ai"} for u in [ai, erp]):
        raise SystemExit("Local test services only.")
    count = int(sys.argv[3]) if len(sys.argv) > 3 else 2
    if not 1 <= count <= 5:
        raise SystemExit("Choose 1 to 5 real-provider rehearsals.")
    async with httpx.AsyncClient() as http:
        before = (await http.get(erp + "/api/campaigns/opportunities")).json()
        if not before:
            raise SystemExit("Aucun lot.")
        results = await asyncio.gather(*(participant(i, ai, before[0]["productId"]) for i in range(count)))
        after = (await http.get(erp + "/api/campaigns/opportunities")).json()
        assert before == after and len({r["id"] for r in results}) == count
        print(json.dumps(results, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())
