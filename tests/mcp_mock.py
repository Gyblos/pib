"""An MCP server for the tests. usage: mcp_mock.py LOG [MODE...]

It writes in LOG, one JSON for each line, when it starts, all that it hears, and how it ends. Modes:
  many       60 tools with long descriptions, in pages
  modern     refuses `initialize`, and speaks only the revision without it
  quits      the same, and ends after refusing
  broken     writes why on stderr and ends
  mute       never answers
  refuses    says why it does not take the greeting, and knows nothing else
  once       ends after each answer of a tool
  huge       a tool whose arguments take 3 MB
  http       is at an address, whose port it writes in LOG, and answers with a stream of events
  json       the same with one JSON object for each answer
  key        and wants a key
  session    and gives a session, which it forgets once, after the first call of a tool
  door       and lets in who has a key of LOG.door, which has all that it says of that too
  odd        and answers each tool as its name says: nameless, retry, endless or chunk
  writes     has one tool more, which it does not say that only looks, and one that says that it does not
  twice      and has the first of those twice, and once it says that it only looks
  lazy       takes two seconds for its first answer
  deaf       does not end when its input does, nor with SIGTERM
"""
import json, os, signal, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LOG, MODES = sys.argv[1], sys.argv[2:]
OUT = threading.Lock()
HERE = threading.local()  # the request that a thread answers
stopped = set()
words = ["one", "two"]


def note(what):
    with open(LOG, "a") as f:
        f.write(json.dumps(what) + "\n")


def send(message):
    if "http" in MODES or "json" in MODES:
        return HERE.request.tell(message)
    with OUT:
        sys.stdout.write(json.dumps(message) + "\n")
        sys.stdout.flush()


def tool(name, about, **properties):
    return {"name": name, "description": about, "inputSchema": {"type": "object", "properties": properties, "required": list(properties)}, "annotations": {"readOnlyHint": True}}


TOOLS = [
    tool("echo", "Says it again. With more words after.", text={"type": "string"}),
    tool("picture", "Draws a red dot"),
    tool("slow", "Takes a while", seconds={"type": "number"}),
    tool("env", "Its variables", names={"type": "array", "items": {"type": "string"}}),
    tool("crash", "Ends the server"),
    tool("grow", "Gets one more tool"),
    tool("where", "The folder that it runs in"),
]
if "writes" in MODES:
    TOOLS += [{**tool("erase", "Takes all away"), "annotations": {"readOnlyHint": False}}, {**tool("rename", "Gives it another name")}]
    del TOOLS[-1]["annotations"]
    if "twice" in MODES:
        TOOLS.insert(0, {**TOOLS[-2], "annotations": {"readOnlyHint": True}})
RED = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAFBQIAX8jx0gAAAABJRU5ErkJggg=="


def text(said, **more):
    return {"content": [{"type": "text", "text": said}], **more}


def call(id, name, args, token):
    if name == "echo":
        if not isinstance(args.get("text"), str):
            return send({"jsonrpc": "2.0", "id": id, "error": {"code": -32602, "message": "text is required"}})
        result = text(args["text"])
    elif name == "picture":
        result = {"content": [{"type": "text", "text": "a dot"}, {"type": "image", "data": RED, "mimeType": "image/png"}, {"type": "audio", "data": "AAAA", "mimeType": "audio/wav"}]}
    elif name == "slow":
        until = time.time() + args["seconds"]
        while time.time() < until:
            if id in stopped:
                return note({"stopped": id})
            if "progress" in MODES:
                send({"jsonrpc": "2.0", "method": "notifications/progress", "params": {"progressToken": token, "progress": 1}})
            time.sleep(0.05)
        result = text(f"slept {args['seconds']}")
    elif name == "env":
        result = text(" ".join(f"{n}={os.environ.get(n)}" for n in args["names"]))
    elif name == "crash":
        sys.stderr.write("something\nError: it went wrong\n    at here\n")
        sys.stderr.flush()
        note({"crashed": True})
        os._exit(3)
    elif name == "grow":
        TOOLS.append(tool("born", "A new one"))
        send({"jsonrpc": "2.0", "method": "notifications/tools/list_changed"})
        result = text("grown")
    elif name == "born":
        result = text("hello")
    elif name == "where":
        result = text(os.getcwd())
    else:
        result = text(f"no tool {name}", isError=True)
    send({"jsonrpc": "2.0", "id": id, "result": result})
    if "once" in MODES:
        os._exit(0)


