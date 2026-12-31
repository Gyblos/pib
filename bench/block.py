#!/usr/bin/env python3
"""What it takes to draw the block of the agents at work: only the process of the interface, which draws.

    python3 bench/block.py bin/pib [BEFORE ...] [--word "zerg it"] [--agents 12] [--size 112x32] [--set swarmEffect=swarm]

The first seconds have the start of the swarm and its effect; the rest is agents that run a command.
Each build runs once with the effects and once with `"effects": "off"`, in turns."""
import argparse
import fcntl
import json
import os
import pty
import signal
import statistics
import struct
import termios
import time

import proc
from bench import Bench, scn

FIRST, STEADY = 4.5, 4.0


def once(bench, word, agents, cols, rows, settings):
    path = os.path.join(bench.env["PIB_AGENT_DIR"], "settings.json")
    old = open(path).read() if os.path.exists(path) else None
    with open(path, "w") as f:
        json.dump({**json.loads(old or "{}"), "theme": "dark", **settings}, f)
    jobs = [{"name": f"agent-{k}", "task": scn({"tool": "bash", "args": {"command": f"sleep {60 + k}"}}, {"text": "ok"})} for k in range(agents)]
    prompt = f"{word} {agents} " + scn({"tool": "thread_swarm", "args": {"agents": jobs}}, {"text": "over"})
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(bench.cwd)
        fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        os.execve(bench.binary, bench.base("--no-session", "--max-threads", str(agents), prompt), {**bench.env, "COLORTERM": "truecolor", "TERM": "xterm-256color"})
    os.set_blocking(fd, False)

    def wait(seconds):
        end, seen = time.perf_counter() + seconds, b""
        while time.perf_counter() < end:
            try:
                seen += os.read(fd, 65536)
            except BlockingIOError:
                time.sleep(0.01)
        return seen

    try:
        start = wait(FIRST)
        first = proc.usage(pid)
        steady = wait(STEADY)
        last = proc.usage(pid)
        text = (start + steady).decode(errors="replace")
        assert "agent-0" in text and "sleep 60" in text, text[-2000:]
        frames = steady.count(b"\x1b[?2026h")
        row = {"first_kb": len(start) / 1000, "steady_kb_s": len(steady) / 1000 / STEADY, "frames_s": frames / STEADY}
        for key in ("cpu_ms", "instructions_m", "wakeups"):
            if key in first:
                row["first_" + key] = first[key]
                row[f"steady_{key}_s"] = (last[key] - first[key]) / STEADY
        return row
    finally:
        for sig, seconds in ((signal.SIGTERM, 0.5), (signal.SIGKILL, 0)):
            try:
                os.killpg(pid, sig)
                wait(seconds)
            except OSError:
                pass
        os.close(fd)
        os.waitpid(pid, 0)
        with open(path, "w") as f:
            f.write(old or "{}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("binaries", nargs="+")
    p.add_argument("--word", default="swarm it")
    p.add_argument("--agents", type=int, default=12)
    p.add_argument("--size", default="112x32")
    p.add_argument("--rounds", type=int, default=3)
    p.add_argument("--set", action="append", default=[], metavar="NAME=VALUE")
    o = p.parse_args()
    cols, rows = map(int, o.size.split("x"))
    chosen = dict(s.split("=", 1) for s in o.set)
    seen = {}
    for binary in o.binaries:
        assert os.path.isfile(binary), binary
    for _ in range(o.rounds):
        for binary in o.binaries:
            bench = Bench("block", os.path.abspath(binary))
            try:
                for name, settings in (("on", chosen), ("off", {"effects": "off"})):
                    seen.setdefault((binary, name), []).append(once(bench, o.word, o.agents, cols, rows, settings))
            finally:
                bench.close()
    keys = list(next(iter(seen.values()))[0])
    print(f"{o.word} {o.agents}, {o.size}, median of {o.rounds}")
    print(" " * 34 + "".join(k.rjust(24) for k in keys))
    for (binary, name), rows_ in seen.items():
        print(f"{os.path.basename(binary)[:22]} {name}".ljust(34) + "".join(f"{statistics.median(r[k] for r in rows_):24.1f}" for k in keys))


if __name__ == "__main__":
    main()
