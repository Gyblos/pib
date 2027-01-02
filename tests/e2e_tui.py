"""The interface: its lists, commands and keys, in a terminal of its own. `e2e.py` runs these too."""
import base64, fcntl, glob, json, os, re, shutil, stat, struct, subprocess, termios, time, zlib

from e2e import call, say, scn, settings, thinking_models

# What the terminal sends for each of pi's actions, with pi's keys.
KEY = {
    "app.clipboard.pasteImage": "\x16",
    "app.editor.external": "\x07",
    "app.message.copy": "\x18",
    "app.message.dequeue": "\x1b[1;3A",
    "app.model.cycleBackward": "\x1b[112;6u",
    "app.model.cycleForward": "\x10",
    "app.model.select": "\x0c",
    "app.models.clearAll": "\x18",
    "app.models.enableAll": "\x01",
    "app.models.reorderDown": "\x1b[1;3B",
    "app.models.reorderUp": "\x1b[1;3A",
    "app.models.save": "\x13",
    "app.models.toggleProvider": "\x10",
    "app.session.delete": "\x04",
    "app.session.deleteNoninvasive": "\x1b[127;5u",
    "app.session.rename": "\x12",
    "app.session.toggleNamedFilter": "\x0e",
    "app.session.togglePath": "\x10",
    "app.session.toggleSort": "\x13",
    "app.suspend": "\x1a",
    "app.thinking.cycle": "\x1b[Z",
    "app.thinking.save": "\x13",
    "app.thinking.toggle": "\x14",
    "app.tools.expand": "\x0f",
    "app.tree.editLabel": "\x1b[76;2u",
    "app.tree.filter.all": "\x01",
    "app.tree.filter.cycleBackward": "\x1b[111;6u",
    "app.tree.filter.cycleForward": "\x0f",
    "app.tree.filter.default": "\x04",
    "app.tree.filter.labeledOnly": "\x0c",
    "app.tree.filter.noTools": "\x14",
    "app.tree.filter.userOnly": "\x15",
    "app.tree.foldOrUp": "\x1b[1;3D",
    "app.tree.toggleLabelTimestamp": "\x1b[84;2u",
    "app.tree.unfoldOrDown": "\x1b[1;3C",
    "tui.select.pageDown": "\x1b[6~",
    "tui.select.pageUp": "\x1b[5~",
}
KEY |= {"app.interrupt": "\x1b", "app.clear": "\x03", "app.exit": "\x04", "tui.input.tab": "\t"}
KEY |= {"tui.select.confirm": "\r", "tui.select.cancel": "\x1b", "tui.select.up": "\x1b[A", "tui.select.down": "\x1b[B"}
ESC, CTRL_C, CTRL_D = KEY["app.interrupt"], KEY["app.clear"], KEY["app.exit"]
ENTER, UP, DOWN, TAB = KEY["tui.select.confirm"], KEY["tui.select.up"], KEY["tui.select.down"], KEY["tui.input.tab"]

# Stand-ins for the programs that reach the user's desk: no test touches the real ones.
FAKES = {
    "uname": "echo ${FAKE_SYSTEM:-Darwin}",
    "pbcopy": 'cat >"$DESK/copied"',
    "xclip": 'case "$*" in *TARGETS*) echo UTF8_STRING;; *-o*) cat "$DESK/text";; *) cat >"$DESK/copied-x";; esac',
    "osascript": 'cat "$DESK/board" 2>/dev/null',
    "pbpaste": 'cat "$DESK/text"',
    "trash": 'mv "$1" "$DESK/bin/"',
    "gh": 'echo "$*" >>"$DESK/gh"; [ "$1" = auth ] && exit ${GH_SIGNED_OUT:-0}; cp "$4" "$DESK/shared.html"; echo https://gist.github.com/someone/abc123',
}


def desk(box):
    folder = os.path.join(box.root, "desk")
    os.makedirs(os.path.join(folder, "bin"), exist_ok=True)
    for name, script in FAKES.items():
        path = box.write(name, f"#!/bin/sh\n{script}\n", os.path.join(box.root, "fakes"))
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
    box.env.update(DESK=folder, PATH=os.path.join(box.root, "fakes") + ":" + box.env["PATH"])
    for name in ("SSH_CONNECTION", "SSH_CLIENT", "SSH_TTY", "WAYLAND_DISPLAY", "TERMUX_VERSION", "VISUAL", "EDITOR"):
        box.env.pop(name, None)
    return folder


def read(*path):
    with open(os.path.join(*path)) as f:
        return f.read()


class Ui:
    """pib in a terminal, and what to expect on it."""

    def __init__(self, box, *args, **size):
        self.t = box.term("--no-threads", *args, **size)
        # The list of `--resume` takes the place of the line that names the model.
        self.see(r"/help" if "--resume" in args else r"mock\w*/\S+ ")

    def see(self, pattern, timeout=8, last=None):
        assert self.t.wait_for(pattern, timeout, last), f"no {pattern!r} in:\n{self.t.screen.text(35)}"

    def do(self, keys, pattern=None, last=None):
        # Escape alone needs a moment, or it is the start of another key.
        self.t.send(keys, 0.15)
        if pattern:
            self.see(pattern, last=last)

    def ask(self, text):
        """Sends a message and waits for the reply that repeats it."""
        self.do(text + ENTER, rf"noted:\s*{re.escape(text)}")

    def leave(self):
        self.do(CTRL_C)
        self.do(CTRL_D)
        assert self.t.close() == 0, self.t.status


def entries(box, kind):
    return [e for e in box.sessions() if e["type"] == kind]


def last_messages(box):
    """The texts that the last request carried, without the system prompt."""
    def text(m):
        c = m["content"]
        return c if isinstance(c, str) else "".join(p.get("text", "") for p in c or [])
    return [text(m) for m in box.mock.body()["messages"] if m["role"] != "system"]


def test_tui_tree(box):
    ui = Ui(box)
    ui.ask("plant beans")
    ui.ask("plant corn")
    # Back to before the second message, which returns to the box.
    ui.do("/tree\r", r"Session tree[\s\S]*user: plant beans[\s\S]*user: plant corn")
    ui.do(UP, r"❯ .*user: plant corn")
    ui.do(ENTER, r"Summarize the branch[\s\S]*❯ No summary")
    ui.do(ESC, r"Session tree")
    ui.do(ENTER, r"No summary")
    ui.do(ENTER, r"Went on from the selected point[\s\S]*▌ plant corn")
    assert not entries(box, "branch_summary")
    ui.do(CTRL_C)
    ui.ask("plant peas")
    assert last_messages(box)[0::2] == ["plant beans", "plant peas"], last_messages(box)
    # The other branch, with a summary of this one, by pressing Escape twice.
    ui.do(ESC)
    ui.do(ESC, r"Session tree")
    ui.do("corn", r"\(2/2\)")
    ui.do(UP + ENTER, r"No summary")
    ui.do(DOWN + ENTER, r"Went on from the selected point")
    summary = entries(box, "branch_summary")
    assert len(summary) == 1, summary
    asked = last_messages(box)[-1]
    assert "plant peas" in asked and "plant beans" not in asked, asked
    # What to summarize can be told, and the text in the box is not lost.
    ui.do(CTRL_C)
    ui.ask("water it")
    ui.do("half a thought")
    ui.do(CTRL_C + "/tree\r", r"Session tree")
    ui.do("beans", r"\(2/2\)")
    ui.do(UP + ENTER, r"No summary")
    ui.do(UP + ENTER, r"What should the summary keep")
    ui.do("only the water" + ENTER, r"Went on from")
    assert "only the water" in last_messages(box)[-1]
    assert len(entries(box, "branch_summary")) == 2
    ui.leave()


def test_tui_tree_view(box):
    folder = desk(box)
    ui = Ui(box)
    ui.do(scn(call("bash", command="echo from-a-tool"), say("one is done")) + ENTER, r"one is done\s*\n")
    ui.ask("second")
    ui.do("/tree\r", r"Session tree")
    ui.do(KEY["app.tree.filter.noTools"], r"\[no-tools\]")
    ui.do(KEY["app.tree.filter.userOnly"], r"\[user-only\]")
    ui.do(UP + KEY["app.tree.editLabel"], r"The label of this entry")
    ui.do("start here" + ENTER, r"\[start here\]")
    ui.do(KEY["app.tree.toggleLabelTimestamp"], r"\[start here\] \d{4}-\d\d-\d\d \d\d:\d\d")
    ui.do(KEY["app.tree.filter.labeledOnly"], r"\[labeled-only\][\s\S]*\(1/1\)")
    ui.do(KEY["app.tree.filter.all"], r"\[all\][\s\S]*label")
    ui.do(KEY["app.tree.filter.cycleForward"], r"Session tree ─")
    ui.do(KEY["app.tree.filter.cycleBackward"], r"\[all\]")
    ui.do(KEY["app.tree.filter.default"], r"Session tree ─")
    ui.do("second", r"\(2/2\)")
    ui.do(KEY["app.message.copy"], r"Copied the text")
    assert "second" in read(folder, "copied")
    ui.do(ESC, r"\[start here\]")
    # The branch folds at its start and unfolds again.
    ui.do(KEY["app.tree.foldOrUp"])
    ui.do(KEY["app.tree.foldOrUp"], r"\(1/1\)")
    ui.do(KEY["app.tree.unfoldOrDown"], r"\(1/\d\d?\)")
    ui.do(ESC)
    assert [e["label"] for e in entries(box, "label")] == ["start here"]
    ui.leave()


def test_tui_tree_without_asking(box):
    settings(box, branchSummary={"skipPrompt": True})
    ui = Ui(box)
    ui.ask("one")
    ui.ask("two")
    ui.do("/tree\r", r"Session tree")
    ui.do(UP + ENTER, r"Went on from the selected point")
    assert not entries(box, "branch_summary") and "Summarize" not in ui.t.screen.text()
    ui.leave()


