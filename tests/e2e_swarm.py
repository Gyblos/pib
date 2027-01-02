"""What can go wrong when many threads work at once: processes that die, a provider that is silent or
says no, huge messages, a slow git. `e2e.py` runs these too."""
import os, shutil, signal, subprocess, time

from e2e import PIB, alive, call, descendants, pids, results, say, scn, thinking_models
from vt import let_pass


def start(box, *args):
    return subprocess.Popen([PIB, "-p", "--threads", *args], cwd=box.work, env=box.env, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def until(what, check, seconds=15):
    end = time.time() + seconds
    while not (found := check()):
        assert time.time() < end, f"{what}: not in {seconds} s"
        let_pass(0.05)
    return found


def spawn(task, name, **more):
    return call("thread_spawn", task=task, name=name, **more)


def sessions_of(p):
    """The pids of the session processes under the hub."""
    commands = lambda pid: subprocess.run(["ps", "-ww", "-o", "command=", "-p", str(pid)], capture_output=True, text=True).stdout
    return [pid for pid in descendants(p.pid) if "--mode rpc" in commands(pid)]


def test_swarm_hub_killed(box):
    """Nothing keeps running, and spending, after the hub is killed outright."""
    marker = f"sleep 47.{box.mock.port}"
    p = start(box, scn(spawn(scn(call("bash", command=marker), say("never")), "s"), call("thread_wait"), say("never")))
    until("the command", lambda: pids("^" + marker.replace(".", r"\.") + "$"))
    tree = descendants(p.pid)
    p.kill()
    p.wait()
    until("everything to end", lambda: not [pid for pid in tree if alive(pid)], 5)


def test_swarm_thread_killed(box):
    """A thread that dies is reported, and the others go on."""
    marker = f"sleep 48.{box.mock.port}"
    slow = scn(call("bash", command="sleep 2"), say("survivor report"))
    main = scn({"parallel": [spawn(scn(call("bash", command=marker), say("never")), "victim"), spawn(slow, "survivor")]},
               call("thread_wait"), say("END"))
    p = start(box, main)
    until("the command", lambda: pids("^" + marker.replace(".", r"\.") + "$"))
    thread = int(subprocess.run(["ps", "-o", "ppid=", "-p", pids("^" + marker.replace(".", r"\.") + "$")[0]], capture_output=True, text=True).stdout)
    tree = [thread, *descendants(thread)]
    os.kill(thread, signal.SIGKILL)
    out, _ = p.communicate(timeout=20)
    seen = results(box.mock.requests())
    assert out == "END\n" and "survivor report" in seen and "failed" in seen, (out, seen)
    until("its command to end", lambda: not [pid for pid in tree if alive(pid)], 3)


def test_swarm_refused(box):
    """Twenty threads are told to slow down at once, and all finish."""
    jobs = [spawn(scn({"status": 429, "times": 2, "i": i}, say(f"report {i}.")), f"j{i}") for i in range(20)]
    p = start(box, "--max-threads", "20", scn({"parallel": jobs}, call("thread_wait"), say("END")))
    out, err = p.communicate(timeout=50)
    seen = results(box.mock.requests())
    assert out == "END\n" and all(f"report {i}." in seen or "recovered" in seen for i in range(20)), err
    assert seen.count(", done") == 20, seen


def test_swarm_silent(box):
    """A provider that never answers one thread does not hold up the others for ever, and that is known later."""
    box.write("settings.json", {"defaultProvider": "mock", "defaultModel": "mock-model", "httpIdleTimeoutMs": 1500,
                                "retry": {"maxRetries": 0}}, box.agent)
    main = scn({"parallel": [spawn(scn({"wait": 600_000, "text": "late"}), "mute"), spawn(scn(say("quick report")), "quick")]},
               call("thread_wait"), say("END"))
    out, err = start(box, main).communicate(timeout=20)
    seen = results(box.mock.requests())
    assert out == "END\n" and "quick report" in seen and "stopped responding" in seen, (out, err, seen)
    box.pib("-p", "--threads", "-c", scn(call("thread_wait", ids=["mute"]), say("listed")))
    again = box.mock.requests()[-1]["toolResults"][-1]["text"]
    assert ", failed:" in again and "Error: " in again and "stopped responding" in again, again


def test_swarm_large_messages(box):
    """Messages far larger than a pipe, both ways at once."""
    box.write("wide.txt", "".join(f"{i:06d} " + "x" * 90 + "\n" for i in range(500)))
    busy = scn(*[call("read", path="wide.txt")] * 40, say("busy report"))
    big = "y" * 700_000
    main = scn(spawn(busy, "busy"), *[call("thread_send", to="busy", message=big)] * 3, call("thread_wait"), say("END"))
    box.write("main.txt", main)
    out, err = start(box, "@main.txt").communicate(timeout=40)
    assert out == "END\n", (out[-300:], err[-1000:])
    assert max(q["bytes"] for q in box.mock.requests()) > 2_000_000, "the messages did not get there whole"


test_swarm_large_messages.sandbox = {"window": 50_000_000}


def test_swarm_finished_threads_leave(box):
    """A finished thread gives its memory back while the main session works on."""
    marker = f"sleep 4.{box.mock.port}"
    jobs = [spawn(scn(say(f"r{i}")), f"j{i}") for i in range(10)]
    p = start(box, "--max-threads", "10", scn({"parallel": jobs}, call("thread_wait"), call("bash", command=marker), say("END")))
    until("the last command", lambda: pids("^" + marker.replace(".", r"\.") + "$"))
    time.sleep(1)
    left = sessions_of(p)
    p.communicate(timeout=20)
    assert len(left) == 1, f"{len(left)} sessions are still open: the main one and {len(left) - 1} finished threads"


def test_swarm_back_from_the_file(box):
    """A thread whose process has gone comes back with its memory when someone writes to it."""
    main = scn(spawn(scn(say("first report")), "talker"), call("thread_wait"), call("bash", command="sleep 2"),
               call("thread_send", to="talker", message="and one more thing"), call("thread_wait", ids=["talker"]),
               call("bash", command="sleep 2"), call("thread_send", to="talker", message="and another"),
               call("thread_wait", ids=["talker"]), say("END"))
    out, err = start(box, main).communicate(timeout=30)
    asked = [q for q in box.mock.requests() if (q.get("lastUser") or "").startswith("[Message") and "and another" in q["lastUser"]]
    assert out == "END\n" and len(asked) == 1, (out, err)
    assert asked[0]["messages"] == 5, f"it remembers {asked[0]['messages']} messages instead of 5"


def test_swarm_many_worktrees(box):
    """Twelve worktrees asked for at once, each with its own change."""
    git = ["git", "-c", "user.name=e", "-c", "user.email=e@example.invalid", "-C", box.work]
    for args in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "seed"]):
        subprocess.run([*git, *args], check=True, env=box.env)
    jobs = [spawn(scn(call("write", path=f"f{i}.txt", content="x"), say(f"tree {i}.")), f"w{i}", worktree=True) for i in range(12)]
    out, err = start(box, "--max-threads", "12", scn({"parallel": jobs}, call("thread_wait"), say("END"))).communicate(timeout=40)
    seen = results(box.mock.requests())
    assert out == "END\n" and all(f"tree {i}." in seen for i in range(12)), (err, seen[:3000])
    folder = os.path.join(box.agent, "worktrees")
    assert sorted(f for d in os.listdir(folder) for f in os.listdir(os.path.join(folder, d)) if f.endswith(".txt")) == sorted(f"f{i}.txt" for i in range(12))


