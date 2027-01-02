#!/usr/bin/env python3
"""Does pib solve more when it can search the web, and at what cost? pib as it comes, with the plugin `web` (Context.dev) and with
the MCP server of Exa.

    set -a; . ./.env; set +a          # ANTHROPIC_API_KEY, EXA_API_KEY and CONTEXT_DEV_API_KEY
    python3 bench/web.py --max-cost 1 [--model claude-haiku-5-5] [--repeat 3] [--only a,b]
    python3 bench/web.py --report bench/results/web-....json      print a saved result again
    python3 bench/web.py --selftest                               check the tasks, free

Every run is a new container with the published pib and the files of one task of bench/web_tasks.py. The three ways of a repetition
run one after another, in random order. The check is hidden and runs in another container, without network.

pib as it comes is not without a web: its commands reach the internet, so the model can use curl with an address that it knows. That
is what anyone has before adding a service, so it is what the services are compared with.

Nothing in the container has a key: the requests go through this program, which puts them, counts what each run uses and stops at
--max-cost. The searches are paid by the accounts of the keys and are not in that limit; `searches` and `reads` say how many there were.
"""
import argparse, collections, concurrent.futures, http.client, http.server, json, os, random, secrets, ssl, statistics, subprocess, sys, tempfile, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from stats import bootstrap, success_interval  # noqa: E402
from web_tasks import TASKS  # noqa: E402

IMAGE, CHECKER, PIB = "pib-bench-web", "python:3.15-slim", "0.1.4-alpha"
WAYS = ("plain", "context", "exa")
# Dollars per million, as in bench/gateway.mjs: input, output and input from the cache, and the same for a request of over 100,000 tokens.
PRICES = {"claude-haiku-5-5": ((0.1, 0.5, 0.01), (0.5, 2.5, 0.05))}
PLACES = {"model": ("api.anthropic.com", "x-api-key", "{}", "ANTHROPIC_API_KEY"),
          "exa": ("mcp.exa.ai", "x-api-key", "{}", "EXA_API_KEY"),
          "search": ("s.context.dev", "Authorization", "Bearer {}", "CONTEXT_DEV_API_KEY"),
          "read": ("r.context.dev", "Authorization", "Bearer {}", "CONTEXT_DEV_API_KEY")}


def price(model, u):
    """What a request cost, from the usage that the API tells."""
    made = u.get("cache_creation_input_tokens") or 0
    long = (u.get("cache_creation") or {}).get("ephemeral_1h_input_tokens") or 0
    plain, read = u.get("input_tokens") or 0, u.get("cache_read_input_tokens") or 0
    a, b, c = PRICES[model][plain + made + read > 100_000]
    return (plain * a + (made - long) * a * 1.25 + long * a * 2 + read * c + (u.get("output_tokens") or 0) * b) / 1e6

# In the container, 127.0.0.1:9000 is this program: pib only talks to a server without TLS when it is on its own machine.
FORWARD = """
import socket, sys, threading
def pour(a, b):
    try:
        while data := a.recv(65536): b.sendall(data)
    except OSError: pass
    finally:
        try: b.shutdown(socket.SHUT_WR)
        except OSError: pass
s = socket.create_server(("127.0.0.1", 9000))
while True:
    near, _ = s.accept()
    far = socket.create_connection(("host.docker.internal", int(sys.argv[1])))
    for pair in ((near, far), (far, near)): threading.Thread(target=pour, args=pair, daemon=True).start()
"""


def docker(*args, timeout=180, check=True, **more):
    p = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout, **more)
    if check and p.returncode: raise RuntimeError(f"docker {args[0]}: {p.stderr[-800:]}")
    return p


