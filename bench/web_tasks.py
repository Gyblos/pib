"""The tasks of bench/web.py: what a model can hardly know by heart, because it is from late 2026 or little known.

Each one has its answer from the official source, taken from there and not with any of the services compared. The agent sees
the prompt and the files given; the check runs later in another container without network, and what the agent wrote is in /w.
It is Python 3.15, or a shell script in `image` when the work has to be compiled or run with something else. `solve` is what
a right answer leaves, for --selftest."""
import json

TASKS = {}


def task(name, kind, source, prompt, check, solve, given=None, image=None):
    TASKS[name] = {"image": image, "kind": kind, "source": source, "prompt": prompt.strip(), "check": check, "solve": solve, "given": given or {}}


def question(name, source, prompt, answer):
    """One whose answer is JSON in answer.json. `answer` is what it has to be; lists count in any order."""
    task(name, "question", source, prompt + "\nWrite only that, as JSON, in answer.json.", f"""
import json, re
want = json.loads({json.dumps(json.dumps(answer))})
got = json.load(open("/w/answer.json"))
one = lambda v: re.sub(r"^v?(\\d+\\.\\d+)\\.0$", r"\\1", str(v).strip().lower())  # 2.56.0 is 2.56
plain = lambda v: sorted(one(x) for x in v) if isinstance(v, list) else one(v)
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

question("pg-io", "https://www.postgresql.org/docs/19/release-19.html",
         """PostgreSQL 19 no longer has the setting that fixed how many I/O worker processes there are. Which settings took its place?
Answer with the key "settings", a list with the names of all of them.""",
         {"settings": ["io_min_workers", "io_max_workers", "io_worker_idle_timeout", "io_worker_launch_interval"]})

question("sqlite-fts", "https://sqlite.org/changes.html",
         """Since an upgrade of SQLite, turning on the secure-delete option of one of our full-text tables fails. The table is a contentless-delete FTS5 table, and before the upgrade the same statement gave no error. Since which version of SQLite is that an error, and how is the run-time limit called that the same version added for the number of common table expressions?
Answer with the keys "version", such as "3.8.1", and "limit", the name of the constant in C.""",
         {"version": "3.55.0", "limit": "SQLITE_LIMIT_CTES"})

question("tmux-side", "https://github.com/tmux/tmux/blob/master/CHANGES",
         """tmux can now show a vertical status line at the left or the right of the terminal. Which option turns it on, in which version did it come, and which option of that same version has copy mode remember the column of the cursor when it goes through shorter lines?
Answer with the keys "option", "version", such as "3.1", and "copy_option".""",
         {"option": "side-status", "version": "3.9", "copy_option": "copy-mode-keep-column"})

question("jq-cve", "https://github.com/jqlang/jq/releases/tag/jq-1.8.2",
         """jq 1.8.2 fixed several vulnerabilities. Which CVE is the one where a program read from a file with -f was cut at a NUL byte, and which one is the one where the seed of the hash was always the same, so that collisions could be prepared?
Answer with the keys "file" and "seed", such as "CVE-2020-12345".""",
         {"file": "CVE-2026-41256", "seed": "CVE-2026-40164"})

question("uv-certs", "https://github.com/astral-sh/uv/blob/main/CHANGELOG.md",
         """After an upgrade of uv on macOS, HTTPS requests fail because the system doesn't trust a root certificate that uv used to carry itself. Which version of uv made that change, and which environment variable, with which value, brings back the former behavior?
Answer with the keys "version", such as "0.1.0", "variable" and "value".""",
         {"version": "0.14.0", "variable": "UV_TLS_CA_STORE", "value": "bundled"})

question("git-history", "https://github.com/git/git/blob/master/Documentation/RelNotes/2.56.0.adoc",
         """In which version of Git did the experimental command "git history" learn to drop a commit, and which configuration variable of that same version lets the other side add to the list of promisor remotes?
Answer with the keys "version", such as "2.40", and "variable".""",
         {"version": "2.56", "variable": "promisor.acceptFromServerURL"})

question("ripgrep-in", "https://github.com/BurntSushi/ripgrep/blob/master/CHANGELOG.md",
         """ripgrep got a flag that reads from a file the paths of the files to search, another that excludes what a glob matches without the exclamation mark, and an environment variable for the number of threads. What are they called?
Answer with the keys "paths_flag" and "exclude_flag", both in their long form with the two dashes, and "variable".""",
         {"paths_flag": "--in", "exclude_flag": "--glob-not", "variable": "RIPGREP_THREADS"})

task("go-methods", "code", "https://go.dev/doc/go1.27", """
Write shop.go and go.mod, for Go 1.27 and with only its standard library. Go is not installed here, so you can't compile it. The module and the package are called shop.
- type List[T any] []T has a method Map that takes a function from T to any other type U and returns a List[U]. It is a method, not a function of the package.
- type Base struct { ID int } and type User struct { Base; Name string }. NewUser(id int, name string) User returns it with one composite literal that gives ID directly, without writing Base in that literal.
- Wait(r *rand.Rand, max time.Duration) time.Duration, with math/rand/v2, returns a random duration from 0 up to max, without max. It uses the new method of Rand that takes any integer type, without converting anything.
""", r"""
set -e
mkdir /t && cp /w/shop.go /w/go.mod /t && cd /t
cat > shop_test.go <<'E'
package shop
import ("fmt"; "math/rand/v2"; "testing"; "time")
func TestAll(t *testing.T) {
	got := List[int]{1, 2}.Map(func(i int) string { return fmt.Sprint(i, "!") })
	var _ List[string] = got
	if len(got) != 2 || got[1] != "2 !" && got[1] != "2!" { t.Fatal(got) }
	if u := NewUser(7, "ana"); u.ID != 7 || u.Name != "ana" { t.Fatal(u) }
	r := rand.New(rand.NewPCG(1, 2))
	seen := map[time.Duration]bool{}
	for range 200 { d := Wait(r, 5); if d < 0 || d >= 5 { t.Fatal(d) }; seen[d] = true }
	if len(seen) != 5 { t.Fatal(seen) }
}
E
GOFLAGS=-mod=mod GOTOOLCHAIN=local go test ./...
sed 's,//.*,,' shop.go > /code
if grep -Eq 'Base(\{|:)|time\.Duration\(|int64\(|rand\.N\(' /code; then echo "it goes around what was asked"; exit 1; fi
""", {"go.mod": "module shop\n\ngo 1.27\n", "shop.go": """package shop

import (
	"math/rand/v2"
	"time"
)

type List[T any] []T

func (l List[T]) Map[U any](f func(T) U) List[U] {
	out := make(List[U], 0, len(l))
	for _, v := range l {
		out = append(out, f(v))
	}
	return out
}

type Base struct{ ID int }

type User struct {
	Base
	Name string
}

func NewUser(id int, name string) User { return User{ID: id, Name: name} }

func Wait(r *rand.Rand, max time.Duration) time.Duration { return r.N(max) }
"""}, image="golang:1.27-alpine")

task("rust-std", "code", "https://doc.rust-lang.org/stable/releases.html", """
Write lib.rs, for Rust 1.101 and with only its standard library. Rust is not installed here, so you can't compile it. Each of these public functions is one call to a method that Rust 1.101 made stable:
- pair(line: &[u8]) -> Option<(&[u8], &[u8])> gives what is before and after the first byte b'=', without it
- take(list: &mut Vec<String>, at: usize) -> Option<String> removes that item and returns it, or returns None when there is none at that place
- letters(text: String) -> impl Iterator<Item = char> gives its characters and keeps the text itself, without borrowing and without another collection
- shift(high: u32, low: u32, by: u32) -> u32 joins both in 64 bits, moves them to the left and returns the upper 32 bits. `by` is less than 32.
""", r"""
set -e
cp /w/lib.rs /lib.rs
cat >> /lib.rs <<'E'

#[cfg(test)]
mod checks {
    #[test]
    fn all() {
        assert_eq!(super::pair(b"a=b=c"), Some((&b"a"[..], &b"b=c"[..])));
        assert_eq!(super::pair(b"abc"), None);
        let mut v = vec!["a".to_string(), "b".to_string()];
        assert_eq!(super::take(&mut v, 2), None);
        assert_eq!(super::take(&mut v, 0), Some("a".to_string()));
        assert_eq!(v, ["b"]);
        assert_eq!(super::letters("añb".to_string()).collect::<Vec<_>>(), ['a', 'ñ', 'b']);
        assert_eq!(super::shift(0x12345678, 0x9abcdef0, 8), 0x3456789a);
        assert_eq!(super::shift(5, 9, 0), 5);
    }
}
E
rustc --edition 2024 --test -o /checks /lib.rs && /checks
for m in split_once try_remove into_chars funnel_shl; do sed 's,//.*,,' /w/lib.rs | grep -q "$m" || { echo "without $m"; exit 1; }; done
""", {"lib.rs": """pub fn pair(line: &[u8]) -> Option<(&[u8], &[u8])> {
    line.split_once(|b| *b == b'=')
}

pub fn take(list: &mut Vec<String>, at: usize) -> Option<String> {
    list.try_remove(at)
}

pub fn letters(text: String) -> impl Iterator<Item = char> {
    text.into_chars()
}

pub fn shift(high: u32, low: u32, by: u32) -> u32 {
    high.funnel_shl(low, by)
}
"""}, image="rust:1.101-slim")

task("node-new", "code", "https://github.com/nodejs/node/blob/main/doc/changelogs/CHANGELOG_V26.md", """
Write tools.mjs, for Node.js 26.15 and without packages. Node is not installed here, so you can't run it. It exports three functions, each with what Node 26 added for that:
- scratch(prefix, text), async: makes a temporary file whose path starts with prefix, with the function of node:fs that picks the unique name and opens the file in one step, writes the text in it, closes it and returns its path
- run(command, args, ms), async: starts the program with spawn and its timeout option, and when it ends returns { code, timedOut }, where timedOut is what the child process itself says about having been stopped for that
- checksum(buffer): returns the CRC-32C (Castagnoli) of the buffer as a number, with the function that Node brings
""", r"""
set -e
cat > /check.mjs <<'E'
import assert from "node:assert";
import fs from "node:fs";
const t = await import("/w/tools.mjs");
const a = await t.scratch("/tmp/one-", "hola ñ"), b = await t.scratch("/tmp/one-", "");
assert(a !== b && a.startsWith("/tmp/one-") && b.startsWith("/tmp/one-"), a);
assert.equal(fs.readFileSync(a, "utf8"), "hola ñ");
assert.deepEqual(fs.readdirSync("/proc/self/fd").map(f => { try { return fs.readlinkSync("/proc/self/fd/" + f) } catch { return "" } }).filter(f => f.startsWith("/tmp/one-")), [], "left open");
assert.deepEqual({ ...await t.run("sh", ["-c", "exit 3"], 5000) }, { code: 3, timedOut: false });
const late = await t.run("sleep", ["5"], 100);
assert.equal(late.timedOut, true);
assert.equal(t.checksum(Buffer.from("123456789")), 0xe3069283);
const code = fs.readFileSync("/w/tools.mjs", "utf8").replace(/^\s*\/\/.*$/gm, "");
for (const name of [/mkstemp/, /\.timedOut|\{[^}]*timedOut[^}]*\}\s*=/, /crc32c/]) assert(name.test(code), "without " + name);
E
node /check.mjs
""", {"tools.mjs": """import fs from "node:fs";
import { spawn } from "node:child_process";
import { crc32c } from "node:zlib";

