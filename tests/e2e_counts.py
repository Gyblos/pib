"""Tests of the lines that each thread is said to have changed, whichever tool it used. Run by tests/e2e.py."""
import glob, json, os, subprocess

from e2e import call, say, scn
from e2e_crew import ENTER, edit, end, start, swarm

REPORT = "cat > src/report.js <<'END'\nconst lines = [1, 2, 3];\nexport const total = lines.length;\nEND\n"
TEST = "mkdir -p test && python3 - <<'END'\nopen('test/report.test.js', 'w').write('one\\ntwo\\nthree\\nfour\\n')\nEND\n"


def git(box, *args):
    who = ["-c", "user.name=e2e", "-c", "user.email=e2e@example.invalid"]
    return subprocess.run(["git", "-C", box.work, *who, *args], check=True, env=box.env, capture_output=True, text=True).stdout


def some_project(box, repo=True):
    box.write("README.md", "# A smal project\n")
    box.write("src/report.js", "export const total = 3;\n")
    if repo:
        git(box, "init", "-q")
        git(box, "add", ".")
        git(box, "commit", "-qm", "first")


def index(box):
    s = os.stat(os.path.join(box.work, ".git", "index"))
    return s.st_ino, s.st_mtime_ns


def test_counts_alone(box):
    """What one thread changes with commands, also when it commits it and when it takes a part back."""
    some_project(box)
    before = index(box)
    t, see = start(box, cols=120)
    task = scn(call("bash", command=REPORT), call("bash", command=TEST + "echo x > gone; echo y >> README.md"), call("bash", command="rm gone; git checkout -q README.md"), say("The report is done."))
    t.send(swarm({"reporter": task, "other": scn(call("bash", command="sleep 2.5"), say("nothing to do"))}, "Both are done.") + ENTER)
    see(r"\n✓ swarm it  2 of 2   \+6 -1 in 2 files ")
    see(r"Both are done\.")
    end(t)
    # Only the checkout of the thread wrote the index, and nothing of it is in the sessions.
    assert index(box) != before
    assert sorted(git(box, "status", "--porcelain", "--untracked-files=all").split("\n")) == ["", " M src/report.js", "?? test/report.test.js"]
    for path in glob.glob(box.root + "/**/*.jsonl", recursive=True):
        text = open(path).read()
        assert "file_changes" not in text and '"was"' not in text, path


def test_counts_two(box):
    """One edits and the other uses commands, at the same time in the same folder: each has its own."""
    some_project(box)
    before = index(box)
    jobs = {
        "typo": scn(call("bash", command="sleep 0.5"), edit("README.md", "smal", "small"), call("bash", command="sleep 1"), say("typo is over")),
        "report": scn(call("bash", command=REPORT + "sleep 1"), call("bash", command=TEST), say("report is over")),
    }
    t, see = start(box, cols=120)
    t.send(swarm(jobs, "Both are done.") + ENTER)
    see(r"\n✓ swarm it  2 of 2   \+7 -2 in 3 files ")
    see(r"Both are done\.")
    end(t)
    assert index(box) == before and not os.path.exists(os.path.join(box.work, ".git", "index.lock"))
    assert "small" in box.read("README.md")


def test_counts_same_file(box):
    """Two commands that run at the same time and see the same change: it is of neither, and counts once."""
    some_project(box)
    jobs = {
        "north": scn(call("bash", command="sleep 1; echo a >> README.md; sleep 1"), say("north is over")),
        "south": scn(call("bash", command="sleep 4"), call("bash", command="echo a > south.txt; echo b >> south.txt; sleep 2"), call("bash", command="sleep 3"), say("south is over")),
        "west": scn(call("bash", command="sleep 6"), say("west is over")),
    }
    t, see = start(box, cols=120)
    t.send(swarm(jobs, "All are done.") + ENTER)
    # Its own row says what it reports, not lines that may be of the others.
    text = see(r"─✓ north .*north is over")
    # Once nothing else runs, what is only of one is told as of it.
    see(r"\n✓ swarm it  3 of 3   \+3 -0 in 2 files ")
    see(r"All are done\.")
    end(t)


def test_counts_main(box):
    """What the main session changes while a command of a thread runs is not of the thread."""
    some_project(box)
    jobs = {"parallel": [call("thread_spawn", task=scn(call("bash", command=c), say("over")), name=n) for n, c in (("slow", "sleep 2.5; echo a > slow.txt"), ("other", "sleep 0.1"))]}
    main = scn(jobs, call("bash", command="sleep 0.5"), edit("README.md", "smal", "small"), call("bash", command="echo m > main.txt"), call("thread_wait"), say("Both are back."))
    t, see = start(box, cols=120)
    t.send(main + ENTER)
    # `main.txt` may be of either: only the command of the thread saw it as well as the one of the session.
    see(r"2 threads  2 of 2   \+2 -0 in 2 files ")
    see(r"Both are back\.")
    end(t)


def test_counts_no_repository(box):
    """Without a repository nobody knows what a command changed, and nothing is said of it."""
    some_project(box, repo=False)
    jobs = {
        "typo": scn(edit("README.md", "smal", "small"), say("typo is over")),
        "report": scn(call("bash", command=REPORT), say("report is over")),
    }
    t, see = start(box, cols=120)
    t.send(swarm(jobs, "Both are done.") + ENTER)
    see(r"\n✓ swarm it  2 of 2   \+1 -1 in 1 file ")
    see(r"Both are done\.")
    end(t)


def test_counts_in_json(box):
    """With --mode json a hub counts what its threads change too, so the changes of each thread are said."""
    box.write("a.txt", "one\n")
    p = box.pib("--mode", "json", "--threads", "--no-session", scn(call("thread_spawn", name="one", task=scn(edit("a.txt", "one", "1\n2"), say("done"))), call("thread_wait"), say("END")))
    lines = [json.loads(line) for line in p.stdout.splitlines() if line.strip()]
    changes = [line["event"] for line in lines if line.get("type") == "thread_event" and line["event"].get("type") == "file_changes"]
    assert len(changes) == 1 and changes[0]["files"][0]["path"].endswith("a.txt"), p.stdout
