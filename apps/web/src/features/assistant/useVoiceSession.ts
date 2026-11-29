/**
 * Push-to-talk voice session over WS /ai/voice (contract: VoiceClientMessage / VoiceServerMessage in @kit/shared).
 * Mic → MediaRecorder (webm/opus) chunks every 100 ms, streamed as binary frames between audio_start and audio_end:
 * the server transcribes them as they arrive and sends `transcript` final:false (live text) before the final one.
 * Agent audio: binary frames between agent_audio_start/end → one Blob → <audio>. Mock TTS → speechSynthesis (fr-FR).
 */
import { leaUtterance } from "./lea-voice";
import { useCallback, useEffect, useRef, useState } from "react";
import { MOCK_TTS_MIME, type StudioSample, type TurnTimings, type VoiceClientMessage, type VoiceServerMessage } from "@kit/shared";
import { AI_BASE } from "@/lib/api";
import { SilenceEndpoint } from "./silence-endpoint";
import { SegmentPlayer } from "./audio-player";
import type { ToolRun } from "./tools";

export type Conn = "connecting" | "ready" | "offline";
export type Activity = "idle" | "recording" | "thinking" | "speaking";
export type MicState = "unknown" | "granted" | "denied" | "unsupported";

export interface VoiceTurn {
  id: number;
  /** text: live while recording/transcribing (stable = its final words), definitive once status is "final". */
  caller: { text: string; stable?: string; at: number; status: "recording" | "transcribing" | "final"; typed?: boolean };
  agent: { text: string; at?: number; tools: ToolRun[]; done: boolean; error?: string; interrupted?: boolean };
  timings?: TurnTimings;
  /** Client-side: caller release → agent audio actually starts playing (or speech synthesis starts). */
  perceivedMs?: number;
}

export interface Providers { llm: string; stt: string; tts: string; sessionId: string }

const REC_MIME = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"];
const wsUrl = () => `${location.protocol === "https:" ? "wss" : "ws"}://${location.host}${AI_BASE}/voice`;