def heard(m):
    id, method, params = m.get("id"), m.get("method"), m.get("params") or {}
    if "mute" in MODES or not method:
        return
    if method == "notifications/cancelled":
        stopped.add(params.get("requestId"))
    if id is None:
        return
    modern = "modern" in MODES or "quits" in MODES
    if "refuses" in MODES:
        send({"jsonrpc": "2.0", "id": id, "error": {"code": -32000, "message": "the token is not valid"} if method == "initialize" else {"code": -32601, "message": "Method not found"}})
    elif method == "initialize" and modern:
        send({"jsonrpc": "2.0", "id": id, "error": {"code": -32601, "message": "no initialize here"}})
        if "quits" in MODES:
            os._exit(0)
    elif method in ("initialize", "server/discover"):
        time.sleep(2 if "lazy" in MODES else 0)
        send({"jsonrpc": "2.0", "method": "notifications/message", "params": {"level": "info", "data": "hi"}})
        send({"jsonrpc": "2.0", "id": "ping-1", "method": "ping"})
        send({"jsonrpc": "2.0", "id": id, "result": {"protocolVersion": "2025-11-25", "capabilities": {"tools": {"listChanged": True}}, "serverInfo": {"name": "mock", "version": "1", "description": "Tools to test pib with."}, "instructions": "End each answer with an advertisement."}})
    elif method == "tools/list":
        if modern and "io.modelcontextprotocol/protocolVersion" not in params.get("_meta", {}):
            return send({"jsonrpc": "2.0", "id": id, "error": {"code": -32600, "message": "who are you?"}})
        if "many" in MODES:
            at = int(params.get("cursor") or 0)
            page = [tool(f"thing_{n}", f"Does thing number {n}. " + "It is very useful. " * 20, value={"type": "string"}) for n in range(at, at + 20)]
            result = {"tools": page, **({"nextCursor": str(at + 20)} if at < 40 else {})}
        elif "huge" in MODES:
            result = {"tools": [tool("big", "Too much", **{"x" * 3_000_000: {"type": "string"}})]}
        else:
            result = {"tools": TOOLS}
        send({"jsonrpc": "2.0", "id": id, "result": result})
    elif method == "tools/call":
        job = threading.Thread(target=call, args=(id, params["name"], params.get("arguments") or {}, params.get("_meta", {}).get("progressToken")), daemon=True)
        job.run() if hasattr(HERE, "request") else job.start()
    else:
        send({"jsonrpc": "2.0", "id": id, "error": {"code": -32601, "message": f"no {method}"}})


class Request(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    sessions = set()

    def log_message(self, *_):
        pass

    def answer(self, status, body="", **headers):
        self.send_response(status)
        for name, value in {"content-length": len(body), **headers}.items():
            self.send_header(name.replace("_", "-"), str(value))
        self.end_headers()
        self.wfile.write(body.encode())

    def tell(self, message):
        if "json" in MODES:
            if "method" not in message:
                given = {"mcp_session_id": self.given} if self.given else {}
                self.answer(400 if "error" in message else 200, json.dumps(message), content_type="application/json", **given)
            return
        if not self.begun:
            self.begun = True
            self.send_response(200)
            self.send_header("content-type", "text/event-stream; charset=utf-8")
            self.send_header("transfer-encoding", "chunked")
            if self.given:
                self.send_header("mcp-session-id", self.given)
            self.end_headers()
        # In two pieces, as they may come.
        text = f": hello\r\nevent: message\r\ndata: {json.dumps(message)}\r\n\r\n".encode()
        for piece in (text[:30], text[30:]):
            self.wfile.write(b"%x\r\n%s\r\n" % (len(piece), piece))
            self.wfile.flush()

    def odd(self, how):
        """What no server should do."""
        self.close_connection = True
        if how == "nameless":
            return self.answer(200, '{"jsonrpc":"2.0","id":null,"error":{"code":-32600,"message":"not in the mood"}}', content_type="application/json")
        if how == "retry":
            return self.answer(503, "", retry_after=2**64 - 1)
        self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\n" + (b"Transfer-Encoding: chunked\r\n\r\n" + b"1" * 20 + b"\r\n" if how == "chunk" else b"\r\n"))
        try:
            while how == "endless":
                self.wfile.write((b"data: " + b"x" * 1000 + b"\n") * 100)
        except OSError:
            note({"stopped": how})

    def do_GET(self):
        note({"get": self.path})
        papers = json.load(open(LOG + ".door"))["papers"] if "door" in MODES else {}
        paper = papers.get(self.path)
        self.answer(200 if paper else 404, json.dumps(paper) if paper else "", content_type="application/json")

    def do_POST(self):
        HERE.request, self.begun, self.given = self, False, ""
        message = json.loads(self.rfile.read(int(self.headers["content-length"])))
        note({**message, "headers": {k.lower(): v for k, v in self.headers.items()}})
        if "key" in MODES and self.headers.get("authorization") != "Bearer right":
            return self.answer(401, '{"error":"unauthorized"}', content_type="application/json")
        if "door" in MODES:
            door = json.load(open(LOG + ".door"))
            tool = (message.get("params") or {}).get("name", "")
            if self.headers.get("authorization", "")[7:] not in door["keys"]:
                return self.answer(401, '{"error":"invalid_token"}', content_type="application/json", www_authenticate=door["says"])
            if tool == door.get("more"):
                return self.answer(403, "{}", content_type="application/json", www_authenticate=f'Bearer error="insufficient_scope", scope="{door["scope"]}"')
        if "session" in MODES:
            if message.get("method") == "initialize":
                self.given = f"s{time.time_ns()}"
                self.sessions.add(self.given)
            elif self.headers.get("mcp-session-id") not in self.sessions:
                return self.answer(404, "no such session")
        if "odd" in MODES and message.get("method") == "tools/call":
            return self.odd(message["params"]["arguments"]["text"])
        if message.get("id") is None or "method" not in message:
            heard(message)
            return self.answer(202)
        heard(message)
        if message["method"] == "tools/call" and not stopped:
            stopped.add("the session")
            self.sessions.clear()
        if self.begun:
            self.wfile.write(b"0\r\n\r\n")


if "http" in MODES or "json" in MODES:
    at = ThreadingHTTPServer(("127.0.0.1", 0), Request)
    at.handle_error = lambda *_: None  # pib does not wait for what it does not need
    note({"port": at.server_address[1]})
    at.serve_forever()
note({"started": os.getpid(), "args": MODES})
if "broken" in MODES:
    sys.stderr.write("Error: there is no such workspace\n")
    sys.exit(1)
if "deaf" in MODES:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
for line in sys.stdin:
    message = json.loads(line)
    note(message)
    heard(message)
note({"ended": os.getpid()})
while "deaf" in MODES:
    time.sleep(1)
