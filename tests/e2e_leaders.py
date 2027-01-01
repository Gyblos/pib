"""Tests of several leaders in one terminal. Run by tests/e2e.py."""
import fcntl, os, signal, struct, subprocess, termios, time

from e2e import call, pids, say, scn
from vt import Screen

LEFT = "\x1b[D"


def start(box, *args, **size):
    t = box.term(*args, **size)
    assert t.wait_for(r"/help", 10), t.screen.text()
    return t


def do(t, keys, expected, seconds=10):
    t.send(keys)
    assert t.wait_for(expected, seconds), f"{keys[:60]!r}: no {expected!r} in\n{t.screen.text()}"


def end(t):
    t.send("\x04")
    assert t.close() == 0, t.status


def test_leaders_work_at_once(box):
    """One goes on behind the screen, says that it ended, and shows what it did when it comes back."""
    t = start(box)
    assert "1 " not in t.screen.text(1), "tabs with a single leader"
    do(t, scn(call("bash", command="sleep 1.5; echo built"), say("the build passed")) + "\r", r"sleep 1\.5")
    do(t, "/leader docs\r", r"2 docs[\s\S]*It shares this folder")
    assert "sleep 1.5" not in t.screen.text(), "the screen still shows the other leader"
    do(t, scn(say("the guide is written")) + "\r", r"guide is written\s*\n")
    assert "build passed" not in t.screen.text(), "a leader wrote on the screen of another"
    assert t.wait_for(r"1 .* ✓ +│ +2 docs", 10), t.screen.text(4)
    do(t, "\x1b1", r"sleep 1\.5[\s\S]*while you were away[\s\S]*built[\s\S]*the build passed\s*\n")
    assert "✓ " not in t.screen.text(1), "seen, and still marked"
    do(t, "\x1b2", r"guide is written")
    # Each one keeps its own conversation.
    do(t, scn(say("second of docs")) + "\r", r"second of docs\s*\n")
    assert box.mock.requests()[-1]["messages"] == 3
    # What was being typed stays with its leader too.
    t.send("half a thought")
    do(t, "\x1b1", r"the build passed")
    assert "half a thought" not in t.screen.text()
    do(t, "\x1b2", r"half a thought")
    t.send("\x03")
    end(t)


def test_leaders_ask_and_fail(box):
    t = start(box)
    do(t, "/leader asks\r", r"2 asks")
    t.send(scn(call("bash", command="sleep 0.6"), say("Dollars or euros?")) + "\r")
    do(t, "/leader fails\r", r"3 fails")
    t.send(scn(call("bash", command="sleep 0.6"), {"error": 400, "message": "nope"}) + "\r")
    t.send("\x1b1")
    assert t.wait_for(r"2 asks \? 1", 10), t.screen.text(4)
    do(t, "/leaders\r", r"Leaders[\s\S]*1 asking you[\s\S]*Dollars or euros\?")
    # The list has the question too: Ctrl+D would only close it.
    do(t, "2", r"^(?![\s\S]*1 asking you)[\s\S]*Dollars or euros\?[\s\S]*▌")
    # While one is at work, pib asks before it ends.
    assert t.wait_for(r"3 fails ✓", 10), t.screen.text(4)
    end(t)


def test_leaders_screen(box):
    """The arrow opens it; it starts, opens and closes leaders at any width."""
    for cols in (44, 80, 170):
        t = start(box, cols=cols, rows=30)
        do(t, LEFT, r"Leaders[\s\S]*Nothing asked yet[\s\S]*New leader")
        do(t, "n", r"Name or folder")
        do(t, "second\r", r"2 second[\s\S]*▌")
        do(t, scn(call("bash", command="sleep 30")) + "\r", r"sleep 30")
        do(t, "/leaders\r", r"1 working")
        for line in t.screen.text().split("\n"):
            assert len(line.rstrip()) <= cols, line
        do(t, "x", r"Stop second and close it\?")
        do(t, "z", r"closes · ?|x closes")
        assert "2 second" in t.screen.text()
        t.send("x", 0.2)
        do(t, "\r", r"Leaders[\s\S]*1 [\s\S]*New leader")
        end_at = time.time() + 5
        while "second" in t.screen.text() and time.time() < end_at:
            t.pump(0.05)
        assert "second" not in t.screen.text(), t.screen.text()
        do(t, "\x1b", r"Closed second")
        do(t, "/leader\r", r"2 work +\S*work|2 work")
        assert "New leader" not in t.screen.text(), "/leader opened /leaders"
        end(t)


