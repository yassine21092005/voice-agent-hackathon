"""Consent is bound to the immediately preceding, ERP-generated readback."""
import json
import re
import unicodedata

from app.schemas import ChatMessage


def normalize(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()))


def speaks_english(text: str) -> bool:
    return bool(re.search(r"\b(please|would|could|available|how much|i want|my order|the order|read back|yes|i confirm)\b", normalize(text)))


def recap_text(review: dict, english: bool = False) -> str:
    if english and review.get("recapEn"):
        return review["recapEn"] + " Do you confirm this order?"
    return review["recap"] + " Confirmez-vous cette commande ?"


# A plain yes to the recap, as people say it on the phone. Anything else goes to Jev (jev_accepts_review), then the LLM.
YES = re.compile(
    r"(?:(?:oui|ouais|ok|okay|d accord|parfait|impeccable|nickel|c est bon|c est parfait|vas y|allez y|tout a fait|exactement|banco)"
    r"(?: (?:oui|je confirme|c est bien ca|c est bon|c est parfait|merci|tout a fait|vas y|allez y|envoie|parfait|nickel|ca marche))*"
    r"|je confirme(?: la commande)?|ca marche|yes(?: i confirm)?|i confirm)"
)
# Words that announce a change to the order: then never a confirmation, whatever Jev says. Plain remarks
# (« oui, mais pas de congelé hein ») go to Jev, which tells an agreement with a remark from a change.
DOUBT = re.compile(r"\b(non|plutot|attends?|attendez|change[rz]?|enleve[rz]?|retire[rz]?|ajoute[rz]?|rajoute[rz]?|annule[rz]?|finalement|pardon|quoi)\b")


def pending_review(messages: list[ChatMessage]) -> dict | None:
    """The review the caller is answering: [review_order result, spoken recap, caller's answer] end the history."""
    if len(messages) < 3 or messages[-1].role != "user":
        return None
    shown, result = messages[-2], messages[-3]
    if shown.role != "assistant" or result.role != "tool" or result.name != "review_order":
        return None
    try:
        review = json.loads(result.content)
        if not review.get("issues") and review.get("reviewToken") and shown.content in (recap_text(review), recap_text(review, True)):
            return review
    except (ValueError, TypeError, AttributeError, KeyError):
        pass
    return None


def accepted_review(messages: list[ChatMessage]) -> dict | None:
    """A plain yes right after the ERP's readback → that review (confirmed by the service, no LLM step)."""
    if len(messages) < 3 or messages[-1].role != "user" or not YES.fullmatch(normalize(messages[-1].content)):
        return None
    return pending_review(messages)


async def jev_accepts_review(messages: list[ChatMessage], threshold: float = 0.85) -> dict | None:
    """Jev (decision model, a few hundred ms, writes no text) decides whether a free-form answer accepts the recap just
    read (« allez, envoie-moi ça »). Only right after a clean readback, never when the answer hedges (« oui mais… »)."""
    review = pending_review(messages)
    if review is None or DOUBT.search(normalize(messages[-1].content)):
        return None
    from app.clients import get_jev_client

    jev = get_jev_client()
    if jev is None:
        return None
    try:
        p = await jev.yes_no(
            {"recapitulatif_lu_au_client": messages[-2].content, "reponse_du_client": messages[-1].content},
            "Le client accepte cette commande telle qu'elle vient d'être relue : il ne change ni produit, ni quantité, ni date. "
            "Une remarque ou une demande annexe (livraison, facture, message) avec un accord clair compte comme un oui.",
        )
    except Exception as e:  # Jev down or slow: the LLM path still works (it will re-read the order)
        print(f"[jev] accord non décidé ({type(e).__name__})", flush=True)
        return None
    print(f"[jev] accord sur la relecture : p={p:.2f}", flush=True)
    return review if p >= threshold else None


STOP = {"de", "du", "des", "la", "le", "les", "et", "avec", "sans", "en", "a", "au", "aux", "d", "l"}


def mentioned(name: str, text: str) -> bool:
    """« Daurade royale de ligne » is mentioned in « la daurade de ligne » : its meaningful words are (mostly) there."""
    n, words = normalize(name), set(normalize(text).split())
    if n in normalize(text):
        return True
    keys = [w for w in n.split() if w not in STOP and len(w) > 2]
    hits = sum(w in words for w in keys)
    return bool(keys) and hits >= min(2, len(keys))


