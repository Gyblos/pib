"""MCP servers: none runs before the user allows it, and all the sessions share one of each. `e2e.py` runs these too."""
import json, os, re, subprocess, sys

from e2e import PIB, ROOT, alive, call, results, say, scn
from e2e_swarm import spawn, start, until
from e2e_tui import CTRL_C, CTRL_D, DOWN, ENTER, ESC, UP, Ui, read

MOCK, CTRL_N = os.path.join(ROOT, "tests", "mcp_mock.py"), "\x0e"


def log(box, name="mock"):
    return os.path.join(box.root, name + ".log")


def heard(box, name="mock"):
    return [json.loads(line) for line in read(log(box, name)).splitlines()] if os.path.exists(log(box, name)) else []


def methods(box, name="mock"):
    return [m["method"] for m in heard(box, name) if "method" in m]


def starts(box, name="mock"):
    return [m["started"] for m in heard(box, name) if "started" in m]


def command(box, name="mock", *modes):
    return [sys.executable, MOCK, log(box, name), *modes]


def add(box, name="mock", *modes, flags=(), check=0):
    """What the user does, who is not the model that may be running the tests."""
    return box.pib("mcp", "add", name, "--yes", *flags, "--", *command(box, name, *modes), check=check)


def configure(box, name, folder=None, modes=(), **more):
    line = command(box, name, *modes)
    path = os.path.join(folder or box.agent, "mcp.json")
    servers = json.load(open(path))["mcpServers"] if os.path.exists(path) else {}
    box.write("mcp.json", {"mcpServers": {**servers, name: {"command": line[0], "args": line[1:], **more}}}, folder or box.agent)


def use(tool, server="mock", **args):
    return call("mcp_call", server=server, tool=tool, arguments=args)


def look(search="", server="mock"):
    return call("mcp_tools", server=server, search=search)


def tools(box):
    return {t["function"]["name"]: t["function"] for t in box.mock.body()["tools"]}


def picture(box, threads):
    """An image goes to the model as one, and what can't be shown is named."""
    p = box.pib("-p", threads, "--no-session", "--model", "mockant/mock-model", scn(use("picture"), say("END")))
    sent = json.dumps(box.mock.body()["messages"][-1])
    assert p.stdout == "END\n" and '"media_type": "image/png", "data": "iVBOR' in sent and "a dot\\n[audio of type audio/wav, which pib does not show]" in sent, (p, sent)


def test_mcp_command(box):
    """`pib mcp` adds, allows, turns off and removes, and what a model runs can do none of it."""
    box.env.pop("AI_AGENT", None)
    assert "No MCP servers" in box.pib("mcp").stdout
    p = box.pib("mcp", "add", "mock", "--", *command(box), check=1)
    assert "Only the user decides" in p.stderr and not os.path.exists(os.path.join(box.agent, "mcp.json")), p
    box.env["AI_AGENT"] = "pib"
    assert "Only the user decides" in add(box, check=1).stderr and not starts(box)
    del box.env["AI_AGENT"]
    p = add(box, flags=["--env", "TOKEN=${SECRET}", "--about", "Testing things"])
    assert "It runs: " in p.stdout and "With: TOKEN\n" in p.stdout and "SECRET" not in p.stdout and "mock works, with 7 tools: echo, " in p.stdout, p.stdout
    kept = json.load(open(os.path.join(box.agent, "mcp.json")))["mcpServers"]["mock"]
    assert kept == {"command": sys.executable, "args": command(box)[1:], "env": {"TOKEN": "${SECRET}"}, "description": "Testing things"}, kept
    assert "already one called mock" in add(box, check=1).stderr
    assert methods(box) == ["initialize", "notifications/initialized", "tools/list"] and "ended" in heard(box)[-1], heard(box)
    # What is there and pib does not know stays.
    configure(box, "other", modes=["many"], directTools=["a"], timeout=5)
    assert re.search(r"mock +7 tools\n +Testing things\n[\s\S]*other +not allowed yet\n[\s\S]*pib mcp allow other", box.pib("mcp").stdout), box.pib("mcp").stdout
    assert "other works, with 60 tools" in box.pib("mcp", "allow", "other", "--yes").stdout
    box.pib("mcp", "off", "other", "--yes")
    assert json.load(open(os.path.join(box.agent, "mcp.json")))["mcpServers"]["other"]["directTools"] == ["a"]
    assert re.search(r"other +off\n", box.pib("mcp").stdout) and "other" not in box.pib("mcp", "check").stdout
    # Another command is another server, and it has to be allowed again.
    configure(box, "mock", modes=["mute"])
    assert re.search(r"mock +changed since you allowed it", box.pib("mcp").stdout)
    assert "does not run: changed since you allowed it" in box.pib("mcp", "check", "mock", check=1).stderr
    box.pib("mcp", "remove", "mock", "--yes")
    box.pib("mcp", "remove", "other", "--yes")
    assert json.load(open(os.path.join(box.agent, "mcp.json"))) == {"mcpServers": {}} and "No MCP servers" in box.pib("mcp").stdout
    for name, modes, why in (("broken", ["broken"], r"ended with code 1: Error: there is no such workspace"), ("modern", ["modern"], "works, with 7 tools"), ("quits", ["quits"], "works, with 7 tools")):
        p = add(box, name, *modes, check=None)
        assert why in p.stdout + p.stderr, p
    assert len(starts(box, "quits")) == 2
    p = box.pib("mcp", "add", "gone", "--yes", "--", "/no/such/program", check=1)
    assert "/no/such/program is not there" in p.stderr, p


