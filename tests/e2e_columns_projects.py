"""Tests of the projects at the left of the view with columns. Run by tests/e2e.py."""
import fcntl, os, re, signal, struct, termios, time

from e2e import call, pids, say, scn
from e2e_columns import DOWN, LEFT, RIGHT, UP, spawn, view
from e2e_crew import ENTER, ESC, TAB, end
from e2e_projects import folder, git, keep, listed, talk, until




def side(t):
    """The column of the projects, or "" when it is not there."""
    lines = t.screen.text().split("\n")
    if not re.match(r" ?◆ pib +\d+ project", lines[0]):
        return ""
    edge = lines[0].find("│")
    return "\n".join(line[:edge if edge > 0 else None].rstrip() for line in lines)


def shows(t, pattern, seconds=10):
    """Waits for something in the column of the projects."""
    until(t, lambda: re.search(pattern, side(t)), seconds)
    return side(t)


def three(box, *more):
    """Three projects: the folder pib starts in, one with changes and chats, and an empty one."""
    shop, docs = folder(box, "work/shop", "drafts", "git@github.com:acme/shop.git"), folder(box, "work/docs")
    box.write("notes.txt", "one\n2\nthree\nfour\n", shop)
    box.write("new.txt", "x\n", shop)
    talk(box, shop, "older chat", 2 * 86400)
    talk(box, shop, "newest chat", 3600)
    keep(box, {"name": "Web", "folder": box.work}, {"name": "Shop", "folder": shop}, {"name": "Docs", "folder": docs}, *more)
    return shop, docs


def test_columns_projects_list(box):
    """With several projects they are at the left by themselves: how each one is, and under the chosen one what changed and its chats."""
    three(box)
    t, see = view(box)
    text = shows(t, r"◆ pib +3 projects\n\n \+ New project +n\n / Search +/\n\n Web\n [\s\S]*╰─Main chat +new\n\n Shop +quiet 1h\n ╰─~/work/shop · drafts\n\n Docs\n ╰─~/work/docs · main")
    lines = t.screen.text().split("\n")
    assert [m.start() for m in re.finditer("│", lines[1])] == [31, 103], lines[1]
    assert "older chat" not in text and "leader" not in t.screen.text().lower(), t.screen.text()
    t.send(LEFT + DOWN)
    shows(t, r"Shop +quiet 1h\n │ ~/work/shop · drafts\n │ \+2 −1 1 new · shop\n ├─Main chat +1h\n ╰─older chat <<SCN.* 2d[\s\S]*↑↓ choose · Enter opens it\n Tab its chats · / search\n n new · e edit · x remove\n w hides this · Esc back")
    # Looking for one, by its folder, branch or repository too.
    t.send("/drafts")
    shows(t, r" / drafts\n\n Shop[\s\S]*Esc ends the search")
    assert " Docs" not in side(t) and "Web" not in side(t), side(t)
    t.send(ESC)
    shows(t, r" / Search[\s\S]*Web[\s\S]*Shop[\s\S]*Docs")
    # Away and back, and the chat takes the room.
    t.send("w")
    until(t, lambda: not side(t) and "Threads" in t.screen.text())
    t.send(LEFT)
    shows(t, r"w keeps this")
    t.send("w")
    shows(t, r"Shop")
    end(t)


def test_columns_projects_one(box):
    """With one project the view has two columns, and the left arrow brings the third."""
    keep(box, {"name": "Web", "folder": box.work})
    t, see = view(box)
    see(r" Web  ● free, you can keep asking +│ Threads")
    t.pump(0.5)
    assert not side(t), t.screen.text()
    t.send(LEFT)
    text = shows(t, r"◆ pib +1 project\n[\s\S]*Web\n[\s\S]*Main chat")
    assert "hides this" not in text and "Threads" in t.screen.text(), text
    t.send(RIGHT)
    until(t, lambda: not side(t))
    # A second one makes the column stay.
    keep(box, {"name": "Web", "folder": box.work}, {"name": "Docs", "folder": folder(box, "docs")})
    shows(t, r"2 projects[\s\S]*Docs")
    end(t)


