"""A session is for one pib at a time. Run by tests/e2e.py."""
import glob, json, os, signal, subprocess, sys, time

from e2e import PI, PIB, alive, call, say, scn
from e2e_leaders import do, end, start
from e2e_projects import folder, keep, talk
from e2e_tui import CTRL_D, DOWN, ENTER, ESC, KEY, Ui, desk, last_messages

BUSY = "is open in another pib"


class Rpc:
    """A pib that stays, as the one of another terminal or of a program does."""

    def __init__(self, box, *args):
        self.p = subprocess.Popen(
            [PIB, "--mode", "rpc", *args], cwd=box.work, env=box.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
        )
        box.terms.append(self)
        self.pid, self.status = self.p.pid, None

    def until(self, kind, command=None):
        while True:
            line = self.p.stdout.readline()
            assert line, f"rpc closed: {self.p.stderr.read()}"
            m = json.loads(line)
            if m.get("type") == kind and command in (None, m.get("command")):
                return m

    def ask(self, kind, **fields):
        self.p.stdin.write(json.dumps({"id": kind, "type": kind, **fields}) + "\n")
        self.p.stdin.flush()
        return self.until("response", kind)

    def say(self, text):
        self.ask("prompt", message=text)
        self.until("agent_settled")

    def file(self):
        return self.ask("get_state")["data"]["sessionFile"]

    def close(self, timeout=10):
        if self.status is None:
            self.p.stdin.close()
            self.status = self.p.wait(timeout or 10)
        return self.status


def files(box):
    return sorted(glob.glob(box.agent + "/sessions/**/*", recursive=True))


def refused(box, *args):
    """What pib says when it can't have the session."""
    said = box.pib(*args, scn(say("lost")), check=1).stderr
    assert BUSY in said and "--fork" in said, said
    return said


def test_session_one_at_a_time(box):
    first = Rpc(box)
    first.say("plant beans " + scn(say("planted")))
    file = first.file()
    before = files(box)
    asked = len(box.mock.requests())
    for args in (["-p", "-c"], ["--mode", "json", "-c"], ["-p", "--session", file], ["-p", "--threads", "-c"]):
        refused(box, *args)
    other = subprocess.run([PIB, "--mode", "rpc", "-c"], cwd=box.work, env=box.env, input="", capture_output=True, text=True, timeout=30)
    assert other.returncode == 1 and BUSY in other.stderr, other
    assert len(box.mock.requests()) == asked and files(box) == before, files(box)
    # A copy, another session and a web page are all fine.
    box.pib("-p", "--fork", file, "and corn? " + scn(say("in the copy")))
    assert "plant beans" in last_messages(box)[0]
    box.pib("-p", scn(say("apart")))
    box.pib("--export", file, "page.html")
    first.say("water them")
    assert first.close() == 0
    box.pib("-p", "--session", file, "what did I say?")
    assert [t[:11] for t in last_messages(box)[::2]] == ["plant beans", "water them", "what did I "], last_messages(box)


def test_session_moving_about(box):
    """Each way to another session has the new one and lets go of the one it leaves."""
    a, b = Rpc(box), Rpc(box)
    a.say("one " + scn(say("1")))
    b.say("two " + scn(say("2")))
    one, two = a.file(), b.file()
    no = b.ask("switch_session", sessionPath=one)
    assert no["success"] is False and BUSY in no["error"], no
    assert b.file() == two
    b.say("still here")
    assert "two" in last_messages(box)[0]
    # The same one again, and reading everything again, keep it.
    for again in (lambda: a.ask("reload"), lambda: a.ask("switch_session", sessionPath=one)):
        assert again()["success"] and a.file() == one
        refused(box, "-p", "--session", one)
    a.say("more")
    assert len(last_messages(box)) == 3, last_messages(box)
    for leave in (lambda: a.ask("clone"), lambda: a.ask("fork", entryId=a.ask("get_fork_messages")["data"]["messages"][1]["entryId"]), lambda: a.ask("new_session")):
        left = a.file()
        refused(box, "-p", "--session", left)
        assert leave()["success"] and a.file() != left
        box.pib("-p", "--session", left, "free again")
    # A new session has its lock from the first reply on.
    a.say("fresh")
    refused(box, "-p", "--session", a.file())
    assert b.ask("switch_session", sessionPath=one)["success"]
    box.pib("-p", "--session", two, "free too")
    refused(box, "-p", "--session", one)
    assert a.close() == 0 and b.close() == 0