def test_tui_fork(box):
    ui = Ui(box)
    ui.do("/fork\r", r"No messages to fork from")
    ui.ask("first")
    ui.ask("second")
    ui.do("/fork\r", r"  first[\s\S]*❯ second")
    ui.do(ENTER, r"Branched into a new session[\s\S]*▌ second")
    ui.do(CTRL_C)
    ui.ask("third")
    assert last_messages(box)[0::2] == ["first", "third"]
    settings(box, doubleEscapeAction="fork")
    ui.do("/reload\r", r"Read the settings")
    ui.do(ESC)
    ui.do(ESC, r"A new session from before")
    ui.do(ESC)
    ui.leave()


def saved(box, name, cwd, *texts, title=None, parent=None):
    """A session file as pi leaves it."""
    folder = os.path.join(box.agent, "sessions", "--" + cwd.strip("/").replace("/", "-") + "--")
    head = {"type": "session", "version": 3, "id": name, "timestamp": "2026-01-01T00:00:00.000Z", "cwd": cwd}
    lines = [{**head, **({"parentSession": parent} if parent else {})}]
    for n, text in enumerate(texts):
        role = "assistant" if n % 2 else "user"
        lines.append({"type": "message", "id": f"m{n}", "parentId": f"m{n - 1}" if n else None, "timestamp": head["timestamp"],
                      "message": {"role": role, "content": [{"type": "text", "text": text}], "timestamp": 1}})
    if title:
        lines.append({"type": "session_info", "id": "name", "parentId": lines[-1]["id"], "timestamp": head["timestamp"], "name": title})
    return box.write(f"2026-01-01T00-00-00-000Z_{name}.jsonl", "".join(json.dumps(x) + "\n" for x in lines), folder)


def test_long_session(box):
    """The tree of a long session is as deep as its messages, and its answers arrive in many parts."""
    path = saved(box, "long", box.work, *[f"message {i} " + "word " * 60 for i in range(3000)])
    lines = box.pib("--mode", "rpc", "--session", path, stdin='{"type":"get_tree"}\n').stdout.splitlines()
    assert lines[0].count('"children":[') >= 3000 and re.search(r'\],"leafId":"\w+"\}\}$', lines[0]), lines[0][-200:]
    ui = Ui(box, "--session", path)
    start = time.time()
    ui.do("/tree\r", r"Session tree[\s\S]*\(3000/3000\)")
    assert time.time() - start < 3, "the tree took too long"
    ui.do(ESC)
    ui.leave()


def test_time_of_day(box):
    """The time of a message is that of the user, whose zone pib knows without starting a program."""
    desk(box)
    asked = os.path.join(box.root, "asked")
    path = box.write("date", f"#!/bin/sh\necho x >>'{asked}'\n", os.path.join(box.root, "fakes"))
    os.chmod(path, 0o755)
    at = int(time.time())
    for zone, minutes in (("AAA-5:30", 330), ("BBB3", -180), ("UTC0", 0)):
        here = time.gmtime(at + minutes * 60)
        box.env["TZ"] = zone
        name = "zone" + zone[:3]
        file = saved(box, name, box.work, "hello", "hi")
        with open(file) as f:
            text = f.read().replace('"timestamp": 1}', f'"timestamp": {at * 1000}}}')
        with open(file, "w") as f:
            f.write(text)
        ui = Ui(box, "--session", file)
        ui.do("", rf"❯ hello +{here.tm_hour:02}:{here.tm_min:02}")
        ui.leave()
    assert not os.path.exists(asked), "it started `date`"


def test_tui_resume(box):
    folder = desk(box)
    other = os.path.join(box.root, "other")
    os.makedirs(other)
    beans = saved(box, "beans", box.work, "plant beans", "They need a warm soil.")
    os.utime(beans, (1_700_000_000, 1_700_000_000))
    corn = saved(box, "corn", box.work, "plant corn", "Rows of four.", title="Maize", parent=beans)
    os.utime(corn, (1_700_000_100, 1_700_000_100))
    saved(box, "away", other, "far away", "Quite far.")
    ui = Ui(box, "--resume")
    ui.see(r"Sessions of this folder, by origin[\s\S]*plant beans[\s\S]*╰─ Maize")
    assert "far away" not in ui.t.screen.text()
    ui.do(KEY["app.session.toggleSort"], r"the last used first[\s\S]*Maize[\s\S]*plant beans")
    ui.do(KEY["app.session.toggleSort"], r"the closest first")
    ui.do(KEY["app.session.toggleNamedFilter"], r"only with a name[\s\S]*\(1/1\)")
    ui.do(KEY["app.session.toggleNamedFilter"], r"\(1/2\)")
    ui.do(KEY["app.session.togglePath"], r"jsonl")
    ui.do(KEY["app.session.togglePath"])
    ui.do('"warm soil"', r"plant beans[\s\S]*\(1/1\)")
    ui.do("\x15re:x", r"Regular expressions are not supported")
    ui.do("\x15beans", r"\(1/1\)")
    ui.do(KEY["app.session.rename"], r"The new name of the session")
    ui.do("Garden" + ENTER, r"❯ Garden")
    assert json.loads(read(beans).splitlines()[-1])["name"] == "Garden"
    ui.do("\x15maize", r"\(1/1\)")
    ui.do(KEY["app.session.delete"], r'Delete "Maize"\?')
    ui.do(ESC, r"❯ Maize")
    ui.do(KEY["app.session.delete"], r"Delete")
    ui.do(ENTER, r"Nothing fits|Nothing here")
    assert not os.path.exists(corn) and os.listdir(os.path.join(folder, "bin")) == [os.path.basename(corn)]
    ui.do("\x15", r"Garden")
    gone = saved(box, "gone", box.work, "soon gone")
    ui.do(TAB + TAB, r"soon gone")
    ui.do(KEY["app.session.deleteNoninvasive"], r'Delete "soon gone"')
    ui.do(ENTER)
    assert not os.path.exists(gone)
    ui.do("gard", r"❯ Garden")
    ui.do(ENTER, r"Session reopened[\s\S]*They need a warm soil")
    ui.ask("and water?")
    assert last_messages(box)[0] == "plant beans"
    # The one in use stays; one of another folder is opened as a copy.
    ui.do("/resume\r", r"\(current\)")
    ui.do(KEY["app.session.delete"], r"can't be deleted")
    ui.do(TAB, r"all folders[\s\S]*far away")
    ui.do("far", r"\(1/1\)")
    ui.do(ENTER, r"this is a copy of it in this folder[\s\S]*Quite far")
    ui.ask("go on")
    assert last_messages(box)[0] == "far away"
    assert len(read(box.agent, "sessions", "--" + other.strip("/").replace("/", "-") + "--", "2026-01-01T00-00-00-000Z_away.jsonl").splitlines()) == 3
    ui.leave()


def test_tui_models(box):
    thinking_models(box)
    ui = Ui(box, "--model", "think-one")
    ui.do(KEY["app.model.select"], r"Model ─[\s\S]*❯ ✓ think-one")
    ui.do("two", r"❯ think-two")
    ui.do(ENTER, r"Model: mock/think-two")
    ui.do("/model one\r", r"\(1/1\)|\(1/\d\)")
    ui.do(KEY["app.models.save"], r"New sessions will start with it[\s\S]*Model: mock/think-one")
    assert json.loads(read(box.agent, "settings.json"))["defaultModel"] == "think-one"
    ui.do(KEY["app.model.cycleForward"], r"Model: mock/think-two\s*\n[\s\S]*▌")
    ui.do("/model THINK-ONE\r", r"Model: mock/think-one\s*\n[\s\S]*▌")
    # A level: from the list, by name, and with the key.
    ui.do("/thinking\r", r"medium  default")
    ui.do("low", r"❯ low")
    ui.do(KEY["app.thinking.save"], r"Thinking: low")
    assert json.loads(read(box.agent, "settings.json"))["defaultThinkingLevel"] == "low"
    ui.do("/thinking lots\r", r'Unknown thinking level "lots"\. Available levels: off, minimal')
    ui.do("/thinking high\r", r"Thinking: high")
    ui.do(KEY["app.thinking.cycle"], r"Thinking: off")
    ui.leave()


def test_tui_scoped_models(box):
    thinking_models(box)
    ui = Ui(box, "--model", "think-one")
    ui.do("/scoped-models\r", r"\[x\] think-one[\s\S]*\[x\] think-two")
    ui.do(KEY["app.models.clearAll"], r"\[ \] think-one[\s\S]*\[ \] think-two")
    ui.do("mock/think", r"\(1/2\)")
    ui.do(KEY["app.models.toggleProvider"], r"\[x\] think-one[\s\S]*\[x\] think-two")
    ui.do("\x15" + KEY["app.models.reorderDown"], r"\[x\] think-two[\s\S]*\[x\] think-one")
    ui.do(KEY["app.models.reorderUp"], r"\[x\] think-one[\s\S]*\[x\] think-two")
    ui.do(KEY["app.models.reorderDown"], r"\[x\] think-two[\s\S]*\[x\] think-one")
    ui.do(KEY["app.models.save"], r"Model selection saved")
    assert json.loads(read(box.agent, "settings.json"))["enabledModels"] == ["mock/think-two", "mock/think-one"]
    ui.do(ESC, r"Switching among 2 model")
    ui.do(KEY["app.model.cycleForward"], r"Model: mock/think-two")
    ui.do(KEY["app.model.cycleForward"], r"Model: mock/think-one")
    ui.do(KEY["app.model.cycleBackward"], r"think-one[\s\S]*Model: mock/think-two")
    # The list of models starts with the chosen ones.
    ui.do("/model\r", r"among the chosen ones[\s\S]*\(1/2\)")
    ui.do(TAB, r"Model ─[\s\S]*\(\d/[3-9]\)")
    ui.do(ESC)
    ui.do("/scoped-models\r", r"\[x\]")
    ui.do(KEY["app.models.enableAll"])
    ui.do(ESC, r"Switching among all the models")
    ui.leave()


