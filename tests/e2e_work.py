"""`/diff`, `/apply` and `/discard`, and the megacook candidates: what a thread changed in its worktree, and
what the user does with it. `e2e.py` runs these too."""
import glob, json, os, re, subprocess

from e2e import call, results, say, scn
from e2e_columns import COLUMNS, WIDE
from e2e_crew import ENTER, end, start


def git(box, *args):
    return subprocess.run(["git", "-c", "user.name=e2e", "-c", "user.email=e2e@example.invalid", "-C", box.work, *args],
                          check=True, env=box.env, capture_output=True, text=True).stdout.strip()


def repo(box):
    """A repository with one commit, and work of the user that is not committed: `mine.txt` and a new `notes.txt`."""
    box.write("value.txt", "100\n")
    box.write("mine.txt", "one\n")
    git(box, "init", "-q", "-b", "main")
    git(box, "add", ".")
    git(box, "commit", "-q", "-m", "seed")
    box.write("mine.txt", "one\ntwo\n")
    box.write("notes.txt", "not committed\n")
    return snapshot(box)


def snapshot(box):
    """What belongs to the user and may not change while pib looks at a thread: status, HEAD, the branches that
    are not pib's, and the files themselves."""
    return (git(box, "status", "--porcelain"), git(box, "rev-parse", "HEAD"),
            git(box, "for-each-ref", "--format=%(refname)", "refs/heads", "--exclude=refs/heads/pib/*"),
            box.read("mine.txt"), box.read("value.txt"), box.read("notes.txt"))


def worktrees(box):
    folder = os.path.join(box.agent, "worktrees")
    return sorted(os.listdir(folder)) if os.path.isdir(folder) else []


def test_tui_work_commands(box):
    """A thread changes a file, adds two and commits one of them; `/diff` shows it all, `/apply` puts it in the
    folder without a commit and keeps the user's own changes, and `/discard` asks before it removes anything."""
    before = repo(box)
    wt = scn(
        call("bash", command="echo 200 > value.txt && echo made > made.txt && git add made.txt && git commit -qm made && echo after > after.txt"),
        say("changed three files"),
    )
    t = box.term(rows=50)
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send("work it: " + scn(call("thread_spawn", task=wt, name="wt", worktree=True), call("thread_wait"), say("END")) + "\r")
    assert t.wait_for(r"END\s*\n", 30), t.screen.text()
    # On the board, `d` shows the same diff; the board closes and the diff goes to the chat.
    t.send("/threads\r")
    assert t.wait_for(r"Threads", 10), t.screen.text()
    t.send("d")
    assert t.wait_for(r"t1 changed 3 files since it started", 10), t.screen.text()
    t.send("/diff t1\r")
    assert t.wait_for(r"t1 changed 3 files since it started", 10), t.screen.text()
    assert t.wait_for(r"M\s+value\.txt\s+\+1 -1", 5) and t.wait_for(r"A\s+after\.txt\s+\+1 -0", 5), t.screen.text()
    assert t.wait_for(r"\+200", 5) and "made.txt" in t.screen.text(), t.screen.text()
    assert snapshot(box) == before, "/diff changed the folder"
    t.send("/apply t1\r")
    assert t.wait_for(r"Applied 3 files to your folder", 10), t.screen.text()
    assert t.wait_for(r"Nothing is committed", 5), t.screen.text()
    assert box.read("value.txt") == "200\n" and box.read("made.txt") == "made\n" and box.read("after.txt") == "after\n"
    assert box.read("mine.txt") == "one\ntwo\n" and box.read("notes.txt") == "not committed\n"
    assert git(box, "rev-parse", "HEAD") == before[1], "a commit was made in the folder"
    assert " M value.txt" in git(box, "status", "--porcelain"), git(box, "status", "--porcelain")
    [name] = worktrees(box)
    after_apply = snapshot(box)
    # The plan comes first, and nothing goes until it is said again.
    t.send("/discard t1\r")
    assert t.wait_for(r"Discarding removes the worktree", 10), t.screen.text()
    assert t.wait_for(r"Nothing is removed yet: /discard t1 yes removes it", 5), t.screen.text()
    assert worktrees(box) == [name], worktrees(box)
    # On the board, `D` asks the same way.
    t.send("/threads\r")
    assert t.wait_for(r"Threads", 10), t.screen.text()
    t.send("D")
    assert t.wait_for(r"Nothing is removed yet: /discard t1 yes removes it", 10), t.screen.text()
    assert worktrees(box) == [name], worktrees(box)
    t.send("/discard t1 yes\r")
    assert t.wait_for(r"Removed the worktree[\s\S]*its branch pib/", 15), t.screen.text()
    assert worktrees(box) == [], worktrees(box)
    assert git(box, "for-each-ref", "--format=%(refname)", "refs/heads/pib/") == "", "the branch is still there"
    assert snapshot(box) == after_apply, "/discard changed the folder"
    t.send("\x04")
    assert t.close() == 0, t.status


