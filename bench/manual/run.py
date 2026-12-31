#!/usr/bin/env python3
"""Has two builds of pib write the same programs in Blood, and judges them. PLAN.md says what for.

    ANTHROPIC_API_KEY=... python3 bench/manual/run.py without=/path/to/pib with=/path/to/pib --out /tmp/manual

It spends real money, up to --budget, and runs what the model writes with your permissions. On macOS or Linux."""
import argparse, json, os, pathlib, random, re, shutil, subprocess, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from tasks import TASKS, WARM
P = argparse.ArgumentParser(); P.add_argument("arms", nargs=2); P.add_argument("--reps", type=int, default=5); P.add_argument("--tasks"); P.add_argument("--budget", type=float, default=1.0)
P.add_argument("--jobs", type=int, default=5); P.add_argument("--out", required=True); P.add_argument("--model", default="claude-haiku-5-5"); P.add_argument("--each", default="0.03"); A = P.parse_args()
if A.tasks == "warm": TASKS["warm"] = WARM
ARMS = dict(a.split("=", 1) for a in A.arms); OUT = pathlib.Path(A.out); OUT.mkdir(parents=True, exist_ok=True)
KEY = os.environ.get("ANTHROPIC_API_KEY", "")
REAL = os.path.expanduser("~"); lock = threading.Lock(); spent = [0.0]
BASE = {"PATH": f"{REAL}/.blood/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin", "LANG": "en_US.UTF-8", "TERM": "xterm", "SHELL": "/bin/sh",
        **{k: os.environ[k] for k in ("BLOOD_CC", "SDKROOT") if k in os.environ}}
ASK = "Write this program in Blood, in this folder. {} It has to build here with `blood build app.main -o app`. Try it before you finish."

def judge(work, name):
    """How many hidden cases are right, of how many; and what went wrong first."""
    ref, _, cases = TASKS[name]
    with tempfile.TemporaryDirectory(prefix="judge-", dir="/tmp") as d:
        d = pathlib.Path(d); shutil.copytree(work, d / "w", ignore=shutil.ignore_patterns(".blood", "app"))
        env = dict(BASE, HOME=REAL)
        b = subprocess.run(["blood", "build", "app.main", "-o", str(d / "app")], cwd=d / "w", env=env, capture_output=True, text=True, timeout=120)
        if b.returncode: return 0, len(cases), "build: " + (b.stdout + b.stderr)[:200]
        good, why = 0, ""
        for i, (args, stdin, files) in enumerate(cases):
            c = d / f"c{i}"; c.mkdir()
            for p, t in files.items(): (c / p).parent.mkdir(parents=True, exist_ok=True); (c / p).write_text(t)
            want = ref(args, stdin, files)
            try: got = subprocess.run([str(d / "app"), *args], cwd=c, input=stdin.encode(), env=env, capture_output=True, timeout=10).stdout.decode(errors="replace")
            except subprocess.TimeoutExpired: got = "(too slow)"
            if got.rstrip("\n") == want.rstrip("\n"): good += 1
            elif not why: why = f"case {i}: wanted {want[:80]!r}, got {got[:80]!r}"
        return good, len(cases), why

def one(arm, name, rep):
    root = pathlib.Path(tempfile.mkdtemp(prefix="w-", dir="/tmp")); work = root / "app"; home = root / "home"; work.mkdir(); home.mkdir()
    os.symlink(f"{REAL}/.blood", home / ".blood"); (work / "package.blood").write_text('Package { name: "app", entry: "app.main", toolchain: "0.0.28" }\n')
    subprocess.run(["git", "init", "-q", str(work)], env=dict(BASE, HOME=str(home)))
    log = OUT / f"{name}-{rep}-{arm}.jsonl"; t = time.time(); timed = False
    env = dict(BASE, HOME=str(home), PI_CODING_AGENT_DIR=str(home / "cfg"), TMPDIR=str(root), ANTHROPIC_API_KEY=KEY)
    with open(log, "w") as f, open(str(log) + ".err", "w") as e:
        p = subprocess.Popen([ARMS[arm], "--mode", "json", "--no-threads", "--model", A.model, "--max-cost", A.each, ASK.format(TASKS[name][1])], cwd=work, env=env, stdin=subprocess.DEVNULL, stdout=f, stderr=e, start_new_session=True)
        try: code = p.wait(360)
        except subprocess.TimeoutExpired: timed = True; os.killpg(p.pid, 9); code = p.wait()
    r = dict(arm=arm, task=name, rep=rep, code=code, timed=timed, seconds=round(time.time() - t, 1), cost=0.0, turns=0, compiles=0, failed=0, guide=0, manual=0, note=False)
    calls = {}
    for l in open(log):
        try: d = json.loads(l)
        except ValueError: continue
        if d.get("type") == "message_end":
            m = d["message"]
            if m.get("role") == "user" and "pib-note" in json.dumps(m): r["note"] = True
            if m.get("role") == "assistant":
                r["turns"] += 1; r["cost"] += ((m.get("usage") or {}).get("cost") or {}).get("total", 0)
                if m.get("stopReason") == "error": r["error"] = str(m.get("errorMessage"))[:200]
                for b in m["content"]:
                    if b["type"] == "toolCall":
                        c = json.dumps(b["arguments"]); calls[b["id"]] = c; r["guide"] += len(re.findall(r"blood guide", c)); r["manual"] += len(re.findall(r"docs blood", c))
            if m.get("role") == "toolResult" and re.search(r"blood (build|check|test|run)", calls.get(m.get("toolCallId"), "")):
                r["compiles"] += 1; r["failed"] += bool(re.search(r"rejected|error:", json.dumps(m["content"])))
    r["cost"] = round(r["cost"], 5)
    try: r["good"], r["cases"], r["why"] = judge(work, name)
    except Exception as x: r["good"], r["cases"], r["why"] = 0, len(TASKS[name][2]), f"judge: {x}"[:200]
    r["solved"] = r["good"] == r["cases"]
    keep = OUT / f"{name}-{rep}-{arm}.src"; shutil.copytree(work, keep, ignore=shutil.ignore_patterns(".git", ".blood", "app"), dirs_exist_ok=True); shutil.rmtree(root, ignore_errors=True)
    with lock:
        spent[0] += r["cost"]; open(OUT / "results.jsonl", "a").write(json.dumps(r) + "\n")
        print(f"{name:7}{rep} {arm:8} {'SOLVED' if r['solved'] else '%d/%d' % (r['good'], r['cases']):7} ${r['cost']:.4f} {r['seconds']:5.0f}s turns {r['turns']:2} failed {r['failed']}/{r['compiles']} guide {r['guide']} manual {r['manual']} note {r['note']}  total ${spent[0]:.3f} {r.get('error', '')} {r['why'][:90]}", flush=True)

def pair(name, rep):
    if spent[0] + 2 * A.jobs / 2 * float(A.each) > A.budget: return print("stopped at the budget:", name, rep, flush=True)
    for arm in random.sample(list(ARMS), 2): one(arm, name, rep)
if __name__ == "__main__":
    todo = [(n, r) for r in range(A.reps) for n in (A.tasks.split(",") if A.tasks else TASKS)]
    with ThreadPoolExecutor(A.jobs) as x: list(x.map(lambda p: pair(*p), todo))
