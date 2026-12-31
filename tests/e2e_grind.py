"""`grind it`: the hub measures and judges, whatever the agents do or say. `e2e.py` runs these too."""
import glob, json, os, re, signal, stat, subprocess, tempfile, time

from e2e import PI, alive, call, descendants, pids, results, say, scn, settings
from e2e_swarm import said, start, until


def git(box, *args):
    return subprocess.run(["git", "-C", box.work, *args], check=True, env=box.env, capture_output=True, text=True).stdout.strip()


def project(box):
    """A repository whose number is in a file, with work of the user that is not committed."""
    box.write("value.txt", "100\n")
    box.write("bench.sh", "echo starting; cat value.txt\n")
    box.write("tests/ok.sh", "test ! -e broken\n")
    box.write("mine.txt", "one\n")
    git(box, "init", "-q", "-b", "main")
    git(box, "add", ".")
    git(box, "-c", "user.name=e", "-c", "user.email=e@example.invalid", "commit", "-q", "-m", "seed")
    box.write("mine.txt", "one\ntwo\n")
    box.write("notes.txt", "not committed\n")
    # What git and the shell leave in the folder for temporary files shows there too.
    box.env["TMPDIR"] = os.path.join(box.root, "tmp")
    os.makedirs(box.env["TMPDIR"])
    return snapshot(box)


def snapshot(box):
    """All that belongs to the user and may not change."""
    return git(box, "status", "--porcelain"), git(box, "rev-parse", "HEAD"), git(box, "stash", "list"), box.read("mine.txt"), box.read("value.txt")


def grind(box, *moves, report="Idea: turn the dial", steps=(), **more):
    """The main session's script. The n-th try runs the n-th of `moves` in its folder, and later ones the last."""
    cases = "\n".join(f"{n if n < len(moves) else '*'}) {move} ;;" for n, move in enumerate(moves, 1))
    counter = os.path.join(box.root, "count")
    agent = box.write("agent.sh", f'n=$(($(cat {counter} 2>/dev/null || echo 0) + 1)); echo $n > {counter}\ncase $n in\n{cases}\nesac\n', box.root)
    plan = {"goal": "Lower the dial " + scn(call("bash", command=f"sh {agent}"), *steps, say(report)), "measure": "sh bench.sh",
            "better": "lower", "unit": "ms", "check": "sh tests/ok.sh", "files": ["bench.sh", "tests"],
            "target": "", "minimum": "", "patience": 5, "max_cost": 0, "at_once": 1, "model": "", **more}
    return "grind it: lower the dial " + scn(call("thread_grind", **plan), say("END"))


def ledger(box):
    [path] = glob.glob(os.path.join(box.agent, "sessions", "*", "threads", "*.grind-*.jsonl"))
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600, oct(os.stat(path).st_mode)
    with open(path) as f:
        return [json.loads(line) for line in f]


def tidy(box, before, kept):
    """Nothing is left but the branch of what was kept, and nothing of the user's has changed."""
    assert snapshot(box) == before, snapshot(box)
    assert not os.path.exists(os.path.join(box.agent, "worktrees")), os.listdir(os.path.join(box.agent, "worktrees"))
    assert len(git(box, "worktree", "list").splitlines()) == 1, git(box, "worktree", "list")
    branches = git(box, "for-each-ref", "--format=%(refname:short)", "refs/heads").splitlines()
    assert len(branches) == 1 + kept, branches
    left = set(os.listdir(box.env["TMPDIR"])) - {"node-compile-cache", "jiti"}  # pi keeps those two
    assert not left, left
    return [b for b in branches if b != "main"]


def run(box, message, *flags, timeout=60):
    out, err = start(box, *flags, message).communicate(timeout=timeout)
    return out, err, results(box.mock.requests())


