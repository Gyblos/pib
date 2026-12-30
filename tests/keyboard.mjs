// Checks the interface's parts against the real pi: the input box after random keys, the lines of
// `/tree` for random sessions, and the order in which lists put what fits a search.
//
//   blood build pib.probe.main -o bin/pib-probe
//   node tests/keyboard.mjs <node_modules with @earendil-works/pi-coding-agent> [how many]
import { spawn } from "node:child_process";
import { join, resolve } from "node:path";
import { createInterface } from "node:readline";

const pi = join(resolve(process.argv[2] ?? "node_modules"), "@earendil-works");
const tui = await import(join(pi, "pi-tui/dist/index.js"));
const { TreeSelectorComponent } = await import(join(pi, "pi-coding-agent/dist/modes/interactive/components/tree-selector.js"));
const { initTheme } = await import(join(pi, "pi-coding-agent/dist/modes/interactive/theme/theme.js"));
const { KeybindingsManager } = await import(join(pi, "pi-coding-agent/dist/core/keybindings.js"));
initTheme("dark");
tui.setKeybindings(new KeybindingsManager());
const total = Number(process.argv[3] ?? 2000);

let seed = 11;
const random = (n) => (seed = (seed * 48271) % 2147483647) % n;
const pick = (list) => list[random(list.length)];

const probe = spawn(new URL("../bin/pib-probe", import.meta.url).pathname, { stdio: ["pipe", "pipe", "inherit"] });
const answers = createInterface({ input: probe.stdout })[Symbol.asyncIterator]();
async function pib(ask) {
  probe.stdin.write(`${JSON.stringify(ask)}\n`);
  return JSON.parse((await answers.next()).value);
}

let wrong = 0;
function compare(what, ask, want, got) {
  if (JSON.stringify(want) === JSON.stringify(got)) return;
  if (wrong++ >= 4) return;
  const i = want.findIndex((line, k) => line !== got[k]);
  console.log(`${what}: ${JSON.stringify(ask).slice(0, 1500)}\n  at ${i}\n  pi:  ${JSON.stringify(want[i])}\n  pib: ${JSON.stringify(got[i])}`);
}

// ---- keys

