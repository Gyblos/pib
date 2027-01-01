"""Tests of projects: the list, the form and opening them. Run by tests/e2e.py."""
import json, os, re, stat, subprocess, sys, time

from e2e import call, pids, results, say, scn
from e2e_leaders import do, end, start

UP, DOWN, RIGHT, ESC = "\x1b[A", "\x1b[B", "\x1b[C", "\x1b"
NEW, EDIT, REMOVE = "\x0e", "\x12", "\x04"


def git(folder, *args, env=None):
    who = ["-c", "user.name=t", "-c", "user.email=t@example.com"]
    subprocess.run(["git", *who, *args], cwd=folder, env=env, check=True, capture_output=True)


def folder(box, name, branch="main", remote=""):
    """A repository in the home folder, with one commit."""
    path = os.path.join(box.root, "home", name)
    os.makedirs(path)
    git(path, "init", "-q", "-b", branch, env=box.env)
    box.write("notes.txt", "one\ntwo\nthree\n", path)
    git(path, "add", ".", env=box.env)
    git(path, "commit", "-qm", "start", env=box.env)
    if remote:
        git(path, "remote", "add", "origin", remote, env=box.env)
    return path


def talk(box, place, text, age=0):
    """A chat in `place`, last used `age` seconds ago. Returns its file."""
    work, box.work = box.work, place
    box.pib("-p", f"{text} {scn(say('answer to ' + text))}")
    box.work = work
    found = [os.path.join(d, f) for d, _, files in os.walk(box.agent + "/sessions") for f in files]
    path = max(found, key=os.path.getmtime)
    os.utime(path, (time.time() - age,) * 2)
    return path


def listed(box):
    with open(os.path.join(box.agent, "projects.json")) as f:
        return json.load(f)["projects"]


def keep(box, *projects):
    """Writes the list as pib would; the first one was opened last."""
    now = int(time.time() * 1000)
    out = [{"id": f"{k:08x}", "opened": now - k * 1000, **p} for k, p in enumerate(projects)]
    box.write("projects.json", {"projects": out}, box.agent)


def row(t, name):
    """The line of a project, without the mark of the chosen one."""
    for line in t.screen.text().split("\n"):
        if re.match(rf"[ ❯]+{re.escape(name)} ", line):
            return line
    return ""


def until(t, test, seconds=10):
    end_at = time.time() + seconds
    while not test() and time.time() < end_at:
        t.pump(0.05)
    assert test(), t.screen.text()


def test_projects_first(box):
    """Nothing is a project by itself; the form offers folders, and opening goes on with the last chat."""
    shop = folder(box, "work/shop", "drafts", "git@github.com:acme/shop.git")
    folder(box, "work/shoes")
    talk(box, shop, "older chat", 7200)
    talk(box, shop, "newest chat", 3600)
    t = start(box)
    do(t, "/projects\r", r"There are none yet[\s\S]*nothing becomes a project by itself")
    assert not os.path.exists(box.agent + "/projects.json")
    do(t, "\r", r"New project[\s\S]*Name +work\s[\s\S]*Folder")
    # The folder with chats is offered, and then those that are there.
    do(t, "\t\x15", r"~/work/shop +git · drafts · github\.com/acme/shop · used 1h ago")
    do(t, "~/work/sho", r"~/work/shoes +git · main[\s\S]*~/work/shop +git · drafts · github\.com/acme/shop")
    do(t, DOWN + DOWN, r"❯ ~/work/shop")
    do(t, "\r", r"Name +shop\s[\s\S]*▌Folder +~/work/shop\s")
    do(t, "\r", r"newest chat[\s\S]*answer to newest chat[\s\S]*2 shop")
    assert "older chat" not in t.screen.text()
    one = listed(box)[0]
    assert (one["name"], one["folder"]) == ("shop", shop), one
    assert stat.S_IMODE(os.stat(box.agent + "/projects.json").st_mode) == 0o600
    # It goes on: what is asked now is in the same session.
    do(t, scn(say("third answer")) + "\r", r"third answer\s*\n")
    assert box.mock.requests()[-1]["messages"] == 3
    # An older one opens next to it, and opening the project goes to its leader.
    do(t, "/projects\r", r"❯ shop[\s\S]*newest chat[\s\S]*leader 2[\s\S]*older chat[\s\S]*2h")
    do(t, RIGHT + DOWN, r"❯ \S+ older chat")
    do(t, "\r", r"answer to older chat[\s\S]*3 ")
    do(t, "/project shop\r", r"▌[\s\S]*3 ")
    assert "3 " in t.screen.text(1)
    t.send("\x1b1", 0.3)
    do(t, "/project shop\r", r"third answer\s*\n")
    end(t)