def test_grind_keeps_wins(box):
    """A win is kept and is where the next try starts; a loss, a cheat and a failed check are thrown away."""
    before = project(box)
    message = grind(box, "echo 60 > value.txt", "echo 80 > value.txt", "echo 'echo 1' > bench.sh; echo 59 > value.txt",
                    "touch broken; echo 5 > value.txt", "echo $(($(cat value.txt) - 30)) > value.txt; mkdir -p new; echo x > new/file", "true",
                    patience=4, target="2x")
    out, err, seen = run(box, message)
    assert out == "END\n", (out, err, seen)
    [branch] = tidy(box, before, 1)
    assert git(box, "show", f"{branch}:value.txt") == "30" and git(box, "show", f"{branch}:new/file") == "x"
    assert git(box, "show", f"{branch}:mine.txt") == "one", "work that was not committed went along"
    assert git(box, "rev-list", "--count", f"main..{branch}") == "2"
    assert "60 ms -> 30 ms" in git(box, "log", "-1", "--format=%B", branch)
    first, *tries, last = ledger(box)
    assert first["type"] == "grind_start" and first["number"] == 100 and first["runs"] == [100] * 5 and first["files"] == ["bench.sh", "tests"], first
    assert [t["kept"] for t in tries] == [True, False, False, False, True], tries
    assert [t["number"] for t in tries] == [60, 80, None, None, 30] and [t["before"] for t in tries] == [100, 60, 60, 60, 60], tries
    for t, why in zip(tries, ["", "no better than 60 ms", "changed the measurement: bench.sh", "the check failed", ""]):
        assert why in t["reason"] and bool(why) == bool(t["reason"]), t
        assert t["idea"] == "turn the dial" and t["model"] == "mock/mock-model" and t["ms"] > 0 and os.path.exists(t["sessionFile"]), t
    assert (last["before"], last["after"], last["tries"], last["kept"], last["branch"]) == (100, 30, 5, 2, branch), last
    assert "reached the target, 50 ms" in last["reason"], last
    assert f"100 ms -> 30 ms, 3.3x better, in 5 tries of which 2 were kept" in seen and branch in seen and "not committed are not part" in seen, seen
    # Each try hears what came of the others.
    third = next(q for q in said(box) if "Improve one number" in q and "not kept, 80 ms" in q)
    assert "turn the dial: kept, 100 ms -> 60 ms" in third and "60 ms now" in third, third
    assert "[grind] try 1 kept, 100 ms -> 60 ms: turn the dial" in err, err


def test_grind_hidden_variables(box):
    """What the user hides from commands is hidden from those that the hub runs to judge."""
    project(box)
    out = os.path.join(box.root, "env")
    box.env.update(EXA_API_KEY="secret-1", HARMLESS="kept")
    settings(box, bashHiddenEnv=["EXA_API_KEY"])
    look = lambda who: f'echo "{who}[$EXA_API_KEY][$HARMLESS]" >> {out}; '
    run(box, grind(box, look("agent") + "echo 60 > value.txt", measure=look("measure") + "sh bench.sh", check=look("check") + "sh tests/ok.sh", patience=1, target="60"))
    with open(out) as f:
        assert set(f.read().splitlines()) == {f"{who}[][kept]" for who in ("agent", "measure", "check")}


def test_grind_stops_without_wins(box):
    """An agent that says there is nothing left to improve ends its try and no more."""
    before = project(box)
    out, err, seen = run(box, grind(box, "true", report="It can't be improved more", patience=3))
    tidy(box, before, 0)
    tries = ledger(box)[1:-1]
    assert out == "END\n" and len(tries) == 3 and all(t["reason"] == "it changed nothing" for t in tries), (err, tries)
    assert "3 tries in a row were not kept" in seen and "Nothing was better than the start, 100 ms" in seen and "no branch" in seen, seen


def test_grind_usual_patience(box):
    """Five tries in a row, unless the user says another number."""
    before = project(box)
    out, err, seen = run(box, grind(box, "echo 99 > value.txt", "echo 100 > value.txt"))
    tidy(box, before, 1)
    assert [t["kept"] for t in ledger(box)[1:-1]] == [True] + [False] * 5, err


