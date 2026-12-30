#!/usr/bin/env python3
"""End-to-end tests for pib against the scripted mock LLM (no real model is ever called).

usage: python3 tests/e2e.py [NAME ...]     (PIB=path overrides the binary under test)

The `pi_engine_*` tests drive a real pi (PI=path, else `pi` on PATH) against the mock and are
skipped when there is none.

Needs node (for bench/mock-llm.mjs) and git. Each test gets its own throwaway HOME, agent
directory and working directory; a failing test leaves them behind for inspection.
"""
import base64, json, os, shutil, signal, socket, subprocess, sys, tempfile, threading, time, traceback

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
        self.proc = subprocess.Popen(
            ["node", MOCK, "--port", "0", "--log", self.log, *flags], stdout=subprocess.PIPE, text=True
        )
        self.port = int(self.proc.stdout.readline().split()[1])

    def requests(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return [json.loads(line) for line in f]

    def stop(self):
        self.proc.kill()
        self.proc.wait()


class Sandbox:
    def __init__(self, name, window=200_000, settings=None, https=None, mock=()):
        self.root = os.path.realpath(tempfile.mkdtemp(prefix=f"pib-e2e-{name}-"))
        self.agent = os.path.join(self.root, "agent")
        self.work = os.path.join(self.root, "work")
        home = os.path.join(self.root, "home")
        for d in (self.agent, self.work, home):
            os.makedirs(d)
        certificate = make_certificate(self.root) if https else None
        flags = ["--cert", certificate[0], "--key", certificate[1]] if certificate else []
        self.mock = Mock(self.root, flags + (["--http1"] if https == "http1" else []) + list(mock))
        model = {"id": "mock-model", "contextWindow": window, "maxTokens": 8000}
        url = f"{'https' if https else 'http'}://127.0.0.1:{self.mock.port}"
        providers = {
            "mock": {"baseUrl": url + "/v1", "api": "openai-completions", "apiKey": "k", "models": [model]},
            "mockant": {"baseUrl": url, "api": "anthropic-messages", "apiKey": "k", "models": [model]},
        }
        self.write("models.json", {"providers": providers}, self.agent)
        defaults = {"defaultProvider": "mock", "defaultModel": "mock-model"}
        self.write("settings.json", {**defaults, **(settings or {})}, self.agent)
        self.env = {
            k: v for k, v in os.environ.items() if not k.startswith(("PI_", "PIB_", "GIT_")) and "API_KEY" not in k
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
        return Term([PIB, *args], env=self.env, cwd=self.work, rows=rows, cols=cols)

    def close(self, ok):
        self.mock.stop()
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
        shell = ask("bash", command="printf 'a\\n'; exit 3")["data"]
        assert shell["exitCode"] == 3 and shell["output"] == "a\n", shell
        assert ask("set_model", provider="x", modelId="y")["success"] is False
        p.stdin.close()
        assert p.wait(10) == 0
    finally:
        signal.alarm(0)
        p.kill()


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


def test_threads_talk_and_stop(box):
    talk_and_stop(box)


def talk_and_stop(box, *flags):
    marker = f"sleep 31.{os.getpid()}"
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


def test_tui_prompt_template(box):
    template(box)
    t = box.term()
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send("/help\r")
    assert t.wait_for(r"/greet\s+Greets someone", 10), t.screen.text()
    t.send('/greet "Grace Hopper"\r')
    assert t.wait_for(r"greeted", 10), t.screen.text()
    assert box.mock.requests()[-1]["lastUser"].endswith("Say hi to Grace Hopper; all: Grace Hopper")
    t.send("\x04")
    assert t.close() == 0, t.status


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


# --------------------------------------------------------------------------------------------

def main():
    wanted = sys.argv[1:]
    tests = [(n[5:], f) for n, f in globals().items() if n.startswith("test_") and callable(f)]
    if wanted:
        tests = [(n, f) for n, f in tests if n in wanted]
    if not PI:
        print("skip pi_engine_*: no pi found (set PI=path)")
        tests = [(n, f) for n, f in tests if not n.startswith("pi_engine_")]
    failed = []
    for name, test in tests:
        box = Sandbox(name, **getattr(test, "sandbox", {}))
        start = time.time()
        try:
            test(box)
        except Exception:
            failed.append(name)
            print(f"FAIL {name}  ({box.root})")
            traceback.print_exc()
            box.close(False)
        else:
            print(f"ok   {name}  {time.time() - start:.1f}s")
            box.close(True)
    print(f"{len(tests) - len(failed)}/{len(tests)} passed" + (f"; failed: {', '.join(failed)}" if failed else ""))
    sys.exit(1 if failed or not tests else 0)


if __name__ == "__main__":
    main()
