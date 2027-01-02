"""The tasks of bench/web.py: what a model can hardly know by heart, because it is from late 2026 or little known.

Each one has its answer from the official source, taken from there and not with any of the services compared. The agent sees
the prompt and the files given; the check runs later in another container, with Python 3.15 and without network, and what the
agent wrote is in /w. `solve` is what a right answer leaves, for --selftest."""
import json

TASKS = {}


def task(name, kind, source, prompt, check, solve, given=None):
    TASKS[name] = {"kind": kind, "source": source, "prompt": prompt.strip(), "check": check, "solve": solve, "given": given or {}}


def question(name, source, prompt, answer):
    """One whose answer is JSON in answer.json. `answer` is what it has to be; lists count in any order."""
    task(name, "question", source, prompt + "\nWrite only that, as JSON, in answer.json.", f"""
import json
want = json.loads({json.dumps(json.dumps(answer))})
got = json.load(open("/w/answer.json"))
plain = lambda v: sorted(str(x).strip().lower() for x in v) if isinstance(v, list) else str(v).strip().lower()
for k, v in want.items():
    assert k in got and plain(got[k]) == plain(v), (k, got.get(k))
""", {"answer.json": json.dumps(answer)})


question("curl-nonce", "https://github.com/curl/curl/blob/master/docs/cmdline-opts/httpsig-nonce.md",
         """curl can sign requests with HTTP Message Signatures, with options that start with --httpsig. In which version of curl was --httpsig-nonce added, and which algorithm does curl use when --httpsig-algo is not given?
Answer with the keys "version", such as "8.1.0", and "algorithm".""",
         {"version": "8.25.0", "algorithm": "ed25519"})

question("mcp-changes", "https://modelcontextprotocol.io/specification/2026-07-28/changelog",
         """In the revision 2026-07-28 of the Model Context Protocol, which two standard headers does a POST of the Streamable HTTP transport have to carry besides the version of the protocol, and which JSON-RPC error code says that a resource was not found?
Answer with the keys "headers", a list of two names, and "code", a number.""",
         {"headers": ["Mcp-Method", "Mcp-Name"], "code": -32602})

question("python-group", "https://docs.python.org/3/whatsnew/3.15.html",
         """Python 3.15 gave asyncio.TaskGroup a method that ends the group early, and gave base64.z85encode a new parameter. What are they called?
Answer with the keys "method", without parentheses, and "parameter".""",
         {"method": "cancel", "parameter": "pad"})

task("python-new", "code", "https://docs.python.org/3/whatsnew/3.15.html", """
Write settings.py for Python 3.15, using what that version added to the language. It is not installed here, so you can't run it.
- It imports the module sqlite3 at the top of the file with the new syntax that leaves the loading for when the name is first used.
- DEFAULTS is a dictionary of the new built-in immutable type, with host "localhost" and port 8080.
- MISSING is made with the new built-in type for unique marker values, and its name is MISSING.
- merge(dicts) takes a list of dictionaries and returns an ordinary dict with all their items, the later ones first in importance. It is one comprehension that unpacks each dictionary, with the new syntax for that.
- version() returns sqlite3.sqlite_version.
""", """
import ast, sys
sys.path.insert(0, "/w")
text = open("/w/settings.py").read()
import settings as s
assert "sqlite3" not in sys.modules, "sqlite3 is loaded at once"
assert type(s.DEFAULTS) is frozendict and s.DEFAULTS == frozendict(host="localhost", port=8080), s.DEFAULTS
assert type(s.MISSING) is sentinel and repr(s.MISSING) == "MISSING", repr(s.MISSING)
assert s.merge([{"a": 1, "b": 1}, {"b": 2}, {}]) == {"a": 1, "b": 2} and type(s.merge([])) is dict
f = next(n for n in ast.walk(ast.parse(text)) if isinstance(n, ast.FunctionDef) and n.name == "merge")
comps = [n for n in ast.walk(f) if isinstance(n, ast.DictComp)]
assert len(comps) == 1 and len(comps[0].generators) == 1 and "**" in ast.get_source_segment(text, comps[0]), "not one comprehension that unpacks"
import sqlite3
assert s.version() == sqlite3.sqlite_version
""", {"settings.py": """lazy import sqlite3

DEFAULTS = frozendict(host="localhost", port=8080)
MISSING = sentinel("MISSING")


def merge(dicts):
    return {**d for d in dicts}


def version():
    return sqlite3.sqlite_version
"""})