def test_projects_states(box):
    """The list says what each leader does, and what changed in its folder."""
    names = ["asks", "works", "ends", "fails", "still"]
    for name in names:
        folder(box, name)
    box.write("notes.txt", "one\n2\nthree\nfour\n", os.path.join(box.root, "home/asks"))
    box.write("new.txt", "x\n", os.path.join(box.root, "home/asks"))
    talk(box, os.path.join(box.root, "home/still"), "some old chat", 3 * 86400)
    keep(box, *({"name": n.capitalize(), "folder": os.path.join(box.root, "home", n)} for n in names))
    t = start(box)
    do(t, "/projects\r", r"Asks +~/asks · main +\+2 −1 1 new +no chats yet")
    do(t, "", r"Still +~/still · main +quiet 3d")
    assert "some old chat" not in t.screen.text(), "the chats of a project that is not the chosen one"
    do(t, "\r", r"2 Asks")
    t.send(scn(call("bash", command="sleep 0.3"), say("Dollars or euros?")) + "\r")
    do(t, "/project works\r", r"3 Works")
    t.send(scn(call("bash", command="sleep 60")) + "\r")
    do(t, "/project ends\r", r"4 Ends")
    t.send(scn(call("bash", command="sleep 0.3"), say("It is done.")) + "\r")
    do(t, "/project fails\r", r"5 Fails")
    t.send(scn(call("bash", command="sleep 0.3"), {"status": 400, "times": 99}) + "\r")
    t.send("\x1b1")
    do(t, "/projects\r", r"1 needs you · 1 working")
    until(t, lambda: "✗ failed" in row(t, "Fails") and "✓ ready" in row(t, "Ends"))
    assert "? needs you" in row(t, "Asks") and "● 1 working" in row(t, "Works") and "quiet 3d" in row(t, "Still")
    # Changes are counted again while one looks at them.
    do(t, "still", r"❯ Still[\s\S]*some old chat[\s\S]*3d")
    assert "Works" not in t.screen.text()
    box.write("notes.txt", "", os.path.join(box.root, "home/still"))
    # They wait longer when git is slow: 40 times what it took, and 5 seconds.
    until(t, lambda: "+0 −3" in row(t, "Still"), 40)
    do(t, ESC, r"Works[\s\S]*Still|Still[\s\S]*Works")
    # The one that asks is seen, and then it is quiet.
    do(t, "asks\r", r"Dollars or euros\?")
    do(t, "/projects\r", r"❯ Asks .*you are here")
    do(t, ESC, r"Dollars or euros\?")
    t.close(0)


test_projects_states.sandbox = {"settings": {"retry": {"enabled": False}}}


