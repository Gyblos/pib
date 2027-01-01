"""The spending limit as a pause: what is kept, and what makes it go on. Run by tests/e2e.py."""
import json, os, pathlib, re, time

from e2e import PI, call, say, scn
from e2e_grind import grind, ledger, project, tidy
from e2e_leaders import do, end, start

PRICED = {"price": 0.1}  # every word and every tool call costs ten cents


def step(name):
    """A command that leaves a mark each time it runs."""
    return call("bash", command=f"echo {name} >>steps.txt")


def crew(box, last="ALL DONE"):
    """A main session with a thread that ends at once and one that takes longer. Both let it get to its wait
    first: what each one asks of the model counts for the limit, so a slow main session would be cut before."""
    asked = f"$(grep -c '{last}' '{box.mock.raw}')"
    waits = f"for i in $(seq 200); do [ {asked} -ge 2 ] && break; sleep 0.05; done; sleep 0.2; "
    quick = scn(call("bash", command=waits + "echo quick >>steps.txt"), say("quick-report"))
    slow = scn(call("bash", command=waits + "echo slow1 >>steps.txt"), call("bash", command="sleep 0.6; echo slow2 >>steps.txt"), step("slow3"), step("slow4"), say("slow-report"))
    return scn({"parallel": [call("thread_spawn", task=quick, name="quick"), call("thread_spawn", task=slow, name="slow")]}, call("thread_wait"), say(last))


def users(box):
    return [q.get("lastUser") or "" for q in box.mock.requests()]


def quiet(box, t, seconds=0.8):
    """Nothing is asked of a model."""
    before = len(box.mock.requests())
    t.pump(seconds)
    assert len(box.mock.requests()) == before, users(box)[before:]


def record(box):
    """The last line of each session in the record of threads."""
    last = {}
    for folder, _, files in os.walk(os.path.join(box.agent, "sessions")):
        for name in files:
            if folder.endswith("threads") and not name.startswith("20"):
                with open(os.path.join(folder, name)) as f:
                    for line in f:
                        doc = json.loads(line)
                        last[doc.get("id")] = doc
    return last


def cut_calls(box):
    """Whether a tool call was under way when the limit came. The scripted model takes it as done; a real one is told to look."""
    for folder, _, files in os.walk(os.path.join(box.agent, "sessions")):
        for name in files:
            asked, answered = set(), set()
            with open(os.path.join(folder, name)) as f:
                for line in f:
                    m = json.loads(line).get("message") or {}
                    if m.get("role") == "assistant":
                        asked |= {c["id"] for c in m["content"] if c.get("type") == "toolCall" and c["name"] == "bash"}
                    if m.get("role") == "toolResult":
                        answered.add(m["toolCallId"])
                        if m.get("isError") and "abort" in json.dumps(m["content"]).lower() and m["toolName"] == "bash":
                            return True
            # pi may end before it writes the result.
            if asked - answered:
                return True
    return False


def went_on(box, t):
    """Every step was done once, the slow thread went on from its session, and the main one heard of both."""
    assert t.wait_for(r"ALL\s+DONE\s*\n", 15), t.screen.text()
    steps = box.read("steps.txt").split()
    cut = {"slow3"} if cut_calls(box) else set()
    assert len(steps) == len(set(steps)) and set(steps) | cut == {"quick", "slow1", "slow2", "slow3", "slow4"}, steps
    told = [u for u in users(box) if "Report from thread" in u and "quick-report" in u and "slow-report" in u]
    assert told and all("The spending limit cut your wait short" in u for u in told), users(box)
    resumed = [q for q in box.mock.requests() if (q.get("lastUser") or "").startswith("[Message from pib]\nThe spending limit stopped you")]
    assert resumed and resumed[0]["messages"] > 3, resumed


