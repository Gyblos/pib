"""What a plan pays: it counts for the limits as if it were charged, is never called money spent, and when
the plan has nothing left everything pauses. Run by tests/e2e.py."""
import json, os, re

from e2e import call, say, scn
from e2e_leaders import do, end, start
from e2e_login import account, connect
from e2e_pause import crew, quiet, record, step, went_on
from e2e_projects import keep


def on_plan(box, model="mock-model", price=0.1, **more):
    """The box uses a plan with a key, Kimi Code's, whose model costs that much for each word."""
    with open(os.path.join(box.agent, "models.json")) as f:
        doc = json.load(f)
    declared = [{"id": "mock-model", "contextWindow": 200_000, "maxTokens": 8000, "cost": {"input": 0, "output": price * 1_000_000, "cacheRead": 0, "cacheWrite": 0}}]
    doc["providers"]["kimi-coding"] = {"baseUrl": f"http://127.0.0.1:{box.mock.port}/v1", "api": "openai-completions", "models": declared}
    box.write("models.json", doc, box.agent)
    box.write("auth.json", {"kimi-coding": {"type": "api_key", "key": "sk-kimi-1"}}, box.agent)
    box.write("settings.json", {"defaultProvider": "kimi-coding", "defaultModel": model, **more}, box.agent)


def charged(text):
    """The dollars that the screen gives as if they had been spent."""
    return [line for line in text.split("\n") if re.search(r"\$\d+\.\d\d", line) and not re.search(r"plan|charged|~\$|Enter adds|limit (of|is) \$|/max-cost", line)]


def test_plan_limit_pauses(box):
    """A limit holds a plan as it holds money, and everything that shows a cost says that it is not charged."""
    on_plan(box)
    t = box.term("--max-cost", "0.8", cols=120)
    assert t.wait_for(r"kimi-coding/mock-model +plan ", 10), t.screen.text()
    do(t, crew(box) + "\r", r"~\$0\.\d+ of \$0\.80 is spent, of your\s+plan\. At the limit everything\s+pauses")
    assert t.wait_for(r"Spending limit reached: ~\$0\.[89]0 of \$0\.80 plan\.[\s\S]*limit\s+you\s+gave\s+pib,\s+not\s+the\s+one\s+of\s+your\s+plan", 10), t.screen.text()
    assert t.wait_for(r"~\$0\.[89]0 of \$0\.80 used of your plan, not charged · Enter adds \$0\.80 and continues", 5), t.screen.text()
    assert re.search(r"1 of 2   ■ 1 paused .*~\$0\.\d0 plan", t.screen.text()), t.screen.text()
    assert t.wait_for(r" plan .*~\$0\.[89]0 of \$0\.80(?! plan)", 5), t.screen.text()
    # It is said once, where there is something to decide.
    assert len(re.findall("charged", t.screen.text())) == 1, t.screen.text()
    quiet(box, t)
    assert not charged(t.screen.text()), charged(t.screen.text())
    do(t, "\r", r"The limit is \$1\.60 now · 1 paused thread · 1 report")
    went_on(box, t)
    do(t, "/max-cost\r", r"has spent about \$\d\.\d\d of your plan, not\s+charged,\s+of a limit of \$1\.60[\s\S]*Your plan pays for kimi-coding/mock-model")
    do(t, "/session\r", r"Cost: about \$0\.\d0 of your plan, not charged")
    assert not charged(t.screen.text()), charged(t.screen.text())
    do(t, "/threads\r", r"~\$\d\.\d\d plan[\s\S]*slow[^\n]*~\$0\.\d0")
    t.send("\t")
    end(t)
    # It is the same number in the files, with a mark that pi does not mind.
    assert record(box)["t2"]["planCost"] == record(box)["t2"]["cost"] > 0, record(box)


def test_plan_words_start_agents(box):
    """The words that need a limit divide the plan too, before anything starts."""
    on_plan(box, price=0.00001)
    t = start(box)
    do(t, "zerg it", r"needs one: /max-cost 10")
    t.send("\x03")
    do(t, "/max-cost 10\r", r"of a limit of \$10[\s\S]*Your plan pays for kimi-coding/mock-model")
    do(t, "zerg it", r"zerg it · up to \d+ agents, about \$\d+\.\d\d of your plan · Enter starts it")
    t.send("\x03")
    do(t, "swarm it 3", r"3 agents, about \$\d+\.\d\d of your plan")
    t.send("\x03")
    end(t)


