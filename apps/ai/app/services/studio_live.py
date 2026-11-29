"""A sales rehearsal uses the shared STT/player protocol, with no access to the ordering agent or ERP writes."""

import asyncio
import json
import re
import time
import uuid
from contextlib import suppress

from app.clients import LLMRequest, LLMText, get_stt_client, get_tts_client, get_voice_llm_client
from app.schemas import (
    AgentDoneMessage,
    AgentTextMessage,
    ChatMessage,
    ReadyMessage,
    TranscriptMessage,
    TurnTimings,
    VoiceErrorMessage,
)
from app.schemas.studio import Moment, Offer, Sample, Setup
from . import fillers, studio_store
from .sales_dialogue import BARGAIN, DECLINE, NO_MORE, counter_line, next_offer, plain
from .studio import CLOSINGS, opening, pitch, plan as current_plan
from .voice_session import Conversation, Speaker, VoiceConnection, cancel, ms_since

DURATION = 180
SILENCE = 40
MAX_TURNS = 12
INTENTS = ("prix", "tarif", "quantité", "fraîcheur", "répéter", "identité", "pressé", "mécontent", "autre")
YES = re.compile(
    r"^(?:oui(?: je confirme| merci| d accord| c est bon| je vous ecoute)?|d accord|je confirme|avec plaisir|ca me va|(?:ce |le )?(?:prix|tarif) me (?:convient|va)|parfait|volontiers)$"
)


async def intent(text):
    t = plain(text)
    if YES.fullmatch(t):
        return "oui"
    for label, pattern in (
        ("opposition", r"ne (?:me |nous )?rappelez (?:plus|jamais)|retirez.*liste"),
        ("mauvais numéro", r"mauvais numero|erreur de numero"),
        ("rappel", r"rappelez.*(?:tard|demain|a )|rappeler|pas le moment|pas maintenant"),
        ("refusé", DECLINE),
        ("identité", r"robot|humaine?|intelligence artificielle|qui (?:parle|etes)"),
        ("pressé", r"presse|vite|une minute"),
        ("mécontent", r"furieux|en colere|agace|inadmissible"),
        ("prix", BARGAIN),
        ("tarif", r"combien|quel (?:est (?:le |votre )?)?(?:prix|tarif)|c est (?:a )?quel prix|ca depend du prix"),
        ("quantité", r"moins de|trop (?:de|gros)|moitie|plus petit|quantite"),
        ("prix", r"prix|cher|tarif"),
        ("fraîcheur", r"frais|fraiche|date|perim"),
        ("répéter", r"repete|pas entendu|plus lent"),
    ):
        if re.search(pattern, t):
            return label
    # Claude only interprets a topic. Its output cannot set a price, infer consent or accept an offer.
    client = get_voice_llm_client()
    req = LLMRequest(
        system="Prix = négocier, tarif = demander le prix. Classe le sujet dans une seule étiquette : " + ", ".join(INTENTS) + ". Aucun autre texte.",
        messages=[ChatMessage(role="user", content=text)],
        max_tokens=40,
    )
    result = ""
    async with asyncio.timeout(3):
        async for item in client.stream(req):
            if isinstance(item, LLMText):
                result += item.delta
    return next((x for x in INTENTS if plain(x) == plain(result)), "autre")


