"""
The agent loop — the heart of the service.

    system prompt + conversation ──► model ──► text? ──────────────► stream it ──► done
                                       │
                                       └► tool calls ─► run them (ERP API) ─► append results ─► model again …

`run_agent` is an async generator of ChatStreamEvent: exactly the events POST /chat streams.
It APPENDS the new assistant / tool messages to `messages`, so a caller that keeps that list
(voice session, CLI) keeps the full history, including the ids returned by tools.

Interrupting: cancel the task that iterates it (asyncio). Nothing is yielded after a cancellation.
"""

import asyncio
import json
import re
import time
import traceback
from collections.abc import AsyncIterator, Callable

from app.clients import LLMClient, LLMRequest, LLMText, LLMToolCall, LLMUsage
from app.config import settings
from app.schemas import (
    ChatMessage,
    ChatMode,
    ChatStreamEvent,
    DoneEvent,
    ErrorEvent,
    TextEvent,
    ToolCall,
    ToolCallEvent,
    ToolResultEvent,
    Usage,
)
from app.tools import ErpClient, Tool, ToolContext

from .caller import CallerState, refresh
from .checkout import accepted_review, accepted_substitution, jev_accepts_review, recap_text, safe_prefix, safe_sentence, speaks_english, stock_reply
from .inbound import CONFIRMED, quick_answer
from .prompts import build_system_prompt

GIVE_UP = "Désolé, je n'ai pas réussi à aller au bout. Pouvez-vous reformuler ?"


async def stream_model(llm: LLMClient, request: LLMRequest):
    async with asyncio.timeout(30):
        async for event in llm.stream(request):
            yield event


