#!/usr/bin/env python3
"""Does cleaning up ever lose anything? Runs the script of src/cleanup.blood by itself, without pib or a
model, on throwaway repositories: one case for each way of losing work that we know of.

    python3 tests/cleanup.py [names]      (SH=/bin/dash runs it with another shell)"""
import concurrent.futures, os, random, re, shutil, signal, subprocess, sys, tempfile, threading, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def raw(file, name):
    with open(os.path.join(ROOT, "src", file)) as f:
        return re.search(rf'const {name}: str = r#"(.*?)"#', f.read(), re.S)[1]


SCRIPT = raw("grind_run.blood", "GIT_SHARED") + raw("cleanup.blood", "CLEAN_SCRIPT")
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
ENV.update(GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_SYSTEM="/dev/null")
SH = os.environ.get("SH", "/bin/sh")
# The commits of the tests leave nothing at work behind them: git would be in the folder, or pack its branches, while it is cleaned.
ME = dict(GIT_CONFIG_COUNT="2", GIT_CONFIG_KEY_0="maintenance.auto", GIT_CONFIG_VALUE_0="false", GIT_CONFIG_KEY_1="gc.auto", GIT_CONFIG_VALUE_1="0", GIT_AUTHOR_NAME="e", GIT_AUTHOR_EMAIL="e@e.invalid", GIT_COMMITTER_NAME="e", GIT_COMMITTER_EMAIL="e@e.invalid")


