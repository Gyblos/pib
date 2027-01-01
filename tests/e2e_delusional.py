"""`delusional:`: ideas, prototypes, doubters and what is left, with the hub as the judge. `e2e.py` runs
these too."""
import glob, json, os, re, signal, stat, subprocess

from e2e import PI, alive, call, descendants, pids, results, say, scn, settings
from e2e_grind import git, project, run, snapshot, tidy
from e2e_swarm import said, start, until

STANDS = "echo 'Verdict: stands'; echo 'Doubt: other values and none'"


def doubt(proof, text="it writes a file it should not"):
    return f"echo 'Verdict: broken'; echo 'Doubt: {text}'; printf '```sh\\n%s\\n```\\n' '{proof}'"


def pick(n, *ideas, **more):
    return {"name": f"idea {n}", "ideas": list(ideas) or [n], "why": f"because {n}", "build": f"do {n}", "gives_up": "", "measure": "sh bench.sh",
            "better": "lower", "unit": "ms", "files": ["bench.sh"], **more}


def cases(moves, fallback):
    return "\n".join([f"{n}) {move} ;;" for n, move in enumerate(moves, 1)] + [f"*) {fallback} ;;"])


def delusional(box, builders=(), doubters=(), picks=(pick(1), pick(2)), scout="", word="delusional:", steps=None, **more):
    """The main session's script. The agents run one shell script that knows by its folder who they are,
    and report what it prints: the n-th of `builders` in the worktree of prototype n, the n-th of
    `doubters` against it. Each scout brings five ideas, the first one impossible."""
    turn = os.path.join(box.root, "turn")
    idea = '{\\"idea\\": \\"idea $n.$k\\", \\"gain\\": \\"10x\\", \\"measure\\": \\"sh bench.sh\\", \\"impossible\\": $w, \\"cannot\\": \\"\\", \\"measured\\": \\"\\"}'
    scouts = scout or f'until mkdir {turn}.lock 2>/dev/null; do sleep 0.02; done; echo >> {turn}; n=$(wc -l < {turn} | tr -d " "); rmdir {turn}.lock; echo junk > scribble\nfor k in 1 2 3 4 5; do w=false; [ $k = 1 ] && w=true; echo "{idea}"; done'
    agent = box.write("agent.sh", f"""n=${{PWD##*-try-}}
case $PWD in
*-doubt) case ${{n%-doubt}} in
{cases(doubters, STANDS)}
esac ;;
*-try-*) case $n in
{cases(builders, "true")}
esac ;;
*) {scouts} ;;
esac
""", box.root)
    plan = {"goal": "Lower the dial " + scn(call("bash", command=f"sh {agent}"), {"echo": True}), "check": "sh tests/ok.sh", "files": ["tests"],
            "ideas": 0, "tries": 2, "max_cost": 0, "model": "", **more}
    chosen = call("thread_pick", picks=list(picks), rest=[{"ideas": [7, 8], "why": "too small"}])
    return f"{word} lower the dial " + scn(call("thread_delusional", **plan), *(steps if steps is not None else [chosen]), say("END"))


def record(box):
    [path] = glob.glob(os.path.join(box.agent, "sessions", "*", "threads", "*.delusional-*.jsonl"))
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600, oct(os.stat(path).st_mode)
    with open(path) as f:
        return [json.loads(line) for line in f]


def of(lines, kind):
    return [x for x in lines if x["type"] == f"delusional_{kind}"]