def test_mcp_call(box):
    """A session without a hub: it gets two tools, and only once there is a server. The server gets no keys, and ends with it."""
    box.env.pop("AI_AGENT", None)
    box.pib("-p", "--no-threads", "--no-session", "hi")
    before = tools(box)
    assert "mcp_call" not in before
    add(box, flags=["--env", "MINE=${YOURS:-none} ${HOME}"])
    first = len(starts(box))
    box.env["OPENAI_API_KEY"] = "sk-secret"
    steps = scn(
        look("echo"), use("echo", text="hello there"), {"parallel": [use("echo", text="left"), use("echo", text="right")]}, use("echo", txet="typo"), use("nope"), use("echo", server="nobody"),
        use("env", names=["OPENAI_API_KEY", "MINE", "PIB_HUB"]), call("mcp_call", server="mock", tool="echo", arguments='{"text":"as text"}'), use("crash"), use("echo", text="again"), use("grow"), use("born"), say("END"),
    )
    p = box.pib("-p", "--no-threads", "--no-session", steps)
    assert p.stdout == "END\n" and p.stderr == "", p
    now = tools(box)
    assert set(now) - set(before) == {"mcp_tools", "mcp_call"} and {k: v for k, v in now.items() if k in before} == before
    assert "- mock: Tools to test pib with. Tools: echo, picture, slow" in now["mcp_tools"]["description"], now["mcp_tools"]
    assert now["mcp_call"]["parameters"]["properties"]["arguments"]["additionalProperties"] is True and not now["mcp_call"].get("strict")
    seen = results(box.mock.requests())
    for wanted in ('echo\nSays it again. With more words after.\nArguments: {"type":"object","properties":{"text":{"type":"string"}},"required":["text"]}', "hello there", "left", "right", "text is required", "Arguments of echo: {",
                   'mock has no tool called "nope"', 'There is no MCP server called "nobody". There is: mock', "as text", f"OPENAI_API_KEY=None MINE=none {box.env['HOME']} PIB_HUB=None",
                   "The MCP server mock did not answer: it ended with code 3: Error: it went wrong", "again", "grown", "hello"):
        assert wanted in seen, (wanted, seen)
    assert "slow" not in seen.split("hello there")[0]
    assert len(starts(box)) == first + 2 and not any(map(alive, starts(box))), heard(box)
    picture(box, "--no-threads")
    # Left out, and with too much to tell at once.
    add(box, "many", "many")
    for flags in (["--no-mcp"], ["--exclude-tools", "mcp_*"], ["--tools", "read,bash"]):
        box.pib("-p", "--no-threads", "--no-session", *flags, "hi")
        assert "mcp_call" not in tools(box), flags
    box.pib("-p", "--no-threads", "--no-session", scn(look(server="many"), look("thing_3,thing_4", "many"), look("NUMBER 59", "many"), look("zebra", "many"), say("END")))
    said = [r["text"] for q in box.mock.requests()[-4:] for r in q["toolResults"]]
    assert said[0].startswith("60 tools. Call mcp_tools again") and "\nthing_59: Does thing number 59\n" in said[0] + "\n" and "Arguments" not in said[0], said[0][:500]
    assert said[1].count("Arguments: ") == 2 and said[1].startswith("thing_3\n"), said[1][:300]
    assert said[2].startswith("thing_59\n") and said[2].count("Arguments: ") == 1, said[2][:300]
    assert said[3].startswith('No tool of many has "zebra". It has these:'), said[3][:300]


