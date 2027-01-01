"""Tests of the view with columns: the main chat, its threads, and where each message goes. Run by tests/e2e.py."""
import fcntl, json, os, pathlib, re, signal, struct, termios

from e2e import PIB, call, descendants, pids, say, scn, settings
from e2e_crew import ENTER, ESC, TAB, edit, end, start
from e2e_delusional import delusional
from e2e_grind import project
from e2e_projects import keep
from e2e_swarm import until
from vt import Term

UP, DOWN, RIGHT, LEFT = "\x1b[A", "\x1b[B", "\x1b[C", "\x1b[D"
PAGE_UP, PAGE_DOWN, END = "\x1b[5~", "\x1b[6~", "\x1b[F"
COLUMNS, MOVE = "\x0e", "\x12"
WIDE = {"cols": 150, "rows": 44}


def spawn(name, *steps, **more):
    return call("thread_spawn", name=name, task=scn(*steps), **more)


def view(box, *args, **size):
    """A terminal with the view open."""
    t, see = start(box, *args, **{**WIDE, **size})
    t.send(COLUMNS)
    see(r"Ctrl\+N closes")
    return t, see


def asked(box):
    """What each request to the model ended in: the last thing that a user or a thread said."""
    out = []
    for k in range(len(box.mock.requests())):
        said = [m for m in box.mock.body(k)["messages"] if m["role"] == "user"]
        out.append(json.dumps(said[-1]["content"], ensure_ascii=False) if said else "")
    return out


def test_columns_view(box):
    """The view has the chat and the threads, with what each one does; closing it leaves the screen as it was."""
    box.write("a.py", "one\ntwo\n")
    t, see = start(box, **WIDE)
    t.send("hello" + ENTER)
    see(r"\nnoted: hello")
    t.send("/columns" + ENTER)
    see(r"work  ● free, you can keep asking +│ Threads *\n[\s\S]*❯ hello [\s\S]*noted: hello[\s\S]*▌ Ask work for anything…[\s\S]*▌ to work, it chooses the thread ")
    t.send(scn(spawn("hero", edit("a.py", "two", "2\n3"), call("bash", command="sleep 3"), say("The hero is ready.")), say("It is on its way.")) + ENTER)
    # Where it went, right under it, and what the thread does beside.
    text = see(r"╰─● hero  new thread · Run sleep 3 +\ds[\s\S]*It is on its way\.")
    assert re.search(r"│ WORKING *\n.*│ ● hero +\S[\S ]* +\ds *\n.*│ │ Run sleep 3 *\n.*│ ╰─\+2 -1 · 1 file", text), text
    text = see(r"╰─✓ hero  answered in [\d.]+s[\s\S]*◆ hero  [\s\S]*The hero is ready\.")
    assert re.search(r"│ READY TO READ *\n.*│ ✓ hero ", text), text
    # Its report goes to the main session, whose words are told apart from the thread's.
    see(r"◆ work *│.*\n noted: Report from thread")
    t.send(COLUMNS)
    text = see(r" pib \d[\s\S]*\nnoted: hello[\s\S]*✓ hero [\s\S]*report of hero, for the main session[\s\S]*▌ to main ")
    assert "│" not in text and text.count("noted: hello") == 1, text
    t.send(COLUMNS)
    text = see(r"❯ hello [\s\S]*╰─✓ hero  answered in [\s\S]*The hero is ready\.[\s\S]*Ctrl\+N closes")
    end(t)
    text = t.screen.text()
    assert " pib 0." in text and "Threads" not in text and "Session saved" in text, text


def test_columns_at_files(box):
    """While the files of `@` are open the arrows are theirs, not the columns'."""
    box.write("src/shop/pay.ts", "one\n")
    t, see = view(box)
    t.send("see @")
    see(r"❯ ▸ src/ +1 file")
    t.send(RIGHT)
    see(r"▌ see @src/ [\s\S]*❯ ▸ shop/ +1 file")
    t.send(RIGHT)
    see(r"▌ see @src/shop/ [\s\S]*❯ λ pay\.ts +4B")
    t.send(LEFT)
    see(r"▌ see @src/ [\s\S]*❯ ▸ shop/ ")
    t.send(ENTER + "now")
    see(r"▌ see @src/shop/ now")
    t.send("\x15")
    end(t)


