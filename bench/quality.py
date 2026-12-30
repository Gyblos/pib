#!/usr/bin/env python3
"""Does pib solve programming tasks as well as pi, with the same model? And at what time and cost?

    set -a; . ./.env; set +a          # ANTHROPIC_API_KEY
    python3 bench/quality.py --max-cost 5 [--model claude-haiku-5-5] [--repeat 5] [--only a,b]
    python3 bench/quality.py --report bench/results/quality-....json      print a saved result again
    python3 bench/quality.py --selftest                                   check the tasks, free

Every run is a new Docker container with the starting files of one task: ours (bench/task_set.py) or a
public exercise (bench/exercises.py). The agent works alone with its own default prompt and tools; then the hidden check says whether the job is done.
Each repetition of a task runs all the agents one after another in random order, so they share the same
moment of the API.

Requests go through bench/gateway.mjs, which measures them, keeps the key out of the containers and
stops at --max-cost. The agents believe they talk to api.anthropic.com, because both send different
requests to other addresses.
"""

import argparse
import concurrent.futures
import io
import json
import math
import os
import platform
import random
import secrets
import statistics
import subprocess
import sys
import tarfile
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
IMAGE = "pib-bench"
MARGIN = 0.10  # "as good as" means the success rate differs by less than this, decided before measuring
sys.path.insert(0, HERE)
from exercises import load_all  # noqa: E402
from stats import bootstrap, ratio_text, success_interval  # noqa: E402
from task_set import TASKS  # noqa: E402

# Runs inside the container: times the agent there and reports what it used.
WRAPPER = """
import json, resource, subprocess, sys, time
start = time.perf_counter()
with open("/tmp/out", "wb") as out, open("/tmp/err", "wb") as err:
    p = subprocess.Popen(sys.argv[2:], stdin=subprocess.DEVNULL, stdout=out, stderr=err)
    try:
        code = p.wait(float(sys.argv[1]))
    except subprocess.TimeoutExpired:
        p.kill(); p.wait(); code = "timeout"
wall = time.perf_counter() - start
use = resource.getrusage(resource.RUSAGE_CHILDREN)
tail = lambda name: open(name, errors="replace").read()[-1500:]
print(json.dumps({"code": code, "wall_s": wall, "cpu_s": use.ru_utime + use.ru_stime, "stdout": tail("/tmp/out"), "stderr": tail("/tmp/err")}))
"""


def docker(*args, timeout=120, check=True, text=True, **kwargs):
    p = subprocess.run(["docker", *args], capture_output=True, text=text, timeout=timeout, **kwargs)
    if check and p.returncode != 0:
        raise RuntimeError(f"docker {args[0]}: {p.stderr[-1500:]}")
    return p


def put(box, folder, files):
    """Writes name -> bytes into the container, owned by its user."""
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w") as tar:
        for name, content in files.items():
            info = tarfile.TarInfo(name)
            info.size, info.uid, info.gid, info.mode = len(content), 1000, 1000, 0o644
            tar.addfile(info, io.BytesIO(content))
    docker("cp", "-", f"{box}:{folder}", input=data.getvalue(), text=False)


def own_files():
    with open(os.path.join(HERE, "task_set.py"), "rb") as f:
        return {"task_set.py": f.read()}


def prepare(box, name, exercises):
    """Leaves the starting files in /work, and returns what the user asks for."""
    if name in exercises:
        put(box, "/work", exercises[name].given)
        return exercises[name].prompts
    put(box, "/tmp", own_files())
    docker("exec", box, "sh", "-c", "python3 /tmp/task_set.py setup \"$0\" /work && rm /tmp/task_set.py", name)
    return TASKS[name].prompts


def verify(box, name, exercises):
    """None if the job in /work is done, else the reason."""
    if name in exercises:
        # Over a copy, without the tests the agent may have written: only the official ones count.
        docker("exec", box, "sh", "-c", "rm -rf /tmp/check && cp -r /work /tmp/check && rm -f /tmp/check/*_test.go /tmp/check/*_test.py")
        put(box, "/tmp/check", exercises[name].tests)
        p = docker("exec", "-w", "/tmp/check", box, "timeout", "120", "sh", "-c", exercises[name].check, timeout=180, check=False)
    else:
        put(box, "/tmp", own_files())
        p = docker("exec", box, "python3", "/tmp/task_set.py", "check", name, "/work", timeout=300, check=False)
    return None if p.returncode == 0 else (p.stdout + p.stderr).strip()[-1500:] or f"exit {p.returncode}"


