// Node 22+. Replay the same French recordings against a local, isolated voice service.
import { readFileSync } from "node:fs";
import { setTimeout as pause } from "node:timers/promises";

const port = Number(process.argv[2] ?? 4100);
const scenarios = ["stock", "replacement", "ambiguous", "complaint"];
const noisy = process.argv.includes("--noise");
if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error("Invalid local port");

function recording(name) {
  const wav = readFileSync(new URL("../apps/ai/tests/fixtures/voice/" + name + ".wav", import.meta.url));
  if (!noisy) return wav;
  // Seeded noise on PCM samples only. Leave the RIFF header and metadata intact.
  if (wav.readUInt16LE(34) !== 16) throw new Error("PCM16 required");
  let seed = 42;
  for (let pos = 12; pos + 8 <= wav.length;) {
    const length = wav.readUInt32LE(pos + 4);
    if (wav.toString("ascii", pos, pos + 4) === "data") {
      for (let i = pos + 8; i + 1 < pos + 8 + length; i += 2) {
        seed = (Math.imul(1664525, seed) + 1013904223) >>> 0;
        const sample = wav.readInt16LE(i) + Math.round((seed / 4294967296 - 0.5) * 3500);
        wav.writeInt16LE(Math.min(32767, Math.max(-32768, sample)), i);
      }
      return wav;
    }
    pos += 8 + length + (length % 2);
  }
  throw new Error("Missing data chunk");
}

async function evaluate(scenario) {
  const wav = recording(scenario);
  const ws = new WebSocket(`ws://127.0.0.1:${port}/voice`);
  const result = { scenario, noisy, tools: [], errors: 0 };
  let released;
  let finished = false;
  const send = (msg) => ws.send(JSON.stringify(msg));
  await new Promise((resolve) => {
    function finish() {
      if (finished) return;
      finished = true;
      clearTimeout(deadline);
      if (ws.readyState === WebSocket.OPEN) ws.close();
      resolve();
    }
    const deadline = setTimeout(() => { result.timeout = true; finish(); }, 60000);
    ws.onopen = () => send({ type: "start" });
    ws.onerror = () => { result.errors++; finish(); };
    ws.onclose = finish;
    ws.onmessage = async ({data}) => {
      if (typeof data !== "string") {
        if (released && result.receivedAudioMs === undefined) result.receivedAudioMs = Math.round(performance.now() - released);
        return;
      }
      const msg = JSON.parse(data);
      if (msg.type === "ready") {
        send({ type: "audio_start", mime: "audio/wav" });
        const size = Math.round(wav.readUInt32LE(28) / 10);
        for (let start = 0; start < wav.length && !finished; start += size) {
          ws.send(wav.subarray(start, start + size));
          await pause(100);
        }
        if (!finished) { released = performance.now(); send({type: "audio_end"}); }
      } else if (msg.type === "transcript" && msg.final) result.transcript = msg.text;
      else if (msg.type === "agent_tool" && msg.ms != null) result.tools.push({ name: msg.name, ms: msg.ms, ok: msg.ok });
      else if (msg.type === "error") { result.errors++; if (!msg.recoverable && !result.transcript) finish(); }
      else if (msg.type === "agent_done") {
        Object.assign(result, { reply: msg.text, timings: msg.timings, usage: msg.usage });
        finish();
      }
    };
  });
  console.log(JSON.stringify(result));
  if (!result.reply || result.errors) process.exitCode = 1;
}

for (const scenario of scenarios) await evaluate(scenario);
