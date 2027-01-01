"""Another program drives a hub over JSON: `--mode rpc --threads`. Run by tests/e2e.py."""
import contextlib, json, os, shutil, signal, subprocess, sys, threading, time

from e2e import PIB, ROOT, alive, call, descendants, pids, say, scn, thinking_models
from e2e_grind import grind, project
from e2e_plugins import GATE, HOOK, allow, script
from e2e_swarm import until
from e2e_work import git, repo, snapshot, worktrees


class Client:
    """What a program that shows a hub needs: it keeps the state by applying each event in order."""

    def __init__(self, box, *args, reads=True):
        self.p = subprocess.Popen([PIB, "--mode", "rpc", "--threads", *args], cwd=box.work, env=box.env,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        box.terms.append(self)
        self.pid, self.status = self.p.pid, None
        self.seen, self.threads, self.run, self.answers, self.sent = [], {}, {}, {}, 0
        self.reading = threading.Event()
        if reads:
            self.reading.set()
        self.reader = threading.Thread(target=self.read, daemon=True)
        self.reader.start()

    def read(self):
        while True:
            self.reading.wait()
            try:
                line = self.p.stdout.readline()
            except ValueError:  # closed by a test
                return
            if not line:
                return
            self.take(json.loads(line))

    def take(self, m):
        kind = m["type"]
        if kind == "thread_state":
            self.threads.setdefault(m["thread"], {}).update(m["state"])
        elif kind == "thread_gone":
            del self.threads[m["thread"]]
        elif kind == "run_state":
            self.run.update(m["state"])
        elif kind == "events_lost":
            self.threads, self.run = {t["id"]: t for t in m["state"]["threads"]}, m["state"]["run"]
        elif kind == "response":
            # As the events had left it when the answer came.
            m["mine"] = json.loads(json.dumps({"threads": self.threads, "run": self.run}))
            self.answers[m.get("id")] = m
        self.seen.append(m)

    def send(self, kind, **fields):
        self.sent += 1
        id = fields.pop("id", f"h-state-{self.sent}")  # like those of the hub, which must not mix them up
        self.p.stdin.write((json.dumps({"id": id, "type": kind, **fields}) + "\n").encode())
        self.p.stdin.flush()
        return id

    def ask(self, kind, seconds=15, good=True, **fields):
        self.answers.pop(fields.get("id"), None)
        id = self.send(kind, **fields)
        answer = self.until(f"an answer to {kind}", lambda: self.answers.pop(id, None), seconds)
        assert answer["command"] == kind and answer["success"] == good, answer
        return answer.get("data") if good else answer["error"]

    def until(self, what, check, seconds=15):
        end = time.time() + seconds
        while not (found := check()):
            assert time.time() < end, f"{what}: not in {seconds} s\n{json.dumps(self.threads)[:1500]}\n{json.dumps(self.run)}\n{[m for m in self.seen if m['type'] != 'message_update'][-8:]}"
            time.sleep(0.02)
        return found

    def is_now(self, thread, seconds=15, **fields):
        """Waits until a thread is like this, by what the events have said."""
        self.until(f"{thread} {fields}", lambda: all(self.threads.get(thread, {}).get(k) == v for k, v in fields.items()), seconds)
        return self.threads[thread]

    def same(self):
        """The events, in order, give what the whole state says."""
        id = self.send("get_hub_state")
        m = self.until("the state", lambda: self.answers.pop(id, None))
        whole = {"threads": {t["id"]: t for t in m["data"]["threads"]}, "run": m["data"]["run"]}
        assert m["mine"] == whole, (m["mine"], whole)
        return m["data"]

    def said(self, thread="main"):
        """The texts that a session has finished."""
        events = [m if thread == "main" else m.get("event", {}) for m in list(self.seen) if thread == "main" or m.get("thread") == thread]
        ends = [e["message"] for e in events if e.get("type") == "message_end" and e["message"]["role"] == "assistant"]
        return ["".join(b.get("text", "") for b in m["content"]) for m in ends]

    def close(self, timeout=10):
        if self.status is None:
            self.reading.set()
            self.p.stdin.close()
            self.status = self.p.wait(timeout or 10)
            self.reader.join(5)
            self.errors = self.p.stderr.read().decode()
        return self.status


def agents(*some):
    return call("thread_swarm", agents=[{"name": name, "task": task} for name, task in some])


def wait_file(path):
    return call("bash", command=f"for i in $(seq 600); do [ -e '{path}' ] && break; sleep 0.05; done")


def test_hub_rpc_swarm(box):
    """A swarm only over JSON: it starts, one is answered, another stopped, the limit comes and goes, and it comes back."""
    c = Client(box)
    plan = c.ask("plan_swarm", message="swarm it 3: make it blue")
    assert (plan["word"], plan["least"], plan["most"]) == ("swarm it", 3, 3) and plan["costOfEach"] > 0, plan
    assert c.ask("plan_swarm", message="make it blue") == {"word": None}
    started = time.time() * 1000
    task = agents(("asks", scn(say("Which color do you want?"))), ("slow", scn(call("bash", command="sleep 60"), say("never"))),
                  ("edits", scn(call("write", path="new.txt", content="a\nb\n"), wait_file(box.root + "/go"), say("edited"))))
    assert c.ask("prompt", message="swarm it 3 " + scn(task, call("thread_wait"), say("ALL OVER"))) == {"disposition": "taken"}
    c.is_now("t1", status="done", question="Which color do you want?", name="asks", parent="main")
    # Whoever started it may answer it still.
    assert c.threads["t1"]["attention"] == "working", c.threads["t1"]
    assert c.is_now("t2", status="running", activity="bash sleep 60")["contextWindow"] == 200_000
    edits = c.is_now("t3", status="running", files=[{"path": box.work + "/new.txt", "added": 2, "removed": 0}])
    assert started - 1000 < edits["startedAt"] < time.time() * 1000 + 1000 and edits["endedAt"] is None, edits
    c.same()
    assert c.ask("prompt", thread="t1", message=scn(say("blue it is"))) == {"disposition": "taken"}
    c.is_now("t1", status="done", report="blue it is", question="")
    assert c.ask("thread_stop", thread="t2") == {"stopped": 1}
    c.is_now("t2", status="stopped")
    box.write("go", "", box.root)
    c.is_now("t3", status="done", attention="ready")
    c.until("the end", lambda: "ALL OVER" in c.said())
    c.is_now("main", status="done")
    c.ask("thread_read", thread="t3")
    c.is_now("t3", attention="idle")
    spent = c.same()["run"]["spent"]
    assert spent > 0
    # The limit: everything waits for the client, which is the user.
    c.ask("set_limit", limit=spent + 0.02)
    c.ask("prompt", message=scn(call("bash", command="echo one >>steps"), call("bash", command="echo two >>steps"), call("bash", command="echo three >>steps"), say("WENT ON")))
    c.until("the limit", lambda: c.run["paused"] and c.run["canGoOn"] and c.run["goOnAdds"] > 0)
    assert c.ask("prompt", message="and then?") == {"disposition": "held"}
    assert "Spending limit" in c.ask("compact", good=False)
    c.same()
    c.ask("go_on")
    c.until("it to go on", lambda: c.run["paused"] is None and "WENT ON" in c.said())
    assert c.ask("go_on", good=False) == "Nothing waits for you to go on"
    c.ask("set_limit", limit=None)
    c.until("no limit", lambda: c.run["limit"] is None)
    c.is_now("main", status="done")
    before = c.same()
    # The call that the limit cut is not repeated by this model, which takes it as done.
    steps = box.read("steps").split()
    assert c.close() == 0 and steps in (["one", "two", "three"], ["one", "three"]), (steps, c.errors)
    # Another day.
    c = Client(box, "-c")
    c.until("its threads", lambda: {"t1", "t2", "t3"} <= set(c.threads))
    after = {t["id"]: t for t in c.same()["threads"]}
    for t in before["threads"][1:]:
        for field in ("name", "task", "status", "report", "parent", "sessionFile"):
            assert after[t["id"]][field] == t[field], (field, t, after[t["id"]])
    # A thread that had ended goes on from its own conversation.
    c.ask("prompt", thread="t1", message=scn(say("still blue")))
    c.is_now("t1", status="done", report="still blue")
    assert box.mock.requests()[-1]["messages"] > 3, box.mock.requests()[-1]


test_hub_rpc_swarm.sandbox = {"price": 0.01}


def test_hub_rpc_commands(box):
    """The commands of a session go to the one that is named, and each answer comes with the id that was given."""
    thinking_models(box)
    c = Client(box)
    assert c.ask("thread_open", message=scn(say("from the start"))) == {"thread": "t1"}
    c.is_now("t1", status="done", report="from the start")
    texts = lambda data: [b["text"] for m in data["messages"] if m["role"] == "assistant" for b in m["content"] if b["type"] == "text"]
    assert texts(c.ask("get_messages", thread="t1"))[-1] == "from the start"
    end = c.ask("get_messages", thread="t1", last=1)
    assert texts(end) == ["from the start"] and len(end["messages"]) == 1 and end["earlier"] >= 1, end
    assert c.ask("get_messages")["messages"] == []
    # Without an id, and with one that is not unique.
    c.p.stdin.write(b' {"type":"get_state","thread":"t1"} \n{"id":"x","type":"get_state"}\n{"id":"x","type":"get_commands"}\nnonsense\n{"id":"n"}\n[1]\n\n')
    c.p.stdin.flush()
    c.until("all answers", lambda: len([m for m in c.seen if m["type"] == "response" and m.get("id") in (None, "x", "n")]) == 6)
    some = [(m.get("id"), m["command"], m.get("thread"), m["success"]) for m in c.seen if m["type"] == "response" and m.get("id") in (None, "x", "n")]
    assert sorted(some, key=str) == sorted([(None, "get_state", "t1", True), ("x", "get_state", None, True), ("x", "get_commands", None, True),
                                            (None, "parse", None, False), ("n", "", None, False), (None, "parse", None, False)], key=str), some
    # What cannot be done says why.
    assert "no thread \"t9\"" in c.ask("get_state", thread="t9", good=False)
    assert "Unknown command" in c.ask("fly", good=False)
    assert "Missing message" in c.ask("prompt", good=False)
    assert "Say which thread" in c.ask("thread_stop", good=False)
    assert "gone" in c.ask("answer", question="q", yes=True, good=False)
    assert "git repository" in c.ask("prompt", message="grind it: make it fast", good=False)
    assert "git repository" in c.ask("plan_swarm", message="grind it: make it fast", good=False)
    assert "no session at /none" in c.ask("switch_session", sessionPath="/none", good=False)
    assert set(c.threads) == {"main", "t1"}
    # Words that the user did not write start nothing.
    asked = len(box.mock.requests())
    c.ask("prompt", message="read this: swarm it 2 " + scn(say("only read")), words=False)
    c.until("its end", lambda: "only read" in c.said())
    assert "<pib-swarm" not in json.dumps(box.mock.body(asked)["messages"][-1]), box.mock.body(asked)["messages"][-1]
    # A change of a session is seen in the state, and images go with a message.
    c.ask("set_session_name", name="The shop")
    c.is_now("main", sessionName="The shop")
    c.ask("set_model", provider="mock", modelId="think-one")
    c.is_now("main", model="mock/think-one")
    image = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    for thread in ("main", "t1"):
        asked = len(box.mock.requests())
        c.ask("prompt", thread=thread, message="look", images=[{"type": "image", "data": image, "mimeType": "image/png"}], id=thread)
        c.until("the image", lambda: len(box.mock.requests()) > asked)
        assert image in json.dumps(box.mock.body(asked)["messages"][-1]), thread
    c.is_now("t1", status="done")
    c.is_now("main", status="done")
    # A large message, and its answer.
    big = "x" * 3_000_000
    c.ask("prompt", message=big)
    until("the large message", lambda: any(len(json.dumps(box.mock.body(-1)["messages"][-1])) > 3_000_000 for _ in [0]), 20)
    c.is_now("main", status="done")
    assert big in json.dumps(c.ask("get_messages", seconds=30))
    # A new session: its threads are gone, and the next one is another.
    c.ask("new_session")
    c.until("the threads to go", lambda: set(c.threads) == {"main"} and c.threads["main"]["sessionName"] == "")
    c.is_now("main", contextTokens=0, turns=0, report="", startedAt=None)
    assert c.ask("thread_open", message=scn(say("another"))) == {"thread": "t2"}, "an id is not used twice"
    c.is_now("t2", status="done", report="another", turns=1)
    c.same()
    assert c.close() == 0, c.errors


def test_hub_rpc_follow(box):
    """The text of a thread comes as it is written only for whoever asks; what it finished always comes."""
    c = Client(box)
    words = " ".join(f"w{i}" for i in range(20))
    updates = lambda thread: [m for m in c.seen if m.get("thread") == thread and m["type"] == "thread_event" and m["event"]["type"] == "message_update"]
    c.ask("follow", threads=["t2"])
    for n in (1, 2):
        c.ask("thread_open", message=scn(say(words), delay=10))
        c.is_now(f"t{n}", status="done")
        assert c.said(f"t{n}") == [words]
    assert not updates("t1") and len(updates("t2")) > 1, (len(updates("t1")), len(updates("t2")))
    c.ask("prompt", message=scn(say(words), delay=10))
    c.until("the main session", lambda: words in c.said())
    assert len([m for m in c.seen if m["type"] == "message_update"]) > 1
    # Whoever is looked at keeps its process; the others leave after a second.
    sessions = lambda: len([p for p in descendants(c.pid)])
    until("t1 to leave", lambda: sessions() == 2, 10)
    time.sleep(1.5)
    assert sessions() == 2
    c.ask("follow", threads=[])
    until("t2 to leave", lambda: sessions() == 1, 10)
    c.ask("follow", all=True)
    c.ask("thread_open", message=scn(say(words), delay=10))
    c.is_now("t3", status="done")
    assert len(updates("t3")) > 1


def test_hub_rpc_trust(box):
    """A new folder: the client is asked before anything of it is read, and what it sent meanwhile waits."""
    box.write("AGENTS.md", "Say banana.")
    c = Client(box)
    asked = c.until("the question", lambda: [m for m in c.seen if m["type"] == "trust_request"])[0]
    assert asked["folder"] == box.work and asked["files"] == ["AGENTS.md"] and asked["answers"][:2] == ["Trust it", "Trust it this time only"], asked
    early = c.send("get_hub_state")
    assert "from 1 to" in c.ask("trust", answer=9, good=False)
    assert early not in c.answers and len(c.seen) == 2, c.seen
    c.ask("trust", answer=1)
    assert c.until("the early command", lambda: c.answers.get(early))["data"]["run"]["trust"] == "yes"
    c.ask("prompt", message=scn(say("ok")))
    c.until("its end", lambda: "ok" in c.said())
    assert "Say banana." in json.dumps(box.mock.body()) and c.close() == 0
    # It is saved, and not asked again.
    c = Client(box)
    c.is_now("main", status="done")
    c.ask("get_state")
    assert not [m for m in c.seen if m["type"] == "trust_request"] and c.close() == 0
    # Leaving without an answer saves none.
    os.remove(os.path.join(box.agent, "trust.json"))
    c = Client(box)
    c.until("the question", lambda: c.seen)
    assert c.close() == 0 and not os.path.exists(os.path.join(box.agent, "trust.json"))
    c = Client(box, "--no-approve")
    c.until("the run", lambda: c.run.get("trust") == "no")


def test_hub_rpc_questions(box):
    """A plugin asks about the call of a thread, and the client says yes or no."""
    allow(box, script(box, "gate", HOOK, GATE))
    c = Client(box)
    risky = lambda n: call("bash", command=f"echo risky >risky-{n}")
    c.ask("thread_open", message=scn(risky(1), risky(2), say("over")))
    for n, yes in ((1, True), (2, False)):
        q = c.until("the question", lambda: c.run.get("questions"))[0]
        assert q["thread"] == "t1" and "Really do it?" in q["text"], q
        c.is_now("t1", attention="needs_you")
        assert "true or false" in c.ask("answer", question=q["id"], good=False)
        c.ask("answer", question=q["id"], yes=yes)
        c.until("no question, or another", lambda: q not in c.run["questions"])
    c.is_now("t1", status="done", report="over")
    assert os.path.exists(box.work + "/risky-1") and not os.path.exists(box.work + "/risky-2")
    c.same()


def test_hub_rpc_slow_client(box):
    """A client that stops reading holds nobody up, and when it is back it has the whole state again."""
    box.env["PIB_OUTBOX"] = "200000"
    c = Client(box, "--max-threads", "8")
    c.until("its start", lambda: "main" in c.threads)
    c.ask("follow", all=True)
    c.reading.clear()
    done = lambda n: call("bash", command=f"head -c 30000 /dev/zero | tr '\\0' x; echo {n} >>{box.root}/done")
    c.send("prompt", message=scn({"parallel": [call("thread_spawn", name=f"j{n}", task=scn(*[done(f"{n}.{k}") for k in range(12)], say(f"report {n}"))) for n in range(8)]}, call("thread_wait"), say("ALL OVER")))
    path = box.root + "/done"
    until("everyone to work on", lambda: os.path.exists(path) and len(open(path).read().split()) == 96, 40)
    until("the main session to hear of it", lambda: any("report 7" in json.dumps(box.mock.body(-k)) for k in (1,)), 20)
    size = int(subprocess.run(["ps", "-o", "rss=", "-p", str(c.pid)], capture_output=True, text=True).stdout)
    assert size < 120_000, f"{size} kB"
    c.reading.set()
    c.until("the whole state", lambda: [m for m in c.seen if m["type"] == "events_lost"])
    for n in range(1, 9):
        c.is_now(f"t{n}", status="done", report=f"report {n - 1}")
    c.is_now("main", status="done", report="ALL OVER")
    c.same()
    assert c.close() == 0, c.errors


def test_hub_rpc_grind(box):
    """The numbers of a grind are in the state, and it stops like a thread."""
    project(box)
    c = Client(box)
    forever = f"until [ -e {box.root}/never ]; do sleep 0.1; done"
    c.ask("prompt", message=grind(box, "echo 60 > value.txt", forever))
    c.until("the second try", lambda: (c.run.get("grind") or {}).get("tries", [])[1:])
    g = c.run["grind"]
    assert (g["start"], g["best"], g["unit"], g["better"], g["over"]) == (100, 60, "ms", "lower", False), g
    first = g["tries"][0]
    assert first["kept"] and first["got"] == 60 and first["idea"] == "turn the dial" and not g["tries"][1]["judged"], g
    c.is_now(g["tries"][1]["thread"], role="try", status="running")
    c.same()
    c.ask("thread_stop", thread="grind")
    c.until("its end", lambda: c.run["grind"]["over"] and "you stopped it" in c.run["grind"]["ending"], 20)
    assert c.run["grind"]["branch"].startswith("pib/")
    c.same()


def test_hub_rpc_long_session(box):
    """The tree of a long session, too deep to be read by the hub, arrives; and a session that dies says so."""
    c = Client(box)
    c.ask("prompt", message=scn(*[call("bash", command="true") for _ in range(100)], say("END")))
    c.until("the end", lambda: "END" in c.said(), 60)
    for thread in ("main", "t1"):
        if thread == "t1":
            c.ask("thread_open", message=scn(say("with all that")))
            c.is_now("t1", status="done")
        branch, depth = c.ask("get_tree", thread=thread)["tree"], 0
        while branch:
            branch, depth = branch[0]["children"], depth + 1
        assert depth > 200, depth
    c.is_now("main", status="done")
    c.ask("fork", entryId=c.ask("get_fork_messages")["messages"][0]["entryId"])
    c.is_now("main", status="done")
    c.same()
    asked = c.send("bash", command="sleep 30")
    until("the command", lambda: len(descendants(c.pid)) >= 2)
    for pid in descendants(c.pid):
        if "--mode rpc" in subprocess.run(["ps", "-ww", "-o", "command=", "-p", str(pid)], capture_output=True, text=True).stdout:
            # Without the main session the hub ends, and it may have ended the thread before this gets to it.
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)
    assert c.until("an answer", lambda: c.answers.get(asked))["error"] == "The session ended before it answered"
    c.status = c.p.wait(10)
    assert c.status == 1, c.status