def test_delusional_funnel(box):
    """The whole way: one survives with its number, one breaks, and the rest is written down."""
    before = project(box)
    message = delusional(box, builders=["echo 20 > value.txt; echo 'Claim: the dial is a constant'", "echo 50 > value.txt; echo x > extra; echo 'Claim: half of it'"],
                         doubters=[STANDS, doubt("test ! -e extra")])
    out, err, seen = run(box, message)
    assert out == "END\n", (out, err, seen)
    [branch] = tidy(box, before, 1)
    assert branch.startswith("pib/delusional-") and branch.endswith("-1"), branch
    assert git(box, "show", f"{branch}:value.txt") == "20" and git(box, "show", f"{branch}:mine.txt") == "one"
    assert "100 ms -> 20 ms, 5.0x better, measured by pib" in git(box, "log", "-1", "--format=%B", branch)
    lines = record(box)
    [first], [last] = of(lines, "start"), of(lines, "end")
    assert (first["ideas"], first["agents"], first["tries"], first["check"], first["maxCost"]) == (10, 2, 2, "sh tests/ok.sh", None), first
    ideas = of(lines, "idea")
    assert [i["idea"] for i in ideas] == list(range(1, 11)) and [i["impossible"] for i in ideas] == [True] + [False] * 4 + [True] + [False] * 4, ideas
    assert {i["angle"] for i in ideas} == {"delete it", "precompute it"} and all(os.path.exists(i["sessionFile"]) and i["model"] == "mock/mock-model" for i in ideas), ideas
    assert [(p["ideas"], p["number"], p["runs"]) for p in of(lines, "pick")] == [([1], 100, [100] * 5), ([2], 100, [100] * 5)], of(lines, "pick")
    assert [(p["works"], p["before"], p["number"], p["claim"]) for p in of(lines, "prototype")] == [(True, 100, 20, "the dial is a constant"), (True, 100, 50, "half of it")]
    assert [d["verdict"] for d in of(lines, "doubt")] == ["stands", "broken"], of(lines, "doubt")
    fates = of(lines, "fate")
    assert [f["fate"] for f in fates] == ["survived", "broken"] + ["not picked"] * 8 and fates[6]["reason"] == fates[7]["reason"] == "too small" and fates[8]["reason"] == "", fates
    assert last["complete"] and last["survived"] == 1 and last["branches"] == [branch] and last["ideas"] == 10, last
    # What the session was told.
    for text in ("10 ideas for: Lower the dial", "1* [delete it] idea ", "| gain: 10x", "at least 1 with a star", "1 of 2 prototypes survived, from 10 ideas", "100 ms -> 20 ms, 5.0x better, measured by pib",
                 f"Branch {branch}. It stands, after other values and none.", "idea 2: worked (100 ms -> 50 ms, 2.0x better), but broken, and pib has seen it: it writes a file it should not",
                 "8 ideas were not tried", "not committed are not part"):
        assert text in seen, (text, seen)
    # And the agents.
    tasks = said(box)
    built = next(q for q in tasks if "Build a prototype of one idea" in q and "idea 1. do 1" in q)
    assert "which is 100 ms now, and lower is better" in built and "tests, bench.sh" in built, built
    against = next(q for q in tasks if "prove it wrong or break it" in q and "idea 1. do 1" in q)
    assert "the dial is a constant" in against and "pib measured 100 ms -> 20 ms" in against, against
    assert "[delusional] prototype 1, idea 1, works, 100 ms -> 20 ms, 5.0x better" in err, err


def test_delusional_nothing_survives(box):
    """Each way of failing has its reason, and nothing is left: neither a branch nor a claim."""
    before = project(box)
    give_up = "echo \"Can't: the dial is read by hand\"; printf '```sh\\necho 100 dials\\n```\\n'"
    message = delusional(box, tries=5, picks=[pick(n) for n in (1, 6, 2, 3, 4)], builders=[
        "echo 100 > value.txt; echo more > x", "touch broken; echo 1 > value.txt", "echo 'echo 1' > bench.sh", give_up, "echo \"Can't: too hard\""])
    out, err, seen = run(box, message)
    assert out == "END\n", err
    tidy(box, before, 0)
    lines = record(box)
    for p, why in zip(of(lines, "prototype"), ("no better than 100 ms", "the check failed", "it changed the measurement: bench.sh", "it can't be done, it says: the dial is read by hand. Its measurement, run by pib, gives: 100 dials",
                                               "it gave up without a measurement, so it is not ruled out: too hard")):
        assert not p["works"] and why in p["reason"], (why, p)
    assert not of(lines, "doubt") and of(lines, "end")[0]["survived"] == 0 and of(lines, "end")[0]["complete"], lines
    assert "Nothing survived, so there is no branch. Say so plainly." in seen, seen


def test_delusional_doubts(box):
    """A doubt counts when the hub sees it: without a proof, or with one that shows nothing, the prototype stays."""
    before = project(box)
    message = delusional(box, tries=4, picks=[pick(1), pick(6), pick(2), pick(3, measure="", files=[])], builders=["echo 90 > value.txt", "echo 80 > value.txt", "echo 70 > value.txt", "echo new > file"],
                         doubters=[doubt("exit 3"), doubt("true"), "echo 'Verdict: broken'; echo 'Doubt: I feel it'", "echo 'fine by me'"])
    out, err, seen = run(box, message)
    assert out == "END\n", err
    tidy(box, before, 4)
    doubts = of(record(box), "doubt")
    assert [d["verdict"] for d in doubts] == ["unproven", "unproven", "unproven", "unknown"], doubts
    for d, why in zip(doubts, ("does not pass without the change either", "passes with the change too", "I feel it (it brought no proof)", "it gave no verdict")):
        assert why in d["doubt"], (why, d)
    assert "it has no number, so how much it gains was not measured" in seen and "4 of 4 prototypes survived" in seen, seen


