"""Signing in and out, with a fake OpenAI and OpenRouter on this machine. `e2e.py` runs these too.

No test contacts the real ones or opens a browser: `PIB_SIGNIN_SERVER` takes the place of their
addresses and `PIB_BROWSER` of the browser.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit
import base64, hashlib, json, os, re, stat, subprocess, threading, time, urllib.request

from e2e import PIB, call, descendants, program, say, scn, script_of

SCOPES = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def openssl(*args, data=b""):
    return subprocess.run(["openssl", *args], input=data, check=True, capture_output=True).stdout


class Accounts:
    """OpenAI's accounts, its models and OpenRouter's sign-in, as their pages describe them."""

    def __init__(self, folder):
        self.key = os.path.join(folder, "signer.pem")
        openssl("genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048", "-out", self.key)
        modulus = openssl("rsa", "-in", self.key, "-noout", "-modulus").decode().strip().split("=")[1]
        self.modulus = b64(bytes.fromhex(modulus))
        self.asked, self.refreshes, self.revoked, self.answers = [], [], [], []
        self.codes, self.live, self.access, self.spent = {}, set(), set(), set()
        # What a test may change.
        self.subject, self.scopes, self.life, self.deny, self.refusal = "user-1", SCOPES, 3600, False, None
        self.nonce, self.signer, self.models = None, None, ["gpt-6.2-sol", "gpt-6-luna"]
        self.slow, self.down, self.no_revoke = 0, False, False
        self.count, self.lock = 0, threading.Lock()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def send(self, status, body="", headers=(), kind="application/json"):
                data = (body if isinstance(body, str) else json.dumps(body)).encode()
                self.send_response(status)
                for name, value in [("Content-Type", kind), ("Content-Length", str(len(data))), *headers]:
                    self.send_header(name, value)
                self.end_headers()
                try:
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    pass  # pib no longer waits for it

            def do_GET(self):
                outer.get(self, urlsplit(self.path))

            def do_POST(self):
                outer.post(self, urlsplit(self.path).path, self.rfile.read(int(self.headers["Content-Length"])).decode())

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()

    def mint(self, kind):
        with self.lock:
            self.count += 1
            token = f"{kind}-secret-{self.count}"
        (self.live if kind == "refresh" else self.access).add(token)
        return token

    def identity(self, client, nonce):
        now = int(time.time())
        claims = {"iss": self.url, "aud": client, "exp": now + 600, "iat": now, "nonce": self.nonce or nonce, "sub": self.subject}
        text = b64(json.dumps({"alg": "RS256", "kid": "one"}).encode()) + "." + b64(json.dumps(claims).encode())
        return text + "." + b64(openssl("dgst", "-sha256", "-sign", self.signer or self.key, data=text.encode()))

    def tokens(self, client, nonce=None):
        out = {"access_token": self.mint("access"), "refresh_token": self.mint("refresh"), "expires_in": self.life, "scope": self.scopes, "token_type": "Bearer"}
        return out | ({"id_token": self.identity(client, nonce)} if nonce else {})

    def get(self, h, url):
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/api/accounts/authorize":
            self.asked.append(q)
            back = {"state": q["state"]}
            if self.deny:
                back["error"] = "access_denied"
            else:
                client = "oaiapp_7" if q["client_id"] == "dynamic_agent_client" else q["client_id"]
                back |= {"code": "code-" + q["state"][:8], "scope": self.scopes}
                if q["client_id"] == "dynamic_agent_client":
                    back["client_id"] = client
                self.codes[back["code"]] = (q, client)
            h.send(302, headers=[("Location", q["redirect_uri"] + "?" + urlencode(back))])
        elif url.path == "/auth":
            self.asked.append(q)
            self.codes["or-code"] = (q, "")
            h.send(302, headers=[("Location", q["callback_url"] + "?code=or-code")])
        elif url.path == "/.well-known/jwks.json":
            h.send(200, {"keys": [{"kty": "RSA", "alg": "RS256", "use": "sig", "kid": "one", "n": self.modulus, "e": "AQAB"}]})
        elif url.path == "/.well-known/openid-configuration":
            h.send(200, {"issuer": self.url, "revocation_endpoint": self.url + "/revoke"})
        elif url.path == "/v1/models" and self.bearer(h) in self.access:
            shown = [{"slug": m, "display_name": m, "visibility": "list"} for m in self.models]
            h.send(200, {"models": shown + [{"slug": "gpt-6-cyber", "display_name": "no", "visibility": "hide"}]})
        else:
            h.send(404, {})

    @staticmethod
    def bearer(h):
        return h.headers.get("Authorization", "").removeprefix("Bearer ")

    def post(self, h, path, body):
        if path == "/v1/responses":
            return self.respond(h, json.loads(body))
        if path == "/api/v1/auth/keys":
            f = json.loads(body)
            asked, _ = self.codes.pop(f["code"])
            good = b64(hashlib.sha256(f["code_verifier"].encode()).digest()) == asked["code_challenge"]
            return h.send(200, {"key": "sk-or-v1-$HOME-secret"}) if good else h.send(403, {"error": {"code": 403, "message": "no"}})
        f = {k: v[0] for k, v in parse_qs(body).items()}
        if path == "/revoke":
            self.revoked.append(f)
            return h.send(503 if self.no_revoke else 200)
        assert path == "/api/accounts/oauth/token", path
        if self.down:
            return h.send(503, {"error": "temporarily_unavailable"})
        if f["grant_type"] == "authorization_code":
            asked, client = self.codes.pop(f["code"], ({}, ""))
            challenge = b64(hashlib.sha256(f["code_verifier"].encode()).digest())
            good = asked and f["client_id"] == client and f["redirect_uri"] == asked["redirect_uri"] and challenge == asked["code_challenge"]
            return h.send(200, self.tokens(client, asked["nonce"])) if good and f["resource"] == asked["resource"] else h.send(400, {"error": "invalid_grant"})
        self.refreshes.append(f)
        time.sleep(self.slow)
        with self.lock:
            good = f["refresh_token"] in self.live and f["client_id"] == "oaiapp_7" and "scope" not in f
            self.live.discard(f["refresh_token"])
        if good:
            return h.send(200, self.tokens(f["client_id"]))
        h.send(400, {"error": {"code": "refresh_token_reused" if f["refresh_token"].startswith("refresh") else "invalid_grant", "message": "no"}})

    def respond(self, h, body):
        """Plays the script of the last message, like the other mock."""
        self.answers.append({"body": body, "token": self.bearer(h)})
        if self.bearer(h) not in self.access:
            return h.send(401, {"detail": "Unauthorized"})
        if self.refusal:
            status, error = self.refusal
            return h.send(status, {"error": error})
        items = body["input"]
        texts = [("".join(p.get("text", "") for p in i["content"]) if i.get("role") == "user" else None) for i in items]
        # What pib says after a pause goes on with the script that was under way.
        after_pause = ("[Message from pib]\nThe limit of the user's plan stopped", "[Message from pib]\nThe spending limit stopped")
        last = max(i for i, t in enumerate(texts) if t is not None and not t.startswith(after_pause))
        steps = script_of(texts[last])
        done = sum(1 for i in items[last:] if i.get("type") == "function_call_output")
        step = steps[done] if done < len(steps) else say("done" if steps else f"noted: {texts[last]}")
        if "tool" in step:
            item = {"type": "function_call", "id": f"fc_{len(self.answers)}", "call_id": f"call_{len(self.answers)}", "name": step["tool"], "arguments": json.dumps(step["args"]), "status": "completed"}
        else:
            item = {"type": "message", "id": f"msg_{len(self.answers)}", "role": "assistant", "status": "completed", "content": [{"type": "output_text", "text": step["text"], "annotations": []}]}
        usage = {"input_tokens": 100000, "output_tokens": 50000, "total_tokens": 150000}
        events = [
            {"type": "response.created", "response": {"id": "r"}},
            {"type": "response.output_item.added", "output_index": 0, "item": item | ({"arguments": ""} if "tool" in step else {"content": []})},
            {"type": "response.output_item.done", "output_index": 0, "item": item},
            {"type": "response.completed", "response": {"id": "r", "status": "completed", "output": [item], "usage": usage}},
        ]
        h.send(200, "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events), kind="text/event-stream")


def connect(box):
    """Gives the box its own servers and a browser that allows everything by itself."""
    server = Accounts(box.root)
    close = box.close

    def close_both(ok):
        close(ok)
        server.stop()

    box.close = close_both
    browser = box.write("browser", '#!/bin/sh\necho "$1" >>"$0.log"\nexec curl -s -L -o "$0.html" "$1"\n', box.root)
    os.chmod(browser, 0o755)
    box.env.update(PIB_SIGNIN_SERVER=server.url, PIB_BROWSER=browser)
    for name in list(box.env):
        if name.endswith("_API_KEY") or name.startswith("SSH_"):
            box.env.pop(name)
    return server


def account(box, provider="openai"):
    with open(os.path.join(box.agent, "auth.json")) as f:
        return json.load(f).get(provider)


def change(box, provider="openai", **fields):
    path = os.path.join(box.agent, "auth.json")
    with open(path) as f:
        doc = json.load(f)
    doc[provider].update(fields)
    with open(path, "w") as f:
        json.dump(doc, f)


def everything_written(box):
    """What pib left in its folder, besides the accounts."""
    out = []
    for folder, _, files in os.walk(box.agent):
        for name in files:
            if name != "auth.json":
                with open(os.path.join(folder, name), errors="replace") as f:
                    out.append(f.read())
    return "\n".join(out)


def test_login_with_a_key(box):
    box.env.pop("OPENAI_API_KEY", None)
    got = box.pib("auth", "login", "openai", "--api-key", stdin="sk-first-secret\n")
    assert "Saved the key of OpenAI" in got.stdout and "secret" not in got.stdout + got.stderr, got
    path = os.path.join(box.agent, "auth.json")
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600 and account(box) == {"type": "api_key", "key": "sk-first-secret"}
    # The key is what a request goes with, before the one in the environment.
    box.env["DEEPSEEK_API_KEY"] = "sk-of-the-environment"
    with open(os.path.join(box.agent, "models.json")) as f:
        models = json.load(f)
    models["providers"]["deepseek"] = {"baseUrl": f"http://127.0.0.1:{box.mock.port}/v1"}
    box.write("models.json", models, box.agent)
    got = box.pib("auth", "login", "DeepSeek", stdin="sk-stored-secret")
    assert "goes before DEEPSEEK_API_KEY" in got.stdout, got.stdout
    box.pib("--provider", "deepseek", "-p", "hello")
    assert box.mock.requests()[-1]["auth"] == "Bearer sk-stored-secret", box.mock.requests()[-1]
    listed = box.pib("auth").stdout
    assert re.search(r"openai\s+key in auth.json", listed) and re.search(r"deepseek\s+key in auth.json", listed), listed
    got = box.pib("auth", "logout", "deepseek")
    assert "DEEPSEEK_API_KEY is set" in got.stdout, got.stdout
    box.pib("--provider", "deepseek", "-p", "hello")
    assert box.mock.requests()[-1]["auth"] == "Bearer sk-of-the-environment"
    assert account(box, "deepseek") is None and account(box)["key"] == "sk-first-secret"
    # A key never goes as an argument, where other programs would see it.
    assert box.pib("auth", "login", "openai", "sk-x", check=2).stderr.startswith("usage: pib auth")
    assert "No key was given" in box.pib("auth", "login", "openai", "--api-key", check=1).stderr


def test_login_chatgpt(box):
    server = connect(box)
    got = box.pib("auth", "login", "chatgpt")
    assert "You're using your ChatGPT plan" in got.stdout and "https://chatgpt.com/settings/usage" in got.stdout, got
    asked = server.asked[0]
    assert asked["client_id"] == "dynamic_agent_client" and asked["agent_name_hint"] == "pib" and asked["scope"] == SCOPES, asked
    assert asked["resource"] == "https://api.openai.com/v1" and asked["code_challenge_method"] == "S256", asked
    assert re.fullmatch(r"http://127\.0\.0\.1:\d+/auth/callback", asked["redirect_uri"]), asked
    assert re.fullmatch(r"urn:uuid:[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", asked["ext_agent_host_id"]), asked
    kept = account(box)
    assert kept["type"] == "oauth" and kept["models"] == ["gpt-6.2-sol", "gpt-6-luna"], kept
    assert kept["registration"] == {"clientId": "oaiapp_7", "hostId": asked["ext_agent_host_id"], "subject": "user-1"}, kept
    assert stat.S_IMODE(os.stat(os.path.join(box.agent, "auth.json")).st_mode) == 0o600
    assert "Go back to pib" in open(os.path.join(box.root, "browser.html")).read()
    # Only the plan's models are offered, and a request is one that the plan takes.
    listed = [line.split()[1] for line in box.pib("--list-models", "openai/").stdout.splitlines()[1:]]
    assert sorted(listed) == ["gpt-6-luna", "gpt-6.2-sol"], listed
    out = box.pib("--provider", "openai", "--mode", "json", "hello there").stdout
    sent = server.answers[-1]
    assert sent["token"] == kept["access"] and sent["body"]["model"] == "gpt-6.2-sol", sent
    assert sent["body"]["store"] is False and sent["body"]["stream"] is True
    refused = {"max_output_tokens", "prompt_cache_retention", "prompt_cache_options", "metadata", "temperature", "top_p", "tools", "user", "previous_response_id"}
    assert not refused & set(sent["body"]), sorted(sent["body"])
    kinds = [i.get("type") or i["role"] for i in sent["body"]["input"]]
    assert kinds == ["additional_tools", "developer", "user"], kinds
    # The plan pays: the cost is what the tokens would, and says that it isn't charged.
    ends = [e["message"] for e in map(json.loads, out.splitlines()) if e["type"] == "message_end" and e["message"]["role"] == "assistant"]
    assert ends[0]["usage"]["cost"]["total"] == ends[0]["usage"]["planCost"] > 0 and ends[0]["usage"]["output"] == 50000, ends
    assert "secret" not in out + everything_written(box)
    assert re.search(r"openai\s+ChatGPT plan", box.pib("auth").stdout)


def test_login_refuses_what_does_not_fit(box):
    server = connect(box)

    def fails(pattern):
        got = box.pib("auth", "login", "openai", check=1)
        assert re.search(pattern, got.stderr), got.stderr
        assert "secret" not in got.stdout + got.stderr
        assert (account(box) or {}).get("type") != "oauth", account(box)

    server.deny = True
    fails("not allowed in the browser")
    server.deny = False
    server.nonce = "another"
    fails("another sign-in")
    server.nonce = None
    other = os.path.join(box.root, "other.pem")
    openssl("genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048", "-out", other)
    server.signer = other
    fails("signature")
    server.signer = None
    server.scopes = SCOPES.replace(" chatgpt.tokens.use.direct", "")
    fails("without allowing the use of your ChatGPT plan")
    # The app that was registered then is the one that signs in now, from the same host.
    server.scopes = SCOPES
    box.pib("auth", "login", "openai")
    assert server.asked[-1]["client_id"] == "oaiapp_7" and "agent_name_hint" not in server.asked[-1], server.asked[-1]
    assert len({a["ext_agent_host_id"] for a in server.asked}) == 1
    # Somebody else's account does not take the place of this one, unless it is asked for.
    server.subject, before = "user-2", account(box)
    assert "another ChatGPT account" in box.pib("auth", "login", "openai", check=1).stderr
    assert account(box) == before
    box.pib("auth", "login", "openai", "--another")
    assert account(box)["registration"]["subject"] == "user-2" and server.asked[-1]["client_id"] == "dynamic_agent_client"


def test_login_from_another_machine(box):
    server = connect(box)
    t = box.term("auth", "login", "openai", "--no-browser", cols=200)
    assert t.wait_for(r"paste it here"), t.screen.text()
    page = re.search(r"http://127\.0\.0\.1:\d+/api/\S+", re.sub(r"\n(?=\S)", "", t.screen.text())).group()
    assert not os.path.exists(os.path.join(box.root, "browser.log"))

    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *_):
            return None

    try:
        urllib.request.build_opener(Stay).open(page)
        raise AssertionError("no redirect")
    except urllib.error.HTTPError as e:
        address = e.headers["Location"]
    t.send(address.replace("state=", "state=x") + "\r")
    assert t.wait_for(r"from another sign-in"), t.screen.text()
    t.send(address + "\r")
    assert t.wait_for(r"You're using your ChatGPT plan"), t.screen.text()
    assert "code-" not in t.screen.text() and t.close() == 0
    assert account(box)["type"] == "oauth"


def test_login_renews_once(box):
    """Many sessions find the token about to end at the same time."""
    server = connect(box)
    box.pib("auth", "login", "openai")
    first = account(box)
    change(box, expires=int(time.time() * 1000) + 60_000)
    server.slow = 0.5
    runs = [subprocess.Popen([PIB, "--provider", "openai", "-p", f"hello {i}"], cwd=box.work, env=box.env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for i in range(6)]
    for i, run in enumerate(runs):
        out, err = run.communicate(timeout=60)
        assert run.returncode == 0 and f"noted: hello {i}" in out, (out, err)
    assert len(server.refreshes) == 1, server.refreshes
    now = account(box)
    assert now["refresh"] in server.live and now["access"] != first["access"] and now["registration"] == first["registration"], now
    assert {a["token"] for a in server.answers} == {now["access"]}
    # A server that is down ends nothing: the token still has a minute.
    change(box, expires=int(time.time() * 1000) + 60_000)
    server.down = True
    box.pib("--provider", "openai", "-p", "hello")
    assert account(box)["refresh"] == now["refresh"]
    # Once the sign-in is over, it says so and stops asking.
    server.down, server.slow = False, 0
    server.live.clear()
    got = box.pib("--provider", "openai", "-p", "hello", check=1)
    assert re.search(r"sign-in has ended[\s\S]*pib auth login openai", got.stderr) and "secret" not in got.stderr, got.stderr
    asked = len(server.refreshes)
    assert "has ended" in box.pib("--provider", "openai", "-p", "hello", check=1).stderr and len(server.refreshes) == asked
    assert account(box)["access"] == "" and account(box)["registration"]["clientId"] == "oaiapp_7"


def test_login_serves_threads(box):
    server = connect(box)
    box.pib("auth", "login", "openai")
    change(box, expires=0)
    task = scn(call("bash", command="env"), say("thread done"))
    prompt = scn(call("thread_spawn", name="one", task=task), call("thread_wait"), say("all done"))
    got = box.pib("--provider", "openai", "--threads", "--max-cost", "100", "-p", prompt)
    assert "all done" in got.stdout, got
    assert len(server.refreshes) == 1 and {a["token"] for a in server.answers} == {account(box)["access"]}
    # Commands don't see the tokens, nor does anything that pib writes.
    shown = json.dumps([a["body"] for a in server.answers])
    assert "PATH=" in shown, shown[-3000:]
    assert "access-secret" not in shown and "refresh-secret" not in shown
    assert "-secret-" not in everything_written(box)
    assert "nothing is charged" in got.stderr, got.stderr


def test_login_plan_limit(box):
    server = connect(box)
    box.pib("auth", "login", "openai")
    server.refusal = (429, {"type": "rate_limit_error", "code": "subscription_sharing_usage_limit_exceeded", "message": "Rate limit reached"})
    got = box.pib("--provider", "openai", "-p", "hello", check=1)
    assert re.search(r"usage limit of your ChatGPT plan is reached[\s\S]*https://chatgpt.com/settings/usage", got.stderr), got.stderr
    assert len(server.answers) == 1, "it was tried again"


def test_logout_chatgpt(box):
    server = connect(box)
    box.pib("auth", "login", "openai")
    before = account(box)
    got = box.pib("auth", "logout", "openai")
    assert got.stdout == "Signed out of ChatGPT.\n", got
    assert server.revoked == [{"token": before["refresh"], "token_type_hint": "refresh_token", "client_id": "oaiapp_7"}], server.revoked
    assert account(box) == {"type": "signed_out", "registration": before["registration"]}, account(box)
    assert "nothing stored" in box.pib("auth", "logout", "openai", check=1).stderr
    assert "No API key for openai" in box.pib("--provider", "openai", "-p", "x", check=1).stderr
    # OpenAI can't be reached: it is gone from here, and the user knows about the rest.
    box.pib("auth", "login", "openai")
    assert server.asked[-1]["client_id"] == "oaiapp_7"
    server.no_revoke = True
    got = box.pib("auth", "logout", "openai")
    assert "did not confirm" in got.stdout and "access" not in account(box), got


def test_login_is_hidden_from_the_model(box):
    """`read`, `grep`, `write` and `edit` don't reach the keys and tokens, nor do the variables of a command."""
    connect(box)
    box.pib("auth", "login", "chatgpt")
    before = account(box)
    box.write("project/auth.json", '{"note": "of the project"}')
    os.symlink(box.agent, os.path.join(box.work, "folder"))
    path = os.path.join(box.agent, "auth.json")
    refused = [call("read", path=path), call("read", path="folder/auth.json"), call("grep", pattern="refresh", path=path),
               call("write", path=path, content="{}"), call("edit", path="folder/auth.json", edits=[{"oldText": "oauth", "newText": "x"}])]
    allowed = [call("grep", pattern="note|refresh", path=box.root), call("grep", pattern="of the project", path="."),
               call("read", path="project/auth.json"), call("bash", command="env | grep -i token")]
    page = os.path.join(box.root, "session.html")
    # As ripgrep answers for the lines of every file below where it runs.
    program(box, "rg", """for f in $(find . -name auth.json); do
  printf '{"type":"match","data":{"path":{"text":"%s"},"line_number":1,"lines":{"text":"found: %s"}}}\\n' "$f" "$(head -c 60 "$f" | tr -d '\\n"')"
done""")
    box.pib("--provider", "mock", "--tools", "read,grep,write,edit,bash", "-p", scn({"parallel": refused + allowed}, say("done")))
    said = [r["text"] for r in box.mock.requests()[-1]["toolResults"]]
    assert len(said) == 9, said
    assert all(re.match(r"Refusing to (read|write) ", text) for text in said[:5]), said
    assert re.findall(r"\S*auth\.json", said[5]) == ["work/project/auth.json"], said[5]
    assert "of the project" in said[6] and "of the project" in said[7], said
    kept = everything_written(box)
    sessions = [os.path.join(at, f) for at, _, files in os.walk(os.path.join(box.agent, "sessions")) for f in files if f.endswith(".jsonl")]
    box.pib("--export", sessions[0], page)
    with open(page) as f:
        kept += f.read()
    for token in (before["access"], before["refresh"]):
        assert token not in "".join(said) + kept
    assert account(box) == before