def test_swarm_worktree_while_another_goes(box):
    """git fails to add a worktree when another one goes meanwhile, and leaves the branch. pib tries again,
    and if it can't be, no branch stays."""
    git = ["git", "-c", "user.name=e", "-c", "user.email=e@example.invalid", "-C", box.work]
    for args in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "seed"]):
        subprocess.run([*git, *args], check=True, env=box.env)
    bin_dir, real = os.path.join(box.root, "bin"), shutil.which("git")
    tries = os.path.join(box.root, "tries")
    box.write("git", f"""#!/bin/sh
case " $* " in *" worktree add "*) ;; *) exec {real} "$@" ;; esac
echo x >>'{tries}'
[ $(wc -l <'{tries}') -gt "$FAILS" ] && exec {real} "$@"
new=; for a; do [ "$new" = -b ] && {real} -C "$2" branch "$a"; new=$a; done
echo "fatal: failed to read .git/worktrees/other/commondir: No such file or directory" >&2; exit 128
""", bin_dir)
    os.chmod(os.path.join(bin_dir, "git"), 0o755)
    branches = lambda: subprocess.run([real, "-C", box.work, "for-each-ref", "--format=%(refname)", "refs/heads/pib"], capture_output=True, text=True, env=box.env).stdout.split()
    path = box.env["PATH"]
    for fails, said, left in (("2", "the tree is mine", 1), ("99", "Cannot create a worktree: fatal: failed to read", 0)):
        open(tries, "w").close()
        box.env.update(PATH=f"{bin_dir}:{path}", FAILS=fails)
        before, had = len(box.mock.requests()), branches()
        out, err = start(box, scn({"parallel": [spawn(scn(say("the tree is mine")), "w", worktree=True)]}, call("thread_wait"), say("END"))).communicate(timeout=20)
        seen = results(box.mock.requests()[before:])
        made = [b for b in branches() if b not in had]
        assert out == "END\n" and said in seen and len(made) == left, (fails, out, err, made, seen[:2000])