def selftest(exercises):
    """Every check must reject the starting files and accept the reference solution."""
    own = subprocess.run(["docker", "run", "--rm", "-v", f"{HERE}/task_set.py:/tmp/task_set.py:ro", IMAGE,
                          "python3", "/tmp/task_set.py", "selftest"]).returncode == 0

    def one(name):
        box = f"pib-bench-selftest-{secrets.token_hex(4)}"
        docker("run", "-d", "--init", "--name", box, "--memory", "3g", IMAGE, "sleep", "infinity")
        try:
            prepare(box, name, exercises)
            untouched = verify(box, name, exercises)
            put(box, "/work", exercises[name].solution)
            return name, untouched, verify(box, name, exercises)
        except (RuntimeError, subprocess.TimeoutExpired) as error:
            return name, None, str(error)
        finally:
            docker("rm", "-f", box, check=False)

    bad = 0
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for name, untouched, solved in pool.map(one, exercises):
            if not untouched or solved:
                bad += 1
                print(f"FAIL {name}\n  untouched: {untouched}\n  solved: {solved}", flush=True)
            else:
                print(f"ok   {name}", flush=True)
    print(f"{len(exercises) - bad}/{len(exercises)} exercises reject the empty solution and accept the official one")
    return own and not bad


def build_image():
    with open(os.path.join(ROOT, "package.blood")) as f:
        version = f.read().split('toolchain: "')[1].split('"')[0]
    print("building the image (slow only the first time)", flush=True)
    p = subprocess.run(["docker", "build", "-q", "-t", IMAGE, "-f", os.path.join(HERE, "Dockerfile"),
                        "--build-arg", f"BLOOD_VERSION={version}", ROOT], capture_output=True, text=True)
    if p.returncode != 0:
        sys.exit(p.stderr[-3000:])


class Gateway:
    def __init__(self, folder, upstream, max_cost):
        self.token = secrets.token_hex(12)
        self.log = os.path.join(folder, "requests.jsonl")
        self.cert, key = os.path.join(folder, "cert.pem"), os.path.join(folder, "key.pem")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=api.anthropic.com",
                        "-addext", "subjectAltName=DNS:api.anthropic.com", "-keyout", key, "-out", self.cert], check=True, capture_output=True)
        os.chmod(self.cert, 0o644)
        # Docker Desktop reaches the loopback of this machine; on Linux containers see the bridge address.
        bind = "127.0.0.1" if platform.system() == "Darwin" else docker(
            "network", "inspect", "bridge", "-f", "{{(index .IPAM.Config 0).Gateway}}").stdout.strip()
        self.proc = subprocess.Popen(
            ["node", os.path.join(HERE, "gateway.mjs"), "--cert", self.cert, "--key", key, "--token", self.token, "--log", self.log,
             "--max-cost", str(max_cost), "--port", "0", "--bind", bind, "--upstream", upstream], stdout=subprocess.PIPE, text=True)
        line = self.proc.stdout.readline()
        if not line:
            sys.exit("the gateway did not start")
        self.port = int(line.split()[1])

    def requests(self, run=None):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            rows = [json.loads(line) for line in f if line.endswith("\n")]
        return [r for r in rows if run is None or r["run"] == run]

    def close(self):
        self.proc.kill()
        self.proc.wait()


def busy_seconds(requests):
    """Seconds with at least one request in the air: the time spent waiting for the model."""
    total, end = 0.0, -math.inf
    for r in sorted(requests, key=lambda r: r["start_ms"]):
        total += max(0.0, r["end_ms"] - max(end, r["start_ms"]))
        end = max(end, r["end_ms"])
    return total / 1000


