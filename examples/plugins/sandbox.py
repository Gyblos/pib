#!/usr/bin/env python3
"""The commands of the model run in a sandbox: a container of Docker, or a machine of InstaBox or Daytona.

    PIB_SANDBOX=docker       the default. PIB_SANDBOX_IMAGE (node:24) has to have bash and git, and
                             PIB_SANDBOX_DOCKER has more options for docker run, such as "--network none"
    PIB_SANDBOX=instabox     with INSTABOX_API_KEY
    PIB_SANDBOX=daytona      with DAYTONA_API_KEY, and DAYTONA_API_URL if it is not the usual one

The files stay in your folder, where pib reads and edits them. Before a command what changed here goes to the
sandbox, and after it what changed there comes back. What git ignores goes neither way. Each project has one
sandbox, for all its threads. Outside of the project the model only reads your skills and the folders in
PIB_SANDBOX_READ, with : between them. It needs python3 and git.

Another provider is one more class like Docker: create, run, delete.
"""
import base64, contextlib, fcntl, hashlib, http.client, io, json, os, secrets, shlex, shutil, subprocess, sys, tarfile, time, urllib.parse

LONGEST = 600                                     # what pib gives a plugin at most
IDLE = 1800                                       # a sandbox that nobody uses for this long goes
SHOWN, LINES = 50 * 1024, 2000                    # what pib itself shows of a command
ROOT = os.path.expanduser(os.environ.get("PIB_SANDBOX_STATE") or "~/.cache/pib-sandbox")
TOOLS = ("read", "edit", "write", "grep", "find", "ls")
EMPTY = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"  # git's name for a folder without files


class Failure(Exception): "What the model is told."
class Gone(Exception): "The sandbox is not there any more."


def digest(*parts): return hashlib.sha256("\0".join(parts).encode()).hexdigest()[:20]


@contextlib.contextmanager
def locked(path):
    with open(path, "a") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


# ---- the providers

class Docker:
    def __init__(self, name): self.box = "pib-" + name

    def docker(self, *args, data=b""):
        try: return subprocess.run(["docker", *args], input=data, capture_output=True)
        except FileNotFoundError: raise Failure("Docker is not installed")

    def create(self):
        image = os.environ.get("PIB_SANDBOX_IMAGE") or "node:24"
        if (p := self.docker("image", "inspect", image)).returncode:
            raise Failure(f"first run: docker pull {image}" if b"o such image" in p.stderr else p.stderr.decode().strip())
        self.delete(self.box)
        live = f"mkdir -p /opt/pib; touch /opt/pib/used; while [ $(($(date +%s) - $(stat -c %Y /opt/pib/used))) -lt {IDLE} ]; do sleep 20; done"
        p = self.docker("run", "-d", "--rm", "--init", "--name", self.box, "--label", "made-by=pib-sandbox",
                        *shlex.split(os.environ.get("PIB_SANDBOX_DOCKER", "")), image, "sh", "-c", live)
        if p.returncode: raise Failure(p.stderr.decode().strip())
        return self.box

    def run(self, box, script, data=b""):
        p = self.docker("exec", "-i", box, "bash", "-c", script, data=data)
        if p.returncode and (b"o such container" in p.stderr or b"is not running" in p.stderr): raise Gone()
        if p.returncode: raise Failure(p.stderr.decode("utf8", "replace").strip()[-600:])
        return p.stdout

    def delete(self, box): self.docker("rm", "-f", box)