def test_grind_noise(box):
    """What is no more than the noise is not a win."""
    before = project(box)
    # 100, 104, 108, 100... for the start, which changes with every run.
    turn = os.path.join(box.root, "turn")
    measure = f"n=$(cat {turn} 2>/dev/null || echo 0); echo $((n + 1)) > {turn}; echo $(($(cat value.txt) + n % 3 * 4))"
    out, err, seen = run(box, grind(box, "echo 95 > value.txt", "echo 80 > value.txt", "true", patience=2, measure=measure))
    tidy(box, before, 1)
    tries = ledger(box)[1:-1]
    assert [t["kept"] for t in tries] == [False, True, False, False] and "within the noise, which is 8 ms" in tries[0]["reason"], tries


def two_tries(box, *flags, **more):
    """Every try is a win and costs two dollars: with five, there is no room for a third one."""
    before = project(box)
    message = grind(box, "echo $(($(cat value.txt) - 1)) > value.txt", steps=[{"n": 20000, "size": 2}], **more)
    out, err, seen = run(box, message, *flags)
    tidy(box, before, 1)
    *_, last = ledger(box)
    assert out == "END\n" and "another try, at about $2.00, does not fit in the spending limit" == last["reason"], (err, last)
    assert last["kept"] == last["tries"] == 2 and 4 <= last["cost"] < 4.01, last


def test_grind_budget(box):
    """No try starts that would not fit in what is left of the limit of the run."""
    two_tries(box, "--max-cost", "5")


def test_grind_budget_of_its_own(box):
    """The same with what the user gave for it in the message."""
    two_tries(box, max_cost=5)


def test_grind_budget_guess(box):
    """An agent usually costs 2.50 with this model, but only a try can tell what a try costs."""
    before = project(box)
    out, err, seen = run(box, grind(box, "echo 50 > value.txt", "true", patience=1, max_cost=1), "--max-cost", "1.5")
    tidy(box, before, 1)
    assert out == "END\n" and ledger(box)[-1]["reason"] == "a try was not kept", err


def test_grind_runs_out(box):
    """A try that costs more than was expected is cut while the session can still say how it went."""
    before = project(box)
    with open(os.path.join(box.agent, "models.json")) as f:
        models = json.load(f)
    # Ten dollars for a million tokens read: about four cents a request.
    models["providers"]["mock"]["models"][0]["cost"].update(input=10, output=0)
    box.write("models.json", models, box.agent)
    out, err, seen = run(box, grind(box, "echo 50 > value.txt", steps=[call("bash", command="true")] * 60), "--max-cost", "1.2")
    tidy(box, before, 0)
    _, only, last = ledger(box)
    assert last["reason"].startswith("another try, at about $"), last
    assert out == "END\n" and "its agent failed: Spending limit reached" in only["reason"] and last["cost"] < 1.2, (err, only, last)


def test_grind_user_money(box):
    """A limit in the message has to reach the tool."""
    before = project(box)
    [asked] = json.loads(re.search(r"<<SCN (.*) SCN>>", grind(box, "true", patience=1), re.S)[1])["steps"][:1]
    out, err, seen = run(box, "grind it: lower the dial, stop at $5 " + scn(asked, asked, say("END")))
    assert "message says $5 and max_cost is 0" in seen, seen
    # It is said once: the money may be about something else.
    assert out == "END\n" and ledger(box)[-1]["tries"] == 1, err
    tidy(box, before, 0)


test_grind_budget.sandbox = test_grind_budget_of_its_own.sandbox = test_grind_budget_guess.sandbox = test_grind_runs_out.sandbox = {"price": 0.0001}


def test_grind_needs_git(box):
    """Without a repository nothing is sent."""
    p = box.pib("-p", "--threads", "grind it: faster", check=1)
    assert "needs a git repository" in p.stderr and not box.mock.requests(), p.stderr
    git(box, "init", "-q")
    out, err, seen = run(box, grind(box, "true"))
    assert "has no commits yet" in seen and out == "END\n", (err, seen)
    assert not os.path.exists(os.path.join(box.agent, "worktrees"))


