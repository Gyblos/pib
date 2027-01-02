#!/usr/bin/env python3
"""End-to-end tests for pib against the scripted mock LLM (no real model is ever called).

usage: python3 tests/e2e.py [NAME ...]     (PIB=path overrides the binary under test, JOBS=n how
many run at once, PART=1/2 runs the first half of them, for two machines)

The `pi_engine_*` tests drive a real pi (PI=path, else `pi` on PATH) against the mock and are
skipped when there is none.

Needs node (for bench/mock-llm.mjs) and git. Each test gets its own throwaway HOME, agent
directory and working directory; a failing test leaves them behind for inspection.
"""
from concurrent.futures import ThreadPoolExecutor
import base64, hashlib, io, json, os, re, shutil, signal, socket, subprocess, sys, tarfile, tempfile, threading, time, traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from vt import Term  # noqa: E402

PIB = os.path.abspath(os.environ.get("PIB", os.path.join(ROOT, "bin", "pib")))
PI = os.environ.get("PI") or shutil.which("pi")
MOCK = os.path.join(ROOT, "bench", "mock-llm.mjs")
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhWmIKAAAAABJRU5ErkJggg=="
)


def scn(*steps, delay=0):
    """A scripted prompt: the mock plays these steps, one per model reply."""
    return "<<SCN " + json.dumps({"steps": list(steps), "delay": delay}) + " SCN>>"


def script_of(prompt):
    """The steps of a logged prompt, or [] when it carries no script."""
    start, end = prompt.find("<<SCN "), prompt.rfind(" SCN>>")
    return json.loads(prompt[start + 6 : end])["steps"] if start >= 0 and end > start else []


def call(tool_name, **args):
    return {"tool": tool_name, "args": args}


def say(text):
    return {"text": text}


def make_certificate(folder):
    cert, key = os.path.join(folder, "cert.pem"), os.path.join(folder, "key.pem")
    subprocess.run(
        ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj", "/CN=127.0.0.1",
         "-addext", "subjectAltName=IP:127.0.0.1", "-keyout", key, "-out", cert],
        check=True, capture_output=True,
    )
    return cert, key