def test_login_openrouter(box):
    server = connect(box)
    got = box.pib("auth", "login", "openrouter")
    assert "Signed in to OpenRouter" in got.stdout and "secret" not in got.stdout + got.stderr, got
    assert re.fullmatch(r"http://127\.0\.0\.1:\d+/oauth/callback/[\w-]{40,}", server.asked[0]["callback_url"]), server.asked
    # The key is text, whatever it looks like.
    assert account(box, "openrouter") == {"type": "api_key", "key": "sk-or-v1-$$HOME-secret"}
    with open(os.path.join(box.agent, "models.json")) as f:
        models = json.load(f)
    models["providers"]["openrouter"] = {"baseUrl": f"http://127.0.0.1:{box.mock.port}/v1"}
    box.write("models.json", models, box.agent)
    box.pib("--provider", "openrouter", "-p", "hello")
    assert box.mock.requests()[-1]["auth"] == "Bearer sk-or-v1-$HOME-secret"
    # As pi keeps the same key.
    change(box, "openrouter", type="oauth", access="sk-or-of-pi", refresh="", expires=9007199254740991)
    box.pib("--provider", "openrouter", "-p", "hello")
    assert box.mock.requests()[-1]["auth"] == "Bearer sk-or-of-pi"


def test_login_fire_pass(box):
    """A key of Fire Pass opens one route only, and that is the one used."""
    with open(os.path.join(box.agent, "models.json")) as f:
        models = json.load(f)
    models["providers"]["fireworks"] = {"baseUrl": f"http://127.0.0.1:{box.mock.port}"}
    box.write("models.json", models, box.agent)
    box.write("settings.json", {"defaultProvider": "fireworks", "defaultModel": "accounts/fireworks/models/kimi-k3"}, box.agent)
    got = box.pib("auth", "login", "fireworks", stdin="fpk_secret")
    assert "Fire Pass" in got.stdout, got
    out = box.pib("--mode", "json", "hello").stdout
    sent = box.mock.requests()[-1]
    assert box.mock.body()["model"] == "accounts/fireworks/routers/kimi-fast-latest" and "fpk_secret" in sent["auth"], sent
    assert box.mock.body()["max_tokens"] == 131072, box.mock.body()["max_tokens"]
    assert '"total":0' in out.replace(" ", ""), out[-2000:]
    listed = [line.split()[1] for line in box.pib("--list-models", "fireworks/").stdout.splitlines()[1:]]
    assert listed == ["accounts/fireworks/routers/kimi-fast-latest"], listed
    # A usual key has them all.
    box.pib("auth", "login", "fireworks", stdin="fw_secret")
    box.pib("-p", "hello")
    assert box.mock.body()["model"] == "accounts/fireworks/models/kimi-k3"