async def run_agent(
    messages: list[ChatMessage],  # conversation so far, ending with the user's message (no system message)
    *,
    llm: LLMClient,
    tools: list[Tool],
    mode: ChatMode = "chat",  # command = single turn, act-first
    actor_name: str | None = None,
    max_steps: int | None = None,
    caller: CallerState | None = None,  # voice: who is on the line, kept by the caller across turns (caller.py)
    session_id: str | None = None,
    order_id: str | None = None,  # web "Vue client": the conversation works on this one basket only
    on_first_token: Callable[[], None] | None = None,
    campaign: dict | None = None,  # outbound campaign call (services/campaigns.py): offer, product, price, client
    inbound_desk: bool = False,
    system_override: str | None = None,  # outbound campaign call: its own role and rules instead of the inbound desk
) -> AsyncIterator[ChatStreamEvent]:
    started = time.perf_counter()
    actor = "ai_chat" if mode == "chat" else "voice_agent"
    review = accepted_review(messages)
    if review is None:
        # "oui c'est bon", "vas-y, envoie" … : the strict pattern missed it, Jev decides in a few hundred ms (no LLM step).
        review = await jev_accepts_review(messages)
    ctx = ToolContext(erp=ErpClient(actor, actor_name), actor=actor, session_id=session_id, order_id=order_id, accepted_review=review,
                      accepted_substitution=accepted_substitution(messages), campaign=campaign)
    usage = Usage(input_tokens=0, output_tokens=0)

    try:
        if ctx.accepted_review:
            english = speaks_english(messages[-1].content)
            call = ToolCall(id="approval_" + str(time.time_ns()), name="confirm_order", arguments={"orderId": ctx.accepted_review["orderId"]})
            yield ToolCallEvent(call=call)
            result = await execute_tool(call, tools, ctx)
            yield result
            messages.extend([ChatMessage(role="assistant", tool_calls=[call]), ChatMessage(role="tool", name=call.name, tool_call_id=call.id, content=to_json(result.result))])
            # Spoken: no order number read aloud (it is on screen, in the ERP and in the audit trail).
            text = (CONFIRMED if result.ok
                    else f"Statut à vérifier. {result.result['error']}")
            if english:
                text = f"Your order {result.result['number']} is confirmed." if result.ok else "I could not verify the order status. A staff member should check it."
            msg = ChatMessage(role="assistant", content=text)
            messages.append(msg)
            yield TextEvent(delta=text)
            yield DoneEvent(message=msg, usage=usage, ms=ms_since(started))
            return
        if inbound_desk and mode == "voice" and campaign is None and system_override is None:
            async def checked(call: ToolCall) -> ToolResultEvent:
                result = await execute_tool(call, tools, ctx)
                messages.extend([ChatMessage(role="assistant", tool_calls=[call]),
                                 ChatMessage(role="tool", name=call.name, tool_call_id=call.id, content=to_json(result.result))])
                return result

            async for event in quick_answer(messages[-1].content, messages, checked):
                yield event
                if isinstance(event, TextEvent):
                    reply = ChatMessage(role="assistant", content=event.delta)
                    messages.append(reply)
                    yield DoneEvent(message=reply, usage=usage, ms=ms_since(started))
                    return
        system = system_override or await build_system_prompt(mode, actor_name)
        # Per-call facts go AFTER the static prefix (LLMRequest.context), so the prompt cache still hits.
        basket = (f"Le commercial a ouvert le panier {order_id}. Utilise get_order pour en lire le client et les lignes. "
                  "Travaille uniquement sur ce panier.") if order_id else None
        context = "\n\n".join(filter(None, [caller.block if caller else None, basket])) or None
        # confirm_order is never offered to the model: the service confirms by itself on the caller's "yes" to review_order.
        request = LLMRequest(system=system, messages=messages, tools=[t.info for t in tools if t.name != "confirm_order"],
                             context=context, max_tokens=4092 if mode != "chat" else None)
        question = messages[-1].content
        said_something = False

        for _step in range(max_steps or settings.max_steps):
            # 1. Ask the model. Stream the text as it comes; collect the tool calls.
            text = ""
            pending = ""
            calls: list[ToolCall] = []
            async for ev in stream_model(llm, request):
                match ev:
                    case LLMText(delta=delta):
                        if on_first_token:
                            on_first_token()
                            on_first_token = None
                        # keep words apart when the model speaks again after a tool call
                        shown = f" {delta}" if said_something and not text and not delta[:1].isspace() else delta
                        text += delta
                        pending += shown
                        while end := re.search(r"[.!?…](?:\s+|$)", pending):
                            yield TextEvent(delta=safe_sentence(pending[:end.end()]))
                            pending = pending[end.end():]
                        prefix = safe_prefix(pending)
                        if prefix:
                            yield TextEvent(delta=pending[:prefix])
                            pending = pending[prefix:]
                    case LLMToolCall(call=call):
                        calls.append(call)
                        if mode != "voice":
                            yield ToolCallEvent(call=call)
                    case LLMUsage(input_tokens=i, output_tokens=o, cache_creation_input_tokens=cw, cache_read_input_tokens=cr):
                        usage.input_tokens += i or 0
                        usage.output_tokens += o or 0
                        if cw is not None:
                            usage.cache_creation_input_tokens = (usage.cache_creation_input_tokens or 0) + cw
                        if cr is not None:
                            usage.cache_read_input_tokens = (usage.cache_read_input_tokens or 0) + cr
            if pending:
                yield TextEvent(delta=safe_sentence(pending))
            said_something = said_something or bool(text)

            # 2. No tool call → that was the final answer.
            if not calls:
                message = ChatMessage(role="assistant", content=text)
                messages.append(message)
                yield DoneEvent(message=message, usage=usage, ms=ms_since(started))
                return

            # In voice mode the waiting-phrase clock starts at dispatch, after model streaming finishes.
            if mode == "voice":
                for call in calls:
                    yield ToolCallEvent(call=call)
            # 3. Run the tools (in parallel), append the results, loop.
            messages.append(ChatMessage(role="assistant", content=text, tool_calls=calls))
            reads = {"search", "get_product_stock", "get_price", "find_alternatives", "get_client", "get_context", "search_context", "get_order",
                     "check_product", "get_recent_orders", "get_client_balance", "get_client_history"}
            if all(call.name in reads for call in calls):
                results = await asyncio.gather(*(execute_tool(call, tools, ctx) for call in calls))
            else:
                results = [await execute_tool(call, tools, ctx) for call in calls]
            for r in results:
                messages.append(ChatMessage(role="tool", tool_call_id=r.call_id, name=r.name, content=to_json(r.result)))
                yield r
            # 4. Caller just identified (or changed): preload their sheet for the next model call.
            if caller is not None and await refresh(caller, calls, list(results), ctx.erp):
                request.context = "\n\n".join(filter(None, [caller.block, basket])) or None
            # 5. Deterministic endings, no second model step: a plain stock question, and the order readback.
            if mode == "voice" and len(results) == 1 and results[0].name in {"get_product_stock", "find_alternatives"} and results[0].ok:
                answer = stock_reply(question, results[0].result)
                if answer:
                    msg = ChatMessage(role="assistant", content=answer)
                    messages.append(msg)
                    yield TextEvent(delta=answer)
                    yield DoneEvent(message=msg, usage=usage, ms=ms_since(started))
                    return
            if results[-1].name == "review_order" and results[-1].ok:
                review = results[-1].result
                text = ("La commande reste en brouillon. " + " ".join(review["issues"][:2])
                        if review["issues"] else recap_text(review, speaks_english(question)))
                if review["issues"] and speaks_english(question):
                    text = "This order is still a draft. A staff member needs to review it before confirmation."
                msg = ChatMessage(role="assistant", content=text)
                messages.append(msg)
                yield TextEvent(delta=text)
                yield DoneEvent(message=msg, usage=usage, ms=ms_since(started))
                return
            if campaign is not None and any(r.name == "end_call" and r.ok for r in results):
                # Outbound call over: the agent's goodbye was its text of this step (if any); nothing more to say.
                message = ChatMessage(role="assistant", content=text)
                messages.append(message)
                yield DoneEvent(message=message, usage=usage, ms=ms_since(started))
                return

        # Safety net: the model kept calling tools.
        message = ChatMessage(role="assistant", content=GIVE_UP)
        messages.append(message)
        yield TextEvent(delta=GIVE_UP)
        yield DoneEvent(message=message, usage=usage, ms=ms_since(started))
    except Exception as e:  # provider down, bad key… (a cancellation is not an Exception: it just stops us)
        print(f"[agent] fournisseur indisponible ({type(e).__name__})", flush=True)
        yield ErrorEvent(message="Le service de réponse est indisponible. Vous pouvez réessayer ou demander un rappel.")