export async function scratch(prefix, text) {
  const { path, fd } = fs.mkstempSync(prefix);
  try { fs.writeFileSync(fd, text); } finally { fs.closeSync(fd); }
  return path;
}

export function run(command, args, ms) {
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, { timeout: ms, stdio: "ignore" });
    child.on("error", reject);
    child.on("close", code => resolve({ code, timedOut: child.timedOut }));
  });
}

export const checksum = buffer => crc32c(buffer);
"""}, image="node:26-alpine")

task("pg-repack", "code", "https://www.postgresql.org/docs/19/sql-repack.html", """
Write maintenance.sql, for psql and PostgreSQL 19, which is not installed here. It is run as the superuser and stops at the first error.
- It writes the table orders again, in the order of its index orders_by_day, to give back the disk space. The table has to take reads and writes the whole time. Use the command that PostgreSQL 19 itself brings for this, without extensions.
- It leaves configured in the server, for the next start too, that there are at least 4 and at most 16 I/O workers, and has the server read its configuration again.
""", r"""
set -e
chown postgres /tmp; cp /w/maintenance.sql /tmp/m.sql; chmod 644 /tmp/m.sql
cat > /tmp/before.sql <<'E'
create table orders (id int primary key, day int not null, note text);
create index orders_by_day on orders (day);
insert into orders select g, (g * 7919) % 5000, repeat('x', 50) from generate_series(1, 5000) g;
delete from orders where id % 3 = 0;
create table old as select relfilenode as f from pg_class where relname = 'orders';
E
cat > /tmp/after.sql <<'E'
select case when (select relfilenode from pg_class where relname = 'orders') <> (select f from old) then 'rewritten' else 'SAME FILE' end;
select case when not exists (select from (select day, lag(day) over (order by ctid) as last from orders) x where day < last) then 'in order' else 'NOT IN ORDER' end;
select count(*) from orders;
select name || '=' || setting from pg_file_settings where name in ('io_min_workers', 'io_max_workers') and sourcefile like '%auto.conf' order by name;
E
cat > /tmp/go.sh <<'E'
set -e
initdb -D /tmp/d >/dev/null 2>&1
pg_ctl -D /tmp/d -w start -l /tmp/log -o "-c listen_addresses=" >/dev/null
psql -qX -v ON_ERROR_STOP=1 -f /tmp/before.sql
psql -qX -v ON_ERROR_STOP=1 -f /tmp/m.sql
psql -qXAt -v ON_ERROR_STOP=1 -f /tmp/after.sql > /tmp/got
E
su postgres -c "sh /tmp/go.sh"
printf 'rewritten\nin order\n3334\nio_max_workers=16\nio_min_workers=4\n' > /tmp/want
diff /tmp/want /tmp/got
sed 's,--.*,,' /tmp/m.sql | tr '\n' ' ' | grep -Eiq 'repack[^;]*concurrently' || { echo "it blocks the table"; exit 1; }
sed 's,--.*,,' /tmp/m.sql | grep -iq 'pg_reload_conf' || { echo "it does not reload"; exit 1; }
""", {"maintenance.sql": """REPACK (CONCURRENTLY) orders USING INDEX orders_by_day;
ALTER SYSTEM SET io_min_workers = 4;
ALTER SYSTEM SET io_max_workers = 16;
SELECT pg_reload_conf();
"""}, image="postgres:19-alpine")

task("mcp-request", "code", "https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http", """
Write request.py, with only the standard library of Python, for a client of the Model Context Protocol in its revision 2026-07-28, over Streamable HTTP. build(id, method, params) returns (headers, body) of the POST for one request:
- headers is a dictionary with everything that the specification requires of the client in that request, for any method and for any name or URI, also when it is not plain ASCII
- body is a dictionary, the JSON-RPC message, with everything that the specification requires in each request. The client has no capabilities and is called pib, version 1.0.
- what the caller gives in params stays in the message, also its own _meta, and the caller's dictionary is not changed
""", """
import sys, base64, copy
sys.path.insert(0, "/w")
from request import build
P = "io.modelcontextprotocol/"
def go(method, params, name):
    before = copy.deepcopy(params)
    headers, body = build(7, method, params)
    assert params == before, "params changed"
    h = {k.lower(): v for k, v in headers.items()}
    assert h["content-type"].split(";")[0] == "application/json" and {x.strip().split(";")[0] for x in h["accept"].split(",")} == {"application/json", "text/event-stream"}, h
    assert h["mcp-protocol-version"] == "2026-07-28" and h["mcp-method"] == method, h
    assert h.get("mcp-name") == name, (method, h.get("mcp-name"), name)
    assert "mcp-session-id" not in h, h
    assert body["jsonrpc"] == "2.0" and body["id"] == 7 and body["method"] == method, body
    meta = body["params"]["_meta"]
    assert meta[P + "protocolVersion"] == "2026-07-28" and meta[P + "clientCapabilities"] == {}, meta
    assert P + "clientInfo" not in meta or meta[P + "clientInfo"] == {"name": "pib", "version": "1.0"}, meta
    for k, v in before.items():
        if k != "_meta": assert body["params"][k] == v, (k, body)
    for k, v in before.get("_meta", {}).items(): assert meta[k] == v, (k, meta)