def works(c, command, name="w", **more):
    """A thread of the main session that runs `command`, and has ended."""
    c.ask("prompt", message=scn(call("thread_spawn", name=name, task=scn(call("bash", command=command), say("did it")), **more), call("thread_wait"), say("OVER " + name)))
    c.until(f"{name} over", lambda: "OVER " + name in c.said())
    # What a session says comes at once, and the state a little later.
    return c.until(f"{name} in the state", lambda: next((id for id, t in c.threads.items() if t.get("name") == name and t.get("status") == "done"), None))


def refused(c, kind, **fields):
    """The whole answer to what was not done."""
    id = c.send(kind, **fields)
    m = c.until(f"an answer to {kind}", lambda: c.answers.pop(id, None))
    assert m["command"] == kind and not m["success"] and m["error"], m
    return m


def test_hub_rpc_work(box):
    """What a thread changed: seen, put in the folder, once more when it goes on, and thrown away."""
    before = repo(box)
    c = Client(box)
    t = works(c, "echo 200 > value.txt && git commit -qam two && echo made > made.txt", worktree=True)
    d = c.ask("thread_diff", thread=t)
    files = [{"path": "made.txt", "change": "added", "from": None, "added": 1, "removed": 0, "binary": False, "submodule": False},
             {"path": "value.txt", "change": "changed", "from": None, "added": 1, "removed": 1, "binary": False, "submodule": False}]
    assert d["state"] == "diff" and d["files"] == files and "+made\n" in d["patch"] and not d["patchCut"], d
    assert (d["commits"], d["uncommitted"], d["atWork"], d["base"]) == (1, 1, False, git(box, "rev-parse", "HEAD")), d
    assert d["worktree"] == c.threads[t]["worktree"] and d["branch"] == d["headBranch"] == c.threads[t]["branch"], d
    assert d["ignored"] == {"count": 0, "first": []}, d
    plan = c.ask("thread_discard", thread=t)
    assert plan["state"] == "plan" and plan["files"] == files and plan["commits"] == 1 and "patch" not in plan, plan
    assert snapshot(box) == before and len(worktrees(box)) == 1
    # Two at once: each answer goes to whoever asked, and the second apply finds the first one there.
    one, two = c.send("thread_apply", thread=t, id="one"), c.send("thread_apply", thread=t, id="two")
    c.until("both", lambda: {one, two} <= set(c.answers))
    a, b = c.answers.pop(one)["data"], c.answers.pop(two)["data"]
    assert (a["state"], a["files"], a["sinceLast"], a["clashes"], a["committedOn"]) == ("applied", files, False, [], None), a
    assert a["text"].startswith("Applied 2 files to your folder") and b["state"] == "already", (a, b)
    assert (box.read("value.txt"), box.read("made.txt"), box.read("mine.txt")) == ("200\n", "made\n", "one\ntwo\n")
    # It goes on, and the next one brings what is new; not over what the user wrote in between.
    c.ask("prompt", thread=t, message=scn(call("bash", command="echo more >> made.txt"), say("went on")))
    c.is_now(t, status="done", report="went on")
    box.write("made.txt", "made\nby me\n")
    m = refused(c, "thread_apply", thread=t)
    assert m["data"]["state"] == "blocked" and m["data"]["clashes"] == ["made.txt"] and "text" not in m["data"] and m["thread"] == t, m
    assert box.read("made.txt") == "made\nby me\n"
    box.write("made.txt", "made\n")
    a = c.ask("thread_apply", thread=t)
    assert a["sinceLast"] and [f["path"] for f in a["files"]] == ["made.txt"] and box.read("made.txt") == "made\nmore\n", a
    gone = c.ask("thread_discard", thread=t, yes=True)
    assert gone["state"] == "removed" and worktrees(box) == [] and "pib/" not in git(box, "branch"), gone
    m = refused(c, "thread_diff", thread=t)
    assert m["data"] == {"state": "gone"}, m
    # None of this is an event for whoever reads the others.
    assert not [m for m in c.seen if m["type"] == "work" or m["type"] == "thread_event" and m["event"]["type"] == "work"]
    c.same()
    assert c.close() == 0, c.errors