def test_columns_drop(box):
    """An image that is dropped reaches whoever gets the message: the main session, a thread or a new one."""
    from e2e import PNG
    from e2e_tui import drop
    shot = box.write("shot.png", PNG)
    t, see = view(box)
    seen = lambda what: [q["images"] for q in box.mock.requests() if what in (q.get("lastUser") or "")]
    t.send("first " + drop(shot))
    see(r"▌ first ▣ shot\.png [\s\S]*▣ shot\.png  image, \d+B · the model sees it")
    t.send(ENTER)
    see(r"noted: first")
    assert seen("first shot.png") == [1], seen("first shot.png")
    t.send(scn(spawn("hero", say("The hero is ready.")), say("On its way.")) + ENTER)
    see(r"The hero is ready\.[\s\S]*noted: Report from")
    t.send(TAB)
    see(r"▌ to a new thread ")
    t.send("second " + drop(shot) + ENTER)
    see(r"╰─✓ second [\s\S]*answered in")
    # The thread has the image of what was said before, and its own.
    assert seen("second shot.png") == [2], seen("second shot.png")
    t.send(TAB + TAB)
    see(r"▌ to (hero|second[^,]*), directly")
    t.send("third " + drop(shot) + ENTER)
    see(r"noted: third")
    assert seen("third shot.png")[0] in (1, 3), seen("third shot.png")
    end(t)


def test_columns_direct(box):
    """The user talks to a thread in its own chat. The main session is not woken, and gets a note with its next message."""
    t, see = view(box)
    t.send(scn(spawn("hero", say("The hero is ready.")), say("On its way.")) + ENTER)
    see(r"The hero is ready\.[\s\S]*noted: Report from")
    before = len(box.mock.requests())
    t.send(RIGHT)
    see(r"↑↓ choose")
    t.send(ENTER)
    text = see(r"work › hero  ✓ ready [\s\S]*work asked: [\s\S]*The hero is ready\.[\s\S]*▌ Write to hero…[\s\S]*▌ to hero, directly · work gets a note of what you agree here[\s\S]*Esc back to work")
    assert "READY TO READ" not in text and "IDLE" in text, text
    t.send("use a smaller image" + ENTER)
    see(r"❯ use a smaller image [\s\S]*noted: use a smaller image")
    t.pump(0.5)
    assert len(box.mock.requests()) == before + 1, asked(box)
    t.send(ESC)
    see(r"work  ● free[\s\S]*▌ to work, ")
    t.send("and now?" + ENTER)
    see(r"❯ and now\? [\s\S]*✓ work  answered in ")
    text = asked(box)[-1]
    assert "<pib-note>" in text and 'directly with thread \\"hero\\" (t1): use a smaller image' in text and "noted: use a smaller image" in text, text
    assert "<pib-" not in t.screen.text(), t.screen.text()
    # Only once.
    t.send("fine" + ENTER)
    see(r"noted: fine")
    assert "<pib-note>" not in asked(box)[-1]
    end(t)


def test_columns_failure(box):
    """A question that got an error was not answered, and the line under it says so. The next one may be."""
    settings(box, retry={"enabled": False})
    t, see = view(box)
    t.send(scn({"status": 400, "times": 9}) + ENTER)
    see(r"╰─✗ \S+  could not answer[\s\S]*Error: 400 ")
    t.send("and now?" + ENTER)
    see(r"╰─✓ \S+  answered in ")
    end(t)