def test_columns_projects_switch(box):
    """Another project comes to the middle with its threads, and the one that is left goes on working. What it needs is seen from anywhere."""
    three(box)
    t, see = view(box)
    t.send("first " + scn(spawn("hero", call("bash", command="echo once >>steps.txt; sleep 2"), say("The hero is ready.\n\nMerge it?")), say("On its way.")) + ENTER)
    see(r"╰─● hero  new thread")
    shows(t, r"Web +● 1")
    t.send(LEFT + DOWN + ENTER)
    text = see(r"│ Shop  ● free, you can keep asking [\s\S]*answer to newest chat[\s\S]*▌ Ask Shop for anything")
    assert "hero" not in text and "older chat" not in side(t).split("Main chat")[0], text
    shows(t, r"Web +● 1\n ╰─\S+[\s\S]*Shop\n │")
    assert "leader" not in text.lower() and "2 Shop" not in text, text
    t.send(scn(spawn("cart", say("The cart is ready.")), say("cart is on it.")) + ENTER)
    see(r"◆ cart [\s\S]*The cart is ready\.")
    assert re.search(r"│ READY TO READ *\n.*│ ✓ cart ", t.screen.text()), t.screen.text()
    shows(t, r"Web +\? 1")
    # Back: what happened meanwhile is there, and it was done once.
    t.send(LEFT + UP + ENTER)
    text = see(r"│ Web  ● free[\s\S]*❯ first [\s\S]*╰─\? hero  asks something[\s\S]*\? hero [\s\S]*Merge it\?")
    assert "cart" not in text and re.search(r"│ NEEDS YOU *\n.*│ \? hero ", text), text
    assert box.read("steps.txt") == "once\n"
    shows(t, r"Web +\? 1[\s\S]*Shop +quiet\n")
    # Each one has its own words in the box.
    t.send("half a thought")
    see(r"▌ half a thought")
    t.send("\x1b2")
    see(r"│ Shop  ●[\s\S]*▌ Ask Shop")
    t.send("\x1b1")
    see(r"▌ half a thought")
    end(t)