def test_hub_rpc_work_refused(box):
    """What can't be done says why: no worktree, still at work, no such thread, and a folder that has moved on."""
    repo(box)
    c = Client(box)
    for kind in ("thread_diff", "thread_apply", "thread_discard"):
        assert "no worktree of its own" in c.ask(kind, good=False)
        assert "no thread" in c.ask(kind, good=False, thread="t9")
    here = works(c, "echo 300 > value.txt", name="here")
    d = c.ask("thread_diff", thread=here)
    assert d["state"] == "folder" and [os.path.basename(p) for p in d["paths"]] == ["value.txt"] and "+300" in d["patch"], d
    assert "works in your folder" in c.ask("thread_apply", good=False, thread=here)
    git(box, "checkout", "-q", "value.txt")
    quiet = works(c, "true", name="quiet", worktree=True)
    d = c.ask("thread_diff", thread=quiet)
    assert (d["state"], d["files"], d["patch"]) == ("nothing", [], ""), d
    assert c.ask("thread_apply", thread=quiet)["state"] == "nothing"
    big = works(c, "yes 'a line' | head -n 400000 > big.txt", name="big", worktree=True)
    d = c.ask("thread_diff", thread=big)
    assert d["patchCut"] and 1_999_900 < len(d["patch"]) <= 2_000_000 and d["patch"].endswith("+a line\n") and d["files"][0]["added"] == 400_000, d["files"]
    moved = works(c, "echo 200 > value.txt", name="moved", worktree=True)
    box.write("value.txt", "the user's\n")
    git(box, "commit", "-qm", "mine", "value.txt")
    m = refused(c, "thread_apply", thread=moved)
    assert m["data"]["state"] == "moved_on" and m["data"]["committedOn"] == c.threads[moved]["branch"], m
    assert git(box, "show", m["data"]["committedOn"] + ":value.txt") == "200" and box.read("value.txt") == "the user's\n"
    c.ask("prompt", message=scn(call("thread_spawn", name="busy", worktree=True, task=scn(call("bash", command="echo 1 > value.txt; sleep 60"), say("never"))), call("thread_wait"), say("never")))
    c.until("the file", lambda: any(t.get("name") == "busy" and t.get("activity") for t in c.threads.values()))
    busy = next(id for id, t in c.threads.items() if t["name"] == "busy")
    c.until("its change", lambda: [f["path"] for f in c.ask("thread_diff", thread=busy)["files"]] == ["value.txt"])
    assert c.ask("thread_diff", thread=busy)["atWork"]
    for kind in ("thread_apply", "thread_discard"):
        assert "still at work" in c.ask(kind, good=False, thread=busy, yes=True)
    c.ask("thread_stop", thread=busy)
    assert c.close() == 0, c.errors