class Relay(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, model, limit, folder):
        self.token, self.model, self.limit, self.spent, self.held, self.lock = secrets.token_hex(12), model, limit, 0.0, 0.0, threading.Lock()
        self.rows, self.log = collections.defaultdict(list), open(os.path.join(folder, "requests.jsonl"), "a")
        self.few = threading.Semaphore(4)       # the free plan of Context.dev takes five at once
        super().__init__(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.serve_forever, daemon=True).start()
        # pib asks more of api.anthropic.com than of other addresses, so for the container this is that one.
        self.cert, key = os.path.join(folder, "cert.pem"), os.path.join(folder, "key.pem")
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=api.anthropic.com", "-addext", "subjectAltName=DNS:api.anthropic.com",
                        "-keyout", key, "-out", self.cert], check=True, capture_output=True)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.cert, key)
        self.safe = http.server.ThreadingHTTPServer(("127.0.0.1", 0), type("Safe", (Handler,), {"relay": self}))
        self.safe.daemon_threads = True
        self.safe.socket = context.wrap_socket(self.safe.socket, server_side=True, do_handshake_on_connect=False)
        threading.Thread(target=self.safe.serve_forever, daemon=True).start()

    def note(self, run, **row):
        with self.lock:
            self.rows[run].append(row)
            self.log.write(json.dumps({"run": run, **row}) + "\n"), self.log.flush()


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version, relay = "HTTP/1.1", None

    def log_message(self, *_): pass

    def refuse(self, status, why):
        data = json.dumps({"message": why}).encode()
        self.send_response(status), self.send_header("Content-Type", "application/json"), self.send_header("Content-Length", str(len(data))), self.end_headers()
        self.wfile.write(data)

    def do_GET(self): self.refuse(405, "only POST")

    def do_DELETE(self): self.refuse(405, "only POST")

    def do_POST(self):
        server, raw = self.relay or self.server, self.rfile.read(int(self.headers.get("Content-Length") or 0))
        given = (self.headers.get("x-api-key") or self.headers.get("Authorization") or "").removeprefix("Bearer ")
        place, _, path = ("model", "", self.path.lstrip("/")) if self.relay else self.path.lstrip("/").partition("/")
        if not given.startswith(server.token + ".") or place not in PLACES: return self.refuse(401, "unknown benchmark key")
        run, (host, header, form, key) = given[len(server.token) + 1:], PLACES[place]
        body, row, hold = json.loads(raw), {"to": place, "start": time.time()}, 0.0
        if place == "model":
            if body.get("model") != server.model or path.partition("?")[0] != "v1/messages": return self.refuse(400, "not in this benchmark")
            hold = price(server.model, {"cache_creation_input_tokens": len(raw) // 3, "output_tokens": body.get("max_tokens", 0)})
            with server.lock:
                full = server.spent + server.held + hold > server.limit
                if not full: server.held += hold
            if full:
                server.note(run, **row, refused="budget")
                return self.refuse(400, "the benchmark reached its spending limit")
        elif place == "exa":
            row["method"], row["tool"] = body.get("method"), (body.get("params") or {}).get("name")
            if row["tool"] not in (None, "web_search_exa", "web_fetch_exa"): return self.refuse(403, "not in this benchmark")
        headers = {k: v for k, v in self.headers.items() if k.lower() in ("content-type", "accept", "user-agent", "mcp-session-id", "mcp-protocol-version", "mcp-method", "mcp-name", "x-timeout") or k.lower().startswith("anthropic-")}
        headers[header] = form.format(os.environ.get(key, ""))
        cost, tail, answer, rest, usage, whole = hold, b"", None, b"", {}, False
        if place in ("search", "read"): server.few.acquire()
        try:
            far = http.client.HTTPSConnection(host, timeout=180)
            far.request("POST", "/" + path, raw, headers)
            answer = far.getresponse()
            self.send_response(answer.status)
            for k, v in answer.getheaders():
                if k.lower() in ("content-type", "mcp-session-id", "retry-after"): self.send_header(k, v)
            self.send_header("Connection", "close"), self.end_headers()
            self.close_connection, size = True, 0
            while data := answer.read1(65536):
                self.wfile.write(data), self.wfile.flush()
                size, tail = size + len(data), (tail + data)[-2000:]
                if place == "model":
                    *lines, rest = (rest + data).split(b"\n")
                    for e in (json.loads(x[5:]) for x in lines if x.startswith(b"data: {")):
                        usage.update({k: v for k, v in ((e.get("message") or {}).get("usage") or e.get("usage") or {}).items() if v is not None})
                        whole = whole or e.get("type") == "message_stop"
            row.update(status=answer.status, bytes=size)
            if answer.status != 200: cost, row["error"] = 0.0, tail[:300].decode("utf8", "replace")
            elif place == "model" and whole:
                cost, cached = price(server.model, usage), usage.get("cache_read_input_tokens") or 0
                row.update(input=(usage.get("input_tokens") or 0) + (usage.get("cache_creation_input_tokens") or 0) + cached, output=usage.get("output_tokens") or 0, cached=cached)
        except OSError as error:
            row["error"] = repr(error)
            if answer is None: self.refuse(502, "could not reach the service")
        finally:
            if place in ("search", "read"): server.few.release()
            if place == "model":
                with server.lock: server.held, server.spent = server.held - hold, server.spent + cost
                row["cost"] = round(cost, 6)
            server.note(run, **row, end=time.time())


def put(box, files):
    for name, text in files.items():
        docker("exec", "-i", box, "sh", "-c", 'mkdir -p "$(dirname "$0")" && cat > "$0"', name, input=text)


def verdict(box, task, folder):
    """None when what is in /work is right, else why not. What the agent wrote only runs in a container without network."""
    left = os.path.join(folder, "work")
    docker("cp", f"{box}:/work", left)
    script = os.path.join(folder, "check")
    with open(script, "w") as f: f.write(task["check"])
    p = docker("run", "--rm", "--network", "none", "--memory", "2g", "-v", f"{left}:/w:ro", "-v", f"{script}:/check:ro", "-e", "PYTHONDONTWRITEBYTECODE=1", "--entrypoint", "timeout",
               task["image"] or CHECKER, "150", "sh" if task["image"] else "python", "/check", check=False)
    return None if p.returncode == 0 else (p.stdout + p.stderr).strip()[-600:] or f"exit {p.returncode}"


def one_run(relay, name, repeat, way, args, folder):
    run, task = f"{name}-{repeat}-{way}", TASKS[name]
    box, place = f"pib-bench-web-{relay.token[:6]}-{run}", os.path.join(folder, run)
    os.makedirs(place)
    docker("run", "-d", "--init", "--name", box, "--memory", "2g", "--add-host", "host.docker.internal:host-gateway", "--add-host", "api.anthropic.com:host-gateway", "-e", f"ANTHROPIC_API_KEY={relay.token}.{run}",
           "-e", "CURL_CA_BUNDLE=/home/node/certs.pem", "-e", f"CONTEXT_DEV_API_KEY={relay.token}.{run}", "-e", "PIB_AGENT_DIR=/home/node/agent", "-e", "PYTHONDONTWRITEBYTECODE=1", IMAGE, "sleep", "infinity")
    try:
        docker("exec", "-d", box, "python3", "-c", FORWARD, str(relay.server_port))
        docker("exec", box, "sh", "-c", "cp -r ~/context ~/agent" if way == "context" else "mkdir ~/agent")
        put(box, {"/home/node/agent/models.json": json.dumps({"providers": {"anthropic": {"baseUrl": f"https://api.anthropic.com:{relay.safe.server_port}"}}}), **{"/work/" + k: v for k, v in task["given"].items()}})
        with open(relay.cert) as f: docker("exec", "-i", box, "sh", "-c", "cat /etc/ssl/certs/ca-certificates.crt - > ~/certs.pem", input=f.read())
        if way == "exa":
            docker("exec", box, "pib", "mcp", "add", "exa", "--header", f"x-api-key: {relay.token}.{run}", "http://127.0.0.1:9000/exa/mcp", "--yes", "--tools", "web_search_exa,web_fetch_exa")
        start = time.time()
        p = docker("exec", "-i", box, "timeout", str(args.timeout), "pib", "--mode", "json", "--no-session", "--model", f"anthropic/{args.model}", "--thinking", args.thinking, task["prompt"],
                   check=False, timeout=args.timeout + 60, stdin=None, input="")
        wall = time.time() - start
        with open(os.path.join(place, "events.jsonl"), "w") as f: f.write(p.stdout + p.stderr)
        calls = []
        for line in p.stdout.splitlines():
            try: e = json.loads(line)
            except ValueError: continue
            if e.get("type") == "tool_execution_start": calls.append((e.get("toolName"), json.dumps(e.get("args"))))
        why = "ran out of time" if p.returncode == 124 else verdict(box, task, place)
        rows = relay.rows[run]
        asked = [r for r in rows if r["to"] == "model"]
        fine = [r for r in asked if r.get("status") == 200]
        tool = lambda n: sum(r.get("tool") == n for r in rows)
        row = {"task": name, "kind": task["kind"], "repeat": repeat, "way": way, "passed": why is None, "why": why and why[-300:], "code": p.returncode, "wall_s": round(wall, 1),
               "cost": round(sum(r.get("cost", 0) for r in asked), 6), "requests": len(fine), "input": sum(r.get("input", 0) for r in fine), "cached": sum(r.get("cached", 0) for r in fine),
               "output": sum(r.get("output", 0) for r in fine), "searches": tool("web_search_exa") + sum(r["to"] == "search" for r in rows), "reads": tool("web_fetch_exa") + sum(r["to"] == "read" for r in rows),
               "web_failures": sum(r["to"] != "model" and r.get("status") not in (200, 202) for r in rows),
               "curl": sum(n == "bash" and "http" in a for n, a in calls), "calls": collections.Counter(n for n, _ in calls)}
        # What the limit or the provider cut short says nothing of pib.
        row["invalid"] = "budget" if any(r.get("refused") for r in asked) else "credits" if any(r["to"] != "model" and r.get("status") == 402 for r in rows) else "provider" if why and len(fine) < len(asked) and asked and asked[-1].get("status") != 200 else None if fine else "no requests"
        return row
    finally: docker("rm", "-f", box, check=False)


def report(data):
    rows = [r for r in data["runs"] if not r["invalid"]]
    print(f"\n{data['model']}, thinking {data['thinking']}, pib {data['pib']}, {data['date']}: {len(rows)} valid runs, {len(data['runs']) - len(rows)} discarded, ${data['spent']:.3f} spent\n")
    print(f"{'':28}" + "".join(f"{w:>10}" for w in WAYS))
    of = lambda way, **like: [r for r in rows if r["way"] == way and all(r[k] == v for k, v in like.items())]
    say = lambda label, f, form="{:.0f}": print(f"{label:28}" + "".join(f"{form.format(f(of(w))) if of(w) else '-':>10}" for w in WAYS))
    for name in dict.fromkeys(r["task"] for r in data["runs"]):
        print(f"{name:28}" + "".join(f"{sum(r['passed'] for r in of(w, task=name)):>8}/{len(of(w, task=name))}" for w in WAYS))
    print()
    for kind in ("question", "code"): print(f"{'solved, ' + kind:28}" + "".join(f"{sum(r['passed'] for r in of(w, kind=kind)):>7}/{len(of(w, kind=kind)):<2}" for w in WAYS))
    say("median seconds", lambda m: statistics.median(r["wall_s"] for r in m))
    say("mean cost of the model", lambda m: statistics.mean(r["cost"] for r in m), "${:.4f}")
    say("cost for each one solved", lambda m: sum(r["cost"] for r in m) / (sum(r["passed"] for r in m) or float("nan")), "${:.4f}")
    for k in ("input", "output", "requests"): say("median " + k + (" tokens" if k != "requests" else ""), lambda m: statistics.median(r[k] for r in m))
    for k in ("searches", "reads", "curl", "web_failures"): say("mean " + k, lambda m: statistics.mean(r[k] for r in m), "{:.1f}")
    for a, b in (("plain", "exa"), ("plain", "context"), ("context", "exa")):
        pairs = collections.defaultdict(dict)
        for r in rows: pairs[r["task"], r["repeat"]][r["way"]] = r["passed"]
        groups = collections.defaultdict(list)
        for (t, _), g in pairs.items():
            if a in g and b in g: groups[t].append((g[a], g[b]))
        if groups:
            mid, low, high = (100 * x for x in success_interval(list(groups.values())))
            print(f"\n{b} against {a}: {mid:+.0f} points solved ({low:+.0f} to {high:+.0f}, 95%)", end="")
    print()


def build():
    with open(os.path.join(ROOT, "package.blood")) as f: blood = f.read().split('toolchain: "')[1].split('"')[0]
    p = subprocess.run(["docker", "build", "-q", "-t", IMAGE, "-f", os.path.join(HERE, "Dockerfile.web"), "--build-arg", f"BLOOD_VERSION={blood}", "--build-arg", f"PIB_VERSION={PIB}", os.path.join(ROOT, "examples", "plugins")], capture_output=True, text=True)
    if p.returncode: sys.exit(p.stderr[-3000:])


def selftest():
    """Every check has to refuse what is there at the start and take the right answer."""
    def one(name):
        task, box = TASKS[name], f"pib-bench-web-selftest-{secrets.token_hex(4)}"
        docker("run", "-d", "--init", "--name", box, IMAGE, "sleep", "infinity")
        try:
            put(box, {"/work/" + k: v for k, v in task["given"].items()})
            with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
                before = verdict(box, task, os.path.realpath(first))
                put(box, {"/work/" + k: v for k, v in task["solve"].items()})
                return name, before, verdict(box, task, os.path.realpath(second))
        finally: docker("rm", "-f", box, check=False)

    bad = 0
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        for name, before, after in pool.map(one, TASKS):
            bad += not before or bool(after)
            print("ok  " if before and not after else "FAIL", name, "" if before and not after else (before, after), flush=True)
    return not bad


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--max-cost", type=float, help="dollars that the model may cost")
    parser.add_argument("--model", default="claude-haiku-5-5", choices=list(PRICES))
    parser.add_argument("--thinking", default="medium")
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--only", default="")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--out", default="")
    parser.add_argument("--report", metavar="FILE")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.report:
        with open(args.report) as f: return report(json.load(f))
    build()
    if args.selftest: sys.exit(not selftest())
    if args.max_cost is None: parser.error("--max-cost is required: this calls a real model")
    for _, _, _, key in PLACES.values():
        if not os.environ.get(key): parser.error(key + " is not set")
    names = [n for n in TASKS if not args.only or n in args.only.split(",")]
    folder = os.path.realpath(tempfile.mkdtemp(prefix="pib-web-"))
    out = args.out or os.path.join(folder, "result.json")
    relay, lock, stop = Relay(args.model, args.max_cost, folder), threading.Lock(), threading.Event()
    data = {"model": args.model, "thinking": args.thinking, "pib": PIB, "date": time.strftime("%Y-%m-%d"), "spent": 0.0, "runs": []}

    def block(name, repeat):
        for way in random.Random(f"{name}{repeat}").sample(WAYS, 3):
            if stop.is_set(): return
            try: row = one_run(relay, name, repeat, way, args, folder)
            except Exception as error: row = {"task": name, "kind": TASKS[name]["kind"], "repeat": repeat, "way": way, "passed": False, "invalid": "harness", "why": str(error)[-400:]}
            with lock:
                data["runs"].append(row)
                data["spent"] = round(relay.spent, 6)
                with open(out, "w") as f: json.dump(data, f, indent=1)
                print(f"{len(data['runs']):4} {name:14} {repeat} {way:8} {'INVALID ' + row['invalid'] if row['invalid'] else 'solved' if row['passed'] else 'not solved':12} {row.get('wall_s', 0):6.1f} s  ${row.get('cost', 0):.4f}  "
                      f"searches {row.get('searches', 0)} reads {row.get('reads', 0)} curl {row.get('curl', 0)}  total ${relay.spent:.3f}", flush=True)
            if row["invalid"] in ("budget", "credits"): stop.set()

    with concurrent.futures.ThreadPoolExecutor(args.workers) as pool:
        for job in [pool.submit(block, n, r) for r in range(args.repeat) for n in names]: job.result()
    if stop.is_set(): print("stopped: the spending limit was reached, or a service has no credits left")
    report(data)
    print(f"\n{out}; what each run did is in {folder}")


if __name__ == "__main__": main()