class Box:
    def __init__(self, name):
        # A name with a space and letters that are not plain: paths have them.
        # The tests run at once, and a process is found by the name of its folder: `aa11` stands for another one in each.
        self.id = os.urandom(6).hex()
        self.top = os.path.realpath(tempfile.mkdtemp(prefix=f"pib clean é {name}-"))
        self.repo, self.trees = os.path.join(self.top, "my repo"), os.path.join(self.top, "worktrees")
        os.makedirs(self.repo), os.makedirs(self.trees)
        self.git("init", "-q", "-b", "main")
        self.put(self.repo, ".gitignore", "node_modules/\n.env\ndata/\n.next/\ndist/\n*.log\n")
        self.put(self.repo, "src/a.txt", "one\n"), self.put(self.repo, "package.json", "{}")
        self.commit(self.repo, "first")

    def git(self, *args, cwd=None, ok=True):
        args = [a.replace("aa11", self.id) for a in args]
        p = subprocess.run(["git", *args], cwd=cwd or self.repo, env={**ENV, **ME}, capture_output=True, text=True)
        # git fails to add a worktree while another one goes, with the branch made already.
        for _ in range(20):
            if p.returncode == 0 or args[:2] != ["worktree", "add"] or ".git/worktrees/" not in p.stderr:
                break
            time.sleep(0.05)
            p = subprocess.run(["git", *("-B" if a == "-b" else a for a in args)], cwd=cwd or self.repo, env={**ENV, **ME}, capture_output=True, text=True)
        assert p.returncode == 0 or not ok, (args, p.stderr)
        return p.stdout.strip().replace(self.id, "aa11")

    def put(self, where, name, text="x\n"):
        path = os.path.join(where, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        return path

    def commit(self, where, message="work"):
        self.git("add", "-A", cwd=where), self.git("commit", "-qm", message, cwd=where)

    def tree(self, name="t1-aa11"):
        path = os.path.join(self.trees, name)
        self.git("worktree", "add", "-q", path, "-b", f"pib/{name}")
        return path.replace("aa11", self.id)

    def run(self, how, *names, agreed="", **options):
        args = [a for n in names or ["t1-aa11"] for a in (os.path.join(self.trees, n), f"pib/{n}", self.repo)]
        args = [a.replace("aa11", self.id) for a in args]
        p = subprocess.run([options.get("shell", SH), "-c", SCRIPT, "sh", how, agreed, self.trees, *args], cwd="/", env=options.get("env", ENV), capture_output=True, text=True, timeout=50)
        keys = ("state", "tree", "kept", "kb", "why", "repo")
        rows = [dict(zip(keys, line.split("\t"))) for line in p.stdout.replace(self.id, "aa11").splitlines()]
        assert len(rows) == max(1, len(names)) and all(len(r) == 6 for r in rows), (p.stdout, p.stderr)
        return rows if len(names) > 1 else rows[0]

    def both(self, state, **options):
        """What `look` foretells is what `clear` does, and looking changes nothing."""
        before = (self.branches(), self.git("worktree", "list"), self.git("count-objects"))
        seen = self.run("look", **options)
        assert before == (self.branches(), self.git("worktree", "list"), self.git("count-objects")), "looking changed something"
        done = self.run("clear", **options)
        assert seen["state"] == done["state"] == state, (seen, done)
        assert seen["kept"] == done["kept"] and seen["why"] == done["why"], (seen, done)
        return done

    def branches(self):
        return self.git("for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads").splitlines()

    def names(self):
        return [b.split()[0] for b in self.branches()]

    def show(self, branch, file):
        return self.git("show", f"{branch}:{file}")

    def there(self, name="t1-aa11"):
        return os.path.exists(os.path.join(self.trees, name.replace("aa11", self.id)))


def test_nothing_changed(b):
    b.put(b.tree(), "node_modules/z/index.js")
    r = b.both("gone")
    assert not b.there() and b.names() == ["main"] and len(b.git("worktree", "list").splitlines()) == 1 and not os.path.exists(b.trees)
    assert int(r["kb"]) > 0 and r["repo"] == b.repo, r


def test_unsaved(b):
    t = b.tree()
    b.put(t, "src/a.txt", "two\n"), b.put(t, "new/file é.txt", "new\n"), os.remove(os.path.join(t, "package.json"))
    r = b.both("saved")
    assert r["kept"] == "pib/t1-aa11 (3 files)" and not b.there(), r
    assert b.show("pib/t1-aa11", "src/a.txt") == "two" and b.show("pib/t1-aa11", "new/file é.txt") == "new"
    assert "package.json" not in b.git("ls-tree", "--name-only", "pib/t1-aa11")
    assert b.git("log", "-1", "--format=%an %s", "pib/t1-aa11") == "pib Keep what t1 left unsaved"


def test_staged_and_then_changed(b):
    t = b.tree()
    b.put(t, "src/a.txt", "two\n"), b.git("add", "-A", cwd=t), b.put(t, "src/a.txt", "three\n")
    assert b.both("saved")["kept"] == "pib/t1-aa11 (1 file)" and b.show("pib/t1-aa11", "src/a.txt") == "three"


def test_committed(b):
    t = b.tree()
    b.put(t, "b.txt"), b.commit(t)
    tip = b.git("rev-parse", "HEAD", cwd=t)
    b.both("saved")
    assert b.git("rev-parse", "pib/t1-aa11") == tip


def test_merged(b):
    t = b.tree()
    b.put(t, "b.txt"), b.commit(t), b.put(b.repo, "c.txt"), b.commit(b.repo), b.git("merge", "-q", "--no-edit", "pib/t1-aa11")
    b.both("gone")
    assert b.names() == ["main"] and os.path.exists(os.path.join(b.repo, "b.txt"))


def test_squashed(b):
    t = b.tree()
    b.put(t, "b.txt"), b.commit(t), b.put(t, "b.txt", "y\n"), b.commit(t)
    b.git("merge", "-q", "--squash", "pib/t1-aa11"), b.git("commit", "-qm", "all at once"), b.put(b.repo, "c.txt"), b.commit(b.repo)
    b.both("gone")
    assert b.names() == ["main"]


def test_merged_and_then_more(b):
    t = b.tree()
    b.put(t, "b.txt"), b.commit(t), b.git("merge", "-q", "pib/t1-aa11"), b.put(t, "late.txt", "late\n")
    assert b.both("saved")["kept"] == "pib/t1-aa11 (1 file)" and b.show("pib/t1-aa11", "late.txt") == "late"


def test_merged_and_undone(b):
    t = b.tree()
    b.put(t, "b.txt"), b.commit(t), b.git("merge", "-q", "--squash", "pib/t1-aa11"), b.git("commit", "-qm", "in"), b.git("revert", "--no-edit", "HEAD")
    b.both("saved")
    assert b.show("pib/t1-aa11", "b.txt") == "x"


def test_done_and_undone(b):
    """Its commits add up to nothing, but there is something in them."""
    t = b.tree()
    b.put(t, "b.txt"), b.commit(t), os.remove(os.path.join(t, "b.txt")), b.commit(t)
    b.both("saved")
    assert b.show("pib/t1-aa11~1", "b.txt") == "x"


def test_same_commit_twice(b):
    """Two branches with the same work: each has it, so either could go, but not both."""
    t = b.tree()
    b.put(t, "b.txt"), b.commit(t), b.git("switch", "-qc", "pib/other", cwd=t)
    b.both("saved")
    assert [n for n in b.names() if n != "main" and b.show(n, "b.txt") == "x"]


def test_same_commit_in_two_threads(b):
    t, u = b.tree(), b.tree("t2-bb22")
    b.put(t, "b.txt"), b.commit(t), b.git("reset", "-q", "--hard", "pib/t1-aa11", cwd=u)
    assert [r["state"] for r in b.run("clear", "t1-aa11", "t2-bb22")] == ["gone", "saved"]
    assert b.names() == ["main", "pib/t2-bb22"] and b.show("pib/t2-bb22", "b.txt") == "x"


def test_ignored_files(b):
    t = b.tree()
    b.put(t, ".env", "KEY=1\n"), b.put(t, "data/a.csv"), b.put(t, "data/deep/b.csv"), b.put(t, "node_modules/z/i.js"), b.put(t, ".next/x"), b.put(t, "dist/x")
    r = b.both("asks")
    assert r["why"] == ".env, data/" and os.path.exists(os.path.join(t, "data/deep/b.csv")), r
    # A yes to something else is no yes to this.
    assert b.run("clear", agreed=".env")["state"] == "asks" and b.there()
    b.put(t, "src/a.txt", "two\n")
    assert b.run("clear", agreed=".env, data/")["state"] == "saved" and not b.there() and b.show("pib/t1-aa11", "src/a.txt") == "two"


def test_ignored_but_the_same(b):
    """Copied from the repository, and still as it is there."""
    t = b.tree()
    for where in (b.repo, t):
        b.put(where, ".env", "KEY=1\n")
    assert b.run("look")["state"] == "gone"
    b.put(t, ".env", "KEY=2\n")
    assert b.both("asks")["why"] == ".env"


def test_many_ignored(b):
    t = b.tree()
    for k in range(6):
        b.put(t, f"{k}.log")
    assert b.both("asks")["why"] == "0.log, 1.log, 2.log, 3.log and 2 more"


def test_builds_without_a_project(b):
    """A `dist` that no tool made is somebody's."""
    t = b.tree()
    b.put(t, "notes/dist/report.txt")
    assert b.both("asks")["why"] in ("notes/", "notes/dist/")


def test_keys_are_not_committed(b):
    t = b.tree()
    b.put(t, "app/.env.local", "KEY=1\n"), b.put(t, "app/.env.example", "KEY=\n"), b.put(t, "b.txt")
    assert b.both("asks")["why"] == "app/.env.local"
    assert b.run("clear", agreed="app/.env.local")["kept"] == "pib/t1-aa11 (2 files)"
    assert ".env.local" not in b.git("ls-tree", "-r", "--name-only", "pib/t1-aa11") and b.show("pib/t1-aa11", "app/.env.example") == "KEY="


def test_users_branch(b):
    """The agent went to a branch of the user's: what it left unsaved goes to one of pib's."""
    t = b.tree()
    b.git("switch", "-qc", "feature/login", cwd=t), b.put(t, "b.txt"), b.commit(t), b.put(t, "c.txt")
    tip = b.git("rev-parse", "feature/login")
    r = b.run("clear")
    assert r["state"] == "saved" and r["kept"] == "pib/t1-aa11-unsaved (2 files)", r
    assert b.git("rev-parse", "feature/login") == tip and b.show("pib/t1-aa11-unsaved", "c.txt") == "x" and "pib/t1-aa11" not in b.names()


def test_no_branch(b):
    t = b.tree()
    b.git("switch", "-q", "--detach", cwd=t), b.put(t, "b.txt"), b.commit(t)
    b.git("branch", "pib/t1-aa11-unsaved", "main")
    r = b.run("clear")
    assert r["kept"] == "pib/t1-aa11-unsaved-2 (1 file)" and b.show("pib/t1-aa11-unsaved-2", "b.txt") == "x", r


def test_in_the_middle(b):
    t = b.tree()
    b.put(t, "src/a.txt", "two\n"), b.commit(t), b.put(b.repo, "src/a.txt", "three\n"), b.commit(b.repo), b.git("merge", "main", cwd=t, ok=False)
    assert "in the middle" in b.both("stuck")["why"] and b.there()


def test_another_repository_inside(b):
    t = b.tree()
    b.put(t, "lib/inner/x.txt"), b.git("init", "-q", cwd=os.path.join(t, "lib/inner")), b.commit(os.path.join(t, "lib/inner"))
    assert b.both("stuck")["why"].endswith("lib/inner/") and os.path.exists(os.path.join(t, "lib/inner/x.txt"))


def test_hidden_from_git(b):
    t = b.tree()
    b.git("update-index", "--assume-unchanged", "src/a.txt", cwd=t), b.put(t, "src/a.txt", "two\n")
    assert b.both("stuck")["why"].endswith("src/a.txt") and b.there()


def test_locked(b):
    b.git("worktree", "lock", b.tree())
    assert b.both("stuck")["why"] == "it is locked in git"


def test_running(b):
    t = b.tree()
    p = subprocess.Popen(["sleep", "30"], cwd=os.path.join(t, "src"))
    try:
        time.sleep(0.2)
        assert b.both("busy")["why"] == "sleep" and b.there()
    finally:
        p.kill(), p.wait()
    assert b.run("clear")["state"] == "gone"


def test_not_ours(b):
    """Folders of the user's, also if a record says that they are a thread's."""
    mine = os.path.join(b.top, "mine")
    b.git("worktree", "add", "-q", mine, "-b", "mine"), b.put(mine, "b.txt")
    os.symlink(mine, os.path.join(b.trees, "t1-aa11")), b.put(b.trees, f"t2-{b.id}/b.txt"), b.put(b.trees, f"t3-{b.id}", "a file\n")
    for how in ("look", "clear"):
        states = []
        for path in (mine, os.path.join(b.trees, "..", "mine"), b.repo, os.path.join(b.trees, "t1-aa11"), os.path.join(b.trees, f"t2-{b.id}"), os.path.join(b.trees, f"t3-{b.id}"), b.trees, "/", ""):
            p = subprocess.run([SH, "-c", SCRIPT, "sh", how, "", b.trees, path, "main", b.repo], cwd="/", env=ENV, capture_output=True, text=True)
            states.append(p.stdout.split("\t")[0])
        assert states == ["stuck"] * 4 + ["lost"] + ["stuck"] * 4, states
    assert all(os.path.exists(os.path.join(p, "b.txt")) for p in (mine, os.path.join(b.trees, f"t2-{b.id}"))) and b.names() == ["main", "mine"]


def test_repository_gone(b):
    b.put(b.tree(), "b.txt"), shutil.rmtree(b.repo), os.makedirs(b.repo)
    for how in ("look", "clear"):
        assert b.run(how)["why"] == "git no longer knows it" and b.there()
    assert b.run("clear", agreed="git no longer knows it")["state"] == "gone" and not b.there()


def test_folder_gone(b):
    """Somebody deleted the folder by hand: its branch and what git knows of it are left."""
    t, u = b.tree(), b.tree("t2-bb22")
    b.put(u, "b.txt"), b.commit(u), shutil.rmtree(t), shutil.rmtree(u)
    assert [r["state"] for r in b.run("clear", "t1-aa11", "t2-bb22")] == ["gone", "saved"]
    assert b.names() == ["main", "pib/t2-bb22"] and len(b.git("worktree", "list").splitlines()) == 1


def test_read_only_files(b):
    t = b.tree()
    b.put(t, "node_modules/z/i.js"), os.chmod(os.path.join(t, "node_modules/z"), 0o500)
    assert b.run("clear")["state"] == "gone" and not b.there()


def test_grind_left_over(b):
    b.git("worktree", "add", "-q", "--detach", os.path.join(b.trees, "grind-999999-ab")), b.git("worktree", "add", "-q", os.path.join(b.trees, f"grind-{os.getpid()}-ab-try-1"), "-b", f"pib/grind-{os.getpid()}-ab-try-1")
    assert [r["state"] for r in b.run("clear", "grind-999999-ab", f"grind-{os.getpid()}-ab-try-1")] == ["lost", "busy"]
    assert b.run("clear", "grind-999999-ab", agreed="it is what a grind that was cut short left")["state"] == "gone"


def test_locks_left(b):
    """A git that was killed while it moved the branch leaves its locks, which are of nobody."""
    for k, locks in enumerate((["HEAD"], ["branch"], ["HEAD", "branch", "index"])):
        name = f"t{k}-aa11"
        t = b.tree(name)
        b.put(t, "new.txt", f"{k}\n")
        own = b.git("rev-parse", "--absolute-git-dir", cwd=t)
        where = {"HEAD": f"{own}/HEAD.lock", "index": f"{own}/index.lock", "branch": os.path.join(b.repo, f".git/refs/heads/pib/{os.path.basename(t)}.lock")}
        for lock in locks:
            b.put("/", where[lock], "")
        assert b.run("look", name)["state"] == "saved" and all(os.path.exists(where[lock]) for lock in locks), "looking changes nothing"
        r = b.run("clear", name)
        assert r["state"] == "saved" and not b.there(name) and b.show(f"pib/{name}", "new.txt") == str(k), (locks, r)
        assert not os.path.exists(where["branch"])
    # One that a git has for an instant is not touched, and is waited for.
    t = b.tree("t9-aa11")
    b.put(t, "new.txt")
    lock = b.put(b.repo, f".git/refs/heads/pib/{os.path.basename(t)}.lock", "")
    threading.Timer(0.6, os.remove, [lock]).start()
    assert b.run("clear", "t9-aa11")["state"] == "saved" and not os.path.exists(lock)


def gone(group):
    """Waits for the last of a group that was killed: until then it still counts as something that runs in the folder."""
    end = time.time() + 10
    while time.time() < end:
        try:
            os.killpg(group, 0)
        except (ProcessLookupError, PermissionError):
            return
        time.sleep(0.01)
    raise AssertionError(f"the group {group} did not end")


def test_killed(b):
    """Whenever it is killed, doing it again ends well and nothing is missing."""
    want = {f"n{k}.txt" for k in range(20)}
    for k in range(12):
        name = f"t{k}-aa11"
        t = b.tree(name)
        for file in want:
            b.put(t, file)
        for j in range(300):
            b.put(t, f"node_modules/m{j}/i.js")
        args = [SH, "-c", SCRIPT, "sh", "clear", "", b.trees, t, f"pib/{os.path.basename(t)}", b.repo]
        p = subprocess.Popen(args, cwd="/", env=ENV, stdout=subprocess.DEVNULL, start_new_session=True)
        time.sleep(0.25 + 0.09 * k)
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        p.wait()
        gone(p.pid)
        cut = b.there(name)
        r = b.run("look", name)
        assert r["state"] == "saved", (k, cut, r)
        r = b.run("clear", name)
        assert r["state"] == "saved" and not b.there(name), (k, cut, r)
        assert want <= set(b.git("ls-tree", "--name-only", f"pib/{name}").splitlines()), (k, r)


def test_half_deleted(b):
    """Killed while deleting: what git had put in the folder to find its way may be the first thing to go."""
    want = ["src/a.txt", "b.txt"]
    for k, new in enumerate(("", "late.txt", ".env")):
        name = f"t{k}-aa11"
        t = b.tree(name)
        b.put(t, "b.txt"), b.commit(t)
        own, common = (b.git("rev-parse", "--path-format=absolute", w, cwd=t).replace("aa11", b.id) for w in ("--git-dir", "--git-common-dir"))
        b.put(b.trees, f".cleared-{os.path.basename(t)}", f"{own}\n{common}\n pib/{os.path.basename(t)} \n")
        os.remove(os.path.join(t, "src/a.txt"))
        if not new:
            os.remove(os.path.join(t, ".git"))
        else:
            b.put(t, new, "late\n")
        r = b.run("clear", name)
        if new == ".env":
            assert r["state"] == "asks" and b.there(name), r
            continue
        assert r["state"] == "saved" and not b.there(name), r
        tip = f"pib/{name}" + ("~1" if new else "")
        assert all(b.show(tip, f) for f in want) and (not new or b.show(f"pib/{name}", new) == "late"), r
    assert [f for f in os.listdir(b.trees) if f.startswith(".cleared")] == [f".cleared-t2-{b.id}"]


def test_two_at_once(b):
    """Two that clean the same folder: a pib that was killed and its successor, or two that are open. The work is there whoever wins."""
    def twice(k):
        name = f"t{k}-aa11"
        with making:
            t = b.tree(name)
        b.put(t, "new.txt", f"{k}\n")
        with concurrent.futures.ThreadPoolExecutor(2) as both:
            first = both.submit(b.run, "clear", name)
            time.sleep(k % 20 * 0.02)
            second = b.run("clear", name)
            states = [first.result()["state"], second["state"]]
        if b.there(name):
            # Both saw the other, and left it.
            assert states == ["busy", "busy"], (k, states)
            states.append(b.run("clear", name)["state"])
        assert set(states) <= {"saved", "busy"} and "saved" in states, (k, states, second)
        assert b.show(f"pib/{name}", "new.txt") == str(k), (k, states)
    making = threading.Lock()
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(twice, range(60)))
    assert not os.path.exists(b.trees) or os.listdir(b.trees) == [], os.listdir(b.trees)