def test_delusional_hidden_variables(box):
    """What the user hides from commands is hidden from the proof that a doubter brings, which the hub runs."""
    project(box)
    out = os.path.join(box.root, "env")
    box.env.update(EXA_API_KEY="secret-1", HARMLESS="kept")
    settings(box, bashHiddenEnv=["EXA_API_KEY"])
    proof = box.write("proof.sh", f'echo "[$EXA_API_KEY][$HARMLESS]" >> {out}\n', box.root)
    run(box, delusional(box, builders=["echo 20 > value.txt"], doubters=[doubt(f"sh {proof}")]))
    with open(out) as f:
        assert set(f.read().splitlines()) == {"[][kept]"}


def test_delusional_grinds_survivors(box):
    """With money left, `grind it` goes on from the survivor, on its branch."""
    before = project(box)
    # The tries of `grind it` are the only ones with a folder of that name.
    message = delusional(box, builders=["case $PWD in */grind-*) echo $(($(cat value.txt) - 10)) > value.txt; echo 'Idea: a bit less' ;; *) echo 50 > value.txt ;; esac",
                                        "case $PWD in */grind-*) echo 30 > value.txt; echo 'Idea: thirty' ;; *) exit 1 ;; esac"])
    out, err, seen = run(box, message, "--max-cost", "40")
    assert out == "END\n", err
    [branch] = tidy(box, before, 1)
    assert git(box, "show", f"{branch}:value.txt") == "30" and git(box, "rev-list", "--count", f"main..{branch}") == "3", err
    [ground] = of(record(box), "grind")
    assert (ground["pick"], ground["tries"], ground["kept"], ground["number"], ground["branch"]) == (1, 4, 2, 30, branch) and os.path.exists(ground["record"]), ground
    assert "100 ms -> 30 ms, 3.3x better, measured by pib" in seen and "checked and measured but not doubted" in seen, seen


def test_delusional_small_budget(box):
    """The money is divided up front, the funnel shrinks with it, and no agent takes more than its share."""
    before = project(box)
    # An agent usually costs 2.50 here: two prototypes, their ideas and doubters take 9.00, and there are 4.80.
    out, err, seen = run(box, delusional(box, builders=["echo 50 > value.txt"], tries=6), "--max-cost", "6")
    assert out == "END\n", err
    tidy(box, before, 1)
    [first] = of(record(box), "start")
    assert first["tries"] == 2 and first["ideas"] == 10 and 4.79 < first["maxCost"] <= 4.8, first
    assert abs(first["forIdeas"] + first["forPrototypes"] + first["forDoubts"] - first["maxCost"]) < 0.001 and first["forGrind"] == 0, first
    assert "At most $4.80: ideas $0.80, prototypes $2.67, doubters $1.33" in err, err


def test_delusional_share_is_a_limit(box):
    """An agent that would take more than its share is stopped there, though the run has money left."""
    before = project(box)
    with open(os.path.join(box.agent, "models.json")) as f:
        models = json.load(f)
    # Ten dollars for a million tokens read: about four cents a request.
    models["providers"]["mock"]["models"][0]["cost"].update(input=10, output=0)
    box.write("models.json", models, box.agent)
    message = delusional(box).replace('{\\"echo\\": true}', ", ".join(['{\\"tool\\": \\"bash\\", \\"args\\": {\\"command\\": \\"true\\"}}'] * 60))
    out, err, seen = run(box, message, "--max-cost", "6")
    assert out == "END\n" and "the agents brought no ideas: its agent failed: Spending limit reached" in seen, (err, seen)
    tidy(box, before, 0)
    [first], [last] = of(record(box), "start"), of(record(box), "end")
    assert first["forIdeas"] < last["cost"] < first["forIdeas"] * 1.5 and not of(record(box), "pick"), record(box)


test_delusional_grinds_survivors.sandbox = {"price": 0.000001}
test_delusional_small_budget.sandbox = test_delusional_share_is_a_limit.sandbox = {"price": 0.0001}


