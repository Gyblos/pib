#!/usr/bin/env python3
"""What bench.py does not measure: many agents at once, how fast the screen answers, long
sessions and what is written to disk. The model is the same local mock, so it is free.

    python3 bench/swarm.py --agent pi=/path/to/pi --agent pib=./bin/pib [--only swarm,keys,long] [--sizes 1,8,64]

`pib-threads` is one pib session that starts N threads; `pi` and `pib` are N separate processes,
since pi has no threads. Every agent does the same: two tool calls and an answer that takes a second."""
import argparse
import json
import os
import platform
import pty
import random
import select
import signal
import statistics
import subprocess
import sys
import threading
import time

import proc
from bench import HERE, Bench, process_table, scn

THREADS = "pib-threads"


def work(name):
    """The script of one agent. The name keeps the scripts apart in the mock's records."""
    return scn({"tool": "read", "args": {"path": "small.txt"}}, {"tool": "bash", "args": {"command": f"echo {name}"}},
               {"n": 100}, delay=10)


class Sampler:
    """Memory of a group of process trees while it lives: the resident memory of each process added
    up, which counts what they share once for each, and on macOS the footprint, which leaves that out."""

    def __init__(self, roots):
        self.roots, self.done = roots, threading.Event()
        self.rss = self.footprint = self.processes = 0
        self.thread = threading.Thread(target=self.watch, daemon=True)
        self.thread.start()

    def watch(self):
        while not self.done.is_set():
            table, children = process_table(), {}
            for pid, (parent, _, _) in table.items():
                children.setdefault(parent, []).append(pid)
            tree = [pid for pid in self.roots if pid in table]
            for pid in tree:  # grows as it goes
                tree += children.get(pid, [])
            self.rss = max(self.rss, sum(table[pid][1] for pid in tree) / 1000)
            self.footprint = max(self.footprint, sum((proc.usage(pid) or {"footprint_mb": 0})["footprint_mb"] for pid in tree))
            self.processes = max(self.processes, len(tree))
            self.done.wait(0.05)

    def stop(self):
        self.done.set()
        self.thread.join()
        return {"peak_rss_mb": self.rss, "footprint_mb": self.footprint, "processes": self.processes}


def median_of(rows):
    keys = [k for k in rows[0] if all(k in r for r in rows)]
    return {k: round(statistics.median(r[k] for r in rows), 2) for k in keys} | {"runs": len(rows)}


def start(cmd, bench, out=subprocess.DEVNULL):
    return subprocess.Popen(cmd, env=bench.env, cwd=bench.cwd, stdin=subprocess.DEVNULL, stdout=out,
                            stderr=subprocess.DEVNULL, start_new_session=True)


def separate(bench, size):
    bench.mock.reset()
    began = time.perf_counter()
    procs = [start(bench.base("-p", "--no-session", work(f"a{i}")), bench) for i in range(size)]
    sampler = Sampler([p.pid for p in procs])
    used = [proc.finish(p) for p in procs]
    wall = (time.perf_counter() - began) * 1000
    row = sampler.stop()
    assert all(p.returncode == 0 for p in procs), [p.returncode for p in procs]
    assert len(bench.mock.requests()) == 3 * size
    return row | {"wall_ms": wall, "cpu_ms": sum(u["tree_cpu_ms"] for u in used)}


def together(bench, size):
    bench.mock.reset()
    spawn = [{"tool": "thread_spawn", "args": {"task": work(f"a{i}"), "name": f"a{i}"}} for i in range(size)]
    script = scn({"parallel": spawn}, {"tool": "thread_wait", "args": {}}, {"text": "all done"})
    began = time.perf_counter()
    hub = start(bench.base("-p", "--no-session", "--threads", "--max-threads", str(size), script), bench)
    sampler = Sampler([hub.pid])
    used = proc.finish(hub)
    wall = (time.perf_counter() - began) * 1000
    row = sampler.stop()
    assert hub.returncode == 0, hub.returncode
    requests = bench.mock.requests()
    assert len(requests) == 3 * size + 3, len(requests)
    with open(bench.ends) as f:
        ends = [json.loads(line) for line in f]
    last = max(e["t"] for e in ends if '"read"' in e["key"] and e["k"] == 2)
    row |= {"wall_ms": wall, "cpu_ms": used["tree_cpu_ms"], "report_ms": requests[-1]["t"] - last}
    if "cpu_ms" in used:
        row |= {"hub_cpu_ms": used["cpu_ms"], "hub_wakeups": used["wakeups"]}
    return row