def test_pause_goes_on(box):
    """Nothing happens until Enter in an empty box, and then everyone goes on from where they were."""
    t = box.term("--max-cost", "0.8", cols=120)
    assert t.wait_for(r"of \$0\.80", 10), t.screen.text()
    do(t, crew(box) + "\r", r"\$0\.\d+ of \$0\.80 is spent\. At the limit everything\s+pauses")
    assert t.wait_for(r"Spending limit reached: \$0\.[89]0 of \$0\.80[\s\S]*Nothing is lost: 1\s+thread is\s+paused\s+and\s+1\s+report\s+waits", 10), t.screen.text()
    assert t.wait_for(r"\$0\.[89]0 of \$0\.80 used · Enter adds \$0\.80 and continues · /max-cost for another amount", 5), t.screen.text()
    assert re.search(r"2 threads  █+░+  1 of 2   ■ 1 paused .*\n├─■ slow .*  paused .*\n╰─✓ quick ", t.screen.text()), t.screen.text()
    assert re.search(r"Wait for threads +paused by the spending limit", t.screen.text()) and "Operation aborted" not in t.screen.text(), t.screen.text()
    quiet(box, t, 1)
    # With something in the box Enter is about that.
    do(t, "and then?\r", r"Enter in an empty\s+box\s+adds")
    quiet(box, t, 0.5)
    assert "▌ and then?" in t.screen.text(8), t.screen.text(8)
    t.send("\x03")
    do(t, "\r", r"The limit is \$1\.60 now · 1 paused thread · 1 report")
    went_on(box, t)
    # It is the same batch until its end.
    assert re.search(r"✓ 2 threads  2 of 2 ", t.screen.text()) and "stopped" not in t.screen.text(14), t.screen.text()
    assert "Enter adds" not in t.screen.text(12), t.screen.text(12)
    end(t)
    assert not any("paused" in d or "inbox" in d for d in record(box).values()), record(box)


def test_pause_another_day(box):
    """The same after leaving pib: the session says what is waiting, and waits for Enter."""
    t = start(box, "--max-cost", "0.8")
    do(t, crew(box) + "\r", r"Enter adds \$0\.80 and continues")
    quiet(box, t, 0.3)
    end(t)
    kept = record(box)
    assert kept["main"]["paused"] == "blocked" and kept["t2"]["paused"] == "running", kept
    assert "quick-report" in kept["main"]["inbox"][0]["text"], kept
    t = box.term("-c", "--max-cost", "5", cols=120)
    assert t.wait_for(r"The limit had stopped this session · 1 thread is paused and 1 report waits · Enter goes on · Esc leaves it so", 10), t.screen.text()
    quiet(box, t, 1)
    do(t, "/threads\r", r"slow[^\n]*paused")
    t.send("\t")
    do(t, "\r", r"Going on · 1 paused thread · 1 report")
    went_on(box, t)
    end(t)
    t = box.term("-c")
    assert t.wait_for(r"ALL\s+DONE", 10), t.screen.text()
    quiet(box, t, 0.4)
    assert "Enter goes on" not in t.screen.text(), "it was delivered already"
    end(t)


def test_pause_left_alone(box):
    """Esc leaves it stopped, for good. The reports still come with the next message."""
    t = start(box, "--max-cost", "0.8")
    do(t, crew(box) + "\r", r"Enter adds \$0\.80")
    t.pump(0.3)
    do(t, "/new\r", r"New session")
    do(t, scn(say("free")) + "\r", r"Enter in an empty\s+box")
    t.send("\x03")
    # Also by going back to the session in the same run.
    do(t, "/resume\r", r"Sessions of this folder")
    do(t, "\r", r"Session reopened")
    assert t.wait_for(r"Enter adds", 5), t.screen.text()
    quiet(box, t, 0.4)
    end(t)
    t = box.term("-c")
    assert t.wait_for(r"Esc leaves it so", 10), t.screen.text()
    do(t, "\x1b", r"Left as it is")
    quiet(box, t, 0.4)
    assert "Enter goes on" not in t.screen.text(8), t.screen.text(8)
    before = len(users(box))
    do(t, "what is there?\r", r"noted:\s*what is there\?")
    assert t.wait_for(r"noted: Report from thread", 10), t.screen.text()
    assert any("quick-report" in u for u in users(box)[before:]), users(box)
    end(t)
    assert "slow4" not in box.read("steps.txt"), "a thread went on by itself"