def test_tui_settings(box):
    ui = Ui(box)

    def change(name, times=1):
        ui.do("\x15" + name, r"\(1/\d+\)")
        for _ in range(times):
            ui.do(ENTER)

    ui.do("/settings\r", r"❯ Model of the threads +the same as the main session")
    ui.do(DOWN + " ", r"conversations by themselves +no\b")
    change("while it works")
    change("Hide what")
    change("silent")
    change("Never send")
    change("Quiet start")
    change("nobody decided")
    change("Esc twice", 2)
    change("shows first", 2)
    change("sides of the box", 2)
    change("Suggestions", 1)
    ui.do(ESC)
    ui.do("x", r"\n▌   x\n")
    now = json.loads(read(box.agent, "settings.json"))
    expected = {
        "compaction": {"enabled": False}, "steeringMode": "all", "hideThinkingBlock": True, "httpIdleTimeoutMs": 0,
        "images": {"blockImages": True}, "quietStartup": "header", "defaultProjectTrust": "always", "doubleEscapeAction": "none",
        "treeFilterMode": "user-only", "editorPaddingX": 2, "autocompleteMaxVisible": 7,
    }
    assert {k: now.get(k) for k in expected} == expected, now
    ui.leave()


def test_tui_words(box):
    """What pib says in a few words: nothing in pieces in a small window, and no names of its own."""
    deep = os.path.join(box.work, "a-folder-with-a-name", "another-one", "shop")
    os.makedirs(deep)
    box.work = deep
    t = box.term(cols=48)
    assert t.wait_for(r"pib \S+  …\S*/shop\n\s+/help lists the commands · Esc stops\n", 10), t.screen.text()

    def see(keys, pattern):
        t.send(keys)
        assert t.wait_for(pattern, 8), (pattern, t.screen.text())

    see("/go\r", r"Say which thread, as in /go t1")
    see("/stop nobody\r", r'No thread "nobody"')
    see("/export\r", r"Could not export the session: ")
    see(scn(call("bash", command="seq 30"), say("Counted.")) + "\r", r"… 24 earlier lines · Ctrl\+O shows all\n")
    see("/session\r", r"1 message of yours, \d repl(y|ies), 1 tool\s+call\b")
    see("/settings\r", r"Model of the threads {9}the same as the…\n  Compact long conversations by themselves  yes\n  Messages while it works {6}one at a time\n")
    t.close()


def test_tui_files(box):
    """`/export`, `/import`, `/copy`, `/share`, `/name` and `/reload`."""
    folder = desk(box)
    box.env["PI_SHARE_VIEWER_URL"] = "https://see.example/"
    ui = Ui(box)
    ui.do("/copy\r", r"No agent messages to copy yet")
    ui.do("/export x.jsonl\r", r"Nothing to export yet")
    ui.ask("plant beans")
    ui.do("/copy\r", r"Copied last agent message")
    assert read(folder, "copied") == "noted: plant beans"
    ui.do("/name\r", r"This session has no name")
    ui.do("/name Garden\r", r"Session named Garden *\n")
    ui.do("/name\r", r"Session name: Garden")
    ui.do('/export "my page.html"\r', r"Session exported to: my page\.html")
    assert "plant beans" in box.read("my page.html")
    ui.do("/export out/copy.jsonl\r", r"Session exported to: out/copy\.jsonl")
    assert "plant beans" in box.read("out/copy.jsonl")
    ui.do("/import\r", r"Usage: /import <path\.jsonl>")
    ui.do("/import nothing.jsonl\r", r"Failed to import session: File not found")
    ui.do("/new\r", r"New session")
    ui.do("/import out/copy.jsonl\r", r"Session imported from: out/copy\.jsonl[\s\S]*Session reopened[\s\S]*noted: plant beans")
    # Nothing is uploaded without a yes.
    ui.do("/share\r", r"Upload this whole session")
    ui.do(ESC)
    ui.do("/share\r", r"Upload this whole session")
    ui.do(DOWN + ENTER)
    assert not os.path.exists(os.path.join(folder, "gh"))
    ui.do("/share\r", r"Upload this whole session")
    ui.do(ENTER, r"Share URL: https://see\.example/#abc123\n\s+Gist: https://gist\.github\.com/someone/abc123")
    assert "plant beans" in read(folder, "shared.html") and "--public=false" in read(folder, "gh")
    # New files count after /reload.
    box.write("prompts/hoe.md", "Hoe the $1", box.agent)
    ui.do("/reload\r", r"Read the settings, models, keys")
    ui.do("/hoe field\r", r"noted:\s*Hoe the field")
    ui.leave()


def test_tui_clipboard_elsewhere(box):
    """Copying on Linux, over SSH, and `gh` without an account."""
    folder = desk(box)
    box.env.update(FAKE_SYSTEM="Linux", DISPLAY=":0", GH_SIGNED_OUT="1")
    ui = Ui(box)
    ui.ask("hello")
    ui.do("/copy\r", r"Copied last agent message")
    assert read(folder, "copied-x") == "noted: hello"
    box.write("text", "pasted\nlines", folder)
    ui.do(KEY["app.clipboard.pasteImage"], r"▌ pasted\n▌ lines")
    ui.do(CTRL_C)
    ui.do("/share\r", r"Upload")
    ui.do(ENTER, r"not signed in")
    ui.leave()
    box.env.update(SSH_CONNECTION="a b c d")
    ui = Ui(box, "-c")
    ui.do("/copy\r", r"Copied last agent message")
    assert b"\x1b]52;c;bm90ZWQ6IGhlbGxv\x07" in ui.t.raw
    ui.leave()
    # Without SSH a variable asks for the same.
    del box.env["SSH_CONNECTION"]
    box.env.update(PI_CLIPBOARD_OSC52="1", PI_TUI_ESC_TIMEOUT="400")
    ui = Ui(box, "-c")
    ui.do("/copy\r", r"Copied last agent message")
    assert b"\x1b]52;" in ui.t.raw
    # The rest of a key may take as long as the variable says.
    ui.do("ab")
    ui.do(ESC)
    ui.do("[Dc", r"▌ acb\n")
    ui.leave()


def test_tui_long_line(box):
    """A line cut to the screen stays on one line, dots included."""
    ui = Ui(box)
    ui.do(scn(call("bash", command="printf 'x%.0s' $(seq 300)"), say("cut")) + ENTER, r"cut\s*\n")
    shown = [line for line in ui.t.screen.text().split("\n") if re.match(r"  │ x+", line)]
    assert len(shown) == 1 and shown[0].endswith("x…") and len(shown[0]) < 110, shown
    ui.leave()


def test_tui_markdown(box):
    """A reply has its headings, lists, tables and code, and none of the marks."""
    ui = Ui(box)
    text = "## Plan\n\nUse **bold** and `code`.\n\n| Name | Size |\n|---|--:|\n| one | 10 |\n| two | 2 |\n\n- [x] done\n- next\n\n```python\ndef f(x):\n    return x  # **kept**\n```\nThe end."
    ui.do(scn(say(text)) + ENTER, r"The end\.\n")
    shown = ui.t.screen.text()
    shown = shown[shown.index("SCN>>"):]
    for line in ("\nPlan\n", "\nUse bold and code.\n", "\n Name │ Size\n──────┼──────\n one  │   10\n two  │    2\n", "\n✓ done\n• next\n", "\n  def f(x):\n      return x  # **kept**\n"):
        assert line in shown, (line, shown)
    ui.leave()


def test_tui_change(box):
    """An edit shows its lines with their numbers, and the turn ends with what it changed."""
    box.write("a.py", "one = 1\ntwo = 2\nthree = 3\n")
    ui = Ui(box)
    edit = call("edit", path="a.py", edits=[{"oldText": "two = 2", "newText": "two = 22\nmore = 0"}])
    ui.do(scn(edit, call("bash", command="exit 3"), say("changed")) + ENTER, r"changed\s*\n")
    ui.see(r"Edit a\.py  \+2 -1\n  1   one = 1\n  2 - two = 2\n  2 \+ two = 22\n  3 \+ more = 0\n  \d   three = 3\n")
    ui.see(r"Run exit 3  exit 3")
    ui.see(r"2 tools · a\.py \+2 -1")
    ui.leave()


def test_tui_colors(box):
    """The colors suit the terminal: its background, how many it has, or none at all."""
    def drawn(answer="", cols=100, **env):
        saved = dict(box.env)
        box.env.update(env)
        t = box.term("--no-threads", cols=cols)
        if answer:
            while b"]11;?" not in t.raw and t.pump(0.01):
                pass
            t.send(answer, 0)
        assert t.wait_for(r"mock/", 8), t.screen.text()
        t.send("typed", 0.2)
        assert "▌ typed" in t.screen.text() or env.get("TERM") == "linux", t.screen.text()
        t.send("\x03\x04")
        assert t.close() == 0, t.status
        box.env = saved
        return t.raw.decode()

    dark, light = "38;2;171;149;159", "38;2;111;91;100"
    settings(box, theme="system")
    assert dark in drawn(COLORTERM="truecolor")
    assert light in drawn("\x1b]11;rgb:ffff/ffff/ffff\x1b\\\x1b[?62;c", COLORTERM="truecolor")
    assert light in drawn(COLORTERM="truecolor", COLORFGBG="0;15")
    assert dark in drawn(TERM_PROGRAM="ghostty")
    assert "38;5;" in drawn() and "38;2;" not in drawn()
    assert "38;" not in drawn(NO_COLOR="1")
    plain = drawn(TERM="linux")
    assert "38;" not in plain and "typed" in plain and "\u258c" not in plain and "\u2500" not in plain and "delusional" not in plain
    settings(box, theme="light")
    assert light in drawn(COLORTERM="truecolor")
    # The drawings of the font only for whoever has it. Where the logo fits, it takes the place of the drop.
    assert "\U000f2b0e" not in drawn(cols=60)
    settings(box, icons=True)
    assert "\U000f2b0e" in drawn(cols=60) and "\U000f2b0e" not in drawn(cols=60, TERM="linux")


