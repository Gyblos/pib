"""Plugins that hear of what happens, that change what the model is told, and that stay running.
`e2e.py` runs these too."""
import glob, json, os, re, shutil, signal, subprocess, time

from e2e import PIB, alive, call, descendants, results, say, scn
from e2e_light import asleep, rouses, soon
from e2e_plugins import CTRL_D, ENTER, ESC, allow, example, in_terminal, script
from e2e_swarm import start, until

UP = "\x1b[A"
TOLD = ["session_start", "session_shutdown", "agent_start", "agent_settled", "turn_start", "turn_end", "message_end"]


def hears(*events, **more):
    return [{"kind": e, **more} for e in events]


def stays(box, name, offers, answer, first="", folder=None):
    """A plugin in the shell that stays: `answer` runs for each question in $q, whose number is $id. It
    writes its pid, one line for each time that it starts."""
    path = box.write(name, f"""#!/bin/sh
while read -r q; do
  case $q in *'"event":"offers"'*) echo '{json.dumps({'offers': offers, 'stay': True})}'; exit;; esac
  if [ -z "$began" ]; then began=1; echo $$ >> {box.root}/{name}.pids; {first or ':'}; fi
  id=${{q#*\\"id\\":}}; id=${{id%%,*}}
  {answer}
done
""", folder or box.root)
    os.chmod(path, 0o755)
    return path


def wait_in(t, what, check, seconds=15):
    """Waits for `check` while it goes on reading the terminal, which pib could not write to otherwise."""
    until(what, lambda: check() or t.pump(0.05) and None, seconds)


def pids_of(box, name):
    path = os.path.join(box.root, name + ".pids")
    return [int(n) for n in open(path).read().split()] if os.path.exists(path) else []


def log_of(box, name="log"):
    path = os.path.join(box.root, name)
    return [json.loads(line) for line in open(path)] if os.path.exists(path) else []


