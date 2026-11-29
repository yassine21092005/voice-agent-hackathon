"""Alternating warm/cold-prefix measurements for the two real voice prompts."""
import asyncio
import json
import time
import re
import sys
from pathlib import Path

from app.agent import prompts
from app.clients import anthropic, get_voice_llm_client
from app.clients.base import LLMRequest, LLMText, LLMUsage
from app.schemas import ChatMessage
from app.tools import all_tools


async def fixture_meta():
    return {"today":"2026-11-23", "company":"Banc vocal fictif"}


async def main():
    prompts.get_meta = fixture_meta
    current = await prompts.build_system_prompt("voice")
    old_rules = Path("/probe/old-rules.txt").read_text("utf-8")
    assert prompts.VOICE_RULES in current and old_rules != prompts.VOICE_RULES
    systems = {"current":current,"previous":current.replace(prompts.VOICE_RULES,old_rules)}
    tools = [t.info for t in all_tools() if t.name != "confirm_order"]
    client = get_voice_llm_client()
    original_sse = anthropic.sse_json
    began, first = 0, None

    async def timing_events(response):
        nonlocal first
        async for ev in original_sse(response):
            delta = ev.get("delta", {})
            if first is None and ev.get("type") == "content_block_delta" and any(
                    delta.get(k) for k in ("text", "partial_json", "thinking")):
                first = round(1000*(time.perf_counter()-began))
            yield ev

    anthropic.sse_json = timing_events
    for rep in range(10):
        row = {}
        for name in (("current","previous") if rep%2 else ("previous","current")):
            req = LLMRequest(system=systems[name],tools=tools,max_tokens=750,
                             messages=[ChatMessage(role="user",content="Bonjour, qui êtes-vous ?")])
            began = time.perf_counter()
            first = None
            cache = 0
            async for event in client.stream(req):
                if isinstance(event,LLMText) and event.delta.strip() and first is None:
                    first = round((time.perf_counter()-began)*1000)
                if isinstance(event,LLMUsage):
                    cache = event.cache_read_input_tokens or 0
            if first is None:
                raise RuntimeError("No timed provider delta was received for "+name)
            row[name] = {"ttftMs":first,"cacheRead":cache,"systemCharacters":len(systems[name])}
        print(json.dumps(row),flush=True)


async def available():
    try:
        client = get_voice_llm_client()
        request = LLMRequest(system="Réponds en un mot.",tools=[],max_tokens=32,
                             messages=[ChatMessage(role="user", content="Bonjour")])
        async for event in client.stream(request):
            if isinstance(event, LLMText) and event.delta.strip():
                print("model available")
                return True
    except Exception as error:
        status = re.search(r"HTTP (\d{3})", str(error))
        print(type(error).__name__,status[1] if status else "")
    return False


if __name__ == "__main__":
    if "--probe" in sys.argv:
        raise SystemExit(0 if asyncio.run(available()) else 2)
    asyncio.run(main())
