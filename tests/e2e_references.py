"""What the user keeps at hand from outside of a project. `e2e.py` runs these too."""
import json, os, re, subprocess

from e2e import call, say, scn
from e2e_tui import CTRL_C, CTRL_D, DOWN, ENTER, ESC, TAB, Ui, drop, read

CTRL_N, LEFT, RIGHT = "\x0e", "\x1b[D", "\x1b[C"


def outside(box):
    """A project in git, and a folder and a file that are not in it."""
    home = os.path.join(box.root, "home")
    design, pay = os.path.join(home, "gyblos-design"), box.write("payments.md", "# Pay\n", os.path.join(home, "docs"))
    box.write("Button.tsx", "x\n", design), box.write("tokens/colors.css", "red\n", design)
    box.write("src/a.ts", "x\n"), box.write("README.md", "x\n")
    for line in ("init -q -b main", "add .", "-c user.name=a -c user.email=a@a.invalid commit -qm first"):
        subprocess.run(["git", *line.split()], cwd=box.work, env=box.env, check=True)
    return design, pay


def kept(box):
    path = os.path.join(box.agent, "references.json")
    return json.loads(read(path))["projects"] if os.path.exists(path) else []


def test_references_drop(box):
    """A folder from outside asks once whether to keep it. It is then first in `@`, and the main session hears of it."""
    design, _ = outside(box)
    ui = Ui(box)
    ui.do("make it like " + drop(design), r"Keep ~/gyblos-design as a reference of this project\?[\s\S]*\n  Name +Gyblos design\n❯ When to use it\s[\s\S]*Enter saves it · Esc uses it only in this message")
    ui.do("colors, buttons and screens" + ENTER, r"Kept Gyblos design[\s\S]*▌ make it like ▸ gyblos-design/")
    here = os.path.realpath(box.work)
    assert kept(box) == [{"folder": here, "references": [{"name": "Gyblos design", "path": design, "use": "colors, buttons and screens"}]}], kept(box)
    assert os.stat(os.path.join(box.agent, "references.json")).st_mode & 0o77 == 0, "others can read it"
    ui.do("now" + ENTER, r"noted: make it like")
    body = open(box.mock.raw).read().splitlines()[-1]
    assert f"Gyblos design: {design} (colors, buttons and screens)" in body, body[-1500:]
    assert "<pib-" not in ui.t.screen.text() and "saved a reference" not in ui.t.screen.text(), ui.t.screen.text()
    # It is known now, and so is what it has.
    ui.do(drop(design), r"▌ ▸ gyblos-design/")
    ui.do(CTRL_C + drop(os.path.join(design, "tokens")), r"▌ ▸ tokens/")
    ui.do(CTRL_C + "the pay button @", r"\n  References\n❯ ▸ Gyblos design +~/gyblos-design   colors, buttons and screens\n  Here\n  ▸ src/ +1 file\n  ≡ README\.md +2B\n[\s\S]*→ opens it · Enter puts it in · 1/3")
    ui.do(RIGHT, r"▌ the pay button @~/gyblos-design/\n[\s\S]*\n  ~ › gyblos-design\n❯ ▸ tokens/[\s\S]*Button\.tsx")
    ui.do(LEFT, r"▌ the pay button @\n[\s\S]*\n❯ ▸ Gyblos design")
    ui.do("gyb", r"▌ the pay button @gyb\n[\s\S]*\n  References\n❯ ▸ Gyblos design")
    ui.do(ENTER + "ok", r"▌ the pay button @~/gyblos-design ok\n")
    ui.do(CTRL_C)
    ui.leave()


def test_references_ask_once(box):
    """Who says no is not asked again, nor for what is in the project or has it inside."""
    design, pay = outside(box)
    ui = Ui(box)
    ui.do(drop(design), r"as a reference of this project\?")
    ui.do(ESC, r"▌ ▸ gyblos-design/")
    assert kept(box) == [{"folder": os.path.realpath(box.work), "references": [], "refused": [design]}], kept(box)
    for path, shown in ((design, r"▸ gyblos-design/"), (os.path.join(box.work, "src"), r"▸ src/"), (os.path.dirname(box.work), r"▸ \S+/"), (pay, r"payments\.md"), (os.path.join(box.root, "home"), r"▸ home/")):
        ui.do(CTRL_C + drop(path), rf"▌ {shown}" if "payments" not in shown else shown)
        assert "as a reference" not in ui.t.screen.text(), (path, ui.t.screen.text())
    ui.do(CTRL_C + "@", r"▸ src/")
    assert "References" not in ui.t.screen.text(8), ui.t.screen.text(8)
    ui.do(CTRL_C)
    ui.leave()