def one_run(gateway, agent, command, name, repeat, args, artifacts, exercises):
    run = f"{name.replace('/', '.')}-{repeat}-{agent}"
    box = f"pib-bench-{gateway.token[:6]}-{run}"
    docker("run", "-d", "--init", "--name", box, "--memory", "3g", "--add-host", "api.anthropic.com:host-gateway",
           "-e", f"ANTHROPIC_API_KEY={gateway.token}.{run}", "-e", "PI_OFFLINE=1", "-e", "CURL_CA_BUNDLE=/tmp/cert.pem",
           "-e", "NODE_EXTRA_CA_CERTS=/tmp/cert.pem", "-e", "PYTHONDONTWRITEBYTECODE=1", IMAGE, "sleep", "infinity")
    try:
        models = json.dumps({"providers": {"anthropic": {"baseUrl": f"https://api.anthropic.com:{gateway.port}"}}})
        docker("cp", gateway.cert, f"{box}:/tmp/cert.pem")
        docker("exec", box, "sh", "-c", "mkdir -p ~/.pi/agent ~/.pib/agent && printf %s \"$0\" | tee ~/.pi/agent/models.json "
               "> ~/.pib/agent/models.json", models)
        prompts = prepare(box, name, exercises)
        cmd = [*command, "-p", "--approve", "--model", f"anthropic/{args.model}", "--thinking", args.thinking, *prompts]
        env = ["-e", "PIB_AGENT_DIR=/home/node/.pib/agent", "-e", "PI_CODING_AGENT_DIR=/home/node/.pi/agent"]
        result = json.loads(docker("exec", *env, box, "python3", "-c", WRAPPER, str(args.timeout), *cmd, timeout=args.timeout + 60).stdout)
        # An agent that has to be stopped has not finished, whatever it left.
        reason = "ran out of time" if result["code"] == "timeout" else verify(box, name, exercises)
        requests = gateway.requests(run)
        refused = [r for r in requests if r.get("refused")]
        broken = [r for r in requests if r["status"] != 200 and not r.get("refused")]
        served = [r for r in requests if r["status"] == 200]
        waiting = busy_seconds(requests)
        row = {
            "task": name, "repeat": repeat, "agent": agent, "passed": reason is None,
            "reason": reason and reason[-400:], "code": result["code"], "wall_s": round(result["wall_s"], 3),
            "model_s": round(waiting, 3), "own_s": round(result["wall_s"] - waiting, 3), "cpu_s": round(result["cpu_s"], 3),
            "requests": len(served), "malformed_calls": sum(r.get("malformed", 0) for r in served), "failed_requests": len(broken), "cost": round(sum(r.get("cost", 0) for r in requests), 6),
            "output_tokens": sum(r["usage"]["output"] for r in served),
            "input_tokens": sum(sum(r["usage"][k] for k in ("input", "read", "write5m", "write1h")) for r in served),
            "cached_tokens": sum(r["usage"]["read"] for r in served),
            "efforts": sorted({str(r["effort"]) for r in served}), "models": sorted({r["model"] for r in served}),
        }
        # A run the limit or the API cut short says nothing about the agent.
        row["invalid"] = "budget" if refused else "api" if broken and not row["passed"] else "no requests" if not requests else None
        if not row["passed"]:
            folder = os.path.join(artifacts, run)
            os.makedirs(folder, exist_ok=True)
            with open(os.path.join(folder, "output.txt"), "w") as f:
                f.write(f"{reason}\n--- stdout\n{result['stdout']}\n--- stderr\n{result['stderr']}\n")
            docker("cp", f"{box}:/work", os.path.join(folder, "work"), check=False)
            docker("cp", f"{box}:/home/node/.{'pi' if command[0] == 'pi' else 'pib'}/agent/sessions", os.path.join(folder, "sessions"), check=False)
        return row
    finally:
        docker("rm", "-f", box, check=False)