def swarm(benches, sizes, runs, rng, results):
    for size in sizes:
        plans = {b.name: (separate, b) for b in benches}
        for b in benches:
            if "--threads" in b.help:
                plans[THREADS] = (together, b)
        rows = {name: [] for name in plans}
        for _ in range(runs):
            for name in rng.sample(list(plans), len(plans)):
                fn, b = plans[name]
                if os.path.exists(b.ends):
                    os.remove(b.ends)
                try:
                    rows[name].append(fn(b, size))
                except (AssertionError, OSError) as error:
                    print(f"swarm {size} {name}: {error!r}", flush=True)
        for name, got in rows.items():
            if got:
                results.setdefault("swarm", {}).setdefault(str(size), {})[name] = median_of(got)
                print(f"swarm {size:3} {name:12} {json.dumps(median_of(got))}", flush=True)


class Screen:
    """The interactive program in a terminal."""

    def __init__(self, bench, *flags):
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.chdir(bench.cwd)
            os.execve(bench.binary, bench.base("--no-session", *flags), bench.env)
        self.read(4)

    def read(self, seconds, until=None):
        """Reads for that long, or until the text appears. Returns what came."""
        end, seen = time.perf_counter() + seconds, b""
        while (left := end - time.perf_counter()) > 0:
            if select.select([self.fd], [], [], left)[0]:
                seen += os.read(self.fd, 65536)
                if until and until in seen:
                    return seen
        assert until is None, (until, seen[-600:])
        return seen

    def send(self, data):
        os.write(self.fd, data)

    def keys(self, count=40):
        """Milliseconds from each key to the moment the screen shows it."""
        times = []
        for i in range(count):
            key = b"QZXJKV"[i % 6:i % 6 + 1]
            began = time.perf_counter()
            self.send(key)
            self.read(5, key)
            times.append((time.perf_counter() - began) * 1000)
            self.read(0.03)
        self.send(b"\x7f" * count)
        self.read(0.3)
        return times

    def ask(self, text):
        self.send(b"\x1b[200~" + text.encode() + b"\x1b[201~")
        self.read(0.5)
        began = time.perf_counter()
        self.send(b"\r")
        return began

    def close(self):
        for sig, wait in ((signal.SIGTERM, 0.5), (signal.SIGKILL, 0)):
            try:
                os.killpg(self.pid, sig)
                self.read(wait)
            except OSError:
                pass
        os.close(self.fd)
        os.waitpid(self.pid, 0)


def spread(times):
    ordered = sorted(times)
    return {"median_ms": round(statistics.median(ordered), 2), "p95_ms": round(ordered[int(len(ordered) * 0.95) - 1], 2),
            "worst_ms": round(ordered[-1], 2)}