export function useVoiceSession(orderId?: string, studioTicket?: string, capture?: import("./studio-recording").StudioRecording) {
  const [studioSample, setStudioSample] = useState<StudioSample>();
  const [conn, setConn] = useState<Conn>("connecting");
  const [activity, setActivity] = useState<Activity>("idle");
  const [mic, setMic] = useState<MicState>("unknown");
  const [providers, setProviders] = useState<Providers>();
  const [turns, setTurns] = useState<VoiceTurn[]>([]);
  const [level, setLevel] = useState(0);
  const [lastError, setLastError] = useState<string>();

  const ws = useRef<WebSocket>();
  const sessionId = useRef<string>();
  const alive = useRef(true);
  const turnSeq = useRef(0);
  const currentTurn = useRef<number>();
  // mic
  const stream = useRef<MediaStream>();
  const recorder = useRef<MediaRecorder>();
  const pressed = useRef(false);
  const audioCtx = useRef<AudioContext>();
  const analyser = useRef<AnalyserNode>();
  const raf = useRef<number>();
  // playback
  const player = useRef<SegmentPlayer>();
  const audioMime = useRef<string>();
  const discardAudio = useRef(false); // audio of an interrupted turn still draining
  const releasedAt = useRef<number>();
  const turnHasAudio = useRef(false);

  const patchTurn = useCallback((id: number | undefined, fn: (t: VoiceTurn) => VoiceTurn) => {
    if (id == null) return;
    setTurns((ts) => ts.map((t) => (t.id === id ? fn(t) : t)));
  }, []);

  const newTurn = useCallback((caller: VoiceTurn["caller"]) => {
    const id = ++turnSeq.current;
    const prev = currentTurn.current;
    currentTurn.current = id;
    turnHasAudio.current = false;
    audioMime.current = undefined;
    discardAudio.current = true;
    setTurns((ts) => [
      ...ts.map((t) => (t.id === prev && !t.agent.done ? { ...t, agent: { ...t.agent, done: true, interrupted: true } } : t)),
      { id, caller, agent: { text: "", tools: [], done: false } },
    ]);
    return id;
  }, []);

  const send = useCallback((m: VoiceClientMessage) => {
    if (ws.current?.readyState === WebSocket.OPEN) ws.current.send(JSON.stringify(m));
  }, []);

  // ── Playback ──
  const stopPlayback = useCallback(() => {
    try { window.speechSynthesis?.cancel(); } catch { /* ignore */ }
    const p = player.current;
    player.current = undefined;
    p?.stop();
    setActivity((a) => (a === "speaking" ? "idle" : a));
  }, []);

  const interruptPlayback = useCallback(() => {
    if (player.current || window.speechSynthesis?.speaking) send({type:"playback_interrupted"});
    stopPlayback();
  }, [send, stopPlayback]);

  const markPerceived = useCallback((id: number | undefined) => {
    const t0 = releasedAt.current;
    if (t0 == null) return;
    releasedAt.current = undefined;
    patchTurn(id, (t) => ({ ...t, perceivedMs: Math.round(performance.now() - t0) }));
  }, [patchTurn]);

  const speak = useCallback((text: string, id: number | undefined) => {
    const synth = window.speechSynthesis;
    if (!synth || !text.trim()) { setActivity("idle"); return; }
    stopPlayback();
    const u = leaUtterance(synth, text);
    if (!u) { setActivity("idle"); return; }
    u.onstart = () => { setActivity("speaking"); markPerceived(id); };
    u.onend = u.onerror = () => setActivity((a) => (a === "speaking" ? "idle" : a));
    setActivity("speaking");
    synth.speak(u);
  }, [markPerceived, stopPlayback]);

  // ── Server messages ──
  const onMessage = useCallback((ev: MessageEvent) => {
    if (typeof ev.data !== "string") {
      if (!discardAudio.current) { player.current?.push(ev.data as ArrayBuffer); capture?.agentChunk(ev.data as ArrayBuffer); }
      return;
    }
    let m: VoiceServerMessage | {type: "studio"; sample: StudioSample};
    try { m = JSON.parse(ev.data); } catch { return; }
    const id = currentTurn.current;
    switch (m.type) {
      case "studio":
        setStudioSample(m.sample);
        break;
      case "ready":
        sessionId.current = m.sessionId;
        setProviders({ llm: m.llm, stt: m.stt, tts: m.tts, sessionId: m.sessionId });
        setConn("ready");
        break;
      case "transcript": {
        const turn = id;
        if (!m.final) {
          // Live partial while the caller speaks (or just after the release): never over a final text.
          patchTurn(turn, (t) => (t.caller.status === "final" ? t : { ...t, caller: { ...t.caller, text: m.text, stable: m.stable ?? "" } }));
          break;
        }
        // Typed turns already show the caller text; the server echoes it as a transcript.
        if (turn == null) newTurn({ text: m.text, at: Date.now(), status: "final" });
        else patchTurn(turn, (t) => ({ ...t, caller: { ...t.caller, text: m.text, status: "final" } }));
        setActivity((a) => (a === "recording" || a === "speaking" ? a : "thinking"));
        break;
      }
      case "agent_text":
        patchTurn(id, (t) => ({ ...t, agent: { ...t.agent, text: t.agent.text + m.delta, at: t.agent.at ?? Date.now() } }));
        break;
      case "agent_tool":
        patchTurn(id, (t) => {
          const tools = [...t.agent.tools];
          if (m.ok === undefined) tools.push({ id: `${t.id}-${tools.length}`, name: m.name, args: m.args });
          else {
            const i = tools.findIndex((x) => x.name === m.name && x.ok === undefined);
            if (i >= 0) tools[i] = { ...tools[i], ok: m.ok, ms: m.ms };
            else tools.push({ id: `${t.id}-${tools.length}`, name: m.name, ok: m.ok, ms: m.ms });
          }
          return { ...t, agent: { ...t.agent, tools, at: t.agent.at ?? Date.now() } };
        });
        break;
      case "agent_audio_start":
        discardAudio.current = false;
        audioMime.current = m.mime;
        capture?.startAgent(m.mime);
        turnHasAudio.current = true;
        if (m.mime !== MOCK_TTS_MIME) {
          stopPlayback();
          const p: SegmentPlayer = new SegmentPlayer(m.mime, {
            onPlaying: () => { capture?.playing(); setActivity("speaking"); markPerceived(id); },
            onEnded: () => {
              capture?.endAgent();
              if (player.current === p) player.current = undefined;
              setActivity((a) => (a === "recording" ? a : "idle"));
            },
          });
          player.current = p;
        }
        break;
      case "agent_audio_end":
        // An interrupted turn's segment closes after the new turn started: drop it.
        if (discardAudio.current) break;
        player.current?.end();
        break;
      case "agent_done":
        patchTurn(id, (t) => ({ ...t, timings: m.timings, agent: { ...t.agent, done: true, text: t.agent.text || m.text } }));
        if (audioMime.current === MOCK_TTS_MIME && turnHasAudio.current) speak(m.text, id);
        else if (!turnHasAudio.current || !player.current) setActivity((a) => (a === "thinking" ? "idle" : a));
        audioMime.current = undefined;
        currentTurn.current = undefined;
        break;
      case "error":
        setLastError(m.message);
        if (m.recoverable) {
          patchTurn(id, (t) => ({ ...t, agent: { ...t.agent, error: m.message } }));
          break;
        }
        if (id != null) patchTurn(id, (t) => ({ ...t, caller: { ...t.caller, status: "final" }, agent: { ...t.agent, done: true, error: m.message } }));
        currentTurn.current = undefined;
        setActivity((a) => (a === "thinking" ? "idle" : a));
        break;
    }
  }, [capture, markPerceived, newTurn, patchTurn, speak, stopPlayback]);

  // ── Connection (auto-reconnect, same sessionId keeps the server-side history) ──
  const connect = useCallback(() => {
    if (!alive.current) return;
    ws.current?.close();
    setConn("connecting");
    const sock = new WebSocket(wsUrl() + (studioTicket ? "/studio/" + encodeURIComponent(studioTicket) : ""));
    sock.binaryType = "arraybuffer";
    ws.current = sock;
    sock.onopen = () => sock.send(JSON.stringify({ type: "start", sessionId: sessionId.current, orderId, actorName: "Agent vocal" } satisfies VoiceClientMessage));
    sock.onmessage = onMessage;
    sock.onclose = () => {
      if (ws.current !== sock) return;
      setConn("offline");
      setActivity((a) => (a === "speaking" ? a : "idle"));
      if (alive.current && !studioTicket) window.setTimeout(() => { if (ws.current === sock) connect(); }, 3000);
    };
  }, [onMessage, orderId, studioTicket]);

  useEffect(() => {
    alive.current = true;
    const timer = window.setTimeout(connect, 0);
    return () => {
      clearTimeout(timer);
      alive.current = false;
      const s = ws.current;
      ws.current = undefined;
      s?.close();
      stopPlayback();
      if (raf.current) cancelAnimationFrame(raf.current);
      try { recorder.current?.stop(); } catch { /* ignore */ }
      stream.current?.getTracks().forEach((t) => t.stop());
      void audioCtx.current?.close().catch(() => undefined);
    };
  }, [connect, stopPlayback]);

  // ── Mic ──
  const ensureMic = useCallback(async (): Promise<MediaStream | undefined> => {
    if (stream.current?.active) return stream.current;
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") { setMic("unsupported"); return undefined; }
    try {
      const s = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
      if (!alive.current) { s.getTracks().forEach(t => t.stop()); return undefined; }
      stream.current = s;
      setMic("granted");
      const Ctx = window.AudioContext ?? (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
      const ctx = new Ctx();
      const an = ctx.createAnalyser();
      an.fftSize = 512;
      ctx.createMediaStreamSource(s).connect(an);
      audioCtx.current = ctx;
      analyser.current = an;
      return s;
    } catch (e) {
      setMic((e as DOMException).name === "NotAllowedError" || (e as DOMException).name === "SecurityError" ? "denied" : "unsupported");
      return undefined;
    }
  }, []);

  const stopTalking = useCallback(() => {
    if (!pressed.current) return;
    pressed.current = false;
    if (raf.current) cancelAnimationFrame(raf.current);
    setLevel(0);
    const rec = recorder.current;
    recorder.current = undefined;
    if (rec && rec.state !== "inactive") {
      rec.stop();
      patchTurn(currentTurn.current, (t) => ({ ...t, caller: { ...t.caller, status: "transcribing" } }));
      setActivity("thinking");
    }
  }, [patchTurn]);

  const meter = useCallback((autoEnd: boolean) => {
    const an = analyser.current;
    if (!an) return;
    const buf = new Uint8Array(an.fftSize);
    const started = performance.now();
    const endpoint = new SilenceEndpoint(started);
    const tick = () => {
      an.getByteTimeDomainData(buf);
      let sum = 0;
      for (const v of buf) { const x = (v - 128) / 128; sum += x * x; }
      const rms = Math.sqrt(sum / buf.length);
      setLevel(Math.min(1, rms * 4));
      if (autoEnd && endpoint.finished(rms, performance.now())) { stopTalking(); return; }
      raf.current = requestAnimationFrame(tick);
    };
    tick();
  }, [stopTalking]);

  const startTalking = useCallback(async (autoEnd = false) => {
    if (pressed.current || conn !== "ready") return;
    pressed.current = true;
    interruptPlayback();
    const s = await ensureMic();
    // Released while the permission prompt / mic warm-up was pending: do not record a stub.
    if (!s || !pressed.current) { pressed.current = false; return; }
    const mime = REC_MIME.find((t) => MediaRecorder.isTypeSupported(t)) ?? "";
    const rec = new MediaRecorder(s, mime ? { mimeType: mime } : undefined);
    recorder.current = rec;
    send({ type: "audio_start", mime: rec.mimeType || mime || "audio/webm" });
    capture?.startCaller();
    rec.ondataavailable = (e) => { if (e.data.size && ws.current?.readyState === WebSocket.OPEN) { ws.current.send(e.data); capture?.callerChunk(e.data); } };
    rec.onstop = () => {
      // The last dataavailable fires before stop, so every chunk has been queued on the socket.
      capture?.endCaller();
      send({ type: "audio_end" });
      releasedAt.current = performance.now();
    };
    void audioCtx.current?.resume();
    rec.start(100); // a chunk every 100 ms: the STT hears the words while they are spoken
    newTurn({ text: "", at: Date.now(), status: "recording" });
    setActivity("recording");
    setLastError(undefined);
    meter(autoEnd);
  }, [capture, conn, ensureMic, interruptPlayback, meter, newTurn, send]);

  const sendText = useCallback((text: string) => {
    const v = text.trim();
    if (!v || conn !== "ready") return;
    interruptPlayback();
    capture?.typed();
    newTurn({ text: v, at: Date.now(), status: "final", typed: true });
    send({ type: "text", text: v });
    releasedAt.current = performance.now();
    setActivity("thinking");
    setLastError(undefined);
  }, [capture, conn, interruptPlayback, newTurn, send]);

  const reset = useCallback(() => {
    stopPlayback();
    send({ type: "reset" });
    currentTurn.current = undefined;
    setTurns([]);
    setActivity("idle");
    setLastError(undefined);
  }, [send, stopPlayback]);

  return {
    conn, activity, mic, providers, turns, level, lastError, studioSample,
    async playExample(blob: Blob) {
      const socket = ws.current;
      if (!socket || socket.readyState !== WebSocket.OPEN) throw Error("Session fermée.");
      const audio = new AudioContext();
      let source: AudioBufferSourceNode | undefined;
      try {
        await audio.resume();
        const buffer=await audio.decodeAudioData(await blob.arrayBuffer());
        const data=await blob.arrayBuffer();
        interruptPlayback();
        newTurn({text:"",at:Date.now(),status:"recording"});
        setActivity("recording");
        send({type:"audio_start",mime:blob.type});
        capture?.startCaller();capture?.callerChunk(blob);
        source=audio.createBufferSource();source.buffer=buffer;source.connect(audio.destination);source.start();
        const block=Math.max(1,Math.ceil(data.byteLength/(buffer.duration*10)));
        const start=performance.now();
        for(let pos=0;pos<data.byteLength;pos+=block){
          if(socket.readyState!==WebSocket.OPEN)throw Error("Session fermée.");
          socket.send(data.slice(pos,pos+block));
          await new Promise(r=>setTimeout(r,Math.max(0,start+Math.min(1,(pos+block)/data.byteLength)*buffer.duration*1000-performance.now())));
        }
        capture?.endCaller();send({type:"audio_end"});releasedAt.current=performance.now();setActivity("thinking");
      }finally{try{source?.stop();}catch{/* already ended */}await audio.close();}
    },
    requestMic: ensureMic,
    muteMic: (muted: boolean) => { stream.current?.getAudioTracks().forEach(t => { t.enabled = !muted; }); },
    hangup: () => { stopTalking(); stopPlayback(); if (ws.current?.readyState === WebSocket.OPEN) ws.current.send(JSON.stringify({type:"hangup"})); },
    startTalking, stopTalking, sendText, stopPlayback: interruptPlayback, reset, reconnect: connect,
  };
}
