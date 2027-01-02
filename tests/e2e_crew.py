"""Tests of the block of the threads at work and of what stays when they end. Run by tests/e2e.py."""
import os, re, subprocess

from e2e import call, say, scn, settings
from e2e_grind import grind, project
from e2e_plugins import allow

ENTER, TAB, ESC = "\r", "\t", "\x1b"


def start(box, *args, **size):
    """A terminal, and a function that waits for something to be on it."""
    t = box.term(*args, **size)

    def see(pattern, seconds=12):
        assert t.wait_for(pattern, seconds), f"no {pattern!r} in:\n{t.screen.text()}"
        return t.screen.text()

    see(r"/help")
    return t, see


def end(t):
    t.send("\x03\x04")
    assert t.close() == 0, t.status


def tests_that(box, code):
    """An `npm` whose tests end with this code after a moment."""
    folder = os.path.join(box.root, "bin")
    path = box.write("npm", f"#!/bin/sh\necho 3 tests\nexit ${{2:-{code}}}\n", folder)
    os.chmod(path, 0o755)
    box.env["PATH"] = folder + ":" + box.env["PATH"]


def edit(name, old, new):
    return call("edit", path=name, edits=[{"oldText": old, "newText": new}])


def swarm(jobs, last):
    return "Fix them, swarm it %d " % len(jobs) + scn(call("thread_swarm", agents=[{"name": n, "task": t} for n, t in jobs.items()]), say(last))


def test_crew_swarm(box):
    """A swarm is one block from its start to its end, and then two lines."""
    tests_that(box, 0)
    for n in ("a", "b", "c"):
        box.write(n + ".py", "one\ntwo\nthree\n")
    # Each state lasts for a second or more: a fast machine must not go through one between two looks.
    jobs = {
        "north": scn(call("bash", command="sleep 2"), edit("a.py", "two", "2\n2"), call("bash", command="npm test"), say("north is over")),
        "south": scn(edit("b.py", "two", "2"), call("bash", command="npm test 2>&1"), call("bash", command="sleep 5"), say("south is over")),
        "west": scn(edit("c.py", "two\n", ""), call("bash", command="sleep 8"), call("bash", command="npm test"), say("west is over")),
    }
    t, see = start(box, cols=120)
    t.send(swarm(jobs, "All three are fixed.") + ENTER)
    see(r"swarm it  ░{15}  0 of 3 .*\d\.\ds · (\$0\.\d+ of )?about \$75\.00")
    # Those that end stay, under the ones at work.
    text = see(r"swarm it  █{5}░{10}  1 of 3 .*\n├─● (south|west) .*\n├─● (south|west) .*Run sleep .*\n╰─✓ north .*\+2 -1 · tests pass +\d")
    text = text[text.rindex("SCN>>"):]
    assert "started" not in text and "north is over" not in text and "Waiting for" not in text, text
    see(r"2 of 3 .*\n├─● west .*\n├─✓ north .*\n╰─✓ south .*\+1 -1 · tests pass")
    text = see(r"\n✓ swarm it  3 of 3   \+3 -3 in 3 files · tests pass +\d\.\ds · \$0\.0\d *\n╰─north  south  west   Tab opens their reports *\n[\s\S]*\nAll three are fixed\.")
    assert "├" not in text and "░" not in text, text
    # What they reported is on the board.
    t.send(TAB)
    see(r"── north ─[\s\S]*north is over")
    t.send(TAB)
    end(t)


test_crew_swarm.sandbox = {"price": 0.001}


def test_crew_question(box):
    """A thread that ends with a question asks its parent first, and the user once everybody has stopped."""
    asks = scn(say("There were two ways.\n\nRound the total **up or down?**"))
    jobs = {"cart": asks, "login": scn(call("bash", command="sleep 2"), say("login is over"))}
    t, see = start(box)
    t.send(swarm(jobs, "Both are back.") + ENTER)
    text = see(r"swarm it  ░{15}  0 of 2   \? 1 asks .*\n├─\? cart .*  Round the total up or down\? +waits \ds *\n╰─● login ")
    assert "needs you" not in text, text
    see(r"\n\? swarm it  1 of 2 .*\n├─cart  login .*\n╰─\? cart  Round the total up or down\? *\n[\s\S]*Both are back\.")
    # The card says it, so nothing repeats it until the card has gone up out of the screen.
    text = see(r"Both are back\.[\s\S]*Ask for anything")
    assert "needs you" not in text, text
    t.send("/help" + ENTER)
    see(r"\n\? cart needs you  Round the total up or down\?  Tab opens it *\n")
    # Whatever the user says next is taken for the answer.
    t.send(scn(say("Up it is.")) + ENTER)
    text = see(r"Up it is\. *\n")
    assert "needs you" not in text, text
    # One alone keeps its line, with the question.
    t.send(scn(call("thread_spawn", task=asks, name="alone"), call("thread_wait"), say("Do you want it up?")) + ENTER)
    text = see(r"\n\? alone +\d\.\ds  Round the total up or down\? *\n[\s\S]*Do you want it up\? *\n")
    assert "needs you" not in text, "the main session asks already\n" + text
    end(t)