const TYPED = ["a", "b", "x", "Z", " ", " ", ".", "-", "_", "(", ")", "/", "foo", "bar baz", "one.two", "naïve", "ñ", "é", "1.5", "it's", "a_b", "  "];
// Words of a language without spaces need a dictionary, which pib doesn't have.
const WIDE = ["日本", "漢字かな", "a", " ", "b c"];
const BY_WORDS = /\[1;[35]|\x1b[bfd\x7f]|\x17/;
const KEYS = [
  "\x1b[A", "\x1b[B", "\x1b[C", "\x1b[D", "\x1b[A", "\x1b[B", "\x1bOA", "\x1bOD", "\x02", "\x06", "\x1b[1;3D", "\x1b[1;5C", "\x1bb", "\x1bf", "\x01", "\x05", "\x1b[H", "\x1b[F",
  "\x1b[5~", "\x1b[6~", "\x7f", "\x7f", "\x1b[3~", "\x04", "\x17", "\x1b\x7f", "\x1bd", "\x15", "\x0b", "\x19", "\x19", "\x1by", "\x1f", "\x1f", "\n", "\n", "\x1b[13;2u", "\x1d", "\x1b\x1d", "\x1b[45;5u",
  "\x1b[97;5u", "\x1b[27;2;13~", "\x1b[32;2u", "\x1b[Z", "\x1b[1;2A", "\x1b[112;6u", "\x1bOP", "\x1b[15~",
];
const PASTES = ["short", "/tmp/file", "two\nlines", "tab\there", "x\n".repeat(11), "long ".repeat(230)];

// The names that pib gives to a key have to be names of it for pi: some keys have several.
function wrongName(typed, name) {
  const plain = typed.length === 1 && typed.charCodeAt(0) < 127;
  if (typed.startsWith("\x1b[200~") || !(typed.startsWith("\x1b") || plain)) return false;
  return name ? !tui.matchesKey(typed, name) : tui.parseKey(typed) !== undefined;
}

async function keys() {
  const width = 8 + random(40), rows = 10 + random(40);
  const editor = new tui.Editor({ terminal: { rows, columns: width }, requestRender() {} }, { borderColor: (s) => s, selectList: {} });
  editor.lastWidth = width;
  const history = random(2) ? ["older", "two\nlines", "newest message here"].slice(random(3)) : [];
  for (const text of history) editor.addToHistory(text);
  const list = [], want = [];
  let marks = false;
  const wide = !random(4);
  for (let i = 0; i < 10 + random(30); i++) {
    const kind = random(10);
    // pib counts columns of the screen, and not characters, when it moves up and down. And Backspace
    // is not a character to jump to.
    let typed = kind < 5 ? pick(wide ? WIDE : TYPED) : kind < 9 || random(3) ? pick(KEYS.filter((k) => !((marks || wide) && /\[[AB56]|OA|1;2A/.test(k)) && !(wide && BY_WORDS.test(k)))) : `\x1b[200~${pick(PASTES)}\x1b[201~`;
    if (typed === "\x7f" && list.at(-1)?.includes("\x1d")) typed = "a";
    if (typed.length > 200 || typed.includes("x\nx\n")) marks = true;
    list.push(typed);
    editor.handleInput(typed);
    const { line, col } = editor.getCursor();
    const lines = editor.getLines();
    const before = [...lines.slice(0, line), lines[line].slice(0, col)].join("\n");
    want.push(`${before}|${editor.getText().slice(before.length)}`);
  }
  const ask = { width, page: Math.max(5, Math.floor(rows * 0.3)), history, keys: list };
  const got = (await pib(ask)).after.map((line) => [line.slice(0, line.indexOf(" ")), line.slice(line.indexOf(" ") + 1)]);
  compare("keys", ask, want, got.map((g) => g[1]));
  got.forEach(([name], i) => wrongName(list[i], name) && compare("name of a key", list[i], [tui.parseKey(list[i])], [name]));
}

// ---- trees

const FILTERS = ["default", "no-tools", "user-only", "labeled-only", "all"];

function session() {
  const entries = [];
  const add = (entry) => entries.push({ id: `e${entries.length}`, timestamp: new Date(1.7e12 + entries.length * 1000).toISOString(), ...entry });
  const count = 1 + random(40);
  for (let i = 0; i < count; i++) {
    // Mostly one after the other, with some branches and few new starts.
    const parentId = i === 0 || !random(30) ? null : random(4) ? `e${i - 1}` : `e${random(i)}`;
    const text = pick(["fix the bug", "Look at\nthis", "ok", "a longer text about nothing"]);
    const kind = random(9);
    if (kind < 3) add({ type: "message", parentId, message: { role: "user", content: random(2) ? text : [{ type: "text", text }] } });
    else if (kind < 5) add({ type: "message", parentId, message: { role: "assistant", stopReason: "stop", content: [{ type: "text", text }] } });
    else if (kind === 5) add({ type: "message", parentId, message: { role: "assistant", stopReason: pick(["toolUse", "aborted", "error"]), content: [], ...(random(2) ? { errorMessage: "it broke" } : {}) } });
    else if (kind === 6) add({ type: "message", parentId, message: { role: "toolResult", toolName: "bash", toolCallId: "none", content: [] } });
    else if (kind === 7) add(pick([{ type: "model_change", parentId, provider: "p", modelId: "m" }, { type: "session_info", parentId, name: "title" }, { type: "thinking_level_change", parentId, thinkingLevel: "high" }]));
    else add(random(2) ? { type: "compaction", parentId, tokensBefore: 12345, summary: "all" } : { type: "label", parentId, targetId: i ? `e${random(i)}` : "none", label: "mark" });
  }
  return entries;
}

async function tree() {
  const entries = session();
  const leafId = `e${random(4) ? entries.length - 1 : random(entries.length)}`;
  const nodes = new Map(entries.map((entry) => [entry.id, { entry, children: [] }]));
  const roots = [];
  for (const node of nodes.values()) (nodes.get(node.entry.parentId)?.children ?? roots).push(node);
  for (const e of entries) if (e.type === "label" && nodes.has(e.targetId)) nodes.get(e.targetId).label = e.label;
  const filter = pick(FILTERS), search = pick(["", "", "", "fix", "user a", "nothing"]);
  const list = new TreeSelectorComponent(roots, leafId, 1000, () => {}, () => {}, undefined, undefined, filter).getTreeList();
  list.searchQuery = search;
  list.applyFilter();
  const folds = Array.from({ length: random(4) }, () => `${pick(["-", "+"])}${random(50)}`);
  for (const fold of folds) {
    if (!list.filteredNodes.length) break;
    list.selectedIndex = Number(fold.slice(1)) % list.filteredNodes.length;
    list.handleInput(fold[0] === "-" ? "\x1b[1;3D" : "\x1b[1;3C");
  }
  const want = list.filteredNodes.length ? list.render(400).slice(0, -1).map((l) => tui.stripTerminalSequences(l).slice(2).trimEnd()) : [];
  const ask = { entries, leafId, filter, search, folds };
  compare("tree", ask, want, (await pib(ask)).lines.map((l) => l.trimEnd()));
}

// ---- searches

const NAMES = ["anthropic", "claude", "opus", "sonnet", "5", "5-6", "4.8", "openrouter", "gpt", "mini", "Main", "test", "src", "tui.blood", "x"];

async function search() {
  const texts = Array.from({ length: 1 + random(30) }, () => Array.from({ length: 1 + random(4) }, () => pick(NAMES)).join(pick(["/", "-", " ", ""])));
  const query = Array.from({ length: 1 + random(2) }, () => (random(3) ? pick(NAMES).slice(0, 1 + random(5)) : pick(["opus55", "55opus", "cla", "OP", "s5", "ts"]))).join(pick([" ", "/", ""]));
  const want = tui.fuzzyFilter(texts.map((text, i) => ({ text, i })), query, (item) => item.text).map((item) => item.i);
  const { order } = await pib({ query, texts });
  // Equal scores can differ in their last decimals, which changes their order.
  const points = (i) => query.split(/[\s/]+/).filter(Boolean).reduce((sum, word) => sum + tui.fuzzyMatch(word, texts[i]).score, 0).toFixed(6);
  if (order.length === want.length && order.every((i, k) => points(i) === points(want[k]))) return;
  compare("search", { query, texts }, want, order);
}

for (let i = 0; i < total; i++) await keys();
for (let i = 0; i < total; i++) await tree();
for (let i = 0; i < total; i++) await search();
probe.stdin.end();
console.log(`${total} texts typed, ${total} trees and ${total} searches: ${wrong} different`);
process.exit(wrong ? 1 : 0);