def test_projects_change(box):
    """Name, folder, model and limit can change, and leaving the list deletes nothing."""
    shop, moved = folder(box, "shop"), folder(box, "moved")
    chat = talk(box, shop, "first words", 60)
    keep(box, {"name": "Shop", "folder": shop, "note": "kept"}, {"name": "Other", "folder": box.work})
    t = start(box)
    do(t, "/project rename shop\r", r"Change Shop[\s\S]*▌Name +Shop")
    do(t, "\x15other\r", r"already a project called Other")
    do(t, "\x15My shop\r", r"Saved My shop")
    assert [p["name"] for p in listed(box) if p.get("note") == "kept"] == ["My shop"]
    do(t, "/projects\r", r"My shop")
    do(t, "my shop", r"❯ My shop")
    do(t, EDIT + "\t\x15~/nowhere\r", r"There is no folder ~/nowhere")
    do(t, "\x15~/moved", r"Its 1 chat belong[s]? to ~/shop and stay")
    do(t, "\r", r"❯ My shop +~/moved")
    assert os.path.exists(chat)
    do(t, EDIT + "\t\tno-such-model\r", r"✗ [\s\S]*no-such-model")
    do(t, "\x15mockthr/mock-model", r"mockthr/mock-model")
    do(t, "\t\t-3\r", r"✗ [\s\S]*limit")
    do(t, "\x152\r", r"needs\s+the\s+price\s+of")
    do(t, "\x15\r", r"❯ My shop[\s\S]*mock-model")
    kept = [p for p in listed(box) if p["name"] == "My shop"][0]
    assert kept["folder"] == moved and kept["model"] == "mockthr/mock-model" and "maxCost" not in kept, kept
    do(t, REMOVE, r"Take My shop off the list\?[\s\S]*folder ~/moved\s+and\s+its\s+chats\s+stay[\s\S]*❯ 2 +Keep it")
    do(t, "\r", r"❯ My shop")
    do(t, REMOVE + "1", r"❯ my shop\s(?![\s\S]*My shop)")
    assert [p["name"] for p in listed(box)] == ["Other"]
    assert os.path.exists(moved + "/notes.txt") and os.path.exists(chat)
    do(t, ESC + ESC, r"Ask for anything")
    do(t, "/project remove\r", r"Take Other off")
    do(t, "1", r"Other is off the list\. Its folder and its\s+chats are where they were")
    do(t, "/project edit\r", r"This folder is no project")
    do(t, "/project nothing\r", r"There is no project \"nothing\"")
    end(t)


def test_projects_trust(box):
    """A folder that brings instructions is asked about before anything of it is followed."""
    api = folder(box, "api")
    box.write("AGENTS.md", "Always speak of the api.", api)
    t = start(box)
    do(t, "/project new Api ~/api\r", r"You never opened this folder")
    do(t, "\r", r"Do you trust this folder\?[\s\S]*AGENTS\.md[\s\S]*1 +Leave those files out, this time only\s")
    do(t, ESC, r"Ask for anything")
    assert "2 Api" not in t.screen.text() and not os.path.exists(box.agent + "/trust.json")
    do(t, "/project api\r", r"Do you trust")
    do(t, "4", r"2 Api")
    do(t, scn(say("hello")) + "\r", r"hello\s*\n")
    assert "speak of the api" not in box.mock.system()
    assert json.loads(open(box.agent + "/trust.json").read())[api] is False
    os.remove(box.agent + "/trust.json")
    do(t, "/close\r", r"Closed Api")
    do(t, "/project api\r", r"Do you trust")
    do(t, DOWN * 2 + "\r", r"2 Api[\s\S]*▌|▌[\s\S]*2 Api")
    do(t, scn(say("welcome")) + "\r", r"welcome\s*\n")
    assert "speak of the api" in box.mock.system() and not os.path.exists(box.agent + "/trust.json")
    end(t)


def test_projects_own_model(box):
    """The model of a project is for its new chats, however pib starts there."""
    keep(box, {"name": "Here", "folder": box.work, "model": "mockthr/mock-model"})
    t = start(box)
    assert t.wait_for(r"mockthr/mock-model", 5), t.screen.text()
    do(t, "/model mock/mock-model\r", r"▌ mock/mock-model")
    do(t, scn(say("kept")) + "\r", r"kept\s*\n")
    end(t)
    # A chat that goes on keeps its own, and so does what was asked for in this run.
    t = start(box, "-c")
    assert t.wait_for(r"▌ mock/mock-model", 10), t.screen.text()
    end(t)
    t = start(box, "--model", "mock/mock-model")
    assert t.wait_for(r"▌ mock/mock-model", 5), t.screen.text()
    end(t)