def test_leaders_folder(box):
    """Another folder has its own instructions, unless it isn't trusted."""
    other = os.path.join(box.root, "home", "api")
    os.makedirs(other)
    box.write("AGENTS.md", "Always speak of the api.", other)
    box.write("only-here.txt", "found it", other)
    t = start(box)
    do(t, "/leader ~/nowhere\r", r"There is no folder ~/nowhere")
    do(t, "/leader ~/api\r", r"2 api +~/api[\s\S]*not trusted yet")
    assert "shares this folder" not in t.screen.text()
    do(t, scn(call("bash", command="cat only-here.txt"), say("read")) + "\r", r"found it[\s\S]*read\s*\n")
    assert "speak of the api" not in box.mock.system(), "instructions of a folder nobody trusted"
    do(t, "/trust yes\r", r"(?i)trust")
    do(t, "/leader the server ~/api\r", r"3 the server[\s\S]*shares this folder with api")
    do(t, scn(say("hello")) + "\r", r"hello\s*\n")
    assert "speak of the api" in box.mock.system()
    end(t)


def test_leaders_approve_is_for_one_folder(box):
    """`--approve` is about the folder pib was started in, not about those of other leaders."""
    other = os.path.join(box.root, "home", "api")
    below = os.path.join(box.work, "below")
    os.makedirs(below)
    box.write("AGENTS.md", "Always speak of the start.")
    box.write("AGENTS.md", "Always speak of the api.", other)
    t = start(box, "--approve")
    do(t, scn(say("first")) + "\r", r"first\s*\n")
    assert "speak of the start" in box.mock.system()
    do(t, "/leader ~/api\r", r"2 api +~/api[\s\S]*not trusted yet")
    do(t, scn(say("second")) + "\r", r"second\s*\n")
    assert "speak of the api" not in box.mock.system(), "instructions of a folder nobody trusted"
    # One that starts there, without naming the folder, is no different.
    do(t, "/leader again\r", r"3 again[\s\S]*not trusted yet")
    do(t, scn(say("third")) + "\r", r"third\s*\n")
    assert "speak of the api" not in box.mock.system()
    # Back in the first folder it counts, wherever it is asked from. A folder in it is another one.
    do(t, f"/leader home {box.work}\r", r"4 home[\s\S]*▌")
    do(t, scn(say("fourth")) + "\r", r"fourth\s*\n")
    assert "speak of the start" in box.mock.system() and "not trusted yet" not in t.screen.text(), t.screen.text()
    do(t, "/leader inner ./below\r", r"5 inner[\s\S]*not trusted yet")
    end(t)


def test_leaders_close_and_resume(box):
    t = start(box)
    do(t, "/leader garden\r", r"2 garden")
    do(t, scn(call("bash", command="sleep 0.7"), say("roses are planted")) + "\r", r"sleep 0\.7")
    do(t, "/close\r", r"still at work")
    assert t.wait_for(r"roses are planted\s*\n", 10), t.screen.text()
    do(t, "/close\r", r"Closed garden")
    do(t, "/resume\r", r"garden")
    do(t, "garden\r", r"roses are planted")
    do(t, scn(say("still here")) + "\r", r"still here\s*\n")
    assert box.mock.requests()[-1]["messages"] == 5, box.mock.requests()[-1]
    # Closing the only one ends pib.
    t.send("/close\r")
    assert t.close() == 0, t.status


