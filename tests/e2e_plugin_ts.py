"""Plugins in TypeScript: that they work with Node, Bun and Deno, and that the user is told what is not in their file.
`e2e.py` runs these too. What needs a program that is not here is skipped."""
import json, os, shutil, subprocess

from e2e import call, results, say, scn
from e2e_plugins import EXAMPLES, allow, cache, in_terminal

# The first line that the documentation gives for each one.
RUNTIMES = {
    "node": "#!/usr/bin/env node",
    "bun": "#!/usr/bin/env -S bun --no-install --no-env-file --config=/dev/null",
    "deno": "#!/usr/bin/env -S deno run --no-remote --no-npm --allow-read=.",
}

STAYS = """
import { command, on, plugin, stay, tell, tool, type Tells } from "./pib.ts"

const greeting: Tells = { say: "it woke up" }
let asked: number = 0
plugin([
  stay(),
  on("session_start", () => { setTimeout(() => tell(greeting), 1) }),
  tool("times", "Says a text some times.", {
    text: { type: "string", description: "The text" },
    n: { type: "integer", description: "How many times", optional: true },
  }, async ({ args }) => {
    console.log("this is not for pib")
    asked++
    return { text: `${args.text.repeat(args.n ?? 1)} (${asked})`, note: `asked ${asked}` }
  }),
  command("broken", "Fails", () => { throw new Error("no luck today") }),
])
"""


def runtimes(test):
    """Those that are here. Node reads TypeScript by itself from 22.18 on."""
    found = {}
    for name, line in RUNTIMES.items():
        if not shutil.which(name) or name == "node" and subprocess.run(["node", "-p", "!!process.features.typescript"], capture_output=True, text=True).stdout != "true\n":
            print(f"skip {test} with {name}: it is not here, or too old", flush=True)
        else:
            found[name] = line
    return found


def typescript(box, name, line, code, folder=None):
    path = box.write(name, f"{line}\n{code}", folder or box.root)
    os.chmod(path, 0o755)
    return path


def test_plugins_ts_example(box):
    """The example does its work with each of them, whatever the folders around it say of modules or of Bun."""
    code = open(os.path.join(EXAMPLES, "package-manager.ts")).read().split("\n", 1)
    assert code[0] == RUNTIMES["node"], code[0]
    box.write("package.json", {"type": "commonjs"}, box.root)
    box.write("pnpm-lock.yaml", "")
    box.write("bunfig.toml", 'preload = ["./preload.ts"]')
    box.write("preload.ts", 'require("fs").writeFileSync("preloaded", "")')
    for name, line in runtimes("plugins_ts_example").items():
        box.write("plugins.json", {"plugins": []}, box.agent)
        allow(box, typescript(box, "package-manager.ts", line, code[1]))
        before = len(box.mock.requests())
        p = box.pib("-p", "--no-session", scn(call("bash", command="touch ran; false && npm install left"), call("bash", command="touch fine; echo pnpm install"), say("END")))
        assert p.stdout == "END\n" and p.stderr == "", (name, p)
        seen = results(box.mock.requests()[before:])
        assert "Blocked by the plugin package-manager: This project uses pnpm, not npm" in seen, (name, seen)
        assert not os.path.exists(os.path.join(box.work, "ran")) and os.path.exists(os.path.join(box.work, "fine")), name
        assert not os.path.exists(os.path.join(box.work, "preloaded")), f"{name} ran what the folder names"
        os.remove(os.path.join(box.work, "fine"))
    # Both kinds of modules, with TypeScript and without.
    imports, requires = 'import { writeSync } from "node:fs"\n', 'const { writeSync } = require("node:fs")\n'
    for name, code in (("one.js", imports), ("two.js", requires), ("three.ts", imports), ("four.ts", requires)):
        path = typescript(box, name, RUNTIMES["node"], code + 'writeSync(1, JSON.stringify({ offers: [{ kind: "tick" }] }))\n')
        assert "does something every 1 seconds" in box.pib("plugins", "check", path).stdout, name


def test_plugins_ts_stays(box):
    """One that stays keeps its variables, says things by itself, and an error is that of its question only."""
    for name, line in runtimes("plugins_ts_stays").items():
        box.write("plugins.json", {"plugins": []}, box.agent)
        allow(box, typescript(box, "times.ts", line, STAYS))
        before = len(box.mock.requests())
        steps = scn(call("times", text="ho", n=3), call("times", text="hey"), call("bash", command="sleep 0.3"), say("END"))
        p = box.pib("-p", "--mode", "json", steps)
        seen = results(box.mock.requests()[before:])
        assert "hohoho (1)" in seen and "hey (2)" in seen, (name, seen)
        assert "it woke up" in p.stdout, (name, p.stdout[-2000:])
        assert "asked 2" in json.dumps(box.sessions()), name
        p = box.pib("-p", "--no-session", "/broken", check=1)
        assert "The plugin times failed: no luck today" in p.stderr, (name, p)