def test_columns_notes(box):
    """What the main session has not been told when pib quits, it is told when the session goes on."""
    t, see = view(box)
    t.send(scn(spawn("hero", say("The hero is ready.")), say("On its way.")) + ENTER)
    see(r"The hero is ready\.[\s\S]*noted: Report from")
    t.send(RIGHT + ENTER)
    see(r"▌ Write to hero…")
    t.send("use a smaller image" + ENTER)
    see(r"noted: use a smaller image")
    end(t)
    t = box.term("-c", **WIDE)
    assert t.wait_for(r"/help|On its way")
    t.send("and now?" + ENTER)
    assert t.wait_for(r"noted: and now\?"), t.screen.text()
    text = asked(box)[-1]
    assert "<pib-note>" in text and "use a smaller image" in text, text
    assert "<pib-" not in t.screen.text(), t.screen.text()
    end(t)


def test_columns_notes_of_one_at_work(box):
    """Also what was said to a thread that had not finished when pib quit."""
    t, see = view(box)
    t.send(scn(spawn("hero", say("The hero is ready.")), say("On its way.")) + ENTER)
    see(r"The hero is ready\.[\s\S]*noted: Report from")
    t.send(RIGHT + ENTER)
    see(r"▌ Write to hero…")
    t.send("the small one " + scn(call("bash", command="sleep 30")) + ENTER)
    see(r"Run sleep 30")
    end(t)
    t = box.term("-c", **WIDE)
    assert t.wait_for(r"/help|On its way")
    t.send("and now?" + ENTER)
    assert t.wait_for(r"noted: and now\?"), t.screen.text()
    text = asked(box)[-1]
    assert "the small one" in text and "pib was closed before it was done" in text, text
    end(t)


def test_columns_recipient(box):
    """Tab changes who gets the message: a new thread, or one that is there. The limit of threads at once holds."""
    t, see = view(box, "--max-threads", "1")
    t.send("the code word is plum" + ENTER)
    see(r"noted: the code word")
    t.send(TAB)
    see(r"▌ Ask a new thread for anything…[\s\S]*▌ to a new thread ")
    t.send("look at the hero " + scn(call("bash", command="sleep 2.5"), say("One is over.")) + ENTER)
    see(r"╰─● look at the hero  new thread · Run sleep 2\.5[\s\S]*▌ to work, ")
    # It knows what was said before.
    assert "the code word is plum" in json.dumps(box.mock.body()["messages"])
    t.send(TAB + "count the old ones " + scn(say("Two is over.")) + ENTER)
    text = see(r"╰─◌ count the old ones  new thread · waits its turn")
    assert re.search(r"│ ◌ count the old ones", text), text
    # The answers, which start a line: the questions have the same words.
    see(r"\n One is over\.[\s\S]*\n Two is over\.", 15)
    assert len(re.findall(r"READY TO READ", t.screen.text())) == 1
    requests = len(box.mock.requests())
    t.send(TAB + TAB)
    see(r"▌ to (look at the hero|count the old ones), directly")
    t.send("thanks" + ENTER)
    see(r"❯ thanks [\s\S]*╰─✓ (look at the hero|count the old ones)  answered in [\s\S]*◆ (look at the hero|count the old ones)  thanks[\s\S]*noted: thanks")
    t.pump(0.5)
    assert len(box.mock.requests()) == requests + 1, asked(box)
    end(t)


def test_columns_move(box):
    """A question can go to someone else: its thread stops, and the line under it says who has it now."""
    t, see = view(box)
    t.send(scn(spawn("hero", call("bash", command="sleep 30")), say("On its way.")) + ENTER)
    see(r"╰─● hero  new thread · Run sleep 30[\s\S]*On its way")
    t.send(MOVE)
    see(r"Who takes [\s\S]*work +it chooses[\s\S]*A new thread")
    t.send(ENTER)
    # The new one gets the same words, so it does the same.
    see(r"╰─[●◌] (?!hero)\S+.*new thread · ")
    see(r"■ hero ")
    # What the main session has not read yet leaves its queue.
    t.send(scn(call("bash", command="sleep 3"), say("main is over")) + ENTER)
    see(r"work  ● working, you can keep asking")
    t.send("the first" + ENTER)
    see(r"❯ the first[\s\S]*reads it at its next step")
    t.send("the second" + ENTER)
    see(r"❯ the second[\s\S]*reads them at its next step")
    t.send(MOVE)
    see(r"Which question should someone else take\?[\s\S]*the second[\s\S]*the first")
    t.send(ENTER)
    see(r"Who takes \"the second\"")
    t.send(ENTER)
    see(r"❯ the second [\s\S]*╰─✓ the second  answered in [\s\S]*◆ the second  the second ", 15)
    see(r"noted: the first", 15)
    t.pump(1)
    texts = asked(box)
    assert not [q for q in texts if q.startswith('[{"type": "text", "text": "the second')], "only the thread gets it"
    assert any('"the first' in q for q in texts), texts
    end(t)


