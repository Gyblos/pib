"""What pib keeps out of the way until it is needed: tools, waiting and drawing. `e2e.py` runs these too."""
import ctypes, fcntl, json, os, re, signal, struct, subprocess, sys, termios, time

from e2e import PI, PIB, call, descendants, results, say, scn, settings
from e2e_swarm import sessions_of
from e2e_swarm import agent, until
from vt import Term

WORDS = ["thread_swarm", "thread_grind", "thread_delusional", "thread_pick"]


def words(request):
    return [t for t in request["tools"] if t in WORDS]


def tools_come_with_the_word(box, *engine):
    jobs = [agent("a.", "a"), agent("b.", "b")]
    # The last request of each run: the agents have none of these tools.
    main = lambda *args: (box.pib("-p", "--threads", *engine, *args), [q for q in box.mock.requests() if "one of several agents" not in str(q.get("lastUser"))])[1]
    first = main("write `swarm it` and thread_grind on a card " + scn(say("one")))[-1]
    assert words(first) == [] and "thread_spawn" in first["tools"], first["tools"]
    prompt = box.mock.system(0) if not engine else ""
    # In the middle of the conversation, and in the second message of a run.
    asked = [q for q in main("-c", "something else first " + scn(say("two")), "swarm it 2 " + scn(call("thread_swarm", agents=jobs), say("three")))]
    assert "a." in results(asked) and "b." in results(asked), results(asked)
    # pi hears of a message as soon as it is queued.
    assert [words(q) for q in asked[2 if engine else 1:]] == ([[]] if not engine else []) + [["thread_swarm"], ["thread_swarm"]], [words(q) for q in asked]
    if not engine:
        assert box.mock.system(-1) == prompt, "the instructions changed with the tools"
    # They stay, whoever goes on with it, so that the cache of the conversation does too.
    assert words(main("-c", "and now? " + scn(say("four")))[-1]) == ["thread_swarm"]
    # And another conversation starts without them.
    assert words(main("hello again " + scn(say("five")))[-1]) == []


def test_light_words(box):
    tools_come_with_the_word(box)


def test_light_words_in_message_threads(box):
    """With Anthropic's message threads: once the tools change, all of it is sent again, and it goes on from there."""
    ask = lambda *args: box.pib("-p", "--threads", "--model", "mockthr/mock-model", *args)
    ask(scn(call("bash", command="echo hi"), say("one")), "swarm it 2 " + scn(call("thread_swarm", agents=[agent("a.", "a"), agent("b.", "b")]), say("two")))
    main = [q for q in box.mock.requests() if "one of several agents" not in str(q.get("lastUser"))]
    assert [words(q) for q in main] == [[], [], ["thread_swarm"], ["thread_swarm"]], [words(q) for q in main]
    assert [q["sent"] == q["messages"] for q in main] == [True, False, True, False], [(q["sent"], q["messages"], q["thread"]) for q in main]


