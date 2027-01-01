#!/usr/bin/env python3
"""install.sh against a stand-in for the releases on GitHub, and each built program in the systems it is for.

    python3 tests/install.py                       this system, with bin/pib
    python3 tests/install.py --dist DIR            the same, with the archives of a release
    python3 tests/install.py --dist DIR --images ubuntu:22.04 fedora:latest alpine:latest
                                                   and in clean containers (Docker, official images)

Nothing is written outside temporary folders, and nothing is downloaded but the images.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import argparse, hashlib, io, itertools, json, os, platform, re, shutil, ssl, stat, subprocess, sys, tarfile, tempfile, textwrap, threading, traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INSTALL = os.path.join(ROOT, "install.sh")
# What install.sh may use; a test takes some away.
PROGRAMS = "sh bash uname sed cut mktemp mkdir rm cp mv chmod tar gzip id tr cat sysctl sw_vers getconf dirname sha256sum shasum perl curl wget".split()


def version():
    return subprocess.run([os.path.join(ROOT, "tools/release.sh"), "version"], check=True, capture_output=True, text=True).stdout.strip()


def this_system():
    kind = {"Darwin": "macos", "Linux": "linux"}[platform.system()]
    return f"{kind}-{'arm64' if platform.machine() in ('arm64', 'aarch64') else 'x86_64'}"


class GitHub:
    """The releases, with GitHub's redirections, and a model that answers over TLS."""

    def __init__(self, folder, versions):
        self.versions = versions  # {version: {name: bytes}}, the last one being the latest
        self.asked, self.redirect = [], True
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def reply(self, status, body=b"", **headers):
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name.replace("_", "-"), value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                outer.asked.append(self.path)
                latest = re.fullmatch(r"/releases/latest/download/(.+)", self.path)
                exact = re.fullmatch(r"/releases/download/v([^/]+)/(.+)", self.path)
                if latest:
                    self.reply(302, Location=f"/releases/download/v{list(outer.versions)[-1]}/{latest[1]}")
                elif exact and exact[2] in outer.versions.get(exact[1], {}):
                    self.reply(200, outer.versions[exact[1]][exact[2]], Content_Type="application/octet-stream")
                else:
                    self.reply(404, b"Not Found")

            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                parts = [{"delta": {"role": "assistant", "content": "It works."}}, {"delta": {}, "finish_reason": "stop"}]
                lines = [json.dumps({"id": "1", "object": "chat.completion.chunk", "model": "m", "choices": [{"index": 0, **p}]}) for p in parts]
                self.reply(200, "".join(f"data: {line}\n\n" for line in [*lines, "[DONE]"]).encode(), Content_Type="text/event-stream")

        self.certificate = os.path.join(folder, "cert.pem")
        key = os.path.join(folder, "key.pem")
        subprocess.run(
            ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=pib test", "-keyout", key, "-out", self.certificate]
            + ["-addext", "subjectAltName=DNS:host.docker.internal,DNS:localhost,IP:127.0.0.1"], check=True, capture_output=True)
        # On macOS a container reaches what listens only here; on Linux it needs an open address.
        address = "127.0.0.1" if platform.system() == "Darwin" else "0.0.0.0"
        self.servers = [ThreadingHTTPServer((address, 0), Handler), ThreadingHTTPServer((address, 0), Handler)]
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(self.certificate, key)
        self.servers[1].socket = context.wrap_socket(self.servers[1].socket, server_side=True)
        self.port, self.tls_port = (s.server_port for s in self.servers)
        for s in self.servers:
            threading.Thread(target=s.serve_forever, daemon=True).start()

    def models(self, host):
        model = {"baseUrl": f"https://{host}:{self.tls_port}/v1", "api": "openai-completions", "apiKey": "k", "models": [{"id": "m"}]}
        return json.dumps({"providers": {"here": model}})


def sums(files):
    return "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(files.items())).encode()


def fake_release(number, systems):
    """An older release: a program that only says its version."""
    files = {}
    for system in systems:
        out = io.BytesIO()
        with tarfile.open(fileobj=out, mode="w:gz") as tar:
            data = f"#!/bin/sh\necho {number}\n".encode()
            info = tarfile.TarInfo(f"pib-{system}/pib")
            info.size, info.mode = len(data), 0o755
            tar.addfile(info, io.BytesIO(data))
        files[f"pib-{system}.tar.gz"] = out.getvalue()
    return {**files, "SHA256SUMS": sums(files)}


