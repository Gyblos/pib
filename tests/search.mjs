// Checks `grep`, `find` and `ls` against the real pi: the same calls in the same folders must give
// the same answer.
//
//   blood build pib.probe.main -o bin/pib-probe
//   node tests/search.mjs <node_modules with @earendil-works/pi-coding-agent> [how many]
//
// Both use the ripgrep and fd that the system has, or download them. BIN=<folder> gives them others.
import { spawn } from "node:child_process";
import { cpSync, existsSync, mkdirSync, mkdtempSync, realpathSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { createInterface } from "node:readline";

const root = realpathSync(mkdtempSync(join(tmpdir(), "pib search [x] ")));
const agent = join(root, "agent");
mkdirSync(join(agent, "bin"), { recursive: true });
if (process.env.BIN) for (const name of ["rg", "fd"]) cpSync(join(process.env.BIN, name), join(agent, "bin", name));
Object.assign(process.env, { PI_CODING_AGENT_DIR: agent, PIB_AGENT_DIR: agent });
const tools = join(resolve(process.argv[2] ?? "node_modules"), "@earendil-works/pi-coding-agent/dist/core/tools");
const total = Number(process.argv[3] ?? 400);
const { createTool } = await import(join(tools, "index.js"));

// Two folders with the same files: one is a repository and the other is not.
const FILES = {
  "a.txt": "one\ntwo\nthree\none more\n\nlast one", "windows.txt": "one\r\ntwo\r\none\rtwo\r\n", "no end.txt": "one",
  "src/main.ts": "const one = 1;\nfunction two() {}\n// (one) [two] a+b\n", "src/deep/x.ts": "one\n".repeat(150), "src/deep/y.TS": "ONE\nTwo\n",
  "src/.hidden/z.ts": "one hidden\n", "long.txt": `${"é".repeat(480)}one${"😀".repeat(40)}\nshort one\n`, "skipped/one.txt": "one\n", "skip.log": "one\n",
  "src/skip.log": "one\n", "src/kept.log": "one\n", ".gitignore": "skipped/\n*.log\n", "src/.gitignore": "!kept.log\n", "inner/.git/HEAD": "x\n", "inner/skip.log": "one\n",
  "many/big.txt": Array.from({ length: 1500 }, (_, i) => `${i} one ${"x".repeat(60)}`).join("\n"), "[odd] {name}/one*.txt": "one\n", "UPPER.MD": "One\n", "naïve/ñandú.txt": "one ñandú\n",
};
for (const place of ["repo", "plain"]) {
  for (const [path, text] of Object.entries(FILES)) {
    mkdirSync(dirname(join(root, place, path)), { recursive: true });
    writeFileSync(join(root, place, path), text);
  }
  writeFileSync(join(root, place, "latin.txt"), Buffer.from([0x6f, 0x6e, 0x65, 0x20, 0xe9, 0x0a]));
  mkdirSync(join(root, place, "empty"));
  mkdirSync(join(root, place, "crowd"));
  for (let i = 0; i < 620; i++) writeFileSync(join(root, place, "crowd", `file ${i}${"-long".repeat(i % 25)}`), "");
  for (const name of ["_a", "-b", "B", "b2", "b10", "Éa", "ez", ".c", "~d", "(e)", "ss", "ßa", "Ωmega", "日本", "z😀", "æon", "af", "a b", "a_b"]) writeFileSync(join(root, place, "naïve", name), "");
  symlinkSync("src", join(root, place, "link"));
  symlinkSync("nowhere", join(root, place, "broken"));
}
mkdirSync(join(root, "repo/.git"));

// The same calls every time, so that a failure can be looked at.
let seed = 11;
const random = (n) => (seed = (seed * 48271) % 2147483647) % n;
const pick = (list) => list[random(list.length)];
const PLACES = [undefined, undefined, ".", "src", "./src/", "src/deep/x.ts", "a.txt", "many/big.txt", "link", "broken", "missing", "empty", "crowd", "naïve", "[odd] {name}", "src/../src", "long.txt", "latin.txt", "windows.txt", ""];
const GLOBS = ["*.ts", "*.TS", "./src/*.ts", "src/**/*.ts", "**/*.ts", "**/deep/*", "!*.ts", "*.{ts,txt}", "one*", "SRC/*.ts", "*", "src/**", "skip.log", "*.log", "[", "deep/*.ts", ".*"];

function call() {
  const args = {}, tool = pick(["grep", "grep", "find", "find", "ls"]);
  const path = pick(PLACES);
  if (path !== undefined) args.path = path;
  if (tool === "grep") {
    args.pattern = pick(["one", "one", "two", "^one$", "(one)", "[two", "a+b", "ñ", "é", "nothing here", "o.e", "", "-x"]);
    if (!random(3)) args.glob = pick(GLOBS);
    if (!random(3)) args.ignoreCase = true;
    if (!random(4)) args.literal = true;
    if (!random(3)) args.context = pick([1, 2, 5, 0, -1, 1.5]);
  } else if (tool === "find") args.pattern = random(8) ? pick(GLOBS) : join(root, "repo", pick(GLOBS));
  if (!random(3)) args.limit = pick([1, 2, 5, 0, -3, 2.7, 40, 5000]);
  return { tool, cwd: join(root, pick(["repo", "plain"])), args };
}

const probe = spawn(resolve(process.env.PROBE ?? "bin/pib-probe"), { stdio: ["pipe", "pipe", "inherit"] });
const lines = createInterface({ input: probe.stdout })[Symbol.asyncIterator]();
async function ofPib({ tool, cwd, args }) {
  probe.stdin.write(`${JSON.stringify({ tool, cwd, arguments: JSON.stringify(args) })}\n`);
  return JSON.parse((await lines.next()).value);
}
async function ofPi({ tool, cwd, args }) {
  try {
    const { content, details } = await createTool(tool, cwd).execute("1", args);
    return { text: content[0].text, isError: false, details: details ?? {} };
  } catch (error) {
    return { text: error.message, isError: true, details: {} };
  }
}

/** What has to be equal. The two programs visit the files of a folder in any order. */
function essence({ tool, args }, { text, isError, details }) {
  const { truncation, ...rest } = details;
  const sizes = truncation && { by: truncation.truncatedBy, lines: truncation.totalLines, bytes: truncation.totalBytes };
  if (tool === "ls" || isError) return JSON.stringify({ text, isError, rest, sizes });
  const cut = text.lastIndexOf("\n\n[");
  let [found, notice] = cut < 0 ? [text, ""] : [text.slice(0, cut), text.slice(cut)];
  const some = notice && !/\.txt$|\.ts$/.test(args.path ?? "");
  const rows = found.split("\n").sort();
  // Of a cut answer, which files are in it depends on the order.
  if (some) {
    delete rest.linesTruncated;
    notice = notice.replace(". Some lines truncated to 500 chars. Use read tool to see full lines", "");
  }
  return JSON.stringify({ rows: some ? undefined : rows, count: some && (truncation || args.context > 0) ? undefined : rows.length, notice, isError, rest, sizes: some ? !!sizes : sizes });
}

let different = 0;
const kinds = {};
try {
  for (let i = 0; i < total; i++) {
    const one = call();
    const [pi, pib] = await Promise.all([ofPi(one), ofPib(one)]);
    kinds[`${one.tool} ${pi.isError ? "error" : "answer"}`] = (kinds[`${one.tool} ${pi.isError ? "error" : "answer"}`] ?? 0) + 1;
    if (essence(one, pi) === essence(one, pib)) continue;
    if (++different <= 5) console.log(`${JSON.stringify(one)}\n  pi:  ${essence(one, pi).slice(0, 600)}\n  pib: ${essence(one, pib).slice(0, 600)}`);
  }
} finally {
  probe.kill();
  rmSync(root, { recursive: true, force: true });
}
console.log(`${total} calls compared, ${different} different (${Object.entries(kinds).map(([k, n]) => `${n} ${k}`).join(", ")})`);
process.exit(different || !existsSync(tools) ? 1 : 0);