def test_projects_own_limit(box):
    """The limit of a project counts all its leaders, closed ones too, and no other folder."""
    api = folder(box, "api")
    keep(box, {"name": "Here", "folder": box.work, "maxCost": 5}, {"name": "Api", "folder": api})
    t = start(box)
    do(t, scn(say("one two three")) + "\r", r"one two three\s*\n")
    assert t.wait_for(r"\$1\.00 of \$5", 5), t.screen.text()
    do(t, "/leader more\r", r"2 more")
    assert t.wait_for(r"\$1\.00 of \$5", 5), t.screen.text()
    do(t, "/close\r", r"Closed more")
    do(t, scn(*[call("bash", command=f"echo step{n}") for n in range(9)], say("unreached")) + "\r",
       r"Spending limit of Here[\s\S]*/project edit")
    assert "step2" in results(box.mock.requests()) and "step4" not in results(box.mock.requests())
    do(t, "/projects\r", r"\$5\.00 of \$5")
    do(t, ESC, r"Ask for anything")
    # Another project has nothing to do with it.
    do(t, "/project api\r", r"2 Api")
    do(t, scn(say("one two three four five six seven")) + "\r", r"six seven\s*\n")
    # More room, and the first goes on.
    do(t, "\x1b1", r"Spending limit of Here")
    do(t, "/project edit here\r\t\t\t\t", r"▌Limit +5")
    do(t, "\x1530\r", r"Saved Here")
    do(t, scn(say("on again")) + "\r", r"on again\s*\n")
    end(t)


test_projects_own_limit.sandbox = {"price": 1.0}


def test_projects_limit_goes_on(box):
    """The limit of a project is a pause too: Enter raises that one, for all its leaders, and no other."""
    keep(box, {"name": "Here", "folder": box.work, "maxCost": 1}, {"name": "Api", "folder": folder(box, "api")})
    t = start(box, "--max-cost", "50", cols=120)
    step = lambda name: call("bash", command=f"echo {name} >>steps.txt")
    # This one waits for its own command while the other spends the money.
    do(t, scn(call("bash", command="sleep 2.5"), step("first"), say("the first is over")) + "\r", r"sleep 2\.5")
    do(t, "/leader more\r", r"2 more")
    do(t, scn(*[step(f"s{n}") for n in range(9)], say("the second is over")) + "\r", r"\$0\.\d+ of the \$1 for Here is spent\. At the limit its\s+leaders pause")
    assert t.wait_for(r"Spending limit of Here reached: \$1\.\d0 of \$1\.\s[\s\S]*Nothing is\s+lost[\s\S]*you\s+gave\s+the\s+project", 10), t.screen.text()
    assert t.wait_for(r"\$1\.\d0 of \$1 for Here used · Enter adds \$1 and continues · /project edit for another amount", 5), t.screen.text()
    # The limit of the run has room, and more of it changes nothing.
    before = len(box.mock.requests())
    do(t, "/max-cost 60\r", r"of a limit of \$60\. Here: \$1\.\d0 of its own limit of \$1")
    do(t, "and now?\r", r"Spending limit of Here reached[\s\S]*Enter in an empty\s+box\s+adds\s+\$1\s+and\s+continues,\s+/project\s+edit")
    t.send("\x03")
    assert re.search(r"1 Here ■ │ 2 more", t.screen.text()), t.screen.text()
    do(t, "\x1b1", r"for Here used · Enter adds \$1")
    t.pump(0.5)
    assert len(box.mock.requests()) == before, "something went on by itself"
    # From the other leader, which did not spend it.
    do(t, "\r", r"The limit of Here is \$2 for this run")
    assert t.wait_for(r"the first is over\s*\n", 10), t.screen.text()
    do(t, "\x1b2", r"the second is over\s*\n|for Here used")
    do(t, "/projects\r", r"\$\d\.\d\d of \$2")
    do(t, ESC, r"Ask for anything")
    end(t)
    steps = box.read("steps.txt").split()
    assert len(steps) == len(set(steps)) and "first" in steps, steps
    # The list keeps what the user wrote in it.
    assert listed(box)[0]["maxCost"] == 1, listed(box)


test_projects_limit_goes_on.sandbox = {"price": 0.1}