class Person:
    """Someone with an empty home, and only some programs."""

    def __init__(self, github, without=(), fakes=None):
        self.github = github
        self.root = os.path.realpath(tempfile.mkdtemp(prefix="pib-install-test-"))
        self.home, self.tmp, self.bin = (os.path.join(self.root, d) for d in ("home", "tmp", "bin"))
        for d in (self.home, self.tmp, self.bin):
            os.mkdir(d)
        for name in PROGRAMS:
            found = shutil.which(name)
            if found and name not in without:
                os.symlink(found, os.path.join(self.bin, name))
        for name, script in (fakes or {}).items():
            path = os.path.join(self.bin, name)
            if os.path.lexists(path):
                os.unlink(path)
            with open(path, "w") as f:
                f.write(f"#!/bin/sh\n{script}\n")
            os.chmod(path, 0o755)
        self.env = {"HOME": self.home, "TMPDIR": self.tmp, "PATH": self.bin, "SHELL": "/bin/zsh", "PIB_RELEASES": f"http://127.0.0.1:{github.port}/releases"}
        self.pib = os.path.join(self.home, ".local/bin/pib")

    def install(self, *args, script=None, code=0, **env):
        with open(INSTALL, "rb") as f:
            text = f.read() if script is None else script
        # As `curl ... | sh` does it.
        p = subprocess.run([os.path.join(self.bin, "sh"), "-s", "--", *args], input=text, env={**self.env, **env}, cwd=self.home, capture_output=True, timeout=120)
        out = p.stdout.decode() + p.stderr.decode()
        assert p.returncode == code, f"exit {p.returncode}, not {code}:\n{out}"
        assert os.listdir(self.tmp) == [], f"left in the temporary folder: {os.listdir(self.tmp)}\n{out}"
        return out

    def files(self):
        return sorted(os.path.relpath(os.path.join(d, f), self.home) for d, _, files in os.walk(self.home) for f in files)

    def version(self, path=None):
        return subprocess.run([path or self.pib, "--version"], env=self.env, check=True, capture_output=True, text=True).stdout.strip()

    def __enter__(self):
        return self

    def __exit__(self, kind, *_):
        if kind is None:
            shutil.rmtree(self.root)
        else:
            print(f"  its folder is {self.root}")


def test_clean(github, new):
    with Person(github) as p:
        out = p.install()
        assert f"pib {new} is in {p.pib}" in out and "~/.zshrc" in out and 'export PATH="$HOME/.local/bin:$PATH"' in out, out
        # Only the program: no shell file, nothing half done.
        assert p.files() == [".local/bin/pib"], p.files()
        assert stat.S_IMODE(os.stat(p.pib).st_mode) == 0o755 and p.version() == new
        assert "~/.bash" in p.install(SHELL="/bin/bash") and "fish_add_path" in p.install(SHELL="/usr/bin/fish")
        # The line that it gives does what it says.
        line = re.search(r"^  (export PATH=.*)$", out, re.M)[1]
        got = subprocess.run(["/bin/sh", "-c", f"{line}; pib --version"], env=p.env, capture_output=True, text=True)
        assert got.stdout.strip() == new, got