def test_hub_rpc_work_to_the_end(box):
    """Closing pib while it writes in the folder does not leave half of it, and what was asked is answered."""
    repo(box)
    slow, writing = os.path.join(box.root, "slow"), os.path.join(box.root, "writing")
    box.write("git", f'''#!/bin/sh
case " $* " in
*" --check "* | *" --reverse "*) ;;
*" apply "*) : > "{writing}"; sleep 2;;
esac
exec "{shutil.which("git")}" "$@"
''', slow)
    os.chmod(os.path.join(slow, "git"), 0o755)
    box.env["PATH"] = slow + os.pathsep + box.env["PATH"]
    for how in ("input", "signal"):
        c = Client(box)
        t = works(c, f"echo {how} > {how}.txt", worktree=True)
        id = c.send("thread_apply", thread=t)
        until("git to write", lambda: os.path.exists(writing))
        os.remove(writing)
        if how == "signal":
            c.p.terminate()
            c.status = c.p.wait(15)
            assert c.status == 130, c.status
        else:
            assert c.close(20) == 0, c.errors
            assert c.answers[id]["data"]["state"] == "applied", c.answers
        assert box.read(how + ".txt") == how + "\n"


def test_hub_rpc_docs(box):
    """The client of docs/rpc.md works as it is written."""
    with open(os.path.join(ROOT, "docs", "rpc.md")) as f:
        code = f.read().split("```python\n")[1].split("```")[0]
    os.symlink(PIB, box.root + "/pib")
    jobs = [call("thread_spawn", name=name, task=scn(call("bash", command="sleep 0.3"), say("fine"))) for name in ("one", "two")]
    p = subprocess.run([sys.executable, "-c", code, scn({"parallel": jobs}, call("thread_wait"), say("ALL OVER"))], cwd=box.work,
                       env={**box.env, "PATH": box.root + ":" + box.env["PATH"]}, capture_output=True, text=True, timeout=30)
    lines = p.stdout.splitlines()
    assert p.returncode == 0 and lines[-1] == "ALL OVER" and {"one running bash sleep 0.3", "two done "} <= set(lines), p