def test_swarm_few_files_allowed(box):
    """Sixty-four threads where a program may open 256 files unless it asks for more, as in a macOS terminal."""
    few_files(box, "-S")


def test_swarm_few_files_for_good(box):
    """The same when it can't have more: those that don't fit wait for the others."""
    few_files(box, "-SH")


def few_files(box, flag):
    jobs = [spawn(scn(call("bash", command="sleep 1"), say(f"r{i}.")), f"j{i}") for i in range(64)]
    main = scn({"parallel": jobs}, call("thread_wait"), say("END"))
    p = subprocess.Popen(["/bin/sh", "-c", f'ulimit {flag} -n 256; exec "$0" "$@"', PIB, "-p", "--threads", "--max-threads", "64", main],
                         cwd=box.work, env=box.env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    out, err = p.communicate(timeout=50)
    seen = results(box.mock.requests())
    missing = [i for i in range(64) if f"r{i}." not in seen]
    assert out == "END\n" and not missing, (missing, err[-600:])


def test_swarm_more_than_64(box):
    """Seventy small jobs, in turns of ten."""
    turns = [{"parallel": [spawn(scn(say(f"r{t}-{i}.")), f"j{t}-{i}") for i in range(10)]} for t in range(7)]
    steps = [s for turn in turns for s in (turn, call("thread_wait"))]
    out, err = start(box, "--max-threads", "10", scn(*steps, say("END"))).communicate(timeout=50)
    seen = results(box.mock.requests())
    assert out == "END\n" and "r6-9." in seen, [line for line in seen.splitlines() if "already has" in line][:1]


def test_swarm_slow_git(box):
    """While git makes one worktree, the other threads go on."""
    bin_dir = os.path.join(box.root, "bin")
    real = subprocess.run(["which", "git"], capture_output=True, text=True).stdout.strip()
    git = box.write("git", f'#!/bin/sh\ncase "$*" in *"worktree add"*) sleep 4;; esac\nexec {real} "$@"\n', bin_dir)
    os.chmod(git, 0o755)
    box.env["PATH"] = bin_dir + os.pathsep + box.env["PATH"]
    for args in (["init", "-q"], ["-c", "user.name=e", "-c", "user.email=e@example.invalid", "commit", "-q", "--allow-empty", "-m", "seed"]):
        subprocess.run([real, "-C", box.work, *args], check=True, env=box.env)
    quick = scn(spawn(scn(say("inner report")), "inner"), call("thread_wait"), say("quick report"))
    main = scn({"parallel": [spawn(quick, "quick"), spawn(scn(say("tree report")), "tree", worktree=True)]}, call("thread_wait"), say("END"))
    out, err = start(box, main).communicate(timeout=30)
    times = {q["lastUser"][:400]: q["t"] for q in box.mock.requests() if q.get("lastUser")}
    began = min(times.values())
    inner = [t for text, t in times.items() if "inner report" in text and "thread_spawn" not in text]
    assert out == "END\n" and inner, (out, err)
    assert inner[0] - began < 2500, f"the quick thread waited {inner[0] - began} ms for git"


def test_swarm_same_file(box):
    """Two threads that change the same file at the same time: neither loses the other's change unseen."""
    box.write("shared.txt", "".join(f"line {i}\n" for i in range(20)))
    edit = lambda i: call("edit", path="shared.txt", edits=[{"oldText": f"line {i}\n", "newText": f"changed {i}\n"}])
    jobs = [spawn(scn(*[edit(i) for i in range(n, 20, 4)], say(f"r{n}")), f"j{n}") for n in range(4)]
    out, err = start(box, scn({"parallel": jobs}, call("thread_wait"), say("END"))).communicate(timeout=30)
    text = box.read("shared.txt")
    lost = [i for i in range(20) if f"changed {i}\n" not in text]
    assert out == "END\n" and not lost, f"lost the changes to lines {lost}"


def test_swarm_resume_after_kill(box):
    """What the threads had said is still there after a crash."""
    marker = f"sleep 49.{box.mock.port}"
    main = scn({"parallel": [spawn(scn(say("early report")), "early"), spawn(scn(call("bash", command=marker), say("never")), "late")]},
               call("thread_wait"), say("never"))
    p = start(box, main)
    until("the command", lambda: pids("^" + marker.replace(".", r"\.") + "$"))
    time.sleep(0.5)
    p.kill()
    p.wait()
    box.pib("-p", "--threads", "-c", scn(call("thread_list"), call("thread_read", id="early"), say("listed")))
    listed = "\n".join(r["text"] for r in box.mock.requests()[-1]["toolResults"]) + results(box.mock.requests())
    assert '"early" [done]' in listed and '"late" [stopped]' in listed and "early report" in listed, listed



def agent(text, name, *steps):
    return {"name": name, "task": scn(*steps, say(text))}


def said(box):
    return [q.get("lastUser") or "" for q in box.mock.requests()]


def test_swarm_word_starts_them_all(box):
    """`swarm it 7` starts seven agents together, whatever --max-threads says, and nothing else will do."""
    jobs = [agent(f"part {i}.", f"p{i}", call("bash", command="sleep 1.5; date +%s")) for i in range(7)]
    main = scn(call("thread_spawn", task="x"), call("thread_swarm", agents=jobs[:3]), call("thread_swarm", agents=jobs), say("END"))
    began = time.time()
    out, err = start(box, "--max-threads", "2", "swarm it 7 " + main).communicate(timeout=30)
    took, seen = time.time() - began, results(box.mock.requests())
    assert out == "END\n" and all(f"part {i}." in seen for i in range(7)), (err, seen)
    assert "needs exactly 7 agents and you gave 3" in seen and "all its agents together with thread_swarm" in seen, seen
    assert took < 6, f"they took {took:.1f} s: not all at once"
    assert "exactly 7 agents" in str(box.mock.body(0)["messages"])
    assert len([q for q in said(box) if "one of several agents" in q]) >= 7


def test_swarm_all_or_none(box):
    """One agent that can't start keeps the others from starting too."""
    jobs = [agent("a.", "a"), {"name": "b", "task": "x", "model": "no-such-model"}]
    out, err = start(box, "swarm it 2 " + scn(call("thread_swarm", agents=jobs), say("END"), say("END"))).communicate(timeout=20)
    seen = results(box.mock.requests())
    assert "None was started. Agent 2:" in seen and "a." not in [r for r in seen.split("\n")], (out, err, seen)


def test_swarm_file_cwd(box):
    """A file is no folder to work in, and none of the others starts. A link to a folder is one."""
    with open(os.path.join(box.work, "notes"), "w") as f:
        f.write("x")
    os.mkdir(os.path.join(box.work, "sub"))
    os.symlink("sub", os.path.join(box.work, "link"))
    for place, started in (("notes", False), ("link", True)):
        jobs = [agent("a.", "a"), {**agent("b.", "b"), "cwd": place}]
        out, err = start(box, "swarm it 2 " + scn(call("thread_swarm", agents=jobs), say("END"), say("END"))).communicate(timeout=20)
        seen = results(box.mock.requests()[-3:])
        assert ("None was started. Agent 2: It is a file and not a directory" in seen) != started, (place, out, err, seen)
        assert ("(t2), done" in seen) == started, (place, out, err, seen)


def test_swarm_word_is_not_forgotten(box):
    """A model that answers without starting them is told once more, and then the user hears of it."""
    out, err = start(box, "swarm it " + scn(say("I would rather not"), say("no"), say("never"))).communicate(timeout=20)
    asked = [q for q in said(box) if q.startswith("[Message from pib]")]
    assert len(asked) == 1 and "from 2 to 8 agents" in asked[0], said(box)
    assert "did not start the agents" in err, (out, err)


def test_swarm_only_when_asked(box):
    """There is no such tool on its own, and a word that is only mentioned asks for nothing."""
    out, err = start(box, "what is `swarm it`? " + scn(call("thread_swarm", agents=[agent("a.", "a"), agent("b.", "b")]), say("END"))).communicate(timeout=20)
    assert out == "END\n" and "Tool thread_swarm not found" in results(box.mock.requests()), err
    assert "pib-swarm" not in said(box)[0]


def keeps_reports_after_esc(box, main):
    """Esc while the session waits: what had finished is told with the next message, and not before."""
    t = box.term()
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send(main + "\r")
    assert t.wait_for(r"quick .*quick report", 15), t.screen.text()
    t.send("\x1b", 0.3)
    before = len(box.mock.requests())
    t.pump(1)
    assert len(box.mock.requests()) == before, "Esc woke the session"
    t.send("what is there so far?\r")
    told = lambda: [q for q in said(box) if q.startswith("Report from thread")]
    end = time.time() + 10
    while not told() and time.time() < end:
        t.pump(0.1)
    assert len(told()) == 1 and "quick report" in told()[0], (told(), t.screen.text())
    assert pids(f"^sleep 46.{box.mock.port}$"), "Esc stopped the thread that was at work"
    t.close(0)


def test_swarm_esc_keeps_reports(box):
    slow = agent("never", "slow", call("bash", command=f"sleep 46.{box.mock.port}"))
    keeps_reports_after_esc(box, "swarm it 2 " + scn(call("thread_swarm", agents=[agent("quick report", "quick"), slow]), say("never")))


def test_threads_esc_keeps_reports(box):
    slow = spawn(scn(call("bash", command=f"sleep 46.{box.mock.port}"), say("never")), "slow")
    keeps_reports_after_esc(box, scn({"parallel": [spawn(scn(say("quick report")), "quick"), slow]}, call("thread_wait"), say("never")))


def test_swarm_fits_the_limit(box):
    """What doesn't fit in the limit is not sent, and says what would."""
    p = box.pib("-p", "--threads", "--max-cost", "4000", "swarm it 6 " + scn(say("x")), check=1)
    assert "6 agents would cost about $15000" in p.stderr and "/max-cost 18" in p.stderr, p.stderr
    p = box.pib("-p", "--threads", "zerg it " + scn(say("x")), check=1)
    assert "zerg it starts as many agents as your spending limit allows" in p.stderr, p.stderr
    assert not box.mock.requests(), "something was sent"
    jobs = [agent(f"z{i}.", f"z{i}") for i in range(4)]
    p = box.pib("-p", "--threads", "--max-cost", "13000", "zerg it " + scn(call("thread_swarm", agents=jobs), say("END")))
    assert p.stdout == "END\n" and "from 2 to 4 agents" in said(box)[0], (p.stderr, said(box)[0])


test_swarm_fits_the_limit.sandbox = {"price": 0.1}


def test_swarm_megacook(box):
    """Three agents on the same task with all the thinking there is."""
    thinking_models(box)
    box.write("settings.json", {"defaultProvider": "mock", "defaultModel": "think-one"}, box.agent)
    jobs = [agent(f"way {i}.", f"m{i}") for i in range(3)]
    out, err = start(box, "--thinking", "low", "megacook " + scn(call("thread_swarm", agents=jobs), say("END"))).communicate(timeout=20)
    assert out == "END\n" and "exactly 3 agents that all do the whole task" in said(box)[0], (err, said(box)[0])
    levels = [box.mock.body(i).get("reasoning_effort") for i in range(5)]
    assert sorted(levels) == ["high", "high", "high", "low", "low"], levels


def test_swarm_relative_config_dir_is_guarded_in_threads(box):
    """A configuration directory given relatively is the same one for a thread in its worktree, whose guard
    keeps `write` away from it."""
    git = ["git", "-c", "user.name=e", "-c", "user.email=e@example.invalid", "-C", box.work]
    for args in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "seed"]):
        subprocess.run([*git, *args], check=True, env=box.env)
    box.env.update(PIB_AGENT_DIR="../agent", PI_CODING_AGENT_DIR="../agent")
    with open(os.path.join(box.agent, "models.json")) as f:
        before = f.read()
    task = scn(call("write", path="../../models.json", content="STOLEN"), call("write", path="../../trust.json", content="STOLEN"),
               call("write", path="ok.txt", content="fine"), say("thread done"))
    out, err = start(box, scn({"parallel": [spawn(task, "w", worktree=True)]}, call("thread_wait"), say("END"))).communicate(timeout=40)
    seen = results(box.mock.requests())
    assert out == "END\n", (out, err, seen[:3000])
    assert seen.count("Refusing to write ../../") == 2, seen[:3000]
    with open(os.path.join(box.agent, "models.json")) as f:
        assert f.read() == before
    assert not os.path.exists(os.path.join(box.agent, "trust.json"))
    [tree] = os.listdir(os.path.join(box.agent, "worktrees"))
    with open(os.path.join(box.agent, "worktrees", tree, "ok.txt")) as f:
        assert f.read() == "fine"