def test_session_after_a_kill(box):
    """Neither a pib that was killed nor a command that it left keeps the session."""
    first = Rpc(box)
    first.say(scn(call("bash", command="nohup sleep 30 >/dev/null 2>&1 & echo $! >pid"), say("left it running")))
    pid = int(box.read("pid"))
    try:
        before = files(box)
        os.kill(first.pid, signal.SIGKILL)
        first.status = first.p.wait(10)
        assert alive(pid), "the command was to go on"
        box.pib("-p", "-c", "and now?")
        assert len(last_messages(box)) > 2 and files(box) == before, files(box)
    finally:
        os.kill(pid, signal.SIGKILL)


def test_session_same_new_file(box):
    """Two that start with the same file, when it is not there yet, don't both write in it."""
    file = os.path.join(box.work, "nightly.jsonl")
    a, b = Rpc(box, "--session", file), Rpc(box, "--session", file)
    # Once it answers, it has looked for the file.
    b.ask("get_state")
    a.say("one")
    b.say("two")
    own = b.file()
    assert a.file() == file and own != file, own
    assert a.close() == 0 and b.close() == 0
    for path, text in ((file, "one"), (own, "two")):
        box.pib("-p", "--session", path, "what did I say?")
        assert last_messages(box)[::2] == [text, "what did I say?"], last_messages(box)


def test_session_file_gone(box):
    """A session whose file is deleted is written whole again, so that it still opens."""
    first = Rpc(box)
    first.say("plant beans")
    file = first.file()
    os.remove(file)
    first.say("water them")
    refused(box, "-p", "-c")
    assert first.close() == 0
    with open(file) as f:
        assert json.loads(f.readline())["type"] == "session"
    box.pib("-p", "-c", "what did I say?")
    assert last_messages(box)[::2] == ["plant beans", "water them", "what did I say?"], last_messages(box)


def test_session_unreadable(box):
    """One bad file does not keep the user from the others."""
    box.pib("-p", "plant beans")
    good = [f for f in files(box) if f.endswith(".jsonl")][0]
    bad = box.write("2099-01-01T00-00-00-000Z_bad.jsonl", '{"type":"message","id":"a"}\n', os.path.dirname(good))
    os.utime(bad, (time.time() + 60,) * 2)
    said = box.pib("-p", "-c", "and now?").stderr
    assert bad in said and "skipped" in said, said
    assert last_messages(box)[0] == "plant beans"


def test_session_busy_question(box):
    first = Rpc(box)
    first.say("plant beans")
    file = first.file()

    def asked(answer, *args):
        t = box.term("--no-threads", *args)
        assert t.wait_for(rf"{BUSY}[\s\S]*1  Work on a copy[\s\S]*2  Start a new[\s\S]*3  Leave[\s\S]*Choose 1-3:", 10), t.screen.text()
        t.send(answer + "\r")
        return t

    assert asked("3", "-c").close() == 0
    for answer, args, seen in (("1", ["-c"], ["plant beans", "hello"]), ("2", ["--session", file], ["hello"])):
        t = asked(answer, *args)
        assert t.wait_for(r"mock\w*/\S+ ", 10), t.screen.text()
        if answer == "1":
            assert t.wait_for(r"plant beans", 10), t.screen.text()
        t.send("hello\r")
        assert t.wait_for(r"noted:\s*hello", 10), t.screen.text()
        assert last_messages(box)[::2] == seen, last_messages(box)
        t.send(CTRL_D)
        assert t.close() == 0
    # With the list the user chooses anyway.
    time.sleep(0.01)
    first.say("water them")
    t = box.term("--no-threads", "--resume")
    assert t.wait_for(r"Sessions of this folder[\s\S]*plant beans", 10) and BUSY not in t.screen.text(), t.screen.text()
    with open(file) as f:
        assert "hello" not in f.read()
    assert first.close() == 0