def test_references_list(box):
    """`/references` adds, changes and takes off, and says what is not there any more. Nothing of it touches a file."""
    design, pay = outside(box)
    old = os.path.join(box.root, "home", "shop-v1")
    os.makedirs(old)
    ui = Ui(box)
    ui.do("/references" + ENTER, r"References of work[\s\S]*Nothing here yet\n  Ctrl\+N adds one, or drop a folder on the box")
    ui.do(CTRL_N, r"New reference of work[\s\S]*\n❯ Folder or file")
    ui.do(ENTER * 3, r"Write the folder or the file to keep")
    ui.do("~/doc" + TAB + "pay" + TAB, r"\n❯ Folder or file  ~/docs/payments\.md\n")
    ui.do(ENTER, r"\n❯ Name +Payments\n")
    ui.do(ENTER + "anything about charges" + ENTER, r"❯ Payments +~/docs/payments\.md +anything about charges\n  \(1/1\) Enter changes it · Ctrl\+N adds one · Ctrl\+D takes it off, and deletes no file")
    # One is dropped on the field, and one name is for one thing.
    ui.do(CTRL_N + drop(old), r"\n❯ Folder or file  ~/shop-v1\n")
    ui.do(ENTER + "\x15payments" + ENTER * 2, r"There is already one called Payments")
    ui.do(DOWN + DOWN + "\x15Old API" + ENTER * 2, r"  Payments +[^\n]*\n❯ Old API +~/shop-v1")
    ui.do(ENTER, r"Change Old API[\s\S]*\n❯ When to use it\s")
    ui.do("never" + ENTER, r"❯ Old API +~/shop-v1 +never\n")
    ui.do(ESC, r"▌ Ask for anything")
    os.rmdir(old)
    ui.do("/references" + ENTER, r"Old API +~/shop-v1 +not there any more\n")
    ui.do(DOWN + CTRL_D, r"❯ Payments [^\n]*\n  \(1/1\)[\s\S]*Took Old API off\. Its files are where they were")
    ui.do(ENTER, r"Change Payments")
    ui.do(ESC, r"References of work[\s\S]*❯ Payments")
    ui.do(CTRL_D, r"Nothing here yet")
    ui.do(ESC, r"▌ Ask for anything")
    assert os.path.exists(pay) and kept(box) == [], kept(box)
    ui.leave()
    # What is damaged is left as it is.
    path = box.write("references.json", "[1", box.agent)
    ui = Ui(box)
    ui.do("/references" + ENTER, r"references\.js\s*on is damaged\. Fix or remove it")
    ui.do(drop(design), r"▌ ▸ gyblos-design/")
    assert read(path) == "[1" and "as a reference" not in ui.t.screen.text()
    ui.do(CTRL_C)
    ui.leave()


def test_references_told(box):
    """The model knows of them without a word of the user, and so do the threads, in a worktree too. Not with --no-context-files."""
    design, pay = outside(box)
    here = os.path.realpath(box.work)
    box.write("references.json", json.dumps({"projects": [
        {"folder": here, "references": [{"name": "Design", "path": design, "use": "colors"}, {"name": "Pay", "path": pay}, {"name": "Gone", "path": "/not/there"}]},
        {"folder": "/elsewhere", "references": [{"name": "Other", "path": design}]}]}), box.agent)
    section = f"References of this project. Read one when its use fits the task.\\n- Design: {design} (colors)\\n- Pay: {pay}\\n</references>"
    out = box.pib("--threads", "-p", scn(call("thread_spawn", task="look " + scn(say("Seen.")), name="t", worktree=True), call("thread_wait"), say("END")))
    bodies = open(box.mock.raw).read().splitlines()
    assert len(bodies) >= 3 and all(section in b for b in bodies), (out, [section in b for b in bodies], bodies[0][-2500:])
    assert any("worktrees/" in b for b in bodies), "no thread in a worktree"
    box.pib("-p", "--no-context-files", "hello")
    last = open(box.mock.raw).read().splitlines()[-1]
    assert "References of this project" not in last
