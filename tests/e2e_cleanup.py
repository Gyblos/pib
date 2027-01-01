"""Deleting a session takes what its threads left with it, and `/clean` the rest. What may be lost and what
not is checked case by case in `cleanup.py`; this is about pib. `e2e.py` runs these too."""
import json, os, re, signal, subprocess, time

from e2e import call, pids, say, scn
from e2e_grind import git
from e2e_leaders import do, end
from e2e_leaders import start as opened
from e2e_tui import desk
from vt import let_pass

CTRL_D, ENTER, ESC = "\x04", "\r", "\x1b"


def made(box, *tasks, title="the work"):
    """A session with a thread for each of the commands, in a worktree of its own. Returns the folders by name."""
    if not os.path.exists(os.path.join(box.work, ".git")):
        desk(box)
        git(box, "init", "-q", "-b", "main")
        box.write(".gitignore", "node_modules/\n.env\n"), box.write("seed.txt", "seed\n"), box.write("package.json", "{}")
        git(box, "add", "-A"), git(box, "-c", "user.name=a", "-c", "user.email=a@a", "commit", "-qm", "seed")
    before = set(trees(box))
    jobs = [call("thread_spawn", task=scn(call("bash", command=c), say("done")), name=f"n{k}", worktree=True) for k, c in enumerate(tasks)]
    box.pib("-p", "--threads", title + " " + scn({"parallel": jobs}, call("thread_wait"), say("END")))
    new = {re.match(r"t(\d+)", t)[1]: os.path.join(box.agent, "worktrees", t) for t in set(trees(box)) - before}
    return [new[str(k + 1)] for k in range(len(tasks))]


def start(box):
    """Wide, so that no line breaks where the length of the folder's name makes it."""
    return opened(box, cols=220)


def trees(box):
    folder = os.path.join(box.agent, "worktrees")
    return [t for t in os.listdir(folder) if not t.startswith(".")] if os.path.exists(folder) else []


def branches(box):
    return sorted(git(box, "for-each-ref", "--format=%(refname:short)", "refs/heads").split())


def files(box):
    return sorted(os.path.join(at, n) for at, _, names in os.walk(os.path.join(box.agent, "sessions")) for n in names)


def later(box):
    """Makes the files look older, as those of a session that was left some time ago."""
    for f in files(box):
        os.utime(f, (time.time() - 7200,) * 2)


def open_list(t, expected=r"the work"):
    do(t, "/resume\r", r"Sessions of this folder[\s\S]*" + expected)


def until(test, seconds=10):
    end = time.time() + seconds
    while not test():
        assert time.time() < end, "it did not come to be"
        let_pass(0.05)


# Each folder takes several calls of git, and what came of them is told when all are done.
SLOW = 40
BIG = "mkdir -p node_modules/big; head -c 3000000 /dev/zero > node_modules/big/x"


def test_cleanup_with_the_session(box):
    """Its folders, its branches and the conversations go; work that is nowhere else and files of the user's don't."""
    same, work, env, merged = made(box, BIG, "echo new > new.txt; echo two > seed.txt", "echo KEY > .env; echo more > more.txt",
                                   "echo in > in.txt; git add -A; git -c user.name=a -c user.email=a@a commit -qm in")
    at = {os.path.basename(t): git(box, "-C", t, "branch", "--show-current").strip() for t in (same, work, env, merged)}
    git(box, "merge", "-q", at[os.path.basename(merged)])
    assert len(files(box)) == 6, files(box)
    t = start(box)
    open_list(t)
    do(t, CTRL_D, r'Delete "the work[\s\S]*Its threads have 4 folders of\s+their\s+own')
    do(t, ENTER, r"Nothing (fits|here)")
    do(t, "", r"3 folders of threads removed, \d+(\.\d)? MB freed", SLOW)
    kept = at[os.path.basename(work)]
    assert re.search(rf"stays on this machine: {re.escape(kept)} \(2 files\)", t.screen.text()), t.screen.text()
    assert files(box) == [] and trees(box) == [os.path.basename(env)], (files(box), trees(box))
    assert branches(box) == sorted(["main", kept, at[os.path.basename(env)]]), branches(box)
    assert git(box, "show", f"{kept}:new.txt") == "new" and git(box, "show", f"{kept}:seed.txt") == "two"
    # The one with a file that git does not keep is asked about, once the list of sessions is closed.
    do(t, ESC, r"Folders of the session you deleted[\s\S]*git does not keep \.env")
    do(t, ENTER, r"It has \.env, which git does not keep[\s\S]*Delete n2\?")
    do(t, ESC, r"git does not keep \.env")
    assert os.path.exists(os.path.join(env, ".env"))
    do(t, ENTER, r"Delete n2\?")
    do(t, ENTER, r"1 folder of threads removed", SLOW)
    assert trees(box) == [] and git(box, "show", at[os.path.basename(env)] + ":more.txt") == "more"
    assert len(git(box, "worktree", "list").splitlines()) == 1
    do(t, "/clean\r", r"Nothing is left over")
    end(t)