def test_session_busy_in_the_list(box):
    desk(box)
    first = Rpc(box)
    first.say("plant beans")
    file = first.file()
    ui = Ui(box)
    ui.ask("mine")
    ui.do("/resume\r", r"Sessions of this folder[\s\S]*plant beans")
    ui.do("beans", r"❯ .*plant beans")
    ui.do(KEY["app.session.delete"], r"Delete")
    ui.do(ENTER, rf"{BUSY}, so it can't be deleted")
    assert os.path.exists(file)
    ui.do(KEY["app.session.rename"], r"The new name")
    ui.do("Garden" + ENTER)
    ui.see(rf"{BUSY}: rename it there")
    ui.do(ESC, r"▌ Ask for anything")
    ui.do("/resume\r", r"Sessions of this folder")
    ui.do("beans", r"❯ .*plant beans")
    ui.do(ENTER, r"This session is open in another pib[\s\S]*❯ Work on a copy of it")
    ui.do(DOWN + ENTER)
    ui.do(f"/import {file}" + ENTER, BUSY)
    ui.ask("still here")
    assert last_messages(box)[0] == "mine"
    ui.do("/resume\r", r"Sessions of this folder")
    ui.do("beans", r"❯ .*plant beans")
    ui.do(ENTER, r"❯ Work on a copy of it")
    ui.do(ENTER, r"this is a copy of it[\s\S]*Session reopened")
    ui.ask("in the copy")
    assert last_messages(box)[0] == "plant beans"
    first.say("water them")
    assert last_messages(box)[::2] == ["plant beans", "water them"]
    assert first.close() == 0
    # Free now.
    ui.do("/resume\r", r"Sessions of this folder")
    ui.do("water", r"❯ ")
    ui.do(KEY["app.session.rename"], r"The new name")
    ui.do("Garden" + ENTER, r"Garden")
    with open(file) as f:
        assert json.loads(f.readlines()[-1])["name"] == "Garden"
    ui.do(ESC)
    ui.leave()


ENGINE = r'''#!%s
"""As much of pi as the hub asks for: it makes its file with the first reply."""
import json, sys
file = sys.argv[sys.argv.index("--session") + 1] if "--session" in sys.argv else %r
def out(**m):
    print(json.dumps(m), flush=True)
for line in sys.stdin:
    m = json.loads(line)
    data = {"sessionFile": file, "sessionId": "s", "isStreaming": False} if m["type"] == "get_state" else {}
    out(type="response", id=m.get("id"), command=m["type"], success=True, data=data)
    if m["type"] == "prompt":
        with open(file, "a") as f:
            f.write(json.dumps({"type": "session", "version": 3, "id": "s", "cwd": "/"}) + "\n")
        out(type="agent_start")
        out(type="agent_end", messages=[])
        out(type="agent_settled", aborted=False)
'''


def test_session_of_another_engine(box):
    """pi knows nothing of the lock, so the hub that runs it has it."""
    file = os.path.join(box.work, "pi.jsonl")
    engine = box.write("engine", ENGINE % (sys.executable, file), box.root)
    os.chmod(engine, 0o755)
    ui = box.term("--engine", engine)
    assert ui.wait_for(r"/help", 10), ui.screen.text()
    ui.pump(0.5)
    ui.send("hello\r")
    until = time.time() + 10
    while time.time() < until and not os.path.exists(file):
        ui.pump(0.1)
    ui.pump(0.3)
    refused(box, "-p", "--session", file)
    refused(box, "-p", "--engine", engine, "--session", file)
    os.kill(ui.pid, signal.SIGKILL)
    ui.close()
    box.pib("-p", "--session", file, "hello")


def test_session_busy_in_a_project(box):
    """A project opens on a new chat when its latest one is open in another pib."""
    place = folder(box, "shop")
    file = talk(box, place, "plant beans")
    keep(box, {"name": "Shop", "folder": place, "trusted": True})
    first = Rpc(box, "--session", file)
    t = start(box)
    t.send("/project shop\r")
    if t.wait_for(r"Do you trust", 2):
        t.send("\r")
    assert t.wait_for(r"latest chat of Shop is open in another pib", 10), t.screen.text()
    do(t, "hello\r", r"noted:\s*hello")
    assert last_messages(box)[0] == "hello"
    with open(file) as f:
        assert "hello" not in f.read()
    assert first.close() == 0
    end(t)


def test_pi_engine_session_lock(box):
    """The same with a real pi: from its first reply, and when it goes on with a session."""
    for args in ([], ["-c"]):
        t = start(box, "--engine", PI, *args)
        t.send("plant beans\r")
        assert t.wait_for(r"noted:\s*plant beans", 20), t.screen.text()
        t.pump(0.5)
        refused(box, "-p", "-c")
        refused(box, "-p", "--engine", PI, "-c")
        end(t)
    box.pib("-p", "-c", "free again")
    assert last_messages(box)[::2] == ["plant beans", "plant beans", "free again"], last_messages(box)