def test_delusional_needs(box):
    """A limit when the model has a price, a repository, and enough for the smallest one: otherwise nothing is sent."""
    p = box.pib("-p", "--threads", "delusional: faster", check=1)
    assert "delusional needs a git repository" in p.stderr, p.stderr
    project(box)
    p = box.pib("-p", "--threads", "delusional: faster", check=1)
    assert "it needs a spending limit: /max-cost 34" in p.stderr, p.stderr
    p = box.pib("-p", "--threads", "--max-cost", "1", "delusional: faster", check=1)
    assert "Even the smallest one, with 2 prototypes, needs about $3.7" in p.stderr, p.stderr
    assert not box.mock.requests()
    # Of delusional engineers one can talk.
    assert box.pib("-p", "--threads", "delusional engineers " + scn(say("yes"))).stdout == "yes\n"
    assert "pib-swarm" not in str(said(box))


test_delusional_needs.sandbox = {"price": 0.0001}


def test_delusional_corrections(box):
    """What does not work is said before anything is spent on it, and can be corrected."""
    before = project(box)
    good = delusional(box, builders=["echo 50 > value.txt"])
    from e2e import script_of
    [start_step, pick_step, _] = script_of(good)
    bad_check = {**start_step, "args": {**start_step["args"], "check": "echo no luck; exit 1"}}
    choose = lambda *picks: call("thread_pick", picks=list(picks), rest=[])
    steps = [call("thread_pick", picks=[], rest=[]), bad_check, {**start_step, "args": {**start_step["args"], "files": ["../x"]}}, call("thread_spawn", task="x"), start_step, choose(pick(1)), choose(pick(2), pick(3)),
             choose(pick(1), pick(2, measure="echo fast")), choose(pick(1), pick(2, files=["nothing.sh"])), pick_step, say("END")]
    out, err, seen = run(box, "delusional: lower the dial " + scn(*steps))
    assert out == "END\n", (err, seen)
    for text in ("thread_pick is for choosing", "The check does not pass on the last commit", "no luck", "is not a file inside", "say what it is about with thread_delusional", "exactly 2 picks and you gave 1", "ideas with a star", 'The measurement of \\"idea 2\\" does not work'.replace("\\", ""),
                 "printed no number", "nothing.sh is not in the last commit", "1 of 2 prototypes survived"):
        assert text in seen, (text, seen)
    tidy(box, before, 1)


def test_delusional_user_money(box):
    """A limit in the message has to reach the tool, and shrinks the funnel like the one of the run."""
    before = project(box)
    from e2e import script_of
    [first, second, _] = script_of(delusional(box, builders=["echo 50 > value.txt"], tries=0, max_cost=6))
    unsaid = {**first, "args": {**first["args"], "max_cost": 0}}
    out, err, seen = run(box, "delusional: lower the dial, at most $6 " + scn(unsaid, first, second, say("END")), "--max-cost", "90")
    assert out == "END\n" and "message says $6 and max_cost is 0" in seen and "call thread_delusional again" in seen, (err, seen)
    [start_line] = of(record(box), "start")
    assert start_line["tries"] == 2 and 4.79 < start_line["maxCost"] <= 4.8, start_line
    tidy(box, before, 1)


test_delusional_user_money.sandbox = {"price": 0.0001}


def test_delusional_subfolder(box):
    """From a folder inside the repository, with files named from there."""
    before = project(box)
    box.work, top = os.path.join(box.work, "tests"), box.work
    picks = [pick(1, measure="cat ../value.txt", files=["ok.sh"]), pick(2, measure="cat ../value.txt", files=["ok.sh"])]
    out, err, seen = run(box, delusional(box, builders=[], picks=picks, check="cd .. && sh tests/ok.sh", files=[]).replace("${PWD##*-try-}", "$(basename ${PWD%/tests}); n=${n##*-try-}"))
    box.work = top
    assert out == "END\n", err
    tidy(box, before, 0)
    assert [p["reason"] for p in of(record(box), "prototype")] == ["it changed nothing"] * 2 and of(record(box), "pick")[0]["files"] == ["ok.sh"], record(box)


