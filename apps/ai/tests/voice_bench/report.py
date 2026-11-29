"""Summarize recorded browser trials. Missing observations remain missing."""
import argparse
import json
import math
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
CASES = {"identity":"Identity", "available":"Stock", "confirm":"Approval", "replacement":"Alternatives",
         "ambiguous":"Clarification", "complaint":"Complaint / handoff"}
ORDER = ["current","speed","release-ack","fusion","restored","restored-final","delivery","side-voice-guard",
         "side-haiku","side-narration","side-tool-language","side-scenario-fixes","side-silence","current-diagnostics","restored-diagnostics","delivery-diagnostics",
         "current-clarification-handoff","delivery-clarification-handoff"]
COLUMNS = ("played", "usefulAudioMs", "sttMs", "modelEvent", "toolMs", "ttsFirstByteMs", "llmTotalMs", "ttsTotalMs", "elapsed")


def pair(values):
    ordered = sorted(v for v in values if v is not None)
    return f"{median(ordered):.0f}/{ordered[math.ceil(.9*len(ordered))-1]:.0f}" if ordered else "—"


def metric(row, key):
    return row.get(key) if key in {"played","elapsed","modelEvent"} else row.get("timings",{}).get(key)


def make_report(folder):
    versions={}
    for name in ORDER:
        path=folder/(name+".json")
        if path.exists():
            raw=json.loads(path.read_text("utf-8"))
            versions[name]=[r for r in raw if r.get("scenario")]
    head = ["# Voice benchmark measurements", "",
            "All durations are milliseconds, median / nearest-rank p90. Playback is Chromium’s first playing event from push-to-talk release. Useful is the server’s first byte carrying the answer. Soniox is the residual finalization after release. Claude TTFT is the first nonempty streamed text, tool-JSON or thinking delta of the first model call. Tools is the sum of tool execution times. TTS first is first answer synthesis to its first byte, including a local cache hit. Loop includes ERP and model orchestration. TTS total is cumulative synthesis time. End is release to the complete server reply and at least one playback event. Stages overlap.", "",
            "A dash means the stage was skipped or no observation was emitted. The table includes timings for all available events, including failed turns. Pass is the semantic and tool assertion with audible playback and no error. Check the pass count alongside each percentile. Small five-client scenario groups should be interpreted together with the pooled batch.", ""]
    head += ["Build keys: current = 258dde0 (identical AI tree in 4ab47de / 5ccefee), speed = unversioned local snapshot, fusion = 00495ec, release-ack = 6d575a1, restored = afaa58c (shortcuts/cache), restored-final = a9743e6 (+ asynchronous finalization cleanup), delivery = the shipped branch with the handoff fix. Side branches: side-voice-guard = a205248 / Sonnet, side-haiku = the same source with the explicit historical Haiku override if available, side-narration = 35f27bd, side-tool-language = a0c0a77, side-scenario-fixes = 608da73, side-silence = c091122. Diagnostic rows use the same referenced build as their prefix.", ""]
    head += ["The four main questions use identical trimmed French WAVs, paced as live audio in 100 ms frames, a fresh WebSocket per call, the same Chromium player, network, ERP fixture and actor protocol. The approval times the final spoken yes following a real fixture order review. The ERP owns the reservation. Different revisions used their own voice defaults and the same project provider credentials. The main suite uses a small ERP fixture without company markdown. The separate prompt probe includes the real project context markdown. Provider load, cache state, and the time of day can vary.", "",
             "Clarification/handoff rows use two products sharing the alias loup and verify the complaint is pending in the ERP after the caller hangs up. Earlier exploratory diagnostics used the kit’s single matching loup product; the question-mark assertion could reject a valid stock answer in those runs. Only the matching two-product diagnostic is used for the clarification comparison.", ""]
    head += ["The deployed baseline, both restoration steps and the final delivery use isolated, serialized playback runs. Following the request to finish faster, the extra Haiku override and matched clarification/handoff replays share the host. The last sibling revision may overlap these supplementary calls. Use those runs for correctness and approximate historical context; the headline speedup uses the isolated runs.", ""]
    result=head
    for target in (1,5):
        result += [f"## {target} simultaneous caller"+("s" if target>1 else ""),"",
                   "| Build | Scenario | Pass/n | Played | Useful | Soniox | Claude TTFT | ERP tools | TTS first | Loop | TTS total | End |",
                   "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for name, rows in versions.items():
            for key,label in [*CASES.items(),("all","All")]:
                if key=="all" and target==1:
                    continue
                batch=[r for r in rows if r["load"]==target and (r["scenario"]==key or key=="all")]
                if not batch:
                    continue
                passed=sum(bool(r["valid"] and not r["errs"] and not r["problem"] and r.get("played") is not None) for r in batch)
                result.append("| "+" | ".join([name,label,f"{passed}/{len(batch)}",*[pair(metric(r,col) for r in batch) for col in COLUMNS]])+" |")
        result.append("")
    result += ["## Provider and cache observations","",
               "| Build | Single calls | Claude calls | With prompt-cache reads | Median nonzero cache-read tokens | With acknowledgement | Distinct sessions / total |",
               "|---|---:|---:|---:|---:|---:|---:|"]
    for name, rows in versions.items():
        batch=[r for r in rows if r["load"]==1]
        used=[r.get("usage") or {} for r in batch]
        hits=[u.get("cacheReadInputTokens",0) for u in used if u.get("cacheReadInputTokens")]
        result.append(f"| {name} | {len(batch)} | {sum(r.get('modelCalls',0) for r in batch)} | {len(hits)} | "
                      f"{median(hits) if hits else '—'} | {sum(bool(r['timings'].get('acknowledged')) for r in batch)} | "
                      f"{len({r.get('session') for r in rows if r.get('session')})}/{len(rows)} |")
    return "\n".join(result)+"\n"


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results",type=Path,default=HERE/"results")
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    report=make_report(args.results)
    if args.output:
        args.output.write_text(report,encoding="utf-8")
    else:
        print(report)