class Screen:
    """pib in a terminal, with nothing of what was typed in secret ever on it."""

    def __init__(self, box, *args, **size):
        self.t = box.term("--no-threads", *args, **size)
        self.see(r"mock/mock-model ")

    def see(self, pattern, timeout=10):
        assert self.t.wait_for(pattern, timeout), f"no {pattern!r} in:\n{self.t.screen.text(35)}"

    def do(self, keys, pattern=None):
        self.t.send(keys, 0.15)
        if pattern:
            self.see(pattern)

    def leave(self):
        self.do("\x03")
        self.do("\x04")
        assert self.t.close() == 0, self.t.status


def test_tui_login_with_a_key(box):
    for name in ("OPENAI_API_KEY", "DEEPSEEK_API_KEY"):
        box.env.pop(name, None)
    with open(os.path.join(box.agent, "models.json")) as f:
        models = json.load(f)
    models["providers"]["azure"] = {"baseUrl": ""}
    box.write("models.json", models, box.agent)
    ui = Screen(box)
    ui.do("/login\r", r"Connect a provider[\s\S]*❯ Anthropic +Claude · key\n  OpenAI +GPT · ChatGPT plan, or a key\n  Google +Gemini · key\n  OpenRouter +models of many providers · sign-in, or a key\n")
    ui.do("coding plan", r"Z\.AI\s+key, or GLM Coding Plan")
    ui.do("\x15plan", r"Kimi")
    ui.do("\x15deepseek", r"❯ DeepSeek")
    ui.do("\r", r"Key of DeepSeek[\s\S]*not shown")
    # Pasted, as terminals mark it, with the blanks that come along.
    ui.do("\x1b[200~ sk-very-secret \x1b[201~", r"❯ •{10,}")
    ui.do("\r", r"✓ Saved the key of DeepSeek[\s\S]*/model deepseek/")
    assert account(box, "deepseek") == {"type": "api_key", "key": "sk-very-secret"}
    ui.do("/model deepseek/\r", r"❯ .*deepseek-")
    ui.do("\x1b")
    # What another provider needs besides the key is asked afterwards, and can be read.
    ui.do("/login azure\r", r"Key of Azure")
    ui.do("azure-secret\r", r"name of your Azure resource")
    ui.do("my-resource", r"❯ my-resource")
    ui.do("\r", r"Saved the key of Azure")
    assert account(box, "azure")["env"] == {"AZURE_OPENAI_RESOURCE_NAME": "my-resource"}
    # A key by mistake after the command is not repeated; leaving changes nothing.
    ui.do("/login sk-other-secret-thing\r", r"knows no provider of that name")
    ui.do("/login deepseek\r", r"Key of DeepSeek")
    ui.do("half\x1b")
    ui.do("hello there\r", r"noted:\s*hello there")
    ui.do("/logout\r", r"Forget the account of[\s\S]*DeepSeek")
    ui.do("\x1b")
    ui.do("/logout deepseek\r", r"Removed the key of DeepSeek")
    assert account(box, "deepseek") is None and account(box, "azure")
    shown = ui.t.screen.text().replace("/login sk-other-secret-thing", "")
    assert "secret" not in shown, shown
    ui.leave()
    assert "secret" not in everything_written(box) + json.dumps(box.mock.requests())


