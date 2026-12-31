#!/usr/bin/env python3
"""How long a call to the same small plugin takes by each route, alone and with eight callers at once.

usage: python3 bench/plugins/measure.py

One process for each call is the one that pib uses. The others are a process that stays, a shared library
and code compiled into the caller. WebAssembly is in wasm/go.sh, which needs Docker."""
import os, shutil, statistics, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = tempfile.mkdtemp(prefix="pib-routes-")
PYTHON = f"""#!{sys.executable}
import json, sys
for line in sys.stdin:
    print('{{"block":"no"}}' if "rm -rf" in json.loads(line)["args"]["command"] else "{{}}", flush=True)
    if len(sys.argv) > 1: break
"""


def build(*args):
    subprocess.run(["blood", "--db", os.path.join(OUT, "db"), "build", *args], cwd=HERE, check=True, stdout=subprocess.DEVNULL)


def run(kind, path, calls, callers):
    each = [subprocess.Popen([os.path.join(OUT, "caller"), kind, path, str(calls)], stdout=subprocess.PIPE, text=True) for _ in range(callers)]
    took = []
    for p in each:
        # The first one of each is for the system to look at the program.
        took += [int(n) / 1000 for n in p.communicate()[0].split()][1:]
    took.sort()
    return statistics.median(took), took[int(len(took) * 0.95)]


build("routes.main", "-o", f"{OUT}/caller")
build("routes.process.main", "-o", f"{OUT}/process")
library = f"{OUT}/plugin.{'dylib' if sys.platform == 'darwin' else 'so'}"
build("routes.library", "--emit", "cdylib", "-o", library)
with open(f"{OUT}/python", "w") as f:
    f.write(PYTHON)
os.chmod(f"{OUT}/python", 0o755)
print(f"{'':34}{'alone, µs':>22}{'eight at once, µs':>24}\n{'':34}{'median':>12}{'p95':>10}{'median':>14}{'p95':>10}")
for name, kind, path, calls in [
    ("Blood, a process for each call", "once", f"{OUT}/process", 300), ("Python, a process for each call", "once", f"{OUT}/python", 60),
    ("Blood, a process that stays", "stay", f"{OUT}/process", 5000), ("Python, a process that stays", "stay", f"{OUT}/python", 5000),
    ("Blood, shared library", "library", library, 20000), ("Blood, compiled in", "inside", "-", 20000),
]:
    print(f"{name:34}" + "".join(f"{n:>{w}.1f}" for n, w in zip(run(kind, path, calls, 1) + run(kind, path, calls, 8), (12, 10, 14, 10))))
print(f"\nThe plugin as a program: {os.path.getsize(OUT + '/process')} bytes; as a library: {os.path.getsize(library)}")
shutil.rmtree(OUT)