def test_tui_at_files(box):
    """`@` goes through the folders of a project with the arrows, and searches as soon as something is typed."""
    left, right = "\x1b[D", "\x1b[C"
    shop = {"README.md": "x\n", "src/app/page.tsx": "x\n", "src/shop/Button.tsx": "export function Button() {\n\treturn 1\n}\n", "src/shop/pay/PayButton.tsx": "x\n",
            "src/shop/logo.png": b"\x89PNG\0\0", "src/shop/.env": "KEY=hush-hush\n", "docs/el año.md": "x\n", "lib/skip.js": "x\n", ".gitignore": "lib\n"}
    for name, content in shop.items():
        box.write(name, content)
    os.makedirs(os.path.join(box.root, "home", "void"))
    subprocess.run(["git", "init", "-q"], cwd=box.work, env=box.env, check=True)
    ui = Ui(box)
    ui.do("see @", r"\n  work\n❯ ▸ docs/ +1 file\n  ▸ src/ +5 files\n  ≡ README\.md +2B\n[\s\S]*→ opens it · Enter puts it in · 1/4")
    assert "lib" not in ui.t.screen.text(8)
    ui.do(DOWN + right, r"▌ see @src/\n[\s\S]*\n  work › src\n❯ ▸ app/ +1 file\n  ▸ shop/ +4 files\n  → opens it · ← goes back")
    ui.do(DOWN + right, r"▌ see @src/shop/\n[\s\S]*\n  work › src › shop\n❯ ▸ pay/")
    # The file that is chosen is beside the list, but not one that may have keys, nor what is not text.
    ui.do(DOWN, r"❯ λ Button\.tsx +\d+B +│   return 1")
    ui.do(DOWN, r"│ not text[\s\S]*❯ ▣ logo\.png")
    ui.do(DOWN, r"│ not shown: it may have keys[\s\S]*❯ ⊘ \.env")
    assert "hush" not in ui.t.screen.text()
    # Back where one came from, and a folder can be put in too.
    ui.do(left, r"▌ see @src/\n[\s\S]*\n  work › src\n  ▸ app/.*\n❯ ▸ shop/")
    ui.do(left, r"▌ see @\n[\s\S]*\n  ▸ docs/.*\n❯ ▸ src/")
    ui.do(ENTER + "now", r"▌ see @src/ now\n")
    # Going by a path that is there already changes nothing, until something is chosen.
    ui.do(left * 6 + "x", r"▌ see @srxc/ now\n")
    ui.do("\x7f" + right * 2, r"▌ see @src/ now\n[\s\S]*\n❯ ▸ app/ +1 file\n  ▸ shop/ +4 files\n  Enter puts it in")
    ui.do(DOWN + right, r"▌ see @src/shop/ now\n")
    ui.do(CTRL_C)
    ui.do("go @button", r"❯ λ src/shop/Button\.tsx\n  λ src/shop/pay/PayButton\.tsx\n  Enter puts it in · 1/2")
    ui.do("\x15go @paybt", r"❯ λ src/shop/pay/PayButton\.tsx\n  Enter puts it in")
    ui.do("\x15go @año" + ENTER, r'▌ go @"docs/el año\.md"')
    # Outside of the project, and out of a folder with nothing in it.
    ui.do("\x15go @~/" + right, r"▌ go @~/void/\n[\s\S]*\n  ~ › void\n❯ \(empty\)\n  ← goes back")
    ui.do(left, r"▌ go @~/\n[\s\S]*\n  ~\n❯ ▸ void/")
    ui.do(CTRL_C)
    ui.leave()
    # Without room for it there is no file beside the list.
    ui = Ui(box, cols=60)
    ui.do("see @src/shop/" + DOWN, r"❯ λ Button\.tsx +\d+B\n")
    assert "│" not in ui.t.screen.text(12)
    ui.do(CTRL_C)
    ui.leave()


def test_tui_icons(box):
    """`@` marks what each thing is, with the icons that the terminal has: some have those of Nerd Fonts inside."""
    for name in ("src/a.ts", "logo.png", "notes.md", "app.json", "clip.mp4", "old.zip", "LICENSE", ".env"):
        box.write(name, "x\n")
    subprocess.run(["git", "init", "-q"], cwd=box.work, env=box.env, check=True)
    def listed(icons, **env):
        saved = dict(box.env)
        box.env.update(env)
        ui = Ui(box)
        ui.do("@", r"\n❯ %s src/ [\s\S]*\n  %s app\.json [\s\S]*\n  %s clip\.mp4 [\s\S]*\n  %s LICENSE [\s\S]*\n  %s logo\.png " % tuple(icons[:5]))
        ui.do(DOWN * 7, r"\n  %s notes\.md [\s\S]*\n  %s old\.zip [\s\S]*\n❯ %s \.env " % tuple(icons[5:]))
        ui.do(CTRL_C)
        ui.leave()
        box.env = saved
    plain = "▸∷♪·▣≡▤⊘"
    nerd, hugeicons = "\uf07b\uf013\uf144\uf016\uf03e\uf0f6\uf187\uf023", "".join(chr(0xF2B00 + n) for n in (12, 31, 32, 30, 28, 9, 33, 34))
    listed(plain)
    listed(nerd, TERM_PROGRAM="ghostty", TMUX="")
    listed(plain, TERM_PROGRAM="ghostty", TMUX="/tmp/tmux-1/default,1,0")
    # The settings say it for any other, and have the last word.
    ui = Ui(box)
    ui.do("/settings" + ENTER, r"Settings")
    for shown, kept in (("auto", None), ("pib-mono", True), ("nerd-font", "nerd-font"), ("off", False)):
        ui.do("Icons" if kept is None else ENTER, r"❯ Icons +%s" % shown)
        if kept is not None:
            assert json.loads(read(box.agent, "settings.json"))["icons"] is kept or kept == "nerd-font", kept
    ui.do(ESC)
    ui.leave()
    listed(plain, TERM_PROGRAM="ghostty", TMUX="")
    settings(box, icons="nerd-font")
    listed(nerd)
    settings(box, icons=True)
    listed(hugeicons, TERM_PROGRAM="ghostty", TMUX="")


def drop(*paths):
    """What a terminal sends when files are dropped on it."""
    return "\x1b[200~" + " ".join(re.sub(r"([ ()'&])", r"\\\1", p) for p in paths) + " \x1b[201~"


def test_tui_drop_files(box):
    """What is dropped has a short name in the box. The model gets its path, and sees the images."""
    from e2e import PNG
    other = os.path.join(box.root, "home", "design")
    shot = box.write("Screenshot 1 (2).png", PNG, other)
    box.write("colors and more.md", "red\n", other), box.write("src/a.ts", "one\n")
    for k in range(6):
        box.write(f"n{k}.txt", "x\n")
    ui = Ui(box)
    ui.do("make it like" + drop(shot) + "with" + drop(other, os.path.join(box.work, "src/a.ts")),
          r"▌ make it like ▣ Screenshot 1 \(2\)\.png with ▸ design/ λ a\.ts\n[\s\S]*"
          r"▣ Screenshot 1 \(2\)\.png  image, \d+B · the model sees it\n +▸ design/  folder · in ~\n +λ a\.ts  4B")
    # The preview of a screenshot is gone once it was dropped.
    os.remove(shot)
    ui.do("now" + ENTER, r"noted: make it like")
    q = box.mock.requests()[-1]
    assert q["images"] == 1 and q["lastUser"].endswith(f'make it like "{shot}" with {other} src/a.ts now'), q
    assert "▣" not in ui.t.screen.text(8), ui.t.screen.text()
    # It goes as one, and undo brings it back. What is out of the text is out of the message.
    box.write("dot.png", PNG)
    dot = os.path.join(box.work, "dot.png")
    ui.do(drop(dot) + drop(os.path.join(box.work, "src/a.ts")), r"▌ ▣ dot\.png λ a\.ts\n")
    ui.do("\x7f\x7f", r"▌ ▣ dot\.png\n")
    ui.do("\x1f", r"▌ ▣ dot\.png λ a\.ts")
    ui.do("\x01\x1b[3~what" + ENTER, r"noted: what src/a\.ts")
    assert box.mock.requests()[-1]["images"] == 1, "only that of the first message"
    # A message may start with a path, which is no command, and its name starts no swarm.
    home = os.path.join(box.root, "home")
    swarm = box.write("swarm it.png", PNG, home)
    ui.do(drop(swarm) + "is it ok?" + ENTER, r"is it ok\? \[1 image[\s\S]*noted: \"/")
    q = box.mock.requests()[-1]
    assert q["images"] == 2 and q["lastUser"].endswith(f'"{swarm}" is it ok?'), q
    # Two of one name, and many at once.
    ui.do(drop(dot, box.write("dot.png", PNG, other)), r"▌ ▣ dot\.png ▣ design/dot\.png")
    ui.do(CTRL_C + drop(*[os.path.join(box.work, f"n{k}.txt") for k in range(6)]), r"≡ n3\.txt  2B\n +and 2 more")
    # Where a path is wanted it is left as it came, and so is what is no path, or is not there.
    ui.do(CTRL_C + "!ls" + " " + drop(dot), r"▌ !ls\s+(▌ )?/\S*dot\.png\n")
    ui.do(CTRL_C + "/import" + " " + drop(dot), r"▌ /import\s+(▌ )?/\S*dot\.png\n")
    ui.do(CTRL_C + "see " + drop("/tmp/not-there.png"), r"▌ see /tmp/not-there\.png")
    ui.do(CTRL_C + "see " + "\x1b[200~not /tmp a path\x1b[201~", r"▌ see not /tmp a path")
    ui.do(CTRL_C)
    ui.leave()