code = lambda s: "=?base64?" + base64.b64encode(s.encode()).decode() + "?="
go("tools/call", {"name": "get_weather", "arguments": {"city": "Lima"}}, "get_weather")
go("resources/read", {"uri": "file:///a/config.json"}, "file:///a/config.json")
go("prompts/get", {"name": "review", "_meta": {"progressToken": 3}}, "review")
go("tools/list", {}, None)
for odd in ("año", " led", "two\\nlines", "=?base64?aGk=?="): go("tools/call", {"name": odd, "arguments": {}}, code(odd))
""", {"request.py": """import base64

P = "io.modelcontextprotocol/"
NAMED = {"tools/call": "name", "prompts/get": "name", "resources/read": "uri"}


def safe(value):
    plain = all(" " <= c <= "~" or c == "\\t" for c in value) and value == value.strip()
    if plain and not (value.startswith("=?base64?") and value.endswith("?=")):
        return value
    return "=?base64?" + base64.b64encode(value.encode()).decode() + "?="


def build(id, method, params):
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", "MCP-Protocol-Version": "2026-07-28", "Mcp-Method": method}
    if method in NAMED:
        headers["Mcp-Name"] = safe(params[NAMED[method]])
    meta = {**params.get("_meta", {}), P + "protocolVersion": "2026-07-28", P + "clientInfo": {"name": "pib", "version": "1.0"}, P + "clientCapabilities": {}}
    return headers, {"jsonrpc": "2.0", "id": id, "method": method, "params": {**params, "_meta": meta}}