def test_light_words_survive_a_summary(box):
    """The tools stay when the message with the word has been summed up, now and when the session is opened again."""
    note = "\n\n<pib-swarm>\nCall thread_delusional once, and then thread_pick.\n</pib-swarm>"

    def talk(*lines, args=()):
        p = subprocess.Popen([PIB, "--mode", "rpc", *args], cwd=box.work, env={**box.env, "PIB_HUB": "1"}, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        for command, ends in lines:
            p.stdin.write(json.dumps(command) + "\n")
            p.stdin.flush()
            while ends not in (line := p.stdout.readline()):
                assert line, f"it ended before {ends}"
        p.stdin.close()
        assert p.wait(10) == 0
        return words(box.mock.requests()[-1])

    prompt = lambda text: ({"type": "prompt", "message": text}, '"agent_end"')
    long = "word " * 3000
    settings = {"compaction": {"keepRecentTokens": 100}}
    box.write("settings.json", {"defaultProvider": "mock", "defaultModel": "mock-model", **settings}, box.agent)
    assert talk(prompt("hello")) == []
    assert talk(prompt("delusional: fly " + long + note), prompt("so? " + long), ({"type": "compact", "id": "c"}, '"id":"c"'), prompt("go on")) == WORDS[2:]
    last = box.mock.body(-1)["messages"]
    assert "delusional: fly" not in json.dumps(last), "nothing was summed up"
    assert talk(prompt("and then?"), args=["--continue"]) == WORDS[2:]


def test_light_words_of_each_leader(box):
    """A leader has the tools of the words that were said to it, and not those of another one."""
    t = box.term()
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send("swarm it 2 " + scn(call("thread_swarm", agents=[agent("a.", "a"), agent("b.", "b")]), say("first over")) + "\r")
    assert t.wait_for(r"first over", 20), t.screen.text()
    t.send("/leader other\r")
    assert t.wait_for(r"2 other", 10), t.screen.text()
    t.send("hello there\r")
    until("the second leader", lambda: t.pump(0.05) and False or [q for q in box.mock.requests() if q.get("lastUser") == "hello there"])
    [other] = [q for q in box.mock.requests() if q.get("lastUser") == "hello there"]
    assert other["messages"] <= 2 and words(other) == [], (other["messages"], other["tools"])


def test_pi_engine_words(box):
    tools_come_with_the_word(box, "--engine", PI)


# --------------------------------------------------------------------------------------------
# Nothing at work: pib sleeps until something comes

LIB = ctypes.CDLL("/usr/lib/libSystem.B.dylib") if sys.platform == "darwin" else None


def wakeups(pid):
    """How often the processor has been given back to a process that waited. One that has ended is no sign of rest."""
    if LIB:
        info = (ctypes.c_uint64 * 64)()
        return info[5] if LIB.proc_pid_rusage(pid, 0, info) == 0 else 1000
    if not os.path.exists(f"/proc/{pid}/status"):
        return 1000
    with open(f"/proc/{pid}/status") as f:
        return int(re.search(r"\nvoluntary_ctxt_switches:\s+(\d+)", f.read())[1])


def rouses(pids, pump, seconds):
    before = sum(map(wakeups, pids))
    pump(seconds)
    return sum(map(wakeups, pids)) - before


def asleep(t, timeout=8):
    """Waits until pib and its sessions sleep: before this they looked around ten times a second or more."""
    end = time.time() + timeout
    while time.time() < end:
        count = rouses([t.pid, *descendants(t.pid)], t.pump, 1)
        if count <= 1:
            return
    raise AssertionError(f"it does not sleep: {count} times in a second\n{t.screen.text(12)}")


def soon(t, pattern, last=None):
    """What wakes it up shows at once, not at some later look."""
    assert t.wait_for(pattern, 1.5, last), f"no {pattern}\n" + t.screen.text()


def started(box, *args):
    t = box.term(*args)
    assert t.wait_for(r"/help", 10), t.screen.text()
    return t


def test_light_sleep(box):
    """Nothing in three seconds: with one leader, after a run with a thread, in the view with columns, and with a second leader."""
    t = started(box)
    steps = [("", 2), (scn(call("thread_spawn", task=scn(say("the report")), name="one"), call("thread_wait"), say("all over")) + "\r", 2), ("\x0e", 2), ("\x0e", 2), ("/leader other\r", 3)]
    for step, others in steps:
        t.send(step)
        assert not step.startswith("<") or t.wait_for(r"all over", 15), t.screen.text()
        asleep(t)
        everyone = [t.pid, *descendants(t.pid)]
        count = rouses(everyone, t.pump, 3)
        assert count <= 2, (step[:20], count)
        # The thread's process was ended a moment later, as it has to be. One looks after the colors of the terminal.
        assert len(everyone) == 1 + others, (step[:20], everyone)


def test_light_sleep_after_an_effect(box):
    """The effect of a swarm goes on to its end even if its agents have ended, and then pib rests as before it."""
    settings(box, theme="dark")
    box.env["COLORTERM"] = "truecolor"
    t = started(box, "--max-cost", "50")
    for seconds in (0.6, 3):
        jobs = [{"name": n, "task": scn(call("bash", command=f"sleep {seconds}"), say("over"))} for n in ("north", "south")]
        t.send("zerg it 2 " + scn(call("thread_swarm", agents=jobs), say(f"all over {seconds}")) + "\r", 0)
        # On a slow machine the first look may find the light already over the row, or the short ones over: a mark.
        soon(t, r"\n(✓ )?zerg it")
        assert t.wait_for(rf"all over {seconds} *\n", 15), t.screen.text()
        asleep(t)
        assert rouses([t.pid, *descendants(t.pid)], t.pump, 3) <= 2


test_light_sleep_after_an_effect.sandbox = {"price": 0.000001}


def test_light_sleep_ends_with_a_key(box):
    t = started(box)
    asleep(t)
    t.send("abc")
    soon(t, r"abc")
    asleep(t)
    # The first part of a sequence that never ends: it used to take a whole processor.
    t.send("\x1b[1")
    t.pump(0.3)
    assert rouses([t.pid], t.pump, 1) <= 12
    # Its end comes, and Ctrl-C clears the box. Again, and it says how to leave; that goes away by itself.
    t.send("m\x03")
    t.send("\x03")
    soon(t, r"again to quit")
    t.pump(1)
    assert "again to quit" in t.screen.text(8), t.screen.text()
    end = time.time() + 2
    while "again to quit" in t.screen.text(8) and time.time() < end:
        t.pump(0.05)
    assert "again to quit" not in t.screen.text(8), t.screen.text()
    asleep(t)
    t.send("\x04")
    assert t.close(3) == 0


def test_light_sleep_ends_with_the_window(box):
    t = started(box)
    for cols in (60, 90, 50):
        asleep(t)
        drawn = len(t.raw)
        fcntl.ioctl(t.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 30, cols, 0, 0))
        end = time.time() + 1.5
        while time.time() < end and "\u2500".encode() * (cols - 4) not in t.raw[drawn:]:
            t.pump(0.05)
        widest = max(map(len, re.findall("\u2500+", t.raw[drawn:].decode())), default=0)
        assert cols - 4 <= widest <= cols, (cols, widest)
    # What it starts still hears of its own window: nothing is held back for them.
    if sys.platform == "linux":
        t.send("!grep SigBlk /proc/self/status\r")
        assert t.wait_for(r"SigBlk:\s+0{16}", 5), t.screen.text()