async def execute_tool(call: ToolCall, tools: list[Tool], ctx: ToolContext) -> ToolResultEvent:
    """Run one tool call. Never raises: errors become `{"error": ...}` so the model can explain or retry."""
    started = time.perf_counter()
    tool = next((t for t in tools if t.name == call.name), None)
    try:
        if not tool:
            raise LookupError(f"Outil inconnu : {call.name}")
        if call.name in {"add_order_line", "create_draft_order"}:
            lines = [call.arguments] if call.name == "add_order_line" else (call.arguments.get("lines") or [])
            for line in lines:
                original = line.get("substituteFor") or line.get("substitute_for")
                if original and (original, line.get("productId") or line.get("product_id"), line.get("qty")) != ctx.accepted_substitution:
                    raise ValueError("Présentez les alternatives livrables et demandez au client de choisir le remplacement.")
        if ctx.order_id:
            target = call.arguments.get("orderId") or call.arguments.get("order_id")
            if call.name == "create_draft_order" or (target and target != ctx.order_id):
                raise ValueError("Cet appel porte sur un autre panier. Reprenez le panier ouvert.")
        result = await tool.run(call.arguments, ctx)
        try:  # a value the model can't read back (datetime, set, object…) is the tool's error, not the turn's
            to_json(result)
        except (TypeError, ValueError) as e:
            raise TypeError(f"résultat de {call.name} non sérialisable en JSON : {e}") from e
        ok = True
    except Exception as e:
        print(f"[tool {call.name}] erreur :", flush=True)
        traceback.print_exc()
        ok, result = False, {"error": str(e) or type(e).__name__}
    return ToolResultEvent(call_id=call.id, name=call.name, ok=ok, result=result, ms=ms_since(started))


def ms_since(t0: float) -> int:
    return int((time.perf_counter() - t0) * 1000 + 0.5)


def to_json(value) -> str:
    """Compact JSON, accents kept (what the model reads back)."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