def test_plugins_ts_allowed_before(box):
    """One that was allowed when the copy had no ending runs as it is, without being asked about again."""
    if "node" not in runtimes("plugins_ts_allowed_before"):
        return
    path = typescript(box, "old.ts", RUNTIMES["node"], """
process.stdin.on("data", (line) => {
  const offers = [{ kind: "tool_call", name: "bash" }]
  console.log(JSON.stringify(JSON.parse(line).event === "offers" ? { offers } : { block: "as before" }))
})
""")
    allow(box, path)
    # As it was left until now.
    place = os.path.join(box.agent, "plugin-cache", cache(box)[0])
    shutil.rmtree(place)
    os.makedirs(place)
    for name in ("program", "source"):
        shutil.copy(path, os.path.join(place, name))
    before = open(os.path.join(box.agent, "plugins.json")).read()
    box.pib("-p", "--no-session", scn(call("bash", command="touch ran"), say("END")))
    assert "Blocked by the plugin old: as before" in results(box.mock.requests()), results(box.mock.requests())
    assert os.listdir(box.work) == [] and open(os.path.join(box.agent, "plugins.json")).read() == before
    assert sorted(os.listdir(place)) == ["program", "source"]


def test_plugins_ts_outside(box):
    """What a plugin imports from outside its file is said before it runs, by `check`, and in the list."""
    line = '#!/usr/bin/env node\nimport "./pib.ts"\nimport type { A } from "only-types"\nimport "node:fs"\n'
    said = "imports npm:ms, ./second.ts: pib keeps and checks only this file, so that may be missing, or change after you allow it"
    path = typescript(box, "far.ts", line, 'require("fs").writeFileSync("ran", "")\nimport "npm:ms"; import "./second.ts"\n')
    shown, code = in_terminal(box, "plugins", "allow", path, typed="n\n")
    assert code == 1 and said in shown and "It stays out, and has not run" in shown, shown
    assert os.listdir(box.work) == [] and cache(box) == [], "it ran before the yes"
    if "node" not in runtimes("plugins_ts_outside"):
        return
    p = box.pib("plugins", "check", path, check=1)
    assert "it ended with code 1: Error [ERR_" in p.stderr and "It " + said in p.stderr, p
    # One that can run without them says it too, and one with nothing from outside says nothing.
    path = typescript(box, "far.ts", line, """import { command, plugin } from "./pib.ts"
plugin([command("far", "Goes far", async () => { await import("npm:ms"); await import("./second.ts") })])
""")
    assert "\n  " + said + "\n" in box.pib("plugins", "check", path).stdout
    allow(box, path)
    assert "\n  " + said + "\n" in box.pib("plugins").stdout
    assert "imports" not in box.pib("plugins", "check", os.path.join(EXAMPLES, "package-manager.ts")).stdout


def test_plugins_ts_types(box):
    """`pib plugins types` gives what a plugin imports. Beside one, for the editor, it is not a plugin."""
    types = box.pib("plugins", "types").stdout
    folder = os.path.join(box.work, ".pib", "plugins")
    box.write("pib.ts", types, folder)
    typescript(box, "mine.ts", RUNTIMES["node"], STAYS, folder)
    said = box.pib("plugins", "--approve").stdout
    assert "mine does not run" in said and "pib does not run" not in said, said
    if not shutil.which("tsc"):
        return print("skip the types of plugins_ts_types: no tsc found", flush=True)
    box.write("wrong.ts", """import { command, on, plugin, tool } from "./pib.ts"
plugin([
  // @ts-expect-error
  on("tool_calls", () => ({})),
  // @ts-expect-error
  on("tool_call", () => ({ blok: "no" })),
  // @ts-expect-error
  command("a", "b", () => ({ block: "no" })),
  // @ts-expect-error
  tool("t", "A", { n: { type: "integer", optional: true } }, ({ args }) => ({ text: String(args.n + 1) })),
])
""", folder)
    p = subprocess.run(["tsc", "--noEmit", "--strict", "--target", "esnext", "--module", "nodenext", "--allowImportingTsExtensions", "mine.ts", "wrong.ts"],
                       cwd=folder, env=box.env, capture_output=True, text=True)
    assert p.returncode == 0, p.stdout