def test_answers(github, new):
    """The program runs, finds libcurl, checks a certificate with it and gets a reply."""
    with Person(github) as p:
        p.install()
        os.mkdir(os.path.join(p.home, ".pib"))
        with open(os.path.join(p.home, ".pib/models.json"), "w") as f:
            f.write(github.models("127.0.0.1"))
        run = lambda **env: subprocess.run([p.pib, "-p", "--no-session", "hello"], env={**p.env, **env}, cwd=p.home, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        good = run(CURL_CA_BUNDLE=github.certificate)
        assert good.returncode == 0 and good.stdout.strip() == "It works.", good
        assert run(PI_OFFLINE="1").returncode != 0, "it took a certificate that nobody signed"


def test_carries_itself(github, new):
    """What a release installs has its documentation and its source. A plain build, which is what is
    installed here without --dist, has neither and says so."""
    with Person(github) as p:
        p.install()
        run = lambda *args: subprocess.run([p.pib, *args], env=p.env, cwd=p.home, capture_output=True, text=True, timeout=60)
        docs = run("docs")
        if not github.carries:
            assert docs.returncode == 1 and "https://gilbertsahumada.github.io/pib/" in docs.stderr, docs
            return
        assert docs.returncode == 0 and re.search(r"^usage +Using pib: Installing, ", docs.stdout, re.M), docs
        assert run("self", "unpack", "source").returncode == 0
        for name in ("src/main.blood", "src/genome.blood", "tools/release.sh", "docs/usage.md"):
            with open(os.path.join(p.home, "source", name)) as got, open(os.path.join(ROOT, name)) as want:
                assert got.read() == want.read(), name


def test_notes(github, new):
    """The notes of a release are its part of the changelog, with links that work outside of docs/."""
    notes = lambda v: subprocess.run([os.path.join(ROOT, "tools/release.sh"), "notes", v], capture_output=True, text=True)
    first = notes("0.1.0-alpha")
    assert first.returncode == 0 and "The first release" in first.stdout and "##" not in first.stdout, first
    assert "](https://gilbertsahumada.github.io/pib/threads.html)" in first.stdout and "/usage.html#spending-limit)" in first.stdout, first
    assert "### Fixed" in notes("0.1.1-alpha").stdout and "The first release" not in notes("0.1.1-alpha").stdout
    assert notes("9.9.9").returncode != 0
    assert notes(new).returncode == 0 or notes("Unreleased").returncode == 0, "the version to come has nothing in the changelog"


def test_workflows(github, new):
    """The steps that only run when a version is published are whole, and the shell can read them."""
    steps = 0
    for name in ("release.yml", "tests.yml"):
        with open(os.path.join(ROOT, ".github/workflows", name)) as f:
            lines = f.read().split("\n")
        for n, line in enumerate(lines):
            found = re.match(r"( *)(- )?run: (.*)", line)
            if not found:
                continue
            code, deep = found[3], len(found[1]) + len(found[2] or "")
            # In one line, YAML takes what goes after " #" as a comment.
            assert " #" not in code, f"{name}:{n + 1}: {code}"
            if code == "|":
                below = itertools.takewhile(lambda l: not l.strip() or len(l) - len(l.lstrip()) > deep, lines[n + 1:])
                code = textwrap.dedent("\n".join(below))
            read = subprocess.run(["bash", "-n"], input=re.sub(r"\$\{\{.*?\}\}", "x", code), capture_output=True, text=True)
            assert read.returncode == 0 and not read.stderr, f"{name}:{n + 1}: {read.stderr}"
            steps += 1
    assert steps > 5, steps


def test_folder(github, new):
    with Person(github) as p:
        folder = os.path.join(p.home, "my programs")
        out = p.install(PIB_INSTALL_DIR=folder, PATH=f"{folder}:{p.bin}")
        assert "not in your PATH" not in out and "type: pib" in out, out
        assert p.files() == ["my programs/pib"] and p.version(os.path.join(folder, "pib")) == new
        # Another one that comes first is told, not touched.
        with open(os.path.join(p.bin, "pib"), "w") as f:
            f.write("#!/bin/sh\n")
        os.chmod(os.path.join(p.bin, "pib"), 0o755)
        assert f"comes first in your PATH: {p.bin}/pib" in p.install(PIB_INSTALL_DIR=folder, PATH=f"{p.bin}:{folder}")


def test_update(github, new):
    with Person(github) as p:
        assert "pib 0.0.1 is in" in p.install("--version", "0.0.1") and p.version() == "0.0.1"
        assert f"pib {new} is in {p.pib} (it was 0.0.1)" in p.install() and p.version() == new
        assert f"/download/v{new}/" in p.install("--version", new) and p.version() == new
        # Also while one is running, which goes on.
        busy = subprocess.Popen([p.pib, "--mode", "rpc", "--no-session"], env={**p.env, "OPENAI_API_KEY": "k"}, cwd=p.home, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        p.install("--version", "v0.0.1")
        busy.stdin.write(b'{"type":"get_state"}\n')
        busy.stdin.flush()
        assert b"get_state" in busy.stdout.readline()
        busy.communicate(timeout=20)
        assert p.version() == "0.0.1" and p.files()[0] == ".local/bin/pib"
        assert "could not download" in p.install("--version", "9.9.9", code=1)
        assert "is not a version" in p.install("--version", "../x", code=1)
        assert "unknown option" in p.install("--force", code=1)
        assert p.version() == "0.0.1"


def test_bad_download(github, new):
    name = f"pib-{this_system()}.tar.gz"
    files = github.versions[new]
    good = dict(files)
    with Person(github) as p:
        p.install("--version", "0.0.1")
        for change in ({name: good[name][:-100]}, {name: good[name] + b"x"}, {"SHA256SUMS": re.sub(rb"(?m)^.{4}", b"0000", good["SHA256SUMS"])}):
            files.update(good | change)
            assert "the SHA-256 of" in p.install(code=1) and p.version() == "0.0.1"
        files.update(good | {"SHA256SUMS": b"<html>\n"})
        assert "does not have" in p.install(code=1)
        files.update(good)
        assert p.version() == "0.0.1" and p.files() == [".local/bin/pib"]


def test_cut_script(github, new):
    """`curl | sh` runs what arrived, so what arrived must do nothing until it is whole."""
    with open(INSTALL, "rb") as f:
        text = f.read()
    with Person(github) as p:
        before = len(github.asked)
        for at in [*range(0, len(text), 97), len(text) - len('main "$@"\n')]:
            got = subprocess.run([os.path.join(p.bin, "sh")], input=text[:at], env=p.env, cwd=p.home, capture_output=True, timeout=30)
            assert not got.stdout, (at, got)
        assert len(github.asked) == before and p.files() == [] and os.listdir(p.tmp) == []


def test_other_systems(github, new):
    def uname(system, machine):
        return {"uname": f'case "$1" in -m) echo {machine};; *) echo {system};; esac'}

    asked = len(github.asked)
    for system, machine in [("FreeBSD", "amd64"), ("Linux", "riscv64"), ("Linux", "armv7l"), ("MINGW64_NT-10.0", "x86_64")]:
        with Person(github, fakes=uname(system, machine)) as p:
            assert f"no build for {system} on {machine}" in p.install(code=1) and p.files() == []
    with Person(github, fakes={**uname("Darwin", "arm64"), "sw_vers": "echo 14.7.1"}) as p:
        assert "needs macOS 15 or newer, and this is 14.7.1" in p.install(code=1)
    for libc, said in [("echo glibc 2.31", "has glibc 2.31"), ("exit 1", "has another C library")]:
        with Person(github, fakes={**uname("Linux", "x86_64"), "getconf": libc}) as p:
            assert "needs glibc 2.34" in (out := p.install(code=1)) and said in out, out
    assert len(github.asked) == asked
    # Under Rosetta the computer is still Apple silicon.
    with Person(github, fakes={**uname("Darwin", "x86_64"), "sw_vers": "echo 26.1", "sysctl": "echo 1"}) as p:
        assert "pib-macos-arm64.tar.gz" in p.install("--version", "0.0.1")
    with Person(github, fakes={**uname("Darwin", "x86_64"), "sw_vers": "echo 15.0", "sysctl": "exit 1"}) as p:
        assert "pib-macos-x86_64.tar.gz" in p.install("--version", "0.0.1")


def test_missing_programs(github, new):
    if shutil.which("wget"):
        with Person(github, without=["curl"]) as p:
            p.install()
            assert p.version() == new
            assert "could not download" in p.install("--version", "9.9.9", code=1)
    with Person(github, without=["curl", "wget"]) as p:
        assert "needs curl or wget" in p.install(code=1)
    with Person(github, without=["sha256sum", "shasum"]) as p:
        assert "needs sha256sum or shasum" in p.install(code=1)
    with Person(github, without=["tar"]) as p:
        assert "needs tar" in p.install(code=1) and p.files() == []


IN_CONTAINER = r"""
set -e
. /etc/os-release; echo "== $PRETTY_NAME, $(uname -m)"
quiet() { "$@" >/tmp/log 2>&1 || { cat /tmp/log; exit 1; }; }
if command -v apk >/dev/null; then
  if sh /install.sh; then exit 1; else exit 0; fi
elif command -v apt-get >/dev/null; then
  quiet apt-get update; quiet apt-get install -y --no-install-recommends wget
elif command -v dnf >/dev/null; then
  command -v tar >/dev/null && command -v gzip >/dev/null || quiet dnf install -y tar gzip
elif command -v pacman >/dev/null; then :
fi
export HOME=/root SHELL=/bin/bash
sh /install.sh >/tmp/out 2>&1 && ok=1 || ok=0
cat /tmp/out
if [ $ok = 0 ]; then
  # What it says is missing, installed with the command that it gives.
  grep -q "needs libcurl" /tmp/out
  command=$(tail -n 1 /tmp/out)
  quiet sh -c "$(echo "$command" | sed 's/install/install -y/')"
  sh /install.sh
fi
[ -z "$(ls /tmp | grep -v '^log$\|^out$')" ]
[ "$(ls -A /root/.local/bin)" = pib ]
mkdir /root/.pib; echo "$MODELS" >/root/.pib/models.json
mkdir /project; cd /project
said=$(CURL_CA_BUNDLE=/cert.pem /root/.local/bin/pib -p hello </dev/null 2>/tmp/errors) || { cat /tmp/errors; exit 1; }
[ "$said" = "It works." ] && [ ! -s /tmp/errors ] || { echo "it said: $said"; cat /tmp/errors; exit 1; }
[ "$(/root/.local/bin/pib --version 2>&1)" = "$WANTED" ]
echo "== it works"
"""


def in_container(github, image, new, processor):
    platform_flag = ["--platform", f"linux/{processor}"] if processor else []
    p = subprocess.run(
        ["docker", "run", "--rm", *platform_flag, "--add-host", "host.docker.internal:host-gateway"]
        + ["-v", f"{INSTALL}:/install.sh:ro", "-v", f"{github.certificate}:/cert.pem:ro"]
        + ["-e", f"PIB_RELEASES=http://host.docker.internal:{github.port}/releases", "-e", f"MODELS={github.models('host.docker.internal')}", "-e", f"WANTED={new}"]
        + [image, "sh", "-c", IN_CONTAINER],
        capture_output=True, text=True, timeout=900)
    text = p.stdout + ("" if p.returncode == 0 else p.stderr)
    print("  " + text.strip().replace("\n", "\n  "))
    assert p.returncode == 0, f"{image}: exit {p.returncode}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dist", help="folder with the archives and SHA256SUMS")
    parser.add_argument("--images", nargs="*", default=[])
    parser.add_argument("--platform", help="amd64 or arm64, for the containers")
    parser.add_argument("--only-images", action="store_true")
    o = parser.parse_args()
    new, work = version(), tempfile.mkdtemp(prefix="pib-release-test-")
    failed = []
    try:
        dist = o.dist
        if not dist:
            dist = os.path.join(work, "dist")
            subprocess.run([os.path.join(ROOT, "tools/release.sh"), "pack", this_system(), os.path.join(ROOT, "bin/pib"), dist], check=True)
        files = {}
        for name in sorted(os.listdir(dist)):
            with open(os.path.join(dist, name), "rb") as f:
                files[name] = f.read()
        files.setdefault("SHA256SUMS", sums(files))
        every = ["macos-arm64", "macos-x86_64", "linux-arm64", "linux-x86_64"]
        github = GitHub(work, {"0.0.1": fake_release("0.0.1", every), new: files})
        github.carries = bool(o.dist)
        tests = [] if o.only_images else [(n, lambda f=f: f(github, new)) for n, f in globals().items() if n.startswith("test_")]
        tests += [(image, lambda image=image: in_container(github, image, new, o.platform)) for image in o.images]
        for name, run in tests:
            try:
                run()
                print("ok  ", name, flush=True)
            except Exception as e:
                failed.append(name)
                traceback.print_exc(limit=-2, file=sys.stdout)
                print("FAIL", name, flush=True)
    finally:
        shutil.rmtree(work)
    print(f"{len(failed)} failed" if failed else "all passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