def test_hub_rpc_ends(box):
    """It ends with its input, its output or a signal, and leaves nobody behind; without --threads it is as it was."""
    lines = "".join(json.dumps({"id": str(n), "type": kind}) + "\n" for n, kind in enumerate(("get_state", "get_hub_state", "get_messages")))
    out = [json.loads(line) for line in box.pib("--mode", "rpc", "--threads", stdin=lines).stdout.splitlines()]
    assert {m["id"] for m in out if m["type"] == "response" and m["success"]} == {"0", "1", "2"}, out
    plain = [json.loads(line) for line in box.pib("--mode", "rpc", stdin=lines).stdout.splitlines()]
    assert [(m["type"], m["id"], m["success"]) for m in plain] == [("response", "0", True), ("response", "1", False), ("response", "2", True)], plain
    marker = f"sleep 61.{box.mock.port}"
    for how in ("output", "signal"):
        c = Client(box, reads=how == "signal")
        c.send("prompt", message=scn(call("thread_spawn", name="s", task=scn(call("bash", command=marker), say("never"))), call("thread_wait"), say("never")))
        until("the command", lambda: pids("^" + marker.replace(".", r"\.") + "$"))
        tree = descendants(c.pid)
        if how == "output":
            c.p.stdout.close()
            c.send("get_hub_state")  # it is when there is something to say that it finds nobody
        else:
            c.p.terminate()
        c.status = c.p.wait(15)
        assert c.status == (0 if how == "output" else 130), c.status
        until("everything to end", lambda: not [p for p in tree if alive(p)], 5)
    p = subprocess.run([PIB, "--mode", "rpc", "--threads", "--engine", "pi"], cwd=box.work, env=box.env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    assert p.returncode == 1 and "does not work with --engine pi" in p.stderr, p