def test_pause_keeps_messages(box):
    """What the user said while it worked is not lost, and nor is a message to a thread."""
    t = start(box, "--max-cost", "0.35")
    main = scn(call("thread_spawn", task=scn(say("t1-report")), name="one"), call("bash", command="sleep 1"), step("a"), step("b"), say("THE END"))
    do(t, main + "\r", r"sleep 1")
    t.send("mind the gap\r")
    assert t.wait_for(r"Enter adds \$0\.35", 10), t.screen.text()
    quiet(box, t, 0.3)
    do(t, "/threads\r", r"one")
    do(t, "\x1b[Bm", r"Message|message")
    t.send("tell me more\r")
    t.send("\t")
    assert t.wait_for(r"your\s+message\s+is\s+kept", 5), t.screen.text()
    quiet(box, t, 0.3)
    do(t, "/max-cost 5\r", r"of a limit of \$5")
    until = time.time() + 10
    while time.time() < until and not (any("mind the gap" in u for u in users(box)) and any("tell me more" in u for u in users(box))):
        t.pump(0.05)
    assert any("mind the gap" in u for u in users(box)) and any("tell me more" in u for u in users(box)), users(box)
    end_when_idle(t)


def end_when_idle(t):
    assert t.wait_for(r"Ask for anything", 10, 8), t.screen.text()
    end(t)


def test_pause_without_interface(box):
    """`-p` ends as always, and the interface goes on with it later."""
    p = box.pib("-p", "--threads", "--max-cost", "0.8", crew(box), check=1)
    assert p.stdout == "" and p.stderr.count("Spending limit reached: $") == 1, p.stderr
    assert re.search(r"\$0\.\d+ of \$0\.80 is spent\. At the limit everything stops", p.stderr), p.stderr
    assert "raise it with --max-cost. What was left to do is kept: pib -c shows it" in p.stderr, p.stderr
    kept = record(box)
    assert kept["main"]["paused"] == "blocked" and "quick-report" in json.dumps(kept["main"]["inbox"]) and kept["t2"]["paused"] == "running", kept
    t = box.term("-c", cols=120)
    assert t.wait_for(r"1 thread is paused and 1 report waits · Enter goes on", 10), t.screen.text()
    do(t, "\r", r"Going on")
    went_on(box, t)
    end(t)


def test_pause_message_in_print(box):
    """The next `-p` of the session hears the reports that were ready."""
    box.pib("-p", "--threads", "--max-cost", "0.8", crew(box), check=1)
    before = len(users(box))
    p = box.pib("-p", "-c", "--threads", "--max-cost", "5", scn(say("so far so good")))
    assert "noted: Report from thread" in p.stdout, p
    after = users(box)[before:]
    assert len(after) == 2 and "quick-report" in after[1], after
    # The thread still waits for the user.
    assert record(box)["t2"]["paused"] == "running" and "inbox" not in record(box)["main"], record(box)


def test_pause_says_when_it_is_near(box):
    """Once, on stderr, also without threads."""
    p = box.pib("-p", "--no-session", "--max-cost", "1", scn(*[call("bash", command="true")] * 8, say("fine")))
    assert p.stdout == "fine\n" and p.stderr.count("is spent") == 1 and "$0.80 of $1 is spent" in p.stderr, p
    p = box.pib("-p", "--no-session", "--mode", "json", "--max-cost", "1", scn(*[call("bash", command="true")] * 8, say("fine")))
    assert "is spent" not in p.stderr, p.stderr


def test_pause_of_leaders(box):
    """The limit is one for the terminal, and so is going on."""
    t = start(box, "--max-cost", "1")
    do(t, scn(call("bash", command="sleep 1.5"), step("first"), say("first is over")) + "\r", r"sleep 1\.5")
    do(t, "/leader second\r", r"2 second")
    do(t, scn(*[step(f"s{n}") for n in range(12)], say("second is over")) + "\r", r"Enter adds \$1 and continues")
    quiet(box, t, 0.4)
    do(t, "\r", r"The limit is \$2 now")
    assert t.wait_for(r"Enter adds \$1 and continues|second\s+is\s+over", 10), t.screen.text()
    do(t, "\x1b1", r"first\s+is\s+over\s*\n")
    end_leaders(t)
    steps = box.read("steps.txt").split()
    assert len(steps) == len(set(steps)) and "first" in steps, steps


def end_leaders(t):
    t.send("/quit\r")
    if t.pump(0.3):
        t.send("/quit\r")
    assert t.close() == 0, t.status


