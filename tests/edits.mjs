// Checks the `edit` tool against the real pi: made-up texts and edits must give the same file, the
// same diff and patch, or the same error.
//
//   blood build pib.probe.main -o bin/pib-probe
//   node tests/edits.mjs <node_modules with @earendil-works/pi-coding-agent> [how many]
import { spawn } from "node:child_process";
import { join, resolve } from "node:path";
import { createInterface } from "node:readline";

const pi = await import(join(resolve(process.argv[2] ?? "node_modules"), "@earendil-works/pi-coding-agent/dist/core/tools/edit-diff.js"));
const total = Number(process.argv[3] ?? 3000);

// The same texts every time, so that a failure can be looked at.
let seed = 7;
const random = (n) => (seed = (seed * 48271) % 2147483647) % n;
const pick = (list) => list[random(list.length)];
const WORDS = ["a", "b", "}", "", "return x;", "  indented", "\ttab", "naïve 😀", "trailing  ", "“quoted”", "x — y", "if (a) {"];

function text(lines) {
  const end = pick(["\n", "\n", "\n", "\r\n"]);
  // Some with many equal lines, where there are several ways to line them up.
  const words = random(3) ? WORDS : WORDS.slice(0, 4);
  const out = Array.from({ length: lines }, (_, i) => (random(4) ? pick(words) : `line ${i}`));
  return (random(12) ? "" : "\uFEFF") + out.join(end) + (random(5) ? end : "");
}

function edits(of) {
  const plain = pi.normalizeToLF(of.replace("\uFEFF", ""));
  return Array.from({ length: 1 + random(3) }, () => {
    const lines = plain.split("\n");
    const from = random(lines.length), count = 2 + random(random(6) ? 4 : 40);
    let oldText = lines.slice(from, from + count).join("\n");
    // By characters: half an emoji is not a text that JSON can carry to pib.
    if (!random(3)) oldText = [...oldText].slice(random(3), [...oldText].length - random(3)).join("");
    if (!random(8)) oldText = oldText.replace(/[“”]/g, '"').replace("—", "-");
    const changed = oldText.split("\n").flatMap((l) => pick([[l], [l], [`${l}!`], [], [l, pick(WORDS)]])).join("\n");
    return { oldText, newText: random(5) ? changed : text(random(4)) };
  });
}

function expected({ text: raw, edits }) {
  const bom = raw.startsWith("\uFEFF") ? "\uFEFF" : "";
  const content = raw.slice(bom.length);
  try {
    const { baseContent, newContent, replacements } = pi.applyEditsToNormalizedContent(pi.normalizeToLF(content), edits, "f.txt");
    const details = pi.generateEditDiff("f.txt", baseContent, newContent, replacements);
    return { text: bom + (content === baseContent ? newContent : pi.applyReplacementsToOriginal(content, replacements)), details };
  } catch (error) {
    return { error: error.message };
  }
}

const probe = spawn(new URL("../bin/pib-probe", import.meta.url).pathname, { stdio: ["pipe", "pipe", "inherit"] });
const answers = createInterface({ input: probe.stdout })[Symbol.asyncIterator]();
let wrong = 0, refused = 0;
for (let i = 0; i < total; i++) {
  const raw = text(1 + random(random(4) ? 12 : 200));
  const ask = { text: raw, edits: edits(raw) };
  probe.stdin.write(`${JSON.stringify(ask)}\n`);
  const got = JSON.parse((await answers.next()).value), want = expected(ask);
  if (want.error) refused++;
  const sorted = (v) => JSON.stringify(v, ["text", "error", "details", "diff", "patch", "firstChangedLine"]);
  if (sorted(got) === sorted(want)) continue;
  if (wrong++ < 3) console.log(`case ${i}`, JSON.stringify(ask), "\n  pi: ", sorted(want), "\n  pib:", sorted(got));
}
probe.stdin.end();
console.log(`${total} edits (${refused} refused by both), ${wrong} different`);
process.exit(wrong ? 1 : 0);