def test_delusional_cut_loose(box):
    """An agent that breaks its worktree does not send git to a repository around pib's own folder."""
    before = project(box)
    outer = lambda *args: subprocess.run(["git", "-C", box.root, *args], check=True, env=box.env, capture_output=True, text=True).stdout
    outer("init", "-q")
    outer("add", "agent/settings.json")
    outer("-c", "user.name=e", "-c", "user.email=e@example.invalid", "commit", "-q", "-m", "home")
    box.write("settings.json", box_settings := open(os.path.join(box.agent, "settings.json")).read() + "\n", box.agent)
    out, err, seen = run(box, delusional(box, builders=["echo 5 > value.txt; rm -f .git", "echo 50 > value.txt"]))
    assert out == "END\n" and [p["reason"] for p in of(record(box), "prototype")] == ["its folder is no longer a git worktree", ""], (err, seen)
    tidy(box, before, 1)
    out, err, seen = run(box, delusional(box, scout="rm -f .git; echo '{\"idea\": \"x\", \"impossible\": true}'", picks=[pick(1)]))
    assert out == "END\n" and "the bench is no longer a git worktree" in seen, (err, seen)
    tidy(box, before, 1)
    # What was not committed there is still so.
    assert outer("status", "--porcelain", "-uno") == " M agent/settings.json\n" and open(os.path.join(box.agent, "settings.json")).read() == box_settings, outer("status")


def test_delusional_gives_up_choosing(box):
    """A choice that does not work and is not corrected ends with the ideas, like none at all."""
    before = project(box)
    out, err, seen = run(box, delusional(box, picks=[pick(1), pick(2, measure="echo fast")]))
    tidy(box, before, 0)
    assert "printed no number" in seen and {f["fate"] for f in of(record(box), "fate")} == {"not picked"}, (err, record(box))


def test_delusional_has_to_choose(box):
    """A session that does not choose is reminded once, and then it ends with the ideas."""
    before = project(box)
    out, err, seen = run(box, delusional(box, steps=[]))
    tidy(box, before, 0)
    asked = [q for q in said(box) if "You have not chosen among the ideas" in q]
    assert asked and any("did not choose any idea" in q and "none of them tried" in q and "idea 1.1" in q for q in said(box)), (err, said(box))
    assert of(record(box), "end")[0]["reason"] == "the session did not choose any idea" and len(of(record(box), "fate")) == 10


def test_tui_delusional_grinds_two(box):
    """The end of a grind is drawn when the next one has already started."""
    before = project(box)
    t = box.term(rows=60, cols=120)
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send(delusional(box, builders=[f"case $PWD in */grind-*) ;; *) echo {n} > value.txt ;; esac" for n in (20, 50)]) + "\r")
    assert t.wait_for(r"\nEND *\n", 40), t.screen.text()
    assert len(re.findall(r"Nothing was better  it stays at (20|50) ms *\n  \1 ms  ●.*\n  2 tries, 0 kept", t.screen.text())) == 2, t.screen.text()
    t.send("\x04")
    assert t.close() == 0, t.status
    tidy(box, before, 2)


def limited(box, marker, others=r"", **more):
    """A terminal where the spending limit comes while that command of `delusional` runs, and what is seen then."""
    t = box.term("--max-cost", "90", rows=60, cols=120)
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send(delusional(box, **more) + "\r")
    until("the stage", lambda: t.pump(0.05) and False or pids("^" + marker.replace(".", r"\.") + "$"), 30)
    assert t.wait_for(others, 10), t.screen.text()
    t.send("/max-cost 0.0001\r")
    assert t.wait_for(r"Enter adds [^\n]*(\n[^\n]*)?/stop delusional ends it with what was found", 10), t.screen.text()
    t.pump(0.5)
    asked = len(box.mock.requests())
    t.pump(0.8)
    assert len(box.mock.requests()) == asked, "something went on by itself"
    assert "Nothing survived" not in t.screen.text() and "Nothing was built" not in t.screen.text(), t.screen.text()
    return t


def goes_on(box, before, t, kept=1):
    """It ends as if there had been no pause."""
    t.send("/max-cost 90\r")
    assert t.wait_for(r"\nEND *\n", 40), t.screen.text()
    t.send("\x04")
    assert t.close() == 0, t.status
    tidy(box, before, kept)
    [last] = of(record(box), "end")
    assert last["complete"] and last["survived"] == kept, last
    return record(box)


def test_delusional_pause_ideas(box):
    before = project(box)
    marker = f"sleep 71.{box.mock.port}"
    ideas = 'for k in 1 2 3 4 5; do echo "{\\"idea\\": \\"i $k\\", \\"impossible\\": true}"; done; '
    t = limited(box, marker, scout=ideas + marker, builders=["echo 20 > value.txt"])
    assert t.wait_for(r"Dreaming  ░+  0 of 2   ■ 2 paused .*\n├─■ .* paused .*\n╰─■ .* paused .*\n +10 ideas › ", 5), t.screen.text()
    assert re.search(r"Dream up .*paused by the spending limit", t.screen.text()), t.screen.text()
    lines = goes_on(box, before, t)
    assert len(of(lines, "idea")) == 10 and of(lines, "end")[0]["ideas"] == 10, lines


