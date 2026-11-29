"""Recorded French audio through the actual providers and the production Chromium player."""
import argparse
import ast
import array
from contextlib import contextmanager, nullcontext
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import time
import urllib.request
import uuid
import wave

BENCH = Path(__file__).resolve().parent
ROOT = BENCH.parents[3]
WIN = os.name == "nt"
DOCKER = ["wsl", "-e", "docker"] if WIN and not shutil.which("docker") else ["docker"]


@contextmanager
def exclusive_machine():
    """One benchmark controls provider load at a time. The OS releases the lock on process exit."""
    path = Path(tempfile.gettempdir()) / "voice-erp-playback-benchmark.lock"
    with path.open("a+b") as lock:
        if not lock.tell():
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        if WIN:
            import msvcrt
            while True:
                try:
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except PermissionError:
                    time.sleep(.5)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def docker(*args, check=True):
    result = subprocess.run([*DOCKER, *args], capture_output=True, encoding="utf-8", errors="replace")
    if check and result.returncode:
        raise RuntimeError(f"Docker {args[0]} failed: {result.stderr.strip()[-480:]}")
    return result.stdout.strip()


def host(path):
    path = Path(path).resolve()
    return "/mnt/" + path.drive[0].lower() + path.as_posix()[2:] if DOCKER[0] == "wsl" else str(path)


def trim(source, target):
    with wave.open(str(source)) as reader:
        assert reader.getsampwidth() == 2 and reader.getnchannels() == 1
        rate = reader.getframerate()
        samples = array.array("h", reader.readframes(reader.getnframes()))
    frame = rate // 100
    end = len(samples)
    while end > frame and sum(x*x for x in samples[end-frame:end]) < frame * 230**2:
        end -= frame
    with wave.open(str(target), "wb") as writer:
        writer.setparams((1, 2, rate, 0, "NONE", ""))
        writer.writeframes(samples[:end].tobytes())