def test_crew_failure(box):
    """Those that fail go first, keep a line of their own at the end, and tests that fail are told by name."""
    tests_that(box, 1)
    jobs = {
        "tests": scn(call("bash", command="npm test"), say("they fail")),
        "broken": scn({"status": 400, "times": 99}),
        "slow": scn(call("bash", command="sleep 2"), say("slow is over")),
    }
    t, see = start(box)
    t.send(swarm(jobs, "Not all went well.") + ENTER)
    see(r"1 of 3   ✗ 1 .*\n├─✗ broken .*mock overload.*\n├─● slow .*\n╰─✓ tests .*tests fail")
    see(r"\n✗ swarm it  2 of 3   tests fail in tests .*\n├─tests  broken  slow .*\n╰─✗ broken  .*mock overload.*\n[\s\S]*Not all went well\.")
    end(t)


test_crew_failure.sandbox = {"settings": {"retry": {"enabled": False}}}


def test_crew_quiet(box):
    """A thread without news for a while is said to be quiet, until it gives some."""
    box.env["PIB_QUIET_MS"] = "1200"
    jobs = {"mute": scn(call("bash", command="sleep 3; echo; sleep 1"), say("over")), "loud": scn(call("bash", command="for i in 1 2 3 4 5 6 7 8; do echo $i; sleep 0.5; done"), say("over"))}
    t, see = start(box)
    t.send(swarm(jobs, "Done.") + ENTER)
    see(r"0 of 2   ▲ 1 .*\n├─▲ mute .*  quiet for [12]s · Run sleep 3; echo; sleep 1 .*\n╰─● loud ")
    text = see(r"0 of 2  .*\n├─● mute .*\n╰─● loud ")
    assert "quiet for" not in text, text
    see(r"✓ swarm it  2 of 2 ")
    end(t)


def test_crew_same_file(box):
    """Two threads that change the same file are named, unless each one has a copy of its own."""
    subprocess.run("git init -q -b trunk && echo 'one\ntwo\nthree' > a.py && git add . && git -c user.name=t -c user.email=t@example.com commit -qm start", shell=True, cwd=box.work, env=box.env, check=True)
    first = scn(edit("a.py", "one", "1"), call("bash", command="sleep 5"), say("over"))
    second = scn(call("bash", command="sleep 1"), edit("a.py", "three", "3"), call("bash", command="sleep 4"), say("over"))
    apart = scn(edit("a.py", "two", "2"), say("over"))
    main = scn({"parallel": [call("thread_spawn", task=first, name="hero"), call("thread_spawn", task=second, name="shop"), call("thread_spawn", task=apart, name="apart", worktree=True)]}, call("thread_wait"), say("Done."))
    t, see = start(box)
    t.send(main + ENTER)
    see(r"3 threads .*\n[\s\S]*╰─✓ apart .*\n▲ hero and shop both changed a\.py *\n\n▌")
    see(r"✓ 3 threads  3 of 3   \+3 -3 in 2 files .*\n╰─hero  shop  apart .*\n▲ hero and shop both changed a\.py")
    end(t)


ELSEWHERE = """#!/usr/bin/env python3
import json, subprocess, sys
q = json.loads(sys.stdin.readline())
if q["event"] == "offers": print(json.dumps({"offers": [{"kind": "tool", "name": "bash"}]})), sys.exit()
if "here" in q["args"]["command"]: print("{}"), sys.exit()
p = subprocess.run(q["args"]["command"], shell=True, capture_output=True, text=True)
print(json.dumps({"text": p.stdout + p.stderr, "isError": p.returncode != 0}))
"""