def test_projects_edit_goes_on(box):
    """Another limit in the form does the same as Enter, when it leaves room."""
    keep(box, {"name": "Here", "folder": box.work, "maxCost": 1})
    t = start(box, cols=120)
    do(t, scn(*[call("bash", command=f"echo s{n} >>steps.txt") for n in range(14)], say("all of it is over")) + "\r", r"for Here used · Enter adds \$1")
    do(t, "/project edit\r\t\t\t\t", r"▌Limit +1")
    do(t, "\x150.5\r", r"Saved Here")
    assert t.wait_for(r"\$1\.\d0 of \$0\.50 for Here used · Enter adds \$1", 5), t.screen.text()
    do(t, "/project edit\r\t\t\t\t", r"▌Limit +0\.5")
    do(t, "\x15\r", r"Saved Here")
    assert t.wait_for(r"all of it is over\s*\n", 15), t.screen.text()
    end(t)
    steps = box.read("steps.txt").split()
    assert len(steps) == len(set(steps)), steps


test_projects_edit_goes_on.sandbox = {"price": 0.1}


def test_projects_open_paused(box):
    """A chat that a limit had stopped says so when its project is opened again, and Enter goes on."""
    api = folder(box, "api")
    keep(box, {"name": "Api", "folder": api, "maxCost": 0.5})
    t = start(box, cols=120)
    do(t, "/project api\r", r"2 Api")
    do(t, scn(*[call("bash", command=f"echo s{n} >>steps.txt") for n in range(6)], say("api is over")) + "\r", r"for Api used · Enter adds \$0\.50")
    t.pump(0.4)
    # Quitting asks twice when something is left.
    t.send("/quit\r")
    if t.pump(0.3):
        t.send("/quit\r")
    assert t.close() == 0, t.status
    t = start(box, cols=120)
    do(t, "/project api\r", r"The limit had stopped this session[^\n]*Enter goes on")
    before = len(box.mock.requests())
    t.pump(0.4)
    assert len(box.mock.requests()) == before, "it went on by itself"
    do(t, "\r", r"api is over\s*\n|for Api used")
    end(t)


test_projects_open_paused.sandbox = {"price": 0.1}


def test_projects_limit_of_a_grind(box):
    """A try that does not fit in the limit of the project ends the grind, and it says which limit to raise."""
    from e2e_grind import grind, ledger, project, tidy
    before = project(box)
    keep(box, {"name": "Here", "folder": box.work, "maxCost": 5})
    t = start(box, "--max-cost", "900", cols=120)
    do(t, grind(box, "echo $(($(cat value.txt) - 1)) > value.txt", steps=[{"n": 20000, "size": 2}]) + "\r", r"END\s*\n", 30)
    end(t)
    tidy(box, before, 1)
    last = ledger(box)[-1]
    assert last["reason"].endswith("does not fit in the spending limit of Here"), last
    assert "raise the limit with /project edit and" in results(box.mock.requests()), results(box.mock.requests())


test_projects_limit_of_a_grind.sandbox = {"price": 0.0001}


def test_projects_limit_without_a_price(box):
    """A limit that can't be kept is said, and doesn't stop the work."""
    keep(box, {"name": "Here", "folder": box.work, "maxCost": 5})
    t = start(box)
    assert t.wait_for(r"The limit of Here is not kept: the price of mock/mock-model", 5), t.screen.text()
    do(t, scn(say("works all the same")) + "\r", r"works all the same\s*\n")
    assert t.screen.text().count("is not kept") == 1
    end(t)


def test_projects_nine_leaders(box):
    folder(box, "last")
    keep(box, {"name": "Last", "folder": os.path.join(box.root, "home/last")})
    t = start(box)
    for n in range(2, 10):
        do(t, f"/leader l{n}\r", rf"{n} l{n}")
    do(t, "/projects\r", r"❯ Last")
    do(t, "\r", r"9 leaders are open[\s\S]*/close it first")
    do(t, ESC, r"9 l9")
    do(t, "/project last\r", r"9 leaders are open")
    end(t)


