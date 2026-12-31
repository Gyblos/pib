#!/usr/bin/env python3
"""Is the second build of pib heavier than the first? In about a minute, also on a busy machine.

    python3 bench/compare.py origin/main bin/pib        # a commit is built apart, in a temporary folder
    python3 bench/compare.py BEFORE AFTER [--rounds N] [--json FILE] [--strict]
    python3 bench/compare.py --selftest                 # does it see what is there, and nothing else?

Both do the same scripted work with the same mock model, taking turns in random order. Sizes and
what the model is sent are exact: any growth of the second counts, and 1% of the first. The rest comes with the 99% interval of the change, and a verdict:

    HEAVIER, lighter   the interval leaves out "no change", and the change is above the floor of that row
    same               the whole interval is within the floor
    unclear            neither: more rounds, or a quieter machine, would tell

The load of the machine hardly changes the instructions of a process or its memory, so those decide.
It does change times, a lot: they are here to be seen, and only count with --times. Linux does not
tell a program its instructions, so there only what is exact and the memory and wakeups of the
interface decide."""
import argparse
import copy
import json
import os
import platform
import pty
import random
import shutil
import signal
import statistics
import subprocess
import sys
import tempfile
import time

import proc
from bench import Bench, process_table, scn
from stats import bootstrap
from swarm import start

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MAC = platform.system() == "Darwin"
CALLS = 20
IDLE = 1.2
SCREEN = "the interface, idle"