def test_light_sleep_ends_with_a_shell(box):
    t = started(box)
    asleep(t)
    t.send("!sleep 2; echo shell-over-$((40+2))\r")
    assert t.wait_for(r"shell-over-42", 5), t.screen.text()
    asleep(t)


def test_light_sleep_ends_with_a_thread(box):
    """A thread that goes on after its leader has finished: its report wakes the leader up."""
    slow = scn(call("bash", command="sleep 2"), say("late report"))
    t = started(box)
    t.send(scn(call("thread_spawn", task=slow, name="late"), say("not waiting")) + "\r")
    assert t.wait_for(r"not waiting", 10), t.screen.text()
    until("the report", lambda: t.pump(0.05) and False or "late report" in str(box.mock.requests()[-1]))
    asleep(t)


def test_light_sleep_ends_at_a_limit(box):
    """The pause at the spending limit: it sleeps in it, and Enter goes on."""
    t = started(box, "--max-cost", "0.25")
    t.send(scn(call("bash", command="echo one"), call("bash", command="echo two"), call("bash", command="echo three"), say("past it")) + "\r")
    assert t.wait_for(r"(?i)limit", 10), t.screen.text()
    t.pump(0.5)
    asleep(t)
    t.send("\r")
    assert t.wait_for(r"past it", 10), t.screen.text()
    asleep(t)


test_light_sleep_ends_at_a_limit.sandbox = {"price": 0.1}


def test_light_sleep_ends_with_a_signal(box):
    for number in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
        t = started(box)
        asleep(t)
        below = descendants(t.pid)
        assert below
        start = time.time()
        os.kill(t.pid, number)
        t.close(3)
        assert t.status == 0 and time.time() - start < 1.5, (number, t.status, time.time() - start)


def test_light_sleep_ends_with_the_terminal(box):
    t = started(box)
    asleep(t)
    everyone = [t.pid, *descendants(t.pid)]
    os.close(t.fd)
    t.fd = os.open("/dev/null", os.O_RDWR)
    start = time.time()
    t.reap()
    assert time.time() - start < 2
    until("the sessions", lambda: not [p for p in everyone[1:] if subprocess.run(["ps", "-p", str(p)], capture_output=True).returncode == 0])


def test_light_sleep_ends_with_its_session(box):
    """The process of the main session dies: pib says so and leaves."""
    t = started(box)
    asleep(t)
    [session] = sessions_of(t)
    os.kill(session, signal.SIGKILL)
    start = time.time()
    t.close(3)
    assert time.time() - start < 1.5 and "session" in t.screen.text(), (time.time() - start, t.screen.text())


def test_light_sleep_ends_with_another_leader(box):
    """What a leader behind the screen does shows in the line of tabs, also when the one on screen has nothing to do."""
    t = started(box)
    t.send("/leader other\r")
    assert t.wait_for(r"2 other", 10), t.screen.text()
    t.send(scn(call("bash", command="sleep 3"), say("the other is over")) + "\r")
    t.pump(0.3)
    t.send("\x1b1")
    until("the other one", lambda: t.pump(0.05) and False or len(box.mock.requests()) == 2, 10)
    asleep(t)
    t.send("\x1b2")
    soon(t, r"the other is over")
    # And its end is noticed, though nobody looks.
    asleep(t)
    t.send("\x1b1")
    asleep(t)
    sessions = sessions_of(t)
    os.kill(max(sessions), signal.SIGKILL)
    t.pump(1)
    assert sessions_of(t) == [min(sessions)], sessions


