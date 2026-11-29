"""
WS /voice — push-to-talk voice sessions (messages: app/schemas/voice.py).

One turn:
    audio_start … binary frames … audio_end   (or a typed `text` message)
      → STT, live: each frame goes to the provider as it arrives (services/utterance.py);
        "transcript" final:false while the caller speaks, then "transcript" final:true soon after audio_end
      → agent (voice mode) streaming "agent_text" / "agent_tool"
      → each finished sentence goes to TTS right away (sentence by sentence = first audio sooner)
      → "agent_audio_start" {mime}, binary audio chunks…, "agent_audio_end"   (one audio segment per turn)
      → "agent_done" {text, timings}

One cached acknowledgement per conversation is available if an ERP lookup stays outstanding.
Each turn is logged as one JSON line (services/turn_log.py): timings, tools, tokens.

Barge-in: a new audio_start / text while the agent is still busy cancels the running turn (asyncio
cancellation), the filler included; what was heard and said so far stays in the history.
"""

import asyncio
import json
import re
import time
import uuid
from collections.abc import Awaitable, Callable
from contextlib import aclosing, suppress
from dataclasses import dataclass, field

from fastapi import WebSocket, WebSocketDisconnect
from pydantic import TypeAdapter, ValidationError

from app.agent import run_agent, sanitize_history
from app.agent.caller import CallerState
from app.agent.loop import ms_since
from app.agent.checkout import classify_intent
from app.clients import STTUpdate, TTSClient, get_stt_client, get_tts_client, get_voice_llm_client
from app.schemas import (
    AgentAudioEndMessage,
    MOCK_TTS_MIME,
    AgentAudioStartMessage,
    AgentDoneMessage,
    AgentTextMessage,
    AgentToolMessage,
    AudioEndMessage,
    AudioStartMessage,
    ChatMessage,
    DoneEvent,
    ErrorEvent,
    ReadyMessage,
    PlaybackInterrupted,
    ResetMessage,
    StartMessage,
    TextEvent,
    TextMessage,
    ToolCallEvent,
    ToolResultEvent,
    TranscriptMessage,
    TurnTimings,
    VoiceClientMessage,
    VoiceErrorMessage,
)
from app.schemas.base import WireModel
from app.tools import ErpClient, all_tools
from .voice_audit import persist_turn

from . import fillers, turn_log
from .fillers import CachedAudio
from .inbound_speech import FinalTranscriptStream, desk_speech
from .utterance import Utterance
from .vocabulary import stt_hint

client_message = TypeAdapter(VoiceClientMessage)
FILLER_DELAY = fillers.DELAY_S  # module attribute: tests shorten it


@dataclass
class Conversation:
    id: str
    actor_name: str | None = None
    order_id: str | None = None
    history: list[ChatMessage] = field(default_factory=list)
    caller: CallerState = field(default_factory=CallerState)  # the client on the line, once identified
    acknowledged_lookup: bool = False
    connected: bool = False
    turns: int = 0  # for the turn log
    last_seen: float = field(default_factory=time.monotonic)

    def invalidate_readback(self):
        if self.history and self.history[-1].content.endswith(("Confirmez-vous cette commande ?", "Do you confirm this order?")):
            self.history[-1] = ChatMessage(role="assistant", content="Relecture interrompue. Relisons le brouillon.")


# In memory: a reconnect with the same sessionId continues the conversation.
conversations: dict[str, Conversation] = {}