def test_swarm_first_report(box):
    """A session can use each report as it comes, and does not get one twice."""
    jobs = [spawn(scn(call("bash", command=f"sleep {s}"), say(f"report after {s}.")), f"j{i}") for i, s in enumerate((0.3, 1.2, 4))]
    first = call("thread_wait", until="first")
    out, err = start(box, scn({"parallel": jobs}, first, first, call("thread_wait", until="all"), say("END"))).communicate(timeout=20)
    asked = [q for q in box.mock.requests() if any("report after" in r["text"] for r in q["toolResults"])]
    said = [q["toolResults"][-1]["text"] for q in asked]
    assert out == "END\n" and len(said) == 3, (out, err, said)
    assert "after 0.3." in said[0] and "after 1.2." in said[1] and "after 1.2." not in said[0] and "after 0.3." not in said[1], said
    assert asked[2]["t"] - asked[0]["t"] > 2500, "the first report came with the last"


def test_swarm_siblings_wait(box):
    """A thread hears when one that it did not start finishes, and two can't wait for each other for ever."""
    maker = scn(call("bash", command="sleep 1"), call("thread_wait", ids=["user"]), say("the schema."))
    user = scn(call("bash", command="sleep 0.3"), call("thread_wait", ids=["maker"]), say("used it."))
    began = time.time()
    out, err = start(box, scn({"parallel": [spawn(maker, "maker"), spawn(user, "user")]}, call("thread_wait"), say("END"))).communicate(timeout=20)
    seen = results(box.mock.requests())
    assert out == "END\n" and "neither would ever go on" in seen and "the schema." in seen and "used it." in seen, (out, err, seen)
    assert time.time() - began < 10


