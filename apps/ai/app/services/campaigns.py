"""
Outbound campaigns — « Salle des appels » : N agents call N restaurateurs in parallel to clear stock that expires.

    ERP  GET /api/campaigns/targets   who to call, their usual quantity, tonight's price (cost floor), what is at risk
    Jev  score each prospect          "how likely is this client to take this offer tonight?" → call the best first
    LLM  one agent per call           pitch, objection, quantity → place_campaign_order → review_order
         + one simulated client       plays the client's real persona sheet (data/context/clients/*.md): there is no
                                      phone line in the kit, so the other side is an LLM that talks like them
    ERP  review + confirm             the "yes" to the ERP's readback confirms (service-side, no LLM step); stock is
                                      reserved under the ERP's lock: parallel calls can't sell the same kilo twice

State lives in memory (this process); the web page polls GET /campaigns/{id}. Every result also lands in the ERP:
orders (createdBy = campagne-ia) and one "call" event per client.
"""

from __future__ import annotations

import asyncio
import hashlib
import re
import time
import uuid
from contextlib import suppress
from dataclasses import dataclass, field

from app.agent import run_agent
from app.agent.checkout import YES, normalize
from app.agent.loop import execute_tool
from app.agent.prompts import french_date
from app.clients import LLMRequest, LLMText, LLMUsage, get_jev_client, get_voice_llm_client
from app.config import settings
from app.schemas.studio import Offer
from .sales_dialogue import BARGAIN, DECLINE, GOODBYE, NO_MORE, counter_line, plain
from app.schemas import ChatMessage, DoneEvent, ErrorEvent, TextEvent, ToolCall, ToolCallEvent, ToolResultEvent
from app.tools import TOOLS, ErpClient, ToolContext, campaign_tools
from app.tools.erp import enc

ACTOR_NAME = "campagne-ia"
MAX_AGENT_TURNS = 9
PERSONA_CHARS = 3500
MOODS = (
    "pressé, tu sors du service et tu veux faire court",
    "de bonne humeur, curieux de ce qu'on te propose",
    "méfiant sur la fraîcheur des fins de lot",
    "tu as déjà ce qu'il te faut pour demain",
    "tu cherches à faire une bonne affaire",
    "fatigué mais poli",
)


# ───────── state ─────────


@dataclass
class Line:
    who: str  # agent | client | system
    text: str
    at: float = field(default_factory=time.time)


@dataclass
class Call:
    client_id: str
    name: str
    type: str
    contact: str | None
    contact_role: str | None
    sales_rep: str | None
    preferences: str
    persona: str | None
    reason: str
    orders90d: int
    usual_qty: float | None
    suggested_qty: float
    price: float
    offer_price: float
    already_ordered: float
    jev: float | None = None  # 0..1: Jev's estimate that this client takes the offer
    jev_ms: int | None = None
    status: str = "queued"  # queued | ringing | talking | sold | declined | callback | no_answer | skipped | error
    transcript: list[Line] = field(default_factory=list)
    tools: list[dict] = field(default_factory=list)
    order_id: str | None = None
    line_id: str | None = None
    order_number: str | None = None
    qty: float = 0.0
    quoted_pack: Offer | None = None
    offered_smaller: bool = False
    confirmed: bool = False
    outcome: str | None = None
    summary: str | None = None
    started_at: float | None = None
    ended_at: float | None = None
    agent_ms: list[int] = field(default_factory=list)  # client stops talking → agent's answer ready, per turn
    tokens_in: int = 0
    tokens_out: int = 0
    tokens_cache: int = 0

    def view(self, full: bool) -> dict:
        out = {
            "clientId": self.client_id, "name": self.name, "type": self.type, "contact": self.contact,
            "contactRole": self.contact_role, "reason": self.reason, "orders90d": self.orders90d, "usualQty": self.usual_qty,
            "suggestedQty": self.suggested_qty, "price": self.price, "offerPrice": self.offer_price,
            "alreadyOrdered": self.already_ordered, "jev": self.jev, "jevMs": self.jev_ms, "status": self.status,
            "orderId": self.order_id, "orderNumber": self.order_number, "qty": self.qty if self.confirmed else 0,
            "draftQty": self.qty, "amount": round(self.qty * self.offer_price, 2) if self.confirmed else 0,
            "outcome": self.outcome, "summary": self.summary, "turns": len(self.agent_ms),
            "agentMs": round(sum(self.agent_ms) / len(self.agent_ms)) if self.agent_ms else None,
            "durationS": round((self.ended_at or time.time()) - self.started_at, 1) if self.started_at else None,
            "tokens": {"input": self.tokens_in, "output": self.tokens_out, "cacheRead": self.tokens_cache},
            "last": next((f"{'Agent' if ln.who == 'agent' else 'Client'} : {ln.text}" for ln in reversed(self.transcript) if ln.who != "system"), None),
        }  # fmt: skip
        if full:
            out["transcript"] = [{"who": ln.who, "text": ln.text, "at": ln.at} for ln in self.transcript]
            out["tools"] = self.tools
            out["preferences"] = self.preferences
        return out