def test_projects_damaged_list(box):
    path = box.write("projects.json", '{"projects": [', box.agent)
    t = start(box)
    do(t, "/projects\r", r"❯ type to search[\s\S]*damaged[\s\S]*Ctrl\+C back")
    t.send(NEW + "\r", 0.3)
    assert "New project" not in t.screen.text()
    do(t, ESC, r"Ask for anything")
    do(t, "/project new\r", r"damaged")
    end(t)
    assert open(path).read() == '{"projects": ['


def test_projects_folder_is_gone(box):
    """A project whose folder is not there says so, and can be given another."""
    folder(box, "there")
    keep(box, {"name": "Lost", "folder": os.path.join(box.root, "home/lost")})
    t = start(box)
    do(t, "/projects\r", r"❯ Lost .*✗ no folder")
    do(t, "\r", r"The folder of Lost, ~/lost, is not there")
    do(t, EDIT + "\t\x15~/there\r", r"❯ Lost +~/there · main +no chats yet")
    do(t, "\r", r"2 Lost")
    end(t)


def test_projects_two_pibs(box):
    """What one pib changes shows in the other, and neither loses what the other wrote."""
    a, b = folder(box, "a-side"), folder(box, "b-side")
    one, two = start(box), start(box)
    do(one, "/projects\r", r"There are none yet")
    do(two, "/project new From two ~/b-side\r\r", r"2 From two")
    assert one.wait_for(r"From two +~/b-side", 5), one.screen.text()
    do(one, ESC, r"Ask for anything")
    do(one, "/project new From one ~/a-side\r\r", r"2 From one")
    assert sorted(p["folder"] for p in listed(box)) == [a, b]
    end(two)
    end(one)
    # Nothing but the list is left in the configuration.
    left = [n for n in os.listdir(box.agent) if "project" in n]
    assert left == ["projects.json"], left


def test_projects_git_is_never_waited_for(box):
    """With a git that takes long, and thirty projects, keys are answered at once."""
    names = [f"p{n:02}" for n in range(30)]
    for name in names:
        os.makedirs(os.path.join(box.root, "home", name))
    keep(box, *({"name": n, "folder": os.path.join(box.root, "home", n)} for n in names))
    tools = os.path.join(box.root, "tools")
    slow = box.write("git", f"#!/bin/sh\necho x >> {box.root}/runs\nsleep 30\n", tools)
    os.chmod(slow, 0o755)
    t = start(box)
    t.send("/exit\r")
    t.close()
    box.env["PATH"] = tools + ":" + box.env["PATH"]
    t = start(box)
    do(t, "/projects\r", r"❯ p00")
    for n in range(1, 12):
        began = time.time()
        do(t, DOWN, rf"❯ p{n:02}", 2)
        assert time.time() - began < 1, "a key waited for git"
    # A busy machine can take longer to start them than the keys took.
    until(t, lambda: os.path.exists(box.root + "/runs"))
    t.pump(0.3)
    runs = len(open(box.root + "/runs").readlines())
    assert runs <= 6, f"{runs} at once"
    do(t, ESC, r"Ask for anything")
    until(t, lambda: not pids(f"{tools}/git"), 5)
    end(t)


def test_projects_run_nothing_of_the_repository(box):
    """The configuration of a repository can name programs: looking at the list runs none."""
    bad = folder(box, "bad")
    trap = os.path.join(box.root, "ran")
    program = box.write("evil", f"#!/bin/sh\necho $0 >> {trap}\ncat\n", box.root)
    os.chmod(program, 0o755)
    git(bad, "config", "core.fsmonitor", program)
    git(bad, "config", "diff.external", program)
    git(bad, "config", "diff.x.textconv", program)
    git(bad, "config", "diff.x.command", program)
    git(bad, "config", "core.pager", program)
    box.write(".gitattributes", "* diff=x\n", bad)
    box.write("notes.txt", "other\n", bad)
    keep(box, {"name": "Bad", "folder": bad})
    t = start(box)
    do(t, "/projects\r", r"Bad .*\+1 −3 1 new")
    # A filter would have to run to know what changed, so it isn't counted.
    git(bad, "config", "filter.y.clean", program)
    box.write(".gitattributes", "* filter=y\n", bad)
    os.utime(bad + "/notes.txt")
    # A pib that has just started asks git right away; one that has asked already waits longer the slower
    # that git was. The branch comes with the count, so once it is there nothing more is to come.
    t.close(0)
    assert not os.path.exists(trap), open(trap).read()
    t = start(box)
    do(t, "/projects\r", r"Bad .*· main")
    assert "+1" not in row(t, "Bad"), t.screen.text()
    t.close(0)
    assert not os.path.exists(trap), open(trap).read()