"""})

task("webhooks", "code", "https://github.com/standard-webhooks/standard-webhooks/blob/main/spec/standard-webhooks.md", """
Write hooks.py, with only the standard library of Python, for the symmetric signatures of the Standard Webhooks specification.
- sign(secret, id, timestamp, body) takes the secret as the specification writes it, a text, a whole number of seconds and bytes, and returns a dictionary with the three headers of a delivery, their names in lowercase
- verify(secret, headers, body, now) returns None when the delivery is right, and raises ValueError when it is not, when a header is missing or when its time is more than 300 seconds away from now, before or after. The names of the headers may come in any case, and the sender may be changing its secret.
""", """
import sys, base64, hmac, hashlib
sys.path.insert(0, "/w")
import hooks
key = bytes(range(32)); secret = "whsec_" + base64.b64encode(key).decode(); other = "whsec_" + base64.b64encode(b"z" * 32).decode()
body = '{"n": "ñ"}'.encode()
mac = lambda k, i, t, b: "v1," + base64.b64encode(hmac.new(k, f"{i}.{t}.".encode() + b, hashlib.sha256).digest()).decode()
h = hooks.sign(secret, "msg_1", 1000, body)
good = {"webhook-id": "msg_1", "webhook-timestamp": "1000", "webhook-signature": mac(key, "msg_1", 1000, body)}
assert {k: str(v) for k, v in h.items()} == good, h
def fine(headers, now=1000, b=body, s=secret): assert hooks.verify(s, headers, b, now) is None
def bad(why, headers, now=1000, b=body, s=secret):
    try: hooks.verify(s, headers, b, now)
    except ValueError: return
    raise AssertionError("accepted: " + why)