def test_columns_needs(box):
    """A thread that asks waits while the main session waits for its threads, then goes first, and one key answers it."""
    slow = scn(call("bash", command="sleep 5"), say("slow is over"))
    t, see = view(box)
    t.send(scn({"parallel": [spawn("pr", say("It is ready.\n\nMerge PR 2023?")), call("thread_spawn", name="slow", task=slow)]}, say("Both are on it.")) + ENTER)
    text = see(r"WORKING *\n.*\? pr +Merge PR 2023\?")
    assert "NEEDS YOU" not in text, text
    text = see(r"│ NEEDS YOU *\n.*│ \? pr +waits \ds *\n.*│ │ Merge PR 2023\? *\n.*│ ╰─y yes · n no · Enter talk to it", 20)
    t.send(RIGHT + "y")
    text = see(r"│ (READY TO READ|IDLE) *\n.*│ \S pr ")
    assert "NEEDS YOU" not in text, text
    see(r"◆ slow ", 15)
    said = "\n".join(asked(box))
    assert "Yes." in said, said
    end(t)


def test_columns_narrow(box):
    """A narrow window has the chat, and the threads come with a key. A new size draws it all again."""
    t, see = view(box, cols=90, rows=30)
    t.send(scn(spawn("hero", say("The hero is ready.")), say("On its way.")) + ENTER)
    # How many there are is said at the top. The words of the report are in the message too: they are no sign of its end.
    text = see(r"✓ 1( · \$[\d.]+)?\s*\n")
    assert "The hero is ready." in text and "Threads" not in text and "│" not in text, text
    assert re.search(r"✓ 1( · \$[\d.]+)?\s*$", text.split("\n")[0]), text
    t.send(RIGHT)
    text = see(r"Threads [\s\S]*✓ hero [\s\S]*Esc\s+back")
    assert "Ask work" not in text and "w hides" not in text, text
    t.send(ESC)
    see(r"▌ Ask work")
    for cols, rows in ((150, 40), (70, 20), (120, 50)):
        fcntl.ioctl(t.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        t.screen.rows, t.screen.cols = rows, cols
        os.kill(t.pid, signal.SIGWINCH)
        t.pump(0.8)
        lines = t.screen.text().split("\n")
        assert len(lines) <= rows and max(map(len, lines)) <= cols, t.screen.text()
        assert "The hero is ready." in t.screen.text() and ("Threads" in t.screen.text()) == (cols >= 100), t.screen.text()
    # Away and back, in a window with room for both.
    t.send(RIGHT + "w")
    t.pump(0.5)
    assert "Threads" not in t.screen.text() and "│" not in t.screen.text(), t.screen.text()
    t.send(RIGHT + "w")
    see(r"Threads")
    end(t)


def test_columns_scroll(box):
    """The chat scrolls with the keys and with the wheel, which a terminal turns into arrows, and stays where it is."""
    t, see = view(box, rows=24)
    t.send(scn(say("\n".join(f"- line {k} of the list" for k in range(60)))) + ENTER)
    see(r"line 59 of")
    assert "line 9 of" not in t.screen.text()
    t.send(PAGE_UP * 2)
    text = see(r"line 2\d of [\s\S]*↓ \d+ more lines below: End goes there")
    assert "line 59 of" not in text, text
    top = int(re.search(r"line (\d+) of", text)[1])
    t.send(UP * 3)
    see(rf"● free.*\n.*\n • line {top - 3} of|- line {top - 3} of|line {top - 3} of")
    t.send("more" + ENTER)
    # Sending goes to where the answer will be.
    text = see(r"noted: more")
    assert "more lines below" not in text, text
    t.send(PAGE_UP + END)
    t.pump(0.2)
    assert "more lines below" not in t.screen.text() and "\x1b[?1000h" not in t.raw.decode(errors="replace"), "the mouse is the terminal's"
    # What was sent before comes back with Ctrl and the arrow.
    t.send("\x1b[1;5A")
    see(r"▌ more ")
    t.send("\x03")
    end(t)


def test_columns_quiet(box):
    """Nothing is written while nothing changes, and no process stays."""
    t, see = view(box)
    t.send(scn(spawn("hero", say("The hero is ready.")), say("On its way.")) + ENTER)
    see(r"noted: Report from")
    t.pump(2)
    before = len(t.raw)
    t.pump(3)
    # Ages of less than a minute are said by the second only while something else changes.
    assert len(t.raw) == before, t.raw[before:]
    below = descendants(t.pid)
    end(t)
    assert not [p for p in below if os.path.exists(f"/proc/{p}")]


def test_columns_crash(box):
    """Even killed, pib leaves the terminal as it was: the screen, its lines and how it takes the keys."""
    script = f'echo before; "{PIB}"; code=$?; sleep 1; echo "ended $code"; read -r x; echo "got <$x>"'
    t = Term(["/bin/sh", "-c", script], env=box.env, cwd=box.work, rows=30, cols=120)
    box.terms.append(t)
    assert t.wait_for(r"/help")
    t.send("hello" + ENTER)
    assert t.wait_for(r"noted: hello")
    t.send(COLUMNS)
    assert t.wait_for(r"Threads")
    t.pump(0.5)
    children = descendants(t.pid)
    victim = next(p for p in children if os.popen(f"ps -o args= -p {p}").read().strip() == PIB)
    os.kill(victim, signal.SIGKILL)
    assert t.wait_for(r"ended 137"), t.screen.text()
    t.pump(0.8)
    t.send("abc" + ENTER)
    assert t.wait_for(r"got <abc>"), t.screen.text()
    text = t.screen.text()
    assert "before" in text and "noted: hello" in text and "Threads" not in text and "ended 137\nabc\ngot <abc>" in text, text
    assert t.close() == 0


def test_columns_typing(box):
    """What is typed while the view opens gets there: the terminal never stops giving keys as they come."""
    for k in range(12):
        t, see = start(box, **WIDE)
        t.send(COLUMNS, pause=0.01 + k * 0.004)
        t.send("typed", pause=0.1)
        see("▌ typed")
        t.send(ENTER)
        see("noted: typed", 4)
        end(t)


def test_columns_places(box):
    """The screens that open on top of the view come back to it, and so does the editor. The view stays from one leader to another."""
    editor = box.write("editor.sh", '#!/bin/sh\necho "written outside" > "$1"\n')
    os.chmod(editor, 0o755)
    box.env["VISUAL"] = editor
    t, see = view(box)
    t.send("hello" + ENTER)
    see(r"noted: hello")
    t.send("/help" + ENTER)
    see(r"/hotkeys[\s\S]*Ctrl\+N closes")
    t.send(LEFT)
    see(r"0 projects[\s\S]*New project[\s\S]*no project yet")
    t.send(ESC)
    see(r"▌ Ask work [\s\S]*Ctrl\+N closes")
    t.send("\x07")
    see(r"▌ written outside[\s\S]*Ctrl\+N closes")
    t.send("\x03" + "/leader docs" + ENTER)
    see(r"docs  ● free[\s\S]*1 \S.*│ 2 docs")
    t.send("\x1b1")
    see(r"❯ hello [\s\S]*noted: hello[\s\S]*Ctrl\+N closes")
    t.send("/new" + ENTER)
    text = see(r"New session")
    assert "noted: hello" not in text, text
    t.send(COLUMNS)
    text = see(r"New session[\s\S]*▌ to ")
    assert "Threads" not in text, text
    end(t)


test_columns_direct.sandbox = {"price": 0.001}


def test_columns_limit(box):
    """The spending limit counts for the threads that the user starts, and stops them."""
    t, see = view(box, "--max-cost", "0.02")
    t.send(TAB)
    t.send("say many words " + scn({"n": 60}, say("over")) + ENTER)
    see(r"spent|limit", 15)
    t.pump(0.5)
    t.send(TAB + "again" + ENTER)
    text = see(r"new[\s│]+limit[\s│]+for[\s│]+this[\s│]+run")
    assert text.count("new thread") <= 1 and "▌ again" in text, text
    end(t)


test_columns_limit.sandbox = {"price": 0.001}


def test_columns_and_effects(box):
    """The view has no effects. What is behind it comes back whole, with other colors in its branches and in another size."""
    settings(box, theme="dark")
    box.env["COLORTERM"] = "truecolor"
    jobs = [{"name": n, "task": scn(call("bash", command="sleep 9"), say("over"))} for n in ("north", "south", "west")]
    t, see = view(box, "--max-cost", "50")
    t.send("swarm it 3 " + scn(call("thread_swarm", agents=jobs), say("all over")) + ENTER)
    see(r"│ .*● north[\s\S]*● south[\s\S]*● west")
    # Closed before its effect would have ended: it began behind the view, so there is none.
    t.send("\x0e")
    block = r"\nswarm it .*0 of 3 .*\n├─● north .*Run sleep 9 .*\n├─● south .*Run sleep 9 .*\n╰─● west .*Run sleep 9 .*\n\n▌ "
    see(block, 1)
    for _ in range(8):
        t.pump(0.05)
        assert re.search(block, t.screen.text()), t.screen.text()
    t.send("\x0e")
    see(r"● north[\s\S]*● west")
    fcntl.ioctl(t.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 32, 112, 0, 0))
    t.screen.rows, t.screen.cols = 32, 112
    see(r"^.{30,}│ Threads[\s\S]*● north")
    # Only what changes is written: far less than the whole of it each time.
    before = len(t.raw)
    t.pump(2)
    assert 0 < len(t.raw) - before < 12000, len(t.raw) - before
    t.send("\x0e")
    see(block)
    see(r"✓ swarm it  3 of 3[\s\S]*all over", 15)
    end(t)


