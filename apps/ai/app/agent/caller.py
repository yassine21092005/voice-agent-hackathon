"""
Caller preload (voice mode): once the client on the line is identified, the model gets a "Client en ligne" block
with their persona sheet summary, usual basket, account status (balance, blocked), orders already planned and
open complaints, so it doesn't need get_client / get_client_balance / get_client_history calls for the basics.

Where it goes: NOT in the system prompt string. The system prompt stays byte-identical for every turn and every
caller (it is the cached prefix: tools → system). The block travels as `LLMRequest.context`, which each provider
places right AFTER the static system prompt (Anthropic: a second system block after the cache breakpoint;
OpenAI: appended to the system message, after the static prefix; Gemini: a second system part).
The static prefix stays cached for everyone; only the conversation part is re-cached, once, when the block appears.

Identification (CallerState.update, after each round of tools):
  - a successful tool call with a `clientId` argument (get_client, check_product, create_draft_order…) → that client;
  - a successful `search` whose top client hit is clearly the one (score ≥ 60 and 20 points ahead of the next client)
    → that client, if none is known yet. An ambiguous search identifies nobody: the model asks, then its next call
    with a clientId identifies the caller.
"""

import asyncio
import re
import traceback
from dataclasses import dataclass

from app.config import settings
from app.schemas import ToolCall, ToolResultEvent
from app.tools.erp import ErpClient, enc

from .prompts import get_meta

CLIENT_MIN_SCORE = 60  # search score (0-100) for a client hit to count as an identification
CLIENT_GAP = 20  # … and at least this far ahead of the next client hit
MAX_USUAL = 8
MAX_OPEN_ISSUES = 4
MAX_NOTES = 3
DAYS_FR = {"mon": "lun", "tue": "mar", "wed": "mer", "thu": "jeu", "fri": "ven", "sat": "sam", "sun": "dim"}
STATUS_FR = {"draft": "brouillon", "confirmed": "confirmée", "prepared": "préparée"}
ACCOUNT_FR = {"active": "actif", "blocked": "bloqué", "prospect": "prospect"}
UNITS_FR = {"piece": "pièce", "dozen": "douzaine", "box": "colis", "liter": "litre"}
# " · 06 09 41 27 88" / " · chef@table.fr" after a person's role: not needed on the phone, not sent to the model
CONTACT = re.compile(r"\s·\s(?:\+?\d[\d .]{7,}\d|[\w.+-]+@[\w-]+\.[\w.]+)")


@dataclass
class CallerState:
    """Who is on the line in one voice conversation (kept across turns with the history)."""

    client_id: str | None = None
    block: str | None = None

    def update(self, calls: list[ToolCall], results: list[ToolResultEvent]) -> str | None:
        """The newly identified client id after a round of tools, or None if nothing changed."""
        found: str | None = None
        for call, result in zip(calls, results, strict=False):
            if not result.ok:
                continue
            arg = call.arguments.get("clientId")
            if isinstance(arg, str) and arg.startswith("cli_"):
                found = arg
            elif call.name == "search" and not self.client_id and not found:
                found = clear_client_hit(result.result)
        if found and found != self.client_id:
            self.client_id = found
            return found
        return None


def clear_client_hit(results) -> str | None:
    """The client of a search when it is clearly the one: good score and well ahead of the next client.
    "fanal estaque" → Le Fanal (80) vs Le Ruhl d'Estaque (43): yes. "malmousque" → three clients at 80: no (ask)."""
    clients = [r for r in results or [] if isinstance(r, dict) and r.get("type") == "client"]
    if not clients:
        return None
    best, rest = clients[0], clients[1:]
    score = best.get("score")
    if score is None:  # no score: only an unambiguous single client
        return best["id"] if not rest else None
    if score < CLIENT_MIN_SCORE or (rest and score - (rest[0].get("score") or 0) < CLIENT_GAP):
        return None
    return best["id"]


async def refresh(caller: CallerState, calls: list[ToolCall], results: list[ToolResultEvent], erp: ErpClient) -> bool:
    """Update the caller after a round of tools; rebuild the block if the client changed. True if the block changed."""
    client_id = caller.update(calls, results)
    if not client_id:
        return False
    try:
        caller.block = await build_caller_block(client_id, erp)
    except Exception:  # never break the turn for a preload: the model can still call get_client
        print(f"[caller] préchargement impossible pour {client_id} :", flush=True)
        traceback.print_exc()
        caller.block = None
    return True