class LiveCall(VoiceConnection):
    def __init__(self, ws, owner, setup, plan):
        super().__init__(ws)
        self.owner, self.setup, self.plan = owner, Setup(**setup), plan
        self.options = [Offer(**x) for x in plan["buyers"][0]["options"]]
        self.sample = Sample(
            id=uuid.uuid4().hex,
            product=plan["product"],
            unit=plan["unit"],
            profile=self.setup.profile,
            offer=self.options[0],
            seed=self.setup.seed,
        )
        self.room = self.setup.product_id + "/" + str(plan["expiresAt"])
        self.phase = "permission"
        self.begin = self.last_input = time.monotonic()
        self.count = 0
        self.seen = set()
        self.screened_offer = False
        self.silence_prompted = False
        self.counter_count = 0

    async def snapshot(self):
        await self._send(text=json.dumps({"type": "studio", "sample": self.sample.to_wire()}))

    async def serve(self):
        await self.ws.accept()
        self.conversation = Conversation(id=self.sample.id)
        try:
            await self.send(
                ReadyMessage(
                    session_id=self.sample.id,
                    stt=get_stt_client().name,
                    tts=get_tts_client().name,
                    llm=get_voice_llm_client().provider,
                )
            )
            self.start_turn(text="")
            size = 0
            while self.sample.outcome == "en cours" or self.turn and not self.turn.done():
                wait = min(self.begin + DURATION, self.last_input + SILENCE) - time.monotonic()
                if wait <= 0:
                    break
                try:
                    frame = await asyncio.wait_for(self.ws.receive(), min(wait, 1))
                except TimeoutError:
                    if (
                        not self.silence_prompted
                        and self.sample.outcome == "en cours"
                        and not self.recording
                        and self.turn
                        and self.turn.done()
                        and time.monotonic() - self.last_input > 24
                    ):
                        self.silence_prompted = True
                        self.start_turn(silence=True)
                    continue
                if frame["type"] == "websocket.disconnect":
                    break
                data = frame.get("bytes")
                if data is not None:
                    size += len(data)
                    if size > 2_000_000:
                        break
                    if self.recording:
                        self.recording.feed(data)
                    continue
                msg = json.loads(frame.get("text") or "{}")
                kind = msg.get("type")
                if kind == "hangup":
                    break
                if self.sample.outcome != "en cours":
                    continue
                if kind in ("audio_start", "text"):
                    self.count += 1
                    if self.count > MAX_TURNS:
                        break
                    self.silence_prompted = False
                    self.last_input = time.monotonic()
                    size = 0
                    if kind == "text" and not str(msg.get("text", "")).strip():
                        continue
                    if kind == "audio_start":
                        msg["hint"] = self.plan["product"] if get_stt_client().name != "mock" else None
                    elif len(str(msg.get("text", ""))) > 800:
                        break
                if kind in ("audio_start", "text", "audio_end", "playback_interrupted"):
                    if kind == "playback_interrupted" and self.phase == "readback":
                        self.screened_offer = False
                    await self.handle_text(json.dumps(msg))
        finally:
            await self.interrupt()
            studio_store.release(self.sample.id)
            if self.sample.outcome == "en cours":
                self.sample.outcome = "interrompu" if time.monotonic() - self.last_input < SILENCE else "silence"
            self.sample.duration_s = round(time.monotonic() - self.begin)
            answered = any(line.who == "client" for line in self.sample.lines)
            respected = self.sample.outcome in CLOSINGS
            self.sample.evidence = ["Ouverture : Léa demande la permission de présenter le lot."]
            if "objection" in self.seen:
                self.sample.evidence.append("Écoute : une objection a reçu une réponse liée à l’offre.")
            if self.sample.outcome == "accepté":
                self.sample.evidence.append("Exactitude : quantité, prix et stock revérifiés après la relecture.")
            if respected:
                self.sample.evidence.append("Clôture : le dernier choix du client est respecté.")
            self.sample.score = (
                min(
                    5,
                    2
                    + int(respected)
                    + int("objection" in self.seen or respected)
                    + int("accepté" in self.seen or self.sample.outcome in ("refusé", "opposition")),
                )
                if answered
                else None
            )
            self.sample.tips = [
                "Comparer le prix annoncé et le total relu."
                if "relecture" in self.seen
                else "Rejouer jusqu’à la relecture du total.",
                "Écouter la reformulation après l’objection."
                if "objection" in self.seen
                else "Essayer « c’est trop cher » et vérifier la réponse.",
            ]
            studio_store.save(self.owner, [self.sample])
            await self.snapshot()
            with suppress(RuntimeError):
                await self.ws.close()

    def respond(self, label):
        s = self.sample
        if self.phase == "callback" and label in ("oui", "horaire"):
            s.outcome = "rappel"
            return "C’est noté dans cet essai. Merci d’avoir pris le temps, bonne journée.", "rappel"
        if label == "rappel":
            self.phase = "callback"
            return "Bien sûr. Le prochain jour ouvré vers quatorze heures vous conviendrait ?", "demande de rappel"
        if label in CLOSINGS and label != "accepté":
            s.outcome = label
            return CLOSINGS[label], label
        if label == "mécontent":
            return "Je comprends que cet appel vous dérange. Préférez-vous qu’on en reste là ?", "objection"
        if label == "pressé":
            self.phase = "offer"
            return (
                f"Je fais court : {s.offer.qty:g} {s.unit} de {s.product} pour {s.offer.total:.2f} € en tout. Ça vous convient ?",
                "offre",
            )
        if label == "répéter":
            self.phase = "offer"
            return (
                f"Bien sûr. Le lot : {s.product}. Le prix : {s.offer.price:.2f} € par {s.unit}. Est-ce plus clair ?",
                "reformulation",
            )
        if label == "identité":
            return "Je suis Léa, l’assistante vocale de Marée du Vieux-Port. On poursuit l’essai ?", "identité"
        if label == "oui" and self.phase == "readback" and self.screened_offer:
            return CLOSINGS["accepté"], "accepté"
        if label == "oui" and self.phase in ("offer", "readback"):
            self.phase = "readback"
            self.screened_offer = False
            return (
                f"Je récapitule : {s.offer.qty:g} {s.unit} de {s.product}, soit {s.offer.total:.2f} € hors taxes. Vous confirmez ?",
                "relecture",
            )
        if label == "tarif" or (label == "prix" and self.phase == "permission"):
            self.phase = "offer"
            self.screened_offer = False
            return pitch(s.offer, s.unit, s.product), "offre"
        if label in ("prix", "quantité"):
            previous = s.offer
            candidate = next_offer(previous, self.options, smaller_only=label == "quantité")
            self.screened_offer = False
            if candidate is None:
                s.outcome = "refusé"
                return NO_MORE, "refusé"
            s.offer = candidate
            self.phase = "offer"
            self.counter_count += 1
            return counter_line(previous, candidate, s.unit, first=self.counter_count == 1), "objection"
        if label == "fraîcheur":
            self.phase = "offer"
            return f"La date limite de ce lot est le {self.plan['expiresAt']}. " + pitch(
                s.offer, s.unit, s.product
            ), "objection"
        if label == "autre":
            if "clarification" in self.seen:
                return "Je ne veux pas vous induire en erreur. Préférez-vous demander un rappel ?", "clarification"
            return (
                "Je préfère vérifier que j’ai compris. C’est le prix, la quantité ou la fraîcheur qui vous préoccupe ?",
                "clarification",
            )
        self.phase = "offer"
        return pitch(s.offer, s.unit, s.product), "offre"

    async def verify_offer(self, reply, tag):
        s = self.sample
        try:
            async with asyncio.timeout(4):
                data = await current_plan(self.setup)
            buyer = next((b for b in data["buyers"] if b["clientId"] == self.plan["buyers"][0]["clientId"]), None)
            eligible = buyer and any(Offer(**o) == s.offer for o in buyer["options"])
            if eligible and studio_store.reserve(
                self.room, s.id, s.offer.qty, data["atRisk"], confirm=tag == "accepté"
            ):
                if tag == "accepté":
                    s.outcome = "accepté"
                return reply, tag
        except Exception:
            pass
        studio_store.release(s.id)
        s.outcome = "offre indisponible"
        self.screened_offer = False
        return (
            "La disponibilité ou le prix a changé, je ne peux pas valider cet essai. Merci pour votre temps.",
            "offre bloquée",
        )

    async def run_turn(self, conv, text=None, utterance=None, silence=False):
        start = time.perf_counter()
        clock = TurnTimings()
        speaker = Speaker(get_tts_client(), self.send, self.send_bytes)
        ack = None
        try:
            if utterance:
                text = (await asyncio.wait_for(utterance.text(), 6)).strip()
                clock.stt_ms = ms_since(start)
                if not text:
                    raise ValueError("silence")
            if text:
                await self.send(TranscriptMessage(text=text, final=True))
                self.sample.lines.append(Moment(who="client", text=text))
                model_start = time.perf_counter()
                try:
                    if self.phase == "callback" and re.fullmatch(
                        r"(?:demain |plutot )?(?:a |vers )?(?:1[0-2]|1[4-9])(?:\s*h(?:eures?)?\s*(?:[0-5]\d)?)?",
                        plain(text),
                    ):
                        label = "horaire"
                    else:
                        label = await intent(text)
                except Exception:
                    label = "autre"
                    await self.send(
                        VoiceErrorMessage(
                            recoverable=True, message="Interprétation limitée. Essayez une formulation courte."
                        )
                    )
                clock.llm_total_ms = ms_since(model_start)
                reply, tag = self.respond(label)
                if tag in ("relecture", "accepté"):
                    erp_start = time.perf_counter()
                    if conv and not conv.acknowledged_lookup:
                        ack = asyncio.create_task(self.filler_after(conv, speaker, fillers.DELAY_S))
                    try:
                        reply, tag = await self.verify_offer(reply, tag)
                    finally:
                        await cancel(ack)
                    clock.tool_ms = ms_since(erp_start)
                else:
                    studio_store.release(self.sample.id)
            else:
                reply, tag = (
                    ("Vous êtes toujours là ?", "silence")
                    if silence
                    else (opening(self.plan["product"], self.setup.persona), "ouverture")
                )
            self.seen.add(tag)
            await cancel(ack)
            said = f"{speaker.filler.text} {reply}" if speaker.filler else reply
            self.sample.lines.append(Moment(who="agent", text=said, tag=tag))
            await self.snapshot()
            await self.send(AgentTextMessage(delta=reply))
            speaker.speak(reply)
            await asyncio.wait_for(speaker.finish(), 10)
            clock.acknowledged = speaker.filler is not None
            clock.tts_first_byte_ms = speaker.tts_first_byte_ms
            clock.tts_total_ms = speaker.tts_total_ms
            clock.total_ms = round((speaker.first_byte_at - start) * 1000) if speaker.first_byte_at else None
            clock.useful_audio_ms = (
                round((speaker.answer_first_byte_at - start) * 1000) if speaker.answer_first_byte_at else None
            )
            if tag == "relecture":
                self.screened_offer = not speaker.failed or utterance is None
            await self.send(AgentDoneMessage(text=said, timings=clock))
        except (ValueError, TimeoutError, RuntimeError, OSError):
            await self.send(VoiceErrorMessage(message="Ligne indisponible. Vous pouvez continuer au clavier."))
        except Exception:
            await self.send(VoiceErrorMessage(message="Service vocal indisponible. Continuez au clavier."))
        finally:
            await cancel(ack)
            await speaker.stop()
            if utterance:
                utterance.cancel()