def test_tui_drop_big_image(box):
    """An image that providers refuse, for its size or its kind, goes smaller where something can make it so."""
    wide, high = 2400, 1600
    big = os.path.join(box.root, "big.bmp")
    with open(big, "wb") as f:
        f.write(b"BM" + struct.pack("<IHHIIiiHHIIiiII", 54 + wide * high * 3, 0, 0, 54, 40, wide, high, 1, 24, 0, wide * high * 3, 2835, 2835, 0, 0) + os.urandom(wide * 3) * high)
    tmp = os.path.join(box.root, "tmp")
    os.makedirs(tmp)
    box.env["TMPDIR"] = tmp
    able = any(shutil.which(tool) for tool in ("sips", "magick", "convert"))
    ui = Ui(box)
    ui.do(drop(big), r"▣ big\.bmp  image, 11\.0MB, " + ("sent smaller · the model sees it" if able else "too big to show: the model gets its path"))
    ui.do("look" + ENTER, r"noted: ")
    q = box.mock.requests()[-1]
    assert q["images"] == able and q["lastUser"].endswith("big.bmp look"), q
    assert not [f for f in os.listdir(tmp) if f.startswith("pib-smaller")], "it left a copy"
    ui.leave()


def stripes(wide=400, high=200):
    """A PNG whose left half is red and the right one blue."""
    part = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    line = b"\0" + b"\xff\0\0" * (wide // 2) + b"\0\0\xff" * (wide - wide // 2)
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", wide, high, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress(line * high)) + part(b"IEND", b"")


def pictures_in(raw):
    """The orders for images in what a terminal got: the keys of each and the image, if it is in them."""
    out = []
    for keys, data in re.findall(rb"\x1b_G([^;\x1b]*);?([^\x1b]*)\x1b\\", raw):
        keys = dict(k.split("=") for k in keys.decode().split(","))
        if out and out[-1][0].get("m") == "1":
            out[-1][0]["m"] = keys["m"]
            out[-1][1] += data
        else:
            out.append([keys, data])
    return [(keys, base64.b64decode(data)) for keys, data in out]


ABLE = any(shutil.which(tool) for tool in ("sips", "magick", "convert"))


def test_tui_image_preview(box):
    """An image that is dropped, or that `@` is on, is seen in blocks of color where there are enough colors."""
    shot = box.write("two.png", stripes())
    box.write("a.txt", "plain\n")
    tmp = os.path.join(box.root, "tmp")
    os.makedirs(tmp)
    box.env.update(TMPDIR=tmp, COLORTERM="truecolor")
    # Twice as wide as it is high, in cells that are twice as high.
    lines = r"the model sees it" + r"\n  ▀{40}" * 10 + r"(?!\n  ▀)"
    ui = Ui(box, cols=120, rows=40)
    ui.do("like " + drop(shot), lines if ABLE else r"the model sees it")
    if ABLE:
        red, blue = re.search(rb"38;2;(\d+);(\d+);(\d+);48;[\d;]+m\xe2\x96\x80", ui.t.raw), re.search(rb"38;2;(\d+);(\d+);(\d+);48;[\d;]+m(?:\xe2\x96\x80)+\x1b\[0m", ui.t.raw)
        (r, _, b), (r2, _, b2) = [int(v) for v in red.groups()], [int(v) for v in blue.groups()]
        assert r > 200 > 100 > b and b2 > 200 > 100 > r2, (red, blue)
    ui.do(ENTER, r"noted: like")
    ui.do("x", r"\n▌ x\n")
    assert "▀▀▀" not in ui.t.screen.text(14), ui.t.screen.text()
    ui.do(CTRL_C + "see @", r"❯ ≡ a\.txt [^\n]*│ plain")
    ui.do(DOWN, r"❯ ▣ two\.png +\S+ +│ ▀+(\n +│ ▀+)+" if ABLE else r"│ an image")
    ui.do(UP, r"❯ ≡ a\.txt [^\n]*│ plain")
    assert "▀▀▀" not in ui.t.screen.text(14), ui.t.screen.text()
    assert not pictures_in(ui.t.raw) and not os.listdir(tmp), os.listdir(tmp)
    # It can be turned off, and a terminal without the colors has none.
    ui.do(CTRL_C + "/settings" + ENTER, r"Settings")
    ui.do("Show images", r"Show images in the terminal +yes")
    ui.do(ENTER, r"Show images in the terminal +no")
    ui.do(ESC)
    ui.do(drop(shot), r"two\.png  image[^\n]*the model sees it")
    time.sleep(0.3), ui.t.pump(0.2)
    assert "▀▀▀" not in ui.t.screen.text(14), ui.t.screen.text()
    assert json.loads(read(box.agent, "settings.json"))["terminal"] == {"showImages": False}
    ui.do(CTRL_C)
    ui.leave()


def test_tui_image_sharp(box):
    """Ghostty and Kitty get the image itself, once, and forget it when the message goes."""
    from e2e_columns import COLUMNS
    shot, other = box.write("two.png", stripes()), box.write("wide.png", stripes(800, 100))
    tmp = os.path.join(box.root, "tmp")
    os.makedirs(tmp)
    box.env.update(TMPDIR=tmp, TERM_PROGRAM="ghostty", TMUX="")
    cells = lambda rows: r"(\n  (\U0010EEEE[\u0300-\u036f]*){40}){%d}(?!\n  \U0010EEEE)" % rows
    ui = Ui(box, cols=120, rows=40)
    ui.do("like " + drop(shot), r"the model sees it" + cells(10))
    (keys, png), = pictures_in(ui.t.raw)
    assert (keys["a"], keys["U"], keys["c"], keys["r"], keys["q"]) == ("T", "1", "40", "10", "2") and png[:4] == b"\x89PNG", keys
    number = int(keys["i"])
    assert f"\x1b[38;2;{number >> 16};{number >> 8 & 255};{number & 255}m\U0010EEEE\u0305\u0305\U0010EEEE".encode() in ui.t.raw
    ui.do(" and", r"and\n")
    assert len(pictures_in(ui.t.raw)) == 1, "it was sent again"
    # The one before the cursor is the one that is seen.
    ui.do(drop(other), r"wide\.png  image[^\n]*" + cells(3))
    assert [k["a"] for k, _ in pictures_in(ui.t.raw)] == ["T", "T"]
    ui.do("\x1b[D" * 3, r"wide\.png  image[^\n]*" + cells(10))
    ui.do(ENTER, r"noted: like")
    gone = [k for k, _ in pictures_in(ui.t.raw) if k["a"] == "d"]
    assert {k["i"] for k in gone} == {k["i"] for k, _ in pictures_in(ui.t.raw)} and len(gone) == 2 and gone[0]["d"] == "I", gone
    # The view with columns is another screen, which has to get it too.
    ui.do(drop(shot), cells(10))
    before = len(ui.t.raw)
    ui.do(COLUMNS, r"Ctrl\+N closes")
    ui.leave()
    last = [k["a"] for k, _ in pictures_in(ui.t.raw[before:])]
    assert last.count("T") == 1 and last.count("d") == 2, last
    assert not os.listdir(tmp), os.listdir(tmp)
    # Within tmux they would not get through.
    box.env["TMUX"] = "/tmp/tmux-1/default,1,0"
    ui = Ui(box, cols=120, rows=40)
    ui.do(drop(shot), r"▀{40}" if ABLE else r"the model sees it")
    assert not pictures_in(ui.t.raw)
    ui.leave()
    # Whoever knows better can say so.
    settings(box, terminal={"images": "kitty"})
    ui = Ui(box, cols=120, rows=40)
    ui.do(drop(shot), cells(10))
    ui.leave()
    settings(box, terminal={"images": False})
    ui = Ui(box, cols=120, rows=40)
    ui.do(drop(shot), r"the model sees it")
    assert not pictures_in(ui.t.raw) and "▀▀▀" not in ui.t.screen.text(12)
    ui.leave()


class Colors:
    """A terminal that says its colors, and keeps the ones it is given. Like that of macOS, it may not
    know the order to go back to its own."""
    OWN = {"10": "rgb:1111/1111/1111", "11": "rgb:ffff/fdfd/f6f6", "12": "rgb:9d2c/9d2c/9d2c"}
    ORDER = re.compile(rb"\x1b\](\d+)(?:;([^\x07\x1b]*))?\x1b\\")

    def __init__(self, t, goes_back=False, takes="10 11 12"):
        self.t, self.now, self.at, self.goes_back, self.takes = t, dict(self.OWN), 0, goes_back, takes

    def follow(self, seconds=0.4):
        end, open_ = time.time() + seconds, True
        while open_ and time.time() < end:
            open_ = self.t.pump(0.03)
            while m := self.ORDER.search(self.t.raw, self.at):
                self.at = m.end()
                name, said = m[1].decode(), (m[2] or b"").decode()
                if name in self.OWN and said == "?":
                    self.t.send(f"\x1b]{name};{self.now[name]}\x07", 0)
                elif name in self.OWN:
                    if name in self.takes:
                        self.now[name] = said
                elif name[1:] in self.OWN and self.goes_back:
                    self.now[name[1:]] = self.OWN[name[1:]]
        return self.now["11"]


GREY, REDDISH, ON_LIGHT = b"38;2;156;156;162", b"38;2;171;149;159", b"38;2;111;91;100"
BLACK_GROUND, BLOOD_GROUND = "rgb:00/00/00", "rgb:12/0c/0e"


def test_tui_looks(box):
    """Black and blood bring their background, and the terminal gets its colors back when pib ends."""
    box.env["COLORTERM"] = "truecolor"
    for look, ground, ink in (("black", BLACK_GROUND, GREY), ("blood", BLOOD_GROUND, REDDISH)):
        for goes_back in (True, False):
            # Black is the one that pib has unless you say otherwise.
            settings(box, **({} if look == "black" else {"theme": look}))
            t = box.term("--no-threads")
            colors = Colors(t, goes_back)
            assert colors.follow(1) == ground and colors.now["10"] != colors.OWN["10"], colors.now
            assert t.wait_for(r"/help", 8), t.screen.text()
            assert ink in t.raw and ON_LIGHT not in t.raw and (GREY in t.raw) == (look == "black")
            t.send("typed", 0.2)
            assert "▌ typed\n" in t.screen.text() + "\n", t.screen.text()
            t.send("\x03\x04", 0)
            colors.follow()
            assert t.close() == 0, t.status
            colors.follow()
            assert colors.now == colors.OWN, (look, goes_back, colors.now)
    # One with few colors, or that wants none, stays as it is.
    for env in ({"NO_COLOR": "1"}, {"TERM": "xterm", "COLORTERM": ""}):
        before = dict(box.env)
        box.env.update(env)
        t = box.term("--no-threads")
        assert t.wait_for(r"/help", 8), t.screen.text()
        t.send("\x04")
        assert t.close() == 0 and not re.search(rb"\x1b\]1[012];[^?]|\x1b\]11[012]", t.raw), t.raw
        box.env = before


def test_tui_looks_not_taken(box):
    """A light terminal that keeps its background gets the colors that can be read on it."""
    box.env["COLORTERM"] = "truecolor"
    t = box.term("--no-threads")
    colors = Colors(t, takes="10 12")
    colors.follow(1)
    assert t.wait_for(r"/help", 8), t.screen.text()
    start = len(t.raw)
    t.send("hello" + ENTER)
    assert t.wait_for(r"noted: hello", 8), t.screen.text()
    assert ON_LIGHT in t.raw and GREY not in t.raw[start:] and colors.now == colors.OWN, colors.now
    t.send("\x04")
    assert t.close() == 0, t.status


def test_tui_looks_in_settings(box):
    """Each look comes as it is chosen, over what was printed, and the terminal's own after the last."""
    settings(box, theme="system")
    box.env["COLORTERM"] = "truecolor"
    t = box.term("--no-threads")
    colors = Colors(t)
    colors.follow(1)
    assert t.wait_for(r"/help", 8), t.screen.text()
    t.send("one" + ENTER)
    assert t.wait_for(r"noted: one", 8), t.screen.text()
    t.send("/settings" + ENTER)
    assert t.wait_for(r"Model of the threads", 5), t.screen.text()
    t.send("Colors")
    assert t.wait_for(r"Colors +system", 5), t.screen.text()
    before = t.screen.text()
    band = {"black": b"48;2;21;21;23", "blood": b"48;2;43;22;32", "light": b"48;2;251;237;240"}
    for look, ground in (("dark", None), ("light", None), ("black", BLACK_GROUND), ("blood", BLOOD_GROUND), ("system", None)):
        start = len(t.raw)
        t.send(ENTER, 0)
        assert colors.follow() == (ground or colors.OWN["11"]), (look, colors.now)
        assert t.screen.text() == re.sub(r"(Colors +)system", rf"\1{look}", before), t.screen.text()
        # What had been printed has the new colors too.
        assert band.get(look, b"") in t.raw[start:], look
        assert json.loads(read(box.agent, "settings.json"))["theme"] == look
    assert colors.now == colors.OWN and ON_LIGHT in t.raw[start:], colors.now
    t.send(ESC)
    t.send("\x04")
    assert t.close() == 0, t.status


def test_tui_looks_given_back(box):
    """The shell has its own colors while pib is stopped, and when it is killed."""
    from vt import Term
    import e2e
    box.env.update(PS1="shell$ ", BASH_SILENCE_DEPRECATION_WARNING="1", TERM="xterm-256color", COLORTERM="truecolor")
    t = Term(["/bin/bash", "--norc", "--noprofile", "-i"], env=box.env, cwd=box.work, rows=40, cols=130)
    box.terms.append(t)
    colors = Colors(t)
    assert t.wait_for(r"shell\$", 10), t.screen.text()
    for columns in (False, True):
        t.send(f"clear; '{e2e.PIB}'\r", 0)
        assert colors.follow(1.2) == BLACK_GROUND and t.wait_for(r"/help", 10), t.screen.text()
        t.send("a thought", 0.2)
        t.send(KEY["app.suspend"], 0)
        assert colors.follow(0.8) == colors.OWN["11"] and t.wait_for(r"(?i)stopped[\s\S]*shell\$", 10), t.screen.text()
        t.send("fg\r", 0)
        assert colors.follow(0.8) == BLACK_GROUND and t.wait_for(r"▌ a thought", 5), t.screen.text()
        if columns:
            t.send("\x0e")
            assert t.wait_for(r"Threads", 5), t.screen.text()
            colors.follow()
        victim = next(p for p in e2e.descendants(t.pid) if os.popen(f"ps -o args= -p {p}").read().strip() == e2e.PIB)
        os.kill(victim, 9)
        until = time.time() + 10
        while colors.now != colors.OWN and time.time() < until:
            colors.follow()
        assert colors.now == colors.OWN, (columns, colors.now)
        t.send("echo in-$((1+1))-between\r")
        assert t.wait_for(r"in-2-between", 5), t.screen.text()
    t.send("exit\r")
    assert t.close() == 0, t.status


def test_tui_shine(box):
    """A light goes over what is working, unless you turn it off, and a skill has its own name."""
    box.write("tidy/SKILL.md", "---\nname: tidy\ndescription: Tidies\n---\nTidy.")
    middle = b"38;2;255;243;236m"
    box.env["COLORTERM"] = "truecolor"
    for shine in (True, False):
        settings(box, theme="dark", shine=shine)
        t = box.term("--no-threads")
        assert t.wait_for(r"/help", 8), t.screen.text()
        t.send(scn(call("read", path="tidy/SKILL.md"), call("bash", command="sleep 2.5"), say("over")) + ENTER)
        assert t.wait_for(r"✦ Skill tidy  \d+ lines[\s\S]*Run sleep 2\.5", 8), t.screen.text()
        start = len(t.raw)
        t.pump(1.8)
        assert (middle in t.raw[start:]) == shine
        assert t.wait_for(r"\$ Run sleep 2\.5  2\.\ds\n\nover", 8), t.screen.text()
        # Nothing moves once it is over.
        t.pump(0.5)
        start = len(t.raw)
        t.pump(0.6)
        assert len(t.raw) == start
        t.send("\x04")
        assert t.close() == 0, t.status


def test_tui_board(box):
    """The board shows every thread; from it you can write to one, stop one and go into one."""
    slow = scn(call("bash", command="echo first; sleep 1.5"), say("**slow** is over"))
    stuck = scn(call("bash", command="sleep 40"), say("never"))
    main = scn({"parallel": [call("thread_spawn", task=slow, name="slow"), call("thread_spawn", task=stuck, name="stuck")]}, call("thread_wait"), say("Both are back."))
    t = box.term()
    see = lambda pattern: t.wait_for(pattern, 10) or (_ for _ in ()).throw(AssertionError(f"no {pattern!r} in:\n{t.screen.text()}"))
    see(r"/help")
    t.send("/threads\r")
    see(r"No threads yet")
    t.send(main + ENTER)
    see(r"2 threads  ░+  0 of 2 .*\n├─● slow .*\n╰─● stuck ")
    t.send(TAB)
    see(r"Threads +2 working[\s\S]*⣀ thinking +⠶ writing +⣤ reading +⣶ editing +⣿ running[\s\S]*main[\s\S]*❯ ├─◆ slow .*[⣀⣿].*Run echo first; sleep 1\.5[\s\S]*── slow ─")
    assert "Both are back" not in t.screen.text() and "/help" not in t.screen.text(), t.screen.text()
    t.send("m")
    see(r"Tell slow ❯")
    t.send("also this" + ENTER)
    t.send(DOWN)
    see(r"❯ ╰─◆ stuck[\s\S]*── stuck ─")
    t.send("s")
    see(r"Stop stuck and the threads under it\?")
    t.send("x")
    see(r"m message")
    t.send("s" + ENTER)
    see(r"■ +stuck .*stopped")
    t.send(UP)
    see(r"1 done · 1 stopped[\s\S]*── slow ─[\s\S]*slow is over|── slow ─[\s\S]*noted: also this")
    assert [q for q in box.mock.requests() if "also this" in (q.get("lastUser") or "")], "the message never reached the thread"
    t.send(ENTER)
    see(r"── thread t1 · slow · done ─[\s\S]*/main goes back.*\n▌ to main › slow ")
    t.send("/main\r")
    see(r"── main session ─[\s\S]*Both are back\.")
    t.send("\x03\x04")
    assert t.close() == 0, t.status


def test_tui_board_asks(box):
    """A thread that ended with a question is not just done on the board: its question is there."""
    t = box.term()
    assert t.wait_for(r"/help", 10), t.screen.text()
    tasks = [call("thread_spawn", task=scn(*steps), name=name) for name, steps in (("cart", [say("Should the total go up?")]), ("mail", [say("Sent.")]), ("slow", [call("bash", command="sleep 20")]))]
    t.send(scn({"parallel": tasks}, call("thread_wait")) + ENTER)
    assert t.wait_for(r"\n├─\? cart .*Should the total go up\?", 10), t.screen.text()
    t.send(TAB)
    assert t.wait_for(r"Threads +\? 1 asks · 1 working · 1 done[\s\S]*├─\? cart .*Should the total go[\s\S]*├─✓ mail .*done[\s\S]*╰─◆ slow ", 10), t.screen.text()
    t.send(ESC)
    t.send(ESC)
    t.send("\x03\x04")


def test_tui_narrower_window(box):
    """A window that gets narrower wraps what was on it. pib goes up as far as its first line is now, and leaves nothing of it behind."""
    # Two lines of 71 and 7 letters in the box, with the cursor on the second one, and two more below. At 60 columns
    # the first and the last two wrap. Ghostty also wraps a short line with a color up to the edge, and VS Code's
    # terminal moves the cursor for what wraps below it.
    for program, first, up in (("", "a" * 69, 2), ("ghostty", "a", 2), ("", "a", 1), ("vscode", "a", 2), ("vscode", "a" * 69, 3)):
        box.env["TERM_PROGRAM"] = program
        t = box.term(rows=30, cols=110)
        assert t.wait_for(r"/help", 10), t.screen.text()
        t.send(first + "\x0abbbbb")
        assert t.wait_for(r"▌ a+ *\n▌ bbbbb", 5), t.screen.text()
        t.pump(0.3)
        before = len(t.raw)
        fcntl.ioctl(t.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 30, 60, 0, 0))
        again = None
        for _ in range(100):
            t.pump(0.05)
            again = re.search(rb"(?:\x1b\[(\d+)A)?\r\x1b\[J", t.raw[before:])
            if again:
                break
        assert again and int(again[1] or 0) == up, (program, len(first), up, t.raw[before:][:200])
        t.send("\x03\x04")
        assert t.close() == 0, t.status