def measure(args):
    chrome = args.chrome or shutil.which("google-chrome") or shutil.which("chromium") or (
        r"C:\Program Files\Google\Chrome\Application\chrome.exe" if WIN else None)
    if not chrome or not Path(chrome).is_file():
        raise ValueError("Provide --chrome pointing to a Chromium executable.")
    if not args.env_file.is_file():
        raise ValueError("Provide --env-file for the three configured real providers.")
    label = uuid.uuid4().hex[:12]
    net, api, ai = (f"voice-bench-{label}-{kind}" for kind in ("net","erp","ai"))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        tmp = Path(temp)
        source = (args.source or ROOT) / "apps/ai/app"
        if args.revision:
            archive = tmp / "app.tar"
            with archive.open("wb") as out:
                subprocess.run(["git","-c",f"safe.directory={ROOT.as_posix()}","-C",str(ROOT),"archive",
                                args.revision,"apps/ai/app"],stdout=out,check=True)
            with tarfile.open(archive) as bundle:
                bundle.extractall(tmp, filter="data")
            source = tmp / "apps/ai/app"
        fixtures = tmp / "fixtures"
        fixtures.mkdir()
        for name in (("ambiguous","complaint") if args.diagnostics else ("identity","available","replacement","confirm")):
            trim(BENCH.parent/"fixtures/voice"/(name+".wav"), fixtures/(name+".wav"))
        player = ROOT/"apps/web/src/features/assistant/audio-player.ts"
        compiled = docker("run","--rm","--network","none","-v",host(player)+":/tmp/player.ts:ro",
            "voice-erp-kit/web:dev","sh","-c",
            'set -- /app/node_modules/.pnpm/esbuild@*/node_modules/esbuild/bin/esbuild; "$1" /tmp/player.ts --format=esm')
        if "SegmentPlayer" not in compiled:
            raise RuntimeError("Failed to compile the original playback component.")
        (fixtures/"player.js").write_text(compiled,encoding="utf-8")
        proc = None
        rows = []
        docker("network","create",net)
        try:
            shared = ["--network",net,"-v",host(BENCH)+":/bench:ro"]
            docker("run","-d","--name",api,*shared,"--network-alias","erp","-e","DB_PATH=/tmp/voice-benchmark.db",
                   "-e","DATA_DIR=/tmp/fixture","-e",f"VOICE_BENCH_DIAGNOSTICS={int(args.diagnostics)}","-e","PYTHONPATH=/app/apps/backend",
                   "-v",host(ROOT/"apps/backend/app")+":/app/apps/backend/app:ro",
                   "voice-erp-kit/backend:dev","python","/bench/erp_fixture.py")
            model_override = ["-e", "VOICE_LLM_MODEL=" + args.voice_model] if args.voice_model else []
            docker("run","-d","--name",ai,*shared,"--env-file",host(args.env_file),*model_override,
                   "-e","ERP_API_URL=http://erp:4000","-e","VOICE_BENCH_ISOLATED=1",
                   "-e","PYTHONPATH=/bench:/app/apps/ai","-e","DATA_DIR=/tmp/fixture",
                   "-v",host(source)+":/app/apps/ai/app:ro","-v",host(fixtures)+":/fixtures:ro",
                   "-p","127.0.0.1::4100","voice-erp-kit/ai:dev","uvicorn","bench_app:app",
                   "--host","0.0.0.0","--port","4100","--no-access-log")
            binding = docker("port",ai,"4100/tcp")
            origin = "http://"+binding.splitlines()[0]
            def results():
                with urllib.request.urlopen(origin+"/bench/results",timeout=5) as response:
                    return json.load(response)
            for _ in range(80):
                try:
                    results()
                    break
                except OSError:
                    time.sleep(.5)
            else:
                for name in (api,ai):
                    state = docker("inspect","--format","{{.State.Status}}",name)
                    print(name, state, flush=True)
                raise RuntimeError("Benchmark service failed readiness.")
            proc = subprocess.Popen([str(chrome),"--headless=new","--mute-audio","--no-first-run",
                "--autoplay-policy=no-user-gesture-required","--disable-background-timer-throttling",
                "--disable-renderer-backgrounding",f"--user-data-dir={tmp/'chrome'}",
                origin+f"/bench?n={args.rounds}&groups={args.groups}&diagnostics={int(args.diagnostics)}"], stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            last = time.monotonic()
            while time.monotonic()-last < 95:
                values = results()
                if len(values)>len(rows):
                    rows=values
                    last=time.monotonic()
                    args.output.parent.mkdir(parents=True,exist_ok=True)
                    args.output.write_text(json.dumps(rows,indent=2,ensure_ascii=False),encoding="utf-8")
                    print(args.output.stem,len(rows),rows[-1].get("scenario","end"),rows[-1].get("played"),rows[-1].get("problem"),flush=True)
                if rows and ("finished" in rows[-1] or "fatal" in rows[-1]):
                    break
                time.sleep(1)
            if not rows or not rows[-1].get("finished"):
                raise RuntimeError("Replay stopped before all scenarios completed.")
        finally:
            if proc and proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=15)
            docker("rm","-f",ai,api,check=False)
            docker("network","rm",net,check=False)
    return rows[:-1]


def provider_pairs(args):
    if not args.env_file.is_file():
        raise ValueError("Provide --env-file for the configured providers.")
    with tempfile.TemporaryDirectory() as temp:
        output = docker("run", "--rm", "--env-file", host(args.env_file),
                    "-v", host(temp)+":/output",
                    "-v", host(ROOT/"apps/ai/app")+":/app/apps/ai/app:ro",
                    "-v", host(BENCH)+":/bench:ro",
                    "-v", host(BENCH.parent/"fixtures/voice")+":/fixtures:ro",
                    "-e", "PYTHONPATH=/app/apps/ai", "voice-erp-kit/ai:dev", "python", "/bench/provider_pairs.py")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(temp)/"lea.mp3", args.output.with_suffix(".mp3"))
    rows = [json.loads(line) for line in output.splitlines() if line.startswith("{")]
    if len(rows) != 10:
        raise RuntimeError("Incomplete provider-pair benchmark")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(rows,indent=2),encoding="utf-8")
    print(f"Saved {len(rows)} paired provider measurements to {args.output}")