def faster_half(values):
    """Other programs can only add to what a run takes, so the lower half of the runs says more."""
    return statistics.mean(sorted(values)[: (len(values) + 1) // 2])


# metric -> (name, unit, how to sum up the runs, least change worth a verdict, whether a busy machine changes it).
# Instructions change by up to 2% when any other code does, because the compiler arranges things differently.
METRICS = {
    "instructions_m": ("instructions", "M", faster_half, 0.03, False),
    "peak_footprint_mb": ("memory, at most", "MB", statistics.median, 0.05, False),
    "footprint_mb": ("memory", "MB", statistics.median, 0.05, False),
    "wakeups_s": ("wakeups each second", "", faster_half, 0.10, False),
    "cpu_ms": ("CPU time", "ms", faster_half, 0.05, True),
    "tree_cpu_ms": ("CPU time, with commands and threads", "ms", faster_half, 0.05, True),
    "wall_ms": ("time", "ms", faster_half, 0.10, True),
    "ms_per_call": ("time of each call", "ms", faster_half, 0.10, True),
}
# How long it was drawing when we looked varies.
FLOORS = {(SCREEN, "instructions_m"): 0.05}


def build(commit, folder):
    """The program at a commit, or at what `folder/src` already has."""
    if commit:
        tar = subprocess.run(["git", "-C", ROOT, "archive", commit, "src", "package.blood"], check=True, capture_output=True).stdout
        subprocess.run(["tar", "-x", "-C", folder], input=tar, check=True)
    out = os.path.join(folder, "pib")
    p = subprocess.run(["blood", "--db", os.path.join(folder, "db"), "build", "pib.main", "-o", out], cwd=folder, capture_output=True, text=True)
    if p.returncode != 0:
        sys.exit(f"cannot build {commit or folder}:\n{(p.stdout + p.stderr)[-1500:]}")
    return out


def program(spec, folder):
    """(path, what it is) of a program or of a commit."""
    os.makedirs(folder)
    if os.path.isfile(spec):
        # A copy, so that nobody rebuilds it meanwhile and both start from paths of the same length.
        return shutil.copy(spec, os.path.join(folder, "pib")), spec
    found = subprocess.run(["git", "-C", ROOT, "rev-parse", "--verify", "--short", f"{spec}^{{commit}}"], capture_output=True, text=True)
    if found.returncode != 0:
        sys.exit(f"{spec} is neither a program nor a commit")
    return build(found.stdout.strip(), folder), f"{spec} ({found.stdout.strip()})"


# ---- what the model is sent --------------------------------------------------


def sent(bench):
    """(who, "instructions" or "tools") -> characters, for a session alone, one that can start threads, and a thread."""
    log = os.path.join(bench.root, "bodies.jsonl")
    bench.mock.restart("--bodies", log)
    out = {}

    def first(who, args, wanted=lambda text: True):
        if os.path.exists(log):
            os.remove(log)
        p = start(bench.base("-p", "--no-session", *args), bench)
        proc.finish(p)
        assert p.returncode == 0, (who, p.returncode)
        with open(log) as f:
            bodies = [json.loads(line) for line in f]
        for body in bodies:
            text = "".join(m["content"] for m in body["messages"] if m["role"] in ("system", "developer"))
            if wanted(text):
                out[who, "instructions"] = len(text)
                out[who, "tools"] = len(json.dumps(body.get("tools", []), separators=(",", ":"), ensure_ascii=False))
                return
        raise AssertionError(f"no request of {who}")

    first("a session without threads", [scn({"text": "hi"})])
    if "--threads" in bench.help:
        first("the main session", ["--threads", scn({"text": "hi"})])
        task = {"tool": "thread_spawn", "args": {"task": scn({"text": "hi"}), "name": "t"}}
        first("a thread", ["--threads", scn(task, {"tool": "thread_wait", "args": {}}, {"text": "done"})], lambda text: "You are thread" in text)
    bench.mock.restart()
    return out


# ---- the work ----------------------------------------------------------------


def one(bench, args, calls=0):
    bench.mock.reset()
    began = time.perf_counter()
    p = start([bench.binary, *args], bench)
    row = proc.finish(p)
    row["wall_ms"] = (time.perf_counter() - began) * 1000
    assert p.returncode == 0, (args[:4], p.returncode)
    keep = {"instructions_m", "peak_footprint_mb", "tree_cpu_ms", "wall_ms"} | ({"cpu_ms"} if row["tree_cpu_ms"] > 1.2 * row.get("cpu_ms", 0) else set())
    row = {k: v for k, v in row.items() if k in keep}
    if calls:
        seen = bench.mock.requests()
        assert len(seen) == calls + 1 and not any(r["isError"] for r in seen[-1]["toolResults"]), len(seen)
        row["ms_per_call"] = (seen[-1]["t"] - seen[0]["t"]) / calls
    return row


def ask(bench, *steps, flags=()):
    return [*bench.base("-p", "--no-session", *flags, scn(*steps))[1:]]


def tool(bench, name, args):
    return lambda b, cmd=ask(bench, *[{"tool": name, "args": a} for a in args]): one(b, cmd, CALLS)


def edits():
    """There and back, so that every run edits the same file."""
    pair = [("row 150\n", "ROW 150\n"), ("ROW 150\n", "row 150\n")]
    return [{"path": "small.txt", "edits": [{"oldText": a, "newText": b}]} for a, b in pair * (CALLS // 2)]


def saved_session(bench):
    folder = os.path.join(bench.root, "saved")
    steps = [{"tool": "read", "args": {"path": "small.txt"}}] * 150
    one(bench, bench.base("-p", "--session-dir", folder, scn(*steps))[1:])
    files = [os.path.join(d, f) for d, _, names in os.walk(folder) for f in names if f.endswith(".jsonl")]
    with open(files[0], "rb") as f:
        return f.read()


def resume(saved):
    def once(bench):
        path = os.path.join(bench.root, "resume.jsonl")
        with open(path, "wb") as f:
            f.write(saved)
        return one(bench, bench.base("-p", "--session", path, scn({"n": 5}))[1:])
    return once


def screen(bench):
    """The interface: what it took to start, and what it does when nobody touches it."""
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(bench.cwd)
        os.execve(bench.binary, bench.base("--no-session"), bench.env)
    os.set_blocking(fd, False)

    def wait(seconds):
        end, seen = time.perf_counter() + seconds, 0
        while time.perf_counter() < end:
            try:
                seen += len(os.read(fd, 65536))
            except BlockingIOError:
                time.sleep(0.02)
        return seen

    def counters():
        table = process_table()
        tree = [pid]
        for p in tree:  # grows as it goes
            tree += [child for child, (parent, _, _) in table.items() if parent == p]
        rows = [r for r in map(proc.usage, tree) if r]
        assert rows, "the interface ended"
        return {k: sum(r[k] for r in rows) for k in rows[0]}

    try:
        assert wait(1.2) > 0, "the interface drew nothing"
        before = counters()
        began = time.perf_counter()
        wait(IDLE)
        after = counters()
        passed = time.perf_counter() - began
        row = {"footprint_mb": after["footprint_mb"], "wakeups_s": (after["wakeups"] - before["wakeups"]) / passed}
        return row | ({"instructions_m": before["instructions_m"]} if MAC else {"cpu_ms": before["cpu_ms"]})
    finally:
        for sig, seconds in ((signal.SIGTERM, 0.3), (signal.SIGKILL, 0)):
            try:
                os.killpg(pid, sig)
                wait(seconds)
            except OSError:
                pass
        os.close(fd)
        os.waitpid(pid, 0)


def scenarios(bench):
    """name -> (what to run, how much of the rounds)"""
    small = scn({"n": 20})
    out = {
        "start (--version)": (lambda b: one(b, ["--version"]), 1),
        "a question": (lambda b, cmd=ask(bench, {"n": 20}): one(b, cmd), 1),
        "an answer in 5,000 pieces": (lambda b, cmd=ask(bench, {"n": 5000}): one(b, cmd), 1),
        f"{CALLS} reads": (tool(bench, "read", [{"path": "small.txt"}] * CALLS), 1),
        f"{CALLS} edits": (tool(bench, "edit", edits()), 1),
        f"{CALLS} commands": (tool(bench, "bash", [{"command": "echo ok"}] * CALLS), 1),
        "resuming 300 messages": (resume(saved_session(bench)), 1),
        SCREEN: (screen, 0.4),
    }
    if "--threads" in bench.help:
        spawn = [{"tool": "thread_spawn", "args": {"task": small, "name": f"t{i}"}} for i in range(4)]
        cmd = ask(bench, {"parallel": spawn}, {"tool": "thread_wait", "args": {}}, {"text": "done"}, flags=["--threads"])
        out["four threads"] = (lambda b: one(b, cmd), 1)
    return out


def measure(benches, rounds, rng):
    """scenario -> pairs of (before, after), one of each round."""
    plans = scenarios(benches[0])
    pairs = {name: [] for name in plans}
    for r in range(-1, rounds):  # the first round only warms up
        for name in rng.sample(list(plans), len(plans)):
            job, share = plans[name]
            if len(pairs[name]) >= max(5, round(rounds * share)):
                continue
            order = rng.sample([0, 1], 2)
            row = {i: job(benches[i]) for i in order}
            if r >= 0:
                pairs[name].append((row[0], row[1]))
    return pairs


# ---- the verdict -------------------------------------------------------------


def judge(name, key, pairs):
    """Before and after, the change with its interval, and what it means."""
    pairs = [(a[key], b[key]) for a, b in pairs]
    _, _, middle, floor, _ = METRICS[key]
    floor = FLOORS.get((name, key), floor)
    side = lambda rows, i: middle([p[i] for p in rows])
    row = {"before": side(pairs, 0), "after": side(pairs, 1)}
    if min(min(p) for p in pairs) <= 0:
        return row | {"change": None, "verdict": "same" if row["before"] == row["after"] else "unclear"}
    change, low, high = bootstrap([pairs], lambda groups: side(groups[0], 1) / side(groups[0], 0) - 1, level=0.99)
    if low > 0 and change > floor:
        verdict = "HEAVIER"
    elif high < 0 and change < -floor:
        verdict = "lighter"
    else:
        verdict = "same" if -floor <= low and high <= floor else "unclear"
    return row | {"change": change, "low": low, "high": high, "verdict": verdict}


def exact(before, after, floor=0.0):
    change = after / before - 1 if before else None
    grown = after - before > floor * before
    return {"before": before, "after": after, "change": change, "exact": True,
            "verdict": "HEAVIER" if grown else "lighter" if before - after > floor * before else "same"}


def number(value):
    return f"{value:,.0f}" if value >= 1000 else f"{value:.1f}" if value >= 100 else f"{value:.2f}"


def line(what, row, unit=""):
    """Prints a row. One that did not change needs no attention, and says so shortly."""
    values = f"{number(row['before'])} → {number(row['after'])}{' ' + unit if unit else ''}"
    change = "" if row["change"] is None else f"{row['change']:+.1%}" + ("" if row.get("exact") else f" ({row['low']:+.1%} to {row['high']:+.1%})")
    print(f"  {what:62} {values:22} {change:26} {row['verdict']}", flush=True)


def compare(before, after, rounds, seed=None):
    """(rows, seconds). A row is keyed by its scenario and metric."""
    began = time.time()
    first = Bench("compare", before)
    first.env["HOME"] = first.root  # not whoever runs this: their skills and rules would count
    second = copy.copy(first)  # the same folders, so that both send the same words, and the same mock model
    second.binary = after
    second.help = subprocess.run([after, "--help"], capture_output=True, text=True, env=first.env).stdout
    rows = {}
    try:
        print("Exact")
        rows["program", "size"] = exact(os.path.getsize(before) / 1e6, os.path.getsize(after) / 1e6, 0.01)
        line("the program", rows["program", "size"], "MB")
        said = [sent(b) for b in (first, second)]
        for key in said[0]:
            if key in said[1]:
                rows[key] = exact(*(s[key] / 4 for s in said))
                line(f"{key[0]}: {key[1]}", rows[key], "tokens")
        pairs = measure([first, second], rounds, random.Random(seed))
        for noisy in (False, True):
            print("\nMeasured, but a busy machine changes it: only a hint" if noisy else "\nMeasured", flush=True)
            for name, got in pairs.items():
                for key, (what, unit, _, _, by_load) in METRICS.items():
                    if by_load == noisy and all(key in r for pair in got for r in pair):
                        rows[name, key] = judge(name, key, got) | {"by_load": noisy, "runs": len(got)}
                        line(f"{name}: {what}", rows[name, key], unit)
    finally:
        first.close()
    return rows, time.time() - began


def heavier(rows, times=False):
    return [key for key, r in rows.items() if r["verdict"] == "HEAVIER" and (times or not r.get("by_load"))]


def title(key):
    return f"{key[0]}: {METRICS[key[1]][0] if key[1] in METRICS else key[1]}"


def report(rows, seconds, load, times):
    bad = heavier(rows, times)
    print(f"\n{seconds:.0f} s, load {load:.1f} on {os.cpu_count()} cores. Tokens are characters / 4.")
    print("Heavier: " + "; ".join(map(title, bad)) if bad else "Nothing is heavier.")
    unclear = sum(r["verdict"] == "unclear" and not r.get("by_load") for r in rows.values())
    if unclear:
        print(f"{unclear} unclear: use more --rounds to know.")
    return bad


# ---- does it work? -----------------------------------------------------------

# What is made worse, a little: the file, the text it goes after, what is added, and the rows that must notice.
MAIN = "priv fn run_main() -> u8 needs { Sys, std.sys.Signals, std.sys.Tty } {\n"
WORSE = {
    "slower": ("main.blood", MAIN, """    let spin: u64 = std.os.args().len()
    for k in 0..400000 { spin = (spin * 31 + k) % 1000003 }
    if spin == 7 { return 9 }
""", [("start (--version)", "instructions_m"), ("a question", "instructions_m")]),
    "hungrier": ("main.blood", MAIN, """    let hoard: str = std.text.repeat("%s", 10)
    if hoard.len() == 7 { return 9 }
""" % ("0123456789" * 5000), [("program", "size"), ("a question", "peak_footprint_mb"), (SCREEN, "footprint_mb")]),
    "wordier": ("tools.blood", """snippet: "Read file contents",
        guidelines: [""", '"Say which part of a file you have read.", ',
                [("a session without threads", "instructions"), ("a thread", "instructions")]),
}


def selftest(rounds):
    """A build against itself, and against three that are worse on purpose."""
    failed = []
    with tempfile.TemporaryDirectory(prefix="compare-") as top:
        def variant(name, change=None):
            folder = os.path.join(top, name)
            shutil.copytree(os.path.join(ROOT, "src"), os.path.join(folder, "src"))
            shutil.copy(os.path.join(ROOT, "package.blood"), folder)
            if change:
                path = os.path.join(folder, "src", change[0])
                with open(path) as f:
                    text = f.read()
                assert text.count(change[1]) == 1, f"the source has changed: put {name} elsewhere"
                with open(path, "w") as f:
                    f.write(text.replace(change[1], change[1] + change[2]))
            return build("", folder)

        same = variant("same")
        os.makedirs(os.path.join(top, "copy"))
        shutil.copy(same, os.path.join(top, "copy", "pib"))
        cases = [("itself", os.path.join(top, "copy", "pib"), [])] + [(n, variant(n, c), c[3]) for n, c in WORSE.items()]
        for name, path, wanted in cases:
            print(f"\n=== against {name}\n")
            rows, _ = compare(same, path, rounds)
            found = heavier(rows)
            missed = [k for k in wanted if k not in found and (MAC or not k[1].startswith(("instructions_m", "peak_")))]
            false = found if name == "itself" else []
            print(f"\n{name}: {'missed ' + str(missed) if missed else 'false alarm in ' + str(false) if false else 'ok'}")
            failed += missed + false
    return failed


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("before", nargs="?", help="a program or a commit")
    parser.add_argument("after", nargs="?", default="bin/pib")
    parser.add_argument("--rounds", type=int, default=20)
    parser.add_argument("--json", help="write the rows there")
    parser.add_argument("--strict", action="store_true", help="exit with 1 if something is heavier")
    parser.add_argument("--times", action="store_true", help="let times count too: for a quiet machine")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        sys.exit(1 if selftest(args.rounds) else 0)
    if not args.before:
        parser.error("say what to compare with, such as origin/main")
    load = os.getloadavg()[0]
    with tempfile.TemporaryDirectory(prefix="compare-") as top:
        (before, a), (after, b) = (program(spec, os.path.join(top, side)) for spec, side in ((args.before, "1"), (args.after, "2")))
        print(f"{a} → {b}\n")
        rows, seconds = compare(before, after, args.rounds)
    bad = report(rows, seconds, load, args.times)
    if args.json:
        with open(args.json, "w") as f:
            json.dump({"before": a, "after": b, "load": load, "rows": {f"{x}: {y}": r for (x, y), r in rows.items()}}, f, indent=1)
    sys.exit(1 if bad and args.strict else 0)


if __name__ == "__main__":
    main()