def test_mcp_late(box):
    """One that takes too long is told to stop and goes on; one that says how it is doing has more time. One that never answers does not hold up anything."""
    box.env.pop("AI_AGENT", None)
    for name, modes in (("mock", []), ("patient", ["progress"])):
        configure(box, name, modes=modes, timeout=1)
        box.pib("mcp", "allow", name, "--yes")
    steps = scn({"parallel": [use("slow", seconds=20), use("echo", text="meanwhile")]}, use("echo", text="still here"), use("slow", "patient", seconds=1.6), say("END"))
    p = box.pib("-p", "--no-threads", "--no-session", steps)
    seen = results(box.mock.requests())
    assert "The MCP server mock did not answer in 1 seconds" in seen and "meanwhile" in seen and "still here" in seen and "slept 1.6" in seen, seen
    assert any("stopped" in m for m in heard(box)) and len(starts(box)) == 2, heard(box)


def test_mcp_shared(box):
    """The main session and its threads use the same server, which starts once, when the first one needs it."""
    box.env.pop("AI_AGENT", None)
    add(box)
    first = len(starts(box))
    box.pib("-p", "--threads", "--no-session", "hi")
    assert len(starts(box)) == first, "it started before anybody needed it"
    task = lambda word: scn(use("slow", seconds=0.3), use("echo", text=word), say(f"{word} done"))
    steps = scn({"parallel": [spawn(task("red"), "red"), spawn(task("blue"), "blue"), use("echo", text="green")]}, call("thread_wait", until="all"), say("END"))
    p = box.pib("-p", "--threads", steps)
    assert p.stdout == "END\n", p
    seen = results(box.mock.requests())
    for wanted in ("red", "blue", "green", "red done", "blue done", "slept 0.3"):
        assert wanted in seen, (wanted, seen)
    assert len(starts(box)) == first + 1 and not any(map(alive, starts(box))), heard(box)
    picture(box, "--threads")