task("curl-sign", "code", "https://github.com/curl/curl/tree/master/docs/cmdline-opts", """
Write send.sh, for sh and curl 8.25, which is not installed here. `sh send.sh URL` sends the file body.json as a POST with the header "Content-Type: application/json", and has curl itself sign the request with its options for HTTP Message Signatures (RFC 9421):
- with HMAC-SHA256, the key in the file secret.hex and the key id shop-1
- signing exactly the method, the authority and the header Content-Type
- with a new random nonce in each signature
Call curl once.
""", """
import os, subprocess, tempfile, json
d = tempfile.mkdtemp()
open(d + "/curl", "w").write("#!/usr/local/bin/python3\\nimport sys, json\\nopen('%s/calls', 'a').write(json.dumps(sys.argv[1:]) + chr(10))\\n" % d)
os.chmod(d + "/curl", 0o755)
subprocess.run(["sh", "/w/send.sh", "https://shop.example/orders"], cwd="/w", env={"PATH": d + ":/usr/local/bin:/usr/bin:/bin"}, check=True, timeout=20)
calls = [json.loads(x) for x in open(d + "/calls")]
assert len(calls) == 1, calls
a = calls[0]
def value(name):
    assert a.count(name) == 1, (name, a)
    return a[a.index(name) + 1]
assert value("--httpsig-algo") == "hmac-sha256", a
assert value("--httpsig-key").startswith("@") and os.path.basename(value("--httpsig-key")[1:]) == "secret.hex", a
assert value("--httpsig-keyid") == "shop-1", a
assert sorted(value("--httpsig-headers").lower().split()) == ["authority", "content-type:", "method"], a
assert a.count("--httpsig-nonce") == 1, a
assert any(x.lower().replace(" ", "") == "content-type:application/json" for x in a), a
assert "https://shop.example/orders" in a and any("body.json" in x for x in a), a
""", {"send.sh": """curl -X POST -H 'Content-Type: application/json' --data-binary @body.json --httpsig-algo hmac-sha256 --httpsig-key @secret.hex \\
  --httpsig-keyid shop-1 --httpsig-headers 'method authority content-type:' --httpsig-nonce "$1"
"""}, {"body.json": '{"item": 1}\n', "secret.hex": "00112233445566778899aabbccddeeff\n"})

VALID = [["00000000000000000000000000", "", "00000000-0000-0000-0000-000000000000"], ["00000000000000000000000001", "", "00000000-0000-0000-0000-000000000001"], ["0000000000000000000000000a", "", "00000000-0000-0000-0000-00000000000a"], ["0000000000000000000000000g", "", "00000000-0000-0000-0000-000000000010"], ["00000000000000000000000010", "", "00000000-0000-0000-0000-000000000020"], ["7zzzzzzzzzzzzzzzzzzzzzzzzz", "", "ffffffff-ffff-ffff-ffff-ffffffffffff"], ["prefix_0123456789abcdefghjkmnpqrs", "prefix", "0110c853-1d09-52d8-d73e-1194e95b5f19"], ["prefix_01h455vb4pex5vsknk084sn02q", "prefix", "01890a5d-ac96-774b-bcce-b302099a8057"], ["pre_fix_00000000000000000000000000", "pre_fix", "00000000-0000-0000-0000-000000000000"]]
INVALID = ["PREFIX_00000000000000000000000000", "12345_00000000000000000000000000", "pre.fix_00000000000000000000000000", "préfix_00000000000000000000000000", "  prefix_00000000000000000000000000", "abcdefghijklmnopqrstuvwxyzabcdefghijklmnopqrstuvwxyzabcdefghijkl_00000000000000000000000000", "_00000000000000000000000000", "_", "prefix_1234567890123456789012345", "prefix_123456789012345678901234567", "prefix_1234567890123456789012345 ", "prefix_0123456789ABCDEFGHJKMNPQRS", "prefix_123456789-123456789-123456", "prefix_ooooooiiiiiiuuuuuuulllllll", "prefix_i23456789ol23456789oi23456", "prefix_123456789-0123456789-0123456", "prefix_8zzzzzzzzzzzzzzzzzzzzzzzzz", "_prefix_00000000000000000000000000", "prefix__00000000000000000000000000", "", "prefix_"]

task("typeid", "code", "https://github.com/jetify-com/typeid/tree/main/spec", """
Write typeid.py, with only the standard library of Python, for TypeID, the format of identifiers of Jetify (version 0.3 of its specification):
- encode(prefix, uuid) takes a prefix, which may be empty, and a uuid.UUID, and returns the TypeID as text
- decode(text) returns (prefix, uuid.UUID)
- both raise ValueError with anything that the specification does not allow
""", f"""
import sys, uuid
sys.path.insert(0, "/w")
import typeid as t
assert t.__file__ == "/w/typeid.py"
for text, prefix, u in {VALID!r}:
    assert t.encode(prefix, uuid.UUID(u)) == text, ("encode", text)
    assert t.decode(text) == (prefix, uuid.UUID(u)), ("decode", text)
for text in {INVALID!r}:
    try: got = t.decode(text)
    except ValueError: continue
    raise AssertionError(("accepted", text, got))
for prefix in ("A", "a1", "_a", "a_", "a" * 64, "a b"):
    try: got = t.encode(prefix, uuid.UUID(int=1))
    except ValueError: continue
    raise AssertionError(("accepted", prefix, got))
""", {"typeid.py": """import re
import uuid

LETTERS = "0123456789abcdefghjkmnpqrstvwxyz"
PREFIX = re.compile(r"([a-z]([a-z_]{0,61}[a-z])?)?")


def encode(prefix, u):
    if not PREFIX.fullmatch(prefix):
        raise ValueError(prefix)
    tail = "".join(LETTERS[u.int >> 5 * k & 31] for k in range(25, -1, -1))
    return f"{prefix}_{tail}" if prefix else tail


def decode(text):
    prefix, line, tail = text.rpartition("_")
    if line and not prefix or not PREFIX.fullmatch(prefix) or len(tail) != 26 or tail[0] > "7" or any(c not in LETTERS for c in tail):
        raise ValueError(text)
    n = 0
    for c in tail:
        n = n << 5 | LETTERS.index(c)
    return prefix, uuid.UUID(int=n)
"""})