def test_crew_bash_of_a_plugin(box):
    """What a command changed, and whether the tests pass, is told the same when a plugin runs the commands."""
    tests_that(box, 0)
    plugin = box.write("elsewhere", ELSEWHERE, box.root)
    os.chmod(plugin, 0o755)
    allow(box, plugin)
    for n in ("a", "b", "c", "d", "e"): box.write(n + ".py", "one\ntwo\n")
    subprocess.run("git init -q -b trunk && git add . && git -c user.name=t -c user.email=t@example.com commit -qm start", shell=True, cwd=box.work, env=box.env, check=True)
    jobs = {
        # What the others do later doesn't undo that its tests passed, nor does it when pib runs the command.
        "north": scn(edit("a.py", "two", "2"), call("bash", command="npm test"), say("over")),
        "far": scn(edit("e.py", "two", "2"), call("bash", command="npm test"), say("over")),
        "east": scn(edit("d.py", "two", "2"), call("bash", command="npm test # here"), say("over")),
        "south": scn(call("bash", command="sleep 2; echo three >> b.py; npm test"), say("over")),
        # It changed something after them.
        "west": scn(call("bash", command="sleep 3"), edit("c.py", "two", "2"), call("bash", command="npm test"), call("bash", command="echo three >> c.py"), say("over")),
    }
    t, see = start(box, cols=120)
    t.send(swarm(jobs, "Done.") + ENTER)
    see(r"\n✓ swarm it  5 of 5   \+6 -4 in 5 files · tests pass in 4 of 5 ", 20)
    end(t)


def test_crew_narrow(box):
    """A narrow window loses the strips, the bar and what it costs, in that order, and never wraps a line."""
    settings(box, effects=False)
    tests_that(box, 0)
    box.write("a.py", "one\n")
    jobs = {
        "a-thread-with-a-long-name": scn(edit("a.py", "one", "1"), call("bash", command="npm test"), say("over")),
        "asks": scn(say("Should it be done in the way that it has always been done, or in another one?")),
        "slow": scn(call("bash", command="sleep 3; echo this is a rather long command for so few columns"), say("over")),
    }
    for cols in (100, 60, 44, 30):
        t, see = start(box, cols=cols)
        t.send(swarm(jobs, "Done.") + ENTER)
        at_work = ".*⣿" if cols >= 72 else ""  # its strip is empty until the command has begun
        text = see(rf"1 of 3[\s\S]*├─\? asks [\s\S]*├─● slow {at_work}[\s\S]*╰─✓ a-thre[\s\S]*\n▌ ")
        block = text[text.rindex("swarm it"):].split("\n")
        assert ("░" in block[0]) == (cols >= 60), text
        assert ("⣿" in block[2]) == (cols >= 72), text
        assert [line[:2] for line in block[1:5]] == ["├─", "├─", "╰─", ""], text
        text = see(r"\? swarm it  2 of 3[\s\S]*╰─\? asks  Should[\s\S]*Done\.")
        assert all(len(line.rstrip()) <= cols for line in text.split("\n")), text
        end(t)


def test_crew_many(box):
    """With more threads than fit, those that need something are the ones to see."""
    jobs = {f"job-{k}": scn(call("bash", command="sleep 2.5"), say("over")) for k in range(12)}
    jobs["job-10"] = scn(say("Keep the old one?"))
    jobs["job-11"] = scn({"status": 400, "times": 99})
    jobs["job-9"] = scn(say("over"))
    t, see = start(box, cols=100, rows=24)
    t.send(swarm(jobs, "Done.") + ENTER)
    see(r"swarm it .* 1 of 12   \? 1 asks   ✗ 1 .*\n├─\? job-10 .*\n├─✗ job-11 .*\n├─● job-0 .*\n(├─● .*\n){3}╰─… 6 more: 5 at work, 1 ready · Tab for the board *\n\n▌")
    see(r"\n✗ swarm it  10 of 12 .*\n├─job-0  job-1 .*  \+\d   Tab opens their reports *\n├─\? job-10  Keep the old one\? *\n╰─✗ job-11  .*mock overload")
    end(t)


test_crew_many.sandbox = {"settings": {"retry": {"enabled": False}}}