class VoiceConnection:
    """One WebSocket connection. Reads client messages; runs each turn as a background task."""

    def __init__(self, ws: WebSocket):
        self.ws = ws
        self.conversation: Conversation | None = None
        self.recording: Utterance | None = None  # while the key is down
        self.turn: asyncio.Task | None = None
        self.warm_up: asyncio.Task | None = None
        self._send_lock = asyncio.Lock()
        self.closing_stt: set[asyncio.Task] = set()
        self.pending_audits: set[asyncio.Task] = set()

    # ── sending ──

    async def send(self, msg: WireModel) -> None:
        await self._send(text=msg.to_json())

    async def send_bytes(self, data: bytes) -> None:
        await self._send(bytes=data)

    async def _send(self, **message) -> None:
        async with self._send_lock:
            with suppress(WebSocketDisconnect, RuntimeError):  # the client is gone: nothing to do
                if message.get("text") is not None:
                    await self.ws.send_text(message["text"])
                else:
                    await self.ws.send_bytes(message["bytes"])

    # ── receiving ──

    async def serve(self) -> None:
        await self.ws.accept()
        try:
            while True:
                frame = await self.ws.receive()
                if frame["type"] == "websocket.disconnect":
                    break
                if frame.get("bytes") is not None:
                    if self.recording:
                        self.recording.feed(frame["bytes"])
                    continue
                await self.handle_text(frame.get("text") or "")
        except WebSocketDisconnect:
            pass
        finally:
            try:
                await self.interrupt()
            finally:
                if self.conversation:
                    self.conversation.connected = False
                pending = self.closing_stt | self.pending_audits
                if pending:
                    await asyncio.gather(*pending, return_exceptions=True)

    async def handle_text(self, raw: str) -> None:
        try:
            msg = client_message.validate_python(json.loads(raw))
        except (json.JSONDecodeError, ValidationError):
            await self.send(VoiceErrorMessage(message="invalid JSON message"))
            return
        if not self.conversation and not isinstance(msg, StartMessage):
            await self.open()  # no "start" yet: open a fresh conversation

        match msg:
            case StartMessage(session_id=session_id, actor_name=actor_name, order_id=order_id):
                await self.interrupt()
                await self.open(session_id, actor_name, order_id)
            case AudioStartMessage(mime=mime, hint=hint):
                await self.interrupt()  # barge-in
                stt = get_stt_client()
                if stt.name == "soniox":
                    stt = FinalTranscriptStream(stt, self.closing_stt)
                self.recording = Utterance(stt, mime, hint, on_partial=self.send_partial)
            case AudioEndMessage():
                if self.recording:
                    utterance, self.recording = self.recording, None
                    self.start_turn(utterance=utterance)
            case TextMessage(text=text):
                await self.interrupt()
                self.start_turn(text=text)
            case PlaybackInterrupted():
                await self.interrupt()
                self.conversation.invalidate_readback()
            case ResetMessage():
                await self.interrupt()
                # A fresh conversation (new id): empty history, nobody identified on the line.
                await self.open(actor_name=self.conversation.actor_name, order_id=self.conversation.order_id)

    async def send_partial(self, update: STTUpdate) -> None:
        await self.send(TranscriptMessage(text=update.text, final=False, stable=update.stable))

    async def open(self, session_id: str | None = None, actor_name: str | None = None, order_id: str | None = None) -> None:
        if self.conversation:
            self.conversation.connected = False
        cutoff = time.monotonic() - 12 * 3600
        for key in [k for k, item in conversations.items() if not item.connected and item.last_seen < cutoff]:
            conversations.pop(key, None)
        previous = conversations.get(session_id or "")
        restore = session_id is not None and previous is None
        if previous and (previous.connected or (order_id and previous.order_id and order_id != previous.order_id)):
            # A second live tab must never share the first tab's caller, readback or order history.
            conv = Conversation(id=str(uuid.uuid4()))
        else:
            conv = previous or Conversation(id=session_id or str(uuid.uuid4()))
        # Acquire before the first await, including while hydrating a reconnect from the audit log.
        conv.connected = True
        conversations[conv.id] = self.conversation = conv
        if restore:
            try:
                records = await ErpClient("voice_agent").get("/api/calls", {"sessionId": session_id, "limit": 12})
                for row in reversed(records):
                    if row["transcript"] and row["reply"]:
                        conv.history.extend([ChatMessage(role="user", content=row["transcript"]),
                            ChatMessage(role="assistant", content=row["reply"] + " " + " ".join(row["checks"]))])
            except Exception:
                pass  # A fresh review is always required after a restart.
        if order_id:
            conv.order_id = order_id
        if actor_name:
            conv.actor_name = actor_name
        llm = get_voice_llm_client()
        await self.send(
            ReadyMessage(session_id=conv.id, stt=get_stt_client().name, tts=get_tts_client().name, llm=f"{llm.provider}:{llm.model}")
        )
        # Fetch the company vocabulary for the STT now, not when the caller first speaks.
        self.warm_up = self.warm_up or asyncio.create_task(stt_hint(get_stt_client().name, None))

    def start_turn(self, **turn_input) -> None:
        self.turn = asyncio.create_task(self.run_turn(self.conversation, **turn_input))

    async def interrupt(self) -> None:
        """Barge-in: drop a recording in progress, stop the running turn and wait until it has cleaned up."""
        if self.recording:
            self.recording.cancel()
            self.recording = None
        if self.turn and not self.turn.done():
            self.turn.cancel()
            with suppress(asyncio.CancelledError):
                await self.turn
        self.turn = None

    # ── one turn ──

    async def run_turn(
        self,
        conv: Conversation,
        text: str | None = None,
        utterance: Utterance | None = None,  # spoken: already being transcribed since audio_start
    ) -> None:
        t0 = time.perf_counter()  # end of caller speech
        timings = TurnTimings()
        conv.last_seen = time.monotonic()
        heard, spoken = "", ""
        step_text = ""  # what the model said since the last tool result (not yet in `working`)
        working: list[ChatMessage] | None = None
        committed = False
        speaker = Speaker(desk_speech(get_tts_client()), self.send, self.send_bytes)
        filler_task = None
        pending_lookups: set[str] = set()
        llm = get_voice_llm_client()
        llm_start = time.perf_counter()
        tool_names: list[str] = []
        checks: list[str] = []  # audit trail persisted to the ERP (voice_audit → /api/calls)
        reason = None
        queued = False
        usage = None
        outcome = "error"
        turn_id = str(uuid.uuid4())

        def first_token():
            if timings.llm_first_token_ms is None:
                timings.llm_first_token_ms = ms_since(llm_start)

        try:
            # 1. Speech → text: with a streaming STT only the last words are left to finalize
            if utterance is not None:
                text = await asyncio.wait_for(utterance.text(), timeout=12)
                timings.stt_ms = ms_since(t0)  # end of speech → final transcript
            heard = (text or "").strip()
            if not heard:
                conv.invalidate_readback()
                checks.append("Aucune parole intelligible.")
                await self.send(VoiceErrorMessage(message="Rien entendu — réessayez."))
                return
            intent = classify_intent(heard)
            checks.append(f"Intention : {intent}")
            if intent == "réclamation":
                reason = "Réclamation à suivre."
            await self.send(TranscriptMessage(text=heard, final=True))
            conv.turns += 1

            # 2. Agent, on a working copy of the history (committed at the end).
            #    Meanwhile, a waiting phrase if the agent stays silent for FILLER_DELAY (busy with tools).
            working = [*conv.history, ChatMessage(role="user", content=heard)]
            llm_start = time.perf_counter()
            agent = run_agent(working, llm=llm, tools=all_tools(), mode="voice", actor_name=conv.actor_name, caller=conv.caller,
                              session_id=conv.id, order_id=conv.order_id, on_first_token=first_token, inbound_desk=True)
            async for ev in agent:
                match ev:
                    case TextEvent(delta=delta):
                        spoken += delta
                        step_text += delta
                        await self.send(AgentTextMessage(delta=delta))
                        speaker.push(delta)
                    case ToolCallEvent(call=call):
                        if call.name.startswith(("get_", "check_", "search", "review_", "find_", "list_")):
                            pending_lookups.add(call.id)
                            if filler_task is None and not conv.acknowledged_lookup:
                                filler_task = asyncio.create_task(self.filler_after(conv, speaker, FILLER_DELAY))
                        tool_names.append(call.name)
                        await self.send(AgentToolMessage(name=call.name, args=call.arguments))
                    case ToolResultEvent(call_id=call_id, name=name, ok=ok, ms=ms, result=result):
                        pending_lookups.discard(call_id)
                        if not pending_lookups:
                            await cancel(filler_task)
                            filler_task = None
                        timings.tool_ms = (timings.tool_ms or 0) + ms
                        if name == "request_callback" and ok:
                            queued = True
                        if name in {"get_client", "get_order", "get_product_stock", "find_alternatives", "review_order", "confirm_order", "create_draft_order", "correct_order_line", "add_order_line"}:
                            info = {k: v for k, v in result.items() if k in {"orderId","id","status","name","requested","deliverable","unit","deliveryDate","client","number","issues","error"}} if isinstance(result, dict) else {}
                            checks.append(f"{name} · {json.dumps(info, ensure_ascii=False)[:600]}")
                        if name == "review_order" and ok:
                            for stock in result.get("stockChecks", []):
                                checks.append(f"{stock['productId']} · {stock['requested']} {stock['unit']} demandés / {stock['deliverable']} livrables")
                        if not ok or (name == "review_order" and result.get("issues")):
                            reason = f"À vérifier : {name}."
                        step_text = ""
                        await self.send(AgentToolMessage(name=name, ok=ok, ms=ms))
                    case DoneEvent(usage=model_usage):
                        usage = model_usage
                    case ErrorEvent(message=message):
                        reason = "Service de réponse indisponible."
                        await self.send(VoiceErrorMessage(message=message, recoverable=True))
                        spoken += "Je ne peux pas vérifier votre demande pour le moment."
                        await self.send(AgentTextMessage(delta="Je ne peux pas vérifier votre demande pour le moment."))
                        speaker.speak("Je ne peux pas vérifier votre demande pour le moment.")
            timings.llm_total_ms = ms_since(llm_start)
            conv.history = trim(working)
            committed = True
            await cancel(filler_task)  # the answer is complete: no filler from now on

            # 3. Speak the last sentence and wait until all the audio is sent
            await speaker.finish()
            timings.acknowledged = speaker.filler is not None
            if speaker.answer_first_byte_at:
                timings.useful_audio_ms = round((speaker.answer_first_byte_at - t0) * 1000)
            if speaker.failed or not speaker.answer_first_byte_at:
                conv.invalidate_readback()
            if speaker.failed:
                reason = "Synthèse vocale indisponible ; réponse écrite affichée."
                checks.append(f"TTS · {speaker.failure_code}")
                # The web player already understands this marker as a request for local speech.
                # No silence or synthetic timing is counted as provider audio.
                await self.send(AgentAudioStartMessage(mime=MOCK_TTS_MIME))
                await self.send(AgentAudioEndMessage())
            timings.tts_first_byte_ms = speaker.tts_first_byte_ms
            timings.tts_total_ms = speaker.tts_total_ms
            if speaker.first_byte_at:
                timings.total_ms = int((speaker.first_byte_at - t0) * 1000 + 0.5)
            if usage:
                checks.append("Jetons · " + usage.model_dump_json(by_alias=True, exclude_none=True))
            said = f"{speaker.filler.text} {spoken.strip()}" if speaker.filler else spoken
            await self.send(AgentDoneMessage(text=said.strip(), timings=timings, usage=usage))
            outcome = "done"

        except asyncio.CancelledError:
            outcome = "interrupted"
            await cancel(filler_task)
            # Interrupted: keep what was heard, the tool rounds already done (an order the agent created must stay
            # known) and what the agent had started to say. Not when the turn was already committed (barge-in during
            # the last sentence's audio): that would duplicate it. trim() closes a tool call cut mid-run.
            if heard and not committed:
                kept = working if working is not None else [*conv.history, ChatMessage(role="user", content=heard)]
                last = kept[-1]
                if step_text.strip() and not (last.role == "assistant" and last.tool_calls):
                    kept = [*kept, ChatMessage(role="assistant", content=f"{step_text.strip()} …")]
                conv.history = trim(kept)
            conv.invalidate_readback()
            await speaker.stop()
            raise
        except Exception:
            conv.invalidate_readback()
            reason = 'Service vocal indisponible.'
            await self.send(VoiceErrorMessage(message='Service vocal indisponible. Réessayez ou saisissez votre demande au clavier.'))
        finally:
            await speaker.stop()
            if utterance:
                utterance.cancel()  # interrupted while transcribing: close the provider stream
            if filler_task and not filler_task.done():
                filler_task.cancel()
            if heard:
                turn_log.write(turn_record(conv, llm, timings, t0, speaker, tool_names, usage, outcome, heard, spoken))
            record = {"turnId": turn_id, "sessionId": conv.id, "transcript": heard[:12000], "reply": spoken[:12000],
                      "checks": checks[-64:], "timings": timings.model_dump(by_alias=True, exclude_none=True, exclude={"acknowledged"}),
                      "reason": reason if not queued else None}
            await self.save_audit(record, conv.actor_name)

    async def save_audit(self, record: dict, actor_name: str | None) -> None:
        # agent_done can be followed immediately by a hang-up or a new turn. The outbox
        # writer owns this completed record and finishes independently of that cancellation.
        writer = asyncio.create_task(persist_turn(record, actor_name))
        self.pending_audits.add(writer)
        writer.add_done_callback(self.audit_finished)
        await asyncio.shield(writer)

    def audit_finished(self, writer: asyncio.Task) -> None:
        self.pending_audits.discard(writer)
        if not writer.cancelled():
            writer.exception()

    async def filler_after(self, conv: Conversation, speaker: "Speaker", delay: float) -> None:
        """After `delay` of agent silence, play a cached waiting phrase (shown in the transcript too)."""
        await asyncio.sleep(delay)
        if speaker.has_text or conv.acknowledged_lookup:
            return
        filler = fillers.pick()
        if filler and speaker.play(filler):
            conv.acknowledged_lookup = True
            await self.send(AgentTextMessage(delta=f"{filler.text} "))


