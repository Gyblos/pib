#!/usr/bin/env python3
"""Does every file of src/ use only its own layer and those below? The compiler says who uses whom.

    python3 tests/layers.py             compare with tests/layers.json
    python3 tests/layers.py --update    take off its list what no longer points up

`layers.json` has the layers, the lowest first, the one of each file, and the uses that point up today. That list
only gets shorter: a new one fails, and so does one that is gone and still on the list. Tests may use anything.

It also looks for whoever changes the state of a thread outside `thread_life`, which has a name for each change.
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC, LIST = os.path.join(ROOT, "src"), os.path.join(ROOT, "tests", "layers.json")


def uses(src):
    """Who uses whom, and the groups of files that go round in circles. `blood map` tells it by folder, so each file gets one."""
    names = [f[:-6] for f in sorted(os.listdir(src)) if f.endswith(".blood") and not f.endswith("_tests.blood")]
    with tempfile.TemporaryDirectory(prefix="pib-layers-") as top:
        shutil.copy(os.path.join(ROOT, "package.blood"), top)
        for name in names:
            os.makedirs(os.path.join(top, "src", name))
            shutil.copy(os.path.join(src, f"{name}.blood"), os.path.join(top, "src", name))
        p = subprocess.run(["blood", "map", "--deps", "--json", "--limit", "100000", "src"], cwd=top, capture_output=True, text=True)
        if p.returncode != 0:
            sys.exit("blood map failed: `blood check` says why")
    told = json.loads(p.stdout)
    assert len(told["deps"]) == told["deps_total"] > 0, "blood map did not tell everything"
    short = lambda path: path.removeprefix("src/")
    return names, {(short(d["from"]), short(d["to"])) for d in told["deps"]}, [[short(f) for f in c] for c in told["cycles"]]


def shared(src, user, used):
    """Names of `used` that `user` has in its text: a hint of what to move, no more."""
    read = lambda name: open(os.path.join(src, f"{name}.blood"), encoding="utf-8").read()
    made = set(re.findall(r"^(?:pub |priv )*(?:fn|struct|enum|const|trait|service) ([A-Za-z_]\w*)", read(used), re.M))
    code = re.sub(r"^\s*//.*$", "", read(user), flags=re.M)
    return [n for n in sorted(made) if re.search(rf"\b{n}\b", code)][:6]


LIFE = r"(?:status|halt|wait|started_ms|ended_ms)"
# `h.threads[i].status = ...`, the same with a thread called `t`, and taking the value out of it.
CHANGES = re.compile(rf"(?:\bthreads\[.+?\]|\bt)\.{LIFE}\s*=(?!=)|mut (?:\w+\.)*(?:threads\[.+?\]|t)\.{LIFE}\b")


def strangers(src, names):
    """Lines that change the state of a thread by hand."""
    for name in names:
        if name == "thread_life":
            continue
        with open(os.path.join(src, f"{name}.blood"), encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                if CHANGES.search(line.split("//")[0]):
                    yield f"src/{name}.blood:{n}: {line.strip()[:120]}"


def written(kept):
    """A line for each file, so that two branches that add one don't meet."""
    part = lambda key: f'  "{key}": {{\n' + ",\n".join(f"    {json.dumps(k)}: {json.dumps(v)}" for k, v in sorted(kept[key].items())) + "\n  }"
    return f'{{\n  "layers": {json.dumps(kept["layers"])},\n{part("files")},\n{part("upward")}\n}}\n'


def main():
    args = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    args.add_argument("--update", action="store_true")
    args.add_argument("--src", default=SRC, help=argparse.SUPPRESS)
    o = args.parse_args()
    with open(LIST, encoding="utf-8") as f:
        kept = json.load(f)
    order, layer = kept["layers"], {name: kept["layers"].index(at) for name, at in kept["files"].items()}
    names, found, circles = uses(o.src)
    wrong = [f"src/{n}.blood has no layer: put it in tests/layers.json" for n in names if n not in layer]
    wrong += [f"{n} is in tests/layers.json and not in src/" for n in layer if n not in names]
    if wrong:
        sys.exit("\n".join(wrong))

    by_hand = list(strangers(o.src, names))
    if by_hand:
        sys.exit("\n".join(by_hand) + "\n\nOnly src/thread_life.blood changes the state of a thread: use what it has for this, or add it there.")

    up = {(a, b) for a, b in found if layer[a] < layer[b]}
    known = {(a, b) for a, targets in kept["upward"].items() for b in targets}
    for a, b in sorted(up - known):
        hint = ", ".join(shared(o.src, a, b))
        print(f"NEW   {a} ({order[layer[a]]}) uses {b} ({order[layer[b]]}), which is above it{': ' + hint if hint else ''}")
    gone = sorted(known - up)
    if o.update and gone:
        kept["upward"] = {}
        for a, b in sorted(known & up):
            kept["upward"].setdefault(a, []).append(b)
        with open(LIST, "w", encoding="utf-8") as f:
            f.write(written(kept))
        print(f"{len(gone)} taken off the list")
    else:
        for a, b in gone:
            print(f"GONE  {a} no longer uses {b}: python3 tests/layers.py --update")
    print(f"{len(names)} files, {len(found)} uses, {len(up)} point up, {max(map(len, circles), default=0)} files in the largest circle")
    if up - known:
        sys.exit("\nMove what both need to the lower layer, or let the upper one call the lower. docs/architecture.md says what each layer is for.")
    if gone and not o.update:
        sys.exit(1)


if __name__ == "__main__":
    main()