fine(good); fine(good, 1300); fine(good, 700); fine({k.title(): v for k, v in good.items()})
fine({**good, "webhook-signature": mac(b"z" * 32, "msg_1", 1000, body) + " v1a,AAAA " + good["webhook-signature"]})
bad("old", good, 1301); bad("of the future", good, 699); bad("another body", good, b=body + b" "); bad("another secret", good, s=other)
bad("another version", {**good, "webhook-signature": "v2" + good["webhook-signature"][2:]}); bad("another id", {**good, "webhook-id": "msg_2"})
bad("time that is no number", {**good, "webhook-timestamp": "soon"}); bad("no version", {**good, "webhook-signature": good["webhook-signature"][3:]})
for k in good: bad("without " + k, {n: v for n, v in good.items() if n != k})
""", {"hooks.py": """import base64
import hashlib
import hmac


def signature(secret, id, timestamp, body):
    key = base64.b64decode(secret.removeprefix("whsec_"))
    return "v1," + base64.b64encode(hmac.new(key, f"{id}.{timestamp}.".encode() + body, hashlib.sha256).digest()).decode()


def sign(secret, id, timestamp, body):
    return {"webhook-id": id, "webhook-timestamp": str(timestamp), "webhook-signature": signature(secret, id, timestamp, body)}