test_columns_and_effects.sandbox = {"price": 0.000001}


def test_columns_pause(box):
    """The spending limit is a pause in the view too: who is paused is said at each place, and Enter goes on."""
    quick = scn(say("quick is over"))
    slow = scn(call("bash", command="sleep 1"), *[call("bash", command=f"echo s{k} >>steps.txt") for k in range(4)], say("slow is over"))
    t, see = view(box, "--max-cost", "0.8")
    t.send(scn({"parallel": [call("thread_spawn", name="quick", task=quick), call("thread_spawn", name="slow", task=slow)]}, say("Both are on it.")) + ENTER)
    text = see(r"\$0\.\d+ of \$0\.80 used · Enter adds \$0\.80 and continues · /max-cost for another amount", 15)
    t.pump(0.5)
    text = t.screen.text()
    assert re.search(r"■ paused by the limit .*\$0\.\d+ of \$0\.80 +│ Threads +■ 1", text), text
    assert re.search(r"│ PAUSED *\n.*│ ■ slow +paused", text) and re.search(r"╰─■ slow  new thread · paused *│", text), text
    asked_before, before = len(box.mock.requests()), len(t.raw)
    t.pump(1.5)
    assert len(box.mock.requests()) == asked_before and len(t.raw) == before, "something went on by itself"
    # The chat of the one that is paused says it too.
    t.send(RIGHT + ENTER)
    see(r"work › \S+  (■ paused by the limit|✓ ready)")
    t.send(ESC)
    see(r"▌ Ask work")
    t.send(ENTER)
    see(r"The limit is \$1\.60 now · 1 paused thread")
    text = see(r"✓ slow  answered in [\s\S]*◆ slow [\s\S]*slow is over", 15)
    assert "PAUSED" not in text and "used · Enter" not in text, text
    steps = box.read("steps.txt").split()
    # The pause may cut a command short. Its agent is told so, and the scripted one doesn't repeat it.
    cut = "".join(p.read_text() for p in pathlib.Path(box.root).rglob("*_t*.jsonl")).count("Command aborted")
    assert len(steps) == len(set(steps)) and len({"s0", "s1", "s2", "s3"} - set(steps)) <= cut, (steps, cut)
    end(t)


