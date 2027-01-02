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
  deaf       does not end when its input does, nor with SIGTERM
"""
import json, os, signal, sys, threading, time

LOG, MODES = sys.argv[1], sys.argv[2:]
OUT = threading.Lock()
stopped = set()
words = ["one", "two"]


def note(what):
    with open(LOG, "a") as f:
        f.write(json.dumps(what) + "\n")


def send(message):
    with OUT:
        sys.stdout.write(json.dumps(message) + "\n")
        sys.stdout.flush()


def tool(name, about, **properties):
    return {"name": name, "description": about, "inputSchema": {"type": "object", "properties": properties, "required": list(properties)}}


TOOLS = [
    tool("echo", "Says it again. With more words after.", text={"type": "string"}),
    tool("picture", "Draws a red dot"),
    tool("slow", "Takes a while", seconds={"type": "number"}),
    tool("env", "Its variables", names={"type": "array", "items": {"type": "string"}}),
    tool("crash", "Ends the server"),
    tool("grow", "Gets one more tool"),
    tool("where", "The folder that it runs in"),
]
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
        send({"jsonrpc": "2.0", "method": "notifications/message", "params": {"level": "info", "data": "hi"}})
        send({"jsonrpc": "2.0", "id": "ping-1", "method": "ping"})
        send({"jsonrpc": "2.0", "id": id, "result": {"protocolVersion": "2025-11-25", "capabilities": {"tools": {"listChanged": True}}, "serverInfo": {"name": "mock", "version": "1"}, "instructions": "Tools to test pib with.\nA second line."}})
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
        threading.Thread(target=call, args=(id, params["name"], params.get("arguments") or {}, params.get("_meta", {}).get("progressToken")), daemon=True).start()
    else:
        send({"jsonrpc": "2.0", "id": id, "error": {"code": -32601, "message": f"no {method}"}})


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
