#!/usr/bin/env python3
"""What pi and pib take to build and install: time, disk, files and dependencies.

    python3 bench/footprint.py --pi-modules DIR --pi-source DIR [--runs N]

`--pi-source` needs pi's model data too: `npm run hydrate:model-data` there. --pi-modules is a node_modules folder with pi installed; --pi-source is a clone of pi's repository
with `npm ci` done. Builds happen in copies, so nothing of this repository is touched."""
import argparse
import glob
import json
import os
import shutil
import statistics
import subprocess
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SKIPPED = ("_tests.blood", "probe.blood", "probe_main.blood")


def timed(cmd, cwd):
    began = time.perf_counter()
    p = subprocess.Popen(cmd, cwd=cwd, shell=isinstance(cmd, str), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    text = p.stdout.read().decode("utf8", "replace")
    _, status, used = os.wait4(p.pid, 0)
    assert status == 0, f"{cmd}: {text[-1500:]}"
    return {"seconds": time.perf_counter() - began, "cpu_seconds": used.ru_utime + used.ru_stime,
            "largest_process_mb": used.ru_maxrss * (1 if os.uname().sysname == "Darwin" else 1024) / 1e6}


def middle(rows):
    return {k: round(statistics.median(r[k] for r in rows), 2) for k in rows[0]} | {"runs": len(rows)}


def disk(path):
    """(MB of content, files), without following links."""
    if os.path.isfile(path):
        return round(os.path.getsize(os.path.realpath(path)) / 1e6, 2), 1
    size = count = 0
    for folder, _, names in os.walk(path):
        for name in names:
            full = os.path.join(folder, name)
            if not os.path.islink(full):
                size, count = size + os.path.getsize(full), count + 1
    return round(size / 1e6, 2), count


def lines(files):
    total = 0
    for name in files:
        with open(name, encoding="utf8", errors="replace") as f:
            total += sum(1 for _ in f)
    return total


def swap(path, a, b):
    """Changes one constant, there and back, so that each build has something new to do."""
    with open(path) as f:
        text = f.read()
    a, b = (a, b) if a in text else (b, a)
    assert text.count(a) == 1, (path, a)
    with open(path, "w") as f:
        f.write(text.replace(a, b))


def pib(runs):
    top = tempfile.mkdtemp(prefix="footprint-")
    try:
        for name in ("src", "package.blood"):
            source = os.path.join(ROOT, name)
            (shutil.copytree if os.path.isdir(source) else shutil.copy)(source, os.path.join(top, name))
        out = {}
        store = lambda i: ["blood", "--db", os.path.join(top, f"db{i}")]
        build = lambda i, *flags: [*store(i), "build", "pib.main", "-o", os.path.join(top, "pib"), *flags]
        out["build from nothing"] = middle([timed(build(i), top) for i in range(runs)])
        rows = []
        for _ in range(runs):
            swap(os.path.join(top, "src", "hub.blood"), "LOG_LIMIT: u64 = 80", "LOG_LIMIT: u64 = 81")
            rows.append(timed(build(0), top))
        out["build after one change"] = middle(rows)
        out["check from nothing"] = middle([timed([*store(f"c{i}"), "check"], top) for i in range(runs)])
        out["size"] = {"program": disk(os.path.join(top, "pib")), "source": disk(os.path.join(top, "src")),
                       "build folder": disk(os.path.join(top, "db0"))}
        out["variants"] = {}
        for flags in (["--opt", "3"], ["--opt", "s"], ["--lto", "thin"], ["--lto", "full", "--opt", "3"]):
            row = timed(build("v" + "".join(flags), *flags), top)
            out["variants"][" ".join(flags)] = {"seconds": round(row["seconds"], 2), "program": disk(os.path.join(top, "pib"))[0]}
        return out
    finally:
        shutil.rmtree(top)


def pi(modules, source, runs):
    source = os.path.realpath(source)  # its compiler takes a linked folder for two different ones
    everything = "npm run build:offline"
    package = os.path.join(source, "packages", "coding-agent")
    out = {}
    rows = []
    for _ in range(runs):
        subprocess.run("npm run clean", cwd=source, shell=True, check=True, capture_output=True)
        rows.append(timed(everything, source))
    out["build from nothing"] = middle(rows)
    rows = []
    for i in range(runs):
        path = os.path.join(package, "src", "cli.ts")
        with open(path, "a") as f:
            f.write(f"// {i}\n")
        rows.append(timed("npm run build", package))
    subprocess.run(["git", "checkout", "-q", "packages/coding-agent/src/cli.ts"], cwd=source, check=True)
    out["build after one change"] = middle(rows)
    node = os.path.realpath(shutil.which("node"))
    locks = glob.glob(os.path.join(modules, "**", "package.json"), recursive=True)
    names = {os.path.dirname(p) for p in locks if os.path.basename(os.path.dirname(os.path.dirname(p))) == "node_modules"
             or os.path.basename(os.path.dirname(os.path.dirname(os.path.dirname(p)))) == "node_modules"
             and os.path.basename(os.path.dirname(os.path.dirname(p))).startswith("@")}
    out["size"] = {"program": disk(modules), "node": disk(node), "packages": len(names)}
    return out


def shipped(source, name="coding-agent", seen=None):
    """The packages of pi's repository that end up in the program."""
    seen = set() if seen is None else seen
    seen.add(name)
    with open(os.path.join(source, "packages", name, "package.json")) as f:
        needs = json.load(f).get("dependencies", {})
    for other in os.listdir(os.path.join(source, "packages")):
        path = os.path.join(source, "packages", other, "package.json")
        if other not in seen and os.path.exists(path):
            with open(path) as f:
                if json.load(f)["name"] in needs:
                    shipped(source, other, seen)
    return seen


def source_lines(source):
    mine = [f for f in glob.glob(os.path.join(ROOT, "src", "*.blood"))]
    theirs = [f for name in sorted(shipped(source)) for f in glob.glob(os.path.join(source, "packages", name, "src", "**", "*.ts"), recursive=True)]
    data = [f for f in theirs if f.endswith((".generated.ts", ".models.ts")) or "/providers/data/" in f]
    return {"pib": {"program": lines(f for f in mine if not f.endswith((*SKIPPED, "catalog_data.blood"))),
                    "model list": lines(f for f in mine if f.endswith("catalog_data.blood")),
                    "only for tests": lines(f for f in mine if f.endswith(SKIPPED))},
            "pi": {"program": lines(set(theirs) - set(data)), "model list": lines(data)}}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pi-modules", required=True)
    parser.add_argument("--pi-source", required=True)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--only", choices=["pi", "pib"], help="measure one, and keep the other from the result file")
    parser.add_argument("--out", default=os.path.join(HERE, "results", "footprint-latest.json"))
    args = parser.parse_args()
    report = {}
    if args.only and os.path.exists(args.out):
        with open(args.out) as f:
            report = json.load(f)
    report |= {"date": time.strftime("%Y-%m-%d %H:%M"), "load_at_start": [round(x, 1) for x in os.getloadavg()],
               "lines": source_lines(args.pi_source)}
    if args.only != "pi":
        report["pib"] = pib(args.runs)
    if args.only != "pib":
        report["pi"] = pi(args.pi_modules, args.pi_source, args.runs)
    with open(args.out, "w") as f:
        json.dump(report, f, indent=1)
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