def test_tui_retries(box):
    """A request that is sent again is one line that changes, and its error is said once. What got no answer goes back to the box."""
    settings(box, retry={"maxRetries": 3, "baseDelayMs": 400})
    t = box.term("--no-threads")
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send(scn({"status": 529, "times": 1}) + ENTER)
    assert t.wait_for(r"Trying again in 1s \(1 of 3\).*\n  529 overloaded_error: mock overload", 10), t.screen.text()
    assert t.wait_for(r"\nrecovered", 10) and "overload" not in t.screen.text(), t.screen.text()
    box.mock.stop()
    t.send("is anybody there?" + ENTER)
    assert t.wait_for(r"Trying again.*\(3 of 3\).*\n  cannot reach 127", 10), t.screen.text()
    assert t.wait_for(r"\nError: cannot reach 127\S+ \(.*\) \(tried 4 times\)\n  Your message is in the box again: Enter sends it\n[\s\S]*\n▌ is anybody there\?", 10), t.screen.text()
    assert t.screen.text().count("cannot reach") == 1, t.screen.text()
    t.send("\x03\x04")
    assert t.close() == 0, t.status


def test_tui_retries_later(box):
    """A turn that had done something keeps it, and what is being typed is left alone."""
    settings(box, retry={"enabled": False})
    t = box.term("--no-threads")
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send(scn(call("bash", command="echo it ran"), {"status": 400, "times": 9}) + ENTER)
    assert t.wait_for(r"it ran[\s\S]*\nError: 400 .*\n", 10), t.screen.text()
    t.pump(0.3)
    assert "in the box again" not in t.screen.text() and "tried" not in t.screen.text(), t.screen.text()
    t.send(scn({"status": 400, "times": 9}) + ENTER + "something else", 0.1)
    assert t.wait_for(r"Error: 400 [\s\S]*Error: 400 [\s\S]*▌ something else", 10), t.screen.text()
    assert "in the box again" not in t.screen.text(), t.screen.text()
    t.send("\x03\x04")
    assert t.close() == 0, t.status