class Remote:
    """What both services share: requests, and data that is too long to go inside of one."""
    host, key_name, most = "", "", 200_000

    def __init__(self, name):
        self.name, self.key = name, os.environ.get(self.key_name)
        if not self.key: raise Failure(f"{self.key_name} is not set where pib was started")

    def ask(self, method, path, body=None, kind="application/json", again=False, timeout=60, host=None, **headers):
        """One request. Only what can't do a thing twice is sent `again`."""
        again = again or method == "GET"
        data = json.dumps(body).encode() if isinstance(body, dict) else body
        for turn in range(4):
            try:
                c = http.client.HTTPSConnection(host or self.host, timeout=timeout)
                c.request(method, path, data, {**self.sign(), "User-Agent": "pib-sandbox", "Content-Type": kind, **headers})
                r = c.getresponse(); got = r.read(); c.close()
            except (http.client.HTTPException, OSError) as e:
                if again and turn < 3: time.sleep(.5 * 2 ** turn); continue
                raise Failure(f"the connection with {self.host} failed: {type(e).__name__}")
            if r.status >= 500 and again and turn < 3: time.sleep(.5 * 2 ** turn); continue
            try: return r.status, json.loads(got) if got else {}
            except ValueError: return r.status, got

    def good(self, answer):
        status, x = answer
        if status < 300: return x
        why = x.get("error") or x.get("message") if isinstance(x, dict) else x
        raise Failure(f"{self.host} said {status}: {why.get('message') if isinstance(why, dict) else why}"[:400])

    def run(self, box, script, data=b""):
        there = "/tmp/pib-" + secrets.token_hex(8)
        text = base64.b64encode(data).decode()
        if len(text) > self.most: self.put(box, there, data); source = f"cat {there}; rm -f {there}"
        else: source = f"base64 -d <<'PIB'\n{text}\nPIB"
        # What comes back is text for the same reason, and a file when it is long.
        said = self.exec(box, f"""run() {{
{script}
}}
{{ {source}
}} | (run) > {there}.out; code=$?; [ $code = 0 ] || exit $code
if [ $(stat -c %s {there}.out) -gt {self.most} ]; then chmod 644 {there}.out; echo file; else base64 {there}.out; rm -f {there}.out; fi""")
        if said.strip() != "file": return base64.b64decode(said)
        got = self.get(box, there + ".out"); self.exec(box, f"rm -f {there}.out")
        return got


class InstaBox(Remote):
    host, key_name = "api.instabox.sh", "INSTABOX_API_KEY"

    def sign(self): return {"X-API-Key": self.key}

    def create(self):
        for m in self.good(self.ask("GET", "/v1/machines?metadata=" + urllib.parse.quote("pib-sandbox:" + self.name)))["machines"]:
            if (m.get("metadata") or {}).get("pib-sandbox") == self.name: self.delete(m["id"])
        key, end = secrets.token_hex(16), time.time() + 120
        while True:                               # a few starts a minute are allowed
            status, x = self.ask("POST", "/v1/machines", {"metadata": {"pib-sandbox": self.name}, "deleteAfterSeconds": 4 * IDLE}, again=True, **{"Idempotency-Key": key})
            wait = status == 429 and isinstance(x, dict) and x["error"].get("code") == "rate_limited" and x["error"].get("retryAfterSeconds") or 0
            if not wait or time.time() + wait > end: break
            time.sleep(wait)
        box, end = self.good((status, x))["machineId"], time.time() + 120
        while (state := self.good(self.ask("GET", "/v1/machines/" + box))["state"]) != "running":
            if state in ("failed", "error", "deleted") or time.time() > end: raise Failure(f"the machine ended as {state}")
            time.sleep(.5)
        return box

    def exec(self, box, script):
        status, x = self.ask("POST", f"/v1/machines/{box}/exec", {"argv": ["sudo", "-n", "bash"], "stdin": script, "timeoutSeconds": 600, "noHistory": True}, timeout=LONGEST + 20)
        if status in (404, 410): raise Gone()
        x = self.good((status, x))
        if x["exitCode"]: raise Failure(x["stderr"].strip()[-600:] or f"it ended with code {x['exitCode']}")
        return x["stdout"]

    def put(self, box, path, data): self.good(self.ask("PUT", f"/v1/machines/{box}/files?path={path}&mode=0600", data, "application/octet-stream", again=True, timeout=300))

    def get(self, box, path):
        status, x = self.ask("GET", f"/v1/machines/{box}/files/content?path={path}", timeout=300)
        return x if isinstance(x, bytes) else self.good((status, x))

    def keep(self, box):
        """It is deleted two hours after the last time that this was said."""
        self.ask("PATCH", "/v1/machines/" + box, {"deleteAfterSeconds": 4 * IDLE}, again=True, **{"X-Confirm-Delete": box, "Idempotency-Key": secrets.token_hex(16)})

    def delete(self, box):
        end = time.time() + 40
        while True:                               # one that is being made can't be deleted yet
            status, x = self.ask("DELETE", "/v1/machines/" + box, again=True, **{"X-Confirm-Delete": box, "Idempotency-Key": secrets.token_hex(16)})
            if status in (404, 410): return
            if status != 409 or time.time() > end: break
            time.sleep(.5)
        self.good((status, x))
        while self.ask("GET", "/v1/machines/" + box)[0] == 200 and time.time() < end: time.sleep(.5)