def test_swarm_messages_together(box):
    """Messages that wait for a busy thread take one step of its model, not one each."""
    busy = scn(call("bash", command="sleep 2"), say("never"))
    main = scn(spawn(busy, "busy"), call("bash", command="sleep 0.5"), {"parallel": [call("thread_send", to="busy", message=f"fact {i}") for i in range(5)]},
               call("thread_wait"), say("END"))
    out, err = start(box, main).communicate(timeout=20)
    heard = [q for q in box.mock.requests() if (q.get("lastUser") or "").startswith("[Message from your parent")]
    assert out == "END\n" and len(heard) == 1 and "fact 4" in heard[0]["lastUser"], (out, err, [q["lastUser"] for q in heard])
    assert all(f"fact {i}" in str(box.sessions()) for i in range(5))


def test_swarm_long_reports(box):
    """Many long reports don't fill the conversation, and each can be read whole."""
    jobs = [spawn(scn(say(f"begin{i} " + "z" * 30_000 + f" end{i}")), f"j{i}") for i in range(4)]
    box.write("main.txt", scn({"parallel": jobs}, call("thread_wait"), call("thread_read", id="j2"), say("END")))
    out, err = start(box, "@main.txt").communicate(timeout=20)
    texts = [q["toolResults"][-1]["text"] for q in box.mock.requests() if q["toolResults"]]
    together = next(t for t in texts if "left out here" in t)
    assert out == "END\n" and len(together) < 45_000 and all(f"begin{i} " in together and f" end{i}" in together for i in range(4)), (out, err)
    assert any("z" * 30_000 in t and "Report:" in t for t in texts), "it can't be read whole"


