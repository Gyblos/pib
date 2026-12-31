"""The model of the threads: who wins, what starts nothing, `/settings`, the form of a project and the line
before a swarm. `e2e.py` runs these too."""
import json, os, re

from e2e import PI, call, results, say, scn
from e2e_grind import grind, project
from e2e_delusional import delusional, pick
from e2e_leaders import do, end, start
from e2e_projects import ESC, keep, listed


def models(box, setting=None, price=2.0, **more):
    """The main session's model, a cheap one that thinks, one that doesn't and one without a price."""
    path = os.path.join(box.agent, "models.json")
    with open(path) as f:
        doc = json.load(f)
    main = {k: v for k, v in doc["providers"]["mock"]["models"][0].items() if k not in ("reasoning", "cost")}
    cost = lambda output: {"input": 0, "output": output, "cacheRead": 0, "cacheWrite": 0}
    doc["providers"]["mock"]["models"] = [
        {**main, "reasoning": True, "cost": cost(price)}, {**main, "id": "small", "reasoning": True, "cost": cost(1.0)},
        {**main, "id": "plain", "cost": cost(1.0)}, {**main, "id": "odd"}]
    box.write("models.json", doc, box.agent)
    settings = {"defaultProvider": "mock", "defaultModel": "mock-model", "defaultThinkingLevel": "high", **more}
    box.write("settings.json", {**settings, **({"threadModel": setting} if setting else {})}, box.agent)


def saved(box):
    with open(os.path.join(box.agent, "settings.json")) as f:
        return json.load(f).get("threadModel")


def used(box, text):
    """The model and the level of the first request of the session whose task starts with `text`."""
    for k, q in enumerate(box.mock.requests()):
        if re.search(rf"^{re.escape(text)}", q.get("lastUser") or "", re.M):
            return q["model"], box.mock.body(k).get("reasoning_effort")
    raise AssertionError(f"nobody was told {text!r}")


def spawn(name, **more):
    return call("thread_spawn", task=f"task of {name} " + scn(*more.pop("steps", []), say(f"{name} is done")), name=name, **more)


def test_thread_model_order(box):
    """The call, the project, the settings and the session, in that order, and a copy keeps its model."""
    models(box, "mock/small:low")
    nested = [spawn("inner"), call("thread_wait")]
    steps = [{"parallel": [spawn("plain"), spawn("named", model="mock/plain"), spawn("outer", steps=nested), spawn("copy", context="fork")]},
             call("thread_wait"), say("END")]
    assert box.pib("-p", "--threads", "hello " + scn(*steps)).stdout == "END\n"
    assert used(box, "hello")[0] == "mock-model"
    assert used(box, "task of plain") == used(box, "task of inner") == ("small", "low"), box.mock.requests()
    assert used(box, "task of named")[0] == "plain" and used(box, "task of copy") == ("mock-model", "high")
    # A level that isn't said is that of the session.
    models(box, "mock/small")
    box.pib("-p", "--threads", scn(spawn("second"), call("thread_wait"), say("END")))
    assert used(box, "task of second") == ("small", "high")
    # The project comes before the settings.
    keep(box, {"name": "Here", "folder": box.work, "threadModel": "mock/plain"})
    box.pib("-p", "--threads", scn(spawn("third"), call("thread_wait"), say("END")))
    assert used(box, "task of third")[0] == "plain"


def test_thread_model_words(box):
    """All that a word starts has it."""
    models(box, "mock/small:low")
    agents = [{"name": n, "task": f"task of {n} " + scn(say("ok"))} for n in ("one", "two")]
    box.pib("-p", "--threads", "swarm it 2 " + scn(call("thread_swarm", agents=agents), say("END")))
    assert used(box, "task of one") == used(box, "task of two") == ("small", "low")
    more = [{"name": n, "task": f"dish of {n} " + scn(say("ok"))} for n in ("one", "two")]
    box.pib("-p", "--threads", "megacook 2 " + scn(call("thread_swarm", agents=more), say("END")))
    assert used(box, "dish of one") == ("small", "high"), "megacook thinks as much as the model can"
    project(box)
    box.pib("-p", "--threads", grind(box, "echo 90 > value.txt", patience=1, target="90"))
    assert used(box, "Improve one number") == ("small", "low")
    before = len(box.mock.requests())
    box.pib("-p", "--threads", "--max-cost", "50", delusional(box, builders=["echo 20 > value.txt"], picks=[pick(1), pick(2)]))
    asked = box.mock.requests()[before:]
    assert {q["model"] for q in asked} == {"small", "mock-model"} and sum(q["model"] == "small" for q in asked) > 6, [q["model"] for q in asked]


def test_thread_model_refused(box):
    """One that can't run starts nothing, says why, and no other takes its place."""
    for name, args, why in (("anthropic/claude-haiku-5-5:low", [], "No API key for anthropic"), ("mock/smal", [], 'No model matches "mock/smal"'),
                            ("mock/odd", ["--max-cost", "5"], "needs the price of mock/odd")):
        models(box, name)
        before = len(box.mock.requests())
        box.pib("-p", "--threads", *args, scn(spawn("nobody"), say("END")))
        asked = box.mock.requests()[before:]
        told = results(asked)
        assert len(asked) == 2 and why in told and "/settings changes it" in told and "Only the user may choose another one" in told, told
        # A word is not even sent.
        for word in ("swarm it 2", "grind it", "delusional:"):
            p = box.pib("-p", "--threads", *args, word + " " + scn(say("x")), check=1)
            assert (why in p.stderr or "git repository" in p.stderr) and len(box.mock.requests()) == before + 2, p.stderr
        # But who names one gets it.
        box.pib("-p", "--threads", *args, scn(spawn("somebody", model="mock/small"), call("thread_wait"), say("END")))
        assert used(box, "task of somebody")[0] == "small"