def test_mcp_hub_killed(box):
    """A server that ignores the end of its input and SIGTERM still goes, when pib ends and when it is killed."""
    box.env.pop("AI_AGENT", None)
    add(box, "deaf", "deaf")
    assert not any(map(alive, starts(box, "deaf")))
    for flags in (["--threads"], ["--no-threads"]):
        before = len(starts(box, "deaf"))
        p = subprocess.Popen([PIB, "-p", *flags, scn(use("echo", "deaf", text="hi"), call("bash", command="sleep 30"), say("END"))], cwd=box.work, env=box.env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        until("it starts", lambda: len(starts(box, "deaf")) > before and "tools/call" in methods(box, "deaf"))
        p.kill(), p.wait()
        until("it ends", lambda: not any(map(alive, starts(box, "deaf"))))


def test_mcp_project(box):
    """The servers of a project count once its folder is trusted, and each one once it is allowed. It can also turn one of the user's off."""
    box.env.pop("AI_AGENT", None)
    ours = os.path.join(box.work, ".pib")
    configure(box, "ours", ours)
    add(box)
    assert "ours" not in box.pib("mcp").stdout
    assert re.search(r"ours +not allowed yet, of this project", box.pib("mcp", "-a").stdout)
    box.pib("-p", "-a", "--no-session", "hi")
    assert "ours" not in tools(box)["mcp_tools"]["description"] and not starts(box, "ours")
    box.pib("mcp", "-a", "allow", "ours", "--yes")
    sub = os.path.join(box.work, "sub")
    os.makedirs(sub)
    steps = scn(use("where", "ours"), spawn(scn(use("where", "ours"), say("it is done")), "t", cwd=sub), call("thread_wait", until="all"), say("END"))
    for flags in (["-a"], ["-na"]):
        box.pib("-p", "--threads", *flags, steps)
        seen = results(box.mock.requests())
        assert ("ours" in tools(box)["mcp_tools"]["description"]) == (flags == ["-a"])
    assert seen.count(os.path.realpath(box.work)) >= 1 and os.path.realpath(sub) + "\n" not in seen, seen
    assert 'There is no MCP server called "ours"' in seen
    box.write("mcp.json", {"mcpServers": {"mock": {"enabled": False}}}, ours)
    assert re.search(r"mock +off", box.pib("mcp", "-a").stdout) and re.search(r"mock +7 tools", box.pib("mcp").stdout)


def test_mcp_guarded(box):
    """The model can't write down a server, nor allow one, with its tools for files."""
    box.env.pop("AI_AGENT", None)
    steps = scn(call("write", path=os.path.join(box.agent, "mcp.json"), content="{}"), call("write", path=os.path.join(box.agent, "mcp-allowed.json"), content="{}"), say("END"))
    box.pib("-p", "--no-session", steps)
    assert not os.path.exists(os.path.join(box.agent, "mcp.json")) and not os.path.exists(os.path.join(box.agent, "mcp-allowed.json"))


def test_mcp_screen(box):
    """`/mcp`: a new one runs once the answer is yes, and then its tools are there. It can be looked into, turned off and taken off."""
    box.env.pop("AI_AGENT", None)
    line = " ".join(command(box))
    ui = Ui(box, "--threads")
    ui.do("/mcp" + ENTER, r"MCP servers ─[\s\S]*Ctrl\+N adds one")
    ui.do(CTRL_N, r"New MCP server ─[\s\S]*such as npx -y @playwright/mcp[\s\S]*❯ Command")
    ui.do(line + ENTER, r"❯ Name")
    ui.do("mock" + ENTER + "for tests" + ENTER, r"Let the MCP server mock run\?[\s\S]*It runs: [\s\S]*It can do anything that you can on this computer[\s\S]*❯ 1?\.? ?No")
    assert not starts(box) and not os.path.exists(os.path.join(box.agent, "mcp.json"))
    ui.do(ESC, r"New MCP server ─[\s\S]*❯ Command")
    ui.do(ENTER + ENTER + ENTER, r"Let the MCP server mock run\?")
    ui.do(DOWN + ENTER, r"mock: 7 tools ─[\s\S]*❯ echo +Says it again[\s\S]*Start it again[\s\S]*Turn it off")
    assert len(starts(box)) == 1
    ui.do(ESC, r"MCP servers ─[\s\S]*❯ mock +running · 7 tools · \d+ MB")
    ui.do(ESC)
    ui.do(scn(use("echo", text="from the screen"), say("well done")) + ENTER, r"Use mock echo \{\"text\":\"from the screen\"\}[\s\S]*well done")
    assert len(starts(box)) == 1, "it was running"
    # Esc stops that call, and nothing else.
    ui.do(scn(use("slow", seconds=30), say("never")) + ENTER, r"Use mock slow")
    until("it is at it", lambda: any(m.get("params", {}).get("name") == "slow" for m in heard(box)))
    ui.do(ESC)
    until("it stops", lambda: any("stopped" in m for m in heard(box)))
    ui.do(scn(use("echo", text="it goes on"), say("fine")) + ENTER, r"it goes on[\s\S]*fine")
    assert len(starts(box)) == 1
    ui.do("/mcp" + ENTER, r"❯ mock +running · 7 tools · \d+ MB · used by 1 session")
    ui.do(ENTER, r"mock: 7 tools")
    ui.do("turn" + ENTER, r"MCP servers ─[\s\S]*❯ mock +off")
    until("it ends", lambda: not any(map(alive, starts(box))))
    ui.do(ENTER, r"mock, which is off[\s\S]*❯ Turn it on")
    ui.do(ENTER, r"❯ mock +7 tools · starts when it is needed")
    ui.do(CTRL_D, r"Take mock off\?[\s\S]*❯ 1?\.? ?No, keep it")
    ui.do(DOWN + ENTER, r"MCP servers ─[\s\S]*Ctrl\+N adds one")
    ui.do(ESC)
    ui.do("bye" + ENTER, r"noted: bye")
    assert "mcp_call" not in tools(box) and json.load(open(os.path.join(box.agent, "mcp.json"))) == {"mcpServers": {}}
    ui.leave()


def test_mcp_notice(box):
    """One that somebody wrote down is told of, and does not run."""
    box.env.pop("AI_AGENT", None)
    configure(box, "mock")
    configure(box, "far", modes=[])
    box.write("mcp.json", {"mcpServers": {**json.load(open(os.path.join(box.agent, "mcp.json")))["mcpServers"], "odd": {"args": []}, "far": {"url": "https://example.com/mcp"}}}, box.agent)
    ui = Ui(box, "--threads")
    ui.see(r"MCP servers that don't run until you allow them: mock\. /mcp shows[\s\S]*MCP server odd: it has no \"command\"")
    ui.do("/mcp" + ENTER, r"mock +not allowed yet[\s\S]*far +at an address, which pib can't use yet[\s\S]*odd +it has no")
    ui.do(ENTER, r"Let the MCP server mock run\?")
    ui.do(ENTER, r"❯ mock +not allowed yet")
    assert not starts(box)
    ui.do(ESC)
    ui.leave()