def test_cleanup_command(box):
    """What sessions that an earlier pib deleted left behind goes at once; what is of another session asks."""
    made(box, BIG, "echo new > new.txt", title="gone")
    [main] = [f for f in files(box) if "/threads/" not in f]
    os.remove(main), later(box)
    [mine] = made(box, "true", title="still here")
    # A session that can't be read is there all the same: what its threads said is not left over.
    [unread] = [f for f in files(box) if "/threads/" not in f]
    later(box), os.chmod(unread, 0)
    t = start(box)
    do(t, "/clean\r", r"Everything that loses nothing +2 folders and 3 conversations, ")
    t.send(ESC, 0.3)
    end(t)
    os.chmod(unread, 0o600)
    t = start(box)
    do(t, "/clean\r", r"Everything that loses nothing +2 folders and 3 conversations, \d+(\.\d)? MB")
    do(t, "", r"nothing in it is missing elsewhere[\s\S]*its work stays on pib/t2-\w+ \(1 file\)")
    do(t, "", r"nothing in it is missing elsewhere · of \"still here")
    do(t, ENTER, r"2 folders of threads removed", SLOW)
    assert trees(box) == [os.path.basename(mine)] and len(files(box)) == 3, (trees(box), files(box))
    do(t, ENTER, r"can't go on without it[\s\S]*Delete n0\?")
    do(t, ENTER, r"1 folder of threads removed", SLOW)
    assert trees(box) == [] and len(files(box)) == 3
    end(t)


def test_cleanup_in_use(box):
    """A folder where something runs, and one where the user has opened pib, stay."""
    busy, own = made(box, "true", "true")
    work, box.work = box.work, os.path.join(own, "app")
    os.makedirs(box.work)
    box.pib("-p", "hello")
    box.work = work
    p = subprocess.Popen(["sleep", "60"], cwd=busy)
    try:
        t = start(box)
        open_list(t)
        do(t, CTRL_D, r"Delete")
        do(t, ENTER, r"Not touched: [\s\S]*sleep runs there")
        assert "a session of yours works there" in t.screen.text(), t.screen.text()
        assert len(trees(box)) == 2
        do(t, ESC, r"Ask for anything")
        do(t, "/clean\r", r"sleep runs there[\s\S]*a session of yours that works there")
        do(t, ENTER, r"It can't go: sleep runs there")
        do(t, ESC, r"Ask for anything")
        end(t)
    finally:
        p.kill(), p.wait()


def test_cleanup_settings(box):
    """`/settings` has the three ways, and `never` and `ask` do what they say."""
    one, two = made(box, "true", title="first")[0], made(box, "true", title="second")[0]
    t = start(box)
    do(t, "/settings\r", r"type to search")
    do(t, "folders of threads", r"without their session +automatic")
    do(t, ENTER, r"without their session +ask")
    do(t, ENTER, r"without their session +never")
    with open(os.path.join(box.agent, "settings.json")) as f:
        assert json.load(f)["cleanup"] == "never"
    do(t, ESC, r"Ask for anything")
    open_list(t, r"second")
    do(t, "second", r"\(1/1\)")
    do(t, CTRL_D, r'Delete "second')
    do(t, ENTER, r"1 folder of its threads stays in [\s\S]*/clean\s+shows\s+what\s+is\s+there")
    assert len(trees(box)) == 2 and len(files(box)) == 3
    do(t, ESC, r"Ask for anything")
    do(t, "/settings\r", r"type to search")
    do(t, "folders of threads", r"without their session +never")
    do(t, ENTER, r"without their session +automatic")
    do(t, ENTER, r"without their session +ask")
    do(t, ESC, r"Ask for anything")
    open_list(t, r"first")
    do(t, CTRL_D, r'Delete "first')
    do(t, ENTER, r"Nothing (fits|here)")
    do(t, ESC, r"Folders of the session you deleted[\s\S]*nothing in it is missing elsewhere")
    assert len(trees(box)) == 2
    do(t, ENTER, r"1 folder of threads removed", SLOW)
    assert trees(box) == [os.path.basename(two)] and files(box) == []
    end(t)


def test_cleanup_when_it_ends(box):
    """Leaving at once still takes the folders away, and killing pib loses nothing."""
    made(box, BIG, "echo new > new.txt", "true")
    t = start(box)
    open_list(t)
    do(t, CTRL_D, r"Delete")
    # Once the list is closed: an Escape that the next key follows too soon is Alt and that key.
    do(t, ENTER + ESC, r"Ask for anything"), t.send(CTRL_D)
    assert t.close(SLOW) == 0 and trees(box) == [] and len(branches(box)) == 2, (trees(box), branches(box))
    # Not the same in any two: saved in the same second it would be one commit, which needs no second branch.
    made(box, *[f"echo new{k} > new.txt" for k in range(4)], title="again")
    t = start(box)
    open_list(t, r"again")
    do(t, CTRL_D, r"Delete")
    t.send(ENTER, 0)
    until(lambda: len(trees(box)) < 4)
    os.kill(t.pid, signal.SIGKILL)
    t.close()
    # What it was taking away, it may still be: until that ends, the folder is one where something runs.
    until(lambda: pids(re.escape(box.root)) == [str(box.mock.proc.pid)], SLOW)
    left = trees(box)
    t = start(box)
    if left:
        do(t, "/clean\r", r"Everything that loses nothing +%d folder" % len(left), SLOW)
        do(t, ENTER, r"folders? of threads removed", SLOW)
    until(lambda: trees(box) == [], SLOW)
    work = [b for b in branches(box) if b != "main"]
    assert sorted(git(box, "show", f"{b}:new.txt") for b in work) == ["new", "new0", "new1", "new2", "new3"], work
    end(t)