def test_delusional_pause_choice(box):
    before = project(box)
    marker = f"sleep 72.{box.mock.port}"
    chosen = call("thread_pick", picks=[pick(1), pick(2)], rest=[])
    goes_on(box, before, limited(box, marker, builders=["echo 20 > value.txt"], steps=[call("bash", command=marker), chosen]))


def test_delusional_pause_builders(box):
    """What a builder had done stays in its worktree, and what was at the bench waits."""
    before = project(box)
    marker = f"sleep 73.{box.mock.port}"
    t = limited(box, marker, others=r"Building prototypes  █+░+  1 of 2",
                builders=[f"case $PWD in */grind-*) ;; *) echo 20 > value.txt; echo 'Claim: quick'; {marker} ;; esac", "case $PWD in */grind-*) ;; *) echo 50 > value.txt ;; esac"])
    assert t.wait_for(r"Building prototypes  █+░+  1 of 2   ■ 1 paused ", 5), t.screen.text()
    lines = goes_on(box, before, t, 2)
    assert [p["number"] for p in of(lines, "prototype")] == [20, 50] and of(lines, "prototype")[0]["claim"].startswith("quick"), lines


def test_delusional_pause_measuring(box):
    """The measurement under way ends, and nothing comes of it until the user goes on."""
    before = project(box)
    marker = f"sleep 0.7{box.mock.port}"
    picks = [pick(n, measure=f"test $(cat value.txt) = 100 || {marker}; sh bench.sh") for n in (1, 2)]
    t = limited(box, marker, picks=picks, builders=["echo 20 > value.txt"])
    assert not of(record(box), "prototype"), record(box)
    goes_on(box, before, t)


def test_delusional_pause_doubters(box):
    before = project(box)
    marker = f"sleep 74.{box.mock.port}"
    t = limited(box, marker, others=r"Doubting what works  █+░+  1 of 2", builders=["echo 20 > value.txt", "echo 50 > value.txt; echo x > extra"],
                doubters=[f"{STANDS}; {marker}", doubt("test ! -e extra")])
    assert t.wait_for(r"Doubting what works  █+░+  1 of 2   ■ 1 paused .*\n├─■ idea 1 .*\n╰─✓ idea 2 .*says that it breaks: it writes a file", 5), t.screen.text()
    lines = goes_on(box, before, t)
    assert [d["verdict"] for d in of(lines, "doubt")] == ["stands", "broken"], lines


def test_delusional_pause_grinding(box):
    before = project(box)
    marker = f"sleep 75.{box.mock.port}"
    t = limited(box, marker, builders=[f"case $PWD in */grind-*) echo 10 > value.txt; echo 'Idea: ten'; {marker} ;; *) echo 50 > value.txt ;; esac", "true"])
    assert re.search(r"■ try 1 .*paused", t.screen.text()), t.screen.text()
    lines = goes_on(box, before, t)
    assert of(lines, "grind")[0]["number"] == 10, lines


def test_delusional_pause_stop(box):
    """`/stop delusional` during the pause: what works keeps its branch, and the session hears of it when it goes on."""
    before = project(box)
    marker = f"sleep 76.{box.mock.port}"
    t = limited(box, marker, builders=["echo 20 > value.txt"], doubters=[marker])
    # Nothing is at work that Esc could stop.
    t.send("\x1b")
    t.pump(0.4)
    assert "you stopped it" not in t.screen.text() and "Enter adds" in t.screen.text(12), t.screen.text()
    t.send("/stop delusional\r")
    assert t.wait_for(r"1 of 2 survived[\s\S]*not proven right or wrong[\s\S]*you stopped it", 10), t.screen.text()
    tidy(box, before, 1)
    assert t.wait_for(r"used · Enter adds", 5) and "/stop delusional" not in t.screen.text(10), t.screen.text(10)
    t.send("/max-cost 90\r")
    until("the report", lambda: t.pump(0.05) and False or any("ended before its time: you stopped it. This is what was found so far" in str(q) for q in said(box)))
    t.send("\x04")
    assert t.close() == 0, t.status