def compare(rows, base, other):
    """Everything about `other` against `base`, over the repetitions where both runs are valid."""
    runs = {}
    for r in rows:
        if not r["invalid"]:
            runs.setdefault((r["task"], r["repeat"]), {})[r["agent"]] = r
    by_task = {}
    for (name, _), pair in sorted(runs.items()):
        if base in pair and other in pair:
            by_task.setdefault(name, []).append((pair[base], pair[other]))
    if not by_task:
        return None

    def ratio(key):
        def value(groups):
            return math.exp(statistics.mean(statistics.mean(math.log(max(a[key], 1e-6) / max(b[key], 1e-6)) for a, b in g) for g in groups))
        return value

    groups = list(by_task.values())
    out = {"pairs": sum(map(len, groups)), "tasks": len(groups),
           "success_difference": success_interval([[(a["passed"], b["passed"]) for a, b in g] for g in groups]),
           "ratios": {k: bootstrap(groups, ratio(k)) for k in ("wall_s", "model_s", "own_s", "cpu_s", "cost", "requests", "output_tokens")}}
    _, low, high = out["success_difference"]
    out["verdict"] = ("better" if low > 0 else "worse" if high < 0 else
                      "as good" if low > -MARGIN and high < MARGIN else "not worse" if low > -MARGIN else "not settled")
    return out