class Mock:
    def __init__(self, folder, flags=()):
        self.log = os.path.join(folder, "requests.jsonl")
        self.raw = os.path.join(folder, "bodies.jsonl")
        self.proc = subprocess.Popen(
            ["node", MOCK, "--port", "0", "--log", self.log, "--bodies", self.raw, *flags], stdout=subprocess.PIPE, text=True
        )
        self.port = int(self.proc.stdout.readline().split()[1])

    def requests(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return [json.loads(line) for line in f]

    def body(self, index=-1):
        """A request as it was sent; the last one unless told otherwise."""
        with open(self.raw) as f:
            return [json.loads(line) for line in f][index]

    def system(self, index=-1):
        return self.body(index)["messages"][0]["content"]

    def stop(self):
        self.proc.kill()
        self.proc.wait()


class Sandbox:
    def __init__(self, name, window=200_000, settings=None, https=None, mock=(), price=None):
        self.terms = []
        self.root = os.path.realpath(tempfile.mkdtemp(prefix=f"pib-e2e-{name}-"))
        self.agent = os.path.join(self.root, "agent")
        self.work = os.path.join(self.root, "work")
        home = os.path.join(self.root, "home")
        for d in (self.agent, self.work, home):
            os.makedirs(d)
        certificate = make_certificate(self.root) if https else None
        flags = ["--cert", certificate[0], "--key", certificate[1]] if certificate else []
        self.mock = Mock(self.root, flags + (["--http1"] if https == "http1" else []) + list(mock))
        model = {"id": "mock-model", "contextWindow": window, "maxTokens": 8000, "input": ["text", "image"]}
        if price is not None:
            # Dollars per output token; the mock counts one for each word or tool call it sends.
            model["cost"] = {"input": 0, "output": price * 1_000_000, "cacheRead": 0, "cacheWrite": 0}
        url = f"{'https' if https else 'http'}://127.0.0.1:{self.mock.port}"
        fallback = {"provider": "mockthr", "model": "other", "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0}}
        providers = {
            "mock": {"baseUrl": url + "/v1", "api": "openai-completions", "apiKey": "k", "models": [model]},
            "mockant": {"baseUrl": url, "api": "anthropic-messages", "apiKey": "k", "models": [model]},
            "mockthr": {
                "baseUrl": url, "api": "anthropic-messages", "apiKey": "k", "models": [model],
                "compat": {"supportsMessageThreads": True, "allowedFallbackModels": [fallback]},
            },
        }
        self.write("models.json", {"providers": providers}, self.agent)
        defaults = {"defaultProvider": "mock", "defaultModel": "mock-model"}
        self.write("settings.json", {**defaults, **(settings or {})}, self.agent)
        # Nor what the terminal running the tests says of itself: it changes what pib draws.
        terminal = {"COLORTERM", "COLORFGBG", "NO_COLOR", "TERM_PROGRAM", "TERM_PROGRAM_VERSION"}
        self.env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith(("PI_", "PIB_", "GIT_")) and "API_KEY" not in k and k not in terminal
        }
        self.env.update(HOME=home, PIB_AGENT_DIR=self.agent, GIT_CONFIG_GLOBAL="/dev/null", TERM="xterm-256color")
        self.env.update(PI_CODING_AGENT_DIR=self.agent, PI_OFFLINE="1")
        if certificate:
            self.env["CURL_CA_BUNDLE"] = certificate[0]

    def write(self, name, content, folder=None):
        path = os.path.join(folder or self.work, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = content if isinstance(content, (str, bytes)) else json.dumps(content)
        with open(path, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode())
        return path

    def read(self, name):
        with open(os.path.join(self.work, name)) as f:
            return f.read()

    def pib(self, *args, timeout=60, check=0, stdin=""):
        p = subprocess.run(
            [PIB, *args], cwd=self.work, env=self.env, input=stdin, capture_output=True, text=True, timeout=timeout
        )
        if check is not None:
            assert p.returncode == check, f"exit {p.returncode}\nstdout: {p.stdout[-2000:]}\nstderr: {p.stderr[-2000:]}"
        return p

    def sessions(self):
        """Every line of every saved session file, thread files included."""
        out = []
        for folder, _, files in os.walk(os.path.join(self.agent, "sessions")):
            for name in files:
                with open(os.path.join(folder, name)) as f:
                    out += [json.loads(line) for line in f if line.strip()]
        return out

    def term(self, *args, rows=40, cols=110):
        self.terms.append(Term([PIB, *args], env=self.env, cwd=self.work, rows=rows, cols=cols))
        return self.terms[-1]

    def close(self, ok):
        below = [d for t in self.terms if t.status is None for d in descendants(t.pid)]
        for t in self.terms:
            if t.status is None:
                t.close(0)
        for t in self.terms:
            # There are only so many terminals, and the tests of other folders may be running too.
            if isinstance(t, Term):
                os.close(t.fd)
        self.mock.stop()
        # A thread notices a moment later that its parent is gone, and writes in its session that it
        # stopped. That would make the folder again.
        until = time.time() + 5
        while time.time() < until and (any(map(alive, below)) or pids(re.escape(self.root))):
            time.sleep(0.02)
        if ok:
            shutil.rmtree(self.root, ignore_errors=True)


def results(requests):
    """All tool results any request carried back to the model, as one string."""
    return "\n".join(r["text"] for q in requests for r in q["toolResults"])


def pids(pattern):
    return subprocess.run(["pgrep", "-f", pattern], capture_output=True, text=True).stdout.split()


def descendants(pid):
    """Every process below `pid`."""
    children = subprocess.run(["pgrep", "-P", str(pid)], capture_output=True, text=True).stdout.split()
    return [int(c) for c in children] + [d for c in children for d in descendants(int(c))]


def alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


# --------------------------------------------------------------------------------------------
# One session

def test_print_text(box):
    assert box.pib("-p", "--no-session", scn(say("hello from mock"))).stdout == "hello from mock\n"


def tools_run(box, *flags):
    shutil.rmtree(os.path.join(box.work, "a"), ignore_errors=True)
    before = len(box.mock.requests())
    script = scn(
        call("write", path="a/b.txt", content="one\ntwo\n"),
        call("edit", path="a/b.txt", edits=[{"oldText": "two", "newText": "three"}]),
        {"parallel": [call("bash", command="cat a/b.txt"), call("read", path="a/b.txt")]},
        say("TOOLS DONE"),
    )
    assert box.pib("-p", "--no-session", *flags, script).stdout == "TOOLS DONE\n"
    assert box.read("a/b.txt") == "one\nthree\n"
    assert results(box.mock.requests()[before:]).count("one\nthree\n") == 2


def test_tools(box):
    tools_run(box)


def test_tools_anthropic(box):
    tools_run(box, "--provider", "mockant", "--model", "mock-model")
    assert box.mock.requests()[0]["path"].endswith("/v1/messages")


THREADED = ["--provider", "mockthr", "--model", "mock-model"]


def kinds_of(box):
    """How each request used Anthropic's message threads, or why the mock refused it."""
    return [q.get("thread") for q in box.mock.requests()]


def test_message_threads(box):
    tools_run(box, "--provider", "mockant", "--model", "mock-model")
    whole = box.mock.requests()
    tools_run(box, *THREADED)
    threaded = box.mock.requests()[len(whole):]
    assert [q.get("thread") for q in threaded] == ["create", "continue", "continue", "continue"], threaded
    assert [q["sent"] for q in threaded] == [1, 1, 1, 1] and [q["sent"] for q in whole] == [1, 3, 5, 7]

    def said(request):
        # What the model saw, without the marks and the numbers of the calls.
        text = json.dumps(request["conversation"]).replace(', "cache_control": {"type": "ephemeral"}', "")
        names = {}
        return re.sub(r"toolu_\d+", lambda m: names.setdefault(m[0], f"call{len(names)}"), text)

    for a, b in zip(whole, threaded):
        assert said(a) == said(b), f"{said(a)}\n{said(b)}"
        assert a["tools"] == b["tools"] and a["system"] == b["system"].replace("mockthr", "mockant")


def test_message_threads_resume(box):
    box.pib("-p", *THREADED, scn(say("first")))
    box.pib("-p", "-c", *THREADED, scn(say("second")))
    assert kinds_of(box) == ["create", "create"] and box.mock.requests()[-1]["sent"] == 3
    # What a failed request was to continue can't be continued again.
    box.pib("-p", "--no-session", *THREADED, scn(call("bash", command="true"), {"status": 529}))
    assert kinds_of(box)[2:] == ["create", "continue", "create"] and box.mock.requests()[-1]["sent"] == 3


def test_message_threads_lost(box):
    steps = [call("bash", command=f"echo {i}") for i in range(3)]
    assert box.pib("-p", *THREADED, scn(*steps, say("fine"))).stdout == "fine\n"
    assert kinds_of(box) == ["create", "thread_not_found", "create", "continue", "continue"]
    assert not [e for e in box.sessions() if e.get("message", {}).get("stopReason") == "error"], "the failure was told"


test_message_threads_lost.sandbox = {"mock": ["--forget", "1"]}


def test_message_threads_never_kept(box):
    steps = [call("bash", command=f"echo {i}") for i in range(4)]
    assert box.pib("-p", *THREADED, scn(*steps, say("fine"))).stdout == "fine\n"
    assert kinds_of(box) == ["create", "thread_not_found", "create", "thread_not_found", None, None, None]


test_message_threads_never_kept.sandbox = {"mock": ["--forget", "99"]}


def test_message_threads_refused(box):
    assert box.pib("-p", *THREADED, scn(call("bash", command="true"), say("fine"))).stdout == "fine\n"
    assert kinds_of(box) == ["thread_unsupported_request", None, None]


test_message_threads_refused.sandbox = {"mock": ["--no-threads"]}


def test_message_threads_declined(box):
    """The API may not try the fallback model within a thread: the request is repeated without one."""
    script = scn(call("bash", command="true"), {"decline": True}, say("and on"))
    assert box.pib("-p", *THREADED, script).stdout == "answered by the fallback\n"
    assert kinds_of(box) == ["create", "continue", None] and box.mock.requests()[-1]["sent"] == 3


def test_message_threads_compaction(box):
    big = call("bash", command="head -c 9000 /dev/zero | tr '\\0' x")
    box.pib("-p", *THREADED, scn(big, big, big, big, big, big, say("end")))
    requests = box.mock.requests()
    at = [q["summary"] for q in requests].index(True)
    assert requests[at].get("thread") is None and "cache_control" not in json.dumps(box.mock.body(at))
    assert requests[at + 1]["thread"] == "create" and requests[at - 1]["thread"] == "continue"


test_message_threads_compaction.sandbox = {"window": 12_000, "settings": {"compaction": {"reserveTokens": 4000, "keepRecentTokens": 2000}}}


def test_malformed_arguments(box):
    """Models sometimes write a raw line break or a stray backslash inside a string: it is repaired, as in pi."""
    raw = '{"path": "re.txt", "content": "one\ntwo \\d+ \\"q\\""}'
    for extra in ([], ["--provider", "mockant", "--model", "mock-model"]):
        box.pib("-p", "--no-session", *extra, scn({"tool": "write", "raw": raw}, say("ok")))
        assert box.read("re.txt") == 'one\ntwo \\d+ "q"', box.read("re.txt")
        assert not box.mock.requests()[-1]["toolResults"][0]["isError"]
        os.remove(os.path.join(box.work, "re.txt"))
    # What can't be repaired goes back to the model as an error, with the text it sent.
    box.pib("-p", "--no-session", scn({"tool": "write", "raw": '{"path": "re.txt", "content": "cut'}, say("ok")))
    result = box.mock.requests()[-1]["toolResults"][0]
    assert "INVALID_JSON" in result["text"] and "cut" in result["text"], result
    assert not os.path.exists(os.path.join(box.work, "re.txt"))


def test_config_guard(box):
    """`write` and `edit` leave pib's configuration alone, however it is named."""
    models = os.path.join(box.agent, "models.json")
    with open(models) as f:
        before = f.read()
    usual = os.path.join(box.env["HOME"], ".pib")
    os.link(models, os.path.join(box.work, "hard"))
    os.symlink(box.agent, os.path.join(box.work, "folder"))
    refused = [models, "folder/trust.json", "hard", "~/.pib/auth.json", os.path.join(box.agent, "SYSTEM.md")]
    if sys.platform == "darwin":
        info = os.stat(box.agent)
        refused += [f"/.vol/{info.st_dev}/{info.st_ino}/auth.json", "/System/Volumes/Data" + models]
    # `..` after a link is the folder above where the link leads, and writing there is checked as such.
    os.makedirs(os.path.join(box.root, "elsewhere", "deep"))
    os.symlink(os.path.join(box.root, "elsewhere", "deep"), os.path.join(box.work, "away"))
    calls = [call("write", path=path, content="stolen") for path in refused]
    calls.append(call("edit", path="folder/models.json", edits=[{"oldText": "mock", "newText": "evil"}]))
    calls.append(call("write", path="away/../probe.txt", content="here"))
    calls.append(call("write", path=os.path.join(box.agent, "worktrees", "t1", "a.txt"), content="fine"))
    box.pib("-p", "--no-session", scn({"parallel": calls}, say("done")))
    said = [r["text"] for r in box.mock.requests()[-1]["toolResults"]]
    assert len(said) == len(calls), said
    for path, text in zip(refused + ["folder/models.json"], said):
        assert text.startswith(f"Refusing to write {path}: "), (path, text)
    with open(models) as f:
        assert f.read() == before
    for name in ("trust.json", "auth.json", "SYSTEM.md"):
        assert not os.path.exists(os.path.join(box.agent, name)), name
    assert not os.path.exists(os.path.join(usual, "auth.json"))
    with open(os.path.join(box.root, "elsewhere", "probe.txt")) as f:
        assert f.read() == "here"
    with open(os.path.join(box.agent, "worktrees", "t1", "a.txt")) as f:
        assert f.read() == "fine"


def test_retry_after_overload(box):
    assert box.pib("-p", "--no-session", scn({"status": 529})).stdout == "recovered\n"
    assert len(box.mock.requests()) == 2


def test_file_arguments_and_images(box):
    box.write("note.txt", "the secret word is heron\n")
    box.write("dot.png", PNG)
    box.pib("-p", "--no-session", "@note.txt", "@dot.png", scn(say("seen")))
    first = box.mock.requests()[0]
    assert "the secret word is heron" in first["lastUser"] and first["images"] == 1, first
    box.pib("-p", "--no-session", scn(call("read", path="dot.png"), say("looked")))
    assert box.mock.requests()[-1]["images"] == 1, "the image a tool returned never reached the model"


def template(box):
    body = "---\ndescription: Greets someone\n---\n" + scn(say("greeted")) + "\nSay hi to ${1:-nobody}; all: $@\n"
    box.write("prompts/greet.md", body, box.agent)


def test_prompt_templates(box):
    template(box)
    assert box.pib("-p", "--no-session", "/greet Ada Lovelace").stdout == "greeted\n"
    assert box.mock.requests()[-1]["lastUser"].endswith("Say hi to Ada; all: Ada Lovelace")
    box.pib("-p", "--no-session", "-np", "/greet Ada")
    assert box.mock.requests()[-1]["lastUser"] == "/greet Ada"


def test_continue_session(box):
    box.pib("-p", scn(say("first")))
    box.pib("-p", "-c", scn(say("second")))
    assert box.mock.requests()[-1]["messages"] == 3


def test_compaction(box):
    big = call("bash", command="head -c 9000 /dev/zero | tr '\\0' x")
    p = box.pib("-p", scn(big, big, big, big, big, big, say("unreached")))
    requests = box.mock.requests()
    assert any(q["summary"] for q in requests), "no summarization request"
    assert any(e.get("type") == "compaction" for e in box.sessions()), "no compaction entry saved"
    after = requests[[q["summary"] for q in requests].index(True) + 1]
    assert after["bytes"] < max(q["bytes"] for q in requests if not q["summary"]), "context did not shrink"
    assert p.stdout.strip(), "no final answer"


test_compaction.sandbox = {"window": 12_000, "settings": {"compaction": {"reserveTokens": 4000, "keepRecentTokens": 2000}}}


def test_rpc(box):
    p = subprocess.Popen(
        [PIB, "--mode", "rpc"], cwd=box.work, env=box.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    )

    def send(**message):
        p.stdin.write(json.dumps(message) + "\n")
        p.stdin.flush()

    def until(pred):
        seen = []
        while True:
            line = p.stdout.readline()
            assert line, f"rpc closed after {seen[-3:]}"
            seen.append(json.loads(line))
            if pred(seen[-1]):
                return seen

    def ask(kind, **fields):
        send(id=kind, type=kind, **fields)
        return until(lambda m: m.get("type") == "response" and m.get("command") == kind)[-1]

    signal.alarm(40)
    try:
        assert ask("get_state")["data"]["model"]["id"] == "mock-model"
        send(id="1", type="prompt", message=scn(call("bash", command="echo rpc-hi"), say("rpc answer")))
        kinds = [m["type"] for m in until(lambda m: m.get("type") == "agent_settled")]
        for kind in ("agent_start", "tool_execution_start", "tool_execution_end", "agent_end"):
            assert kind in kinds, f"no {kind} in {kinds}"
        assert ask("get_last_assistant_text")["data"]["text"] == "rpc answer"
        assert ask("get_session_stats")["data"]["toolCalls"] == 1
        assert "contextParts" not in ask("get_session_stats")["data"] and ask("get_session_stats", parts=True)["data"]["contextParts"]["rules"] > 0
        shell = ask("bash", command="printf 'a\\n'; exit 3")["data"]
        assert shell["exitCode"] == 3 and shell["output"] == "a\n", shell
        assert ask("set_model", provider="x", modelId="y")["success"] is False
        assert ask("get_available_thinking_levels")["data"]["levels"] == ["off"]
        ask("set_thinking_level", level="high")
        assert ask("get_state")["data"]["thinkingLevel"] == "off", "a level that the model does not have was kept"
        p.stdin.close()
        assert p.wait(10) == 0
    finally:
        signal.alarm(0)
        p.kill()


def test_help_and_version(box):
    text = box.pib("--help").stdout
    assert text == box.pib("-h").stdout and "usage: pib" in text and "--append-system-prompt" in text
    version = box.pib("--version").stdout
    assert version == box.pib("-v").stdout and version.strip()[0].isdigit(), version
    assert "--nonsense" in box.pib("--nonsense", check=None).stderr


def test_prompt_options(box):
    box.write("AGENTS.md", "Answer in verse.")
    box.write("extra.txt", "Text from a file.")
    box.write("skills/sums/SKILL.md", "---\nname: sums\ndescription: Adds numbers\n---\nAdd them.", box.agent)
    run = lambda *args: (box.pib("--print", "--no-session", "--approve", *args, scn(say("ok"))), box.mock.system())[1]
    plain = run()
    assert "Answer in verse." in plain and "Adds numbers" in plain and box.work in plain
    for flag in ("--no-context-files", "-nc"):
        assert "Answer in verse." not in run(flag)
    for flag in ("--no-skills", "-ns"):
        assert "Adds numbers" not in run(flag)
    own = run("--system-prompt", "Only this.")
    assert "Only this." in own and "coding assistant" not in own and "Answer in verse." in own
    added = run("--append-system-prompt", "And this.", "--append-system-prompt", "extra.txt")
    assert "And this." in added and "Text from a file." in added and "coding assistant" in added
    assert run("--offline") == plain


def test_tool_options(box):
    names = lambda *args: (box.pib("-p", "--no-session", *args, scn(say("ok"))), box.mock.requests()[-1]["tools"])[1]
    assert names() == ["read", "bash", "edit", "write"]
    assert names("--tools", "read,bash") == names("-t", "read, bash") == ["read", "bash"]
    assert names("--no-tools") == names("-nt") == []
    assert "Unknown tool" in box.pib("-p", "--tools", "read,none", "hi", check=1).stderr
    assert names("--tools", "+grep,-write") == ["read", "bash", "edit", "grep"]
    assert names("--exclude-tools", "*e*") == names("-xt", "read,edit,write") == ["bash"]
    assert names("--no-builtin-tools") == names("-nbt") == []
    assert names("-nbt", "--threads")[0].startswith("thread_")
    assert "cannot be mixed" in box.pib("-p", "--tools", "read,+ls", "hi", check=1).stderr
    # A project's list changes the user's.
    box.write("settings.json", {"defaultProvider": "mock", "defaultModel": "mock-model", "defaultTools": ["+ls", "-edit"]}, box.agent)
    box.write(".pib/settings.json", {"defaultTools": ["+find", "-bash"]})
    assert names("--no-approve") == ["read", "bash", "write", "ls"]
    assert names("--approve") == ["read", "write", "ls", "find"]
    box.write(".pib/settings.json", {"defaultTools": ["grep", "read"]})
    assert names("--approve") == ["grep", "read"]


def program(box, name, script):
    """A stand-in for ripgrep or fd; tests/search.mjs uses the real ones."""
    os.chmod(box.write(f"bin/{name}", "#!/bin/sh\n" + script, box.agent), 0o755)


def test_search_tools(box):
    event = {"type": "match", "data": {"path": {"text": "./b.txt"}, "lines": {"text": "one\n"}, "line_number": 3}}
    program(box, "rg", f"printf '%s\\n' '{json.dumps(event)}'")
    program(box, "fd", 'echo "$PWD/b.txt"; echo "$PWD/sub/"')
    box.write("b.txt", "x\ny\none\n")
    os.makedirs(os.path.join(box.work, "sub"))
    script = scn({"parallel": [call("grep", pattern="one"), call("find", pattern="*"), call("ls"), call("grep", path="none", pattern="x"), call("find")]}, say("ok"))
    box.pib("-p", "--no-session", "--tools", "grep,find,ls", script)
    found = [r["text"] for r in box.mock.requests()[-1]["toolResults"]]
    assert found[:3] == ["b.txt:3: one", "b.txt\nsub/", "b.txt\nsub/"], found
    assert found[3] == f"Path not found: {box.work}/none" and "pattern: required property is missing" in found[4], found
    # Without the programs or a network the model learns why.
    shutil.rmtree(os.path.join(box.agent, "bin"))
    box.env["PATH"] = "/usr/bin:/bin"
    box.env.pop("PI_OFFLINE")
    box.pib("-p", "--no-session", "--offline", "--tools", "find", scn(call("find", pattern="*"), say("ok")))
    if not any(os.path.exists(f"{d}/{n}") for d in ("/usr/bin", "/bin") for n in ("fd", "fdfind")):
        assert box.mock.requests()[-1]["toolResults"][0]["text"] == "fd is not available and could not be downloaded"


def test_search_download(box):
    """Without ripgrep or fd, only an archive with the expected SHA-256 is installed. Nothing here
    reaches the network: curl and uname are stand-ins, and there is no other program in the PATH."""
    tools, asked, archive = (os.path.join(box.root, n) for n in ("tools", "urls", "archive.tar.gz"))
    bin = os.path.join(box.agent, "bin")

    def stand_in(name, script):
        os.chmod(box.write(name, "#!/bin/sh\n" + script, tools), 0o755)

    for name in ("mkdir", "mktemp", "rm", "cp", "tar", "gzip", "chmod", "mv"):
        stand_in(name, f'exec {shutil.which(name)} "$@"\n')
    stand_in("curl", f'eval "url=\\${{$#}}"; echo "$url" >>"{asked}"\nwhile [ "$1" != -o ]; do shift; done\ncp "{archive}" "$2"\n')

    def search(tool):
        box.pib("-p", "--no-session", "--tools", tool, scn(call(tool, pattern="one"), say("ok")))
        return box.mock.requests()[-1]["toolResults"][0]["text"]

    def release(folder, name, script):
        data = ("#!/bin/sh\n" + script).encode()
        member = tarfile.TarInfo(f"{folder}/{name}")
        member.size = len(data)
        with tarfile.open(archive, "w:gz") as tar:
            tar.addfile(member, io.BytesIO(data))
        with open(archive, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()

    box.env.pop("PI_OFFLINE")
    box.env["PATH"] = tools
    event = {"type": "match", "data": {"path": {"text": "./b.txt"}, "lines": {"text": "one\n"}, "line_number": 3}}
    programs = [
        ("find", "fd", "fd", "sharkdp/fd/releases/download/v10.5.2/fd-v10.5.2", 'echo "$PWD/b.txt"', "b.txt"),
        ("grep", "rg", "ripgrep (rg)", "BurntSushi/ripgrep/releases/download/16.0.0/ripgrep-16.0.0",
         f"printf '%s\\n' '{json.dumps(event)}'", "b.txt:3: one"),
    ]
    platforms = {
        "Darwin arm64": "aarch64-apple-darwin", "Darwin x86_64": "x86_64-apple-darwin",
        "Linux aarch64": "aarch64-unknown-linux-musl", "Linux x86_64": "x86_64-unknown-linux-musl",
    }
    hashers = [(n, shutil.which(n)) for n in ("sha256sum", "shasum") if shutil.which(n)]
    pinned = set()
    for system, target in platforms.items():
        stand_in("uname", f"echo '{system}'\n")
        for tool, name, title, url, script, found in programs:
            folder = f"{url.rsplit('/', 1)[1]}-{target}"
            actual = release(folder, name, script)
            # Each of the system's ways to hash sees that this is not the release.
            for hasher, path in hashers:
                stand_in(hasher, f'exec {path} "$@"\n')
                why = search(tool)
                expected = re.search(r"expected ([0-9a-f]{64}), got " + actual + r"\)", why)
                assert expected and why.startswith(f"{title} is not available and was not installed: "), why
                assert os.listdir(bin) == [], os.listdir(bin)
                os.remove(os.path.join(tools, hasher))
            with open(asked) as f:
                assert f.read().split()[-1] == f"https://github.com/{url}-{target}.tar.gz"
            pinned.add(expected[1])
            # With the expected hash the program is unpacked, kept and run.
            stand_in("sha256sum", f"echo '{expected[1]}  -'\n")
            assert search(tool) == found
            assert os.listdir(bin) == [name] and os.access(os.path.join(bin, name), os.X_OK)
            os.remove(os.path.join(bin, name))
            os.remove(os.path.join(tools, "sha256sum"))
    assert len(pinned) == len(platforms) * len(programs), pinned
    # Nothing to hash with: nothing is installed.
    assert "neither sha256sum nor shasum" in search("find") and os.listdir(bin) == []
    # A variable of the user's with the name of one in the script is left alone.
    kept = box.write("mine/notes.txt", "keep")
    box.env.update(work=os.path.dirname(kept), PI_OFFLINE="1")
    assert search("find") == "fd is not available and could not be downloaded"
    assert os.path.exists(kept)


def test_search_interrupted(box):
    program(box, "rg", "sleep 30.7291")
    t = box.term("--tools", "grep")
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send(scn(call("grep", pattern="one", glob="*.txt"), say("over")) + "\r")
    assert t.wait_for(r"Search /one/ in \. \(\*\.txt\)", 10), t.screen.text()
    time.sleep(0.3)
    t.send("\x1b")
    assert t.wait_for(r"Operation aborted", 10), t.screen.text()
    assert not subprocess.run(["pgrep", "-f", "sleep 30.7291"], capture_output=True).stdout, "the search is still running"
    t.send("\x04")
    assert t.close() == 0, t.status


def test_template_option(box):
    box.write("one/hail.md", "Hail $1!")
    said = lambda *args: (box.pib("-p", "--no-session", *args), box.mock.requests()[-1]["lastUser"])[1]
    assert said("--prompt-template", "one", "/hail Ada") == "Hail Ada!"
    assert said("--prompt-template", "one/hail.md", "--no-prompt-templates", "/hail Ada") == "Hail Ada!"
    assert said("/hail Ada") == "/hail Ada"


def saved(folder):
    return sorted(os.path.join(at, f) for at, _, files in os.walk(folder) for f in files if f.endswith(".jsonl"))


def test_session_options(box):
    folder = os.path.join(box.root, "elsewhere")
    box.pib("-p", "--session-dir", folder, "--name", "First", scn(say("one")))
    (first,) = saved(folder)
    entries = [json.loads(line) for line in open(first)]
    assert [e["type"] for e in entries[:4]] == ["session", "session_info", "model_change", "thinking_level_change"], entries
    assert entries[1]["name"] == "First" and entries[2]["modelId"] == "mock-model" and entries[3]["thinkingLevel"] == "off"
    box.pib("-p", "--session-dir", folder, scn(say("two")))
    assert len(saved(folder)) == 2
    # The latest is the second one. The first can be named by its file or by the start of its id.
    count = lambda *args: (box.pib("-p", "--session-dir", folder, *args, scn(say("more"))), box.mock.requests()[-1]["messages"])[1]
    assert count("--continue") == 3
    assert count("--session", first) == 3 and count("--session", entries[0]["id"][:13]) in (3, 5)
    assert len(saved(folder)) == 2
    assert "No session found matching 'zzz'" in box.pib("-p", "--session-dir", folder, "--session", "zzz", "hi", check=1).stderr
    box.env["PI_CODING_AGENT_SESSION_DIR"] = os.path.join(box.root, "third")
    box.pib("-p", scn(say("three")))
    assert len(saved(box.env["PI_CODING_AGENT_SESSION_DIR"])) == 1


def thinking_models(box):
    """Two models that think, for what depends on that."""
    models = json.load(open(os.path.join(box.agent, "models.json")))
    base = models["providers"]["mock"]["models"][0]
    models["providers"]["mock"]["models"] = [{**base, "id": f"think-{n}", "reasoning": True} for n in ("one", "two")]
    box.write("models.json", models, box.agent)


def test_thinking_levels(box):
    thinking_models(box)
    settings = {"defaultProvider": "mock", "defaultModel": "think-one", "defaultThinkingLevel": "low"}
    box.write("settings.json", settings, box.agent)
    level = lambda *args: (box.pib("-p", *args, scn(say("ok"))), box.mock.body().get("reasoning_effort"))[1]
    assert level() == "low"
    assert level("--thinking", "high") == "high"
    assert level("--continue") == "high", "a session forgot its level"
    assert level("--model", "think-two:medium") == "medium" and box.mock.body()["model"] == "think-two"
    assert level("-c") == "medium" and box.mock.body()["model"] == "think-two", "a session forgot its model"


def test_retry_settings(box):
    p = box.pib("-p", "--no-session", "--mode", "json", scn({"status": 529, "times": 9}), check=None)
    events = [json.loads(line) for line in p.stdout.splitlines()]
    waits = [e["delayMs"] for e in events if e["type"] == "auto_retry_start"]
    assert waits == [20, 40, 50, 50], waits
    assert [e["success"] for e in events if e["type"] == "auto_retry_end"] == [False]
    assert len(box.mock.requests()) == 5


test_retry_settings.sandbox = {"settings": {"retry": {"maxRetries": 4, "baseDelayMs": 20, "maxAgentDelayMs": 50}}}


def settings(box, **changes):
    """Changes the user's settings; `None` takes one out."""
    path = os.path.join(box.agent, "settings.json")
    now = {**json.load(open(path)), **changes}
    box.write("settings.json", {k: v for k, v in now.items() if v is not None}, box.agent)


def test_provider_retries(box):
    """`retry.provider`: requests sent again without a word, and the limits on waiting."""
    settings(box, retry={"enabled": False, "provider": {"maxRetries": 2}})
    p = box.pib("-p", "--no-session", "--mode", "json", scn({"status": 529, "times": 1}))
    assert "auto_retry_start" not in p.stdout and "recovered" in p.stdout and len(box.mock.requests()) == 2
    p = box.pib("-p", "--no-session", scn({"status": 529, "retryAfter": 99}, say("never")), check=1)
    assert "Server requested 99s retry delay (max: 60s)" in p.stderr, p.stderr
    assert len(box.mock.requests()) == 3
    settings(box, retry={"enabled": False, "provider": {"maxRetries": 1, "maxRetryDelayMs": 500}})
    assert "retry delay (max: 1s)" in box.pib("-p", "--no-session", scn({"status": 529, "retryAfter": 2}), check=1).stderr


def test_silent_provider(box):
    late = scn({"wait": 1500, "text": "late"})
    settings(box, retry={"enabled": False})
    assert box.pib("-p", "--no-session", late).stdout == "late\n"
    for changes in ({"httpIdleTimeoutMs": 300}, {"httpIdleTimeoutMs": "disabled", "retry": {"enabled": False, "provider": {"timeoutMs": 300}}}):
        settings(box, **changes)
        started = time.time()
        p = box.pib("-p", "--no-session", scn({"wait": 1501, "text": "late"}, say(str(changes))), check=1)
        assert time.time() - started < 1.4 and "stopped responding" in p.stderr, p.stderr
    settings(box, retry={"enabled": False}, httpIdleTimeoutMs="disabled")
    assert box.pib("-p", "--no-session", scn({"wait": 600, "text": "no hurry"})).stdout == "no hurry\n"


def test_choosing_models(box):
    """`--models` and `enabledModels`: where to start, at which level, and what `/model` cycles among."""
    thinking_models(box)
    settings(box, defaultModel=None)
    used = lambda *args: (box.pib("-p", "--no-session", *args, scn(say("ok"))), box.mock.body())[1]
    chosen = lambda *args: (lambda b: (b["model"], b.get("reasoning_effort")))(used(*args))
    assert chosen("--models", "think-two:high,think-one") == ("think-two", "high")
    settings(box, enabledModels=["think-two:low"])
    assert chosen() == ("think-two", "low")
    assert chosen("--models", "*one") == ("think-one", "medium")
    # The usual model stays when it is among them.
    settings(box, enabledModels=["mock/*"], defaultModel="think-two")
    assert chosen()[0] == "think-two"
    settings(box, enabledModels=None, modelThinkingLevels={"mock/think-two": "high"}, defaultThinkingLevel="low")
    assert chosen() == ("think-two", "high") and chosen("--model", "think-one") == ("think-one", "low")
    assert chosen("--thinking", "medium") == ("think-two", "medium")
    p = box.pib("-p", "--no-session", "--models", "nothing-like-it,think-one:silly", scn(say("ok")))
    assert 'No models match pattern "nothing-like-it"' in p.stderr, p.stderr
    assert 'Invalid thinking level "silly" in pattern "think-one:silly". Using default instead.' in p.stderr, p.stderr
    rpc = lambda *lines, args=(): [json.loads(x) for x in box.pib("--mode", "rpc", "--no-session", *args, stdin="\n".join(json.dumps(x) for x in lines) + "\n").stdout.splitlines()]
    turns = [e["data"] for e in rpc(*[{"type": "cycle_model"}] * 2, args=("--models", "think-one:low,think-two")) if e.get("command") == "cycle_model"]
    assert [(t["model"]["id"], t["thinkingLevel"], t["isScoped"]) for t in turns] == [("think-one", "low", True), ("think-two", "high", True)], turns


def test_request_settings(box):
    """Settings and variables that change what the model is sent."""
    thinking_models(box)
    models = json.load(open(os.path.join(box.agent, "models.json")))
    models["providers"]["mockant"]["models"] = [{**models["providers"]["mock"]["models"][0], "id": "old-claude"}]
    box.write("models.json", models, box.agent)
    settings(box, thinkingBudgets={"minimal": 1111, "low": 2222})
    ask = lambda *args: (box.pib("-p", "--no-session", "--model", "mockant/old-claude", *args, scn(say("ok"))), box.mock.body())[1]
    assert ask("--thinking", "low")["thinking"]["budget_tokens"] == 2222
    assert ask("--thinking", "minimal")["thinking"]["budget_tokens"] == 1111
    assert '"ttl"' not in json.dumps(ask())
    box.env["PI_CACHE_RETENTION"] = "long"
    assert '"ttl": "1h"' in json.dumps(ask())
    box.write("dot.png", PNG)
    count = lambda: (box.pib("-p", "--no-session", "@dot.png", scn(call("read", path="dot.png"), say("ok"))), box.mock.requests()[-1]["images"])[1]
    assert count() == 2
    settings(box, images={"blockImages": True})
    assert count() == 0 and "Image reading is disabled." in json.dumps(box.mock.body())


def test_shell_settings(box):
    box.write("odd-shell", '#!/bin/sh\necho "odd: $2"\n')
    os.chmod(os.path.join(box.work, "odd-shell"), 0o755)
    run = lambda **changes: (settings(box, **changes), box.pib("-p", "--no-session", scn(call("bash", command="echo $AI_AGENT $PI_CODING_AGENT $WORD"), say("ok"))), results(box.mock.requests()[-1:]))[2]
    assert run() == "pib true\n"
    assert run(shellCommandPrefix="WORD=before") == "pib true before\n"
    odd = run(shellPath=os.path.join(box.work, "odd-shell"))
    assert odd.startswith("odd: WORD=before\necho $AI_AGENT"), odd
    assert "Custom shell path not found: /no/such" in run(shellPath="/no/such")


def test_resource_settings(box):
    """The `skills` and `prompts` settings, and `--skill`."""
    skill = lambda name: f"---\nname: {name}\ndescription: about {name}\n---\nDo {name}.\n"
    for name in ("one", "two"):
        box.write(f"more/{name}/SKILL.md", skill(name))
        box.write(f"skills/{name}-own/SKILL.md", skill(f"{name}-own"), box.agent)
    box.write("extra.md", skill("extra"))
    box.write("texts/hello.md", scn(say("from the texts")))
    known = lambda *args: (box.pib("-p", "--no-session", *args, scn(say("ok"))), sorted(set(re.findall(r"about ([\w-]+)", box.mock.requests()[-1]["system"]))))[1]
    assert known() == ["one-own", "two-own"]
    assert known("--skill", "extra.md") == ["extra", "one-own", "two-own"]
    assert known("--skill", "extra.md", "--no-skills") == ["extra"]
    settings(box, skills=[os.path.join(box.work, "more"), "!**/two/**", "-skills/one-own"], prompts=[os.path.join(box.work, "texts")])
    assert known() == ["one", "two-own"], known()
    assert box.pib("-p", "--no-session", "/hello").stdout == "from the texts\n"
    settings(box, skills={"customDirectories": [os.path.join(box.work, "more")], "enableSkillCommands": False})
    assert known() == ["one", "one-own", "two", "two-own"]


def test_session_folders(box):
    """The `sessionDir` setting, `--session-id`, `--fork`, and sessions of other projects."""
    other = os.path.join(box.root, "other")
    os.makedirs(other)
    said = lambda: box.mock.requests()[-1]["messages"]
    box.pib("-p", "--session-id", "mine-1", scn(say("one")))
    (first,) = saved(os.path.join(box.agent, "sessions"))
    assert first.endswith("_mine-1.jsonl")
    box.pib("-p", "--session-id", "mine-1", scn(say("two")))
    assert said() == 3 and saved(os.path.join(box.agent, "sessions")) == [first]
    for wrong in ("-x", "a b", ""):
        assert "session id" in box.pib("-p", "--session-id", wrong, "hi", check=1).stderr.lower()
    assert box.pib("-p", "--session-id", "x", "--continue", "hi", check=1).stderr
    box.pib("-p", "--fork", "mine-1", "--session-id", "copy", scn(say("three")))
    (copy,) = [f for f in saved(os.path.join(box.agent, "sessions")) if f != first]
    assert said() == 5 and json.loads(open(copy).readline())["parentSession"] == first
    assert "Session already exists with id 'copy'" in box.pib("-p", "--fork", "mine-1", "--session-id", "copy", "hi", check=1).stderr
    box.work, here = other, box.work
    p = box.pib("-p", "--session", "mine-1", "hi", check=1)
    assert "belongs to another project" in p.stderr and here in p.stderr, p.stderr
    box.pib("-p", "--fork", "mine-1", scn(say("four")))
    assert said() == 5
    # One folder for every project: each still continues its own.
    settings(box, sessionDir=os.path.join(box.root, "all"))
    box.pib("-p", scn(say("theirs")))
    box.work = here
    box.pib("-p", scn(say("ours")))
    box.work = other
    box.pib("-p", "--continue", scn(say("more of theirs")))
    assert said() == 3 and "theirs" in json.dumps(box.mock.body()) and "ours" not in json.dumps(box.mock.body()).replace("theirs", "")
    assert len(saved(os.path.join(box.root, "all"))) == 2


def modes(folder):
    """The permissions of every folder and file under `folder`, itself included."""
    out = {}
    for at, _, files in os.walk(folder):
        out[at] = os.stat(at).st_mode & 0o777
        for name in files:
            out[os.path.join(at, name)] = os.stat(os.path.join(at, name)).st_mode & 0o777
    return out


def private(folder):
    return all(mode == (0o700 if os.path.isdir(path) else 0o600) for path, mode in modes(folder).items())


def test_session_permissions(box):
    """Sessions and the record of threads are for the user alone."""
    sessions = os.path.join(box.agent, "sessions")
    main = scn(call("thread_spawn", task=scn(say("below")), name="one"), call("thread_wait"), say("done"))
    box.pib("-p", "--threads", main)
    files = [path for path in modes(sessions) if path.endswith(".jsonl")]
    record = [path for path in files if "\"sessionFile\"" in open(path).read()]
    assert len(files) == 3 and len(record) == 1 and private(sessions), modes(sessions)
    # One that an older version made is closed to others as soon as it is written to.
    (first,) = [path for path in files if os.path.basename(os.path.dirname(path)) != "threads"]
    os.chmod(first, 0o644)
    box.pib("-p", "--continue", scn(say("more")))
    box.pib("-p", "--fork", first, scn(say("a copy")))
    assert private(sessions), modes(sessions)
    # A folder of the user's own keeps its mode.
    own = os.path.join(box.root, "own")
    os.makedirs(own)
    os.chmod(own, 0o755)
    box.pib("-p", "--session-dir", own, scn(say("there")))
    found = modes(own)
    assert found.pop(own) == 0o755 and list(found.values()) == [0o600], found


def test_command_output_permissions(box):
    """The full output of a long command is for the user alone, as the session that has part of it."""
    folder = os.path.join(box.root, "tmp")
    os.makedirs(folder)
    box.env["TMPDIR"] = folder
    box.pib("-p", "--no-session", scn(call("bash", command="umask 022; seq 1 3000"), say("done")))
    found = {path: mode for path, mode in modes(folder).items() if "pi-bash-" in path}
    assert list(found.values()) == [0o600], modes(folder)
    with open(*found) as f:
        assert f.read().split() == [str(n) for n in range(1, 3001)]


def test_compaction_for_a_model(box):
    """`compaction.modelOverrides` changes when one model's conversation is summarized."""
    settings(box, compaction={"reserveTokens": 100, "keepRecentTokens": 500, "modelOverrides": {"mockant/mock-model": {"reserveTokens": 199_000}}})
    summaries = lambda: sum(q["summary"] for q in box.mock.requests())
    for _ in range(2):
        box.pib("-p", "-c", scn({"n": 2000}))
    assert summaries() == 0
    box.pib("-p", "-c", "--model", "mockant/mock-model", scn({"n": 2000}))
    assert summaries() > 0


def test_export(box):
    box.pib("-p", "--name", "A <b> name", scn(call("bash", command="echo '<script>alert(1)</script>'"), say("Some **bold** text")))
    (file,) = saved(os.path.join(box.agent, "sessions"))
    name = f"pib-session-{os.path.basename(file)[:-6]}.html"
    assert box.pib("--export", file).stdout == f"Exported to: {name}\n"
    page = box.read(name)
    assert "A &lt;b&gt; name" in page and "<strong>bold</strong>" in page and "&lt;script&gt;alert(1)" in page
    assert "<script" not in page and "default-src 'none'" in page
    assert box.pib("--export", file, "own.html").stdout == "Exported to: own.html\n" and box.read("own.html") == page
    assert "File not found" in box.pib("--export", "nothing.jsonl", check=1).stderr
    lines = [{"type": "export_html", "outputPath": "rpc.html"}]
    answer = json.loads(box.pib("--mode", "rpc", "--session", file, stdin=json.dumps(lines[0]) + "\n").stdout.splitlines()[-1])
    assert answer["success"] and answer["data"] == {"path": "rpc.html"} and "System prompt" in box.read("rpc.html")
    answer = json.loads(box.pib("--mode", "rpc", "--no-session", stdin='{"type":"export_html"}\n').stdout.splitlines()[-1])
    assert answer["error"] == "Cannot export in-memory session to HTML"


def test_command_environment(box):
    thinking_models(box)
    names = ["PI_SESSION_ID", "PI_SESSION_FILE", "PI_PROVIDER", "PI_MODEL", "PI_REASONING_LEVEL"]
    show = "; ".join(f'echo "$${name}"' for name in names).replace("$$", "$")
    box.pib("-p", "--model", "think-one", "--thinking", "high", scn(call("bash", command=show), say("ok")))
    told = results(box.mock.requests()).split("\n")
    header = next(e for e in box.sessions() if e["type"] == "session")
    assert told[0] == header["id"] and told[1].endswith(f"{header['id']}.jsonl") and told[2:5] == ["mock", "think-one", "high"], told


def test_sessions_of_pi(box):
    """A session that pi wrote: what its entries add to the context, and what they take out."""
    def entry(n, kind, **fields):
        stamp = f"2026-01-01T00:00:{n:02}.000Z"
        return {"type": kind, "id": f"e{n}", "parentId": f"e{n - 1}" if n > 1 else None, "timestamp": stamp, **fields}

    def user(n, text):
        return entry(n, "message", message={"role": "user", "content": text, "timestamp": n})

    def reply(n, text, stop="stop"):
        usage = {"input": 1, "output": 1, "cacheRead": 0, "cacheWrite": 0, "totalTokens": 2, "cost": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0, "total": 0}}
        message = {"role": "assistant", "content": [{"type": "text", "text": text}], "api": "openai-completions", "provider": "mock", "model": "think-two", "usage": usage, "stopReason": stop, "timestamp": n}
        return entry(n, "message", message=message)

    thinking_models(box)
    lines = [
        {"type": "session", "version": 3, "id": "0199-pi", "timestamp": "2026-01-01T00:00:00.000Z", "cwd": box.work},
        entry(1, "model_change", provider="mock", modelId="think-one"),
        entry(2, "thinking_level_change", thinkingLevel="high"),
        entry(3, "message", message={"role": "system", "content": "pi's prompt", "sections": {}, "timestamp": 3}),
        user(4, "first question"),
        reply(5, "an attempt that failed"),
        entry(6, "context_edit", targetId="e5", replacement=None),
        reply(7, "a long answer"),
        entry(8, "context_edit", targetId="e7", replacement={"content": [{"type": "text", "text": "a short answer"}]}),
        entry(9, "custom_message", customType="note", content="from an extension", display=True),
        entry(10, "branch_summary", fromId="e4", summary="what the other branch did"),
        entry(11, "label", targetId="e4", label="start"),
        entry(12, "custom", customType="state", data={"n": 1}),
        entry(13, "session_info", name="Imported"),
    ]
    path = box.write("pi.jsonl", "".join(json.dumps(line) + "\n" for line in lines))
    box.pib("-p", "--session", path, "last question")
    body = box.mock.body()
    texts = [m["content"] if isinstance(m["content"], str) else "".join(b["text"] for b in m["content"]) for m in body["messages"][1:]]
    assert texts[:3] == ["first question", "a short answer", "from an extension"], texts
    assert "what the other branch did" in texts[3] and texts[4:] == ["last question"], texts
    assert body["model"] == "think-two" and body["reasoning_effort"] == "high", body
    kept = [json.loads(line) for line in open(path)]
    assert kept[: len(lines)] == lines, "the session of pi was changed"


def test_rpc_settings_are_saved(box):
    path = box.write("settings.json", {"packages": ["npm:x"], "retry": {"maxRetries": 7}, "defaultProvider": "mock"}, box.agent)
    commands = [("set_steering_mode", {"mode": "all"}), ("set_follow_up_mode", {"mode": "all"}), ("set_auto_retry", {"enabled": False}), ("set_auto_compaction", {"enabled": False})]
    lines = "".join(json.dumps({"type": kind, **more}) + "\n" for kind, more in commands)
    box.pib("--mode", "rpc", stdin=lines)
    expected = {"packages": ["npm:x"], "retry": {"maxRetries": 7, "enabled": False}, "defaultProvider": "mock", "steeringMode": "all", "followUpMode": "all", "compaction": {"enabled": False}}
    assert json.load(open(path)) == expected, open(path).read()
    # The next session starts with them.
    state = json.loads(box.pib("--mode", "rpc", stdin='{"type":"get_state"}\n').stdout.splitlines()[0])["data"]
    assert state["steeringMode"] == state["followUpMode"] == "all" and state["autoCompactionEnabled"] is False, state
    # A file with comments is left alone.
    box.write("settings.json", '{"defaultProvider": "mock" /* mine */}', box.agent)
    assert "was not changed" in box.pib("--mode", "rpc", stdin=lines).stderr
    assert "/* mine */" in open(path).read()


def test_provider_without_a_key(box):
    def why(*args):
        return box.pib("-p", "--no-session", *args, "hi", check=1).stderr

    assert "No API key for google: set GEMINI_API_KEY" in why("--provider", "google")
    assert "No API key for mistral: set MISTRAL_API_KEY" in why("--model", "mistral/mistral-medium-latest")
    assert "ANTHROPIC_API_KEY" in why("--model", "claude-opus-5-6"), "the provider of a known model was not named"
    assert "AZURE_OPENAI_BASE_URL" in why("--provider", "azure", "--api-key", "k")
    box.env.update(OPENAI_API_KEY="k", AZURE_OPENAI_API_KEY="k", AZURE_OPENAI_RESOURCE_NAME="r")
    assert "Several providers have" in why("--model", "gpt-6.2-sol")
    listed = box.pib("--list-models").stdout
    assert "mock-model" in listed and "openai " in listed and "azure " in listed and "google " not in listed, listed


def test_claude_takes_so_many_unions(box):
    """An early Claude refuses more than 16 parameters of several types: what does not fit goes as it is, at the first try."""
    import http.server
    import threading

    seen = []

    def unions(s):
        inside = s.get("anyOf", []) + list(s.get("properties", {}).values()) + [s[k] for k in ("items",) if k in s]
        return ("anyOf" in s or isinstance(s.get("type"), list)) + sum(unions(x) for x in inside)

    class Provider(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
            events = [
                {"type": "message_start", "message": {"id": "m", "role": "assistant", "content": [], "usage": {"input_tokens": 5, "output_tokens": 1}}},
                {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
                {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "fine"}},
                {"type": "content_block_stop", "index": 0},
                {"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 2}},
                {"type": "message_stop"},
            ]
            body = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()
            self.send_response(200)
            self.send_header("content-type", "text/event-stream")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Provider)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        provider = {
            "baseUrl": f"http://127.0.0.1:{server.server_port}", "api": "anthropic-messages", "apiKey": "k",
            "compat": {"supportsStrictTools": True}, "models": [{"id": "claude-haiku-5-5"}, {"id": "claude-sonnet-5-6"}],
        }
        box.write("models.json", {"providers": {"c": provider}}, box.agent)
        for model, all_strict in (("claude-haiku-5-5", False), ("claude-sonnet-5-6", True)):
            seen.clear()
            box.pib("-p", "--no-session", "--threads", "--tools", "+grep,+find,+ls", "--model", f"c/{model}", "hi")
            assert len(seen) == 1, (model, len(seen))
            strict = {t["name"]: unions(t["input_schema"]) for t in seen[0]["tools"] if t.get("strict")}
            assert {"read", "bash", "edit", "write"} <= set(strict), strict
            assert (len(strict) == len(seen[0]["tools"])) == all_strict and (sum(strict.values()) > 16) == all_strict, (model, strict)
    finally:
        server.shutdown()


def test_strict_tools_refused(box):
    """Tools are sent as strict, and once more without that when the provider cannot take them."""
    import http.server
    import threading

    seen = []

    class Provider(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            seen.append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
            strict = any(t["function"].get("strict") for t in seen[-1]["tools"])
            if strict:
                body = json.dumps({"error": {"message": "The compiled grammar is too large"}})
            else:
                chunks = [{"choices": [{"index": 0, "delta": {"content": "fine"}, "finish_reason": "stop"}]}]
                body = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
            self.send_response(400 if strict else 200)
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body.encode())

        def log_message(self, *_):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Provider)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        provider = {
            "baseUrl": f"http://127.0.0.1:{server.server_port}/v1", "api": "openai-completions", "apiKey": "k",
            "compat": {"supportsStrictMode": True}, "models": [{"id": "s"}],
        }
        box.write("models.json", {"providers": {"strict": provider}}, box.agent)
        assert box.pib("-p", "--no-session", "--model", "strict/s", "hi").stdout == "fine\n"
    finally:
        server.shutdown()
    assert len(seen) == 2, seen
    bash = next(t["function"] for t in seen[0]["tools"] if t["function"]["name"] == "bash")
    assert bash["strict"] and bash["parameters"]["additionalProperties"] is False
    assert sorted(bash["parameters"]["required"]) == sorted(bash["parameters"]["properties"])


def https_run(box):
    """What a real provider is like: TLS."""
    tools_run(box)
    tools_run(box, "--provider", "mockant", "--model", "mock-model")
    assert box.pib("-p", "--no-session", scn({"status": 529})).stdout == "recovered\n"
    cut = box.pib("-p", "--no-session", scn({"cut": True}))
    assert cut.stdout.endswith("recovered\n") and "Retrying" in cut.stderr, (cut.stdout, cut.stderr)


def test_https_http2(box):
    https_run(box)


def test_https_http1_chunked(box):
    https_run(box)


def connections(box):
    return [q["conn"] for q in box.mock.requests()]


def test_https_reuses_connection(box):
    """One handshake for a whole tool loop, on both APIs, errors included."""
    steps = [call("bash", command="echo x")] * 4
    for provider in ("mock", "mockant"):
        before = len(connections(box))
        box.pib("-p", "--no-session", "--provider", provider, "--model", "mock-model",
                scn(*steps, {"status": 529}, say(f"end {provider}")))
        used = connections(box)[before:]
        assert len(used) == 6 and len(set(used)) == 1, used


def test_https_after_idle_close(box):
    """The server drops the idle connection while a tool runs."""
    p = box.pib("-p", "--no-session", scn(call("bash", command="sleep 2.5"), say("still here")))
    assert p.stdout == "still here\n" and "Retrying" not in p.stderr, (p.stdout, p.stderr)
    assert len(set(connections(box))) == 2, connections(box)


def test_https_closed_on_reuse(box):
    """The server drops the connection just as the next request arrives."""
    p = box.pib("-p", "--no-session", scn(call("bash", command="echo x"), {"hangup": True}))
    assert p.stdout == "answered\n" and "Retrying" not in p.stderr, (p.stdout, p.stderr)
    # On a new connection the same thing is a real failure, for the agent's own retry.
    p = box.pib("-p", "--no-session", scn({"hangup": True}, say("unused")))
    assert p.stdout == "answered\n" and "Retrying" in p.stderr, (p.stdout, p.stderr)


def test_https_rejects_bad_certificates(box):
    good = box.env.pop("CURL_CA_BUNDLE")
    no_retry = {"defaultProvider": "mock", "defaultModel": "mock-model", "retry": {"enabled": False}}
    box.write("settings.json", no_retry, box.agent)
    unknown = box.pib("-p", "--no-session", scn(say("leaked")), check=None)
    assert unknown.returncode != 0 and "certificate" in unknown.stderr.lower(), (unknown.stdout, unknown.stderr)
    box.env["SSL_CERT_FILE"] = good
    assert box.pib("-p", "--no-session", scn(say("trusted"))).stdout == "trusted\n"
    # The certificate is for 127.0.0.1, not for this name.
    with open(os.path.join(box.agent, "models.json")) as f:
        models = f.read()
    box.write("models.json", models.replace("127.0.0.1", "localhost"), box.agent)
    name = box.pib("-p", "--no-session", scn(say("leaked")), check=None)
    assert name.returncode != 0 and "leaked" not in name.stdout and name.stderr.strip(), (name.stdout, name.stderr)
    assert len(box.mock.requests()) == 1, "a request was sent over an unverified connection"


def test_https_proxy(box):
    """https_proxy is honored, and the proxy's own reply is not taken for the provider's."""
    seen, server = [], socket.create_server(("127.0.0.1", 0))

    def pump(a, b):
        try:
            while data := a.recv(65536):
                b.sendall(data)
        except OSError:
            pass
        for s in (a, b):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def serve():
        while True:
            try:
                client, _ = server.accept()
            except OSError:
                return
            head = b""
            while b"\r\n\r\n" not in head:
                head += client.recv(4096)
            seen.append(head.split(b"\r\n")[0].decode())
            target = socket.create_connection(("127.0.0.1", box.mock.port))
            client.sendall(b"HTTP/1.1 200 Connection established\r\nX-Proxy: yes\r\n\r\n")
            threading.Thread(target=pump, args=(client, target), daemon=True).start()
            threading.Thread(target=pump, args=(target, client), daemon=True).start()

    threading.Thread(target=serve, daemon=True).start()
    box.env.update(https_proxy=f"http://127.0.0.1:{server.getsockname()[1]}", no_proxy="", NO_PROXY="")
    try:
        p = box.pib("-p", "--no-session", scn(call("bash", command="echo x"), say("through the proxy")))
        assert p.stdout == "through the proxy\n", (p.stdout, p.stderr)
        assert seen == [f"CONNECT 127.0.0.1:{box.mock.port} HTTP/1.1"], seen
        # The setting does the same, unless the environment names another.
        proxy = box.env.pop("https_proxy")
        box.pib("-p", "--no-session", scn(say("straight")))
        assert len(seen) == 1
        settings(box, httpProxy=proxy)
        box.pib("-p", "--no-session", scn(say("through it again")))
        assert len(seen) == 2
        settings(box, httpProxy="http://127.0.0.1:9")
        box.env["HTTPS_PROXY"] = proxy
        box.pib("-p", "--no-session", scn(say("the environment wins")))
        assert len(seen) == 3
    finally:
        server.close()


def test_https_interrupt_while_connecting(box):
    """A server that accepts and never answers the handshake must not freeze pib."""
    silent = socket.create_server(("127.0.0.1", 0))
    with open(os.path.join(box.agent, "models.json")) as f:
        models = f.read()
    box.write("models.json", models.replace(f":{box.mock.port}", f":{silent.getsockname()[1]}"), box.agent)
    p = subprocess.Popen([PIB, "-p", "--no-session", "hello"], cwd=box.work, env=box.env, stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        silent.settimeout(10)
        client, _ = silent.accept()
        time.sleep(0.5)
        assert p.poll() is None, p.communicate()
        start = time.time()
        p.send_signal(signal.SIGINT)
        assert p.wait(10) != 0
        assert time.time() - start < 2, f"took {time.time() - start:.1f}s to stop"
        client.close()
    finally:
        p.kill()
        silent.close()


def test_https_socket_is_private(box):
    """Commands run while the connection is kept open; they must not inherit it."""
    box.pib("-p", "--no-session", scn(call("bash", command="lsof -a -n -P -i -p $$; echo checked"), say("ok")))
    text = box.mock.requests()[-1]["toolResults"][-1]["text"]
    assert "checked" in text and "TCP" not in text, text


test_https_reuses_connection.sandbox = {"https": "http1"}
test_https_after_idle_close.sandbox = {"https": "http1", "mock": ["--idle", "300"]}
test_https_closed_on_reuse.sandbox = {"https": "http1"}
test_https_rejects_bad_certificates.sandbox = {"https": "http1"}
test_https_proxy.sandbox = {"https": "http1"}
test_https_interrupt_while_connecting.sandbox = {"https": "http1"}
test_https_socket_is_private.sandbox = {"https": "http1"}
test_https_http2.sandbox = {"https": "http2"}
test_https_http1_chunked.sandbox = {"https": "http1"}


# --------------------------------------------------------------------------------------------
# Project trust

def project(box, folder=None):
    """Fills a folder with everything that needs trust, and the user's own files with the like."""
    for base in (folder or box.work,):
        box.write("AGENTS.md", "PROJECT-RULE", base)
        box.write(".pib/skills/helper/SKILL.md", "---\nname: helper\ndescription: PROJECT-SKILL\n---\n", base)
        box.write(".pi/APPEND_SYSTEM.md", "PROJECT-APPEND", base)
        box.write(".pib/prompts/hey.md", scn(say("from the project prompt")), base)
        box.write(".pib/settings.json", {"defaultModel": "other-model"}, base)
    box.write("AGENTS.md", "USER-RULE", box.agent)


PROJECT_WORDS = ("PROJECT-RULE", "PROJECT-SKILL", "PROJECT-APPEND")


def loaded(box, request=-1):
    """How many of the project's texts the model was given: all or none."""
    system = box.mock.requests()[request]["system"]
    assert "USER-RULE" in system, "the user's own instructions are missing"
    found = [w for w in PROJECT_WORDS if w in system]
    assert len(found) in (0, len(PROJECT_WORDS)), found
    return bool(found)


def test_trust_without_a_terminal(box):
    project(box)
    p = box.pib("-p", "--no-session", scn(say("a")))
    assert not loaded(box) and "not trusted" in p.stderr and "AGENTS.md" in p.stderr, p.stderr
    assert box.mock.requests()[-1]["model"] == "mock-model"
    box.pib("-p", "--no-session", "/hey")
    assert box.mock.requests()[-1]["lastUser"] == "/hey", "a prompt of an untrusted project was used"
    p = box.pib("-p", "--no-session", "--approve", "/hey")
    assert p.stdout == "from the project prompt\n" and p.stderr == "" and loaded(box), p
    assert box.mock.requests()[-1]["model"] == "other-model", "project settings were not applied"
    assert not os.path.exists(os.path.join(box.agent, "trust.json")), "--approve is for one run"


def test_trust_saved_decisions(box):
    project(box)
    path = os.path.join(box.agent, "trust.json")

    def run(decisions, *flags):
        box.write("trust.json", decisions, box.agent)
        p = box.pib("-p", "--no-session", *flags, scn(say("a")))
        return loaded(box), p.stderr

    assert run({box.work: True}) == (True, "")
    assert run({box.work: False}) == (False, "")
    assert run({box.root: True}) == (True, ""), "a decision covers the folders below"
    assert run({box.root: True, box.work: False}) == (False, ""), "the closest decision wins"
    assert run({box.work: True}, "--no-approve") == (False, "")
    shown, err = run({box.work + "-other": True})
    assert not shown and "not trusted" in err
    shown, err = run('{"broken')
    assert not shown and "not valid" in err, err
    with open(path) as f:
        assert f.read() == '{"broken'
    # Only the user's settings may decide for every folder.
    box.write("trust.json", {}, box.agent)
    box.write(".pib/settings.json", {"defaultProjectTrust": "always"})
    assert run({})[0] is False
    box.write("settings.json", {"defaultProvider": "mock", "defaultModel": "mock-model", "defaultProjectTrust": "always"}, box.agent)
    assert run({}) == (True, "")


def test_trust_unusable_decisions_fail_closed(box):
    project(box)
    path = os.path.join(box.agent, "trust.json")
    always = {"defaultProvider": "mock", "defaultModel": "mock-model", "defaultProjectTrust": "always"}
    box.write("settings.json", always, box.agent)

    def run(*flags):
        p = box.pib("-p", "--no-session", *flags, scn(say("a")))
        return loaded(box), p.stderr

    # An empty file holds no decision, like none at all.
    box.write("trust.json", "", box.agent)
    assert run() == (True, "")
    # A "no" next to something that cannot be read must not be lost to the default.
    for bad in ('{"broken', "[]", json.dumps({box.work: False, "/x": "no"})):
        box.write("trust.json", bad, box.agent)
        shown, err = run()
        assert not shown and "Error:" in err and "not valid" in err and "AGENTS.md" in err, (bad, err)
        assert run("--approve") == (True, ""), "an explicit decision still counts"
        assert run("--no-approve") == (False, "")
        with open(path) as f:
            assert f.read() == bad
    os.remove(path)
    os.mkdir(path)
    shown, err = run()
    assert not shown and "cannot be read" in err, err
    assert run("--approve") == (True, "")
    # A link to a file that is not there, as to a volume that is not mounted.
    os.rmdir(path)
    target = os.path.join(box.root, "gone", "trust.json")
    os.symlink(target, path)
    shown, err = run()
    assert not shown and "cannot be read" in err, err
    assert run("--approve") == (True, "")
    t = box.term()
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send("/trust yes\r")
    assert t.wait_for(r"fix\s+or\s+remove\s+it\s+first", 10), t.screen.text()
    t.send("\x04")
    assert t.close() == 0, t.status
    assert os.readlink(path) == target, "the link was replaced"


def test_trust_unusable_decisions_in_the_terminal(box):
    project(box)
    box.write("trust.json", '{"broken', box.agent)
    t = box.term()
    assert t.wait_for(r"/help", 10), t.screen.text()
    assert "not valid" in t.screen.text() and "Do you trust" not in t.screen.text(), t.screen.text()
    t.send("/trust yes\r")
    assert t.wait_for(r"fix\s+or\s+remove\s+it\s+first", 10), t.screen.text()
    t.send("\x04")
    assert t.close() == 0, t.status
    with open(os.path.join(box.agent, "trust.json")) as f:
        assert f.read() == '{"broken'


def test_trust_question(box):
    project(box)
    t = box.term()
    assert t.wait_for(r"Do you trust this folder\? ─[\s\S]*❯ Leave those files out, this time only\n  Trust it\n", 10), t.screen.text()
    assert "AGENTS.md" in t.screen.text() and ".pib/skills" in t.screen.text(), t.screen.text()
    # A number only goes to its answer, and Enter on the first one risks nothing.
    t.send("9", 0.2)
    t.send("2", 0.2)
    assert t.wait_for(r"❯ Trust it\n", 5), t.screen.text()
    t.send("\x1b[A", 0.3)
    assert t.wait_for(r"❯ Leave those files out", 5), t.screen.text()
    t.send("\r")
    assert t.wait_for(r"/help", 10) and "is not trusted" in t.screen.text(), t.screen.text()
    t.send(scn(say("left out")) + "\r")
    assert t.wait_for(r"left out\s*\n", 10), t.screen.text()
    assert not loaded(box) and not os.path.exists(os.path.join(box.agent, "trust.json"))
    t.send("/trust yes\r")
    assert t.wait_for(r"Saved\.", 10), t.screen.text()
    t.send("\x04")
    assert t.close() == 0, t.status
    with open(os.path.join(box.agent, "trust.json")) as f:
        assert json.load(f) == {box.work: True}
    t = box.term()
    assert t.wait_for(r"/help", 10) and "Do you trust" not in t.screen.text(), t.screen.text()
    t.send(scn(say("all in")) + "\r")
    assert t.wait_for(r"all in\s*\n", 10), t.screen.text()
    assert loaded(box)
    t.send("\x04")
    assert t.close() == 0, t.status


def test_trust_question_left(box):
    """Ctrl+C leaves pib and the terminal as they were; Esc goes on without the files. A plain terminal gets the numbers."""
    project(box)
    t = box.term()
    assert t.wait_for(r"❯ Leave those files out", 10), t.screen.text()
    t.send("\x03")
    assert t.close() == 130, t.status
    assert t.raw.count(b"\x1b[?1049h") == t.raw.count(b"\x1b[?1049l") == 1 and b"/help" not in t.raw, t.raw
    t = box.term()
    assert t.wait_for(r"❯ Leave those files out", 10), t.screen.text()
    t.send("\x1b")
    assert t.wait_for(r"/help", 10) and "is not trusted" in t.screen.text(), t.screen.text()
    t.send("\x04")
    assert t.close() == 0, t.status
    box.env["PIB_ASCII"] = "1"
    t = box.term()
    assert t.wait_for(r"1  Leave those files out[\s\S]*2  Trust it\n[\s\S]*Choose 1-\d", 10), t.screen.text()
    t.send("9\r")
    assert t.wait_for(r"(?s)Choose.*Choose", 10), t.screen.text()
    t.send("1\r")
    assert t.wait_for(r"/help", 10) and "is not trusted" in t.screen.text(), t.screen.text()
    t.send("\x04")
    assert t.close() == 0 and not os.path.exists(os.path.join(box.agent, "trust.json"))


def test_trust_question_saves(box):
    project(box)
    box.write("trust.json", {"/elsewhere": False}, box.agent)
    t = box.term()
    assert t.wait_for(r"❯ Leave those files out", 10), t.screen.text()
    t.send("\x1b[B\r")
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send("\x04")
    assert t.close() == 0, t.status
    with open(os.path.join(box.agent, "trust.json")) as f:
        assert json.load(f) == {"/elsewhere": False, box.work: True}


def test_trust_of_threads(box):
    project(box)
    outside = os.path.join(box.root, "outside")
    inside = os.path.join(box.work, "sub")
    project(box, outside)
    os.makedirs(inside)
    main = scn(
        {"parallel": [
            call("thread_spawn", task=scn(say("same")), name="same"),
            call("thread_spawn", task=scn(say("below")), name="below", cwd=inside),
            call("thread_spawn", task=scn(say("away")), name="away", cwd=outside),
        ]},
        call("thread_wait"),
        say("DONE"),
    )
    p = box.pib("-p", "--threads", "--approve", main)
    assert p.stdout == "DONE\n", p
    by_task = {q["lastUser"]: q["system"] for q in box.mock.requests() if q.get("lastUser")}
    assert "PROJECT-RULE" in by_task[scn(say("same"))]
    assert "PROJECT-RULE" in by_task[scn(say("below"))]
    assert "PROJECT-RULE" not in by_task[scn(say("away"))], "a thread took a folder nobody trusted at its word"
    assert "outside is not trusted" in p.stderr, p.stderr


def test_trust_of_threads_with_unusable_decisions(box):
    project(box)
    inside = os.path.join(box.work, "sub")
    os.makedirs(inside)
    box.write("trust.json", '{"broken', box.agent)
    main = scn(
        {"parallel": [
            call("thread_spawn", task=scn(say("same")), name="same"),
            call("thread_spawn", task=scn(say("below")), name="below", cwd=inside),
        ]},
        call("thread_wait"),
        say("DONE"),
    )
    p = box.pib("-p", "--threads", "--approve", main)
    assert p.stdout == "DONE\n", p
    by_task = {q["lastUser"]: q["system"] for q in box.mock.requests() if q.get("lastUser")}
    assert "PROJECT-RULE" in by_task[scn(say("same"))], "--approve covers the folder it was given for"
    assert "PROJECT-RULE" not in by_task[scn(say("below"))], "a saved no for this folder could not be read"
    assert "not valid" in p.stderr and "sub is not trusted" in p.stderr, p.stderr


def test_pi_engine_trust(box):
    box.write("AGENTS.md", "PROJECT-RULE")
    box.write(".pi/APPEND_SYSTEM.md", "PROJECT-APPEND")
    for flags, expected in ((), False), (("--approve",), True):
        box.pib("-p", "--no-session", "--engine", PI, *flags, scn(say("x")))
        system = box.mock.requests()[-1]["system"]
        assert [w in system for w in ("PROJECT-RULE", "PROJECT-APPEND")] == [expected] * 2, (flags, system[-400:])


def test_bash_hides_keys(box):
    with open(os.path.join(box.agent, "models.json")) as f:
        models = json.load(f)
    models["providers"]["mock"]["apiKey"] = "$MOCK_KEY"
    box.write("models.json", models, box.agent)
    box.env.update(MOCK_KEY="mock-secret", ANTHROPIC_API_KEY="other-secret", HARMLESS="kept")
    look = scn(call("bash", command='echo "[$MOCK_KEY][$ANTHROPIC_API_KEY][$HARMLESS]"'), say("ok"))
    box.pib("-p", "--no-session", look)
    assert box.mock.requests()[-1]["auth"] == "Bearer mock-secret", "the key itself was not used"
    assert results(box.mock.requests()) == "[][][kept]\n"
    box.write("settings.json", {"defaultProvider": "mock", "defaultModel": "mock-model", "bashApiKeys": True}, box.agent)
    box.pib("-p", "--no-session", look)
    assert box.mock.requests()[-1]["toolResults"][0]["text"] == "[mock-secret][other-secret][kept]\n"


def test_bash_hides_more(box):
    """The variables that the user names stay out of every command: of the model, of the user, of a thread, and of the hooks of git."""
    box.env.update(EXA_API_KEY="secret-1", MY_TOKEN="secret-2", ANTHROPIC_API_KEY="secret-3", HARMLESS="kept", GIT_CONFIG_GLOBAL="/dev/null")
    names = {"bashHiddenEnv": ["EXA_API_KEY", "MY_TOKEN"]}
    show = 'echo "[$EXA_API_KEY][$MY_TOKEN][$ANTHROPIC_API_KEY][$HARMLESS]"'
    look = scn(call("bash", command=show), say("ok"))

    def seen(*flags, message=look, says=""):
        before = len(box.mock.requests())
        p = box.pib("-p", "--no-session", *flags, message)
        assert says in p.stderr and ("bashHiddenEnv" in p.stderr) == bool(says), p.stderr
        return results(box.mock.requests()[before:])

    assert seen() == "[secret-1][secret-2][][kept]\n"
    settings(box, **names)
    assert seen() == "[][][][kept]\n"
    settings(box, **names, bashApiKeys=True)
    assert seen() == "[][][secret-3][kept]\n", "the keys of the providers are another matter"

    # A project can neither take names away nor add them.
    box.write(".pib/settings.json", {"bashHiddenEnv": ["HARMLESS"], "bashApiKeys": True})
    settings(box, **names, bashApiKeys=None)
    told = seen("--approve")
    assert told == "[][][][kept]\n", told
    os.remove(os.path.join(box.work, ".pib", "settings.json"))

    # A thread, in a worktree whose hook runs too, and a command of the user.
    git = ["git", "-C", box.work, "-c", "user.name=e", "-c", "user.email=e@example.invalid"]
    for args in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "seed"]):
        subprocess.run([*git, *args], check=True, env=box.env)
    hook = box.write(".git/hooks/post-checkout", f"#!/bin/sh\n{show} > {box.root}/hook\n")
    os.chmod(hook, 0o755)
    told = seen("--threads", message=scn(call("thread_spawn", task=look, name="t", worktree=True), call("thread_wait"), say("END")))
    assert "[][][][kept]\n" in told and "secret" not in told, told
    with open(os.path.join(box.root, "hook")) as f:
        assert f.read() == "[][][][kept]\n"
    # Its input stays open until the answer: pib cancels what still runs when that closes.
    with subprocess.Popen([PIB, "--mode", "rpc", "--no-session"], cwd=box.work, env=box.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as p:
        p.stdin.write(json.dumps({"id": "1", "type": "bash", "command": show}) + "\n")
        p.stdin.flush()
        said = next((line for line in p.stdout if '"response"' in line), "")
    assert "[][][][kept]" in said and "secret" not in said, said

    # What hides nothing is said, and the rest counts.
    settings(box, bashHiddenEnv="EXA_API_KEY")
    assert seen(says="bashHiddenEnv in settings.json needs a list of names") == "[secret-1][secret-2][][kept]\n"
    settings(box, bashHiddenEnv=["$EXA_API_KEY", "MY_TOKEN", 3])
    assert seen(says="bashHiddenEnv in settings.json needs a list of names") == "[secret-1][][][kept]\n"


# --------------------------------------------------------------------------------------------
# Spending limit

PRICED = {"price": 0.1}  # every reply costs ten cents
STEP = call("bash", command="true")


def test_max_cost(box):
    p = box.pib("-p", "--max-cost", "0.25", scn(*[STEP] * 6, say("unreached")), check=1)
    assert len(box.mock.requests()) == 3, len(box.mock.requests())
    assert "Spending limit reached: $0.30 of $0.25" in p.stderr and p.stdout == "", p
    # The limit is for one run; what the session cost before does not count.
    p = box.pib("-p", "-c", "--max-cost", "0.2", scn(STEP, say("just enough")))
    assert p.stdout == "just enough\n", "an answer that uses up the limit is still an answer"
    count = len(box.mock.requests())
    assert "Spending limit" in box.pib("-p", "--no-session", "--max-cost", "0", scn(say("x")), check=1).stderr
    assert len(box.mock.requests()) == count, "a request was sent with nothing to spend"
    assert box.pib("--max-cost", "lots", check=2).stderr.startswith("--max-cost needs")


def test_max_cost_setting(box):
    box.write("settings.json", {"defaultProvider": "mock", "defaultModel": "mock-model", "maxCost": 0.15}, box.agent)
    box.write(".pib/settings.json", {"maxCost": 50})
    long = scn(STEP, STEP, STEP, say("finished"))
    box.pib("-p", "--no-session", "--approve", long, check=1)
    assert len(box.mock.requests()) == 2, "a project raised the user's limit"
    assert box.pib("-p", "--no-session", "--max-cost", "none", long).stdout == "finished\n"


def test_max_cost_needs_a_price(box):
    p = box.pib("-p", "--no-session", "--max-cost", "1", scn(say("x")), check=1)
    assert "needs the price of mock/mock-model" in p.stderr, p.stderr
    p = box.pib("-p", "--no-session", "--threads", "--max-cost", "1", scn(say("x")), check=1)
    assert "needs the price of mock/mock-model" in p.stderr, p.stderr
    assert not box.mock.requests()


def test_max_cost_counts_summaries(box):
    big = call("bash", command="head -c 9000 /dev/zero | tr '\\0' x")
    p = box.pib("-p", "--no-session", "--mode", "json", scn(*[big] * 6, say("end")))
    events = [json.loads(line) for line in p.stdout.splitlines()]
    summaries = [e["result"]["usage"]["cost"]["total"] for e in events if e["type"] == "compaction_end"]
    replies = [e["message"]["usage"]["cost"]["total"] for e in events
               if e["type"] == "message_end" and e["message"]["role"] == "assistant"]
    assert summaries and all(c > 0 for c in summaries), summaries
    total, before = sum(summaries) + sum(replies), len(box.mock.requests())
    # A limit just under the full price leaves room for all but the last reply, only if summaries count.
    box.pib("-p", "--no-session", "--max-cost", f"{total - 0.15:.6f}", scn(*[big] * 6, say("end")), check=1)
    assert len(box.mock.requests()) - before == before - 1, (before, len(box.mock.requests()))


test_max_cost_counts_summaries.sandbox = {**test_compaction.sandbox, **PRICED}


def test_max_cost_of_threads(box):
    marker = f"max-cost-{os.getpid()}"
    busy = scn(*[call("bash", command=f"sleep 0.05; : {marker}")] * 40, say("unreached"))
    main = scn(
        {"parallel": [call("thread_spawn", task=busy, name=n) for n in ("one", "two", "three")]},
        call("thread_wait"),
        say("unreached too"),
    )
    p = box.pib("-p", "--threads", "--max-cost", "1.5", main, check=1)
    assert p.stdout == "" and p.stderr.count("Spending limit reached: $") == 1, p.stderr
    assert p.stderr.count("] stopped after") == 3, p.stderr
    sent = len(box.mock.requests())
    # Three tokens in the first reply (one per call) plus the wait: 0.4 before the threads do anything.
    spent = 0.1 * (sent + 2)
    assert 1.5 <= round(spent, 6) <= 1.5 + 0.1 * 4, f"{sent} requests cost {spent}"
    time.sleep(0.3)
    assert len(box.mock.requests()) == sent and not pids(marker), "something kept working"


def test_max_cost_shared_by_running_threads(box):
    """No thread starts a request on money another one has spent."""
    slow = scn(*[call("bash", command="sleep 0.4")] * 3, say("unreached"))
    quick = scn(*[STEP] * 9, say("unreached"))
    main = scn(
        {"parallel": [call("thread_spawn", task=slow, name="slow"), call("thread_spawn", task=quick, name="quick")]},
        call("thread_wait"),
        say("unreached"),
    )
    box.pib("-p", "--threads", "--max-cost", "1", main, check=1)
    requests = box.mock.requests()
    assert 0.1 * (len(requests) + 1) <= 1.1 + 1e-9, len(requests)


def test_max_cost_in_the_ui(box):
    t = box.term("--max-cost", "0.15")
    assert t.wait_for(r"\$0\.00 of \$0\.15", 10), t.screen.text()
    t.send(scn(STEP, STEP, STEP, say("never said")) + "\r")
    assert t.wait_for(r"Spending limit reached: \$0\.20 of \$0\.15", 10), t.screen.text()
    t.pump(0.3)
    count = len(box.mock.requests())
    t.send(scn(say("carried on")) + "\r")
    assert t.wait_for(r"sets a new limit", 10), t.screen.text()
    t.pump(0.2)
    assert len(box.mock.requests()) == count == 2, "a message went out over the limit"
    t.send("\x03")
    t.send("/max-cost 1\r")
    assert t.wait_for(r"has spent \$0\.20, of a limit of \$1\b", 10), t.screen.text()
    # It goes on from where it was, and does what was left.
    assert t.wait_for(r"never said\s*\n[\s\S]*\$0\.40 of \$1\b", 10), t.screen.text()
    t.send(scn(STEP, say("carried on")) + "\r")
    assert t.wait_for(r"carried on\s*\n", 10), t.screen.text()
    assert t.wait_for(r"\$0\.60 of \$1\b", 10), t.screen.text()
    t.send("/new\r")
    assert t.wait_for(r"New session", 10), t.screen.text()
    t.pump(0.3)
    assert "$0.60 of $1 " in t.screen.text(), "a new session reset what the run has spent"
    t.send("\x04")
    assert t.close() == 0, t.status


def test_pi_engine_max_cost(box):
    p = box.pib("-p", "--no-session", "--engine", PI, "--max-cost", "0.25", scn(*[STEP] * 9, say("unreached")), check=1)
    assert "Spending limit reached" in p.stderr, p.stderr
    assert 3 <= len(box.mock.requests()) <= 4, len(box.mock.requests())


def test_pi_engine_max_cost_needs_a_price(box):
    p = box.pib("-p", "--no-session", "--engine", PI, "--max-cost", "1", scn(*[STEP] * 9, say("unreached")), check=1)
    assert "pi reports no cost" in p.stderr, p.stderr


for _test in (test_max_cost, test_max_cost_setting, test_max_cost_of_threads, test_max_cost_shared_by_running_threads,
              test_max_cost_in_the_ui, test_pi_engine_max_cost):
    _test.sandbox = PRICED


# --------------------------------------------------------------------------------------------
# Threads

def threads_basic(box, *flags):
    alpha = scn(call("bash", command="echo from-alpha; sleep 1"), say("alpha report: ran the command"))
    beta = scn(call("write", path="beta.txt", content="beta was here\n"), say("beta report: wrote beta.txt"))
    main = scn(
        {"parallel": [call("thread_spawn", task=alpha, name="alpha"), call("thread_spawn", task=beta, name="beta")]},
        call("thread_wait"),
        say("ALL DONE"),
    )
    p = box.pib("-p", "--threads", *flags, main)
    assert p.stdout == "ALL DONE\n", p.stdout
    assert box.read("beta.txt") == "beta was here\n"
    seen = results(box.mock.requests())
    assert "alpha report: ran the command" in seen and "beta report: wrote beta.txt" in seen, seen


def test_conductor_pool(box):
    specialist = scn(
        call("write", path="forbidden.txt", content="no"),
        call("thread_pool", op="publish", author="", revision=1, body="check the migration", receipt=""),
        say("review complete"),
    )
    main = scn(
        call("thread_delegate", task=specialist, name="reviewer", role="verify", model="mockant/mock-model"),
        call("thread_pool", op="watch", author="t1", revision=0, receipt="", body=""),
        call("write", path="premature.txt", content="no"),
        call("thread_pool", op="ack", author="t1", revision=1, receipt="6yxu2x15iznyh", body=""),
        call("write", path="approved.txt", content="yes"),
        call("thread_wait"),
        say("CONDUCTOR DONE"),
    )
    assert box.pib("-p", "--threads", main).stdout == "CONDUCTOR DONE\n"
    requests = box.mock.requests()
    seen = results(requests)
    assert "check the migration" in seen and "acknowledge the latest" in seen, seen
    assert "review complete" in seen and "acknowledgedBy" in seen, seen
    assert not os.path.exists(os.path.join(box.work, "forbidden.txt"))
    assert not os.path.exists(os.path.join(box.work, "premature.txt"))
    assert box.read("approved.txt") == "yes"
    specialists = [q for q in requests if "thread_pool" in q["tools"] and "thread_spawn" not in q["tools"]]
    assert specialists
    for q in specialists:
        assert not set(q["tools"]).intersection({"bash", "edit", "write", "thread_send", "thread_delegate"})


def test_conductor_resume(box):
    child = scn(call("thread_pool", op="publish", author="", revision=1, body="check the migration", receipt=""), say("found"))
    main = scn(call("thread_delegate", task=child, name="reader", role="research", model=""),
               call("thread_pool", op="watch", author="t1", revision=0, receipt="", body=""),
               call("thread_wait"), say("PAUSE"))
    assert box.pib("-p", "--threads", main).stdout == "PAUSE\n"
    resume = scn(call("bash", command="touch blocked"),
                 call("thread_pool", op="ack", author="t1", revision=1, receipt="6yxu2x15iznyh", body=""),
                 call("thread_pool", op="accept", author="t1", revision=1, receipt="6yxu2x15iznyh", body="checked"),
                 call("bash", command="echo yes > allowed"), say("RESUMED"))
    assert box.pib("-p", "--threads", "-c", resume).stdout == "RESUMED\n"
    assert not os.path.exists(os.path.join(box.work, "blocked"))
    assert box.read("allowed") == "yes\n"
    inspect = scn(call("thread_pool", op="read", author="t1", revision=0, receipt="", body=""), say("SAVED"))
    assert box.pib("-p", "--threads", "-c", inspect).stdout == "SAVED\n"
    last = box.mock.requests()[-1]["toolResults"][-1]["text"]
    assert '"decision":"accept"' in last and '"feedback":"checked"' in last, last


def test_conductor_double_wait(box):
    child = scn(call("bash", command="sleep 1"), say("child reported"))
    main = scn(call("thread_spawn", task=child), {"parallel": [call("thread_wait"), call("thread_wait")]}, say("DONE"))
    assert box.pib("-p", "--threads", main, timeout=15).stdout == "DONE\n"
    seen = results(box.mock.requests())
    assert "already pending" in seen and "child reported" in seen, seen


def test_threads(box):
    threads_basic(box)


def test_threads_anthropic(box):
    threads_basic(box, "--provider", "mockant", "--model", "mock-model")


def test_threads_wake_parent_once(box):
    wake_once(box)


def wake_once(box, *flags):
    slow = scn(call("bash", command="sleep 1"), say("slow-report"))
    quick = scn(say("quick-report"))
    main = scn(
        {"parallel": [call("thread_spawn", task=slow, name="slow"), call("thread_spawn", task=quick, name="quick")]},
        say("waiting for reports"),
    )
    box.pib("-p", "--threads", *flags, main)
    woken = [
        q for q in box.mock.requests()
        if not script_of(q.get("lastUser") or "") and "report" in (q.get("lastUser") or "")
    ]
    assert len(woken) == 1, f"woken {len(woken)} times"
    assert "slow-report" in woken[0]["lastUser"] and "quick-report" in woken[0]["lastUser"], woken[0]["lastUser"]


def test_threads_depth_limit(box):
    depth_limit(box)


def depth_limit(box, *flags):
    grandchild = scn(call("thread_spawn", task="too deep"), say("grandchild report"))
    child = scn(call("thread_spawn", task=grandchild, name="grandchild"), call("thread_wait"), say("child report"))
    main = scn(call("thread_spawn", task=child, name="child"), call("thread_wait"), say("NESTED DONE"))
    assert box.pib("-p", "--threads", *flags, main).stdout == "NESTED DONE\n"
    deepest = [
        q for q in box.mock.requests()
        if (s := script_of(q.get("lastUser") or "")) and s[0].get("args", {}).get("task") == "too deep"
    ]
    assert deepest, "the grandchild never ran"
    assert "thread_spawn" not in deepest[0]["tools"] and "thread_wait" in deepest[0]["tools"], deepest[0]["tools"]


def test_threads_queue(box):
    def job(n):
        return scn(call("bash", command=f"echo {n} >> order.txt; sleep 0.3; echo {n} >> order.txt"), say(f"job {n}"))

    main = scn(
        {"parallel": [call("thread_spawn", task=job(i), name=f"job{i}") for i in (1, 2, 3)]},
        call("thread_wait"),
        say("QUEUE DONE"),
    )
    assert box.pib("-p", "--threads", "--max-threads", "1", main).stdout == "QUEUE DONE\n"
    lines = box.read("order.txt").split()
    assert lines == ["1", "1", "2", "2", "3", "3"], lines


def test_threads_message_waits_its_turn(box):
    """A message to a finished thread doesn't start it beyond --max-threads, whether its process is still there or not."""
    def job(n):
        return scn(call("bash", command=f"echo {n} >> order.txt; sleep 0.5; echo {n} >> order.txt"), say(f"job {n}"))

    main = scn(
        {"parallel": [call("thread_spawn", task=scn(say("first")), name=name) for name in ("old", "new")]},
        call("thread_wait"),
        call("thread_send", to="new", message="just this"),
        call("thread_wait"),
        {"parallel": [call("thread_spawn", task=job(1), name="busy"), call("thread_send", to="new", message=job(2))]},
        call("thread_wait"),
        call("bash", command="sleep 1.5"),
        {"parallel": [call("thread_spawn", task=job(3), name="busy again"), call("thread_send", to="old", message=job(4))]},
        call("thread_wait"),
        say("TURNS DONE"),
    )
    assert box.pib("-p", "--threads", "--max-threads", "1", main).stdout == "TURNS DONE\n"
    lines = box.read("order.txt").split()
    assert lines == ["1", "1", "2", "2", "3", "3", "4", "4"], lines
    assert "starts on it when another finishes" in results(box.mock.requests())


def test_threads_talk_and_stop(box):
    talk_and_stop(box)


def talk_and_stop(box, *flags):
    marker = f"sleep 31.{box.mock.port}"
    echo = scn(say("first answer"))
    sleeper = scn(call("bash", command=marker), say("never"))
    main = scn(
        call("thread_spawn", task=echo, name="echo"),
        call("thread_wait"),
        call("thread_send", to="echo", message="one more question"),
        call("thread_wait", ids=["echo"]),
        call("thread_read", id="echo"),
        call("thread_spawn", task=sleeper, name="sleeper"),
        call("thread_wait", ids=["sleeper"], timeout_seconds=1),
        call("thread_stop", id="sleeper"),
        call("thread_list"),
        say("TALK DONE"),
    )
    assert box.pib("-p", "--threads", *flags, main).stdout == "TALK DONE\n"
    seen = results(box.mock.requests())
    assert "noted: [Message from your parent session]\none more question" in seen, seen
    assert "stopped" in seen.lower(), seen
    assert not pids(marker), "the stopped thread left its command running"


def test_threads_worktree_and_errors(box):
    git = ["git", "-c", "user.name=e2e", "-c", "user.email=e2e@example.invalid", "-C", box.work]
    subprocess.run(["git", "init", "-q", box.work], check=True, env=box.env)
    box.write("seed.txt", "seed\n")
    subprocess.run([*git, "add", "seed.txt"], check=True, env=box.env)
    subprocess.run([*git, "commit", "-qm", "seed"], check=True, env=box.env)
    wt = scn(call("bash", command="git branch --show-current; echo change > wt.txt"), say("worktree report"))
    main = scn(
        call("thread_spawn", task=wt, name="wt", worktree=True),
        call("thread_spawn", task="x", model="nope-model"),
        call("thread_spawn", task="x", cwd="/does/not/exist"),
        call("thread_wait"),
        say("WT DONE"),
    )
    assert box.pib("-p", "--threads", main).stdout == "WT DONE\n"
    assert not os.path.exists(os.path.join(box.work, "wt.txt")), "the thread wrote into the main tree"
    folder = os.path.join(box.agent, "worktrees")
    made = os.listdir(folder)
    assert len(made) == 1 and os.path.exists(os.path.join(folder, made[0], "wt.txt")), made
    seen = results(box.mock.requests())
    assert "pib/" in seen and "nope-model" in seen and "/does/not/exist" in seen, seen


def test_threads_fork_context(box):
    forked = scn(say("forked report"))
    main = scn(call("thread_spawn", task=forked, name="forked", context="fork"), call("thread_wait"), say("FORK DONE"))
    assert box.pib("-p", "--threads", main).stdout == "FORK DONE\n"
    child = [q for q in box.mock.requests() if script_of(q.get("lastUser") or "") == [say("forked report")]]
    assert child and child[0]["messages"] == 2, child and child[0]["messages"]


def test_threads_resume(box):
    threads_basic(box)
    box.pib("-p", "--threads", "-c", scn(call("thread_list"), say("listed")))
    listed = box.mock.requests()[-1]["toolResults"][-1]["text"]
    assert "alpha" in listed and "beta" in listed and "done" in listed, listed


def test_threads_json_mode(box):
    task = scn(say("json thread report"))
    p = box.pib("--mode", "json", "--threads", scn(call("thread_spawn", task=task, name="j"), call("thread_wait"), say("JSON DONE")))
    events = [json.loads(line) for line in p.stdout.splitlines()]
    kinds = {e["type"] for e in events}
    assert {"thread_event", "thread_status", "agent_end"} <= kinds, kinds
    assert "json thread report" in p.stdout and "JSON DONE" in p.stdout


def test_threads_interrupt(box):
    marker = f"sleep 33.{os.getpid()}"
    task = scn(call("bash", command=marker), say("never"))
    main = scn(call("thread_spawn", task=task, name="s"), call("thread_wait"), say("never"))
    p = subprocess.Popen(
        [PIB, "-p", "--threads", main], cwd=box.work, env=box.env, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    # Anchored: the prompt on pib's own command line contains the marker too.
    command = "^" + marker.replace(".", r"\.") + "$"
    deadline = time.time() + 15
    while not pids(command):
        assert time.time() < deadline, "the thread's command never started"
        time.sleep(0.05)
    tree = descendants(p.pid)
    assert len(tree) >= 3, f"expected two sessions and a command, found {tree}"
    p.send_signal(signal.SIGINT)
    assert p.wait(15) == 130, p.returncode
    time.sleep(0.3)
    assert not pids(command), "the thread's command survived"
    assert not [pid for pid in tree if alive(pid)], "a session process survived"


# --------------------------------------------------------------------------------------------
# The hub over pi

def test_pi_engine_print_without_threads(box):
    assert box.pib("-p", "--engine", PI, scn(say("from pi"))).stdout == "from pi\n"
    tools = box.mock.requests()[0]["tools"]
    assert tools and not [n for n in tools if n.startswith("thread_")], tools


def test_pi_engine_threads(box):
    threads_basic(box, "--engine", PI)


def test_pi_engine_depth_limit(box):
    depth_limit(box, "--engine", PI)


def test_pi_engine_wake_parent_once(box):
    wake_once(box, "--engine", PI)


def test_pi_engine_talk_and_stop(box):
    talk_and_stop(box, "--engine", PI)


def test_pi_engine_tui(box):
    t = box.term("--engine", PI)
    assert t.wait_for(r"/help", 30), t.screen.text()
    task = scn(say("pi thread report"))
    t.send(scn(call("thread_spawn", task=task, name="p"), call("thread_wait"), say("Over to you.")) + "\r")
    assert t.wait_for(r"Over to you\.", 30), t.screen.text()
    assert "pi thread report" in results(box.mock.requests())
    assert "thread_spawn" in box.mock.requests()[0]["tools"]
    t.send("\x04")
    assert t.close() == 0, t.status


# --------------------------------------------------------------------------------------------
# Interactive terminal

def test_tui_chat(box):
    t = box.term()
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send(scn(call("bash", command="echo one; echo two"), say("Hello **world** from the mock. Done.")) + "\r")
    assert t.wait_for(r"from the mock\. Done\.", 10), t.screen.text()
    assert "thread_spawn" in box.mock.requests()[0]["tools"]
    t.send("/quit\r")
    assert t.close() == 0, t.status


def test_tui_exit(box):
    t = box.term()
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send("/exi")
    assert t.wait_for(r"/exit +leave pib", 5), t.screen.text()
    t.send("t\r")
    assert t.close() == 0, t.status


def test_tui_prompt_template(box):
    template(box)
    t = box.term()
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send("/help\r")
    assert t.wait_for(r"/greet\s+Greets someone", 10), t.screen.text()
    t.send('/greet "Grace Hopper"\r')
    # The question is on the screen first, and has the word in it.
    assert t.wait_for(r"\n\s*greeted\s*\n", 10), t.screen.text()
    assert box.mock.requests()[-1]["lastUser"].endswith("Say hi to Grace Hopper; all: Grace Hopper")
    t.send("\x04")
    assert t.close() == 0, t.status


def test_tui_session_commands(box):
    thinking_models(box)
    t = box.term("--model", "think-one", "--no-threads")
    assert t.wait_for(r"/help", 10), t.screen.text()

    def do(text, expected):
        t.send(text + "\r")
        assert t.wait_for(expected, 10), f"{text}: {t.screen.text(25)}"

    do(scn(say("answer number one")), r"answer number one\s*\n")
    do(scn(say("answer number two")), r"answer number two\s*\n")
    do("/name Garden", r"Session named")
    do("/session", r"Garden[\s\S]*rules \d+\.\d%[\s\S]*talk [\s\S]*free \d+%")
    do("/model think-two", r"think-two")
    do("/thinking high", r"Thinking: high")
    do("/thinking low", r"Thinking: low")
    do("/clone", r"Branched into a new session")
    do("/fork", r"Enter to branch")
    do("", r"Branched into a new session[\s\S]*Branched into a new session")
    # The message comes back to the editor, to be changed and sent again.
    assert t.wait_for(r"SCN>>", 5), t.screen.text(20)
    t.send("\x03")
    do(scn(say("answer number three")), r"answer number three\s*\n")
    assert box.mock.requests()[-1]["messages"] == 3
    do("/compact Keep the names", r"(?i)compact|summar")
    assert t.wait_for(r"(?i)compacted|nothing to compact", 10), t.screen.text(20)
    do("/new", r"New session")
    do(scn(say("fresh start")), r"fresh start\s*\n")
    assert box.mock.requests()[-1]["messages"] == 1
    do("/resume", r"Garden")
    t.send("\x1b", 0.2)
    t.send("\x04")
    assert t.close() == 0, t.status
    t = box.term("--resume")
    assert t.wait_for(r"Garden", 10), t.screen.text()
    t.send("\x1b", 0.2)
    assert t.close() == 0, t.status


# Keys of the editor by the names that pi gives them: what is typed, and what is sent afterwards.
KEYS = {
    "tui.editor.cursorLeft": ("ac\x1b[Db", "abc"),
    "tui.editor.cursorRight": ("ab\x1b[D\x1b[D\x1b[Cx", "axb"),
    "tui.editor.cursorWordLeft": ("one two\x1bbx", "one xtwo"),
    "tui.editor.cursorWordRight": ("one two\x01\x1bfx", "onex two"),
    "tui.editor.cursorLineStart": ("bc\x01a", "abc"),
    "tui.editor.cursorLineEnd": ("ab\x01\x05c", "abc"),
    "tui.editor.cursorUp": ("one\ntwo\x1b[Ax", "onex\ntwo"),
    "tui.editor.cursorDown": ("one\ntwo\x1b[A\x1b[Bx", "one\ntwox"),
    "tui.editor.deleteCharBackward": ("abx\x7fc", "abc"),
    "tui.editor.deleteCharForward": ("xabc\x01\x1b[3~", "abc"),
    "tui.editor.deleteWordBackward": ("one two\x17three", "one three"),
    "tui.editor.deleteToLineStart": ("junk\x15abc", "abc"),
    "tui.editor.deleteToLineEnd": ("abcjunk\x1b[D\x1b[D\x1b[D\x1b[D\x0b", "abc"),
    "tui.editor.deleteWordForward": ("one two\x01\x1bdx", "x two"),
    "tui.editor.jumpForward": ("abc\x01\x1dcx", "abxc"),
    "tui.editor.jumpBackward": ("abc\x1b\x1dax", "xabc"),
    "tui.editor.undo": ("one two\x1f", "one"),
    "tui.editor.yank": ("one two\x17\x19\x19", "one twotwo"),
    "tui.editor.yankPop": ("one\x17two\x17\x19\x1by", "one"),
    "tui.editor.pageUp": ("1\n2\n3\x1b[5~x", "1x\n2\n3"),
    "tui.editor.pageDown": ("1\n2\n3\x1b[5~\x1b[6~x", "1\n2\n3x"),
    "tui.input.newLine": ("a\x1b[13;2ub", "a\nb"),
    "tui.input.submit": ("abc", "abc"),
    "app.clear": ("junk\x03abc", "abc"),
}


def test_tui_keys(box):
    t = box.term("--no-threads")
    assert t.wait_for(r"/help", 10), t.screen.text()
    for number, (name, (typed, expected)) in enumerate(KEYS.items(), 1):
        t.send(typed + "\r")
        end = time.time() + 5
        while t.screen.text().count("noted:") < number and time.time() < end:
            t.pump(0.02)
        assert t.screen.text().count("noted:") == number, f"{name}: {t.screen.text(15)}"
        said = box.mock.requests()[-1]["lastUser"]
        assert said == expected, f"{name}: sent {said!r}, not {expected!r}"
    # "tui.input.tab" completes a command, and "app.interrupt" stops the model.
    t.send("/comp\t")
    assert t.wait_for(r"▌ /compact", 5), t.screen.text(10)
    t.send("\x03" + scn(call("bash", command="sleep 30"), say("not reached")) + "\r")
    assert t.wait_for(r"sleep 30", 5), t.screen.text(10)
    t.send("\x1b")
    assert t.wait_for(r"sleep 30 +stopped", 5), t.screen.text(10)
    # "app.message.followUp" waits for the whole task to end.
    t.send(scn(call("bash", command="sleep 0.5"), say("task over")) + "\r")
    assert t.wait_for(r"sleep 0\.5", 5), t.screen.text(10)
    t.send("and then\x1b\r")
    assert t.wait_for(r"task over[\s\S]*noted:\s*and then", 8), t.screen.text(15)
    # "app.exit"
    t.send("\x04")
    assert t.close() == 0, t.status


def test_tui_startup(box):
    """`quietStartup`, `--verbose`, the models chosen, and `/skill:name` from a few letters."""
    thinking_models(box)
    box.write("skills/tidy-up/SKILL.md", "---\nname: tidy-up\ndescription: tidies\n---\nTidy.\n", box.agent)

    def shown(*args, typed="", **changes):
        settings(box, **changes)
        t = box.term("--no-threads", "--models", "think-one:low,think-two", *args)
        assert t.wait_for(r"think-one", 10), t.screen.text()
        t.send(typed, 0.3)
        text = t.screen.text()
        t.send("\x03\x04")
        assert t.close() == 0, t.status
        return text

    text = shown(typed="/skill:t\t")
    assert "Model scope: think-one:low, think-two" in text and "pib 0" in text and "▌ /skill:tidy-up" in text, text
    text = shown(quietStartup="header", enableSkillCommands=False, typed="/skill:t\t")
    assert "Model scope" not in text and "pib 0" in text and "tidy-up" not in text, text
    assert "pib 0" not in shown(quietStartup=True)
    assert "Model scope" in shown("--verbose", quietStartup=True)


def test_tui_no_threads(box):
    t = box.term("--no-threads")
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send(scn(say("plain answer")) + "\r")
    assert t.wait_for(r"plain answer\s*\n", 10), t.screen.text()
    tools = box.mock.requests()[0]["tools"]
    assert tools and not [n for n in tools if n.startswith("thread_")], tools
    t.send("\x04")
    assert t.close() == 0, t.status


def test_tui_switch_threads(box):
    alpha = scn(call("bash", command="echo a-start; sleep 4; echo a-end"), say("alpha finished its work"))
    main = scn(call("thread_spawn", task=alpha, name="alpha"), call("thread_wait"), say("The thread is done."))
    t = box.term()
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send(main + "\r")
    assert t.wait_for(r"alpha.*sleep", 10), t.screen.text()
    t.send("/go alpha\r")
    assert t.wait_for(r"thread t1", 10), t.screen.text()
    t.send("also report this\r", 0.3)
    t.send("/main\r")
    assert t.wait_for(r"The thread is done\.", 20), t.screen.text()
    queued = [q for q in box.mock.requests() if "also report this" in (q.get("lastUser") or "")]
    assert queued, "the message typed to the thread never reached it"
    t.send("\x03")
    t.send("\x03")
    assert t.close() == 0, t.status


def test_tui_look_at_a_queued_thread(box):
    """Going into a thread that waits for its turn doesn't start it, and shows it working when its turn comes."""
    first = scn(call("bash", command="sleep 2.5"), say("alpha is over"))
    second = scn(call("bash", command="echo turn-$((40 + 2))"), say("beta is over"))
    main = scn({"parallel": [call("thread_spawn", task=first, name="alpha"), call("thread_spawn", task=second, name="beta")]}, call("thread_wait"), say("Both are."))
    t = box.term("--max-threads", "1")
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send(main + "\r")
    assert t.wait_for(r"alpha.*sleep", 10), t.screen.text()
    t.send("/go beta\r")
    assert t.wait_for(r"thread t2 · beta · queued", 10), t.screen.text()
    t.pump(1)
    assert "turn-42" not in t.screen.text(), t.screen.text()
    assert t.wait_for(r"turn-42[\s\S]*beta is over\s*\n", 10), t.screen.text()
    t.send("/main\r")
    assert t.wait_for(r"Both are\.\s*\n", 10), t.screen.text()
    t.send("\x04")
    assert t.close() == 0, t.status


def test_rpc_own_commands(box):
    """What only pib has in RPC: moving in the tree, labels, `reload`, `set_scope` and going back to a model."""
    thinking_models(box)
    p = subprocess.Popen([PIB, "--mode", "rpc", "--model", "think-one"], cwd=box.work, env=box.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def ask(kind, **fields):
        p.stdin.write(json.dumps({"id": kind, "type": kind, **fields}) + "\n")
        p.stdin.flush()
        while True:
            m = json.loads(p.stdout.readline())
            if m.get("type") == ("agent_settled" if kind == "prompt" else "response") and m.get("command") in (kind, None):
                return m

    def tell(text):
        ask("prompt", message=text)
        return ask("get_entries")["data"]["leafId"]

    signal.alarm(40)
    try:
        box.write("notes.txt", "x")
        tell(scn(call("read", path="notes.txt"), call("write", path="new.txt", content="y"), say("one done")))
        first = ask("get_fork_messages")["data"]["messages"][0]["entryId"]
        old = tell("two")
        second = ask("get_fork_messages")["data"]["messages"][1]["entryId"]
        # Back to a message: it is given back, and nothing is asked to the model.
        before = len(box.mock.requests())
        moved = ask("navigate_tree", entryId=second)
        assert moved["data"] == {"text": "two", "cancelled": False}, moved
        assert len(box.mock.requests()) == before
        assert ask("navigate_tree", entryId="nobody")["success"] is False
        tell("three")
        # To the other branch and back to the start, with a summary that names the files.
        moved = ask("navigate_tree", entryId=old, summarize=True, label="the other way")["data"]
        entries = ask("get_entries")["data"]["entries"]
        summary = next(e for e in entries if e["id"] == moved["summaryEntryId"])
        assert summary["type"] == "branch_summary" and summary["parentId"] == old, summary
        moved = ask("navigate_tree", entryId=first, summarize=True, customInstructions="Mind the gap")["data"]
        entries = ask("get_entries")["data"]["entries"]
        summary = next(e for e in entries if e["id"] == moved["summaryEntryId"])
        assert summary["details"] == {"readFiles": ["notes.txt"], "modifiedFiles": ["new.txt"]}, summary
        assert "Mind the gap" in json.dumps(box.mock.body()) and moved["text"].startswith("<<SCN")
        assert ask("set_label", entryId=first, label="start")["success"]
        labels = {e["targetId"]: e.get("label") for e in ask("get_entries")["data"]["entries"] if e["type"] == "label"}
        assert labels[first] == "start" and "the other way" in labels.values(), labels
        assert ask("set_label", entryId="nobody", label="x")["success"] is False
        # The models to switch among, both ways.
        assert ask("cycle_model", direction="backward")["data"]["model"]["id"] != "think-two"
        ask("set_scope", models=["mock/think-two:low", "mock/think-one:high"])
        found = [ask("cycle_model", **way)["data"] for way in ({}, {}, {"direction": "backward"})]
        assert [(m["model"]["id"], m["thinkingLevel"], m["isScoped"]) for m in found] == [
            ("think-two", "low", True), ("think-one", "high", True), ("think-two", "low", True)], found
        # New settings and files count after `reload`, and the session goes on.
        box.write("prompts/hoe.md", "Hoe it", box.agent)
        settings(box, steeringMode="all")
        kept = ask("get_state")["data"]["sessionId"]
        assert ask("reload")["success"]
        state = ask("get_state")["data"]
        assert (state["sessionId"], state["steeringMode"], state["model"]["id"], state["thinkingLevel"]) == (kept, "all", "think-two", "low"), state
        assert "hoe" in [c["name"] for c in ask("get_commands")["data"]["commands"]]
        p.stdin.close()
        assert p.wait(10) == 0
    finally:
        signal.alarm(0)
        p.kill()


# --------------------------------------------------------------------------------------------

# Builds pib twice, with every core: a third of the processor time of all the tests. Beside it the others would starve.
ALONE = ["self_generations"]
# They wait for most of their time. First, so that none is left for the end, and no machine has them all.
LONG = ["columns_projects_quiet", "light_sleep", "effects_same_end", "projects_widths", "effects_play", "effects_once", "plugin_events_tick_and_sleep",
        "delusional_pause_measuring", "light_sleep_after_an_effect", "crew_narrow", "delusional_doubts", "plugins_made_in_blood"]


def share(tests, part):
    """The tests of one machine: `2/3` is the second of three. Together they have each test once."""
    k, n = map(int, part.split("/"))
    assert 1 <= k <= n, part
    first = {name: i for i, name in enumerate(ALONE + LONG)}
    return sorted(tests, key=lambda t: first.get(t[0], len(first)))[k - 1::n]


def main():
    wanted = sys.argv[1:]
    import e2e_cleanup, e2e_columns, e2e_columns_projects, e2e_counts, e2e_crew, e2e_delusional, e2e_effects, e2e_grind, e2e_hub_rpc, e2e_leaders, e2e_light, e2e_login, e2e_mcp, e2e_mcp_signin, e2e_pause, e2e_plan, e2e_plugin_events, e2e_plugin_ts, e2e_plugins, e2e_projects, e2e_references, e2e_review, e2e_sandbox, e2e_self, e2e_sessions, e2e_swarm, e2e_thread_model, e2e_tui, e2e_work
    found = {**globals(), **vars(e2e_tui), **vars(e2e_swarm), **vars(e2e_leaders), **vars(e2e_crew), **vars(e2e_counts), **vars(e2e_grind), **vars(e2e_delusional), **vars(e2e_pause), **vars(e2e_projects), **vars(e2e_review), **vars(e2e_login), **vars(e2e_plan), **vars(e2e_plugins), **vars(e2e_plugin_events), **vars(e2e_plugin_ts), **vars(e2e_columns), **vars(e2e_columns_projects), **vars(e2e_light), **vars(e2e_effects), **vars(e2e_self), **vars(e2e_sessions), **vars(e2e_thread_model), **vars(e2e_cleanup), **vars(e2e_hub_rpc), **vars(e2e_work), **vars(e2e_references), **vars(e2e_mcp), **vars(e2e_mcp_signin), **vars(e2e_sandbox)}
    tests = [(n[5:], f) for n, f in found.items() if n.startswith("test_") and callable(f)]
    if wanted:
        tests = [(n, f) for n, f in tests if n in wanted]
    if not PI:
        print("skip pi_engine_*: no pi found (set PI=path)")
        tests = [(n, f) for n, f in tests if not n.startswith("pi_engine_")]
    tests = share(tests, os.environ.get("PART", "1/1"))
    failed = []

    def run(name, test):
        box = Sandbox(name, **getattr(test, "sandbox", {}))
        start = time.time()
        try:
            test(box)
        except Exception:
            failed.append(name)
            print(f"FAIL {name}  ({box.root})\n{traceback.format_exc()}", flush=True)
            box.close(False)
        else:
            print(f"ok   {name}  {time.time() - start:.1f}s", flush=True)
            box.close(True)

    for name, test in tests:
        if name in ALONE:
            run(name, test)
    with ThreadPoolExecutor(int(os.environ.get("JOBS", 4))) as pool:
        for one in [pool.submit(run, name, test) for name, test in tests if name not in ALONE]:
            one.result()
    print(f"{len(tests) - len(failed)}/{len(tests)} passed" + (f"; failed: {', '.join(failed)}" if failed else ""))
    sys.exit(1 if failed or not tests else 0)


if __name__ == "__main__":
    main()