class Daytona(Remote):
    key_name = "DAYTONA_API_KEY"

    def __init__(self, name):
        super().__init__(name)
        url = os.environ.get("DAYTONA_API_URL") or "https://api.daytona.com"
        u = urllib.parse.urlsplit(url if "//" in url else "https://" + url)
        if u.scheme != "https": raise Failure("DAYTONA_API_URL has to be an https address")
        self.host, self.base = u.netloc, u.path.rstrip("/")

    def sign(self): return {"Authorization": "Bearer " + self.key}

    def create(self):
        labels = {"made-by": "pib-sandbox", "project": self.name}
        for b in self.good(self.ask("GET", f"{self.base}/sandboxes/search?" + urllib.parse.urlencode({"labels": json.dumps(labels), "limit": 100})))["sandboxes"]:
            if b.get("status") != "deleted": self.delete(b["id"])
        x = self.good(self.ask("POST", self.base + "/sandboxes", {"cpu": 2, "cores_max": 4, "memory_mib": 4096, "labels": labels, "idempotency_key": secrets.token_hex(16), "wait_seconds": 20,
            "lifecycle_policy": {"timeout_seconds": 86400, "on_timeout": "delete", "idle_expiry_seconds": IDLE, "on_idle_timeout": "delete"}}, again=True))
        end = time.time() + 120
        while x["status"] != "running":
            if x["status"] in ("failed", "lost", "stopped", "deleting", "deleted") or time.time() > end: raise Failure(f"the sandbox ended as {x['status']}")
            time.sleep(.3); x = self.good(self.ask("GET", f"{self.base}/sandboxes/{x['id']}"))
        u = urllib.parse.urlsplit(x["toolbox_proxy_url"].rstrip("/"))
        return f"{x['id']} {u.netloc} {u.path}"

    def there(self, box, method, path, *a, **k):
        name, host, base = box.split(" ")
        status, x = self.ask(method, f"{base}/{name}{path}", *a, host=host, **k)
        if status in (404, 410) and self.ask("GET", f"{self.base}/sandboxes/{name}")[1].get("status") in (None, "deleted", "deleting"): raise Gone()
        return self.good((status, x))

    def exec(self, box, script):
        p = self.there(box, "POST", "/processes?waitMs=3000", {"shellCommand": script, "shell": "/bin/bash", "cwd": "/"})
        while p["state"] != "terminal":
            self.there(box, "GET", f"/processes/{p['id']}/wait?timeoutMs=3000"); p = self.there(box, "GET", "/processes/" + p["id"])
        out, at = {"stdout": "", "stderr": ""}, ""
        while True:
            page = self.there(box, "GET", f"/processes/{p['id']}/logs" + ("?cursor=" + urllib.parse.quote(at) if at else ""))
            for f in page["frames"]: out[f["channel"]] = out.get(f["channel"], "") + f["data"]
            at = page.get("nextCursor") or at
            if page["eof"]: break
            if not page["frames"]: time.sleep(.05)
        if p.get("exitCode"): raise Failure(out["stderr"].strip()[-600:] or f"it ended with code {p['exitCode']}")
        return out["stdout"]

    def put(self, box, path, data):
        edge = "pib" + secrets.token_hex(12)
        body = f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="f"\r\n\r\n'.encode() + data + f"\r\n--{edge}--\r\n".encode()
        self.there(box, "POST", "/files/upload?path=" + path, body, "multipart/form-data; boundary=" + edge, again=True, timeout=300)

    def get(self, box, path): return self.there(box, "GET", "/files/download?path=" + path, timeout=300)

    def delete(self, box):
        status, x = self.ask("DELETE", f"{self.base}/sandboxes/{box.split(' ')[0]}", again=True)
        if status not in (404, 409): self.good((status, x))


def readable():
    """Folders outside of the project that the model may read here: those of skills, and the ones that you name."""
    for d in (os.environ.get("PIB_AGENT_DIR"), "~/.pib", "~/.pi/agent", "~/.agents"):
        if d: yield os.path.expanduser(d) + "/skills"
    for d in (os.environ.get("PIB_SANDBOX_READ") or "").split(":"):
        if d: yield os.path.expanduser(d)


PROVIDERS = {"docker": Docker, "instabox": InstaBox, "daytona": Daytona}


# ---- what runs there

# Both sides have a git of their own, beside that of the project, only to know what changed and to carry it.
GIT = """g() { GIT_DIR=$P/git GIT_WORK_TREE="$TOP" GIT_INDEX_FILE=$P/index GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 \\
  GIT_AUTHOR_NAME=pib GIT_AUTHOR_EMAIL=pib@localhost GIT_COMMITTER_NAME=pib GIT_COMMITTER_EMAIL=pib@localhost git -c gc.auto=0 -c core.safecrlf=false "$@"; }"""

