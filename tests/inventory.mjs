// Everything pi offers, against what pib has.
//
// usage: node tests/inventory.mjs NODE_MODULES [--write] [--list]
//
// It reads pi's own lists (options, commands, tools, settings, keys, RPC, environment variables and
// pages of documentation) and asks pib for each one. It also has the same RPC conversation with both
// and compares the fields of every answer and event. Whatever pib lacks or does differently has to
// be in tests/inventory.json, which is where the lists of docs/pi-compatibility.md come from. It
// fails when something is missing and not noted, noted and not missing, or ported and not in any
// test.
//
// --write updates the documentation, --list prints every item and what we know about it.
import { execFile } from "node:child_process";
import { existsSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { differences, tour } from "./rpc_shapes.mjs";

const ROOT = dirname(dirname(fileURLToPath(import.meta.url)));
const modules = process.argv[2];
if (!modules || !existsSync(join(modules, "@earendil-works"))) {
  console.error("usage: node tests/inventory.mjs NODE_MODULES [--write] [--list]");
  process.exit(2);
}
const PI = resolve(modules, "@earendil-works/pi-coding-agent");
const PIB = resolve(process.env.PIB ?? join(ROOT, "bin/pib"));
const read = (...path) => readFileSync(join(...path), "utf8");
const all = (text, pattern) => [...new Set([...text.matchAll(pattern)].map((m) => m[1]))];
const load = (path) => import(pathToFileURL(join(PI, "dist", path)));

// ---- What pi has

/** The settings a JSON schema describes, as dotted paths. */
function fields(schema, node, path = "", out = new Set()) {
  if (node.$ref) node = schema.$defs[node.$ref.split("/").pop()];
  const inner = [...(node.anyOf ?? []), ...(node.allOf ?? []), ...(node.oneOf ?? [])];
  for (const n of inner) fields(schema, n, path, out);
  for (const n of Object.values(node.patternProperties ?? {})) fields(schema, n, path && `${path}.*`, out);
  if (typeof node.additionalProperties === "object") fields(schema, node.additionalProperties, `${path}.*`, out);
  if (node.items) fields(schema, node.items, path, out);
  for (const [name, n] of Object.entries(node.properties ?? {})) {
    if (name === "$schema" || n.deprecated) continue;
    const before = out.size;
    const here = path ? `${path}.${name}` : name;
    fields(schema, n, here, out);
    if (out.size === before) out.add(here);
  }
  return out;
}
const schema = (name) => {
  const s = JSON.parse(read(PI, "schemas", `${name}.schema.json`));
  return [...fields(s, s)];
};
const types = (file, from, to) => {
  const text = read(PI, file);
  return all(text.slice(text.indexOf(from), to ? text.indexOf(to) : undefined), /\btype: "(\w+)"/g);
};
const extensions = readdirSync(join(PI, "dist/extensions"), { recursive: true })
  .filter((f) => f.endsWith(".js"))
  .map((f) => read(PI, "dist/extensions", f))
  .join("\n");

const { BUILTIN_SLASH_COMMANDS } = await load("core/slash-commands.js");
const { allToolNames, createToolDefinition } = await load("core/tools/index.js");
const piTools = Object.fromEntries([...allToolNames].map((n) => [n, createToolDefinition(n, ROOT)]));

const pi = {
  flags: all(read(PI, "dist/cli/args.js"), /arg === "(-[^"]+)"/g).filter((f) => f !== "--"),
  subcommands: [
    ...all(read(PI, "dist/package-manager-cli.js"), /case "([a-z]+)"/g),
    ...all(read(PI, "dist/main.js"), /args\[0\] === "([a-z]+)"/g),
  ],
  commands: [...BUILTIN_SLASH_COMMANDS.map((c) => c.name), ...all(extensions, /registerCommand\("([\w-]+)"/g)].map((c) => `/${c}`),
  tools: [...allToolNames],
  settings: schema("settings"),
  models: schema("models"),
  keys: schema("keybindings"),
  rpc: types("dist/modes/rpc/rpc-types.d.ts", "RpcCommand", "RpcSlashCommand"),
  events: [
    ...types("dist/core/agent-session.d.ts", "AgentSessionEvent"),
    ...types("../pi-agent-core/dist/types.d.ts", "AgentEvent"),
  ],
  entries: types("dist/core/session-manager.d.ts", "SessionHeader"),
  environment: all(read(PI, "docs/environment-variables.md"), /`((?:PI_|OSC|AI_)[A-Z0-9_]+|VISUAL|EDITOR|HTTPS?_PROXY)\b/g),
  docs: readdirSync(join(PI, "docs")).filter((f) => f.endsWith(".md")),
};
for (const k in pi) pi[k] = [...new Set(pi[k])];

// ---- What pib has

const sources = readdirSync(join(ROOT, "src")).filter((f) => f.endsWith(".blood")).map((f) => read(ROOT, "src", f)).join("\n");
const tests = ["e2e.py", "e2e_tui.py", "e2e_login.py", "e2e_mcp.py", "rpc_shapes.mjs", "providers.mjs", "parity.py"].map((f) => read(ROOT, "tests", f)).join("\n");
const settingsCode = read(ROOT, "src/config.blood").split("fn load_settings")[1].split("fn load_config")[0];
const quoted = (text, word) => text.includes(`"${word}"`) || text.includes(`\\"${word}\\"`);
const empty = mkdtempSync(join(tmpdir(), "pib-inventory-"));
const run = (...args) =>
  new Promise((done) => {
    const env = { ...process.env, HOME: empty, PIB_AGENT_DIR: join(empty, "agent") };
    execFile(PIB, args, { env, cwd: empty, timeout: 10_000 }, (error, out, err) => done(out + err));
  });

/** The items of a list that pib has. */
const has = {
  // `--help` comes last, so that nothing starts and an unknown option is refused first.
  flags: async (all) => {
    const texts = await Promise.all(all.map((f) => run(f, "1", "--help")));
    return all.filter((_, i) => !/unknown option/i.test(texts[i]));
  },
  subcommands: async (all) => all.filter((s) => [`words[0] == "${s}"`, `if ${s}_arguments(`].some((t) => read(ROOT, "src/main.blood").includes(t))),
  commands: async (all) => all.filter((c) => read(ROOT, "src/tui_commands.blood").includes(`command == "${c}"`)),
  tools: async (all) => all.filter((t) => read(ROOT, "src/setup.blood").includes(`${t}_spec()`)),
  settings: async (all) => all.filter((s) => s.split(".").filter((p) => p !== "*").every((p) => quoted(settingsCode, p))),
  // The routing fields go to the provider as they are. "oauth" is in the code as a kind of account of
  // `auth.json`, which is not this field.
  models: async (all) => all.filter((m) => m !== "providers.*.oauth" && m.split(".").slice(2, m.includes("Routing.") ? m.split(".").findIndex((p) => p.endsWith("Routing")) + 1 : undefined).filter((p) => p !== "*").every((p) => quoted(sources, p))),
  keys: async (all) => all.filter((k) => quoted(tests, k)),
  rpc: async (all) => all.filter((c) => read(ROOT, "src/rpc.blood").includes(`kind == "${c}"`)),
  events: async (all) => all.filter((e) => quoted(read(ROOT, "src/events.blood") + read(ROOT, "src/rpc.blood"), e)),
  entries: async (all) => all.filter((e) => quoted(read(ROOT, "src/session.blood"), e)),
  environment: async (all) => all.filter((e) => quoted(sources, e)),
  // A page is ported when nothing in the ledger says otherwise.
  docs: async (all) => all.filter((d) => !ledger.some((g) => g.items.includes(`docs:${d}`))),
};
/** Whether some test uses an item. The conversation over RPC counts for what pi showed in it. */
const last = (item) => item.split(".").pop();
const tested = {
  flags: (f) => !f.startsWith("--") || quoted(tests, f),
  commands: (c) => tests.includes(`"${c}`),
  tools: (t) => quoted(tests, t),
  settings: (s) => quoted(tests, last(s)) || tests.includes(` ${last(s)}: `) || new RegExp(`settings\\(.*[ (]${last(s)}=|run\\(${last(s)}=|shown\\(.*${last(s)}=`).test(tests),
  rpc: (c) => quoted(tests, c),
  events: (e) => quoted(tests, e) || Object.keys(shapes[0][0].events).some((name) => name.split(" ")[0] === e),
  entries: (e) => quoted(tests, e),
  environment: (v) => tests.includes(v),
};

// ---- The comparison

const LEDGER = join(ROOT, "tests/inventory.json");
const ledger = JSON.parse(readFileSync(LEDGER, "utf8"));
const matcher = (pattern) => new RegExp(`^${pattern.split("*").map((p) => p.replace(/[.+?^${}()|[\]\\]/g, "\\$&")).join(".*")}$`);
const notes = ledger.flatMap((group) => group.items.map((item) => ({ item, group, test: matcher(item), used: false })));
/** Whether the ledger has it. A note counts as used only when it is about something missing. */
const noted = (item) => {
  const found = notes.filter((n) => n.test.test(item));
  for (const n of found) n.used = true;
  return found[0];
};

const [mine, shapes] = await Promise.all([
  Promise.all(Object.keys(pi).map(async (k) => [k, await has[k](pi[k])])).then(Object.fromEntries),
  Promise.all(["openai-completions", "anthropic-messages"].map((api) => Promise.all([tour(resolve(modules, ".bin/pi"), api), tour(PIB, api)]))),
]);
rmSync(empty, { recursive: true, force: true });

const problems = [];
const rows = [];
for (const [kind, items] of Object.entries(pi)) {
  for (const item of items) {
    const ported = mine[kind].includes(item);
    const name = `${kind}:${item}`;
    if (!ported) {
      const note = noted(name);
      rows.push([name, note ? note.group.status : "MISSING"]);
      if (!note) problems.push(`missing and not noted: ${name}`);
    } else if (notes.some((n) => n.item === name)) {
      problems.push(`noted as missing, but pib has it: ${name}`);
      noted(name);
    } else if (!(tested[kind]?.(item) ?? true)) {
      rows.push([name, "UNTESTED"]);
      problems.push(`ported, but in no test: ${name}`);
    } else rows.push([name, "ported"]);
  }
}
for (const difference of new Set(shapes.flatMap((pair) => differences(...pair)))) {
  const note = noted(`rpc fields:${difference}`);
  rows.push([`rpc fields:${difference}`, note ? note.group.status : "DIFFERENT"]);
  if (!note) problems.push(`different from pi and not noted: rpc fields:${difference}`);
}
for (const n of notes) if (!n.used) problems.push(`noted, but pi has no such thing or there is no difference: ${n.item}`);

// ---- The documentation

const DOC = join(ROOT, "docs/pi-compatibility.md");
const START = "<!-- From tests/inventory.json: node tests/inventory.mjs NODE_MODULES --write -->\n";
const END = "<!-- End of the generated part -->\n";
const section = (title, status) => `## ${title}\n\n${ledger.filter((g) => g.status === status).map((g) => `- **${g.title}**: ${g.text}\n`).join("")}`;
const generated = `${START}\n${[section("Not ported yet", "later"), section("Not planned", "never"), section("Different on purpose", "different")].join("\n")}\n${END}`;
const page = readFileSync(DOC, "utf8");
const at = page.indexOf(START);
const updated = at < 0 ? `${page.trimEnd()}\n\n${generated}` : page.slice(0, at) + generated + page.slice(page.indexOf(END) + END.length);
if (updated !== page) {
  if (process.argv.includes("--write")) writeFileSync(DOC, updated);
  else problems.push("docs/pi-compatibility.md is out of date: run this with --write");
}

if (process.argv.includes("--list")) for (const [name, status] of rows) console.log(`${status.padEnd(9)} ${name}`);
for (const p of problems) console.log(p);
const count = (status) => rows.filter((r) => r[1] === status).length;
console.log(`${rows.length} things in pi: ${count("ported")} ported, ${count("later")} for later, ${count("never")} not planned, ${count("different")} different on purpose; ${problems.length} problems`);
process.exit(problems.length ? 1 : 0);