def test_crew_nested(box):
    """What a nested thread needs lifts the whole branch, and going into its parent shows only its own."""
    deep = scn(say("Which color?"))
    lead = scn({"parallel": [call("thread_spawn", task=deep, name="deep"), call("thread_spawn", task=scn(call("bash", command="sleep 9")), name="other")]}, call("thread_wait"), say("lead is over"))
    main = scn({"parallel": [call("thread_spawn", task=scn(call("bash", command="sleep 9")), name="first"), call("thread_spawn", task=lead, name="lead")]}, call("thread_wait"), say("Everyone is back."))
    t, see = start(box)
    t.send(main + ENTER)
    see(r"4 threads .* 0 of 4   \? 1 asks .*\n├─◌ lead .*waiting for 1 thread .*\n│ ├─\? deep .*Which color\? .*\n│ ╰─● other .*\n╰─● first ")
    t.send("/go t2" + ENTER)
    see(r"── thread t2 · lead · [\s\S]*\n2 threads .* 0 of 2   \? 1 asks .*\n├─\? deep .*\n╰─● other .*\n[\s\S]*▌ to main › lead ")
    t.send("/main" + ENTER)
    see(r"\? 4 threads  3 of 4 .*\n├─first  lead  deep  other .*\n╰─\? deep  Which color\?[\s\S]*Everyone is back\.")
    end(t)


def test_crew_two_leaders(box):
    """The line of leaders counts what each one's threads do, with the same marks; the box says who gets the message."""
    jobs = {"cart": scn(say("Up or down?")), "login": scn(call("bash", command="sleep 2.5"), say("over")), "search": scn(call("bash", command="sleep 2.5"), say("over"))}
    t, see = start(box)
    t.send("/name Shop" + ENTER)
    see(r"Session named")
    t.send(swarm(jobs, "Two of them are ready.") + ENTER)
    see(r"\? 1 asks")
    t.send("/leader docs" + ENTER)
    see(r"▌ to docs [\s\S]*\n.*1 Shop \? 1 ● 2 +│ +2 docs")
    # Their questions are still there once it has stopped.
    see(r"\n.*1 Shop \? 1 +│ +2 docs", 15)
    t.send("\x1b1")
    see(r"\? swarm it  2 of 3 [\s\S]*╰─\? cart  Up or down\?[\s\S]*▌ to Shop ")
    end(t)


def test_crew_queue(box):
    """A message that waits says who reads it, when, and how to take it back; and then the time it was said."""
    t, see = start(box)
    t.send(scn(call("bash", command="sleep 2"), say("first")) + ENTER)
    see(r"Run sleep 2")
    t.send("and this" + ENTER)
    see(r"\n❯ and this *\n╰─main reads it at its next step · Alt\+Up takes it back *\n")
    t.send("and after that" + ESC + ENTER)
    see(r"\n❯ and this *\n╰─main reads it at its next step .*\n❯ and after that *\n╰─main reads it when it ends .*\n")
    text = see(r"\n❯ and this +\d\d:\d\d *\n[\s\S]*\n❯ and after that +\d\d:\d\d *\n")
    assert "takes it back" not in text, text
    end(t)


def test_crew_beside_a_grind(box):
    """The tries of a grind are in its own view, once each; other threads that work meanwhile keep their block."""
    project(box)
    t, see = start(box, rows=60)
    # They work until the test has seen them beside the second try, which waits for them in turn.
    seen, over = os.path.join(box.root, "seen"), os.path.join(box.root, "over")
    until = lambda mark: f"for i in $(seq 600); do [ -e '{mark}' ] && break; sleep 0.1; done"
    jobs = [call("thread_spawn", task=scn(call("bash", command=until(seen)), say("over")), name=f"job-{n}") for n in (4, 5)]
    t.send(scn({"parallel": jobs}, say("They are on their way.")) + ENTER)
    see(r"2 threads .* 0 of 2")
    t.send(grind(box, "sleep 1; echo 60 > value.txt", f"{until(over)}; echo 80 > value.txt", patience=1) + ENTER)
    text = see(r"\n\S Grinding .*\n╰─● try 2 .*\n  100 ms → 60 ms .*\n(?:.*\n){4}\n2 threads  ░+  0 of 2 .*\n├─● job-4 .*\n╰─● job-5 .*\n\n▌", 40)
    assert len(re.findall(r"● try \d", text)) == 1 and len(re.findall(r"try 1\b", text[text.rindex("SCN>>"):])) == 1, text
    open(seen, "w").close()
    text = see(r"✓ 2 threads  2 of 2 .*\n╰─job-4  job-5 ", 15)
    open(over, "w").close()
    see(r"Done grinding\s+100 ms → 60 ms", 30)
    assert "3 threads" not in text and "4 threads" not in text, text
    end(t)