def test_tui_nested_threads(box):
    """Threads of threads hang from the one that started them, and the board says what each one used."""
    box.write("skills/tidy/SKILL.md", "---\nname: tidy\ndescription: d\n---\nTidy up.\n")
    subprocess.run("git init -q -b trunk && git remote add origin https://me:secret@github.com/acme/shop.git", shell=True, cwd=box.work, env=box.env, check=True)
    deep = scn(call("read", path="skills/tidy/SKILL.md"), call("bash", command="echo a"), call("bash", command="sleep 4"), say("deep is over"))
    lead = scn({"parallel": [call("thread_spawn", task=deep, name="deep"), call("thread_spawn", task=scn(call("bash", command="sleep 4")), name="other")]}, call("thread_wait"), say("lead is over"))
    main = scn({"parallel": [call("thread_spawn", task=lead, name="lead"), call("thread_spawn", task=scn(call("bash", command="sleep 4")), name="last")]}, call("thread_wait"), say("Everyone is back."))
    t = box.term(rows=40, cols=120)
    see = lambda pattern: t.wait_for(pattern, 10) or (_ for _ in ()).throw(AssertionError(f"no {pattern!r} in:\n{t.screen.text()}"))
    see(r"/help")
    t.send(main + ENTER)
    see(r"4 threads  ░+  0 of 4 .*\n├─◌ lead .*waiting for 2 threads.*\n│ ├─● deep .*Run sleep 4.*\n│ ╰─● other .*Run sleep 4.*\n╰─● last .*Run sleep 4")
    t.send(TAB)
    see(r"context  tools    time    cost\n +◆ main .*\n ❯ ├─◆ lead .*\n   │ ├─◆ deep .*\d+% +3 .*\n   │ ╰─◆ other .*\n   ╰─◆ last ")
    see(r"── lead ─[\s\S]*2 threads under it  2 not done")
    t.send(DOWN)
    see(r"── deep ─[\s\S]*• 3 tools  2 bash · 1 read *\n +✦ 1 skill  tidy *\n +▸ .* · trunk  github\.com/acme/shop")
    assert "secret" not in t.screen.text(), t.screen.text()
    t.send(TAB)
    see(r"\nEveryone is back\.")
    t.send("\x04")
    assert t.close() == 0, t.status
    saved = [json.loads(line) for name in glob.glob(box.root + "/**/threads/*.jsonl", recursive=True) for line in open(name) if '"toolCalls"' in line]
    assert any(r["name"] == "deep" and r["tools"] == "read 1,bash 2" and r["skills"] == "tidy" and r["contextTokens"] > 0 for r in saved), saved


def test_tui_board_models(box):
    """Each line of the board says which model a session uses and how much it thinks, while there is room."""
    thinking_models(box)
    task = scn(call("bash", command="sleep 4"), say("over"))
    main = scn({"parallel": [call("thread_spawn", task=task, name="deep", model="think-two:high"), call("thread_spawn", task=task, name="same")]}, call("thread_wait"), say("Back."))
    for cols in (120, 82, 50):
        t = box.term("--model", "think-one:low", cols=cols)
        assert t.wait_for(r"/help", 10), t.screen.text()
        t.send(main + ENTER)
        assert t.wait_for(r"2 threads .* 0 of 2", 10), t.screen.text()
        t.send(TAB)
        seen = r"main +think-one +low [\s\S]*deep +think-two +high [\s\S]*same +think-one +low " if cols > 60 else r"── deep ─[\s\S]*think-two +high"
        assert t.wait_for(seen, 5), t.screen.text()
        assert ("think-one" in t.screen.text()) == (cols > 60), t.screen.text()
        t.send(TAB + "\x1b", 0.3)
        t.send("\x03\x04")
        assert t.close() == 0, t.status


def test_tui_logo(box):
    """The logo at the start, and one line instead in a window without room for it."""
    for cols, rows, logo in ((100, 30, True), (60, 30, False), (100, 12, False)):
        t = box.term(cols=cols, rows=rows)
        assert t.wait_for(r"/help lists", 10), t.screen.text()
        text = t.screen.text()
        assert ("▀██▀▀██▀  pib " in text and " ██ ▄██▄  The coding agent for delusional engineers" in text) == logo, text
        assert ("◆ pib " in text) != logo, text
        t.send("\x04")
        assert t.close() == 0, t.status


def test_tui_many_threads(box):
    """Twenty threads that start together take seventeen lines of a tall window at most, and two when they end."""
    task = scn(call("bash", command="sleep 3"), say("fine"))
    main = scn({"parallel": [call("thread_spawn", task=task, name=f"job-{k}") for k in range(20)]}, call("thread_wait"), say("All of them."))
    t = box.term("--max-threads", "12", rows=60)
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send(main + ENTER)
    assert t.wait_for(r"20 threads  ░+  0 of 20 .*\n├─● job-0 [\s\S]*╰─… 5 more: 5 in the queue · Tab for the board", 10), t.screen.text()
    assert t.wait_for(r"\nAll of them\.", 20), t.screen.text()
    assert re.search(r"✓ 20 threads  20 of 20 .*\n╰─job-0  job-1  job-2  .*  \+\d+   Tab opens their reports *\n", t.screen.text()), t.screen.text()
    t.send("\x04")
    assert t.close() == 0, t.status