async def cancel(task: asyncio.Task | None) -> None:
    if task and not task.done():
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


def turn_record(conv, llm, timings: TurnTimings, t0: float, speaker, tool_names, usage, outcome, heard, spoken) -> dict:
    """One line of the turn log (services/turn_log.py)."""
    answer_at = speaker.answer_first_byte_at if speaker else None
    filler = speaker.filler if speaker else None
    return {
        "session": conv.id,
        "turn": conv.turns,
        "outcome": outcome,  # done | interrupted (barge-in) | error
        "llm": f"{llm.provider}:{llm.model}",
        "stt": getattr(get_stt_client(), "name", "?"),
        "tts": getattr(get_tts_client(), "name", "?"),
        "sttMs": timings.stt_ms,  # end of speech → final transcript
        "llmFirstTokenMs": timings.llm_first_token_ms,  # final transcript → first spoken token
        "llmTotalMs": timings.llm_total_ms,
        "ttsFirstByteMs": timings.tts_first_byte_ms,  # first sentence → its first audio byte
        "firstAudioMs": timings.total_ms,  # end of speech → first sound (filler included): the jury's number
        "answerAudioMs": int((answer_at - t0) * 1000 + 0.5) if answer_at else None,  # → first sound of the answer
        "filler": filler.text if filler else None,
        "toolCount": len(tool_names),
        "tools": tool_names,
        "inputTokens": usage.input_tokens if usage else None,
        "outputTokens": usage.output_tokens if usage else None,
        "cacheReadTokens": usage.cache_read_input_tokens if usage else None,
        "cacheWriteTokens": usage.cache_creation_input_tokens if usage else None,
        "client": conv.caller.client_id,
        "heard": heard,
        "said": spoken.strip(),
    }