def test_delusional_pause_quit(box):
    """Quitting during the pause ends it. What was found waits for the session to come back."""
    before = project(box)
    marker = f"sleep 77.{box.mock.port}"
    t = limited(box, marker, builders=["echo 20 > value.txt"], doubters=[marker])
    t.send("\x04")
    assert t.close() == 0, t.status
    until("the end of its commands", lambda: not pids("^" + marker.replace(".", r"\.") + "$"), 5)
    tidy(box, before, 1)
    assert of(record(box), "end")[0]["reason"] == "pib was closed", record(box)
    t = box.term("-c", "--max-cost", "90", rows=60, cols=120)
    assert t.wait_for(r"The limit had stopped this session · 1 report waits · Enter goes on", 10), t.screen.text()
    t.send("\r")
    until("the report", lambda: t.pump(0.05) and False or any("pib was closed. This is what was found so far" in q and "Branch pib/delusional-" in q for q in said(box)))
    t.send("\x04")
    assert t.close() == 0, t.status


def test_delusional_pause_nobody(box):
    """With `-p` nobody can let it go on: it ends there and tells what there is."""
    before = project(box)
    out, err, seen = run(box, delusional(box, steps=[{"n": 70000, "size": 2}]), "--max-cost", "6")
    assert out == "" and "It ended before anything was built, from 10 ideas" in err and "Spending limit reached" in err, (out, err)
    [last] = of(record(box), "end")
    assert last["reason"] == "the spending limit is used up" and not last["complete"], last
    tidy(box, before, 0)


for _name, _test in list(globals().items()):
    if _name.startswith("test_delusional_pause"):
        _test.sandbox = {"price": 0.0001}


def test_delusional_interrupted(box):
    """Ctrl+C while the survivors are doubted: what works is named with its branch, and the rest goes."""
    before = project(box)
    marker = f"sleep 61.{box.mock.port}"
    p = start(box, delusional(box, builders=["echo 50 > value.txt"], doubters=[marker]))
    until("the doubter", lambda: pids("^" + marker.replace(".", r"\.") + "$"), 30)
    tree = descendants(p.pid)
    p.send_signal(signal.SIGINT)
    out, err = p.communicate(timeout=20)
    assert "delusional was cut short" in err and "100 ms -> 50 ms, 2.0x better, not doubted yet" in err, err
    until("everything to end", lambda: not [pid for pid in tree if alive(pid)], 5)
    tidy(box, before, 1)
    [last] = of(record(box), "end")
    assert last["reason"] == "pib was closed" and not last["complete"] and last["survived"] == 1, last


def test_delusional_after_a_kill(box):
    """What a pib that was killed leaves is cleared by the next one."""
    before = project(box)
    marker = f"sleep 62.{box.mock.port}"
    p = start(box, delusional(box, builders=[marker]))
    until("the builder", lambda: pids("^" + marker.replace(".", r"\.") + "$"), 30)
    # The first builder can be at work before the folder of the second is there.
    until("the three worktrees", lambda: len(os.listdir(os.path.join(box.agent, "worktrees"))) == 3, 30)
    p.kill()
    p.wait()
    for path in glob.glob(os.path.join(box.agent, "sessions", "*", "threads", "*.delusional-*")):
        os.remove(path)
    out, err, seen = run(box, delusional(box, builders=["echo 50 > value.txt"]))
    tidy(box, before, 1)


def test_pi_engine_delusional(box):
    """The same with pi in every session."""
    before = project(box)
    out, err, seen = run(box, delusional(box, builders=["echo 50 > value.txt"]), "--engine", PI, timeout=120)
    tidy(box, before, 1)
    assert out == "END\n" and "100 ms -> 50 ms, 2.0x better" in seen, (err, seen)