def test_tui_menu(box):
    box.write("docs/guide.md", "x")
    box.write("docs/other file.md", "x")
    box.write("src/guard.c", "x")
    ui = Ui(box)
    ui.do("/mo", r"❯ /model +choose the model")
    ui.do(TAB, r"▌ /model\n[\s\S]*mock/mock-model")
    ui.do(CTRL_C)
    ui.do("/se", r"▌ /se\n[\s\S]*❯ /session|❯ /settings")
    ui.do(ESC)
    assert "tokens and cost" not in ui.t.screen.text(12)
    ui.do("\x15/", r"\(1/4\d\)")
    ui.do(DOWN + DOWN + UP, r"❯ /go")
    ui.do(KEY["tui.select.pageDown"], r"\(7/4\d\)")
    ui.do(KEY["tui.select.pageUp"], r"❯ /go")
    # Enter runs what is selected.
    ui.do("\x15/hotk" + ENTER, r"In lists[\s\S]*In /tree")
    ui.do("/hotkeys\r", r"In /tree[\s\S]*In lists[\s\S]*In /tree")
    # Files, by their name.
    ui.do("see @gui", r"❯ ≡ docs/guide\.md")
    ui.do(ENTER, r"▌ see @docs/guide\.md\n")
    ui.do("and @other" + TAB, r'and @"docs/other file\.md"\n')
    ui.do(CTRL_C)
    ui.do("look docs/gu" + TAB, r"▌ look docs/guide\.md")
    ui.do(CTRL_C)
    ui.do("look do" + TAB, r"▌ look docs/\n[\s\S]*guide\.md[\s\S]*other file\.md")
    ui.do(ESC)
    ui.do(CTRL_C)
    ui.do("/trust y" + DOWN + ENTER, r"▌ /trust yes\n")
    ui.do(CTRL_C)
    # Words after the name of a command that isn't one are for nobody.
    ui.do("/nothing\r", r"Unknown command /nothing")
    ui.leave()


def test_tui_more_keys(box):
    """The keys that act on the session and on the screen."""
    folder = desk(box)
    ui = Ui(box)
    tool = call("bash", command="for i in 1 2 3 4 5 6 7 8 9; do echo line-$i; done")
    ui.do(scn(tool, say("counted")) + ENTER, r"counted\s*\n")
    assert "line-1\n" not in ui.t.screen.text()
    ui.do(KEY["app.tools.expand"], r"Tool output: expanded\n[\s\S]*│ line-1\n")
    ui.do(KEY["app.tools.expand"], r"Tool output: collapsed")
    ui.do(KEY["app.thinking.toggle"], r"Thinking blocks: hidden")
    ui.do(KEY["app.thinking.toggle"], r"Thinking blocks: visible")
    ui.do(KEY["app.message.copy"], r"Copied last agent message")
    assert read(folder, "copied") == "counted"
    # What waits comes back to the box, by a key or by stopping.
    ui.do(scn(call("bash", command="sleep 20"), say("never")) + ENTER, r"Run sleep 20")
    ui.do("more of this" + ENTER, r"❯ more of this *\n╰─main reads it at its next step · Alt\+Up takes it back")
    ui.do(KEY["app.message.dequeue"], r"Restored 1 queued message to editor[\s\S]*▌ more of this")
    ui.do("\x1b\r", r"❯ more of this *\n╰─main reads it when it ends")
    ui.do("typing")
    ui.do(ESC, r"▌ more of this\n▌\n▌ typing\n▌ mock/")
    ui.see(r"sleep 20  stopped")
    ui.do(CTRL_C)
    ui.do(KEY["app.message.dequeue"], r"No queued messages to restore")
    # A command of the user's stops too.
    ui.do("!echo began; sleep 20" + ENTER)
    ui.do(ESC, r"(?i)began|cancel|exit code")
    ui.do("!half")
    ui.do(ESC, r"\n▌ Ask for")
    # The clipboard: files, an image, a text.
    box.write("board", "files\n/tmp/a b.txt\n/tmp/c.txt", folder)
    ui.do(KEY["app.clipboard.pasteImage"], r"▌ /tmp/a b\.txt\n▌ /tmp/c\.txt")
    ui.do(CTRL_C + "!cat ")
    ui.do(KEY["app.clipboard.pasteImage"], r"▌ !cat '/tmp/a b\.txt' '/tmp/c\.txt'")
    ui.do(CTRL_C)
    box.write("board", "image", folder)
    ui.do(KEY["app.clipboard.pasteImage"], r"pib-clipboard-\w+\.png")
    ui.do(CTRL_C)
    # An editor of the user's own.
    editor = box.write("edit.sh", '#!/bin/sh\ntr a-z A-Z <"$2" >"$2.new" && mv "$2.new" "$2"; exit $1\n')
    os.chmod(editor, 0o755)
    settings(box, externalEditor=f"{editor} 0")
    ui.do("/reload\r", r"Read the settings")
    ui.do("make it loud" + KEY["app.editor.external"], r"▌ MAKE IT LOUD")
    settings(box, externalEditor=f"{editor} 3")
    ui.do(CTRL_C + "/reload\r", r"Read the settings[\s\S]*Read the settings")
    ui.do("stay" + KEY["app.editor.external"], r"ended with an error \(3\)[\s\S]*▌ stay\n")
    ui.do(CTRL_C)
    # A backslash before Enter is a new line, wherever the cursor is.
    ui.do("one\\\rtwo", r"▌ one\n▌ two")
    ui.leave()


def test_tui_bindings(box):
    """`keybindings.json` changes keys and says what is wrong in it."""
    box.write("keybindings.json", {"app.session.tree": "ctrl+y", "app.session.fork": "f1", "app.session.new": "f2", "app.session.resume": "f3",
                                   "tui.editor.historyPrevious": "f4", "tui.editor.historyNext": "f5", "tui.input.submit": ["ctrl+q"], "tui.input.newLine": "enter",
                                   "app.model.select": [], "app.nothing": "x"}, box.agent)
    ui = Ui(box)
    ui.see(r'there is no\s+action\s+"app\.nothing"')
    ui.do("one" + ENTER + "two\x11", r"noted:\s*one\s+two")
    assert last_messages(box) == ["one\ntwo"]
    ui.do("\x0c")
    assert "Model ─" not in ui.t.screen.text(12)
    ui.do("\x19", r"Session tree")
    ui.do(ESC)
    ui.do("\x1bOP", r"before one of your messages")
    ui.do(ESC)
    ui.do("draft\x1bOS", r"▌ one\n▌ two\n")
    ui.do("\x1b[15~", r"▌ draft\n")
    ui.do(CTRL_C + "\x1bOR", r"Sessions of this folder")
    ui.do(ESC)
    ui.do("\x1bOQ", r"New session")
    ui.leave()


def test_tui_suspend(box):
    """Ctrl+Z gives the terminal back, and `fg` brings pib to the screen again."""
    from vt import Term
    import e2e
    box.env.update(PS1="shell$ ", BASH_SILENCE_DEPRECATION_WARNING="1", TERM="xterm")
    t = Term(["/bin/bash", "--norc", "--noprofile", "-i"], env=box.env, cwd=box.work, rows=40, cols=110)
    assert t.wait_for(r"shell\$", 10), t.screen.text()
    t.send(f"'{e2e.PIB}' --no-threads\r")
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send("half a thought")
    t.send(KEY["app.suspend"], 0.3)
    assert t.wait_for(r"(?i)stopped[\s\S]*shell\$", 10), t.screen.text()
    t.send("echo in-$((1+1))-between\r")
    assert t.wait_for(r"in-2-between", 5), t.screen.text()
    t.send("fg\r", 0.3)
    assert t.wait_for(r"▌ half a thought", 5), t.screen.text()
    t.send(" and more\r")
    assert t.wait_for(r"noted:\s*half a thought and more", 8), t.screen.text()
    t.send(CTRL_D)
    t.send("exit\r")
    assert t.close() == 0, t.status


def test_tui_swarm_word(box):
    """The box says what the word will do before it is sent, and what pib adds to the message is never shown."""
    settings(box, effects=False)
    t = box.term()
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send("tidy up, swarm it 2")
    assert t.wait_for(r"swarm it · 2 agents · \S+ starts it", 5), t.screen.text()
    jobs = [{"name": n, "task": scn(call("bash", command="sleep 3"), say(f"{n} is tidy"))} for n in ("north", "south")]
    t.send(" " + scn(call("thread_swarm", agents=jobs), say("all is tidy")) + "\r")
    assert t.wait_for(r"swarm it  ░+  0 of 2 [\s\S]*● north ", 10) and t.wait_for(r"all is tidy\s*\n", 15), t.screen.text()
    assert "pib-swarm" not in t.screen.text() and "asks pib for" not in t.screen.text(), t.screen.text()
    t.send("/tree\r")
    assert t.wait_for(r"user: tidy up", 5) and "pib-swarm" not in t.screen.text(), t.screen.text()
    t.send("\x1b")
    assert t.wait_for(r"Ask for anything", 5), t.screen.text()
    t.send("zerg it\x1b[D")
    assert t.wait_for(r"zerg it · up to 48 agents", 5), t.screen.text()
    t.send("\x15\x0b")
    assert t.wait_for(r"Ask for anything", 5), t.screen.text()
    t.send("\x04")
    assert t.close() == 0, t.status


def test_tui_swarm_too_dear(box):
    """A swarm that doesn't fit in the limit stays in the box, with what to do about it."""
    t = box.term("--max-cost", "4000")
    assert t.wait_for(r"/help", 10), t.screen.text()
    t.send("swarm it 6 now")
    assert t.wait_for(r"6 agents would cost", 5), t.screen.text()
    t.send("\r")
    assert t.wait_for(r"Raise it with /max-cost 18\d+[\s\S]*swarm it 6 now", 5), t.screen.text()
    assert not box.mock.requests()
    t.send("\x15\x0b/max-cost 20000\r")
    assert t.wait_for(r"20000", 5), t.screen.text()
    t.send("swarm it 6 now")
    assert t.wait_for(r"6 agents, about \$15000", 5), t.screen.text()


test_tui_swarm_too_dear.sandbox = {"price": 0.1}