def test_tui_login_chatgpt(box):
    server = connect(box)
    ui = Screen(box)
    ui.do("/login openai\r", r"❯ Continue with ChatGPT")
    ui.do("\r", r"✓ You're using your ChatGPT plan[\s\S]*https://chatgpt.com/settings/usage[\s\S]*/model openai/")
    ui.do("/model gpt-6.2-sol\r", r"openai/gpt-6\.2-sol[^\n]*ChatGPT plan")
    ui.do("hello there\r", r"noted:\s*hello there")
    ui.do("/max-cost 50\r", r"has spent about \$\d+\.\d\d of your plan, not\s+charged,\s+of\s+a\s+limit\s+of\s+\$50")
    assert server.answers[-1]["token"] == account(box)["access"]
    # Signed out, the session that was using it goes on with the usual model.
    ui.do("/logout openai\r", r"✓ Signed out of ChatGPT")
    ui.see(r"This session was using it[\s\S]*mock/mock-model ")
    assert len(server.revoked) == 1
    ui.do("and now?\r", r"noted:\s*and now")
    # The user gives up in the middle, and then finishes by hand.
    box.write("browser", "#!/bin/sh\nexit 1\n", box.root)
    os.chmod(os.path.join(box.root, "browser"), 0o755)
    ui.do("/login openai\r", r"Use another ChatGPT account")
    ui.do("\r", r"address that it ends at")
    ui.do("http://127.0.0.1:1/x\r", r"Paste the whole address")
    ui.do("\x1b", r"Not signed in: nothing has changed")
    ui.do("still here\r", r"still here")
    ui.leave()
    assert "secret" not in everything_written(box)