def test_leaders_same_session(box):
    """A session that a leader has open is not opened again: going on with it goes to that leader."""
    t = start(box)
    do(t, scn(say("tulips are planted")) + "\r", r"tulips are planted\s*\n")
    do(t, "/name tulips\r", r"named")
    do(t, "/leader other\r", r"2 other")
    do(t, "/resume\r", r"❯ tulips")
    do(t, "\x1b[127;5u", r"Leader 1 has it open")
    do(t, "\r", r"tulips are planted[\s\S]*named")
    do(t, "\x1b2", r"2 other")
    assert "Session reopened" not in t.screen.text()
    end(t)


def test_leaders_quit_with_work(box):
    """Leaving stops what the others do, so it is asked twice."""
    marker = f"3{os.getpid()}"
    t = start(box)
    do(t, scn(call("bash", command=f"sleep {marker}")) + "\r", rf"sleep {marker}")
    do(t, "/leader idle\r", r"2 idle")
    do(t, "/quit\r", r"1 other leader is still at work: quit again")
    assert pids(f"sleep {marker}"), "stopped at the first"
    t.send("/quit\r")
    assert t.close() == 0, t.status
    time.sleep(0.2)
    assert not pids(f"sleep {marker}"), "left behind"


def test_leaders_share_the_limit(box):
    t = start(box, "--max-cost", "1")
    do(t, scn(call("bash", command="echo one"), call("bash", command="echo two"), say("first is over")) + "\r", r"first is over\s*\n")
    do(t, "/leader second\r", r"2 second")
    do(t, scn(*[call("bash", command=f"echo step{n}") for n in range(9)], say("unreached")) + "\r", r"Spending limit reached[\s\S]*not\s+your\s+balance[\s\S]*/max-cost")
    # The limit is told first, and the command under way ends a moment later. Until then the leader can't be closed.
    assert t.wait_for(r"\d tools · \$", 10), t.screen.text()
    replies = len(box.mock.requests())
    assert replies <= 11, replies
    # What a closed leader spent still counts.
    do(t, "/close\r", r"Closed second")
    do(t, "/max-cost\r", r"\$1\.\d+ of \$1")
    t.send(scn(say("for free")) + "\r", 0.5)
    assert len(box.mock.requests()) == replies, "it went on after the limit"
    # The message is not lost: it comes back to the box.
    assert "for free" in t.screen.text(6), t.screen.text(12)
    t.send("\x03")
    end(t)


test_leaders_share_the_limit.sandbox = {"price": 0.1}


def test_leaders_with_threads(box):
    """Threads of a leader behind the screen go on, and wake it when they end."""
    child = scn(call("bash", command="sleep 1"), say("child is done"))
    t = start(box)
    do(t, scn(call("thread_spawn", task=child, name="kid"), call("thread_wait"), say("all wrapped up")) + "\r", r"kid[\s\S]*sleep 1")
    do(t, "/leader other\r", r"1 .*● 1 +│ +2 other")
    assert t.wait_for(r"1 .*✓ +│ +2 other", 10), t.screen.text(4)
    do(t, "\x1b1", r"while you were away[\s\S]*child is done[\s\S]*all wrapped up\s*\n")
    end(t)


def test_leaders_rest(box):
    """Several leaders with nothing to do draw nothing and take next to no processor time."""
    t = start(box)
    for n in range(2, 7):
        do(t, f"/leader n{n}\r", rf"{n} n{n}[\s\S]*▌")
    t.pump(0.5)

    def used():
        clock = subprocess.run(["ps", "-o", "time=", "-p", str(t.pid)], capture_output=True, text=True).stdout.strip()
        minutes, seconds = clock.split(":")[-2:]
        return int(minutes) * 60 + float(seconds.replace(",", "."))

    before, drawn = used(), len(t.raw)
    t.pump(3)
    assert used() - before < 0.06, (before, used())
    assert len(t.raw) == drawn, t.raw[drawn:]
    # A narrower terminal still says where one is, whoever is on screen.
    fcntl.ioctl(t.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 20, 40, 0, 0))
    os.kill(t.pid, signal.SIGWINCH)
    t.pump(0.3)
    t.screen = Screen(20, 40)
    for n in (1, 6, 3):
        do(t, f"\x1b{n}", rf"\n[^\n]*\b{n} [^\n]*\s*$")
    end(t)