def test_plan_limit_in_print(box):
    on_plan(box)
    got = box.pib("--max-cost", "0.3", "-p", scn(*[step(f"s{n}") for n in range(9)], say("END")), check=1)
    assert re.search(r"Spending limit reached: ~\$0\.\d0 of \$0\.30 plan", got.stderr) and "nothing is charged" in got.stderr, got.stderr


def test_plan_without_a_price(box):
    """With a model that nobody sells, no limit can be kept, and pib says so before it starts."""
    on_plan(box, model="k3.2-flash")
    got = box.pib("--max-cost", "5", "-p", "hello", check=1)
    assert "needs the price of kimi-coding/k3.2-flash" in got.stderr and not box.mock.requests(), got.stderr
    box.pib("-p", "hello")
    assert len(box.mock.requests()) == 1
    t = start(box)
    do(t, "/max-cost 5\r", r"needs\s+the\s+price\s+of\s+kimi-coding/k3\.2-flash")
    do(t, "zerg it", r"The price of kimi-coding/k3\.2-flash is not known")
    t.send("\x03")
    end(t)


def test_plan_of_a_project(box):
    """The limit of a project holds a plan too, whichever of its leaders uses it."""
    on_plan(box)
    keep(box, {"name": "Here", "folder": box.work, "maxCost": 1})
    t = start(box, cols=120)
    do(t, scn(*[step(f"a{n}") for n in range(4)], say("the first is over")) + "\r", r"the first is over\s*\n")
    do(t, "/leader more\r", r"2 more")
    do(t, scn(*[step(f"s{n}") for n in range(6)], say("the second is over")) + "\r", r"Spending limit of Here reached: ~\$1\.\d0 of \$1 plan")
    assert t.wait_for(r"~\$1\.\d0 of \$1 for Here used of your plan, not charged · Enter adds \$1", 5), t.screen.text()
    quiet(box, t)
    do(t, "\r", r"the second is over\s*\n")
    do(t, "/projects\r", r"~\$1\.\d\d of \$2 plan")
    t.send("\x1b")
    do(t, "/leaders\r", r"~\$0\.\d\d plan[\s\S]*~\$\d\.\d\d plan")
    t.send("\x1b")
    end(t)


def test_plan_in_the_columns(box):
    """The view with columns says that a plan pays too, and a question on the side counts as the plan's."""
    on_plan(box, price=0.001)
    t = start(box, "--max-cost", "5", cols=150, rows=44)
    do(t, "\x0e", r"Ctrl\+N closes")
    do(t, "/btw which port is it\r", r"by the way  which port is it[\s\S]*not in the conversation")
    assert t.wait_for(r"keep asking +~\$0\.\d+ of \$5 plan │", 5), t.screen.text()
    do(t, scn(call("thread_spawn", task=scn(say("The hero is ready.")), name="hero"), say("On its way.")) + "\r", r"│ ✓ hero .*\n.*│ ╰─~\$0\.\d+ plan")
    assert not charged(t.screen.text()), charged(t.screen.text())
    do(t, "/session\r", r"Cost: about \$0\.\d+ of your plan, not charged")
    end(t)


def swarm_on_chatgpt(box, *args):
    """A swarm of two that waits for the file `go`, on a ChatGPT plan."""
    server = connect(box)
    box.pib("auth", "login", "chatgpt")
    box.write("settings.json", {"defaultProvider": "openai", "defaultModel": "gpt-6.2-sol"}, box.agent)
    work = lambda name: scn(call("bash", command="until [ -e go ]; do sleep 0.05; done"), step(name), say(f"{name} is over"))
    agents = [{"name": name, "task": work(name)} for name in ("one", "two")]
    return server, "swarm it 2 " + scn(call("thread_swarm", agents=agents), say("ALL DONE"))


OUT = (429, {"type": "rate_limit_error", "code": "subscription_sharing_usage_limit_exceeded", "message": "Rate limit reached"})