def prompt_pairs(args):
    src = subprocess.check_output(["git","-c",f"safe.directory={ROOT.as_posix()}","-C",str(ROOT),"show",
                                   args.prompt_pairs+":apps/ai/app/agent/prompts.py"]).decode("utf-8")
    rules = next(ast.literal_eval(node.value) for node in ast.parse(src).body
                 if isinstance(node,ast.Assign) and getattr(node.targets[0],"id",None)=="VOICE_RULES")
    with tempfile.TemporaryDirectory() as temp:
        (Path(temp)/"old-rules.txt").write_text(rules,encoding="utf-8")
        output=docker("run","--rm","--env-file",host(args.env_file),"-e","PYTHONPATH=/app/apps/ai","-e","DATA_DIR=/data",
                      "-v",host(ROOT/"data/context")+":/data/context:ro","-v",host(BENCH)+":/bench:ro",
                      "-v",host(ROOT/"apps/ai/app")+":/app/apps/ai/app:ro","-v",host(temp)+":/probe:ro",
                      "voice-erp-kit/ai:dev","python","/bench/prompt_pairs.py")
    rows=[json.loads(line) for line in output.splitlines() if line.startswith("{")]
    if len(rows)!=10:
        raise RuntimeError("Incomplete prompt comparison")
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(rows,indent=2),encoding="utf-8")
    print(f"Saved {len(rows)} paired prompt measurements to {args.output}")


def check(rows, threshold):
    expected = {"identity", "available", "replacement", "confirm"}
    failures = []
    if {r.get("scenario") for r in rows} not in (expected, {"ambiguous", "complaint"}):
        failures.append("missing scenario")
    sessions = {r.get("session") for r in rows}
    if None in sessions or len(sessions) != len(rows):
        failures.append("session isolation")
    for scenario,load in sorted({(r["scenario"],r["load"]) for r in rows}):
        group=[r for r in rows if r["scenario"]==scenario and r["load"]==load]
        times=sorted(r["played"] for r in group if r.get("played") is not None)
        p90=times[math.ceil(.9*len(times))-1] if times else None
        passed=sum(bool(r["valid"] and not r["errs"] and not r["problem"]) for r in group)
        useful = sorted(r["timings"]["usefulAudioMs"] for r in group if r["timings"].get("usefulAudioMs") is not None)
        useful90 = useful[math.ceil(.9*len(useful))-1] if useful else None
        print(f"{scenario} x{load}: {passed}/{len(group)} valid, p90 playback {p90} ms, useful audio {useful90} ms")
        if (passed != len(group) or len(times) != len(group) or p90 >= threshold
                or useful90 is None or len(useful) != len(group) or useful90 >= threshold):
            failures.append(scenario)
    return failures


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file",type=Path,default=ROOT/".env")
    parser.add_argument("--revision")
    parser.add_argument("--diagnostics",action="store_true",help="Replay unclear speech and a complaint and check the persisted human handoff.")
    parser.add_argument("--voice-model", help="Override the voice model in this disposable test process only.")
    parser.add_argument("--source",type=Path)
    parser.add_argument("--rounds",type=int,default=10)
    parser.add_argument("--groups",type=int,default=2)
    parser.add_argument("--chrome")
    parser.add_argument("--output",type=Path,default=Path("voice-benchmark.json"))
    parser.add_argument("--check-results",type=Path,help="Check a saved complete run offline.")
    parser.add_argument("--max-p90-ms",type=int,default=1500)
    parser.add_argument("--shared-host",action="store_true",help="Supplementary comparison only: permit other benchmark builds on this host.")
    parser.add_argument("--measure-only",action="store_true")
    parser.add_argument("--prompt-pairs",metavar="REVISION",help="Compare the previous voice rules with the current rules on the same company context.")
    parser.add_argument("--pairs-only",action="store_true", help="Alternate old/new STT and TTS settings ten times.")
    args=parser.parse_args()
    if min(args.rounds,args.groups)<0 or args.rounds+args.groups==0 or (args.revision and args.source):
        parser.error("Choose a revision or source tree, and at least one replay.")
    if args.check_results:
        saved = json.loads(args.check_results.read_text("utf-8"))
        if not saved or not saved[-1].get("finished"):
            parser.error("An incomplete run cannot pass the guard.")
        raise SystemExit(1 if check(saved[:-1],args.max_p90_ms) else 0)
    with (nullcontext() if args.shared_host else exclusive_machine()):
        if args.prompt_pairs:
            prompt_pairs(args)
            raise SystemExit(0)
        if args.pairs_only:
            provider_pairs(args)
            raise SystemExit(0)
        rows=measure(args)
    failures = check(rows, args.max_p90_ms)
    raise SystemExit(0 if args.measure_only or not failures else 1)
