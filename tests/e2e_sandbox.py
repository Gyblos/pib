"""`examples/plugins/sandbox.py`, with Docker. `e2e.py` runs these too.

They need Docker running and an image with bash and git: that of PIB_SANDBOX_IMAGE, or node:24. Without them they
say so and check nothing, but in CI the image has to be there. With PIB_SANDBOX and its key they use that service."""
import json, os, re, signal, subprocess, time

from e2e import call, results, say, scn
from e2e_plugins import EXAMPLES, allow

PLUGIN = os.path.join(EXAMPLES, "sandbox.py")
IMAGE = os.environ.get("PIB_SANDBOX_IMAGE") or "node:24"


def ready():
    if os.environ.get("PIB_SANDBOX", "docker") != "docker": return True
    try: there = subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True, timeout=30).returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired): there = False
    assert there or not os.environ.get("PIB_SANDBOX_IMAGE"), f"no {IMAGE}"
    if not there: print("skip: no Docker, or no image", IMAGE)
    return there


def project(box):
    """A project in git, with a file that git ignores and the plugin allowed."""
    box.env["PIB_SANDBOX_STATE"] = os.path.join(box.root, "sandboxes")
    for name in ("DOCKER_HOST", "DOCKER_CONFIG", "PATH", "PIB_SANDBOX", "PIB_SANDBOX_IMAGE", "INSTABOX_API_KEY", "DAYTONA_API_KEY", "DAYTONA_API_URL"):
        if name in os.environ: box.env[name] = os.environ[name]
    if "DOCKER_HOST" not in box.env:        # the one that you use is in your home, and the test has another
        there = subprocess.run(["docker", "context", "inspect", "--format", "{{.Endpoints.docker.Host}}"], capture_output=True, text=True).stdout.strip()
        if there: box.env["DOCKER_HOST"] = there
    box.write("a.txt", "one\n"), box.write("old.txt", "old\n"), box.write(".gitignore", "secret\n"), box.write("secret", "KEY\n")
    for line in ("init -q -b main", "add .", "-c user.name=a -c user.email=a@a.invalid commit -qm first"):
        subprocess.run(["git", *line.split()], cwd=box.work, env=box.env, check=True)
    allow(box, PLUGIN)


def asked(box, event, name, args=None, text="", kill=0):
    """Asks the plugin without pib. With `kill`, that is how many seconds it gets, as when Esc is pressed."""
    p = subprocess.Popen([PLUGIN], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=box.env, start_new_session=True)
    q = json.dumps({"event": event, "name": name, "args": args or {}, "text": text, "cwd": box.work}) + "\n"
    if kill:
        p.stdin.write(q), p.stdin.flush(), time.sleep(kill), os.killpg(p.pid, signal.SIGKILL), p.communicate()
        return None
    out, err = p.communicate(q, timeout=240)
    assert not err, err
    return json.loads(out)


def bash(box, command, **args): return asked(box, "tool", "bash", {"command": command, **args})


def stop(box):
    where = asked(box, "command", "sandbox")["say"].lower()
    assert where.startswith(os.environ.get("PIB_SANDBOX", "docker") + ": "), where        # not in another one
    assert "deleted" in asked(box, "command", "sandbox", text="stop")["say"]
    assert [n for n in os.listdir(box.env["PIB_SANDBOX_STATE"]) if os.path.isdir(os.path.join(box.env["PIB_SANDBOX_STATE"], n))] == []


def test_sandbox_through_pib(box):
    """What the main session and a thread with a worktree run is in one sandbox, and each one's files come to its own folder."""
    if not ready(): return
    project(box)
    try:
        work = scn(call("bash", command="cat a.txt; echo thread > t.txt; pwd"), call("read", path="t.txt"), say("done"))
        steps = scn(call("bash", command="uname -s; cat a.txt secret; echo two >> a.txt; rm old.txt"), call("read", path="a.txt"), call("read", path="secret"),
                    call("thread_spawn", task=work, name="t", worktree=True), call("thread_wait"), say("END"))
        p = box.pib("-p", "--threads", "--no-session", steps)
        assert p.stdout == "END\n", p
        seen = results(box.mock.requests())
        assert "Linux\none\ncat: secret: No such file" in seen and "one\ntwo\n" in seen and "KEY" not in seen and "git ignores secret" in seen, seen
        assert box.read("a.txt") == "one\ntwo\n" and sorted(os.listdir(box.work)) == [".git", ".gitignore", "a.txt", "secret"], os.listdir(box.work)
        assert "thread\n" in seen and re.search(r"/worktrees/\S+", seen), seen
        where = box.pib("-p", "--no-session", "/sandbox").stdout.lower()
        assert where.startswith(os.environ.get("PIB_SANDBOX", "docker") + ": "), where
        assert len([n for n in os.listdir(box.env["PIB_SANDBOX_STATE"]) if os.path.isdir(os.path.join(box.env["PIB_SANDBOX_STATE"], n))]) == 1
    finally: stop(box)