class Speaker:
    """Buffers the streamed text, cuts it into sentences and speaks them in order, as one audio segment.
    A cached filler (play) goes in the same queue, so it plays before any sentence queued after it."""

    # a sentence ends with . ! ? … followed by a space ("18.50" is not a boundary)
    cooldowns: dict[str, tuple[float, str]] = {}
    SENTENCE = re.compile(r"^([\s\S]*?[.!?…])\s+")

    def __init__(self, tts: TTSClient, send: Callable[[WireModel], Awaitable], send_bytes: Callable[[bytes], Awaitable]):
        self.tts, self.send, self.send_bytes = tts, send, send_bytes
        self.buffer = ""
        self.sentences: asyncio.Queue[str | CachedAudio | None] = asyncio.Queue()
        self.worker: asyncio.Task | None = None  # speaks the queued sentences one after the other
        self.started = False
        self.has_text = False  # the agent has produced text this turn
        self.filler: CachedAudio | None = None  # the waiting phrase played this turn, if any
        self.first_byte_at: float | None = None  # first audio byte sent (filler included)
        self.answer_first_byte_at: float | None = None  # first audio byte of the agent's own words
        self.failed = False  # TTS down: the answer stays readable on screen, the web player may speak it locally
        self.failure_code = ""
        self.tts_first_byte_ms: int | None = None
        self.tts_total_ms = 0

    def push(self, delta: str) -> None:
        self.has_text = self.has_text or bool(delta.strip())
        self.buffer += delta
        while m := self.SENTENCE.match(self.buffer):
            self.speak(m[1])
            self.buffer = self.buffer[m.end() :]

    def speak(self, sentence: str) -> None:
        if not sentence.strip():
            return
        self.has_text = True
        self._queue(sentence)

    def play(self, audio: CachedAudio) -> bool:
        """Queue a cached filler. Not after the agent started speaking, and once per turn. True if queued."""
        if self.has_text or self.filler is not None:
            return False
        self.filler = audio
        self._queue(audio)
        return True

    def _queue(self, item: str | CachedAudio) -> None:
        if self.worker is None:
            self.worker = asyncio.create_task(self._speak_queued())
        self.sentences.put_nowait(item)

    async def finish(self) -> None:
        """Speak what is left in the buffer, wait for all the audio, close the segment."""
        self.speak(self.buffer)
        self.buffer = ""
        if self.worker:
            self.sentences.put_nowait(None)
            await self.worker
        if self.started:
            await self.send(AgentAudioEndMessage())
            self.started = False

    async def stop(self) -> None:
        """Interrupted: drop the queued sentences, close the segment if audio was sent."""
        if self.worker:
            self.worker.cancel()
            with suppress(asyncio.CancelledError):
                await self.worker
        if self.started:
            await self.send(AgentAudioEndMessage())
            self.started = False

    async def _speak_queued(self) -> None:
        while (item := await self.sentences.get()) is not None:
            if isinstance(item, CachedAudio):  # filler: already synthesized, no TTS round-trip
                for chunk in item.chunks:
                    await self._send_audio(chunk, item.mime)
                continue
            if self.failed:
                continue
            provider = getattr(self.tts, "name", type(self.tts).__name__)
            until, code = self.cooldowns.get(provider, (0, ""))
            if time.monotonic() < until:  # the provider refused us recently (quota, key): don't hammer it
                self.failed, self.failure_code = True, code
                await self.send(VoiceErrorMessage(recoverable=True, message="Synthèse distante indisponible. La réponse reste lisible."))
                continue
            tts_start = time.perf_counter()
            try:
                async with asyncio.timeout(12):
                    result = await self.tts.synthesize(item)
                    # aclosing: on barge-in (cancellation) the provider's HTTP stream is closed right away
                    async with aclosing(result.chunks) as chunks:  # type: ignore[type-var]
                        async for chunk in chunks:
                            first_answer_chunk = self.answer_first_byte_at is None
                            if first_answer_chunk:
                                self.tts_first_byte_ms = ms_since(tts_start)
                            sent_at = await self._send_audio(chunk, result.mime)
                            if first_answer_chunk:
                                self.answer_first_byte_at = sent_at
            except Exception as exc:
                self.failed = True
                status = re.search(r"\bHTTP (\d{3})\b", str(exc))
                self.failure_code = f"HTTP {status[1]}" if status else type(exc).__name__
                if status and status[1] in {"401", "402", "429"}:
                    self.cooldowns[provider] = (time.monotonic() + 90, self.failure_code)
                await self.send(VoiceErrorMessage(recoverable=True, message="Voix indisponible. La réponse reste lisible à l’écran."))
            finally:
                self.tts_total_ms += ms_since(tts_start)

    async def _send_audio(self, chunk: bytes, mime: str) -> float:
        if not self.started:
            self.started = True
            await self.send(AgentAudioStartMessage(mime=mime))
        sent_at = time.perf_counter()
        if self.first_byte_at is None:
            self.first_byte_at = sent_at
        await self.send_bytes(chunk)
        return sent_at


def trim(history: list[ChatMessage], max_messages: int = 40) -> list[ChatMessage]:
    """Keep the last ~40 messages, starting on a user message (never split a tool call from its result)."""
    history = sanitize_history(history)  # no dangling tool call (cancelled mid-tool), no orphan result
    if len(history) <= max_messages:
        return history
    start = next((i for i, m in enumerate(history) if i >= len(history) - max_messages and m.role == "user"), -1)
    return history[start:] if start > 0 else history