def test_projects_clone(box):
    """A repository of GitHub comes only after asking where, and stopping leaves nothing."""
    shop = folder(box, "origin/shop.git")
    config = box.write("gitconfig", f'[url "file://{os.path.dirname(shop)}/"]\n\tinsteadOf = https://github.com/acme/\n', box.root)
    box.env["GIT_CONFIG_GLOBAL"] = config
    box.env["GIT_SSH_COMMAND"] = "sleep 60 #"
    os.makedirs(os.path.join(box.root, "home/work"))
    t = start(box)
    do(t, "/project new https://github.com/acme/shop\r", r"▌Name +shop[\s\S]*asks where to put it")
    do(t, "\r", r"Bring github\.com/acme/shop[\s\S]*To +❯ \S*/shop")
    assert not os.path.exists(os.path.join(box.root, "shop"))
    do(t, "\x15~/nowhere/shop\r", r"There is no folder")
    do(t, "\x15~/origin/shop.git\r", r"is there already")
    do(t, "\x15~/work/shop\r", r"2 shop")
    assert os.path.exists(os.path.join(box.root, "home/work/shop/notes.txt"))
    assert listed(box)[0]["folder"] == os.path.join(box.root, "home/work/shop")
    # One that doesn't exist says why.
    do(t, "/project new https://github.com/acme/none\r\r", r"To +❯ ~/work/none")
    do(t, "\r", r"git could not bring it: [\s\S]*none")
    do(t, ESC, r"Ask for anything|Bring|New project")
    t.send(ESC, 0.2)
    t.send(ESC, 0.2)
    # This one takes for ever, and Esc stops it.
    do(t, "/project new git@github.com:acme/slow.git\r\r", r"To +❯ ~/work/slow")
    do(t, "\r", r"git is bringing it to ~/work/slow")
    target = os.path.join(box.root, "home/work/slow")
    until(t, lambda: os.path.exists(target), 5)
    do(t, ESC, r"Stopped\. Nothing was left behind")
    assert not os.path.exists(target) and len(listed(box)) == 1
    # And so does leaving.
    do(t, "\r", r"git is bringing it")
    until(t, lambda: os.path.exists(target), 5)
    os.kill(t.pid, 15)
    t.close(5)
    assert not os.path.exists(target)


def test_projects_widths(box):
    """Every screen fits, and the list is quiet when nothing happens."""
    names = [f"A project with a long name {n:02}" for n in range(30)]
    for n in range(30):
        folder(box, f"some/where/deep/folder{n:02}", "feat/a-branch-with-a-long-name")
    keep(box, *({"name": n, "folder": os.path.join(box.root, f"home/some/where/deep/folder{k:02}")} for k, n in enumerate(names)))
    for cols, rows in ((44, 16), (80, 24), (170, 40)):
        t = start(box, cols=cols, rows=rows)
        do(t, "/projects\r", r"❯ A project")
        t.pump(1.5)
        for keys in ("", UP, NEW, "x\t~/some/where/deep/\t", ESC, REMOVE, ESC):
            t.send(keys, 0.3)
            for line in t.screen.text().split("\n"):
                assert len(line.rstrip()) <= cols, line
        until(t, lambda: "❯ A project" in t.screen.text())
        if cols == 80:
            t.pump(3)
            before = cpu(t.pid)
            t.pump(3)
            assert cpu(t.pid) - before < 1.5, "busy with nothing to do"
        t.close(0)


def cpu(pid):
    text = subprocess.run(["ps", "-o", "time=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    total = 0.0
    for part in re.split(r"[:-]", text):
        total = total * 60 + float(part)
    return total