def keys(benches, runs, rng, results):
    """How long the screen takes to show a key and an answer, alone and with work going on."""
    found = {}
    for _ in range(runs):
        for b in rng.sample(benches, len(benches)):
            mine = found.setdefault(b.name, {})
            s = Screen(b)
            try:
                mine.setdefault("key, idle", []).extend(s.keys())
                began = s.ask(scn({"text": "ANSWERED-1"}).replace("ANSWERED-1", "ANSWER\\u0045D-1"))
                s.read(10, b"ANSWERED-1")
                mine.setdefault("enter to answer", []).append((time.perf_counter() - began) * 1000)
                s.read(0.5)
                s.ask(scn({"n": 2500}, delay=4))
                s.read(1)
                mine.setdefault("key, during an answer", []).extend(s.keys())
            finally:
                s.close()
            if "--threads" not in b.help:
                continue
            for size in (8, 32):
                s = Screen(b, "--max-threads", str(size))
                try:
                    spawn = [{"tool": "thread_spawn", "args": {"task": scn({"n": 1500, "i": i}, delay=8), "name": f"a{i}"}} for i in range(size)]
                    s.ask(scn({"parallel": spawn}, {"text": "started"}))
                    s.read(3)
                    mine.setdefault(f"key, {size} threads at work", []).extend(s.keys())
                finally:
                    s.close()
    results["keys"] = {name: {what: spread(times) for what, times in kinds.items()} for name, kinds in found.items()}
    for name, kinds in results["keys"].items():
        for what, row in kinds.items():
            print(f"keys  {name:12} {what:26} {json.dumps(row)}", flush=True)


def long(benches, runs, rng, results, calls=1000):
    """One session of 1,000 tool calls: does it slow down or grow? What does it leave on disk?"""
    rows = {b.name: [] for b in benches}
    for _ in range(runs):
        for b in rng.sample(benches, len(benches)):
            b.mock.reset()
            folder = os.path.join(b.root, f"long-{len(rows[b.name])}")
            began = time.perf_counter()
            p = start(b.base("-p", "--session-dir", folder, scn(*[{"tool": "bash", "args": {"command": "echo ok"}}] * calls)), b)
            sampler = Sampler([p.pid])
            used = proc.finish(p)
            row = sampler.stop() | {"wall_ms": (time.perf_counter() - began) * 1000}
            assert p.returncode == 0, p.returncode
            seen = [r["t"] for r in b.mock.requests()]
            assert len(seen) == calls + 1
            files = [os.path.join(d, f) for d, _, names in os.walk(folder) for f in names]
            row |= {"first_100_ms_per_call": (seen[100] - seen[0]) / 100, "last_100_ms_per_call": (seen[-1] - seen[-101]) / 100,
                    "session_kb": sum(os.path.getsize(f) for f in files) / 1000,
                    "sent_mb": sum(r["bytes"] for r in b.mock.requests()) / 1e6}
            rows[b.name].append(row | {k: used[k] for k in ("tree_cpu_ms", "instructions_m", "peak_footprint_mb", "written_kb") if k in used})
    results["long"] = {name: median_of(got) for name, got in rows.items()}
    for name, row in results["long"].items():
        print(f"long  {name:12} {json.dumps(row)}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", action="append", required=True, help="name=/path/to/binary")
    parser.add_argument("--only", default="swarm,keys,long")
    parser.add_argument("--sizes", default="1,4,8,16,32,64")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--out", default=os.path.join(HERE, "results", "swarm-latest.json"))
    args = parser.parse_args()
    benches = []
    for spec in args.agent:
        name, binary = spec.split("=", 1)
        b = Bench(name, os.path.abspath(os.path.expanduser(binary)))
        b.ends = os.path.join(b.root, "ends.jsonl")
        b.mock.restart("--ends", b.ends)
        benches.append(b)
    results = {"machine": f"{platform.system()} {platform.machine()}, {os.cpu_count()} CPUs",
               "date": time.strftime("%Y-%m-%d %H:%M"), "load_at_start": [round(x, 1) for x in os.getloadavg()]}
    rng = random.Random(7)
    try:
        for part in args.only.split(","):
            if part == "swarm":
                swarm(benches, [int(n) for n in args.sizes.split(",")], args.runs, rng, results)
            elif part == "keys":
                keys(benches, args.runs, rng, results)
            elif part == "long":
                long(benches, args.runs, rng, results)
            else:
                sys.exit(f"unknown part: {part}")
            results["load_at_end"] = [round(x, 1) for x in os.getloadavg()]
            with open(args.out, "w") as f:
                json.dump(results, f, indent=1)
    finally:
        for b in benches:
            b.close()


if __name__ == "__main__":
    main()