def test_tui_delusional(box):
    """The plan in the box, the funnel while it goes on, and Esc in the middle."""
    before = project(box)
    marker = f"sleep 63.{box.mock.port}"
    t = box.term("--max-cost", "9", rows=50, cols=120)
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send("delusional engineers")
    t.pump(0.3)
    assert "starts it" not in t.screen.text(), t.screen.text()
    t.send("\x15delusional 2: lower the dial")
    assert t.wait_for(r"delusional · 10 ideas, 2 prototypes, 2 doubters, about \$0\.09, then grind it · \S+ starts it", 5), t.screen.text()
    message = delusional(box, builders=["echo 20 > value.txt; echo 'Claim: a constant'", "true"], doubters=[marker])
    t.send(message[len("delusional: lower the dial"):] + "\r")
    assert t.wait_for(r"Delusional\s+10 ideas from 2 agents, 2 prototypes", 15), t.screen.text()
    assert t.wait_for(r"10 ideas\s+2 sound impossible", 20), t.screen.text()
    assert t.wait_for(r"· 1 idea 1\s+100 ms now\s+because 1", 20), t.screen.text()
    assert t.wait_for(r"✓ 1 idea 1\s+100 ms → 20 ms\s+5\.0x\s+a constant", 30), t.screen.text()
    assert t.wait_for(r"✗ 2 idea 2\s+it changed nothing", 20), t.screen.text()
    until("the doubter", lambda: t.pump(0.05) and False or pids("^" + marker.replace(".", r"\.") + "$"), 30)
    assert t.wait_for(r"10 ideas › 2 picked › 1 works › doubters › grind it\s+\$0\.0\d* of \$9", 5), t.screen.text()
    # The session answers and it all goes on.
    t.send("how is it going?\r")
    assert t.wait_for(r"noted:\s*how is it going", 10), t.screen.text()
    assert pids("^" + marker.replace(".", r"\.") + "$")
    t.send("\x1b")
    assert t.wait_for(r"1 of 2 survived\s+from 10 ideas\s+● idea 1\s+100 ms → 20 ms\s+5\.0x\s+not proven right or wrong\s+\S* ?pib/delusional-\w+-1[\s\S]*you stopped it", 15), t.screen.text()
    assert t.wait_for(r"Ask for anything", 5), t.screen.text()
    tidy(box, before, 1)
    assert "pib-swarm" not in t.screen.text(), t.screen.text()
    t.send("so?\r")
    until("the report", lambda: t.pump(0.05) and False or any("ended before its time: you stopped it. This is what was found so far" in str(q) for q in said(box)))
    t.send("\x04")
    assert t.close() == 0, t.status
    assert snapshot(box) == before


def stopped_at(box, stage, **more):
    """`/stop delusional` while the shell command `sleep` of that stage runs."""
    before = project(box)
    marker = f"sleep 6{stage}.{box.mock.port}"
    t = box.term(rows=50, cols=120)
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send(delusional(box, **{k: v.replace("MARK", marker) if isinstance(v, str) else [x.replace("MARK", marker) for x in v] for k, v in more.items()}) + "\r")
    until("the stage", lambda: t.pump(0.05) and False or pids("^" + marker.replace(".", r"\.") + "$"), 30)
    t.send("/stop delusional\r")
    assert t.wait_for(r"you stopped it", 15), t.screen.text()
    until("its end", lambda: t.pump(0.05) and False or not pids("^" + marker.replace(".", r"\.") + "$"), 10)
    # The session hears of it by itself.
    until("the report", lambda: t.pump(0.05) and False or "you stopped it" in results(box.mock.requests()) + str(said(box)))
    t.send("\x04")
    assert t.close() == 0, t.status
    return before


def test_tui_delusional_stop_ideas(box):
    tidy(box, stopped_at(box, 4, scout="MARK"), 0)


def test_tui_delusional_stop_choosing(box):
    """Esc while the session chooses: the ideas are what there is, and they go with the next message."""
    before = project(box)
    marker = f"sleep 67.{box.mock.port}"
    t = box.term(rows=50, cols=120)
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send(delusional(box, steps=[call("bash", command=marker)]) + "\r")
    until("the choice", lambda: t.pump(0.05) and False or pids("^" + marker.replace(".", r"\.") + "$"), 30)
    t.send("\x1b")
    assert t.wait_for(r"Nothing was built\s+from 10 ideas[\s\S]*you stopped it", 15), t.screen.text()
    t.send("so?\r")
    until("the ideas", lambda: t.pump(0.05) and False or any("The ideas, none of them tried" in q and "idea 2.1" in q for q in said(box)))
    t.send("\x04")
    assert t.close() == 0, t.status
    tidy(box, before, 0)


def test_tui_delusional_stop_builders(box):
    tidy(box, stopped_at(box, 5, builders=["MARK", "echo 5 > value.txt"]), 0)
    assert [p["reason"] for p in of(record(box), "prototype")] == ["it was not over when this ended"] * 2, record(box)


def test_tui_delusional_stop_check(box):
    tidy(box, stopped_at(box, 6, check="MARK"), 0)


test_tui_delusional.sandbox = {"price": 0.000001}