def test_twins_at_once(b):
    """Two folders with the same commit, cleaned at once: each finds its work in the branch of the other, and one of them has to stay."""
    making = threading.Lock()
    def pair(k):
        one, two = f"a{k}-aa11", f"b{k}-aa11"
        with making:
            b.put(b.tree(one), "new.txt", f"{k}\n"), b.commit(os.path.join(b.trees, one.replace("aa11", b.id)))
            b.git("worktree", "add", "-q", os.path.join(b.trees, two), "-b", f"pib/{two}", f"pib/{one}")
        with concurrent.futures.ThreadPoolExecutor(2) as both:
            first = both.submit(b.run, "clear", one)
            time.sleep(k % 5 * 0.02)
            states = sorted([both.submit(b.run, "clear", two).result()["state"], first.result()["state"]])
        left = [n for n in (one, two) if f"pib/{n}" in b.names()]
        assert left and b.show(f"pib/{left[0]}", "new.txt") == str(k), (k, states, left)
        assert not b.there(one) and not b.there(two) and "saved" in states, (k, states, left)
        return len(left)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        left = list(pool.map(pair, range(60)))
    assert left.count(1) > 30, left


def test_crowd(b):
    """Folders that share their work in every way, four that clean all of them in any order, and some of those killed."""
    seed = int(os.environ.get("SEED") or random.randrange(10**9))
    dice, want, names = random.Random(seed), set(), []
    for k in range(8):
        # A chain: each has what those before it have, and maybe something more, committed or not.
        before = "main"
        for j in range(2 + k % 4 // 3):
            name = f"c{k}x{j}-aa11"
            t = os.path.join(b.trees, name.replace("aa11", b.id))
            b.git("worktree", "add", "-q", t, "-b", f"pib/{name}", before)
            how = dice.choice(["same", "same", "commit", "loose", "both"] if j else ["commit", "both"])
            for kind in {"same": [], "commit": ["in"], "loose": ["out"], "both": ["in", "out"]}[how]:
                file = f"{kind}{k}{j}.txt"
                b.put(t, file), want.add(file)
                if kind == "in":
                    b.commit(t)
            before = f"pib/{name}"
            names.append(name)
    def clean(n):
        # Those that start together are in different folders of the same chain, if they are as fast.
        order = names[n % 4:] + names[:n % 4]
        if n > 3:
            random.Random(seed + n).shuffle(order)
        args = [a.replace("aa11", b.id) for n in order for a in (os.path.join(b.trees, n), f"pib/{n}", b.repo)]
        p = subprocess.Popen([SH, "-c", SCRIPT, "sh", "clear", "", b.trees, *args], cwd="/", env=ENV, stdout=subprocess.DEVNULL, start_new_session=True)
        if n % 2:
            time.sleep(random.Random(seed - n).random() * 4)
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        p.wait()
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(clean, range(8)))
    # Git that was killed leaves its locks, and two that met may both have left a folder: once more, alone.
    for at, _, files in os.walk(os.path.join(b.repo, ".git")):
        for f in files:
            if f.endswith(".lock"):
                os.remove(os.path.join(at, f))
    clean(8)
    got = {f for n in b.names() for f in b.git("ls-tree", "--name-only", n).splitlines()}
    here = {f for n in names if b.there(n) for f in os.listdir(os.path.join(b.trees, n.replace("aa11", b.id)))}
    assert want <= got | here, (seed, sorted(want - got - here), b.names())
    assert not here, (seed, [n for n in names if b.there(n)], b.names())


