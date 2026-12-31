#!/usr/bin/env python3
"""What plugins cost pib: with none against another build, and with one and five that look at every command,
and with one that stays running.

usage: python3 bench/plugins/cost.py BASE [ROUNDS]     (BASE is a pib without plugins; PIB=path is the other)

In each round all of them run one after the other, in random order. Nothing calls a real model."""
import json, os, random, re, statistics, subprocess, sys, tempfile, time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from e2e import PIB, Sandbox, call, descendants, say, scn  # noqa: E402
from e2e_plugins import allow  # noqa: E402
from vt import Term  # noqa: E402

BASE, ROUNDS = os.path.abspath(sys.argv[1]), int(sys.argv[2]) if len(sys.argv) > 2 else 20
GATE = 'namespace plugin;\npub fn offers() -> Vec<Offer> { [on("tool_call").of("bash")%s] }\npub fn answer(ask: Ask) -> Answer {\n    if ask.arg("command").contains("rm -rf %d") { return block("no") }\n    allow()\n}\n'


def measure(program, box, *args, stdin=subprocess.DEVNULL):
    """Milliseconds and megabytes of a run. The memory is that of the process, not of those it starts."""
    began = time.perf_counter()
    p = subprocess.Popen(["/usr/bin/time", "-l" if sys.platform == "darwin" else "-v", program, *args], cwd=box.work, env=box.env,
                         stdin=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    _, said = p.communicate()
    took = (time.perf_counter() - began) * 1000
    assert p.returncode == 0, said
    found = re.search(r"(\d+)\s+peak memory footprint", said) or re.search(r"Maximum resident set size \(kbytes\): (\d+)", said)
    return took, int(found[1]) / (1 << 20 if sys.platform == "darwin" else 1 << 10)


def idle(program, box, seconds=6):
    """CPU in milliseconds for each second, and megabytes, of the interface left alone with its session."""
    t = Term([program], env=box.env, cwd=box.work, rows=30, cols=100)
    assert t.wait_for(r"/help", 10)
    t.pump(1.5)
    def used():
        cpu = memory = 0
        for pid in [t.pid, *descendants(t.pid)]:
            line = subprocess.run(["ps", "-o", "time=,rss=", "-p", str(pid)], capture_output=True, text=True).stdout.split()
            if line:
                parts = [float(x) for x in line[0].split(":")]
                cpu, memory = cpu + sum(x * 60 ** i for i, x in enumerate(reversed(parts))), memory + int(line[1]) / 1024
        return cpu, memory
    before, _ = used()
    t.pump(seconds)
    after, memory = used()
    t.close(0)
    return (after - before) * 1000 / seconds, memory


def kept(box):
    """How many processes a plugin that stays has with eight threads at work, and the megabytes of each kind."""
    task = scn(call("bash", command="true"), call("bash", command="sleep 15"), say("ok"))
    p = subprocess.Popen([PIB, "-p", "--threads", "--max-threads", "8", "--no-session", scn(call("bash", command="true"), {"parallel": [call("thread_spawn", task=task, name=f"n{n}") for n in range(8)]}, call("thread_wait"), say("ok"))],
                         cwd=box.work, env=box.env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(2.5)
    found = {}
    for pid in descendants(p.pid):
        line = subprocess.run(["ps", "-o", "rss=,command=", "-p", str(pid)], capture_output=True, text=True).stdout.split(None, 1)
        kind = "the plugin" if line and "plugin-cache" in line[1] else "what watches over it" if line and "while read -r what" in line[1] else ""
        if kind:
            own = subprocess.run(["footprint", str(pid)], capture_output=True, text=True).stdout if sys.platform == "darwin" else ""
            size = re.search(r"Footprint: (\d+) KB", own)
            found.setdefault(kind, []).append(int(size[1]) / 1024 if size else int(line[0]) / 1024)
    p.wait()
    return found


setups = []
for name, program, plugins in [("without the feature", BASE, 0), ("no plugins", PIB, 0), ("one plugin", PIB, 1), ("five plugins", PIB, 5), ("one that stays", PIB, -1)]:
    box = Sandbox("cost")
    if plugins:
        allow(box, *[box.write(f"gate{n}.blood", GATE % (", stay()" if plugins < 0 else "", n), box.root) for n in range(abs(plugins))])
    setups.append((name, program, box))
ONE = scn(say("ok"))
CALLS = scn(*[call("bash", command="true")] * 30, say("ok"))
TASK = scn(*[call("bash", command="true")] * 5, say("ok"))
THREADS = scn({"parallel": [call("thread_spawn", task=TASK, name=f"n{n}") for n in range(8)]}, call("thread_wait"), say("ok"))
took = {}
try:
    for round in range(ROUNDS):
        for name, program, box in random.sample(setups, len(setups)):
            for what, args in [("one question", ["-p", "--no-session", ONE]), ("30 commands", ["-p", "--no-session", CALLS]),
                               *([("eight threads", ["-p", "--threads", "--max-threads", "8", "--no-session", THREADS])] if round % 3 == 0 else [])]:
                ms, mb = measure(program, box, *args)
                took.setdefault((what, "ms"), {}).setdefault(name, []).append(ms)
                took.setdefault((what, "MB"), {}).setdefault(name, []).append(mb)
            if round % 6 == 0:
                cpu, mb = idle(program, box)
                took.setdefault(("interface left alone", "ms of CPU per s"), {}).setdefault(name, []).append(cpu)
                took.setdefault(("interface left alone", "MB, two processes"), {}).setdefault(name, []).append(mb)
    for kind, sizes in kept(setups[-1][2]).items():
        print(f"{kind}, with eight threads: {len(sizes)} processes of {statistics.median(sizes):.2f} MB")
finally:
    for _, _, box in setups:
        box.close(True)
print(f"{'':44}" + "".join(f"{name:>22}" for name, _, _ in setups))
for (what, unit), by in took.items():
    print(f"{what + ', ' + unit:44}" + "".join(f"{statistics.median(by[n]):>14.2f} ±{(statistics.quantiles(by[n], n=4)[2] - statistics.quantiles(by[n], n=4)[0]) / 2 if len(by[n]) > 1 else 0:>5.2f}" + " " for n, _, _ in setups))
print(f"size: {os.path.getsize(BASE)} and {os.path.getsize(PIB)} bytes")