def test_plan_runs_out(box):
    """In the middle of a swarm everything pauses, nothing is asked again by itself, and Enter tries again."""
    server, message = swarm_on_chatgpt(box)
    t = start(box, cols=120)
    do(t, message + "\r", r"0 of 2 [\s\S]*one[\s\S]*two")
    t.pump(0.6)
    server.refusal = OUT
    box.write("go", "")
    line = r"The usage limit of your ChatGPT plan is reached · Enter tries again · /model for another model"
    assert t.wait_for(line, 10), t.screen.text()
    assert re.search(r"chatgpt\.com/settings/usage[\s\S]*Every session\s+was\s+stopped\.\s+Nothing\s+is\s+lost:\s+2\s+threads\s+are\s+paused", t.screen.text()), t.screen.text()
    assert re.search(r"0 of 2   ■ 2 paused", t.screen.text()), t.screen.text()
    t.pump(0.6)
    asked = len(server.answers)
    t.pump(1.5)
    assert len(server.answers) == asked, "it was tried again by itself"
    # A limit is another thing.
    do(t, "/max-cost 500\r", r"of a limit of \$500")
    do(t, "hello\r", r"Enter in an empty box tries again")
    t.send("\x03")
    assert t.wait_for(line, 5) and len(server.answers) == asked, t.screen.text()
    # Still nothing: it pauses again.
    t.pump(0.5)
    do(t, "\r", r"Going on · 2 paused threads")
    assert t.wait_for(line + r"[^\n]*\n[\s\S]*", 10), t.screen.text()
    t.pump(1)
    assert asked < len(server.answers) <= asked + 2, (asked, len(server.answers))
    # Another day, once it has renewed.
    end(t)
    server.refusal = None
    t = start(box, "-c", cols=120)
    assert t.wait_for(r"The limit had stopped this session · 2 threads are paused( and 1 report waits)? · Enter goes on", 10), t.screen.text()
    do(t, "\r", r"ALL\s+DONE\s*\n|noted: \[Message from pib\]")
    end(t)
    assert sorted(set(box.read("steps.txt").split())) == ["one", "two"], box.read("steps.txt")
    assert {a["token"] for a in server.answers} == {account(box)["access"]}


def test_plan_changes_to_another_model(box):
    """The user can go on with a key: the threads that the plan had stopped go with the main session."""
    server, message = swarm_on_chatgpt(box)
    with open(os.path.join(box.agent, "models.json")) as f:
        doc = json.load(f)
    doc["providers"]["mock"]["models"].append({"id": "paid", "contextWindow": 200_000, "maxTokens": 8000, "cost": {"input": 0, "output": 10_000, "cacheRead": 0, "cacheWrite": 0}})
    box.write("models.json", doc, box.agent)
    t = start(box, cols=120)
    do(t, message + "\r", r"0 of 2 [\s\S]*one[\s\S]*two")
    t.pump(0.6)
    server.refusal = OUT
    box.write("go", "")
    do(t, "", r"The usage limit of your ChatGPT plan is reached · Enter tries again · /model for another model")
    do(t, "/model mock/paid\r", r"mock/paid [^\n]*~\$\d\.\d\d plan")
    asked = len(server.answers)
    t.pump(0.5)
    do(t, "\r", r"ALL\s+DONE\s*\n")
    assert len(server.answers) == asked and sorted(set(box.read("steps.txt").split())) == ["one", "two"], (asked, len(server.answers), box.read("steps.txt"))
    assert re.search(r"\$\d\.\d\d, part plan", t.screen.text()), t.screen.text()
    end(t)


def test_plan_runs_out_in_print(box):
    """With nobody to ask it ends, and says why."""
    server, message = swarm_on_chatgpt(box)
    box.write("go", "")
    respond = server.respond

    def later(h, body):
        # The main session's first request is the only one that the plan still takes.
        if server.answers:
            server.refusal = OUT
        respond(h, body)

    server.respond = later
    got = box.pib("--threads", "-p", message, check=1)
    assert re.search(r"usage limit of your ChatGPT plan is reached[\s\S]*Every session was stopped\. What was left to do is kept: pib -c", got.stderr), got.stderr
    assert len(server.answers) <= 3, len(server.answers)


def test_plan_that_does_not_say_why(box):
    """A plan that only answers "too many requests" is asked as often as any other, and then it pauses."""
    on_plan(box, retry={"enabled": True, "maxRetries": 1, "baseDelayMs": 50, "provider": {"maxRetries": 0}})
    t = start(box, cols=120)
    # The scripted model answers "recovered" once it has refused twice.
    task = scn(step("a"), {"status": 429, "times": 2})
    do(t, scn(call("thread_spawn", task=task, name="one"), call("thread_wait"), say("ALL DONE")) + "\r", r"The usage limit of your plan with kimi-coding is reached · Enter tries again")
    quiet(box, t)
    do(t, "\r", r"ALL\s+DONE\s*\n")
    assert re.search(r"✓ one [^\n]* recovered", t.screen.text()), t.screen.text()
    end(t)
    assert box.read("steps.txt").split() == ["a"], box.read("steps.txt")