def test_light_sleep_in_a_session(box):
    """`--mode rpc`: a line, the end of its input and a signal wake it up."""
    for ending in ("close", signal.SIGTERM):
        p = subprocess.Popen([PIB, "--mode", "rpc"], cwd=box.work, env=box.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        for k in range(3):
            time.sleep(0.5)
            assert rouses([p.pid], time.sleep, 1) <= 1
            start = time.time()
            # In two parts, as a long line comes.
            p.stdin.write('{"id":"k","type":')
            p.stdin.flush()
            time.sleep(0.2)
            p.stdin.write('"get_state"}\n')
            p.stdin.flush()
            assert '"id":"k"' in p.stdout.readline() and time.time() - start < 1
        time.sleep(0.5)
        start = time.time()
        p.stdin.close() if ending == "close" else p.send_signal(ending)
        assert p.wait(5) == 0 and time.time() - start < 1
        p.stdout.close()


# --------------------------------------------------------------------------------------------
# The first screen doesn't wait for anyone

DARK, LIGHT = b"38;2;171;149;159", b"38;2;111;91;100"
GROUND = {"light": "\x1b]11;rgb:ffff/ffff/ffff\x1b\\", "dark": "\x1b]11;rgb:1616/1818/1d1d\x07"}


def test_light_first_screen(box):
    """The terminal says nothing of its background: the screen comes all the same. It answers when it likes,
    in pieces and among the keys, and only then may the colors change."""
    settings(box, theme="system")
    box.env["COLORTERM"] = "truecolor"
    for ground, late in (("dark", False), ("light", False), ("light", True)):
        t = started(box, "--no-threads")
        assert b"]11;?" in t.raw and LIGHT not in t.raw
        if late:
            t.send(scn(say("an answer in the dark")) + "\r")
            assert t.wait_for(r"in the dark\s*\n", 10), t.screen.text()
            t.pump(0.3)
        t.send("ab", 0.2)
        drawn, before = len(t.raw), t.screen.text()
        answer = GROUND[ground]
        for part in (answer[:9], answer[9:14], answer[14:] + "cd"):
            t.send(part, 0.05)
        soon(t, r"▌ abcd")
        after = t.raw[drawn:]
        # What was printed is there once, in the new colors, and the rest of the screen did not move.
        assert t.screen.text() == before.replace("▌ ab", "▌ abcd"), (before, t.screen.text())
        if ground == "dark":
            assert LIGHT not in after and b"/help lists" not in after, after
        else:
            assert LIGHT in after and DARK not in after and after.count(b"/help lists") == 1, after
        # The same again changes nothing.
        drawn = len(t.raw)
        t.send(answer, 0.3)
        assert len(t.raw) == drawn, t.raw[drawn:]
        t.send("\x03\x04")
        assert t.close(3) == 0
    # With more on the screen than fits, what was printed stays as it is.
    t = started(box, "--no-threads")
    t.send(scn(say("  \n".join(f"line {k}" for k in range(60)))) + "\r")
    assert t.wait_for(r"line 59", 10), t.screen.text()
    t.pump(0.3)
    text = t.screen.text()
    drawn = len(t.raw)
    t.send(GROUND["light"], 0.3)
    assert t.screen.text() == text and LIGHT in t.raw[drawn:] and b"line 58" not in t.raw[drawn:], t.raw[drawn:]


def test_light_early_keys(box):
    """What is typed while pib starts is not lost: at once, a moment later, and with Enter."""
    for k in range(12):
        t = box.term("--no-threads")
        text = f"word{k} é"
        time.sleep(k * 0.001)
        # One write in the middle of the start, and another one right after.
        os.write(t.fd, text.encode())
        os.write(t.fd, b" and more")
        assert t.wait_for(rf"▌ {text} and more", 5), (k, t.screen.text())
        t.pump(0.05)
        # What the terminal itself wrote of it is gone, and nothing is there twice.
        assert t.screen.text().count(text) == 1, (k, t.screen.text())
        t.send("\x03\x04")
        assert t.close(3) == 0
    # Enter sends it, as in a shell.
    t = box.term("--no-threads")
    os.write(t.fd, (scn(say("early answer")) + "\rnext").encode())
    assert t.wait_for(r"early answer\s*\n[\s\S]*▌ next", 10), t.screen.text()
    assert len(box.mock.requests()) == 1
    t.send("\x03\x04")
    assert t.close(3) == 0
    # The same for what is typed while the user's editor closes, and at the end the terminal is as it was.
    box.env["EDITOR"] = box.write("slow.sh", "sleep 0.6\n")
    os.chmod(box.env["EDITOR"], 0o755)
    box.env["EDITOR"] = "sh " + box.env["EDITOR"]
    t = Term(["/bin/sh", "-c", f"stty -g >before; '{PIB}' --no-threads; stty -g >after"], env=box.env, cwd=box.work)
    box.terms.append(t)
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send("one\x07", 0.3)
    os.write(t.fd, b" two")
    assert t.wait_for(r"▌ one two", 5), t.screen.text()
    t.send("\x03\x04")
    assert t.close(3) == 0
    assert box.read("before") == box.read("after") != "", (box.read("before"), box.read("after"))