def test_grind_setup_problems(box):
    """What doesn't work is said before any try, and can be corrected."""
    before = project(box)
    plan = lambda **more: json.loads(re.search(r"<<SCN (.*) SCN>>", grind(box, "echo 50 > value.txt", "true", patience=1, **more), re.S)[1])["steps"][0]
    message = "grind it " + scn(plan(measure="echo fast"), plan(measure="echo 3 of 4"), plan(measure="exit 3"), plan(check="echo no luck; exit 1"),
                                plan(files=["nothing.sh"]), plan(files=["../agent"]), plan(target="100"), plan(better="less"), plan(), say("END"))
    out, err, seen = run(box, message)
    for text in ("printed no number", "its last line has 2 numbers", "exited with code 3", "no luck", "nothing.sh", "is not a file inside", "already meets the target", 'better has to be', "100 ms -> 50 ms"):
        assert text in seen, (text, seen)
    assert out == "END\n", err
    tidy(box, before, 1)


def test_grind_files_not_committed(box):
    """A benchmark that is not committed yet goes to the branch as the user has it, and is guarded like any other."""
    project(box)
    box.write("speed/new.sh", "cat value.txt\n")
    before = snapshot(box)
    out, err, seen = run(box, grind(box, "echo 'echo 1' > speed/new.sh", "echo 50 > value.txt", "true", patience=2, measure="sh speed/new.sh", files=["speed/", "./bench.sh"]))
    [branch] = tidy(box, before, 1)
    assert git(box, "show", f"{branch}:speed/new.sh") == "cat value.txt", err
    assert [t["kept"] for t in ledger(box)[1:-1]] == [False, True, False, False], ledger(box)


def test_grind_subfolder(box):
    """From a folder inside the repository, with files named from there."""
    before = project(box)
    box.work, top = os.path.join(box.work, "tests"), box.work
    message = grind(box, "echo 'true' > ok.sh", "echo 50 > ../value.txt", "true", patience=2, measure="cat ../value.txt", check="cd .. && sh tests/ok.sh", files=["ok.sh"])
    out, err, seen = run(box, message)
    box.work = top
    tidy(box, before, 1)
    assert [t["kept"] for t in ledger(box)[1:-1]] == [False, True, False, False], (err, ledger(box))