@dataclass
class Campaign:
    id: str
    product: dict
    discount_pct: float
    delivery_date: str
    at_risk: float
    expires_at: str | None
    concurrency: int
    calls: list[Call]
    reachable: int
    minute: int = 840
    daily_limit: int = 60
    per_lot: int = 60
    lots: list[dict] = field(default_factory=list)
    status: str = "scoring"  # scoring | running | done | stopped | error
    created_at: float = field(default_factory=time.time)
    finished_at: float | None = None
    error: str | None = None
    task: asyncio.Task | None = None

    def sold(self) -> float:
        return round(sum(c.qty for c in self.calls if c.confirmed), 3)

    def remaining(self, exclude: Call | None = None) -> float:
        """What can still be promised: at risk − confirmed − drafts other agents are reading back right now."""
        held = sum(c.qty for c in self.calls if c is not exclude and (c.confirmed or (c.status == "talking" and c.order_id)))
        return round(max(0.0, self.at_risk - held), 3)

    def view(self, full: bool = True) -> dict:
        done = [c for c in self.calls if c.status in ("sold", "declined", "callback", "no_answer", "opposition", "mauvais numéro")]
        sold = [c for c in self.calls if c.confirmed]
        turns = [ms for c in self.calls for ms in c.agent_ms]
        return {
            "id": self.id, "status": self.status, "error": self.error, "product": self.product,
            "discountPct": self.discount_pct, "deliveryDate": self.delivery_date, "atRisk": self.at_risk,
            "expiresAt": self.expires_at, "concurrency": self.concurrency, "reachable": self.reachable, "lots": self.lots,
            "createdAt": self.created_at, "finishedAt": self.finished_at,
            "elapsedS": round((self.finished_at or time.time()) - self.created_at, 1),
            "totals": {
                "calls": len(self.calls), "live": sum(c.status in ("ringing", "talking") for c in self.calls),
                "done": len(done), "sold": len(sold), "soldQty": self.sold(),
                "revenue": round(sum(c.qty * c.offer_price for c in sold), 2),
                "callbacks": sum(c.status == "callback" for c in self.calls),
                "conversion": round(len(sold) / len(done), 3) if done else None,
                "agentMsMedian": sorted(turns)[len(turns) // 2] if turns else None,
                "tokens": {
                    "input": sum(c.tokens_in for c in self.calls), "output": sum(c.tokens_out for c in self.calls),
                    "cacheRead": sum(c.tokens_cache for c in self.calls),
                },
            },  # fmt: skip
            "calls": [c.view(full) for c in self.calls],
        }


campaigns: dict[str, Campaign] = {}


# ───────── start / stop ─────────


async def start(product_id: str, discount_pct: float, max_calls: int, concurrency: int, minute: int = 840, daily_limit: int = 60) -> Campaign:
    erp = ErpClient("voice_agent", ACTOR_NAME)
    plan = await erp.get("/api/campaigns/targets", {"productId": product_id, "discountPct": discount_pct, "limit": max_calls})
    calls = [
        Call(
            client_id=t["clientId"], name=t["name"], type=t["type"], contact=t.get("contact"), contact_role=t.get("contactRole"),
            sales_rep=t.get("salesRep"), preferences=t.get("preferences") or "", persona=t.get("persona"), reason=t["reason"],
            orders90d=t["orders90d"], usual_qty=t.get("usualQty"), suggested_qty=t["suggestedQty"], price=t["price"],
            offer_price=t["offerPrice"], already_ordered=t.get("alreadyOrdered") or 0,
        )
        for t in plan["targets"]
    ]  # fmt: skip
    c = Campaign(
        id="camp_" + uuid.uuid4().hex[:8], product=plan["product"], discount_pct=discount_pct, delivery_date=plan["deliveryDate"],
        at_risk=plan["atRisk"], expires_at=plan.get("expiresAt"), concurrency=max(1, min(concurrency, 20)), calls=calls,
        reachable=plan.get("reachable", len(calls)), lots=plan.get("lots") or [],
    )  # fmt: skip
    c.minute, c.daily_limit, c.per_lot = minute, daily_limit, max_calls
    campaigns[c.id] = c
    c.task = asyncio.create_task(run(c))
    return c


async def stop(campaign_id: str) -> Campaign:
    c = campaigns[campaign_id]
    if c.task and not c.task.done():
        c.task.cancel()
        with suppress(asyncio.CancelledError):
            await c.task
    return c


async def shutdown() -> None:
    for c in list(campaigns.values()):
        if c.task and not c.task.done():
            c.task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await c.task


async def run(c: Campaign) -> None:
    try:
        await score_with_jev(c)
        # Most likely buyers first: the lot is limited, the best prospects should hear the offer first.
        c.calls.sort(key=lambda call: -(call.jev if call.jev is not None else call.orders90d / 100))
        c.status = "running"
        gate = asyncio.Semaphore(c.concurrency)

        async def one(call: Call) -> None:
            async with gate:
                if c.remaining() <= 0:
                    call.status, call.summary = "skipped", "Lot épuisé avant l'appel."
                    return
                erp = ErpClient("voice_agent", ACTOR_NAME)
                key = f"{c.id}:{call.client_id}"
                slot = await erp.post("/api/campaigns/contacts", {"key": key, "clientId": call.client_id,
                    "productId": c.product["id"], "minute": c.minute, "perLot": c.per_lot, "perDay": c.daily_limit})
                if not slot["allowed"]:
                    call.status, call.summary = "skipped", slot["reason"]
                    return
                try:
                    async with asyncio.timeout(175):
                        await run_call(c, call)
                except TimeoutError:
                    call.status, call.summary = "no_answer", "Durée maximale atteinte."
                finally:
                    await erp.post("/api/campaigns/contacts/outcome", {"key":key,"outcome":call.outcome or (
                        call.status if call.status in ("sold","declined","callback","no_answer","error") else "skipped")})

        results = await asyncio.gather(*(one(call) for call in c.calls), return_exceptions=True)
        for call, result in zip(c.calls, results):
            if isinstance(result, Exception):
                if call.confirmed:
                    call.status, call.summary = "sold", "Commande confirmée ; journal de contact à vérifier."
                else:
                    call.status, call.summary = "error", "Service ERP indisponible ; contact à vérifier."
        c.status = "done"
    except asyncio.CancelledError:
        c.status = "stopped"
        for call in c.calls:
            if call.status in ("queued", "ringing", "talking"):
                call.status = "skipped" if call.status == "queued" else "no_answer"
                call.ended_at = call.ended_at or time.time()
        raise
    except Exception as e:
        c.status, c.error = "error", f"{type(e).__name__}: {e}"
        print(f"[campaign {c.id}] erreur : {c.error}", flush=True)
    finally:
        c.finished_at = time.time()


# ───────── Jev: who first ─────────


async def score_with_jev(c: Campaign) -> None:
    """Jev scores every prospect in parallel (a few hundred ms each, no text written): 0 = won't buy, 4 = will buy."""
    jev = get_jev_client()
    if jev is None:
        return
    levels = ["n'achètera certainement pas", "peu probable", "possible", "probable", "achètera très probablement"]
    gate = asyncio.Semaphore(8)
    p = c.product

    async def score(call: Call) -> None:
        state = {
            "offre": f"{p['name']} en fin de lot, {call.offer_price:.2f} € le {p['unit']} au lieu de {call.price:.2f} € "
                     f"(-{c.discount_pct:g} %), livrable demain",
            "client": f"{call.name} ({call.type})",
            "habitude": (f"a commandé ce produit {call.orders90d} fois en 90 jours, {call.usual_qty:g} {p['unit']} en moyenne"
                         if call.orders90d else "n'a jamais acheté ce produit, achète la même famille"),
            "deja_commande_pour_demain": f"{call.already_ordered:g} {p['unit']}" if call.already_ordered else "rien",
            "preferences": call.preferences[:600],
        }  # fmt: skip
        async with gate:
            t0 = time.perf_counter()
            try:
                s = await jev.score(state, "Ce client va-t-il accepter cette offre au téléphone ce soir ?", levels)
                call.jev = round(s.score / (len(levels) - 1), 3)
            except Exception as e:
                print(f"[campaign] Jev indisponible ({type(e).__name__}) : ordre par historique", flush=True)
            call.jev_ms = int((time.perf_counter() - t0) * 1000)

    await asyncio.gather(*(score(call) for call in c.calls))


# ───────── one call ─────────


def agent_prompt(c: Campaign, call: Call) -> str:
    p = c.product
    unit = {"kg": "kilo", "piece": "pièce", "box": "colis", "dozen": "douzaine", "liter": "litre"}.get(p["unit"], p["unit"])
    habit = (f"Il commande ce produit souvent ({call.orders90d} fois en 90 jours, {spoken_qty(call.usual_qty or 0, p['unit'])} en moyenne)."
             if call.orders90d else "Il n'en a jamais pris, mais il achète la même famille de produits.")
    already = f" Il a DÉJÀ {spoken_qty(call.already_ordered, p['unit'])} de ce produit prévus pour demain : propose un complément." if call.already_ordered else ""
    quoted_qty = call.quoted_pack.qty if call.quoted_pack else call.suggested_qty
    reference = (f"soit {call.quoted_pack.discount:g} % de remise pour cette quantité"
                 if call.quoted_pack else f"au lieu de {call.price:.2f} euros HT au tarif client")
    trace = "; ".join(
        f"lot reçu le {french_date(lot['receivedAt'])[:-5]} de {lot['supplier'] or 'notre fournisseur'}"
        f"{f' ({lot['supplierCity']})' if lot.get('supplierCity') else ''}, date limite {french_date(lot['expiresAt'])[:-5]}"
        for lot in c.lots[:2] if lot.get("receivedAt")
    )  # fmt: skip
    return f"""Tu es Léa, commerciale de nuit de Marée du Vieux-Port (mareyeur marseillais, MIN des Arnavaux). Tu APPELLES un client au téléphone : ta réponse est lue à voix haute.

Pourquoi tu appelles : une offre fin de lot validée par Nathalie Caradec, la gérante.
- Produit : {p['name']}{f", origine {p['origin']}" if p.get('origin') else ""}{f", calibre {p['caliber']}" if p.get('caliber') else ""}, {"surgelé" if p.get("frozen") else "frais, jamais congelé"}.
- Traçabilité (ERP) : {trace or "lots du jour"}. Ce qui n'est pas écrit ici (zone de pêche précise, engin, calibre s'il manque) : tu ne l'inventes pas ; Mourad, le chef d'atelier, le note sur l'étiquette du colis, et tu peux le faire confirmer par le commercial demain matin.
- Prix de ce soir : {call.offer_price:.2f} euros HT le {unit}, {reference}. C'est le prix plancher : aucune autre remise.
- Livraison : demain, {french_date(c.delivery_date)}, dans sa tournée habituelle.
- Quantité limitée : le lot est partagé entre plusieurs clients appelés en même temps.

Le client : {call.name} ({call.type}). Tu parles à {call.contact or "la personne qui décroche"}{f" ({call.contact_role})" if call.contact_role else ""}. {habit}{already}
Sa fiche : {call.preferences or "rien de particulier"}
Son commercial : {call.sales_rep or "l'équipe commerciale"}.

Déroulé :
1. Première réplique, DEUX phrases courtes maximum : « Bonsoir, Léa de Marée du Vieux-Port. » puis le motif et « Est-ce un bon moment ? ». Attends son accord avant de parler prix ou quantité. Annonce le prix réel sans promettre le pourcentage si le plancher de coût a réduit la remise. Les détails (calibre, origine, date) seulement s'il les demande.
2. S'il accepte une quantité : place_campaign_order avec cette quantité, puis review_order tout de suite, sans rien dire entre les deux. Le service relit la commande et la confirme lui-même à son « oui ». Si sa fiche exige un numéro de bon (hôtel, cantine), demande-le AVANT et passe-le en po_number.
3. Présente d’abord la quantité prévue, {spoken_qty(quoted_qty, p['unit'])}, au tarif indiqué. En cas d’objection, reconnais le budget et rappelle un bénéfice réel du lot. Le service chiffre le petit format. Utilise la dernière proposition du dialogue et son prix. Ne répète aucune offre refusée. N’invente ni cadeau ni crédit. Accepte un refus immédiatement. Si on te le demande, dis que tu es l’assistante vocale.
4. Pour finir : une phrase d'au revoir chaleureuse, puis end_call (outcome et résumé d'une phrase).
5. S'il demande une intervention du commercial (commande normale, réclamation, dérogation) : request_callback avec le motif, dis que {call.sales_rep or "son commercial"} le rappelle demain matin, puis end_call en callback.
6. Si l'ERP refuse (stock épuisé, compte à vérifier), dis-le simplement, sans chiffres d'encours, et end_call.

Parler : réponds directement, sans formule d’attente, avec chaleur. 1 à 2 phrases courtes, naturelles, comme une vraie commerciale au téléphone ; vouvoiement sauf si la fiche dit qu'on le tutoie. Nombres et prix à l'oral (« douze euros quarante le kilo », « six kilos »). Jamais d'identifiant, de numéro technique, de markdown ni de liste. N'écris rien entre deux appels d'outils. Ne mens jamais sur le produit."""


def client_prompt(c: Campaign, call: Call, persona: str) -> str:
    mood = MOODS[int(hashlib.sha1(f"{c.id}{call.client_id}".encode()).hexdigest(), 16) % len(MOODS)]
    p = c.product
    habit = (f"Tu commandes ce produit régulièrement ({call.usual_qty:g} {p['unit']} en moyenne)." if call.orders90d
             else "Tu n'as jamais acheté ce produit chez eux, mais tu achètes des produits proches.")
    return f"""Tu joues un client au téléphone. Tu es {call.contact or "le responsable"}{f" ({call.contact_role})" if call.contact_role else ""} de « {call.name} ». C'est la nuit ; ton grossiste en poisson, Marée du Vieux-Port, t'appelle.

Ta fiche (comment tu parles, ce que tu achètes, ce qui t'agace) :
{persona}

Ce soir : {habit} Ton humeur : {mood}. Décide comme cette personne le ferait vraiment, d'après sa fiche, son activité et son humeur : accepter (et combien), négocier, demander le calibre ou la fraîcheur, refuser, ou demander à être rappelé. Ne dis pas oui à tout.

Règles :
- Réponds UNIQUEMENT par ce que tu dis au téléphone : 1 à 2 phrases courtes, à l'oral, avec ta façon de parler et tes expressions. Pas de didascalies, pas de guillemets.
- Quand on te relit ta commande et qu'on te demande de confirmer : si c'est juste, dis oui à ta façon ; sinon corrige.
- Si la conversation est finie (au revoir échangés, ou tu refuses définitivement), termine ta phrase par [raccroche]."""


def persona_text(call: Call) -> str:
    if call.persona:
        try:
            text = (settings.data_dir / "context" / "clients" / call.persona).read_text(encoding="utf-8")
            return text[:PERSONA_CHARS]
        except OSError:
            pass
    return f"{call.name}, {call.type}. {call.preferences}"


async def simulated_client(llm, system: str, history: list[ChatMessage], call: Call) -> str:
    """The other end of the line: an LLM playing the client's persona sheet. max_tokens leaves room for the model's
    thinking (it counts in the budget): a tight cap returned empty or cut-off lines."""
    for _attempt in range(2):
        text = ""
        async with asyncio.timeout(30):
            async for ev in llm.stream(LLMRequest(system=system, messages=history, max_tokens=1200)):
                match ev:
                    case LLMText(delta=delta):
                        text += delta
                    case LLMUsage(input_tokens=i, output_tokens=o, cache_read_input_tokens=cr):
                        call.tokens_in += i or 0
                        call.tokens_out += o or 0
                        call.tokens_cache += cr or 0
        text = re.sub(r"\s+", " ", text).strip().strip('"«» ')
        if text:
            return text
    return "Allô ? … Je vous entends mal. [raccroche]"


async def run_call(c: Campaign, call: Call) -> None:
    llm = get_voice_llm_client()
    tools = campaign_tools()
    call.status, call.started_at = "ringing", time.time()
    cfg = {
        "campaignId": c.id, "clientId": call.client_id, "productId": c.product["id"], "productName": c.product["name"],
        "unit": c.product["unit"], "offerPrice": call.offer_price, "deliveryDate": c.delivery_date,
        "discountPct": c.discount_pct, "call": call, "remaining": lambda: c.remaining(exclude=call),
    }  # fmt: skip
    sim_system = client_prompt(c, call, persona_text(call))
    agent_history: list[ChatMessage] = []  # agent's view: user = the client
    client_history: list[ChatMessage] = [ChatMessage(role="user", content="(Ton téléphone sonne, tu décroches.)")]
    try:
        heard = await simulated_client(llm, sim_system, client_history, call)
        call.status = "talking"
        for turn in range(MAX_AGENT_TURNS):
            hung_up = "[raccroche]" in heard.lower()
            heard_clean = heard.replace("[raccroche]", "").replace("[Raccroche]", "").strip()
            if heard_clean:
                call.transcript.append(Line("client", heard_clean))
                client_history.append(ChatMessage(role="assistant", content=heard_clean or "…"))
            normalized = plain(heard_clean)
            if re.search(r"ne (?:me |nous )?rappelez (?:plus|jamais)|retirez.*liste|mauvais numero|erreur de numero", normalized):
                outcome = "mauvais numéro" if "numero" in normalized else "opposition"
                call.transcript.append(Line("agent", "Merci de me l’avoir signalé. Je mets fin à l’appel."))
                await finish(c, call, outcome, "Opposition ou erreur de numéro signalée.")
                return
            if hung_up:
                await finish(c, call, "declined" if not call.confirmed else "sold", f"Le client a raccroché : « {heard_clean[:200]} »")
                return

            if DECLINE.search(normalized):
                call.transcript.append(Line("agent", GOODBYE))
                await finish(c, call, "declined", "Le client décline l’offre.")
                return
            asks_for_rep = re.search(r"rappel|rappelez|rappeler|parler (?:a|au|avec).*commercial", normalized)
            if turn >= 2 and BARGAIN.search(normalized) and not asks_for_rep:
                qty = call.qty or call.suggested_qty
                previous = Offer(qty=qty, price=call.offer_price, total=round(qty * call.offer_price, 2), discount=0)
                tool = ToolCall(id=uuid.uuid4().hex, name="smaller_campaign_pack", arguments={})
                ctx = ToolContext(erp=ErpClient("voice_agent", ACTOR_NAME), actor="voice_agent", campaign=cfg)
                result = await execute_tool(tool, [TOOLS[tool.name]], ctx)
                call.tools.append({"name": tool.name, "ok": result.ok, "ms": result.ms})
                if not result.ok or not result.result.get("available"):
                    said = NO_MORE if result.ok else "Je ne peux pas vérifier un autre tarif pour ce lot. Merci pour votre temps."
                    call.transcript.append(Line("agent", said))
                    await finish(c, call, "declined" if result.ok else "no_answer", said)
                    return
                said = counter_line(previous, Offer(**result.result["offer"]), c.product["unit"], first=True)
                call.transcript.append(Line("agent", said))
                agent_history.extend([ChatMessage(role="user", content=heard_clean), ChatMessage(role="assistant", content=said)])
                client_history.append(ChatMessage(role="user", content=said))
                heard = await simulated_client(llm, sim_system, client_history, call)
                continue

            # Agent's turn (same loop as the inbound desk: review → yes → confirmed by the service).
            agent_history.append(ChatMessage(role="user", content=heard_clean or "Allô ?"))
            t0 = time.perf_counter()
            said = ""
            ended = False
            async for ev in run_agent(agent_history, llm=llm, tools=tools, mode="voice", actor_name=ACTOR_NAME, campaign=cfg,
                                      system_override=agent_prompt(c, call), session_id=f"{c.id}:{call.client_id}"):
                match ev:
                    case TextEvent(delta=delta):
                        said += delta
                    case ToolCallEvent(call=tc):
                        call.tools.append({"name": tc.name, "args": {k: v for k, v in tc.arguments.items() if k != "summary"}})
                    case ToolResultEvent(name=name, ok=ok, ms=ms, result=result):
                        call.tools.append({"name": name, "ok": ok, "ms": ms})
                        if name == "confirm_order" and ok:
                            call.confirmed, call.order_number = True, result.get("number")
                        if name == "end_call" and ok:
                            ended = True
                    case DoneEvent(usage=u):
                        call.tokens_in += u.input_tokens or 0
                        call.tokens_out += u.output_tokens or 0
                        call.tokens_cache += u.cache_read_input_tokens or 0
                    case ErrorEvent(message=m):
                        call.transcript.append(Line("system", m))
            call.agent_ms.append(int((time.perf_counter() - t0) * 1000))
            said = said.strip()
            if said:
                call.transcript.append(Line("agent", said))
            if call.confirmed:
                # The yes may carry remarks (« et envoyez-moi la confirmation sur WhatsApp ») : hand them to the team.
                remark = heard_clean if not YES.fullmatch(normalize(heard_clean)) else ""
                if remark:
                    await execute_tool(ToolCall(id="cb_" + uuid.uuid4().hex[:8], name="request_callback", arguments={
                        "reason": f"Campagne {c.product['name']} : commande {call.order_number} confirmée. Remarque du client : {remark}"[:1000],
                        "contact": f"{call.contact or ''} — {call.name}", "orderId": call.order_id or "",
                    }), campaign_tools(), tool_context(c, call))  # fmt: skip
                closing = (f"Merci {first_name(call.contact)}, c'est confirmé pour demain"
                           + (f", et je transmets votre demande à {call.sales_rep or 'votre commercial'}" if remark else "")
                           + ". Bonne nuit !")
                call.transcript.append(Line("agent", closing))
                await finish(c, call, "sold", f"Commande {call.order_number} confirmée : {call.qty:g} {c.product['unit']} "
                                              f"à {call.offer_price:.2f} € (campagne -{c.discount_pct:g} %)."
                                              + (f" Remarque : {remark}" if remark else ""))
                return
            if ended:
                call.status, call.ended_at = call.outcome or "no_answer", time.time()
                await release_draft(call)
                return
            client_history.append(ChatMessage(role="user", content=said or "…"))
            heard = await simulated_client(llm, sim_system, client_history, call)
        await finish(c, call, "no_answer", "Appel trop long : arrêté sans décision.")
    except asyncio.CancelledError:
        await release_draft(call)
        raise
    except Exception as e:
        await release_draft(call)
        call.status, call.summary, call.ended_at = "error", f"{type(e).__name__}: {e}"[:300], time.time()
        print(f"[campaign {c.id}] appel {call.name} : {call.summary}", flush=True)


def tool_context(c: Campaign, call: Call) -> ToolContext:
    return ToolContext(erp=ErpClient("voice_agent", ACTOR_NAME), actor="voice_agent", session_id=f"{c.id}:{call.client_id}", campaign={
        "campaignId": c.id, "clientId": call.client_id, "productId": c.product["id"], "productName": c.product["name"],
        "discountPct": c.discount_pct, "call": call,
    })  # fmt: skip


async def finish(c: Campaign, call: Call, outcome: str, summary: str) -> None:
    """End a call the agent did not close itself (confirmed by the service, or the client hung up)."""
    ctx_call = ToolCall(id="end_" + uuid.uuid4().hex[:8], name="end_call", arguments={"outcome": outcome, "summary": summary})
    await execute_tool(ctx_call, campaign_tools(), tool_context(c, call))
    call.status, call.ended_at = call.outcome or outcome, time.time()
    await release_draft(call)


async def release_draft(call: Call) -> None:
    """A draft left by a call that did not end in a sale is cancelled: no orphan basket in the ERP the next morning."""
    if call.order_id and not call.confirmed:
        with suppress(Exception):
            await ErpClient("voice_agent", ACTOR_NAME).post(f"/api/orders/{enc(call.order_id)}/cancel")


def spoken_qty(qty: float, unit: str) -> str:
    """8.5, "kg" → "8,5 kilos" (said aloud: never "8.5 kg")."""
    words = {"kg": "kilos", "piece": "pièces", "box": "colis", "dozen": "douzaines", "liter": "litres"}
    return f"{qty:g}".replace(".", ",") + " " + words.get(unit, unit)


def first_name(contact: str | None) -> str:
    if not contact:
        return ""
    quoted = re.search(r"«\s*([^»]+?)\s*»", contact)
    return quoted[1] if quoted else contact.split()[0]
