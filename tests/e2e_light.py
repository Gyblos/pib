"""What pib keeps out of the way until it is needed: tools, waiting and drawing. `e2e.py` runs these too."""
import json, os, subprocess

from e2e import PI, PIB, call, results, say, scn
from e2e_swarm import agent, until

WORDS = ["thread_swarm", "thread_grind", "thread_delusional", "thread_pick"]


def words(request):
    return [t for t in request["tools"] if t in WORDS]


def tools_come_with_the_word(box, *engine):
    jobs = [agent("a.", "a"), agent("b.", "b")]
    # The last request of each run: the agents have none of these tools.
    main = lambda *args: (box.pib("-p", "--threads", *engine, *args), [q for q in box.mock.requests() if "one of several agents" not in str(q.get("lastUser"))])[1]
    first = main("write `swarm it` and thread_grind on a card " + scn(say("one")))[-1]
    assert words(first) == [] and "thread_spawn" in first["tools"], first["tools"]
    prompt = box.mock.system(0) if not engine else ""
    # In the middle of the conversation, and in the second message of a run.
    asked = [q for q in main("-c", "something else first " + scn(say("two")), "swarm it 2 " + scn(call("thread_swarm", agents=jobs), say("three")))]
    assert "a." in results(asked) and "b." in results(asked), results(asked)
    # pi hears of a message as soon as it is queued.
    assert [words(q) for q in asked[2 if engine else 1:]] == ([[]] if not engine else []) + [["thread_swarm"], ["thread_swarm"]], [words(q) for q in asked]
    if not engine:
        assert box.mock.system(-1) == prompt, "the instructions changed with the tools"
    # They stay, whoever goes on with it, so that the cache of the conversation does too.
    assert words(main("-c", "and now? " + scn(say("four")))[-1]) == ["thread_swarm"]
    # And another conversation starts without them.
    assert words(main("hello again " + scn(say("five")))[-1]) == []


def test_light_words(box):
    tools_come_with_the_word(box)


def test_light_words_in_message_threads(box):
    """With Anthropic's message threads: once the tools change, all of it is sent again, and it goes on from there."""
    ask = lambda *args: box.pib("-p", "--threads", "--model", "mockthr/mock-model", *args)
    ask(scn(call("bash", command="echo hi"), say("one")), "swarm it 2 " + scn(call("thread_swarm", agents=[agent("a.", "a"), agent("b.", "b")]), say("two")))
    main = [q for q in box.mock.requests() if "one of several agents" not in str(q.get("lastUser"))]
    assert [words(q) for q in main] == [[], [], ["thread_swarm"], ["thread_swarm"]], [words(q) for q in main]
    assert [q["sent"] == q["messages"] for q in main] == [True, False, True, False], [(q["sent"], q["messages"], q["thread"]) for q in main]


def test_light_words_survive_a_summary(box):
    """The tools stay when the message with the word has been summed up, now and when the session is opened again."""
    note = "\n\n<pib-swarm>\nCall thread_delusional once, and then thread_pick.\n</pib-swarm>"

    def talk(*lines, args=()):
        p = subprocess.Popen([PIB, "--mode", "rpc", *args], cwd=box.work, env={**box.env, "PIB_HUB": "1"}, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        for command, ends in lines:
            p.stdin.write(json.dumps(command) + "\n")
            p.stdin.flush()
            while ends not in (line := p.stdout.readline()):
                assert line, f"it ended before {ends}"
        p.stdin.close()
        assert p.wait(10) == 0
        return words(box.mock.requests()[-1])

    prompt = lambda text: ({"type": "prompt", "message": text}, '"agent_end"')
    long = "word " * 3000
    settings = {"compaction": {"keepRecentTokens": 100}}
    box.write("settings.json", {"defaultProvider": "mock", "defaultModel": "mock-model", **settings}, box.agent)
    assert talk(prompt("hello")) == []
    assert talk(prompt("delusional: fly " + long + note), prompt("so? " + long), ({"type": "compact", "id": "c"}, '"id":"c"'), prompt("go on")) == WORDS[2:]
    last = box.mock.body(-1)["messages"]
    assert "delusional: fly" not in json.dumps(last), "nothing was summed up"
    assert talk(prompt("and then?"), args=["--continue"]) == WORDS[2:]


def test_light_words_of_each_leader(box):
    """A leader has the tools of the words that were said to it, and not those of another one."""
    t = box.term()
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send("swarm it 2 " + scn(call("thread_swarm", agents=[agent("a.", "a"), agent("b.", "b")]), say("first over")) + "\r")
    assert t.wait_for(r"first over", 20), t.screen.text()
    t.send("/leader other\r")
    assert t.wait_for(r"2 other", 10), t.screen.text()
    t.send("hello there\r")
    until("the second leader", lambda: t.pump(0.05) and False or [q for q in box.mock.requests() if q.get("lastUser") == "hello there"])
    [other] = [q for q in box.mock.requests() if q.get("lastUser") == "hello there"]
    assert other["messages"] <= 2 and words(other) == [], (other["messages"], other["tools"])


def test_pi_engine_words(box):
    tools_come_with_the_word(box, "--engine", PI)