def accepted_substitution(messages: list[ChatMessage]) -> tuple[str, str, float] | None:
    """Bind a choice to the previous spoken offer, its original SKU and requested amount."""
    if len(messages) < 3 or messages[-1].role != "user" or messages[-2].role != "assistant":
        return None
    answer, spoken = normalize(messages[-1].content), messages[-2].content
    if re.search(r"\b(non|pas|mais|sauf|plutot|attendez)\b", answer):
        return None
    for message in reversed(messages[:-2]):
        if message.role == "user":
            break
        if message.role != "tool" or message.name not in {"get_product_stock", "find_alternatives", "check_product"}:
            continue
        try:
            offer = json.loads(message.content)
            if message.name == "check_product":  # the same offer, nested: {"products": [{"id", "requested", "alternatives"}]}
                if len(offer.get("products") or []) != 1:
                    continue
                p0 = offer["products"][0]
                offer = {"productId": p0["id"], "requested": p0.get("requested"), "alternatives": p0.get("alternatives") or []}
            options = [p for p in offer["alternatives"] if mentioned(p["name"], spoken)]
            for i, p in enumerate(options):
                choice = mentioned(p["name"], answer) or (i == 0 and re.search(r"\b(premier|premiere)\b", answer)) or (i == 1 and re.search(r"\b(deuxieme|second|seconde)\b", answer))
                if choice or (len(options) == 1 and YES.fullmatch(answer)):
                    return offer["productId"], p["id"], offer["requested"]
        except (KeyError, TypeError, ValueError):
            continue
    return None


def classify_intent(text: str) -> str:
    q = normalize(text)
    for label, words in (
        ("réclamation", r"furieux|retard|reclamation|abime|litige|mecontent|rembours"),
        ("information stock", r"disponib|stock|reste|rupture|alternativ"),
        ("commande", r"command|panier|kilos?|confirme|finalem|plutot"),
        ("hors métier", r"meteo|politique|football"),
    ):
        if re.search(words, q):
            return label
    return "renseignement"


def stock_reply(question: str, result: dict) -> str | None:
    """Finish a single French availability inquiry directly from its one ERP result."""
    q = normalize(question)
    if speaks_english(question):
        return None
    if not re.search(r"\b(stock|disponible\w*|reste|renseignement|proposer|alternative\w*)\b", q):
        return None
    if re.search(r"\b(commande\w*|ajout\w*|reserve\w*|compare\w*|pourquoi|facture|reclamation|et aussi)\b", q):
        return None
    if re.search(r"\b(?:et|ou)\b", q.replace("et demi", "").replace("et demie", "")):
        return None
    if not all(k in result for k in ("name", "requested", "deliverable", "unit", "alternatives")):
        return None
    unit = {"kg":"kilos", "piece":"pièces", "box":"colis", "dozen":"douzaines", "liter":"litres"}[result["unit"]]
    def number(n):
        return format(n, "g").replace(".", ",")
    qty = result["deliverable"]
    opening = f"{result['name']} : {number(qty)} {unit} livrables" if qty > 0 else f"{result['name']} : en rupture"
    if qty >= result["requested"]:
        return opening + "."
    if re.search(r"\bcombien\b", q) and not re.search(r"\b(?:\d+|un|une|deux|trois|quatre|cinq)\s+(?:kilo|kg|colis|piece|litre|douzaine)", q):
        return opening + ". Quelle quantité souhaitez-vous pour que je vérifie un remplacement ?"
    if result.get("requiresCallback"):
        return opening + ". Votre établissement demande un appel avant tout remplacement. Souhaitez-vous un rappel ?"
    if not result["alternatives"]:
        return opening + ". Aucun remplacement ne couvre cette quantité. Souhaitez-vous un rappel ?"
    options = [f"{p['name']}, {p['reason'].lower()}, à {number(p['quotedPrice'])} euros par unité" for p in result["alternatives"]]
    return opening + ". Pour cette quantité, je peux proposer " + " ou ".join(options) + ". Cela vous conviendrait-il ?"


def safe_prefix(text: str) -> int:
    """Stream neutral words immediately; hold a possible commitment until its sentence is complete."""
    starters = ("commande", "confirm", "valid", "réserv", "reserv", "order", "je", "j'", "j’", "c'est", "c’est")
    for word in re.finditer(r"[\w'’]+", text.lower()):
        part = word.group()
        if any(part.startswith(s) or (word.end() == len(text) and s.startswith(part)) for s in starters):
            return word.start()
    return len(text)


def safe_sentence(text: str) -> str:
    # Only the local confirmation handler may announce a committed sale.
    claim = r"(?:commande.{0,35}(?:confirm[eé]e|valid[eé]e|enregistr[eé]e d[eé]finitivement)|(?:je (?:vous )?confirme|j.ai (?:confirm[eé]|valid[eé])).{0,24}(?:commande|r[eé]servation)|c.est (?:confirm[eé]|valid[eé])|order.{0,20}(?:confirmed|approved))"
    if re.search(claim, text, re.I):
        return "Vérifions le statut de la commande ensemble. "
    return text