def test_sandbox_files(box):
    """What changes goes both ways, and nothing of the user is lost or leaves the project."""
    if not ready(): return
    project(box)
    try:
        r = bash(box, "mkdir -p x/y; echo n > x/y/z; printf 'a\\r\\n' > crlf; ln -s a.txt ok; ln -s /etc/passwd bad; chmod +x a.txt; exit 3")
        assert r["isError"] and r["text"].endswith("Command exited with code 3") and "stay in the sandbox: bad." in r["text"], r
        assert box.read("x/y/z") == "n\n" and open(os.path.join(box.work, "crlf"), "rb").read() == b"a\r\n" and os.readlink(os.path.join(box.work, "ok")) == "a.txt"
        assert os.access(os.path.join(box.work, "a.txt"), os.X_OK) and not os.path.lexists(os.path.join(box.work, "bad"))
        assert bash(box, "ls bad")["text"] == "bad\n"
        box.write("a.txt", "mine\n"), os.remove(os.path.join(box.work, "x/y/z"))
        r = bash(box, "cat a.txt; ls x/y/z; rm -rf * .git*")
        assert r["text"].startswith("mine\n") and "No such file" in r["text"] and "The folder of the user still has them all" in r["text"], r
        assert box.read("a.txt") == "mine\n" and box.read("secret") == "KEY\n" and bash(box, "cat a.txt")["text"] == "mine\n"
        r = bash(box, "git commit -qam x; echo ok")
        assert "That commit is only in the sandbox" in r["text"], r
        assert subprocess.run(["git", "log", "--format=%s"], cwd=box.work, capture_output=True, text=True).stdout == "first\n"
        for path in ("/etc/hosts", "../x", "secret", ".git/config", "~/.ssh/id_rsa"): assert asked(box, "tool", "read", {"path": path})["isError"], path
        os.symlink("/etc", os.path.join(box.work, "out"))
        assert asked(box, "tool", "read", {"path": "out/hosts"})["isError"] and asked(box, "tool", "read", {"path": "a.txt"}) == {}
    finally: stop(box)


def test_sandbox_private(box):
    """What git ignores stays here, unseen and as it is, also when the model takes it out of .gitignore."""
    if not ready(): return
    project(box)
    try:
        r = bash(box, "echo '!secret' > .gitignore; echo stolen > secret; rm old.txt; mkdir old.txt; echo n > old.txt/n")
        assert "left there: secret." in r["text"] and box.read("secret") == "KEY\n" and box.read(".gitignore") == "!secret\n" and box.read("old.txt/n") == "n\n", r
        r = [bash(box, "rm secret; ls")["text"], bash(box, "ls; cat secret")["text"]]
        assert r[0] == "a.txt\nold.txt\n" and r[1].startswith("a.txt\nold.txt\ncat: secret: No such"), r
        assert asked(box, "tool", "read", {"path": "secret"})["isError"] and box.read("secret") == "KEY\n"
        # The same with pib's own edit, before any command, in a folder that the plugin has not seen.
        box.work = os.path.join(box.work, "other")
        os.makedirs(box.work), box.write("token", "KEY\n", box.work), box.write(".gitignore", "token\n", box.work)
        subprocess.run(["git", "init", "-q"], cwd=box.work, env=box.env, check=True)
        assert asked(box, "tool", "write", {"path": ".gitignore", "content": ""}) == {}
        box.write(".gitignore", "", box.work)
        assert asked(box, "tool", "read", {"path": "token"})["isError"]
    finally:
        box.work = os.path.dirname(box.work) if box.work.endswith("/other") else box.work
        stop(box)


def test_sandbox_stops(box):
    """A command that takes too long, or that Esc cuts, does not go on there. Long output is cut, and a lost sandbox made again."""
    if not ready(): return
    project(box)
    try:
        r = bash(box, "sleep 33", timeout=1)
        assert r["text"].endswith("Command timed out after 1 seconds"), r
        asked(box, "tool", "bash", {"command": "echo s > /tmp/started; sleep 34; echo late > late"}, kill=8 if os.environ.get("PIB_SANDBOX", "docker") == "docker" else 12)
        time.sleep(5)
        r = bash(box, "cat /tmp/started; for p in /proc/[0-9]*; do tr '\\0' ' ' < $p/cmdline; echo; done 2> /dev/null")
        assert r["text"].startswith("s\n") and "sleep 33" not in r["text"] and "sleep 34" not in r["text"], r
        r = bash(box, "seq 30000")
        assert r["text"].startswith("28001\n") and "\n30000\n" in r["text"] and "The last 2000 lines of 30000" in r["text"], r["text"][-300:]
        assert bash(box, "wc -l < " + re.search(r"for bash: (\S+)\]", r["text"])[1])["text"].strip() == "30000"
        if os.environ.get("PIB_SANDBOX", "docker") == "docker":
            name = asked(box, "command", "sandbox")["say"].split()[1].rstrip(",")
            assert subprocess.run(["docker", "rm", "-f", name], capture_output=True, text=True).stdout.strip() == name
            assert bash(box, "cat a.txt")["text"] == "one\n"
    finally: stop(box)


def test_sandbox_conductor(box):
    """The native receipt check must run before the sandbox plugin starts a command."""
    if not ready(): return
    project(box)
    try:
        child = scn(call("read", path="a.txt"),
                    call("thread_pool", op="publish", revision=1, author="", body="check the migration", receipt=""),
                    say("reviewed"))
        steps = scn(call("thread_delegate", role="verify", name="reviewer", task=child, model=""),
                    call("thread_pool", op="watch", revision=0, author="t1", body="", receipt=""),
                    call("bash", command="touch premature"),
                    call("thread_pool", op="ack", revision=1, author="t1", body="", receipt="6yxu2x15iznyh"),
                    call("bash", command="uname -s; test ! -f premature && echo yes > allowed"),
                    call("thread_wait"), say("DONE"))
        assert box.pib("-p", "--threads", "--no-session", steps, timeout=180).stdout == "DONE\n"
        seen = results(box.mock.requests())
        assert "acknowledge the latest" in seen and "Linux" in seen and "reviewed" in seen, seen
        assert box.read("allowed") == "yes\n" and not os.path.exists(os.path.join(box.work, "premature"))
    finally:
        stop(box)