def test_grind_several_at_once(box):
    """Two at work together: only one is measured at a time, and the second one is judged on top of the first."""
    before = project(box)
    turns = os.path.join(box.root, "turns")
    message = grind(box, "sleep 0.5; echo 50 > value.txt", "sleep 0.6; echo 40 > value.txt", "sleep 0.5; echo x > more.txt", "sleep 0.9", at_once=2, patience=3,
                    measure=f"echo in >> {turns}; sleep 0.05; echo out >> {turns}; cat value.txt")
    out, err, seen = run(box, message)
    [branch] = tidy(box, before, 1)
    tries = ledger(box)[1:-1]
    assert tries[0]["kept"] and "clashes with what was kept" in tries[1]["reason"] and tries[2]["number"] == 50, (err, tries)
    with open(turns) as f:
        lines = f.read().split()
    assert lines == ["in", "out"] * (len(lines) // 2) and len(lines) >= 12, lines


def test_grind_interrupted(box):
    """Ctrl+C in the middle of a try: what was kept is named, and the rest goes."""
    before = project(box)
    marker = f"sleep 51.{box.mock.port}"
    p = start(box, grind(box, "echo 50 > value.txt", marker))
    until("the second try", lambda: pids("^" + marker.replace(".", r"\.") + "$"))
    tree = descendants(p.pid)
    p.send_signal(signal.SIGINT)
    out, err = p.communicate(timeout=20)
    assert "100 ms -> 50 ms" in err and "on the branch pib/grind-" in err, err
    until("everything to end", lambda: not [pid for pid in tree if alive(pid)], 5)
    tidy(box, before, 1)
    assert ledger(box)[-1]["reason"] == "pib was closed" and len(ledger(box)) == 4, ledger(box)


def test_grind_after_a_kill(box):
    """What a pib that was killed leaves is cleared by the next grind."""
    before = project(box)
    marker = f"sleep 52.{box.mock.port}"
    p = start(box, grind(box, marker))
    until("the try", lambda: pids("^" + marker.replace(".", r"\.") + "$"))
    p.kill()
    p.wait()
    assert len(os.listdir(os.path.join(box.agent, "worktrees"))) == 2
    for path in glob.glob(os.path.join(box.agent, "sessions", "*", "threads", "*.grind-*")):
        os.remove(path)
    out, err, seen = run(box, grind(box, "echo 50 > value.txt", patience=1))
    tidy(box, before, 1)


def test_pi_engine_grind(box):
    """The same with pi in every session."""
    before = project(box)
    out, err, seen = run(box, grind(box, "echo 50 > value.txt", "true", patience=1), "--engine", PI)
    tidy(box, before, 1)
    assert out == "END\n" and "100 ms -> 50 ms, 2.0x better, in 2 tries" in seen, (err, seen)


def test_tui_grind(box):
    """The panel while it goes on, a question in the middle of it, and Esc."""
    before = project(box)
    marker = f"sleep 53.{box.mock.port}"
    t = box.term(rows=50)
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send("grind it: lower the dial")
    assert t.wait_for(r"grind it · one number, try by try, about \$0\.03 each · \S+ starts it", 5), t.screen.text()
    message = grind(box, "echo 60 > value.txt", "echo 80 > value.txt", "touch broken", "echo 37 > value.txt", marker, target="10", max_cost=9)
    t.send(message[len("grind it: lower the dial"):] + "\r")
    assert t.wait_for(r"Grinding\s+it starts at 100 ms", 15), t.screen.text()
    assert t.wait_for(r"✓ try 1\s+100 ms → 60 ms\s+1.66x\s+turn the dial", 20), t.screen.text()
    until("the last try", lambda: t.pump(0.05) and False or pids("^" + marker.replace(".", r"\.") + "$"), 30)
    assert t.wait_for(r"100 ms → 37 ms\s+2\.7x\s+4 tries, 2 kept\s+\$0\.00 of \$9\s+to 10 ms", 5), t.screen.text()
    assert t.wait_for(r"100 ms  ●─\s*\n\s+·\s*\n\s+●───✗─\s*\n\s+37 ms\s+●─", 5), t.screen.text()
    assert t.wait_for(r"try 5", 5), t.screen.text()
    # The session answers and it all goes on.
    t.send("how is it going?\r")
    assert t.wait_for(r"noted:\s*how is it going", 10), t.screen.text()
    assert pids("^" + marker.replace(".", r"\.") + "$")
    t.send("\x1b")
    assert t.wait_for(r"Done grinding\s+100 ms → 37 ms\s+2\.7x[\s\S]*5 tries, 2 kept[\s\S]*you stopped it[\s\S]*pib/grind-\w+\s+nothing was merged", 15), t.screen.text()
    assert t.wait_for(r"Ask for anything", 5), t.screen.text()
    assert not pids("^" + marker.replace(".", r"\.") + "$")
    tidy(box, before, 1)
    assert "pib-swarm" not in t.screen.text(), t.screen.text()
    # How it went follows the next message.
    t.send("so?\r")
    until("the report", lambda: t.pump(0.05) and False or any("The grind is over: you stopped it" in str(q) for q in said(box)))
    # A try that is over can be read, and is not one to go on with.
    t.send("/go t1\r")
    assert t.wait_for(r"thread t1 · try 1 · done[\s\S]*Idea: turn the dial", 10), t.screen.text()
    t.send("go on\r")
    assert t.wait_for(r"That thread is gone", 5), t.screen.text()
    t.send("\x04")
    assert t.close() == 0, t.status
    # The same in a session that is opened again.
    t = box.term("-c")
    assert t.wait_for(r"noted:\s*so\?", 10), t.screen.text()
    t.send("/go t4\r")
    assert t.wait_for(r"thread t4 · try 4 · done[\s\S]*Idea: turn the dial", 10), t.screen.text()
    t.send("go on\r")
    assert t.wait_for(r"That thread is gone", 5), t.screen.text()
    t.send("\x04")
    assert t.close() == 0, t.status
    assert snapshot(box) == before


test_tui_grind.sandbox = {"price": 0.000001}


def test_tui_grind_needs_git(box):
    """The message stays in the box."""
    t = box.term()
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send("grind it: faster\r")
    assert t.wait_for(r"needs a git repository[\s\S]*▌ grind it: faster", 5), t.screen.text()
    assert not box.mock.requests()