def report(data):
    rows, agents = data["runs"], data["agents"]
    valid = [r for r in rows if not r["invalid"]]
    print(f"\n{data['model']}, thinking {data['thinking']}, {data['date']}: {len(valid)} valid runs, {len(rows) - len(valid)} discarded, "
          f"${data['spent']:.4f} spent")
    print(f"\n{'task':18}" + "".join(f"{a:>12}" for a in agents))
    solved_by_all = 0
    for name in dict.fromkeys(r["task"] for r in rows):
        cells = []
        if all(r["passed"] for r in valid if r["task"] == name):
            solved_by_all += 1
            continue
        for a in agents:
            mine = [r["passed"] for r in valid if r["task"] == name and r["agent"] == a]
            cells.append(f"{sum(mine)}/{len(mine)}")
        print(f"{name:18}" + "".join(f"{c:>12}" for c in cells))
    print(f"({solved_by_all} more tasks were solved every time by all)")
    groups = {"our tasks": lambda t: "/" not in t, "Python exercises": lambda t: t.startswith("python/"), "Go exercises": lambda t: t.startswith("go/")}
    lines = [(f"  {g}", lambda m, mine=mine: "{}/{}".format(sum(r["passed"] for r in m if mine(r["task"])), sum(mine(r["task"]) for r in m)))
             for g, mine in groups.items() if any(mine(r["task"]) for r in valid)]
    lines = [("solved", lambda m: f"{sum(r['passed'] for r in m)}/{len(m)}"), *lines]
    for key, label, form in (("wall_s", "median time", "{:.1f} s"), ("model_s", "  waiting for the model", "{:.1f} s"),
                             ("own_s", "  agent and its tools", "{:.2f} s"), ("cpu_s", "median CPU", "{:.2f} s"),
                             ("requests", "median requests", "{:.0f}"), ("output_tokens", "median output tokens", "{:.0f}"),
                             ("malformed_calls", "malformed tool calls", "{:.0f}"), ("cost", "mean cost", "${:.5f}")):
        middle = {"cost": statistics.mean, "malformed_calls": sum}.get(key, statistics.median)
        lines.append((label, lambda m, key=key, form=form, middle=middle: form.format(middle(r[key] for r in m))))
    print()
    for label, value in lines:
        print(f"{label:24}" + "".join(f"{value(m) if m else '-':>12}" for m in ([r for r in valid if r["agent"] == a] for a in agents)))
    for other in agents[1:]:
        c = compare(rows, agents[0], other)
        if not c:
            print(f"\nno complete pairs to compare {agents[0]} and {other}")
            continue
        mid, low, high = (100 * v for v in c["success_difference"])
        efforts = {a: sorted({e for r in valid if r["agent"] == a for e in r["efforts"]}) for a in (agents[0], other)}
        if efforts[agents[0]] != efforts[other]:
            print(f"\nNOT COMPARABLE: the agents asked for different effort: {efforts}")
        print(f"\n{other} against {agents[0]}, {c['pairs']} pairs over {c['tasks']} tasks (95% intervals)")
        print(f"  success rate   {mid:+.1f} points ({low:+.1f} to {high:+.1f}): {c['verdict'].upper()}, with a margin of {MARGIN * 100:.0f} points")
        for key, label in (("wall_s", "total time"), ("own_s", "agent and its tools"), ("model_s", "waiting for the model"), ("cost", "cost"),
                           ("output_tokens", "output tokens")):
            print(f"  {label:22} {ratio_text(c['ratios'][key], agents[0], other)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--max-cost", type=float, help="dollars this may spend, enforced by the gateway")
    parser.add_argument("--model", default="claude-haiku-5-5")
    parser.add_argument("--thinking", default="medium")
    parser.add_argument("--repeat", type=int, default=5, help="runs of every task with every agent")
    parser.add_argument("--only", default="", help="comma-separated tasks, or python and go for all the exercises in one language")
    parser.add_argument("--agent", action="append", help='name=command inside the container, e.g. "threads=pib --threads"')
    parser.add_argument("--workers", type=int, default=3, help="tasks at the same time")
    parser.add_argument("--timeout", type=float, default=300, help="seconds an agent has for a task")
    parser.add_argument("--upstream", default="https://api.anthropic.com", help="another API, for trying this without a model")
    parser.add_argument("--out", default="")
    parser.add_argument("--report", metavar="FILE")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.report:
        with open(args.report) as f:
            return report(json.load(f))
    if args.selftest:
        build_image()
        return sys.exit(0 if selftest(load_all()) else 1)
    if args.max_cost is None:
        parser.error("--max-cost is required: this calls a real model")
    if args.upstream.startswith("https://api.anthropic.com") and not os.environ.get("ANTHROPIC_API_KEY"):
        parser.error("ANTHROPIC_API_KEY is not set")
    agents = dict(a.split("=", 1) for a in args.agent or ["pi=pi", "pib=pib"])
    exercises = load_all()
    everything = [*TASKS, *exercises]
    names = [n for n in everything if any(n == o or n.startswith(o + "/") for o in args.only.split(","))] if args.only else everything
    unknown = [o for o in args.only.split(",") if o and not any(n == o or n.startswith(o + "/") for n in everything)]
    if unknown:
        parser.error(f"no such task: {', '.join(unknown)}")
    build_image()
    versions = {a: docker("run", "--rm", IMAGE, c.split()[0], "--version").stdout.strip() for a, c in agents.items()}
    folder = tempfile.mkdtemp(prefix="pib-quality-")
    out = args.out or os.path.join(HERE, "results", f"quality-{args.model}.json")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    data = {"model": args.model, "thinking": args.thinking, "date": time.strftime("%Y-%m-%d"), "agents": list(agents), "versions": versions,
            "commit": subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip(),
            "margin": MARGIN, "spent": 0.0, "runs": []}
    gateway = Gateway(folder, args.upstream, args.max_cost)
    lock, stop = threading.Lock(), threading.Event()

    def block(name, repeat):
        order = list(agents)
        random.Random(f"{name}{repeat}").shuffle(order)
        for agent in order:
            if stop.is_set():
                return
            try:
                row = one_run(gateway, agent, agents[agent].split(), name, repeat, args, os.path.join(folder, "failed"), exercises)
            except Exception as error:
                row = {"task": name, "repeat": repeat, "agent": agent, "passed": False, "invalid": "harness", "reason": str(error)[-400:]}
            with lock:
                data["runs"].append(row)
                data["spent"] = round(sum(r.get("cost", 0) for r in gateway.requests()), 6)
                with open(out, "w") as f:
                    json.dump(data, f, indent=1)
                state = f"INVALID ({row['invalid']})" if row["invalid"] else "solved" if row["passed"] else "not solved"
                print(f"{len(data['runs']):4} {name:16} {repeat} {agent:8} {state:12} {row.get('wall_s', 0):7.1f} s  "
                      f"${row.get('cost', 0):.5f}  total ${data['spent']:.4f}", flush=True)
            if row["invalid"] == "budget":
                stop.set()

    try:
        # All the tasks once before repeating any, so an interrupted benchmark is still balanced.
        with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
            for job in [pool.submit(block, n, r) for r in range(args.repeat) for n in names]:
                job.result()
    finally:
        gateway.close()
    if stop.is_set():
        print("stopped: the spending limit was reached")
    report(data)
    print(f"\nsaved to {out}; what the unsolved runs left is in {folder}/failed")


if __name__ == "__main__":
    main()