def test_pause_of_a_swarm(box):
    """All its agents go on, and the reports of those that were done come along."""
    jobs = [{"name": f"a{n}", "task": scn(step(f"a{n}-1"), step(f"a{n}-2"), say(f"a{n}-report"))} for n in range(6)]
    t = start(box, "--max-cost", "100000")
    # With this price a swarm fits in no small limit, so the limit comes after it.
    do(t, "/max-cost none\r", r"with no limit")
    t.send("swarm it 6 " + scn(call("thread_swarm", agents=jobs), say("SWARM OVER")))
    t.send("\r")
    assert t.wait_for(r"6 threads|a5", 10), t.screen.text()
    t.send("/max-cost 1.2\r")
    assert t.wait_for(r"Enter adds \$1\.20 and continues|SWARM\s+OVER", 10), t.screen.text()
    for _ in range(4):
        if re.search(r"SWARM\s+OVER\s*\n", t.screen.text()):
            break
        t.pump(0.5)
        t.send("\r")
        t.wait_for(r"SWARM\s+OVER\s*\n", 5)
    assert re.search(r"SWARM\s+OVER\s*\n", t.screen.text()), t.screen.text()
    steps = sorted(box.read("steps.txt").split())
    # The pause may cut a command short, before or after its mark. Its agent is told so, and the scripted one doesn't repeat it.
    missing = {f"a{n}-{k}" for n in range(6) for k in (1, 2)} - set(steps)
    cut = "".join(p.read_text() for p in pathlib.Path(box.root).rglob("*_t*.jsonl")).count("Command aborted")
    assert len(steps) == len(set(steps)) and len(missing) <= cut, (steps, cut)
    end(t)


def dear_grind(box):
    """The first try costs more than there is, before it says that it is done."""
    return grind(box, "echo 60 > value.txt", steps=[{"parallel": [call("bash", command="true")] * 10}], target="60")


def test_pause_of_a_grind(box):
    """The try goes on where it was, and is judged as if nothing had happened."""
    before = project(box)
    t = start(box, "--max-cost", "1")
    do(t, dear_grind(box) + "\r", r"Enter adds \$1 and continues", 20)
    quiet(box, t, 0.6)
    assert "Done grinding" not in t.screen.text(), t.screen.text()
    do(t, "\r", r"The limit is \$2 now")
    assert t.wait_for(r"Done grinding\s+100 ms → 60 ms", 15), t.screen.text()
    _, only, last = ledger(box)
    assert only["kept"] and only["thread"] == "t1" and "reached the target" in last["reason"], (only, last)
    assert t.wait_for(r"END\s*\n", 10), t.screen.text()
    with open(os.path.join(box.root, "count")) as f:
        assert f.read().strip() == "1", "the agent began again"
    assert any("cut your wait short" in u and "The grind is over" in u for u in users(box)), users(box)
    end(t)
    tidy(box, before, 1)


def test_pause_of_a_grind_that_is_left(box):
    """Quitting during the pause ends the grind. What was kept, and how to go on, is there another day."""
    before = project(box)
    t = start(box, "--max-cost", "1")
    do(t, dear_grind(box) + "\r", r"Enter adds \$1 and continues", 20)
    t.pump(0.5)
    end(t)
    tidy(box, before, 0)
    t = box.term("-c", cols=120)
    assert t.wait_for(r"1 report waits · Enter goes on", 10), t.screen.text()
    do(t, "\r", r"Going on · 1 report")
    until = time.time() + 10
    while time.time() < until and not any("pib was closed" in u for u in users(box)):
        t.pump(0.05)
    assert any("pib was closed" in u for u in users(box)), users(box)
    end_when_idle(t)


def test_pi_engine_pause(box):
    """The same with pi in every session."""
    t = box.term("--engine", PI, "--max-cost", "0.8", cols=120)
    assert t.wait_for(r"of \$0\.80", 20), t.screen.text()
    do(t, crew(box) + "\r", r"Enter adds \$0\.80 and continues", 30)
    quiet(box, t, 1)
    do(t, "\r", r"The limit is \$1\.60 now", 10)
    went_on(box, t)
    end(t)


for _name, _test in list(globals().items()):
    if _name.startswith("test_pause") or _name == "test_pi_engine_pause":
        _test.sandbox = PRICED
