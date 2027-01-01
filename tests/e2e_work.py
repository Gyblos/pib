"""`/diff`, `/apply` and `/discard`, and the megacook candidates: what a thread changed in its worktree, and
what the user does with it. `e2e.py` runs these too."""
import glob, json, os, re, shutil, subprocess, time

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
    # The identity is the repository's, so that a commit of a thread works on any machine, not only on one with a name.
    git(box, "config", "user.name", "e2e")
    git(box, "config", "user.email", "e2e@example.invalid")
    git(box, "add", ".")
    git(box, "commit", "-q", "-m", "seed")
    box.write("mine.txt", "one\ntwo\n")
    box.write("notes.txt", "not committed\n")
    return snapshot(box)


def snapshot(box):
    """What belongs to the user and may not change while pib looks at a thread: status, HEAD, the branches that
    are not pib's, and the files themselves."""
    return (git(box, "status", "--porcelain"), git(box, "rev-parse", "HEAD"),
            [r for r in git(box, "for-each-ref", "--format=%(refname)", "refs/heads").split() if not r.startswith("refs/heads/pib/")],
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
    assert t.wait_for(r"\nwt  3 files  \+3 -1\n", 10), t.screen.text()
    t.send("/diff wt\r")
    assert t.wait_for(r"wt  3 files  \+3 -1\n[\s\S]*\nwt  3 files  \+3 -1\n", 10), t.screen.text()
    assert t.wait_for(r"New after\.txt  \+1 -0\n[\s\S]*New made\.txt  \+1 -0\n[\s\S]*Edit value\.txt  \+1 -1\n\s+1 - +100\n\s+1 \+ +200\n", 5), t.screen.text()
    assert t.wait_for(r"/apply wt puts it in your folder · /discard wt throws it away", 5), t.screen.text()
    assert snapshot(box) == before, "/diff changed the folder"
    t.send("/apply wt\r")
    assert t.wait_for(r"✓ wt  in your folder now  3 files  \+3 -1\n  Nothing is committed", 10), t.screen.text()
    assert box.read("value.txt") == "200\n" and box.read("made.txt") == "made\n" and box.read("after.txt") == "after\n"
    assert box.read("mine.txt") == "one\ntwo\n" and box.read("notes.txt") == "not committed\n"
    assert git(box, "rev-parse", "HEAD") == before[1], "a commit was made in the folder"
    assert " M value.txt" in git(box, "status", "--porcelain"), git(box, "status", "--porcelain")
    [name] = worktrees(box)
    after_apply = snapshot(box)
    # It is asked first, and Enter keeps it.
    t.send("/discard wt\r")
    assert t.wait_for(r"Throw away the work of wt\? ─[\s\S]*3 files  \+3 -1  after\.txt, made\.txt, value\.txt\n\s+1 commit on pib/\S+ lost, unless you have merged it\.\n[\s\S]*❯ No, keep it", 10), t.screen.text()
    t.send("\r")
    assert t.wait_for(r"Ask for anything", 5) and worktrees(box) == [name], worktrees(box)
    # On the board, `D` asks the same way.
    t.send("/threads\r")
    assert t.wait_for(r"Threads", 10), t.screen.text()
    t.send("D")
    assert t.wait_for(r"Throw away the work of wt\?[\s\S]*Yes, throw it away", 10), t.screen.text()
    assert worktrees(box) == [name], worktrees(box)
    t.send("2\r")
    assert t.wait_for(r"✓ wt  its work is thrown away", 15), t.screen.text()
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
    assert "Some of its work is committed on pib/" in seen and "1 file not committed" in seen, seen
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
    # The card names the command that asks first: /discard t2 shows what goes, and only /discard t2 yes removes it.
    assert t.wait_for(r"/discard t2\.", 5) and "/discard t2 yes" not in t.screen.text(), t.screen.text()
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
    see(r"hero  2 files  \+2 -1")
    t.send("D")
    see(r"Throw away the work of hero\?[\s\S]*❯ No, keep it")
    t.send("\x1b", 0.3)
    assert not os.path.exists(os.path.join(box.work, "made.txt"))
    t.send("a")
    see(r"✓ hero  in your folder now  2 files  \+2 -1")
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
    assert t.wait_for(r"inplace  1 file  \+1 -1\n[\s\S]*Edit value\.txt  \+1 -1\n[\s\S]*\+ +300", 10), t.screen.text()
    assert t.wait_for(r"inplace works in your folder, so this is what your folder has changed", 5), t.screen.text()
    assert snapshot(box) == after, "/diff changed the folder"
    t.send("/apply t1\r")
    assert t.wait_for(r"inplace works in your folder, so it has no worktree to apply", 10), t.screen.text()
    t.send("\x04")
    assert t.close() == 0, t.status
    assert snapshot(box) == after and worktrees(box) == []


def thread_in(box, command, name="w", **more):
    """Starts a thread that runs `command` in its worktree, and waits until it has answered."""
    t = box.term(rows=60, cols=150)
    assert t.wait_for(r"/help", 15), t.screen.text()
    task = scn(call("bash", command=command), say("did it"))
    t.send("work it: " + scn(call("thread_spawn", task=task, name=name, worktree=True, **more), call("thread_wait"), say("ALL OVER")) + "\r")
    assert t.wait_for(r"ALL OVER\s*\n", 60), t.screen.text()
    return t


def test_tui_work_linked_folder(box):
    """The user works in a linked worktree, not in the checkout: `/apply` goes to that folder, and the checkout stays."""
    main = os.path.join(box.root, "main")
    os.makedirs(main)
    box.write("src/a.txt", "one\ntwo\nthree\n", main)
    subprocess.run(["git", "init", "-q", "-b", "main", main], check=True, env=box.env)
    subprocess.run(["git", "-C", main, "add", "."], check=True, env=box.env)
    subprocess.run(["git", "-C", main, "-c", "user.name=e2e", "-c", "user.email=e2e@example.invalid", "commit", "-qm", "start"], check=True, env=box.env)
    os.rmdir(box.work)
    subprocess.run(["git", "-C", main, "worktree", "add", "-q", "-b", "mine", box.work], check=True, env=box.env)
    before = subprocess.run(["git", "-C", main, "status", "--porcelain"], check=True, env=box.env, capture_output=True, text=True).stdout
    t = thread_in(box, "echo new >src/new.txt")
    t.send("/apply t1\r")
    assert t.wait_for(r"✓ w  in your folder now  1 file  \+1 -0", 15), t.screen.text()
    assert os.path.exists(os.path.join(box.work, "src", "new.txt")), "the changes did not reach the linked folder"
    assert not os.path.exists(os.path.join(main, "src", "new.txt")), "the changes went to the checkout"
    assert subprocess.run(["git", "-C", main, "status", "--porcelain"], check=True, env=box.env, capture_output=True, text=True).stdout == before
    t.send("\x04")
    assert t.close() == 0, t.status


def test_tui_work_noprefix(box):
    """With the user's `diff.noprefix` the file keeps its name, and the change goes in with the user's other settings."""
    repo(box)
    git(box, "config", "diff.noprefix", "true")
    git(box, "config", "diff.mnemonicPrefix", "true")
    git(box, "config", "apply.whitespace", "fix")
    git(box, "config", "diff.submodule", "log")
    t = thread_in(box, "mkdir -p src && echo new >src/new.txt")
    t.send("/apply t1\r")
    assert t.wait_for(r"✓ w  in your folder now  1 file  \+1 -0", 15), t.screen.text()
    assert box.read("src/new.txt") == "new\n" and not os.path.exists(os.path.join(box.work, "new.txt"))
    assert git(box, "status", "--porcelain", "-uall", "--", "src") == "?? src/new.txt", git(box, "status", "--porcelain", "-uall")
    t.send("\x04")
    assert t.close() == 0, t.status


def test_tui_work_other_branch(box):
    """The agent changed to a branch of the user's: a work that does not fit is not committed there."""
    repo(box)
    git(box, "branch", "release")
    release = git(box, "rev-parse", "release")
    t = thread_in(box, "git checkout -q release && echo agent >> value.txt")
    # The user changes the same file in their own branch, so the work does not fit their folder.
    box.write("value.txt", "mine\n")
    git(box, "commit", "-qam", "mine")
    t.send("/apply t1\r")
    assert t.wait_for(r"HEAD of its worktree is on\s+release", 15), t.screen.text()
    assert git(box, "rev-parse", "release") == release, "the branch of the user changed"
    t.send("\x04")
    assert t.close() == 0, t.status


def test_tui_work_forced_file(box):
    """A file the thread added with `git add -f` is in what `/discard` names, and `/apply` puts it in the folder."""
    repo(box)
    # `dist/` is ignored, so only a forced add puts its files in the repository.
    box.write(".gitignore", "dist/\n")
    git(box, "add", ".gitignore")
    git(box, "commit", "-qm", "ignore dist")
    t = thread_in(box, "mkdir dist && echo built >dist/out && git add -f dist/out && git commit -qm built")
    t.send("/discard t1\r")
    # The plan names it among the changed files, not only the command that the thread ran.
    assert t.wait_for(r"Throw away the work of w\?[\s\S]*1 file  \+1 -0  dist/out", 15), t.screen.text()
    t.send("\x1b", 0.3)
    t.send("/apply t1\r")
    assert t.wait_for(r"✓ w  in your folder now  1 file  \+1 -0", 15), t.screen.text()
    assert box.read("dist/out") == "built\n"
    t.send("\x04")
    assert t.close() == 0, t.status


def test_tui_work_after_discard(box):
    """Writing to a thread whose worktree was discarded says so, rather than blaming the program that starts it."""
    repo(box)
    t = thread_in(box, "echo x >src/b")
    t.send("/discard t1 yes\r")
    assert t.wait_for(r"✓ w  its work is thrown away", 15), t.screen.text()
    t.send("/go t1\r")
    assert t.wait_for(r"Write to it", 10), t.screen.text()
    t.send("still here?\r")
    assert t.wait_for(r"its worktree was discarded", 20), t.screen.text()
    assert "Could not start" not in t.screen.text(), t.screen.text()
    t.send("\x04")
    assert t.close() == 0, t.status


def test_work_record_keeps_the_work(box):
    """What a thread left is in its record, so that it is still there when the session is opened again."""
    repo(box)
    box.pib("-p", "--threads", scn(call("thread_spawn", task=scn(call("bash", command="echo b > loose.txt"), say("done")), name="wt", worktree=True), call("thread_wait"), say("END")))
    [record] = [p for p in glob.glob(os.path.join(box.agent, "sessions", "*", "threads", "*.jsonl")) if re.fullmatch(r"[0-9a-f-]+\.jsonl", os.path.basename(p))]
    with open(record) as f:
        lines = [json.loads(line) for line in f if line.strip()]
    made = [doc for doc in lines if doc.get("id") == "t1"][-1]
    assert "Its work is not committed" in made.get("work", ""), made


def test_tui_work_diff_escapes(box):
    """A file can hold terminal escapes: `/diff` shows them as text, and none of them reaches the terminal."""
    repo(box)
    t = thread_in(box, r"printf 'a\033]0;HACKED\007\033[31mred\n' >src/e.txt 2>/dev/null || { mkdir -p src; printf 'a\033]0;HACKED\007\033[31mred\n' >src/e.txt; }")
    start = len(t.raw)
    t.send("/diff t1\r")
    assert t.wait_for(r"\nw  1 file  \+1 -0", 15), t.screen.text()
    assert b"\x1b]0;HACKED" not in t.raw[start:], "an escape of the file reached the terminal"
    t.send("\x04")
    assert t.close() == 0, t.status


def test_work_report_does_not_wait_for_git(box):
    """A thread's report goes without the look at its work when git is slow, instead of holding up the main session."""
    repo(box)
    slow = os.path.join(box.root, "slow")
    box.write("git", f'#!/bin/sh\ncase " $* " in *" status --porcelain=v1 "*) sleep 20;; esac\nexec "{shutil.which("git")}" "$@"\n', slow)
    os.chmod(os.path.join(slow, "git"), 0o755)
    box.env["PATH"] = slow + os.pathsep + box.env["PATH"]
    began = time.time()
    p = box.pib("-p", "--threads", scn(call("thread_spawn", task=scn(call("bash", command="echo b > loose.txt"), say("the report")), name="wt", worktree=True), call("thread_wait"), say("END")))
    assert "END" in p.stdout and "the report" in results(box.mock.requests()), p.stdout
    assert time.time() - began < 15, time.time() - began


def test_tui_work_second_apply(box):
    """A thread goes on after `/apply`, and the next one brings only what is new."""
    repo(box)
    t = thread_in(box, "echo 200 > value.txt; echo made > made.txt")
    t.send("/apply t1\r")
    assert t.wait_for(r"✓ w  in your folder now  2 files  ", 15), t.screen.text()
    t.send("/go t1\r")
    assert t.wait_for(r"Write to it", 5), t.screen.text()
    t.send(scn(call("bash", command="echo more >> made.txt; echo third > third.txt"), say("went on")) + "\r")
    assert t.wait_for(r"\n\s*went on\s*\n", 15), t.screen.text()
    t.send("/main\r")
    t.send("/apply t1\r")
    assert t.wait_for(r"✓ w  in your folder now  2 files, new since the last /apply", 15), t.screen.text()
    assert (box.read("value.txt"), box.read("made.txt"), box.read("third.txt"), box.read("mine.txt")) == ("200\n", "made\nmore\n", "third\n", "one\ntwo\n")
    t.send("/apply t1\r")
    assert t.wait_for(r"nothing new since the last /apply", 15), t.screen.text()
    t.send("\x04")
    assert t.close() == 0, t.status