def test_tui_login_serves_leaders(box):
    """Signing in from one leader reaches one that was open already, and the ones that come later."""
    server = connect(box)
    ui = Screen(box)
    ui.do("/leader early\r", r"2 early")
    ui.do("/login openai\r", r"❯ Continue with ChatGPT")
    ui.do("\r", r"using your ChatGPT plan")
    ui.do("/leader late\r", r"3 late")
    for keys, name in (("", "late"), ("\x1b1", "first")):
        ui.do(keys + "/model gpt-6.2-sol\r", r"openai/gpt-6\.2-sol[^\n]*ChatGPT plan")
        ui.do(f"hello from {name}\r", rf"noted:\s*hello from {name}")
    assert [a["token"] for a in server.answers] == [account(box)["access"]] * 2, server.answers
    ui.leave()


def newcomer(box):
    """Someone who has just installed pib: no key and no settings anywhere."""
    for name in ("settings.json", "models.json"):
        os.remove(os.path.join(box.agent, name))
    keep = ("PATH", "HOME", "TERM", "LANG", "TMPDIR", "PIB_AGENT_DIR", "PI_CODING_AGENT_DIR", "PI_OFFLINE", "GIT_CONFIG_GLOBAL")
    box.env = {k: v for k, v in box.env.items() if k in keep}