def test_columns_projects_folded(box):
    """With less room the projects go first and then the threads. A line under the box tells of the others, and a key brings each column back."""
    three(box)
    t, see = view(box, cols=110, rows=36)
    t.send(scn(call("bash", command="sleep 1"), say("Dollars or euros?")) + ENTER)
    see(r"Run sleep 1")
    assert not side(t) and "Threads" in t.screen.text(), t.screen.text()
    t.send(LEFT + DOWN * 2 + ENTER)
    see(r" Docs  ● free")
    see(r" 1 Web \? 1 +│ 2 Docs ")
    t.send(LEFT)
    text = shows(t, r"Web +\? 1\n[\s\S]*Docs\n │")
    assert "Threads" not in t.screen.text() and "Ask Docs" in t.screen.text() and "2 Docs" not in t.screen.text(), t.screen.text()
    t.send(ESC)
    until(t, lambda: not side(t) and "Threads" in t.screen.text())
    # One column at a time, and any size fits.
    t.send(LEFT)
    for cols, rows in ((80, 30), (60, 14), (30, 10), (136, 30), (135, 30), (150, 24), (99, 40)):
        fcntl.ioctl(t.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
        t.screen.rows, t.screen.cols = rows, cols
        os.kill(t.pid, signal.SIGWINCH)
        t.pump(0.6)
        lines = t.screen.text().split("\n")
        assert len(lines) <= rows and max(map(len, lines)) <= cols and side(t), t.screen.text()
        assert ("Ask Docs" in t.screen.text()) == (cols >= 100), t.screen.text()
    t.send(ENTER)
    see(r"▌ Ask Docs")
    end(t)


def test_columns_projects_make(box):
    """A project is made, changed and taken off the list from the view, which is there again after each question."""
    shop, docs = three(box)
    api = folder(box, "work/api")
    box.write("AGENTS.md", "Always speak of the api.", api)
    t, see = view(box)
    t.send(LEFT + "n")
    see(r"^ New project\n[\s\S]*▌Name")
    t.send(ESC)
    shows(t, r"3 projects")
    t.send("n")
    see(r"^ New project\n[\s\S]*▌Name")
    t.send("Api" + TAB + "\x15~/work/api")
    see(r"You never opened this folder")
    t.send(ENTER)
    see(r"Do you trust this folder\?")
    t.send("1")
    # It opens at once, and the others stay where they were.
    see(r"│ Api  ● free[\s\S]*▌ Ask Api for anything")
    shows(t, r"4 projects[\s\S]*Api\n │ ~/work/api · main[\s\S]*Web[\s\S]*Shop[\s\S]*Docs")
    t.send(LEFT + "e")
    see(r"^ Change Api[\s\S]*▌Name +Api")
    t.send("\x15Server" + ENTER)
    see(r"Saved Server")
    shows(t, r"Server")
    t.send("x")
    see(r"Take Server off the list\?")
    t.send("1")
    see(r"Server is off the list")
    # Its chat is still open, so it is still there: without a name of its own.
    shows(t, r"3 projects[\s\S]*Docs[\s\S]*\n api\n │ ~/work/api · main\n ╰─no project yet|3 projects[\s\S]*Docs[\s\S]*\n api\n │ ~/work/api\n ╰─no project yet")
    assert [p["name"] for p in listed(box)].count("Server") == 0 and os.path.exists(api + "/notes.txt")
    end(t)


def test_columns_projects_loose(box):
    """A chat in a folder that is no project is in the column too: it can be opened, made a project or closed."""
    three(box)
    lab = folder(box, "lab")
    t, see = view(box)
    t.send("/leader ~/lab" + ENTER)
    see(r"│ lab  ● free")
    shows(t, r"3 projects[\s\S]*Docs[\s\S]*\n lab\n │ ~/lab\n ╰─no project yet")
    t.send(scn(call("bash", command="sleep 1.5"), say("The lab is ready.")) + ENTER)
    see(r"Run sleep 1\.5")
    t.send(LEFT + UP * 3 + ENTER)
    see(r"│ Web  ● free")
    shows(t, r"\n lab +● 1")
    t.send(LEFT + UP + "x")
    shows(t, r"still at work: go")
    shows(t, r"\n lab +✓ 1")
    t.send("e")
    see(r"^ New project\n[\s\S]*Folder +~/lab")
    t.send(ENTER)
    see(r"│ lab  ● free[\s\S]*The lab is ready\.")
    shows(t, r"4 projects[\s\S]*Main chat")
    # Another one in the same folder is one more chat of the project.
    t.send("/leader notes" + ENTER)
    see(r"│ notes  ● free")
    shows(t, r"4 projects[\s\S]*├─Main chat +(now|1m)\n ╰─notes +new")
    t.send(LEFT + TAB + ENTER)
    see(r"│ lab  ● free[\s\S]*The lab is ready\.")
    t.send("/close" + ENTER)
    until(t, lambda: "lab  ●" not in t.screen.text().split("\n")[0])
    end(t)


def test_columns_projects_chats(box):
    """An older chat of a project opens next to the main one."""
    three(box)
    t, see = view(box)
    t.send(LEFT + DOWN)
    shows(t, r"├─Main chat +1h\n ╰─older chat")
    t.send(TAB + DOWN + ENTER)
    see(r"│ Shop  ● free[\s\S]*answer to older chat")
    # It is the only one open there, so it is the main one now.
    shows(t, r"Shop\n │ [\s\S]*├─Main chat +2d\n ╰─newest chat")
    t.send(LEFT + TAB + DOWN + ENTER)
    see(r"answer to newest chat")
    shows(t, r"├─Main chat +2d\n ╰─newest chat")
    t.send(scn(say("still the newest")) + ENTER)
    see(r"still the newest")
    t.send(LEFT + TAB + ENTER)
    text = see(r"answer to older chat")
    assert "still the newest" not in text, text
    end(t)


def test_columns_projects_paused(box):
    """A project that its limit holds says so from any other."""
    docs = folder(box, "docs")
    keep(box, {"name": "Web", "folder": box.work, "maxCost": 1}, {"name": "Docs", "folder": docs})
    t, see = view(box)
    t.send(scn(call("bash", command="sleep 1"), *[call("bash", command=f"echo s{k} >>steps.txt") for k in range(12)], say("all is over")) + ENTER)
    see(r"Run sleep 1")
    t.send(LEFT + DOWN + ENTER)
    see(r"│ Docs  ● free")
    shows(t, r"Web +■ 1")
    t.send(LEFT + UP)
    shows(t, r"Web +■ 1\n[\s\S]*\$1\.\d0 of \$1")
    t.send(ENTER)
    see(r"│ Web  ■ paused by the limit[\s\S]*for Web used · Enter adds \$1")
    t.pump(0.5)
    t.send(ENTER)
    see(r"all is over", 15)
    assert "■" not in side(t), side(t)
    end(t)


test_columns_projects_paused.sandbox = {"price": 0.1}


def test_columns_projects_quiet(box):
    """Nothing is drawn while nothing changes, and git asks nothing while nobody looks. Coming back brings what changed."""
    shop, docs = three(box)
    tools = os.path.join(box.root, "tools")
    real = os.popen("command -v git").read().strip()
    os.chmod(box.write("git", f'#!/bin/sh\necho x >> {box.root}/runs\nexec {real} "$@"\n', tools), 0o755)
    box.env["PATH"] = tools + ":" + box.env["PATH"]
    runs = lambda: len(open(box.root + "/runs").readlines())
    t, see = view(box)
    shows(t, r"Shop +quiet 1h\n ╰─~/work/shop · drafts")
    t.pump(1.5)
    before, asked = len(t.raw), runs()
    t.pump(7)
    # What nobody works on and nobody has chosen is asked about each minute.
    assert len(t.raw) == before and runs() == asked, (runs() - asked, t.raw[before:])
    t.send(LEFT + DOWN)
    shows(t, r"\+2 −1 1 new")
    # Every five seconds, and less often where git is slow, as it is on a busy machine.
    until(t, lambda: runs() > asked, 30)
    t.pump(1)
    t.send("\x1b[O")
    t.pump(0.5)
    before, asked = len(t.raw), runs()
    box.write("notes.txt", "one\n2\nthree\nfour\nfive\n", shop)
    t.pump(7)
    assert len(t.raw) == before and runs() == asked, (runs() - asked, t.raw[before:])
    t.send("\x1b[I")
    shows(t, r"\+3 −1 1 new", 3)
    # Closing the view ends it too.
    t.send(ESC)
    t.pump(0.3)
    t.send("\x0e")
    see(r" pib \d")
    t.pump(0.5)
    asked = runs()
    t.pump(6)
    assert runs() == asked
    end(t)
