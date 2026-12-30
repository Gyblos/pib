#!/usr/bin/env python3
"""Runs the same scripted tool calls in pi and pib and compares what the model receives back.

    PI=/path/to/pi python3 tests/parity.py          (PIB=/path/to/pib, default bin/pib)

The model is bench/mock-llm.mjs and both agents get a throwaway home and config directory.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PI = os.environ.get("PI") or shutil.which("pi")
PIB = os.environ.get("PIB") or os.path.join(REPO, "bin", "pib")
MOCK = os.path.join(REPO, "bench", "mock-llm.mjs")

def fixtures(work):
    open(f"{work}/big.txt", "w").write("".join(f"line {i:05d}: the quick brown fox jumps over the lazy dog\n" for i in range(3000)))
    open(f"{work}/wide.txt", "w").write("x" * 60000 + "\nsecond\n")
    open(f"{work}/code.py", "w").write("def f(a):\n    return a + 1\n\ndef g(a):\n    return a + 1\n")
    open(f"{work}/quotes.txt", "w").write("say \u201chello\u201d \u2014 now   \nand bye\n")
    open(f"{work}/crlf.txt", "wb").write(b"one\r\ntwo\r\nthree\r\n")
    open(f"{work}/noeol.txt", "w").write("a\nb")
    open(f"{work}/empty.txt", "w").write("")

CALLS = [
    ("read", {"path": "big.txt"}),
    ("read", {"path": "big.txt", "offset": 2990}),
    ("read", {"path": "big.txt", "offset": 10, "limit": 3}),
    ("read", {"path": "big.txt", "offset": 5000}),
    ("read", {"path": "wide.txt"}),
    ("read", {"path": "noeol.txt"}),
    ("read", {"path": "empty.txt"}),
    ("read", {"path": "missing.txt"}),
    ("read", {"path": "."}),
    ("read", {"path": "@code.py"}),
    ("bash", {"command": "echo hi; echo err 1>&2"}),
    ("bash", {"command": "exit 3"}),
    ("bash", {"command": "printf 'no newline'"}),
    ("bash", {"command": "true"}),
    ("bash", {"command": "seq 1 5000"}),
    ("bash", {"command": "head -c 120000 /dev/zero | tr '\\0' a; echo; echo tail"}),
    ("bash", {"command": "sleep 5", "timeout": 1}),
    ("bash", {"command": "kill -9 $$"}),
    ("write", {"path": "new/dir/file.txt", "content": "héllo\n"}),
    ("edit", {"path": "code.py", "edits": [{"oldText": "def f(a):\n    return a + 1", "newText": "def f(a):\n    return a + 2"}]}),
    ("edit", {"path": "code.py", "edits": [{"oldText": "return a + 1", "newText": "x"}, {"oldText": "nothing here", "newText": "y"}]}),
    ("edit", {"path": "code.py", "edits": [{"oldText": "    return a + ", "newText": "x"}]}),
    ("edit", {"path": "quotes.txt", "edits": [{"oldText": "say \"hello\" - now", "newText": "say 'hi'"}]}),
    ("edit", {"path": "crlf.txt", "edits": [{"oldText": "two\nthree", "newText": "2\n3"}]}),
    ("edit", {"path": "missing.txt", "edits": [{"oldText": "a", "newText": "b"}]}),
    ("edit", {"path": "code.py", "edits": [{"oldText": "def g(a):", "newText": "def g(a):"}]}),
    ("edit", {"path": "code.py", "oldText": "def g(a):", "newText": "def h(a):"}),
    ("edit", {"path": "code.py", "edits": "[{\"oldText\": \"def h(a):\", \"newText\": \"def i(a):\"}]"}),
    ("bash", {"command": "cat code.py; od -c crlf.txt | head; cat quotes.txt"}),
]

def run(binary, root, port, script):
    agent = os.path.join(root, "agent"); work = os.path.join(root, "work")
    os.makedirs(agent); os.makedirs(work)
    fixtures(work)
    json.dump({"providers": {"mock": {"baseUrl": f"http://127.0.0.1:{port}/v1", "api": "openai-completions", "apiKey": "k",
        "models": [{"id": "mock-model", "contextWindow": 10_000_000, "maxTokens": 100_000}]}}}, open(f"{agent}/models.json", "w"))
    json.dump({"compaction": {"enabled": False}, "defaultProvider": "mock", "defaultModel": "mock-model"}, open(f"{agent}/settings.json", "w"))
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PI_", "PIB_")) and "API_KEY" not in k}
    env.update(PI_CODING_AGENT_DIR=agent, PIB_AGENT_DIR=agent, PI_OFFLINE="1", TMPDIR=os.path.join(root, "tmp"))
    env["HOME"] = os.path.join(root, "home")
    os.makedirs(env["TMPDIR"])
    os.makedirs(env["HOME"])
    p = subprocess.run([binary, "-p", "--no-session", "--provider", "mock", "--model", "mock-model", script],
                       cwd=work, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
    return p, work

def main():
    if not PI:
        sys.exit("no pi found (set PI=path)")
    script = "<<SCN " + json.dumps({"steps": [{"tool": t, "args": a} for t, a in CALLS] + [{"text": "end"}]}) + " SCN>>"
    results = {}
    for name, binary in (("pi", PI), ("pib", PIB)):
        root = os.path.realpath(tempfile.mkdtemp(prefix=f"parity-{name}-"))
        log = os.path.join(root, "requests.jsonl")
        mock = subprocess.Popen(["node", MOCK, "--log", log], stdout=subprocess.PIPE, text=True)
        port = int(mock.stdout.readline().split()[1])
        try:
            p, work = run(binary, root, port, script)
        finally:
            mock.kill()
        reqs = [json.loads(l) for l in open(log)]
        out = []
        for r in reqs[1:]:
            if not r["toolResults"]:
                continue
            res = r["toolResults"][-1]
            text = res["text"].replace(root, "$ROOT")
            out.append((text, res["isError"]))
        results[name] = out
        print(f"{name}: exit {p.returncode}, {len(out)} results {p.stderr[-300:]}")
    same = 0
    for i, (tool, args) in enumerate(CALLS):
        a = results["pi"][i] if i < len(results["pi"]) else None
        b = results["pib"][i] if i < len(results["pib"]) else None
        norm = lambda x: None if x is None else re.sub(r"pi-bash-[0-9a-f]+\.log", "pi-bash-X.log", x[0])
        if a is not None and b is not None and norm(a) == norm(b):
            same += 1
            continue
        print(f"\n### {i} {tool} {json.dumps(args)[:100]}")
        for label, value in (("pi ", a), ("pib", b)):
            text = norm(value) or "<none>"
            if len(text) > 500:
                text = text[:200] + f" [...{len(text)} chars...] " + text[-300:]
            print(f"  {label} {'ERR' if value and value[1] else 'ok '}: {text!r}")
    print(f"\nidentical: {same}/{len(CALLS)}")
    sys.exit(0 if same == len(CALLS) else 1)


main()