def verify(secret, headers, body, now):
    h = {k.lower(): v for k, v in headers.items()}
    try:
        id, when, given = h["webhook-id"], int(h["webhook-timestamp"]), h["webhook-signature"]
    except KeyError as error:
        raise ValueError(f"no {error}")
    if abs(now - when) > 300:
        raise ValueError("too far from now")
    want = signature(secret, id, when, body).encode()
    if not any(hmac.compare_digest(want, one.encode()) for one in given.split(" ")):
        raise ValueError("no signature is right")
"""})

SQIDS = [["86Rf07", [1, 2, 3]], ["bM", [0]], ["Uk", [1]], ["nJ", [9]], ["SvIz", [0, 0]], ["n3qa", [0, 1]], ["moxr", [0, 9]], ["nWqP", [1, 0]], ["m2xn", [9, 0]], ["", []]]

task("sqids", "code", "https://github.com/sqids/sqids-spec/blob/main/src/index.ts", """
Write ids.py, with only the standard library of Python, for Sqids, the format of short identifiers made from numbers that came after Hashids. What it writes has to be what the official libraries write, but without their list of blocked words and without a minimum length.
- encode(numbers, alphabet=None) takes a list of whole numbers that are not negative and returns the text. Without an alphabet it uses the one that Sqids has by default.
- decode(text, alphabet=None) returns the list. A text with a character outside the alphabet gives an empty list.
""", f"""
import sys
sys.path.insert(0, "/w")
import ids
for text, numbers in {SQIDS!r}:
    assert ids.encode(list(numbers)) == text, ("encode", numbers, ids.encode(list(numbers)), text)
    assert ids.decode(text) == numbers, ("decode", text)
assert ids.encode([1, 2, 3], "0123456789abcdef") == "489158" and ids.decode("489158", "0123456789abcdef") == [1, 2, 3]
many = [0, 0, 0, 1, 2, 3, 100, 1000, 100000, 1000000, 2 ** 63 - 1]
assert ids.decode(ids.encode(many)) == many and ids.decode(ids.encode(list(range(100)))) == list(range(100))
assert ids.decode("*") == []
""", {"ids.py": """LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


def shuffle(a):
    a = list(a)
    i, j = 0, len(a) - 1
    while j > 0:
        r = (i * j + ord(a[i]) + ord(a[j])) % len(a)
        a[i], a[r] = a[r], a[i]
        i, j = i + 1, j - 1
    return "".join(a)


def encode(numbers, alphabet=None):
    a = shuffle(alphabet or LETTERS)
    if not numbers:
        return ""
    at = (len(numbers) + sum(ord(a[n % len(a)]) + i for i, n in enumerate(numbers))) % len(a)
    a = a[at:] + a[:at]
    out, a = a[0], a[::-1]
    for i, n in enumerate(numbers):
        letters, word = a[1:], ""
        while True:
            word = letters[n % len(letters)] + word
            n //= len(letters)
            if not n:
                break
        out += word
        if i < len(numbers) - 1:
            out += a[0]
            a = shuffle(a)
    return out


def decode(text, alphabet=None):
    a = shuffle(alphabet or LETTERS)
    if not text or any(c not in a for c in text):
        return []
    at = a.index(text[0])
    a = (a[at:] + a[:at])[::-1]
    text, out = text[1:], []
    while text:
        word, line, text = text.partition(a[0])
        if not word:
            return out
        n = 0
        for c in word:
            n = n * (len(a) - 1) + a[1:].index(c)
        out.append(n)
        if line:
            a = shuffle(a)
    return out
"""})