def test_work_report_and_record(box):
    """The report of a thread says whether its work is committed, and its record keeps the commit it started from."""
    before = repo(box)
    base = git(box, "rev-parse", "HEAD")
    wt = scn(
        call("bash", command="echo a > committed.txt && git add committed.txt && git commit -qm committed"),
        call("bash", command="echo b > loose.txt"),
        say("one commit and one file"),
    )
    main = scn(call("thread_spawn", task=wt, name="wt", worktree=True), call("thread_wait"), say("END"))
    assert box.pib("-p", "--threads", main).stdout == "END\n"
    seen = results(box.mock.requests())
    assert "Some of its work is committed on pib/" in seen and "1 file is not committed" in seen, seen
    assert snapshot(box) == before, "the folder changed"
    # The record of the threads is named by the session; the sessions of the threads have a time and a name.
    [record] = [p for p in glob.glob(os.path.join(box.agent, "sessions", "*", "threads", "*.jsonl")) if re.fullmatch(r"[0-9a-f-]+\.jsonl", os.path.basename(p))]
    with open(record) as f:
        lines = [json.loads(line) for line in f if line.strip()]
    # It is written again when it ends: the last line is the one that counts.
    made = [doc for doc in lines if doc.get("id") == "t1"][-1]
    assert made["status"] == "done", made
    assert made["base"] == base, (made.get("base"), base)
    assert made["branch"].startswith("pib/t1-") and made["worktree"].startswith(os.path.join(box.agent, "worktrees")), made


def test_tui_megacook_candidates(box):
    """When the last of the three candidates of a megacook is done, they are listed side by side, with what each
    changed. Each one is in its own worktree."""
    repo(box)
    jobs = [{"name": n, "worktree": True, "task": scn(call("bash", command=f"echo {n} > {n}.txt"), say(f"{n} wrote its file"))} for n in ("north", "south", "west")]
    t = box.term(rows=50)
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send("megacook " + scn(call("thread_swarm", agents=jobs), say("all three are in")) + "\r")
    assert t.wait_for(r"megacook · 3 candidates", 90), t.screen.text()
    assert t.wait_for(r"t1\s+north\s+done\s+1 file \+1 -0", 5), t.screen.text()
    assert t.wait_for(r"/apply t1", 5), t.screen.text()
    t.send("\x04")
    assert t.close() == 0, t.status


def test_tui_columns_work_keys(box):
    """In the view with columns, Right goes to the threads: `d` shows what a thread changed, `D` says what
    discarding would remove, and `a` puts it in the folder."""
    repo(box)
    t, see = start(box, **WIDE)
    t.send(COLUMNS)
    see(r"Ctrl\+N closes")
    hero = scn(call("bash", command="echo 200 > value.txt && echo made > made.txt"), say("made it"))
    t.send(scn(call("thread_spawn", name="hero", task=hero, worktree=True), say("on its way")) + ENTER)
    # Its answer, not the script that was typed: the thread has written its files by then.
    see(r"✓ hero +made it")
    t.send("\x1b[C")
    t.send("d")
    see(r"t1 changed 2 files since it started")
    t.send("D")
    see(r"Nothing is removed yet: /discard t1 yes removes it")
    assert not os.path.exists(os.path.join(box.work, "made.txt"))
    t.send("a")
    see(r"Applied 2 files to your folder")
    assert box.read("made.txt") == "made\n" and box.read("value.txt") == "200\n"
    end(t)
    assert len(worktrees(box)) == 1, worktrees(box)


def test_tui_work_in_the_folder(box):
    """A thread that works in your folder has no worktree: `/diff` names the files pib saw it change and shows your
    folder's diff for them, and `/apply` and `/discard` say there is nothing to take out of one."""
    before = repo(box)
    inplace = scn(call("bash", command="echo 300 > value.txt"), say("wrote it in place"))
    t = box.term(rows=50)
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send("in place: " + scn(call("thread_spawn", name="inplace", task=inplace), call("thread_wait"), say("END")) + "\r")
    assert t.wait_for(r"END\s*\n", 30), t.screen.text()
    # The thread did write into the folder: what `/diff` and `/apply` do from here must leave that as it is.
    after = snapshot(box)
    assert after != before and box.read("value.txt") == "300\n"
    t.send("/diff t1\r")
    assert t.wait_for(r"t1 works in your folder, so it has no worktree", 10), t.screen.text()
    assert t.wait_for(r"Files pib saw it change: value\.txt", 5) and t.wait_for(r"\+300", 5), t.screen.text()
    assert snapshot(box) == after, "/diff changed the folder"
    t.send("/apply t1\r")
    assert t.wait_for(r"has no worktree to apply", 10), t.screen.text()
    t.send("\x04")
    assert t.close() == 0, t.status
    assert snapshot(box) == after and worktrees(box) == []