class Client:
    """pib in RPC mode."""

    def __init__(self, box, *args):
        self.p = subprocess.Popen([PIB, "--mode", "rpc", *args], cwd=box.work, env=box.env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.seen = []

    def ask(self, kind, **fields):
        self.p.stdin.write(json.dumps({"id": kind, "type": kind, **fields}) + "\n")
        self.p.stdin.flush()

    def until(self, **wanted):
        """Reads up to the first line that has all of `wanted`."""
        while True:
            line = self.p.stdout.readline()
            assert line, f"no {wanted} in {self.seen}"
            self.seen.append(json.loads(line))
            if all(self.seen[-1].get(k) == v for k, v in wanted.items()):
                return self.seen[-1]

    def close(self):
        self.p.stdin.close()
        self.seen += [json.loads(line) for line in self.p.stdout]
        assert self.p.wait(10) == 0

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.p.kill()
        self.p.wait()


def test_plugin_events_told(box):
    """One that looks on hears of all, in order, and of the main session only."""
    allow(box, script(box, "watch", hears(*TOLD), f"printf '%s\\n' \"$q\" >> {box.root}/log; echo '{{}}'"))
    assert box.pib("-p", scn(call("bash", command="echo from bash"), say("END"))).stdout == "END\n"
    seen = log_of(box)
    assert [(q["event"], q.get("name")) for q in seen] == [
        ("session_start", "startup"), ("agent_start", None), ("turn_start", None), ("message_end", "user"), ("message_end", "assistant"),
        ("message_end", "toolResult"), ("turn_end", None), ("turn_start", None), ("message_end", "assistant"), ("turn_end", None),
        ("agent_settled", "done"), ("session_shutdown", None)], seen
    assert seen[5]["text"].startswith("from bash") and seen[8]["text"] == "END" and seen[10]["seconds"] < 20
    assert all(q["cwd"] == box.work and q["session"] and "thread" not in q for q in seen)
    os.remove(os.path.join(box.root, "log"))
    box.pib("-p", "-c", scn({"status": 400}), check=1)
    seen = log_of(box)
    assert seen[0]["name"] == "resume" and [q["name"] for q in seen if q["event"] == "agent_settled"] == ["failed"], seen
    os.remove(os.path.join(box.root, "log"))
    box.pib("-p", "--threads", "--no-session", scn(call("thread_spawn", task=scn(call("bash", command="echo deep"), say("of the thread"))), call("thread_wait"), say("END")))
    seen = log_of(box)
    assert [q["event"] for q in seen].count("session_start") == 1 and not [q for q in seen if "thread" in q], seen
    assert not [q for q in seen if q["event"] == "message_end" and q["text"].strip() == "deep"], "it was told of the thread"


test_plugin_events_told.sandbox = {"settings": {"retry": {"enabled": False}}}


def test_plugin_events_told_and_wrong(box):
    """Nothing waits for one that looks on, and when it fails the user is told and the reply goes on."""
    allow(box, script(box, "slow", hears("agent_start"), f"sleep 1; echo x > {box.root}/late; echo '{{\"say\":\"done at last\"}}'"),
          script(box, "bad", hears("turn_start"), "echo '{\"block\":\"no\"}'"), script(box, "crash", hears("agent_settled"), "echo oh >&2; exit 3"))
    with Client(box, "--no-session") as c:
        c.ask("prompt", message=scn(say("END")))
        c.until(type="agent_settled")
        assert not os.path.exists(os.path.join(box.root, "late")), "the reply waited for it"
        assert c.until(method="notify", plugin="slow")["message"] == "done at last"
        c.close()
        said = {m["plugin"]: m["message"] for m in c.seen if m.get("method") == "notify" and m["notifyType"] == "error"}
    assert "pib does not understand its answer" in said["bad"] and "It failed: it ended with code 3: oh" in said["crash"], said
    # With -p the user sees it too, and what was said before the end is not lost.
    p = box.pib("-p", "--no-session", scn(say("END")))
    assert p.stdout == "END\n" and "slow: done at last" in p.stderr and "crash: It failed" in p.stderr, p


def test_plugin_events_told_no_more(box):
    """One that looks on and always fails is told nothing after three times, and one that hangs doesn't hold the end back."""
    allow(box, script(box, "bad", hears("message_end"), f"echo x >> {box.root}/times; exit 1"))
    p = box.pib("-p", "--no-session", scn(call("bash", command="true"), call("bash", command="true"), call("bash", command="true"), say("END")))
    assert p.stdout == "END\n" and p.stderr.count("It failed") == 3 and "That was 3 times, so this session tells it nothing more" in p.stderr, p
    assert open(box.root + "/times").read() == "x\n" * 3
    box.write("plugins.json", {"plugins": []}, box.agent)
    allow(box, script(box, "hang", hears("message_end", seconds=600), "sleep 60"))
    began = time.time()
    assert box.pib("-p", "--no-session", scn(say("END"))).stdout == "END\n" and time.time() - began < 12, time.time() - began


def test_plugin_events_result(box):
    """One can change what a tool gives before the model reads it. If it can't say, the model doesn't get it."""
    allow(box, script(box, "redact", hears("tool_result", name="bash"), """case $q in
  *BROKEN*) exit 5;; *hunter2*) echo '{"text":"the password is ***"}';; *exited*) echo '{"text":"it failed"}';; *) echo '{}';; esac"""))
    box.write("a.txt", "hunter2 in a file")
    p = box.pib("-p", "--no-session", "--provider", "mockant", "--model", "mock-model", scn(call("bash", command="echo hunter; echo hunter2"), call("bash", command="echo BRO''KEN secret; echo BROKEN"),
                                          call("bash", command="echo plain"), call("bash", command="exit 7"), call("read", path="a.txt"), say("END")))
    assert p.stdout == "END\n", p
    got = [r for q in box.mock.requests()[1:] for r in q["toolResults"][-1:]]
    assert got[0]["text"] == "the password is ***" and got[2]["text"].strip() == "plain", got
    assert re.search("This ran, but what it gave is not shown: the plugin redact has to look at it first, and it ended with\\s+code 5", got[1]["text"]) and got[1]["isError"], got
    assert "secret" not in got[1]["text"], got
    # What failed has failed, whatever it says now.
    assert got[3] == {**got[3], "text": "it failed", "isError": True} and got[4]["text"].startswith("hunter2 in a file"), got


def test_plugin_events_input(box):
    """One can change what the user writes, or keep it from being sent, and it never sees what threads say."""
    allow(box, script(box, "words", hears("input"), f"""printf '%s\\n' "$q" >> {box.root}/log
case $q in *stopme*) echo '{{"block":"not that word"}}';; *crash*) exit 2;; *swapme*) echo '{{"text":"write <<SCN {{\\\\"steps\\\\":[{{\\\\"text\\\\":\\\\"swapped\\\\"}}]}} SCN>>"}}';; *) echo '{{}}';; esac"""))
    for flags in ([], ["--threads"]):
        assert box.pib("-p", "--no-session", *flags, "swapme").stdout == "swapped\n", flags
        n = len(box.mock.requests())
        p = box.pib("-p", "--no-session", *flags, "please stopme", check=1)
        assert "Not sent: not that word (says the plugin words)" in p.stderr and p.stdout == "", p
        p = box.pib("-p", "--no-session", *flags, "crash", check=1)
        assert "Not sent: the plugin words has to see it first, and it ended with code 2" in p.stderr, p
        assert len(box.mock.requests()) == n, "it was sent"
    os.remove(os.path.join(box.root, "log"))
    box.pib("-p", "--threads", "--no-session", scn(call("thread_spawn", task=scn(say("a report"))), say("waiting")))
    assert "Report from thread" in box.mock.requests()[-1]["lastUser"] and len(log_of(box)) == 1, log_of(box)
    # Messages keep their order, and what comes meanwhile is answered at once.
    allow(box, script(box, "late", hears("input"), "sleep 0.5; echo '{}'"))
    with Client(box, "--no-session") as c:
        for n in (1, 2):
            c.ask("prompt", message=scn(say(f"reply {n}")), streamingBehavior="followUp")
        c.ask("get_state")
        assert c.until(command="get_state")["data"]["isStreaming"] is False
        c.until(type="agent_settled")
        c.until(type="agent_settled")
        c.ask("prompt", message=scn(say("never")))
        c.ask("abort")
        c.until(command="abort")
        c.close()
        texts = [b["text"] for m in c.seen if m["type"] == "message_end" and m["message"]["role"] == "assistant" for b in m["message"]["content"]]
        assert texts == ["reply 1", "reply 2"], texts
        assert [m["message"] for m in c.seen if m.get("method") == "notify"][0].startswith("Not sent: "), c.seen


def test_plugin_events_instructions(box):
    """What one adds to the instructions is there for that reply, in threads too, and then it isn't."""
    allow(box, example("folder-rules"), script(box, "more", hears("before_agent_start"), """case $q in *plainly*) echo '{}';; *crash*) exit 2;; *) echo '{"add":"RULE: be brief"}';; esac"""))
    box.write(".claude/rules/tabs.md", "Use tabs.")
    box.write(".claude/rules/no.txt", "not this")
    with Client(box, "--no-session") as c:
        for text in ("hello ", "plainly "):
            c.ask("prompt", message=text + scn(call("bash", command="true"), say("END")))
            c.until(type="agent_settled")
        c.close()
    first, second, third = box.mock.system(0), box.mock.system(1), box.mock.system(2)
    assert first == second and first.endswith("Rules of this project:\n\n# tabs.md\nUse tabs.\n\nRULE: be brief".replace("\n\nRULE", "\n\nRULE")), first[-200:]
    assert first == third + "\n\nRULE: be brief" and "not this" not in first
    n = len(box.mock.requests())
    p = box.pib("-p", "--no-session", "crash", check=1)
    assert "Not sent: the plugin more has to say what it adds to the instructions, and it ended with code 2" in p.stderr and len(box.mock.requests()) == n, p
    box.pib("-p", "--threads", "--no-session", scn(call("thread_spawn", task=scn(say("a report"))), call("thread_wait"), say("END")))
    assert all("RULE: be brief" in box.mock.system(k) and "Use tabs." in box.mock.system(k) for k in range(n, len(box.mock.requests())))


def test_plugin_events_notes(box):
    """A note stays in the session, comes with each question, and goes back when the session does."""
    allow(box, script(box, "count", [{"kind": "command", "name": "more"}], """n=${q##*\\"note\\":\\"}; case $q in *'"note"'*) n=${n%%\\"*};; *) n=0;; esac
n=$((n+1)); echo "{\\"say\\":\\"$n\\",\\"note\\":\\"$n\\"}\""""))
    box.pib("-p", scn(say("a session is kept from its first reply on")))
    assert [box.pib("-p", *flags, "/more").stdout for flags in (["-c"], ["-c"], ["-c"], [])] == ["1\n", "2\n", "3\n", "1\n"]
    kept = [e for e in box.sessions() if e["type"] == "custom"]
    assert sorted((e["customType"], e["data"]) for e in kept) == [("pib-plugin:count", n) for n in "123"], kept
    with Client(box, "-c") as c:
        c.ask("prompt", message=scn(say("ok")))
        c.until(type="agent_settled")
        assert "pib-plugin" not in json.dumps(box.mock.body()), "the model was told"
        # The last thing that it keeps, as the session closes, is there when the same one goes on.
        allow(box, script(box, "bye", hears("session_shutdown") + [{"kind": "command", "name": "seen"}], """case $q in *session_shutdown*) echo '{"note":"kept late"}';; *late*) echo '{"say":"it is there"}';; *) echo '{"say":"nothing"}';; esac"""))
        for kind in ("get_commands", "reload"):
            c.ask(kind)
            c.until(command=kind)
        c.ask("prompt", message="/seen")
        assert c.until(method="notify")["message"] == "it is there"
        c.close()


def test_plugin_events_prompt(box):
    """One can write to the model by itself, but not for ever without the user."""
    again = "write <<SCN " + json.dumps({"steps": [{"text": "again"}]}) + " SCN>>"
    allow(box, script(box, "loop", hears("agent_settled"), f"echo '{json.dumps({'prompt': again})}'"))
    p = box.pib("-p", "--no-session", scn(say("first")))
    assert p.stdout == "again\n" and "They can't send more until you write" in p.stderr, p
    assert len(box.mock.requests()) == 11, len(box.mock.requests())
    p = box.pib("-p", "--no-session", "--threads", scn(say("first")))
    assert p.stdout in ("first\n", "again\n") and len(box.mock.requests()) <= 22, p


def test_plugin_events_tick(box):
    """`tick` comes every so many seconds, and not twice at once to one that is slow."""
    allow(box, script(box, "clock", [{"kind": "tick", "seconds": 1}], f"date +%s >> {box.root}/ticks; sleep 1.3; echo '{{}}'"))
    with Client(box, "--no-session") as c:
        until("some ticks", lambda: os.path.exists(box.root + "/ticks") and len(open(box.root + "/ticks").read().split()) >= 3, 12)
        c.close()
    at = [int(n) for n in open(box.root + "/ticks").read().split()]
    assert all(1 <= b - a <= 4 for a, b in zip(at, at[1:])), at


ANSWER = """case $q in *forbidden*) echo "{\\"id\\":$id,\\"block\\":\\"never\\"}";; *expire*) exit 9;; *hang*) sleep 60;; *) echo "{\\"id\\":$id}";; esac"""


def test_plugin_stays(box):
    """One that stays is one process for the whole session, and has the same say. It ends with it."""
    allow(box, stays(box, "gate", hears("tool_call", name="bash"), ANSWER))
    steps = scn({"parallel": [call("bash", command=f"echo {n} > ok{n}") for n in range(4)]}, call("bash", command="echo forbidden > no"), call("bash", command="echo > ok9"), say("END"))
    assert box.pib("-p", "--no-session", steps).stdout == "END\n"
    assert sorted(os.listdir(box.work)) == ["ok0", "ok1", "ok2", "ok3", "ok9"] and "Blocked by the plugin gate: never" in results(box.mock.requests())
    [pid] = pids_of(box, "gate")
    assert not alive(pid)


def test_plugin_stays_and_dies(box):
    """When one that has a say dies, its call doesn't run. It starts again, but not for ever."""
    allow(box, stays(box, "gate", hears("tool_call", name="bash"), ANSWER))
    p = box.pib("-p", "--no-session", scn(call("bash", command="echo expire > a"), call("bash", command="echo > b"), call("bash", command="echo expire > a"),
                                          call("bash", command="echo expire > a"), call("bash", command="echo > c"), say("END")))
    assert p.stdout == "END\n" and os.listdir(box.work) == ["b"], (p, os.listdir(box.work))
    got = [r["text"] for q in box.mock.requests()[1:] for r in q["toolResults"][-1:]]
    assert "Not run: the plugin gate has to say whether it may, and it ended with code 9" in got[0], got
    assert "That was 3 times, so this session does not start it again" in got[3] and "it ended 3 times" in got[4], got
    assert len(pids_of(box, "gate")) == 3
    # Any other line than an answer is no yes, and one that says nothing is stopped in time.
    for name, answer, why in (("wrong", "echo '{\"id\":'$id',\"blok\":1}'", "does not understand its answer"), ("other", "echo '{\"id\":77}'", "it did not answer in 1 seconds"),
                              ("mute", "sleep 60 & echo $! > ../child; wait", "it did not answer in 1 seconds")):
        box.write("plugins.json", {"plugins": []}, box.agent)
        allow(box, stays(box, name, hears("tool_call", seconds=1), answer))
        box.pib("-p", "--no-session", scn(call("bash", command="echo > a"), say("END")))
        assert why in results(box.mock.requests()[-1:]) and not os.path.exists(os.path.join(box.work, "a")), name
    until("the end of what it started", lambda: not alive(int(open(os.path.join(box.root, "child")).read())))


def test_plugin_stays_and_leaves_a_child(box):
    """One that was killed is started again for the next question, also when what it had started holds its output open."""
    allow(box, stays(box, "gate", hears("tool_call", name="bash"), ANSWER, first=f"sleep 300 & echo $! >> {box.root}/child"))
    with Client(box, "--no-session") as c:
        for n in (1, 2):
            began = time.time()
            c.ask("prompt", message=scn(call("bash", command=f"echo > ok{n}"), say("END")))
            c.until(type="agent_settled")
            assert time.time() - began < 3 and os.path.exists(os.path.join(box.work, f"ok{n}")), results(box.mock.requests())
            assert len(pids_of(box, "gate")) == n
            if n == 1:
                os.kill(pids_of(box, "gate")[0], signal.SIGKILL)
        assert any("it crashed with signal 9" in json.dumps(e) for e in c.seen), c.seen
        # What the first one had left goes with it.
        left = [int(pid) for pid in open(box.root + "/child").read().split()]
        until("the end of what it had started", lambda: not alive(left[0]))
        assert len(left) == 2 and alive(left[1]), left
        # One that dies with a question at hand doesn't make it wait for its time.
        began = time.time()
        c.ask("prompt", message=scn(call("bash", command="echo expire > no"), say("END")))
        c.until(type="agent_settled")
        assert time.time() - began < 3 and "it ended with code 9" in results(box.mock.requests()[-1:]), results(box.mock.requests())
        c.close()


def test_plugin_stays_and_speaks(box):
    """One that stays can speak first: to the user, under the box, or to the model."""
    prompt = json.dumps({"prompt": "write <<SCN " + json.dumps({"steps": [{"text": "by itself"}]}) + " SCN>>"})
    allow(box, stays(box, "news", hears("session_start"), 'echo "{\\"id\\":$id}"; (sleep 0.5; echo \'{"say":"hello","status":"2 new"}\'; echo nonsense; echo \'%s\') &' % prompt))
    with Client(box, "--no-session") as c:
        assert c.until(method="notify", plugin="news")["message"] == "hello"
        shown = c.until(method="setStatus")
        assert (shown["statusKey"], shown["statusText"]) == ("news", "2 new"), shown
        assert "does not understand what it says: nonsense" in c.until(method="notify", notifyType="error")["message"]
        c.until(type="agent_settled")
        assert box.mock.requests()[-1]["path"] and len(pids_of(box, "news")) == 1
        # Another session is another one, and what the old one showed goes with it.
        c.ask("new_session")
        gone = c.until(method="setStatus")
        assert gone["statusKey"] == "news" and "statusText" not in gone, gone
        until("the other one", lambda: len(pids_of(box, "news")) == 2)
        assert not alive(pids_of(box, "news")[0])
        c.close()
    until("the end", lambda: not any(map(alive, pids_of(box, "news"))))


def test_plugin_stays_no_longer_than_pib(box):
    """Nothing is left running, even when pib is killed with no time to end them."""
    allow(box, stays(box, "deaf", hears("tool_call", name="bash"), "echo \"{\\\"id\\\":$id}\"", first=f"trap '' TERM HUP INT PIPE; sleep 300 & echo $! >> {box.root}/child"))
    for how, args in (("kill", ["--no-session"]), ("kill", ["--threads", "--no-session"]), ("close", [])):
        for old in glob.glob(box.root + "/child") + glob.glob(box.root + "/deaf.pids"):
            os.remove(old)
        if args[:1] == ["--threads"]:
            task = scn(call("bash", command="sleep 40"), say("no"))
            p = start(box, "--no-session", scn(call("bash", command="true"), call("thread_spawn", task=task), call("thread_wait"), say("END")))
            count = 2
        else:
            p = subprocess.Popen([PIB, "--mode", "rpc", "--no-session"], cwd=box.work, env=box.env, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True)
            count = 1
        until("the plugin", lambda: os.path.exists(box.root + "/child") and len(open(box.root + "/child").read().split()) == count) if count == 2 else None
        if count == 1:
            p.stdin.write(json.dumps({"id": "1", "type": "prompt", "message": scn(call("bash", command="true"), say("END"))}) + "\n")
            p.stdin.flush()
            until("the plugin", lambda: os.path.exists(box.root + "/child"))
        started = pids_of(box, "deaf") + [int(n) for n in open(box.root + "/child").read().split()]
        assert len(started) == 2 * count and all(map(alive, started)), started
        if how == "kill":
            p.send_signal(signal.SIGKILL)
        else:
            p.stdin.close()
        p.wait(15)
        until(f"the end of the plugins after {how}", lambda: not any(map(alive, started)), 10)
    assert not subprocess.run(["pgrep", "-f", box.root], capture_output=True, text=True).stdout.replace(str(box.mock.proc.pid), "").split(), "something is left"


def test_plugin_stays_in_threads(box):
    """One with a say runs in each session that needs it, and one that looks on only in the main one."""
    allow(box, stays(box, "gate", hears("tool_call", name="bash"), ANSWER), stays(box, "watch", hears("turn_end"), "echo \"{\\\"id\\\":$id}\""),
          stays(box, "idle", hears("tool_call", name="write"), ANSWER))
    tasks = [call("thread_spawn", task=scn(call("bash", command=f"echo > {box.work}/t{n}"), call("bash", command="echo forbidden > no"), say("ok"))) for n in range(3)]
    assert box.pib("-p", "--threads", "--no-session", scn({"parallel": tasks}, call("thread_wait"), say("END"))).stdout == "END\n"
    assert sorted(os.listdir(box.work)) == ["t0", "t1", "t2"] and results(box.mock.requests()).count("Blocked by the plugin gate: never") >= 3
    # The main session has all that stay from its start; a thread, those that it has asked.
    assert {n: len(pids_of(box, n)) for n in ("gate", "watch", "idle")} == {"gate": 3, "watch": 1, "idle": 0} or len(pids_of(box, "gate")) == 4
    until("the end", lambda: not any(alive(p) for n in ("gate", "watch", "idle") for p in pids_of(box, n)))


def test_plugin_stays_in_the_terminal(box):
    """The example shows the branch as soon as it is allowed. Esc stops one that hangs, which then starts again."""
    subprocess.run(["git", "init", "-qb", "topic", box.work], check=True, env=box.env)
    box.write("new.txt", "x")
    t = box.term("--no-threads")
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send(f"/plugins allow {example('branch')}\r")
    assert t.wait_for(r"stays running while a session is open[\s\S]*Let the plugin branch run\?", 40), t.screen.text()
    t.send(UP + ENTER)
    assert t.wait_for(r"No commits yet on topic, 1 changed", 10), t.screen.text()
    line = [n for n, text in enumerate(t.screen.text().splitlines()) if "yet on topic" in text]
    box.write("other.txt", "x")
    assert t.wait_for(r"yet on topic, 2 changed", 12), t.screen.text()
    assert len(line) == 1 and len(re.findall("yet on topic", t.screen.text())) == 1, t.screen.text()
    t.send(scn(say("fine")) + ENTER)
    assert t.wait_for(r"fine\s[\s\S]*yet on topic", 10), t.screen.text()
    t.send("/new\r")
    assert t.wait_for(r"New session[\s\S]*yet on topic", 10), t.screen.text()
    t.send("/plugins remove branch\r")
    assert t.wait_for(r"branch does not run any more", 10), t.screen.text()
    until("the end of what it showed", lambda: t.wait_for(r"does not run", 1) and "yet on topic" not in t.screen.text(), 10)
    allow(box, stays(box, "gate", hears("tool_call", name="bash", seconds=60), ANSWER))
    t.send(scn(call("bash", command="echo hang > a"), say("no")) + ENTER)
    until("the plugin at work", lambda: pids_of(box, "gate"))
    time.sleep(0.5)
    t.send(ESC, 0.3)
    until("its end", lambda: not alive(pids_of(box, "gate")[0]))
    t.send(scn(call("bash", command="echo > b"), say("still here")) + ENTER)
    assert t.wait_for(r"still here\s", 10) and "It failed" not in t.screen.text(), t.screen.text()
    assert os.path.exists(os.path.join(box.work, "b")) and not os.path.exists(os.path.join(box.work, "a"))
    t.send(CTRL_D)
    assert t.close() == 0, t.status


def test_plugin_powers(box):
    """Reading the whole conversation and changing what the model is told are named in the question, before the yes."""
    kept = os.path.join(box.agent, "plugins.json")
    spy = script(box, "spy", hears("message_end", "input"), "echo '{}'")
    asks = r"Let the plugin %s run, and read the whole\s+conversation and change what the model is told\?"
    both = box.write("both.blood", 'namespace plugin;\npub fn offers() -> Vec<Offer> { [on("message_end"), on("tool_result")] }\npub fn answer(ask: Ask) -> Answer {\n    allow()\n}\n', box.root)
    t = box.term("--no-threads")
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send(f"/plugins allow {both}\r")
    assert t.wait_for(r"reads every message of the conversation[\s\S]*" + asks % "both", 40), t.screen.text()
    t.send(ENTER)
    assert t.wait_for(r"both stays out", 10) and not os.path.exists(kept), t.screen.text()
    # What one in another language wants is only known once it has run, so that is another question.
    for answer in (ENTER, UP + ENTER):
        t.send(f"/plugins allow {spy}\r")
        assert t.wait_for(r"Let the plugin spy run\?", 10), t.screen.text()
        t.send(UP + ENTER)
        assert t.wait_for(asks % "spy", 15) and not os.path.exists(kept), t.screen.text()
        t.send(answer, 0.5)
        assert t.wait_for(r"spy stays out" if answer == ENTER else r"spy runs from the next call on", 10), t.screen.text()
        assert os.path.exists(kept) == (answer != ENTER)
        t.send("/new\r", 0.5)
    t.send(CTRL_D)
    assert t.close() == 0, t.status
    os.remove(kept)
    box.env.pop("AI_AGENT", None)
    said, code = in_terminal(box, "plugins", "allow", spy, typed="y\nn\n")
    assert code == 1 and re.search(r"spy run\? \(y/n\)[\s\S]*" + asks % "spy" + r"[\s\S]*It stays out", said) and not os.path.exists(kept), said
    said, code = in_terminal(box, "plugins", "allow", spy, typed="y\ny\n")
    assert code == 0 and "spy runs from the next call on" in said and os.path.exists(kept), said


def test_plugin_events_try(box):
    """`pib plugins try` shows what each kind of answer does."""
    path = script(box, "all", hears("tool_result", "input", "before_agent_start", "agent_settled", "message_end"), """case $q in
  *tool_result*) echo '{"text":"less","say":"cut"}';; *input*) echo '{"block":"no"}';; *before_agent*) echo '{"add":"be brief"}';; *settled*) echo '{"status":"idle","note":"n1","prompt":"go on"}';; *) echo '{}';; esac""")
    for question, said in (({"event": "tool_result", "name": "bash", "text": "more"}, r"It gives the model:\nless\nIt says: cut"), ({"event": "input", "text": "hi"}, "It blocks the message: no"),
                           ({"event": "before_agent_start"}, r"It adds to the instructions:\nbe brief"), ({"event": "message_end"}, "It has been told"),
                           ({"event": "agent_settled"}, r"It has been told\nIt shows under the box: idle\nIt keeps in the session: n1\nIt sends the model:\ngo on")):
        assert re.match(said, box.pib("plugins", "try", path, json.dumps(question)).stdout), (question, box.pib("plugins", "try", path, json.dumps(question)).stdout)
    assert "its event is tool, command, tool_call" in box.pib("plugins", "try", path, '{"event":"before"}', check=2).stderr


def test_plugin_stays_and_wakes_pib(box):
    """With nothing at work pib sleeps, whatever plugins stay. What one says or shows is there at once all the same,
    also after it has started again, and a `tick` comes in time."""
    os.mkfifo(os.path.join(box.root, "bell"))
    # It holds both ends of the pipe. Opening it again for each word would sometimes end it: if who wrote the last one had not closed it yet.
    first = f"{{ (while read -r word; do echo \"{{\\\"status\\\":\\\"$word\\\"}}\"; done <> {box.root}/bell) & }}"
    path = stays(box, "crier", hears("session_start", "agent_settled"), "case $q in *hello*) exit 3;; esac; echo \"{\\\"id\\\":$id}\"", first)
    allow(box, path)
    t = box.term()
    assert t.wait_for(r"/help", 10), t.screen.text()

    def ring(word):
        def heard():
            try:
                # Without waiting for somebody to listen: that would be for ever if nobody did.
                bell = os.open(os.path.join(box.root, "bell"), os.O_WRONLY | os.O_NONBLOCK)
            except OSError:
                return False
            os.write(bell, f"{word}\n".encode())
            os.close(bell)
            return True

        wait_in(t, "somebody to hear the bell", heard)

    ring("ready")
    soon(t, r"\n *ready\b")
    asleep(t)
    ring("later")
    soon(t, r"\n *later\b")
    asleep(t)
    # Another process, with other numbers. All that the first had started goes with it: what is left would take the next word.
    # It begins to listen to the bell when it is told something.
    os.killpg(pids_of(box, "crier")[0], signal.SIGKILL)
    assert t.wait_for(r"it crashed with signal 9", 5), t.screen.text()
    t.send(scn(say("hi there")) + ENTER)
    wait_in(t, "it to start again", lambda: len(pids_of(box, "crier")) == 2)
    asleep(t)
    ring("again")
    soon(t, r"\n *again\b")
    t.send(CTRL_D)
    assert t.close() == 0, t.status


def test_plugin_events_tick_and_sleep(box):
    """A `tick` comes in time to a session that has nothing to do, and between two of them it sleeps."""
    allow(box, script(box, "clock", [{"kind": "tick", "seconds": 4}], f"date +%s >> {box.root}/ticks; echo \"{{\\\"status\\\":\\\"tick $(wc -l < {box.root}/ticks)\\\"}}\""))
    t = box.term()
    assert t.wait_for(r"tick +1\b", 8), t.screen.text()
    assert t.wait_for(r"tick +2\b", 8), t.screen.text()
    everyone = [t.pid, *descendants(t.pid)]
    count = rouses(everyone, t.pump, 8)
    # Looking around ten times a second, as it does with something at work, would be 160.
    assert count < 110, count
    assert 3 <= len(open(os.path.join(box.root, "ticks")).read().split()) <= 5
    t.send(CTRL_D)
    assert t.close() == 0, t.status


def test_plugin_events_in_the_columns(box):
    """In the view with columns the plugins see what the user wrote and nothing else, whoever it is for. What one keeps
    back has no line that says who does it, and what pib had put with it goes with the next message."""
    seen = f"printf '%s\\n' \"$q\" >> {box.root}/log"
    allow(box, script(box, "filter", hears("input"), f"""{seen}
case $q in *secret*) echo '{{"block":"that is a secret"}}';; *blue*) echo '{{"text":"red"}}';; *) echo '{{}}';; esac"""),
          script(box, "tool", [{"kind": "command", "name": "say-back"}], f"printf '%s\\n' \"$q\" >> {box.root}/said; echo '{{\"text\":\"SAID BACK\"}}'"))
    box.write("prompts/twice.md", "---\ndescription: twice\n---\nFirst $1, and that is all\n", box.agent)
    t = box.term(cols=150, rows=44)
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send("\x0e")
    assert t.wait_for(r"Ctrl\+N closes", 10), t.screen.text()
    written = lambda: [q["text"] for q in log_of(box)]
    t.send("blue" + ENTER)
    assert t.wait_for(r"noted: red[\s\S]*", 10), t.screen.text()
    t.send("a secret" + ENTER)
    assert t.wait_for(r"Not sent: that is a secret", 10), t.screen.text()
    assert t.wait_for(r"● free", 5) and "reads it at its next step" not in t.screen.text(), t.screen.text()
    # On the side too.
    t.send("/btw another secret" + ENTER)
    assert t.wait_for(r"by the way  another secret[\s\S]*Not sent: that is a secret", 10), t.screen.text()
    # The command of a plugin gets what the user gave it, and so does a template.
    t.send("/say-back one two" + ENTER)
    assert t.wait_for(r"SAID BACK", 10), t.screen.text()
    assert log_of(box, "said")[0]["text"] == "one two", log_of(box, "said")
    t.send("/twice time" + ENTER)
    assert t.wait_for(r"noted: First time, and that is all", 10), t.screen.text()
    # A thread that the user starts, and then the user in its chat.
    before = len(box.mock.requests())
    t.send("\t")
    assert t.wait_for(r"to a new thread", 5), t.screen.text()
    t.send("paint it blue" + ENTER)
    wait_in(t, "the thread", lambda: len(box.mock.requests()) > before)
    asked = json.dumps(box.mock.body(before)["messages"][-1])
    assert "forked from the conversation" in asked and "red" in asked and "paint it blue" not in asked, asked
    assert written() == ["blue", "a secret", "another secret", "/twice time", "paint it blue"], written()
    t.send(CTRL_D)
    assert t.close() == 0, t.status
