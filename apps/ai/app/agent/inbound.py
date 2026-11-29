"""Narrow first-turn shortcuts for the inbound voice desk. All quantities come from live ERP tools."""
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from uuid import uuid4

from app.tools.catalog import SCORE_GAP
from app.schemas import ChatMessage, TextEvent, ToolCall, ToolCallEvent, ToolResultEvent
from .checkout import normalize, stock_reply

IDENTITY = "Je suis Léa, votre assistante commerciale. Comment puis-je vous aider ?"
GREETINGS = {"bonjour": "Bonjour, je vous écoute.", "bonsoir": "Bonsoir, je vous écoute.",
             "hello": "Hello, how can I help?", "hi": "Hello, how can I help?"}
IDENTITY_QUESTIONS = {"qui etes vous", "comment vous appelez vous", "a qui ai je affaire", "a qui ai je l honneur"}
CONFIRMED = "C'est confirmé, votre commande est enregistrée."
# Only public, exact, invariant sentences are eligible for audio reuse.
CACHEABLE = frozenset((*GREETINGS.values(), "Je suis Léa, votre assistante commerciale.", "Comment puis-je vous aider ?", CONFIRMED))


def introduction(text: str) -> str | None:
    words = normalize(text)
    if re.sub(r"^(?:bonjour|bonsoir|allo) ", "", words) in IDENTITY_QUESTIONS:
        return IDENTITY
    return GREETINGS.get(words)


def enquiry(text: str) -> tuple[str, float] | None:
    # Preserve decimals before stripping punctuation and accents.
    words = normalize(re.sub(r"(?<=\d)[.,](?=\d)", " virgule ", text))
    words = re.sub(r"^(?:bonjour|bonsoir) ", "", words)
    name = r"([a-z][a-z0-9 ]{1,65}?)"
    stock = re.fullmatch(r"combien de (?:kg|kilos?|kilogrammes?) de " + name + r" (?:(?:sont |sont ils )?disponibles?|avez vous en stock|vous reste t il)", words)
    if stock:
        product, qty = stock[1], 1.0
    else:
        # The following clause must explicitly ask for alternatives.
        match = re.fullmatch(r"(?:il me faut|auriez vous|avez vous) (un|une|\d{1,4}(?: virgule \d{1,3})?) (?:kilos?|kg)"
            r"( et demi[e]?)? de " + name + r" si (?:elle|il) (?:manque|est indisponible) que pouvez vous (?:me )?proposer"
            r"(?: je demande juste un renseignement)?", words)
        if not match:
            return None
        qty = (1 if match[1] in {"un","une"} else float(match[1].replace(" virgule ", "."))) + (.5 if match[2] else 0)
        product = match[3]
    if qty <= 0 or re.search(r"\b(et|ou|pour|demain|hier|aujourd|livraison|client|commande|sauf|sans|avec|si|mais|pas)\b", product):
        return None
    return product, qty


async def quick_answer(question: str, messages: list[ChatMessage], run: Callable[[ToolCall], Awaitable[ToolResultEvent]]
                       ) -> AsyncIterator[TextEvent | ToolCallEvent | ToolResultEvent]:
    reply = introduction(question)
    if reply:
        yield TextEvent(delta=reply)
        return
    requested = enquiry(question) if len(messages) == 1 else None
    if not requested:
        return
    name, qty = requested
    lookup = ToolCall(id=uuid4().hex, name="search", arguments={"query": name, "types": ["product"]})
    yield ToolCallEvent(call=lookup)
    found = await run(lookup)
    yield found
    if not found.ok:
        yield TextEvent(delta="Je ne peux pas vérifier le catalogue pour le moment. Souhaitez-vous un rappel ?")
        return
    rows = found.result
    # Scores of 95 or 100 denote an exact alias or an exact match on the ERP's content tokens.
    # Numeric calibres can share those tokens, so a numeric query must match the full label.
    best = max((row.get("score", 0) for row in rows), default=0)
    candidates = [row for row in rows if row.get("score", 0) >= best - SCORE_GAP]
    if best < 95 or len(candidates) != 1 or (re.search(r"\d", name) and normalize(candidates[0]["label"]) != name):
        choices = [row["label"] for row in candidates if row.get("score", 0) >= 75][:2]
        yield TextEvent(delta=("Parlez-vous de " + " ou de ".join(choices) + " ?") if choices else
                        "Pouvez-vous préciser le nom ou la référence du produit ?")
        return
    check = ToolCall(id=uuid4().hex, name="get_product_stock", arguments={"productId": candidates[0]["id"], "qty": qty})
    yield ToolCallEvent(call=check)
    offer = await run(check)
    yield offer
    if not offer.ok:
        reply = "Je ne peux pas vérifier le stock pour le moment. Souhaitez-vous un rappel ?"
    elif offer.result.get("unit") != "kg":
        reply = f"Le produit {candidates[0]['label']} est vendu dans une autre unité. Quelle référence souhaitez-vous vérifier ?"
    else:
        reply = stock_reply(question, offer.result)
    if reply:
        yield TextEvent(delta=reply)