def test_thread_model_repository(box):
    """A repository can't choose it, even one that is trusted."""
    models(box)
    for folder in (".pi", ".pib"):
        box.write(f"{folder}/settings.json", {"threadModel": "mock/small"})
    box.pib("-p", "--threads", "--approve", scn(spawn("mine"), call("thread_wait"), say("END")))
    assert used(box, "task of mine") == ("mock-model", "high")


def test_thread_model_settings(box):
    """The two lists, the way back, what they save, and the line before a swarm."""
    models(box)
    t = start(box, "--max-cost", "5")
    do(t, "/settings\r", r"❯ Model of the threads +the same as the main session")
    do(t, "\r", r"Model of the threads ─[\s\S]*❯ ✓ The same as the main session[\s\S]*  small +mock[\s\S]*Enter to use it · Esc to go back")
    # One without a price can't be with a limit.
    do(t, "odd", r"❯ odd +mock")
    do(t, "\r", r"needs the price of mock/odd")
    assert saved(box) is None
    do(t, "\x15small", r"❯ small +mock")
    do(t, "\r", r"How much small thinks ─[\s\S]*❯ The same as the main session[\s\S]*  low\n[\s\S]*  high\n")
    assert not re.search(r"  (xhigh|max)\n", t.screen.text()), t.screen.text()
    # Esc goes back one step at a time.
    do(t, ESC, r"Model of the threads ─[\s\S]*❯ small")
    do(t, "\r", r"How much small thinks")
    do(t, "low", r"❯ low")
    do(t, "\r", r"Settings ─[\s\S]*❯ Model of the threads +mock/small:low")
    assert saved(box) == "mock/small:low"
    do(t, "\r", r"Model of the threads ─[\s\S]*❯ ✓ small +mock")
    do(t, "\r", r"How much small thinks[\s\S]*❯ ✓ low")
    t.send(ESC, 0.2)
    do(t, ESC, r"Settings ─")
    t.send(ESC, 0.2)
    do(t, "swarm it 4 add tests", r"swarm it · 4 agents on small:low, about \$0\.10 · Enter starts it")
    t.send("\x03", 0.2)
    # One that doesn't think has no second list, and the other leaders have it too.
    do(t, "/leader more\r", r"2 more")
    do(t, "/settings\r", r"❯ Model of the threads +mock/small:low")
    t.send("\r", 0.2)
    do(t, "plain", r"❯ plain")
    do(t, "\r", r"Settings ─[\s\S]*❯ Model of the threads +mock/plain")
    t.send(ESC, 0.2)
    do(t, "\x1b1", r"1 ")
    t.pump(0.3)
    do(t, "swarm it 4", r"4 agents on plain, about \$0\.10")
    t.send("\x03", 0.2)
    do(t, spawn_text("live") + "\r", r"END\s*\n")
    assert used(box, "task of live")[0] == "plain"
    # And back.
    do(t, "/settings\r", r"❯ Model of the threads +mock/plain")
    do(t, "\r", r"❯ ✓ plain")
    do(t, "same", r"❯ The same as")
    do(t, "\r", r"❯ Model of the threads +the same as the main session")
    assert not saved(box)
    t.send(ESC, 0.2)
    do(t, "swarm it 4", r"swarm it · 4 agents, about \$0\.20 ")
    t.send("\x03", 0.2)
    end(t)


def spawn_text(name):
    return scn(spawn(name), call("thread_wait"), say("END"))


def test_thread_model_project(box):
    """The form completes it like the model, a project comes first, and one without it stays as it was."""
    models(box, "mock/plain")
    keep(box, {"name": "Here", "folder": box.work, "model": "mock/mock-model", "maxCost": 5, "later": [1]})
    t = start(box)
    do(t, "swarm it 4", r"4 agents on plain, ")
    t.send("\x03", 0.2)
    do(t, "/project edit\r", r"Model +mock/mock-model\n\s+Threads +the one in /settings\n\s+Limit +5")
    do(t, "\t\t\t", r"▌Threads[\s\S]*For the threads that its chats start")
    do(t, "odd\t", r"▌Threads +mock/odd")
    do(t, "\r", r"A limit needs the price of mock/odd")
    do(t, "\x15nothing", r"▌Threads +nothing")
    do(t, "\r", r"No models match")
    do(t, "\x15smal\t", r"▌Threads +mock/small")
    do(t, ":l\t", r"▌Threads +mock/small:low")
    do(t, "\r", r"Saved Here")
    [one] = listed(box)
    assert (one["threadModel"], one["model"], one["maxCost"], one["later"]) == ("mock/small:low", "mock/mock-model", 5, [1]), one
    do(t, "swarm it 4", r"4 agents on small:low, about \$0\.10")
    t.send("\x03", 0.2)
    do(t, "/settings\r", r"Settings ─")
    do(t, "\r", r"Here has one of its own, which comes first: /project edit")
    t.send(ESC, 0.2)
    t.send(ESC, 0.2)
    do(t, spawn_text("shop") + "\r", r"END\s*\n")
    assert used(box, "task of shop") == ("small", "low")
    do(t, "/project edit\r\t\t\t", r"▌Threads +mock/small:low")
    do(t, "\x15\r", r"Saved Here")
    assert "threadModel" not in listed(box)[0]
    do(t, "swarm it 4", r"4 agents on plain, ")
    t.send("\x03", 0.2)
    end(t)


def test_pi_engine_thread_model(box):
    """pi gets the name and the level as they are written."""
    models(box, "mock/small:low")
    box.pib("--engine", PI, "-p", "--threads", scn(spawn("far"), call("thread_wait"), say("END")))
    assert used(box, "task of far") == ("small", "low")