def test_tui_first_run(box):
    newcomer(box)
    t = box.term("--max-cost", "2")

    def see(pattern, keys=None):
        if keys:
            t.send(keys, 0.15)
        assert t.wait_for(pattern, 10), f"no {pattern!r} in:\n{t.screen.text(35)}"

    see(r"Type /login to start[\s\S]*ANTHROPIC_API_KEY[\s\S]*docs/providers\.md")
    assert "No API key" not in t.screen.text() and t.status is None
    # What needs a model says what is missing; what doesn't, works.
    see(r"no models yet: connect a provider first, with /login", "/model\r")
    see(r"/scoped-models", "/help\r")
    see(r"echo still-here[\s\S]*still-here", "!echo still-here\r")
    # A message too soon is not lost, and leads to the list.
    see(r"Connect a provider first\. Your message stays[\s\S]*Connect a provider ─", "hello there\r")
    see(r"▌ hello there", "\x1b")
    # The view with columns says the same, and nothing goes past it there, not even a side question.
    see(r"\bfree\b[\s\S]*Type /login to start[\s\S]*▌ hello there", "\x0e")
    see(r"Connect a provider first\. Your message stays[\s\S]*Connect a provider ─", "\r")
    see(r"▌ hello there", "\x1b")
    see(r"Connect a provider ─[\s\S]*", "\x15/btw is it so?\r")
    see(r"▌ /btw is it so\?", "\x1b")
    see(r"▌ hello there", "\x15hello there\x0e")
    assert not box.mock.requests() and " pib 0." in t.screen.text(), t.screen.text()
    see(r"❯ DeepSeek", "\rdeepseek")
    see(r"Key of DeepSeek", "\r")
    # From here on DeepSeek is the mock. Before, an address of one's own would count as a server that needs no key.
    box.write("models.json", {"providers": {"deepseek": {"baseUrl": f"http://127.0.0.1:{box.mock.port}/v1"}}}, box.agent)
    see(r"Saved the key of DeepSeek[\s\S]*Ready, with deepseek/\S+\. /model has the others\.", "sk-new\r")
    see(r"deepseek/\S+ +\w+ ")
    see(r"noted:\s*hello there", "\r")
    # Without its only account it waits again.
    os.remove(os.path.join(box.agent, "models.json"))
    see(r"Removed the key of DeepSeek", "/logout deepseek\r")
    see(r"(?s)Removed the key.*Connect a provider first", "and now?\r")
    t.send("\x1b", 0.3)
    t.send("\x03", 0.15)
    t.send("\x04", 0.15)
    assert t.close() == 0, t.status


def test_first_run_without_the_interface(box):
    newcomer(box)
    for flags in (["-p"], ["-p", "--threads"], ["--mode", "json"]):
        said = box.pib(*flags, "hello", check=1).stderr
        assert said.count("No API key found: set ANTHROPIC_API_KEY") == 1 and "pib auth login" in said, said
    # What comes with the command waits in the box.
    t = box.term("tidy this up")
    assert t.wait_for(r"Type /login to start[\s\S]*▌ tidy this up", 10), t.screen.text(35)
    t.send("\x03", 0.15)
    t.send("\x04", 0.15)
    assert t.close() == 0, t.status