def failing_git(b):
    """A git in `bin` that counts its calls in the file $CALLS, and fails at the one that $FAILS says."""
    b.put(b.top, "bin/git", f"""#!/bin/sh
n=$(($(cat "$CALLS" 2>/dev/null || echo 0) + 1)); echo $n >"$CALLS"
[ $n != "$FAILS" ] || exit 128
exec {shutil.which("git")} "$@"
""")
    os.chmod(os.path.join(b.top, "bin/git"), 0o755)


def test_git_fails(b):
    """Each call of git fails in turn, as on a full disk or in a folder that somebody deletes: nothing goes that is not elsewhere."""
    failing_git(b)
    def one(job):
        kind, k = job
        name = f"{kind}{k}-aa11"
        with making:
            t = b.tree(name)
            b.put(t, "done.txt"), b.commit(t)
        b.put(t, "new.txt")
        if kind == "env":
            b.put(t, ".env", "KEY\n")
        calls = os.path.join(b.top, f"calls-{kind}{k}")
        env = {**ENV, "PATH": f"{b.top}/bin:{ENV['PATH']}", "CALLS": calls, "FAILS": str(k)}
        r = b.run("clear", name, env=env)
        with open(calls) as f:
            count = f.read()
        kept = b.git("log", "--format=", "--name-only", f"--branches=pib/{name}*").splitlines()
        if b.there(name):
            assert all(os.path.exists(os.path.join(t, f)) for f in ["done.txt", "new.txt"] + [".env"] * (kind == "env")), (job, r)
        else:
            assert kind != "env" and {"done.txt", "new.txt"} <= set(kept), (job, r, kept)
        assert "done.txt" in kept, (job, r, kept)
        # And once git works again, it all ends as it should.
        after = b.run("clear", name)
        assert after["state"] in (["asks"] if kind == "env" else ["saved", "gone"]), (job, r, after)
        assert kind == "env" or {"done.txt", "new.txt"} <= set(b.git("log", "--format=", "--name-only", f"--branches=pib/{name}*").splitlines()), (job, r, after)
        return int(count)
    making = threading.Lock()
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        for kind in ("work", "env"):
            # The first time all goes well, and says how many calls there are.
            count = one((kind, 0))
            assert count > 9, (kind, count)
            list(pool.map(one, [(kind, k) for k in range(1, count + 1)]))


