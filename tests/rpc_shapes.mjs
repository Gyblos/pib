// Drives pi and pib over RPC with the same commands, against the scripted mock model, and collects
// the fields of everything they answer. tests/inventory.mjs compares the two.
import { spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";

const ROOT = dirname(dirname(fileURLToPath(import.meta.url)));
const PNG = "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAIAAACQkWg2AAABjklEQVR42g3LkQJAIQxA0XAYDodhOByG4XAYhuH99PeOn9Ya0ugNbVhjNGbDG9FYjd3IRjVO4zZeozVBhC6oYMIQpuBCCEvYQgolHOEKT/7QkU7vaMc6ozM73onO6uxOdqpzOrfz+h8UUbqiiilDmYoroSxlK6mUcpSrPP2DIUY31DBjGNNwI4xlbCONMo5xjWd/GMigD3RggzGYAx/EYA32IAc1OIM7eOMPE5n0iU5sMiZz4pOYrMme5KQmZ3Inb/7BEac76pgznOm4E85ytpNOOce5zvM/BBL0QAMLRjADDyJYwQ4yqOAEN3jxh4Us+kIXthiLufBFLNZiL3JRi7O4i7f+sJFN3+jGNmMzN76JzdrsTW5qczZ38/YfEkl6ooklI5mJJ5GsZCeZVHKSm7z8QyFFL7SwYhSz8CKKVewiiypOcYtXfzjIoR/0YIdxmAc/xGEd9iEPdTiHe3jnDxe59Ite7DIu8+KXuKzLvuSlLudyL+/+4SGP/tCHPcZjPvwRj/XYj3zU4zzu4z0+C0f4ARbfv+oAAAAASUVORK5CYII=";
const script = (...steps) => `<<SCN ${JSON.stringify({ steps, delay: 0 })} SCN>>`;
const slowly = (...steps) => `<<SCN ${JSON.stringify({ steps, delay: 30 })} SCN>>`;
const tool = (name, args) => ({ tool: name, args });

/** What tools and prompts put in there says nothing about the protocol. */
const OPAQUE = new Set(["sections", "toolsAdded", "arguments", "args", "thinkingLevelMap", "headers"]);

/** Fields whose value matters, not only its type. */
const EXACT = new Set(["type", "role", "thinkingLevel", "level", "modelId", "provider", "api", "stopReason", "rawStopReason", "reason", "source", "scope", "origin", "steeringMode", "followUpMode", "isError", "success", "cancelled", "aborted", "willRetry", "fromHook", "truncatedBy", "exitCode"]);

/** Every field of a value as "path: type". Items of a list share one path, told apart by role or type. */
function shape(value, path = "", out = new Set()) {
  if (Array.isArray(value)) for (const v of value) {
    const kind = v?.role ?? v?.type;
    shape(v, `${path}[${typeof kind === "string" ? kind : ""}]`, out);
  } else if (value && typeof value === "object") {
    for (const [k, v] of Object.entries(value)) {
      const at = path ? `${path}.${k}` : k;
      // The branches of a tree all look alike.
      if (OPAQUE.has(k)) out.add(`${at}: ${Array.isArray(v) ? "list" : "object"}`);
      else if (k === "children" && path.endsWith(".children[]")) shape(v, path.slice(0, -"[]".length), out);
      else if (EXACT.has(k) && typeof v !== "object") out.add(`${at}: ${JSON.stringify(v)}`);
      else shape(v, at, out);
    }
  } else out.add(`${path}: ${value === null ? "null" : typeof value}`);
  return out;
}

/** The scripted model; `bodies` is the file that gets every request. */
export async function startMock(bodies) {
  const mock = spawn("node", [join(ROOT, "bench/mock-llm.mjs"), "--port", "0", "--bodies", bodies, "--fail-summaries", "1"], { stdio: ["ignore", "pipe", "inherit"] });
  const port = await new Promise((done) => mock.stdout.once("data", (d) => done(Number(String(d).split(" ")[1]))));
  return { port, stop: () => mock.kill() };
}

/** A home, a configuration and a project with one of everything the two programs can load. */
export function sandbox(port, api = "openai-completions") {
  const root = mkdtempSync(join(tmpdir(), "pib-inventory-"));
  const write = (path, text) => {
    mkdirSync(dirname(join(root, path)), { recursive: true });
    writeFileSync(join(root, path), typeof text === "string" ? text : JSON.stringify(text));
  };
  const model = (id) => ({ id, name: id, reasoning: true, contextWindow: 200000, maxTokens: 8000, input: ["text", "image"], cost: { input: 1, output: 2, cacheRead: 0, cacheWrite: 0 } });
  const baseUrl = `http://127.0.0.1:${port}${api === "anthropic-messages" ? "" : "/v1"}`;
  write("agent/models.json", { providers: { mock: { baseUrl, api, apiKey: "k", models: [model("one"), model("two")], compat: { supportsMessageThreads: true } } } });
  write("agent/settings.json", { defaultProvider: "mock", defaultModel: "one", defaultTools: ["+grep", "+find", "+ls"], compaction: { keepRecentTokens: 1 }, retry: { baseDelayMs: 10 } });
  write("agent/prompts/greet.md", "---\ndescription: Greets\nargument-hint: <name>\n---\nHello $1");
  write("agent/skills/sums/SKILL.md", "---\nname: sums\ndescription: Adds numbers\n---\nAdd them.");
  write("work/AGENTS.md", "Be brief.");
  write("work/note.txt", "one\ntwo\n");
  write("home/.keep", "");
  const env = Object.fromEntries(Object.entries(process.env).filter(([k]) => !/^(PI_|PIB_)|API_KEY/.test(k)));
  Object.assign(env, { HOME: join(root, "home"), PIB_AGENT_DIR: join(root, "agent"), PI_CODING_AGENT_DIR: join(root, "agent"), PI_OFFLINE: "1" });
  return { root, work: join(root, "work"), env, remove: () => rmSync(root, { recursive: true, force: true }) };
}

class Client {
  constructor(program, box) {
    this.child = spawn(program, ["--mode", "rpc", "--approve"], { cwd: box.work, env: box.env, stdio: ["pipe", "pipe", "ignore"] });
    this.records = [];
    this.waiting = [];
    this.sent = 0;
    createInterface({ input: this.child.stdout }).on("line", (line) => {
      this.records.push(JSON.parse(line));
      this.waiting = this.waiting.filter((check) => !check());
    });
  }
  /** Waits for a record after `from` that `test` accepts; null after ten seconds. */
  wait(test, from) {
    return new Promise((done) => {
      const check = () => {
        const found = this.records.slice(from).find(test);
        if (found) { clearTimeout(timer); done(found); }
        return !!found;
      };
      const timer = setTimeout(() => done(null), 10_000);
      if (!check()) this.waiting.push(check);
    });
  }
  send(command) {
    const from = this.records.length;
    const id = String(++this.sent);
    this.child.stdin.write(`${JSON.stringify({ id, ...command })}\n`);
    return this.wait((r) => r.type === "response" && r.id === id, from);
  }
  event(type, from = 0) { return this.wait((r) => r.type === type, from); }
}

/** Runs the whole tour, with a model that speaks `api`, and returns { answers: {command: fields}, events: {type: fields}, order }. */
export async function tour(program, api = "openai-completions") {
  const bodies = join(mkdtempSync(join(tmpdir(), "pib-bodies-")), "bodies");
  const mock = await startMock(bodies);
  const box = sandbox(mock.port, api);
  const c = new Client(program, box);
  const answers = {};
  const note = (name, r) => {
    const { id, ...rest } = r ?? { timeout: true };
    answers[name] = new Set([...(answers[name] ?? []), ...shape(rest)]);
    if (r && !r.success) answers[name].add(`error text: ${r.error}`);
    return r;
  };
  const ask = async (command, name = command.type) => note(name, await c.send(command));
  const run = async (message, more = {}) => {
    const from = c.records.length;
    await ask({ type: "prompt", message, ...more });
    await c.event("agent_settled", from);
    // How often text and tool output arrive depends on the moment. pi keeps its prompt as a message.
    return c.records.slice(from).filter((r) => !["response", "message_update", "tool_execution_update"].includes(r.type) && r.message?.role !== "system").map((r) => r.type);
  };
  try {
    for (const type of ["get_state", "get_messages", "get_last_assistant_text", "get_session_stats", "get_available_models", "get_commands", "get_available_thinking_levels"]) await ask({ type }, `${type} at the start`);
    await ask({ type: "set_thinking_level", level: "low" });
    await ask({ type: "cycle_thinking_level" });
    await ask({ type: "set_model", provider: "mock", modelId: "two" });
    await ask({ type: "set_model", provider: "mock", modelId: "none" }, "set_model unknown");
    await ask({ type: "cycle_model" });
    const order = await run(script(tool("read", { path: "note.txt" }), { parallel: [tool("bash", { command: "echo hi; sleep 0.3; echo bye" }), tool("edit", { path: "note.txt", edits: [{ oldText: "two", newText: "three" }] }), tool("write", { path: "new.txt", content: "x" })] }, tool("read", { path: "missing.txt" }), { text: "All done." }));
    await run(script({ text: "Seen." }), { images: [{ type: "image", data: PNG, mimeType: "image/png" }] });
    await run("/greet Ada");
    await run(script({ status: 529, times: 3 }, { text: "Again." }));
    await ask({ type: "bash", command: "echo out; echo err >&2; exit 3" });
    await ask({ type: "bash", command: "seq 1 3000", excludeFromContext: true }, "bash with long output");
    const slow = c.send({ type: "bash", command: "echo waiting; sleep 20" });
    await new Promise((done) => setTimeout(done, 500));
    await ask({ type: "abort_bash" });
    note("bash aborted", await slow);
    for (const [type, more] of [["set_steering_mode", { mode: "all" }], ["set_follow_up_mode", { mode: "all" }]]) await ask({ type, ...more });
    await ask({ type: "get_state" });
    const working = c.records.length;
    await ask({ type: "prompt", message: slowly({ n: 200, size: 5 }) });
    await c.wait((r) => r.assistantMessageEvent?.type === "text_delta", working);
    await ask({ type: "prompt", message: "now" }, "prompt while working");
    await ask({ type: "steer", message: "left" });
    await ask({ type: "follow_up", message: "later" });
    await ask({ type: "prompt", message: "queued", streamingBehavior: "steer" }, "prompt queued");
    await ask({ type: "get_state" }, "get_state while working");
    await ask({ type: "clear_queue" });
    await ask({ type: "abort" });
    await ask({ type: "set_auto_retry", enabled: true });
    await ask({ type: "abort_retry" });
    await ask({ type: "set_session_name", name: "Tour" });
    await ask({ type: "set_session_name", name: " " }, "set_session_name empty");
    const file = (await ask({ type: "get_state" })).data.sessionFile;
    for (const type of ["get_messages", "get_last_assistant_text", "get_session_stats", "get_entries", "get_tree"]) await ask({ type });
    const forks = await ask({ type: "get_fork_messages" });
    await ask({ type: "get_entries", since: "nope" }, "get_entries after an unknown one");
    await ask({ type: "compact", customInstructions: "Be short." });
    await ask({ type: "get_entries" }, "get_entries after compacting");
    await ask({ type: "get_session_stats" }, "get_session_stats after compacting");
    await ask({ type: "set_auto_compaction", enabled: false });
    await ask({ type: "export_html" });
    await ask({ type: "fork", entryId: forks.data.messages[1]?.entryId });
    await ask({ type: "fork", entryId: "nope" }, "fork from an unknown entry");
    await ask({ type: "get_state" }, "get_state after a fork");
    await ask({ type: "clone" });
    await ask({ type: "set_model", provider: "mock", modelId: "two" });
    await ask({ type: "set_thinking_level", level: "high" });
    await ask({ type: "new_session" });
    await ask({ type: "get_state" }, "get_state in a new session");
    await ask({ type: "get_entries" }, "get_entries of a new session");
    await ask({ type: "switch_session", sessionPath: file });
    await ask({ type: "get_state" }, "get_state in the first session again");
    await ask({ type: "no_such_command" });
    const events = {};
    for (const { type, id, ...rest } of c.records) {
      if (type === "response") continue;
      const name = type === "message_update" ? `message_update ${rest.assistantMessageEvent.type}` : rest.message?.role ? `${type} ${rest.message.role}` : rest.toolName ? `${type} ${rest.toolName}` : type;
      events[name] = shape(rest, "", events[name]);
    }
    const root = new RegExp(`(/private)?${box.root}`, "g");
    const requests = readFileSync(bodies, "utf8").replace(root, "ROOT").trim().split("\n").map(JSON.parse);
    return { answers, events, order, requests };
  } finally {
    c.child.kill();
    mock.stop();
    box.remove();
    rmSync(dirname(bodies), { recursive: true, force: true });
  }
}

/** What pib answers and tells that pi doesn't ("+") and the other way round ("-"), a line each. */
export function differences(pi, pib) {
  const out = [];
  for (const part of ["answers", "events"]) for (const name of new Set([...Object.keys(pi[part]), ...Object.keys(pib[part])])) {
    const a = pi[part][name] ?? new Set(), b = pib[part][name] ?? new Set();
    for (const x of a) if (!b.has(x)) out.push(`- ${part} ${name} ${x}`);
    for (const x of b) if (!a.has(x)) out.push(`+ ${part} ${name} ${x}`);
  }
  const step = pi.order.findIndex((e, i) => e !== pib.order[i]);
  if (step >= 0 || pi.order.length !== pib.order.length) out.push(`order of events from number ${step}: ${pi.order.slice(step, step + 5).join(" ")} / ${pib.order.slice(step, step + 5).join(" ")}`);
  // The conversations themselves, without the prompt, which names the program.
  const sorted = (_, v) => (v && typeof v === "object" && !Array.isArray(v) ? Object.fromEntries(Object.entries(v).sort()) : v);
  const sent = (r) => JSON.stringify({ ...r, system: undefined, messages: r.messages.filter((m) => m.role !== "system" || m.output_config) }, sorted);
  for (let i = 0; i < Math.max(pi.requests.length, pib.requests.length); i++) {
    if (!pi.requests[i] || !pib.requests[i] || sent(pi.requests[i]) !== sent(pib.requests[i])) out.push(`request ${i + 1}`);
  }
  return out;
}