COMMAND = GIT + """
set -e
mkdir -p $C $P "$TOP"; touch /opt/pib/used; tar xzf - -C $C
exec 9> $P/lock; flock 9
if [ ! -d $P/git ]; then g init -q; echo '* -text -filter -ident -working-tree-encoding' > $P/git/info/attributes; fi
cp $C/exclude $P/git/info/exclude
if [ -f $C/history ] && [ ! -e "$TOP/.git" ]; then
  mkdir "$TOP/.git"; tar xf $C/history -C "$TOP/.git"; cd "$TOP"
  git config core.bare false; git config user.name pib; git config user.email pib@localhost; git remote remove origin 2> /dev/null || true
fi
cd "$TOP"
if [ -f $C/in ]; then
  g fetch -q $C/in refs/pib/in:refs/pib/in --force; g read-tree $TO
  g diff-tree -r -z --no-renames --name-only --diff-filter=D $FROM $TO | xargs -0r rm -f --
  g diff-tree -r -z --no-renames --name-only --diff-filter=d $FROM $TO | g checkout-index -f -u -z --stdin
fi
[ ! -f $C/history ] || git reset -q 2> /dev/null || true
flock -u 9; exec 9>&-
head() { git -C "$TOP" rev-parse -q --verify HEAD 2> /dev/null || true; }
was=$(head); mkdir -p "$CWD"
[ -e "$GIVEN" ] || { mkdir -p "$(dirname "$GIVEN")"; ln -s "$CWD" "$GIVEN"; }
cd "$GIVEN"
setsid timeout -k 3 $SECONDS_LEFT bash $C/command > $C/out 2>&1 < /dev/null &
echo $! > $C/pid; [ ! -e $C/stop ] || kill -9 -- -$(cat $C/pid)
code=0; wait $! || code=$?
[ "$(head)" = "$was" ] || echo 1 > $C/committed
exec 9> $P/lock; flock 9
touch /opt/pib/used; cd "$TOP" 2> /dev/null || { mkdir -p "$TOP"; cd "$TOP"; }
g add -A --ignore-errors . 2> /dev/null || true
tree=$(g write-tree); n=$(($(cat $P/count 2> /dev/null || echo 0) + 1)); echo $n > $P/count
commit=$TO; : > $C/there
if [ $tree != $TREE ]; then
  commit=$(g commit-tree $tree -p $TO -m there); g update-ref refs/pib/there $commit
  g bundle create -q $C/there refs/pib/there ^$TO 2> /dev/null
fi
echo $code > $C/code; echo $n > $C/n; echo $commit > $C/commit; wc -lc < $C/out > $C/size
tail -c """ + str(SHOWN + 4) + """ $C/out > $C/end
tar czf - -C $C code n commit size end there $([ ! -f $C/committed ] || echo committed)
if [ $(stat -c %s $C/out) -gt """ + str(SHOWN) + """ ] || [ $(wc -l < $C/out) -gt """ + str(LINES) + """ ]; then mv $C/out $C.txt; fi
rm -rf $C
"""
STOP = """mkdir -p $C; touch $C/stop; for i in $(seq 50); do [ ! -s $C/pid ] || { kill -9 -- -$(cat $C/pid); exit 0; }; sleep .1; done; exit 0"""


def pack(files):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz", compresslevel=1) as t:
        for name, data in files.items():
            if data is not None: i = tarfile.TarInfo(name); i.size = len(data); t.addfile(i, io.BytesIO(data))
    return out.getvalue()


def unpack(data):
    with tarfile.open(fileobj=io.BytesIO(data)) as t: return {m.name: t.extractfile(m).read() for m in t if m.isfile()}


# ---- the folder here