def test_gone_is_true(b):
    """Git also fails for a moment when another cleaning takes a folder away. A branch that stays because of that is never said to be gone."""
    failing_git(b)
    making = threading.Lock()
    def one(k):
        name = f"t{k}-aa11"
        with making:
            b.tree(name)
        calls = os.path.join(b.top, f"calls-{k}")
        r = b.run("clear", name, env={**ENV, "PATH": f"{b.top}/bin:{ENV['PATH']}", "CALLS": calls, "FAILS": str(k)})
        assert r["state"] != "gone" or not b.there(name) and f"pib/{name}" not in b.names(), (k, r, b.names())
        with open(calls) as f:
            return int(f.read())
    count = one(0)
    assert count > 9, count
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        list(pool.map(one, range(1, count + 1)))


def test_stale_lock(b):
    t = b.tree()
    b.put(t, "b.txt"), b.put(b.repo, f".git/worktrees/{os.path.basename(t)}/index.lock", "")
    assert b.both("saved") and b.show("pib/t1-aa11", "b.txt") == "x"


def test_other_shells(b):
    for k, shell in enumerate(s for s in ("/bin/bash", "/bin/dash") if os.path.exists(s)):
        t = b.tree(f"t{k}-aa11")
        b.put(t, "b.txt")
        assert b.run("clear", f"t{k}-aa11", shell=shell)["kept"] == f"pib/t{k}-aa11 (1 file)"


def run(name):
    b = Box(name)
    try:
        globals()["test_" + name](b)
        return name, ""
    except Exception:
        import traceback
        return name, traceback.format_exc()
    finally:
        subprocess.run(["chmod", "-R", "u+w", b.top]), shutil.rmtree(b.top, ignore_errors=True)


if __name__ == "__main__":
    names = sys.argv[1:] or [n[5:] for n in list(globals()) if n.startswith("test_")]
    with concurrent.futures.ThreadPoolExecutor(int(os.environ.get("JOBS", 6))) as pool:
        bad = [f"FAIL {n}\n{why}" for n, why in pool.map(run, names) if why]
    print("\n".join(bad + [f"{len(names) - len(bad)}/{len(names)} passed"]))
    sys.exit(bool(bad))