async def build_caller_block(client_id: str, erp: ErpClient) -> str:
    """The "Client en ligne" text: ERP data (fresh) + persona sheet from DATA_DIR/context/clients (how they talk)."""
    client, events, meta = await asyncio.gather(
        erp.get(f"/api/clients/{enc(client_id)}"),
        erp.get(f"/api/clients/{enc(client_id)}/events", {"sort": "open", "limit": 10}),
        get_meta(),
    )
    today = meta.get("today") or ""
    lines = [f"# Client en ligne : {client['name']} (id {client['id']})"]

    days = ", ".join(DAYS_FR.get(d, d) for d in client.get("deliveryDays") or [])
    lines.append(f"Type : {client.get('type')} ; zone {client.get('zone')}, livré {days or '?'} ; commercial : {client.get('salesRep')}.")

    if client.get("status") == "blocked":
        lines.append(
            "COMPTE BLOQUÉ : aucune commande ni promesse de livraison. Rester courtois, ne pas citer les montants, "
            "prendre le message pour la comptabilité (log_client_event)."
        )
    over = client.get("outstanding", 0) > client.get("creditLimit", 0) > 0
    lines.append(
        f"Compte : {ACCOUNT_FR.get(client.get('status'), client.get('status'))} ; encours {eur(client.get('outstanding'))} pour un plafond de {eur(client.get('creditLimit'))}"
        f" ; échu {eur(client.get('overdue'))}{' ; AU-DESSUS DU PLAFOND' if over else ''} ; paiement à {client.get('paymentTermsDays')} jours."
    )
    if client.get("preferences"):
        lines.append(f"Préférences : {client['preferences']}")

    lines.extend(persona_lines(client, skip=client.get("preferences") or ""))

    notes = (client.get("notes") or [])[-MAX_NOTES:]
    if notes:
        lines.append("Notes récentes :\n" + "\n".join(f"- {n['at'][:10]} {n['author']} : {n['text']}" for n in notes))

    usual = (client.get("usual") or [])[:MAX_USUAL]
    if usual:
        lines.append(
            "Panier habituel (quantité de la dernière fois, moyenne) : "
            + " ; ".join(f"{u['productName']} {num(u['lastQty'])} {unit_fr(u['unit'])} (moy. {num(u['avgQty'])})" for u in usual)
        )

    # Orders for a later day than today's (today's are already on the trucks): the "demain" the caller talks about.
    planned = [
        o for o in client.get("recentOrders") or [] if o.get("deliveryDate", "") > today and o.get("status") in STATUS_FR
    ]
    if planned:
        lines.append(
            "Commandes déjà prévues (ne pas en créer une deuxième pour le même jour) : "
            + " ; ".join(f"{o['number']} (id {o['id']}) livraison {o['deliveryDate']}, {STATUS_FR[o['status']]}" for o in planned)
        )

    open_issues = [e for e in events if e.get("status") == "open"][:MAX_OPEN_ISSUES]
    if open_issues:
        lines.append(
            "Dossiers ouverts :\n"
            + "\n".join(f"- {e['at'][:10]} {e['title']}{order_ref(e)}" for e in open_issues)
        )
    return "\n".join(lines)


def order_ref(event: dict) -> str:
    return f" (commande {event['orderNumber']})" if event.get("orderNumber") else ""


# ── persona sheet (DATA_DIR/context/clients/c0001-….md) ──


def persona_file(client: dict):
    folder = settings.data_dir / "context" / "clients"
    code = (client.get("code") or client["id"].replace("cli_", "c")).lower()
    try:
        return next((p for p in sorted(folder.iterdir()) if p.name.lower().startswith(f"{code}-")), None)
    except OSError:
        return None


def persona_lines(client: dict, skip: str = "") -> list[str]:
    """Who they are and how they talk, from the persona sheet: people (no phone / e-mail), CRM line (unless it repeats
    `skip`, the ERP preferences), dislikes, how to talk."""
    path = persona_file(client)
    if not path:
        return []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    out: list[str] = []
    temper = re.search(r"^\|\s*Tempérament\s*\|\s*(.+?)\s*\|\s*$", text, re.M)
    if temper:
        out.append(f"Tempérament : {temper[1]}")
    people = section(text, "Les personnes")
    if people:
        bullets = [line.rstrip() for line in people.splitlines() if line.strip().startswith("-")]
        cleaned = [CONTACT.sub("", line).replace("**", "") for line in bullets]
        out.append("Personnes :\n" + "\n".join(cleaned))
    crm = re.search(r"^Fiche CRM : _?(.+?)_?\s*$", text, re.M)
    if crm and crm[1].strip() != skip.strip():
        out.append(f"Fiche CRM : {crm[1]}")
    for title, label in (("Ce qui les agace", "Ce qui l'agace"), ("Comment leur parler", "Comment lui parler")):
        body = section(text, title)
        if body:
            out.append(f"{label} : " + " ; ".join(line.lstrip("-* ").strip() for line in body.splitlines() if line.strip()))
    return out


def section(text: str, title: str) -> str:
    m = re.search(rf"^## +{re.escape(title)}\s*$\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m[1].strip() if m else ""


def num(n) -> str:
    """3.5 → "3,5", 4.0 → "4"."""
    if not isinstance(n, int | float):
        return str(n)
    s = f"{round(n, 2):.2f}".rstrip("0").rstrip(".")
    return s.replace(".", ",")


def unit_fr(unit: str) -> str:
    return UNITS_FR.get(unit, unit)


def eur(n) -> str:
    if not isinstance(n, int | float):
        return "?"
    return f"{n:,.2f}".replace(",", " ").replace(".", ",") + " €"