class Folder:
    """The folder where a session works, and what the sandbox of its project has of it."""
    def __init__(self, cwd):
        self.given, self.cwd = cwd, os.path.realpath(cwd)
        def ask(*a): return subprocess.run(["git", "-C", self.cwd, "rev-parse", "--path-format=absolute", *a], capture_output=True, text=True).stdout.strip()
        self.top = os.path.realpath(ask("--show-toplevel") or self.cwd)
        self.git = ask("--git-common-dir")                  # the same for all the worktrees of a project
        if (os.path.expanduser("~") + "/").startswith(self.top.rstrip("/") + "/"): raise Failure(f"{self.top} is too much to share with a sandbox. Start pib in the folder of a project")
        os.makedirs(ROOT, mode=0o700, exist_ok=True)
        with locked(ROOT + "/id.lock"):                     # so that another computer with the same folder has another sandbox
            if not os.path.exists(ROOT + "/id"):
                with open(ROOT + "/id", "w") as f: f.write(secrets.token_hex(16))
        with open(ROOT + "/id") as f: me = f.read()
        provider = os.environ.get("PIB_SANDBOX") or "docker"
        if provider not in PROVIDERS: raise Failure(f"PIB_SANDBOX can be {', '.join(PROVIDERS)}, not {provider}")
        self.far = PROVIDERS[provider](digest(me, self.git or self.top))
        self.project = f"{ROOT}/{provider}-{digest(me, self.git or self.top)}"
        self.id = digest(provider, self.top); self.mine = f"{self.project}/{self.id}"

    # ---- its sandbox

    def sandbox(self, lost=None):
        """The name of the one there is, or of a new one. `lost` is one that turned out not to be there."""
        with locked(self.project + ".lock"):
            known = self.known()
            if known and known["box"] != lost:
                if hasattr(self.far, "keep") and time.time() - known["kept"] > IDLE / 2: self.far.keep(known["box"]); self.know(known["box"])
                return known["box"]
            self.forget()
            for old in os.listdir(ROOT):                    # what is known of sandboxes that went long ago
                path = os.path.join(ROOT, old)
                if os.path.exists(path + "/box") and time.time() - os.path.getmtime(path + "/box") > 7 * 86400: shutil.rmtree(path, ignore_errors=True)
                if old.endswith((".private", ".lock")) and time.time() - os.path.getmtime(path) > 30 * 86400: os.remove(path)
            box = self.far.create()
            os.makedirs(self.project, mode=0o700); self.know(box)
            return box

    def known(self):
        try:
            with open(self.project + "/box") as f: return json.load(f)
        except (FileNotFoundError, ValueError): return None

    def know(self, box):
        with open(self.project + "/box", "w") as f: json.dump({"box": box, "kept": time.time()}, f)

    def forget(self): shutil.rmtree(self.project, ignore_errors=True)

    # ---- what it has

    def g(self, *args, data=None, fails=False, index="index"):
        env = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, "GIT_DIR": self.mine + "/git", "GIT_WORK_TREE": self.top, "GIT_INDEX_FILE": f"{self.mine}/{index}",
               "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", **{f"GIT_{w}_{k}": v for w in ("AUTHOR", "COMMITTER") for k, v in (("NAME", "pib"), ("EMAIL", "pib@localhost"))}}
        p = subprocess.run(["git", "-C", self.top, "-c", "gc.auto=0", "-c", "core.safecrlf=false", *args], input=data, capture_output=True, env=env)
        if p.returncode and not fails: raise Failure(f"git {args[0]}: {p.stderr.decode('utf8', 'replace').strip()[-400:]}")
        return p if fails else p.stdout

    def theirs(self, *args):
        p = subprocess.run(["git", "-C", self.top, *args], capture_output=True)
        return p.stdout if p.returncode == 0 else b""

    def ready(self):
        """Its git here, which takes from that of the project what is there already."""
        if os.path.exists(self.mine + "/git/ready"): return
        shutil.rmtree(self.mine, ignore_errors=True); os.makedirs(self.mine, mode=0o700)
        self.g("init", "-q")
        with open(self.mine + "/git/info/attributes", "w") as f: f.write("* -text -filter -ident -working-tree-encoding\n")
        with open(self.mine + "/git/info/exclude", "wb") as f: f.write(self.exclude())
        if self.git:
            with open(self.mine + "/git/objects/info/alternates", "w") as f: f.write(self.git + "/objects\n")
            if head := self.theirs("rev-parse", "-q", "--verify", "HEAD^{tree}").decode().strip(): self.g("read-tree", head)
        open(self.mine + "/git/ready", "w").close()

    def exclude(self):
        """What git ignores by your own settings and not by a file of the project."""
        own = self.theirs("config", "--path", "core.excludesFile").decode().strip() or (os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")) + "/git/ignore"
        out = b""
        for path in (own, self.git + "/info/exclude" if self.git else ""):
            if path and os.path.isfile(path):
                with open(path, "rb") as f: out += f.read() + b"\n"
        return out

    def now(self):
        """The files as they are: a tree of git."""
        out = b"".join(b":(top,exclude,literal)" + n + b"\0" for n in sorted(self.private()))
        self.g("add", "-A", "--ignore-errors", "--pathspec-from-file=-", "--pathspec-file-nul", data=b":(top)\0" + out, fails=True)
        return self.g("write-tree").decode().strip()

    def left(self):
        """What is only in the sandbox, because it could not come here."""
        try:
            with open(self.mine + "/left") as f: return {os.fsencode(n) for n in json.load(f)}
        except FileNotFoundError: return set()

    def with_left(self, tree, known):
        """The files here and those, so that they are not taken for deleted. In an index apart: here they don't exist."""
        if not known or not (left := self.left()): return tree
        here, there = self.files(tree), self.files(known)
        lines = [b"%s %s\t%s" % (*there[n], n) for n in left if n in there and n not in here]
        if not lines: return tree
        self.g("read-tree", tree, index="index.left")
        self.g("update-index", "-z", "--index-info", data=b"\0".join(lines) + b"\0", index="index.left")
        return self.g("write-tree", index="index.left").decode().strip()

    def private(self, look=False):
        """What git ignored here at some moment: it stays here also after the model takes it out of .gitignore."""
        path = f"{ROOT}/{self.id}.private"
        try:
            with open(path, "rb") as f: known = {n for n in f.read().split(b"\0") if n}
        except FileNotFoundError: known = set()
        if look:
            ask = ("ls-files", "-oi", "--exclude-standard", "--directory", "-z")
            new = {n for n in (self.theirs(*ask) if self.git else self.g(*ask)).split(b"\0") if n} - known
            if new:
                known |= new
                with open(path + ".new", "wb") as f: f.write(b"\0".join(sorted(known)))
                os.replace(path + ".new", path)
        return known

    def files(self, commit):
        out = {}
        for line in self.g("ls-tree", "-r", "-z", commit).split(b"\0"):
            if line:
                what, _, name = line.partition(b"\t"); mode, _, blob = what.split()
                if mode != b"160000": out[name] = mode, blob       # not a repository inside of this one
        return out

    def last(self):
        """The last commit of the sandbox whose files came here, and its number."""
        try:
            with open(self.mine + "/last") as f: commit, n = f.read().split(); return commit, int(n)
        except FileNotFoundError: return None, 0

    def history(self):
        """The last commits of the project, for what looks at them. Its own git stays here, with its keys and hooks."""
        if not self.git or not self.theirs("rev-parse", "-q", "--verify", "HEAD"): return None
        new = f"{self.mine}/history"; shutil.rmtree(new, ignore_errors=True)
        p = subprocess.run(["git", "clone", "-q", "--bare", "--depth", "50", "--no-tags", "file://" + urllib.parse.quote(self.top), new], capture_output=True)
        if p.returncode: return None
        shutil.rmtree(new + "/hooks", ignore_errors=True)
        out = io.BytesIO()
        with tarfile.open(fileobj=out, mode="w") as t:
            def nobody(i): i.uid = i.gid = 0; i.uname = i.gname = ""; return i
            for name in sorted(os.listdir(new)): t.add(f"{new}/{name}", name, filter=nobody)
        shutil.rmtree(new)
        return out.getvalue()

    # ---- a command

    def bash(self, args, began):
        box = self.sandbox()
        for turn in (1, 2):
            try: return self.command(box, args, began)
            except Gone:
                if turn == 2: raise Failure("it went away while it was used")
                box = self.sandbox(lost=box)

    def command(self, box, args, began):
        call = secrets.token_hex(8); there = "/opt/pib/calls/" + call
        with locked(self.mine + ".lock"):
            self.ready(); self.private(look=True); known, _ = self.last()
            tree = self.with_left(self.now(), known); sent = known
            files = {"command": args["command"].encode(), "exclude": self.exclude(), "in": None}
            if not known or self.g("rev-parse", known + "^{tree}").decode().strip() != tree:
                sent = self.g("commit-tree", tree, *(["-p", known] if known else []), "-m", "here").decode().strip()
                self.g("update-ref", "refs/pib/in", sent)
                files["in"] = self.g("bundle", "create", "-q", "-", "refs/pib/in", *(["^" + known] if known else []))
            if not known: files["history"] = self.history()
        asked = args.get("timeout") or LONGEST
        left = min(asked, LONGEST - 15 - (time.time() - began))
        names = {"C": there, "P": "/opt/pib/" + self.id, "TOP": self.top, "CWD": self.cwd, "GIVEN": self.given, "FROM": known or EMPTY, "TO": sent, "TREE": tree, "SECONDS_LEFT": f"{max(left, 1):g}"}
        with guarded(self.far, box, there):
            got = unpack(self.far.run(box, "".join(f"{k}={shlex.quote(v)}\n" for k, v in names.items()) + COMMAND, pack(files)))
        notes = []
        with locked(self.mine + ".lock"):
            self.bring(got, known, sent, notes)
        return self.told(got, asked, left, there, notes)

    def bring(self, got, was, sent, notes):
        """Puts here what changed there. A file that changed here meanwhile stays as it is here."""
        commit, n = got["commit"].decode().strip(), int(got["n"])
        known, last = self.last()
        if n <= last: return                                # another command ended later and its files came first
        if commit == sent and known == was: return self.came(commit, n)
        path = f"{self.mine}/{secrets.token_hex(8)}.bundle"
        if got["there"]:
            with open(path, "wb") as f: f.write(got["there"])
            try: self.g("fetch", "-q", "--force", path, "refs/pib/there:refs/pib/there")
            finally: os.remove(path)
        here, there, before = self.files(self.now()), self.files(commit), [self.files(sent)] + ([self.files(known)] if known else [])
        put, gone, kept, out = [], [], [], []
        for name in sorted(here.keys() | there.keys()):
            new, old = there.get(name), here.get(name)
            if new == old: continue
            if not any(b.get(name) == old for b in before):       # it changed here since the sandbox had it
                if not any(b.get(name) == new for b in before): kept.append(name)
            elif new is None: gone.append(name)
            elif new[0] == b"120000" and not self.inside(name, self.g("cat-file", "blob", new[1].decode())): out.append(name)
            else: put.append(name)
        if gone and not put and len(gone) == len(here) or len(gone) > 20 and len(gone) * 2 > len(here):
            with contextlib.suppress(FileNotFoundError): os.remove(self.mine + "/last")      # the next command gets them all again
            notes.append(f"This deleted {len(gone)} of the {len(here)} files of the project in the sandbox. The folder of the user still has them all, and the sandbox will too with the next command. If they really have to go, tell the user")
            return
        for name in gone:
            where = os.path.join(self.top.encode(), name); up = os.path.dirname(where)
            if os.path.realpath(up) != up: continue               # through a link that is only here
            with contextlib.suppress(OSError):
                os.remove(where)
                while up != self.top.encode(): os.rmdir(up); up = os.path.dirname(up)
        for name in list(put):                              # never over something that only is here
            at, parts = self.top.encode(), name.split(b"/")
            ups = [os.path.join(at, *parts[:i]) for i in range(1, len(parts))]
            if name not in here and os.path.lexists(os.path.join(at, name)) or any(os.path.lexists(u) and (os.path.islink(u) or not os.path.isdir(u)) for u in ups) or os.path.isdir(os.path.join(at, name)) and not os.path.islink(os.path.join(at, name)):
                put.remove(name); kept.append(name); out.append(name)
        if put:
            self.g("read-tree", commit, index="index.there")          # apart, as in with_left
            p = self.g("checkout-index", "-f", "-z", "--stdin", data=b"\0".join(put) + b"\0", fails=True, index="index.there")
            if p.returncode: notes.append("Some files could not be written in the folder: " + p.stderr.decode("utf8", "replace").strip()[-300:])
        self.came(commit, n)
        left = [os.fsdecode(n) for n in self.left() | set(out) if n in there]
        with open(self.mine + "/left", "w") as f: json.dump(left, f)
        out = [n for n in out if n not in kept]
        names = lambda l: ", ".join(n.decode("utf8", "replace") for n in l[:5]) + (f" and {len(l) - 5} more" if len(l) > 5 else "")
        if kept: notes.append(f"The folder of the user has something else with this name, so what the sandbox has was left there: {names(kept)}")
        if out: notes.append(f"Links that lead out of the project stay in the sandbox: {names(out)}")

    def came(self, commit, n):
        with open(self.mine + "/last.new", "w") as f: f.write(f"{commit} {n}")
        os.replace(self.mine + "/last.new", self.mine + "/last")

    def inside(self, name, target):
        where = os.path.normpath(os.path.join(self.top.encode(), os.path.dirname(name), target))
        return (where + b"/").startswith(self.top.encode() + b"/")

    def told(self, got, asked, left, there, notes):
        lines, size = map(int, got["size"].split()); code = int(got["code"])
        text = got["end"][-SHOWN:].decode("utf8", "replace")
        shown = text.splitlines(keepends=True)
        if size > SHOWN and len(shown) > 1: shown = shown[1:]
        cut = size > SHOWN or len(shown) > LINES
        text = "".join(shown[-LINES:])
        if cut: text += f"\n\n[The last {len(shown[-LINES:])} lines of {lines}. All of it is in the sandbox, for bash: {there}.txt]"
        text = text or "(no output)"
        for n in notes: text += f"\n\n[{n}.]"
        if "committed" in got: text += "\n\n[That commit is only in the sandbox. Its files are in the folder of the user, not committed.]"
        if code == 124 and left < asked: return {"text": f"{text}\n\nCommand timed out after {left:.0f} seconds, the most that one can take in the sandbox. Leave it in the background, with its output in a file", "isError": True}
        if code == 124: return {"text": f"{text}\n\nCommand timed out after {asked:g} seconds", "isError": True}
        return {"text": text + (f"\n\nCommand exited with code {code}" if code else ""), "isError": code != 0}

    # ---- pib's other tools

    def file_tool(self, name, args):
        """pib does these, on the folder. This only keeps them to what the sandbox has too."""
        given = args.get("path") or args.get("file_path") or "."
        path = os.path.join(self.cwd, os.path.expanduser(given)); real = os.path.realpath(path)
        if name not in ("edit", "write") and any((os.path.normpath(path) + "/").startswith(d.rstrip("/") + "/") for d in readable()): return {}
        if real != self.top and not real.startswith(self.top + "/"):
            return {"text": f"{given} is not in {self.top}. Only that folder is shared with the sandbox where your commands run: for anything else there, use bash", "isError": True}
        inside = os.path.relpath(real, self.top)
        if inside.split("/")[0].lower() == ".git": return {"text": "The git of the user is not shared with the sandbox. Use git with bash, which has a copy of its history", "isError": True}
        if name in ("edit", "write") and os.path.basename(real) == ".gitignore" and self.git: self.private(look=True)
        if inside != "." and self.ignored(inside):
            return {"text": f"git ignores {given}, so it is not shared with the sandbox. To see or change the one of the sandbox, use bash", "isError": True}
        return {}

    def ignored(self, inside):
        p = subprocess.run(["git", "-C", self.top, "check-ignore", "-q", "--", inside], capture_output=True)
        return p.returncode == 0 or any(inside == n or inside == n.rstrip("/") or n.endswith("/") and inside.startswith(n) for n in (os.fsdecode(n) for n in self.private()))


@contextlib.contextmanager
def guarded(far, box, there):
    """Esc kills this program at once. A process of its own sees that, and stops the command there too."""
    r, w = os.pipe()
    if os.fork() == 0:
        try:
            os.setsid(); os.close(w)
            null = os.open(os.devnull, os.O_RDWR)
            for fd in (0, 1, 2): os.dup2(null, fd)
            if os.read(r, 1) != b".": far.run(box, f"C={there}\n{STOP}")
        finally: os._exit(0)
    os.close(r)
    try: yield
    finally: os.write(w, b"."); os.close(w); os.wait()


def command(q):
    f = Folder(q["cwd"]); known = f.known()
    if q["text"].strip() == "stop":
        if not known: return {"say": "There is no sandbox of this project."}
        with locked(f.project + ".lock"): f.far.delete(known["box"]); f.forget()
        return {"say": "The sandbox is deleted. The next command makes another one."}
    return {"say": f"{type(f.far).__name__}: " + (f"{known['box'].split(' ')[0]}, for {f.top}. /sandbox stop deletes it." if known else "no sandbox yet. The first command makes it.")}


def main():
    began, q = time.time(), json.loads(sys.stdin.readline())
    if q["event"] == "offers":
        return {"offers": [{"kind": "tool", "name": "bash", "seconds": LONGEST}, *({"kind": "tool", "name": n} for n in TOOLS),
                           {"kind": "command", "name": "sandbox", "about": "Says where the commands of the model run. /sandbox stop deletes it", "seconds": 120}]}
    try:
        if q["event"] == "command": return command(q)
        f = Folder(q["cwd"])
        return f.bash(q["args"], began) if q["name"] == "bash" else f.file_tool(q["name"], q["args"])
    except Failure as e:
        return {"say": f"The sandbox: {e}"} if q["event"] == "command" else {"text": f"The sandbox could not do it, and nothing ran on the computer of the user: {e}", "isError": True}


if __name__ == "__main__": print(json.dumps(main()))