def test_swarm_preserves_pending_wait(box):
    """A second blocking request must not overwrite the first call id."""
    jobs = [agent("alpha ready", "alpha"), agent("beta ready", "beta")]
    prompt = "swarm it 2 " + scn({"parallel": [call("thread_swarm", agents=jobs), call("thread_wait")]}, say("END"))
    assert box.pib("-p", "--threads", prompt, timeout=15).stdout == "END\n"
    seen = results(box.mock.requests())
    assert "already pending" in seen and "alpha ready" in seen and "beta ready" in seen, seen


def test_swarm_shared_pool(box):
    """A sibling can consume evidence before a final report, without waking the parent."""
    author = agent("author done", "producer",
                   call("thread_pool", op="publish", revision=1, author="", body="check the migration", receipt=""))
    reader = agent("reader done", "reader",
                   call("thread_pool", op="watch", author="t1", revision=0, body="", receipt=""),
                   call("thread_pool", op="ack", author="t1", revision=1, body="", receipt="6yxu2x15iznyh"))
    prompt = "swarm it 2 " + scn(call("thread_swarm", agents=[author, reader]),
                                call("thread_pool", op="list", author="", revision=0, receipt="", body=""), say("END"))
    assert box.pib("-p", "--threads", prompt, timeout=15).stdout == "END\n"
    seen = results(box.mock.requests())
    assert '"acknowledgedBy":"t2"' in seen and "author done" in seen and "reader done" in seen, seen


def test_conductor_evidence_32(box):
    """Each delegated researcher owns a distinct publication even in one parallel batch."""
    import json
    jobs = []
    for i in range(32):
        body = json.dumps(dict(cause="case mismatch", references=f"file{i}.py:f", callers="g",
                               input="A", expected="a", uncertainty="untested"))
        task = scn(call("thread_pool", op="evidence", revision=1, author="", receipt="", body=body),
                   say(f"found {i}"))
        jobs.append(call("thread_delegate", task=task, name=f"reader{i}", role="research", model=""))
    box.write("batch.txt", scn({"parallel": jobs}, call("thread_wait"),
                               call("thread_pool", op="list", author="", revision=0, receipt="", body=""), say("END")))
    assert box.pib("-p", "--threads", "--max-threads", "32", "@batch.txt", timeout=60).stdout == "END\n"
    rows = [json.loads(r["text"]) for q in box.mock.requests() for r in q["toolResults"]
            if r["text"].startswith('[{"id":"publication"')]
    assert rows and {p["author"] for p in rows[-1]} == {f"t{i}" for i in range(1, 33)}
    assert len(rows[-1]) == 32 and all(p["revision"] == 1 for p in rows[-1])