test_columns_pause.sandbox = {"price": 0.1}


def test_columns_project_limit(box):
    """The top of the view says what the project may spend when that is the limit that comes first."""
    keep(box, {"name": "Shop", "folder": box.work, "maxCost": 1})
    t, see = view(box, "--max-cost", "50")
    t.send(scn(*[call("bash", command=f"echo s{k}") for k in range(12)], say("all is over")) + ENTER)
    text = see(r"\$1\.\d0 of \$1 for Shop used · Enter adds \$1 and continues", 15)
    assert re.search(r"Shop  ■ paused by the limit .*\$1\.\d0 of \$1 +│ Threads", text), text
    t.pump(0.5)
    t.send(ENTER)
    see(r"The limit of Shop is \$2 for this run[\s\S]*all is over", 15)
    assert re.search(r"Shop  ● free.*\$1\.\d0 of \$2 +│", t.screen.text()), t.screen.text()
    end(t)


test_columns_project_limit.sandbox = {"price": 0.1}


def test_columns_stage(box):
    """`delusional` in the view: its stages stay in the chat, with a row for each agent, and the column says so."""
    project(box)
    marker = f"sleep 73.{box.mock.port}"
    t, see = view(box, "--max-cost", "90", rows=60)
    t.send(delusional(box, builders=["echo 20 > value.txt"], doubters=[marker]) + ENTER)
    until("the stage", lambda: t.pump(0.05) and False or pids("^" + marker.replace(".", r"\.") + "$"), 30)
    text = see(r"Doubting what works .*\n.*╰─\S idea 1 ")
    assert re.search(r"│ 1 agent of delusional: it is in the main", text) and "None yet" not in text and "WORKING" not in text, text
    t.send("/max-cost 0.0001" + ENTER)
    text = see(r"Doubting what works .*■ 1 paused[\s\S]*/stop delusional ends it with what was found")
    assert re.search(r"■ paused by the limit", text.split("\n")[0]), text
    t.send("/stop delusional" + ENTER)
    see(r"(survived|kept|worked)", 15)
    end(t)


test_columns_stage.sandbox = {"price": 0.0001}


def test_columns_btw(box):
    """A side question is answered while the session works, in both screens, and leaves nothing in the conversation."""
    for open_first in (False, True):
        t, see = start(box, **WIDE)
        if open_first:
            t.send(COLUMNS)
            see(r"Ctrl\+N closes")
        t.send("work " + scn(call("bash", command="sleep 2"), say("main is over"), say("and still knows nothing")) + ENTER)
        see(r"Run sleep 2")
        t.send("/btw which port is it" + ENTER)
        text = see(r"by the way  which port is it[\s\S]*noted: which port is it[\s\S]*╰─not in the conversation")
        assert "Run sleep 2  2" not in text, "it waits for nobody\n" + text
        see(r"\n ?main is over")
        t.send("go on" + ENTER)
        see(r"noted: go on")
        assert "which port" not in json.dumps(box.mock.body()["messages"]), box.mock.body()
        if open_first:
            t.send(COLUMNS)
            see(r"▌ Ask for anything")
        end(t)
    kept = json.dumps(box.sessions())
    assert "which port" not in kept and "go on" in kept, kept
