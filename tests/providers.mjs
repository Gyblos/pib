// Checks pib against the real pi: for every model of every provider, both build the request for
// the same conversations and read the same replies, and any difference that is not listed in
// KNOWN is a failure. Nothing leaves this machine.
//
//   blood build pib.probe.main -o bin/pib-probe
//   node tests/providers.mjs <node_modules with @earendil-works/pi-ai> [provider] [--show]
import { spawn } from "node:child_process";
import { createHash, createHmac, generateKeyPairSync, verify } from "node:crypto";
import { mkdtempSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { createInterface } from "node:readline";

const args = process.argv.slice(2).filter((a) => !a.startsWith("--"));
const show = process.argv.includes("--show");
/** Every conversation at every level, which takes some minutes. */
const all = process.argv.includes("--all");
const root = resolve(args[0] ?? "node_modules");
const only = args[1];
const dist = join(root, "@earendil-works/pi-ai/dist");

const { builtinModels, builtinProviders } = await import(join(dist, "providers/all.js"));
const { normalizeContext } = await import(join(dist, "utils/transcript.js"));
const { clampThinkingLevel, getSupportedThinkingLevels } = await import(join(dist, "models.js"));

// --- Accounts, all of them made up -----------------------------------------------------------

const home = mkdtempSync(join(tmpdir(), "pib-providers-"));
const env = { PATH: process.env.PATH, HOME: home, PIB_AGENT_DIR: join(home, ".pib"), AWS_BEDROCK_FORCE_HTTP1: "1" };
for (const name of `ANTHROPIC_API_KEY OPENAI_API_KEY GEMINI_API_KEY OPENROUTER_API_KEY AWS_BEARER_TOKEN_BEDROCK GOOGLE_CLOUD_API_KEY
  AZURE_OPENAI_API_KEY MISTRAL_API_KEY XAI_API_KEY DEEPSEEK_API_KEY GROQ_API_KEY CEREBRAS_API_KEY MOONSHOT_API_KEY KIMI_API_KEY ZAI_API_KEY
  ZAI_CODING_CN_API_KEY MINIMAX_API_KEY MINIMAX_CN_API_KEY META_API_KEY RADIUS_API_KEY AI_GATEWAY_API_KEY CLOUDFLARE_API_KEY HF_TOKEN
  FIREWORKS_API_KEY TOGETHER_API_KEY BASETEN_API_KEY NVIDIA_API_KEY OPENCODE_API_KEY ANT_LING_API_KEY QWEN_TOKEN_PLAN_TEAM_API_KEY
  QWEN_TOKEN_PLAN_TEAM_CN_API_KEY QWEN_TOKEN_PLAN_INDIVIDUAL_API_KEY QWEN_TOKEN_PLAN_INDIVIDUAL_CN_API_KEY XIAOMI_API_KEY
  XIAOMI_TOKEN_PLAN_CN_API_KEY XIAOMI_TOKEN_PLAN_AMS_API_KEY XIAOMI_TOKEN_PLAN_SGP_API_KEY`.split(/\s+/)) env[name] = `sk-${name.toLowerCase()}`;
env.CLOUDFLARE_ACCOUNT_ID = "account";
env.CLOUDFLARE_GATEWAY_ID = "gateway";
env.AZURE_OPENAI_RESOURCE_NAME = "resource";
for (const name of Object.keys(process.env)) if (/KEY|TOKEN|AWS|GOOGLE|AZURE|CLOUDFLARE|PROXY|PI_/i.test(name)) delete process.env[name];
Object.assign(process.env, env);

/** Providers that need a sign-in which pib does not have yet. */
const LEFT_OUT = ["github-copilot", "openai-codex"];

// --- Conversations ---------------------------------------------------------------------------

const usage = { input: 5, output: 5, cacheRead: 0, cacheWrite: 0, totalTokens: 10, cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0, total: 0, totalFromProvider: false } };
const strict = { constrainedSampling: { type: "json_schema", strict: "prefer" } };
const tools = [
  { name: "read", description: "Read a file", parameters: { type: "object", properties: { path: { type: "string", description: "Path" }, limit: { type: "number" } }, required: ["path"] }, ...strict },
  { name: "edit", description: "Edit a file", parameters: { type: "object", properties: { path: { type: "string" }, edits: { type: "array", items: { type: "object", properties: { oldText: { type: "string" }, newText: { type: "string" } }, required: ["oldText", "newText"], additionalProperties: false } } }, required: ["path", "edits"] }, ...strict },
  { name: "ls", description: "Requires nothing", parameters: { type: "object", properties: { path: { type: "string" } } }, ...strict },
  { name: "odd", description: "No strict form", parameters: { type: "object", properties: { kind: { const: "a" }, any: { type: "object", additionalProperties: true } }, required: ["kind"] }, ...strict },
];
const text = (t) => ({ type: "text", text: t });
const image = { type: "image", data: "aGk=", mimeType: "image/png" };
const user = (content, timestamp) => ({ role: "user", content: Array.isArray(content) ? content : [text(content)], timestamp });

/** What a provider of this API signs its thinking with. */
function signature(api, provider) {
  if (api.includes("responses")) return JSON.stringify({ type: "reasoning", id: "rs_1", summary: [{ type: "summary_text", text: "hm" }], encrypted_content: "enc" });
  if (api === "openai-completions") return provider === "openrouter" ? JSON.stringify([{ type: "reasoning.text", text: "hm", index: 0, format: "x" }]) : "reasoning_content";
  return "c2lnbmF0dXJl";
}

function conversations(model) {
  const own = { api: model.api, provider: model.provider, model: model.id };
  const responses = model.api.includes("responses");
  const id = (n) => (responses ? `call_${n}|fc_${n}` : model.api === "mistral-conversations" ? `abcdefgh${n}` : `call_${n}`);
  const reply = (from, content, stopReason, timestamp, more = {}) => ({ role: "assistant", content, ...from, usage, stopReason, timestamp, ...more });
  const call = (n, name, args, ident = id(n)) => ({ type: "toolCall", id: ident, name, arguments: args });
  const result = (n, name, content, isError, timestamp, ident = id(n)) => ({ role: "toolResult", toolCallId: ident, toolName: name, content, isError, timestamp });
  const thinking = { type: "thinking", thinking: "hm", thinkingSignature: signature(model.api, model.provider) };
  const strange = "toolu_01/x+very-long-identifier-that-goes-on-and-on-and-on-for-more-than-sixty-four-characters";
  const other = { api: "anthropic-messages", provider: "elsewhere", model: "other" };
  const openai = { api: "openai-responses", provider: "elsewhere", model: "gpt" };
  return {
    start: [user("hello", 1)],
    own: [
      user(["look", image].map((x) => (typeof x === "string" ? text(x) : x)), 1),
      reply(own, [thinking, text("I will look"), call(1, "read", { path: "a" }), call(2, "read", { path: "b" })], "toolUse", 2),
      result(1, "read", [text("one")], false, 3),
      result(2, "read", [text("shot"), image], false, 4),
      reply(own, [call(3, "edit", { path: "a", edits: [] })], "toolUse", 5),
      result(3, "edit", [text("failed"), image], true, 6),
      reply(own, [text("done")], "stop", 7),
      user("go on", 8),
    ],
    foreign: [
      user("hello", 1),
      reply(other, [{ type: "thinking", thinking: "secret", thinkingSignature: "s" }, text("calling"), call(1, "read", { path: "a" }, strange)], "toolUse", 2),
      result(1, "read", [], false, 3, strange),
      reply(other, [text("half")], "error", 4, { errorMessage: "x" }),
      reply(openai, [call(2, "read", { path: "é" }, "call_abc|fc_123"), call(3, "read", {}, "call_def|fc_456")], "toolUse", 5),
      result(2, "read", [text("two")], false, 6, "call_abc|fc_123"),
      user("stop that", 7),
      reply({ ...own, model: "sibling" }, [thinking, text("yes"), call(4, "read", { path: "c" })], "toolUse", 8),
      result(4, "read", [image], false, 9),
    ],
  };
}

// --- Replies ---------------------------------------------------------------------------------

const sse = (events, end = "") => events.map((e) => `${e.type && !e.choices ? `event: ${e.type}\n` : ""}data: ${JSON.stringify(e)}\n\n`).join("") + end;

function frame(kind, payload, exception) {
  const headers = Buffer.concat([[exception ? ":exception-type" : ":event-type", kind], [":content-type", "application/json"], [":message-type", exception ? "exception" : "event"]].map(([name, value]) => {
    const size = Buffer.alloc(3);
    size[0] = 7;
    size.writeUInt16BE(value.length, 1);
    return Buffer.concat([Buffer.from([name.length]), Buffer.from(name), size, Buffer.from(value)]);
  }));
  const body = Buffer.from(JSON.stringify(payload));
  const head = Buffer.alloc(12);
  head.writeUInt32BE(16 + headers.length + body.length, 0);
  head.writeUInt32BE(headers.length, 4);
  head.writeUInt32BE(crc(head.subarray(0, 8)), 8);
  const all = Buffer.concat([head, headers, body]);
  const tail = Buffer.alloc(4);
  tail.writeUInt32BE(crc(all), 0);
  return Buffer.concat([all, tail]);
}

function crc(bytes) {
  let c = 0xffffffff;
  for (const b of bytes) {
    c ^= b;
    for (let i = 0; i < 8; i++) c = c & 1 ? (c >>> 1) ^ 0xedb88320 : c >>> 1;
  }
  return (c ^ 0xffffffff) >>> 0;
}

/** Two replies in the words of `api`: a full one, and one that is cut short or fails. */
function replies(api) {
  if (api === "anthropic-messages") {
    const start = { type: "message_start", message: { id: "m", type: "message", role: "assistant", model: "served", content: [], usage: { input_tokens: 10, cache_read_input_tokens: 4, cache_creation_input_tokens: 3, output_tokens: 1 } } };
    const block = (index, content_block, ...deltas) => [{ type: "content_block_start", index, content_block }, ...deltas.map((delta) => ({ type: "content_block_delta", index, delta })), { type: "content_block_stop", index }];
    return [
      sse([start, ...block(0, { type: "thinking", thinking: "", signature: "" }, { type: "thinking_delta", thinking: "hm é" }, { type: "signature_delta", signature: "sig" }), ...block(1, { type: "redacted_thinking", data: "opaque" }), ...block(2, { type: "text", text: "" }, { type: "text_delta", text: "hello " }, { type: "text_delta", text: "you" }), ...block(3, { type: "tool_use", id: "toolu_1", name: "read", input: {} }, { type: "input_json_delta", partial_json: '{"path":' }, { type: "input_json_delta", partial_json: '"a"}' }), { type: "message_delta", delta: { stop_reason: "tool_use", stop_sequence: null }, usage: { output_tokens: 20 } }, { type: "message_stop" }]),
      sse([start, ...block(0, { type: "text", text: "" }, { type: "text_delta", text: "cut" }), { type: "message_delta", delta: { stop_reason: "max_tokens", stop_sequence: null }, usage: { output_tokens: 9 } }, { type: "message_stop" }]),
    ];
  }
  if (api === "openai-completions") {
    const chunk = (delta, finish_reason = null, more = {}) => ({ id: "c", object: "chat.completion.chunk", created: 1, model: "served", choices: [{ index: 0, delta, finish_reason }], ...more });
    const counted = { id: "c", object: "chat.completion.chunk", created: 1, model: "served", choices: [], usage: { prompt_tokens: 20, completion_tokens: 9, total_tokens: 29, prompt_tokens_details: { cached_tokens: 5 }, completion_tokens_details: { reasoning_tokens: 3 }, cost: 0.5 } };
    const end = "data: [DONE]\n\n";
    return [
      sse([chunk({ role: "assistant", content: "" }), chunk({ reasoning_content: "hm " }), chunk({ reasoning_content: "é" }), chunk({ content: "hello " }), chunk({ content: "you" }), chunk({ tool_calls: [{ index: 0, id: "call_1", type: "function", function: { name: "read", arguments: "" } }] }), chunk({ tool_calls: [{ index: 0, function: { arguments: '{"path":"a"}' } }] }), chunk({ tool_calls: [{ index: 1, id: "call_2", type: "function", function: { name: "read", arguments: '{"path":"b"}' } }] }), chunk({}, "tool_calls"), counted], end),
      sse([chunk({ content: "cut" }), chunk({}, "length"), counted], end),
      sse([chunk({ content: "bad" }), chunk({}, "content_filter"), counted], end),
    ];
  }
  if (api.includes("responses")) {
    const reasoning = { type: "reasoning", id: "rs_1", summary: [{ type: "summary_text", text: "one" }, { type: "summary_text", text: "two" }], encrypted_content: "enc" };
    const message = { type: "message", id: "msg_1", role: "assistant", status: "completed", phase: "commentary", content: [{ type: "output_text", text: "hello you", annotations: [] }] };
    const call = { type: "function_call", id: "fc_1", call_id: "call_1", name: "read", arguments: '{"path":"a"}', status: "completed" };
    const used = { input_tokens: 20, output_tokens: 9, total_tokens: 29, input_tokens_details: { cached_tokens: 5, cache_write_tokens: 2 }, output_tokens_details: { reasoning_tokens: 3 } };
    const response = (more) => ({ id: "resp_1", object: "response", model: "served", status: "completed", output: [], usage: used, ...more });
    const body = [
      { type: "response.created", response: response({ status: "in_progress", usage: null }) },
      { type: "response.output_item.added", output_index: 0, item: { ...reasoning, summary: [], encrypted_content: null } },
      { type: "response.reasoning_summary_part.added", output_index: 0, item_id: "rs_1", summary_index: 0, part: { type: "summary_text", text: "" } },
      { type: "response.reasoning_summary_text.delta", output_index: 0, item_id: "rs_1", summary_index: 0, delta: "one" },
      { type: "response.reasoning_summary_part.done", output_index: 0, item_id: "rs_1", summary_index: 0, part: { type: "summary_text", text: "one" } },
      { type: "response.output_item.done", output_index: 0, item: reasoning },
      { type: "response.output_item.added", output_index: 1, item: { ...message, status: "in_progress", content: [] } },
      { type: "response.content_part.added", output_index: 1, item_id: "msg_1", content_index: 0, part: { type: "output_text", text: "", annotations: [] } },
      { type: "response.output_text.delta", output_index: 1, item_id: "msg_1", content_index: 0, delta: "hello " },
      { type: "response.output_text.delta", output_index: 1, item_id: "msg_1", content_index: 0, delta: "you" },
      { type: "response.output_item.done", output_index: 1, item: message },
      { type: "response.output_item.added", output_index: 2, item: { ...call, arguments: "", status: "in_progress" } },
      { type: "response.function_call_arguments.delta", output_index: 2, item_id: "fc_1", delta: '{"path":' },
      { type: "response.function_call_arguments.delta", output_index: 2, item_id: "fc_1", delta: '"a"}' },
      { type: "response.function_call_arguments.done", output_index: 2, item_id: "fc_1", arguments: call.arguments },
      { type: "response.output_item.done", output_index: 2, item: call },
    ];
    return [
      sse([...body, { type: "response.completed", response: response({ output: [reasoning, message, call] }) }]),
      sse([...body.slice(0, 11), { type: "response.incomplete", response: response({ status: "incomplete", incomplete_details: { reason: "max_output_tokens" } }) }]),
      sse([body[0], { type: "response.failed", response: response({ status: "failed", error: { code: "server_error", message: "broke" } }) }]),
    ];
  }
  if (api.startsWith("google")) {
    const part = (parts, more = {}) => ({ candidates: [{ index: 0, content: { role: "model", parts }, ...more }], modelVersion: "served", usageMetadata: { promptTokenCount: 20, cachedContentTokenCount: 5, candidatesTokenCount: 6, thoughtsTokenCount: 3, totalTokenCount: 29 } });
    return [
      sse([part([{ text: "hm ", thought: true }]), part([{ text: "é", thought: true, thoughtSignature: "c2ln" }]), part([{ text: "hello " }]), part([{ text: "you" }]), part([{ functionCall: { id: "g1", name: "read", args: { path: "a" } }, thoughtSignature: "c2lnMg==" }]), part([{ functionCall: { id: "g2", name: "read", args: {} } }], { finishReason: "STOP" })]),
      sse([part([{ text: "cut" }], { finishReason: "MAX_TOKENS" })]),
      sse([part([{ text: "bad" }], { finishReason: "SAFETY" })]),
    ];
  }
  if (api === "mistral-conversations") {
    const chunk = (delta, finish_reason = null, more = {}) => ({ id: "c", object: "chat.completion.chunk", created: 1, model: "served", choices: [{ index: 0, delta, finish_reason }], ...more });
    const used = { usage: { prompt_tokens: 20, completion_tokens: 9, total_tokens: 29, prompt_tokens_details: { cached_tokens: 5 } } };
    const end = "data: [DONE]\n\n";
    return [
      sse([chunk({ role: "assistant", content: "" }), chunk({ content: [{ type: "thinking", thinking: [{ type: "text", text: "hm " }] }] }), chunk({ content: [{ type: "thinking", thinking: [{ type: "text", text: "é" }] }] }), chunk({ content: "hello " }), chunk({ content: "you" }), chunk({ tool_calls: [{ index: 0, id: "abcdefghi", function: { name: "read", arguments: '{"path":"a"}' } }] }, "tool_calls", used)], end),
      sse([chunk({ content: "cut" }), chunk({ content: "" }, "length", used)], end),
    ];
  }
  if (api === "bedrock-converse-stream") {
    const used = frame("metadata", { usage: { inputTokens: 10, outputTokens: 9, cacheReadInputTokens: 4, cacheWriteInputTokens: 3, totalTokens: 26 }, metrics: { latencyMs: 1 } });
    const delta = (contentBlockIndex, d) => frame("contentBlockDelta", { contentBlockIndex, delta: d });
    const stop = (contentBlockIndex) => frame("contentBlockStop", { contentBlockIndex });
    return [
      Buffer.concat([frame("messageStart", { role: "assistant" }), delta(0, { reasoningContent: { text: "hm é" } }), delta(0, { reasoningContent: { signature: "sig" } }), stop(0), delta(1, { text: "hello " }), delta(1, { text: "you" }), stop(1), frame("contentBlockStart", { contentBlockIndex: 2, start: { toolUse: { toolUseId: "t1", name: "read" } } }), delta(2, { toolUse: { input: '{"path":' } }), delta(2, { toolUse: { input: '"a"}' } }), stop(2), frame("messageStop", { stopReason: "tool_use" }), used]),
      Buffer.concat([frame("messageStart", { role: "assistant" }), delta(0, { reasoningContent: { redactedContent: "b3BhcXVl" } }), stop(0), delta(1, { text: "cut" }), stop(1), frame("messageStop", { stopReason: "max_tokens" }), used]),
      Buffer.concat([frame("messageStart", { role: "assistant" }), delta(0, { text: "bad" }), frame("throttlingException", { message: "slow down" }, true)]),
    ];
  }
  if (api === "pi-messages") {
    const done = { reason: "toolUse", usage: { ...usage, input: 7, totalTokens: 12, cost: { ...usage.cost, input: 1, total: 1, totalFromProvider: false } }, responseModel: "served" };
    return [
      sse([{ type: "start" }, { type: "thinking_start", contentIndex: 0 }, { type: "thinking_delta", contentIndex: 0, delta: "hm" }, { type: "thinking_end", contentIndex: 0, content: "hm", contentSignature: "sig" }, { type: "text_start", contentIndex: 1 }, { type: "text_delta", contentIndex: 1, delta: "hello" }, { type: "text_end", contentIndex: 1, content: "hello" }, { type: "toolcall_start", contentIndex: 2, id: "c1", toolName: "read" }, { type: "toolcall_delta", contentIndex: 2, delta: '{"path":"a"}' }, { type: "toolcall_end", contentIndex: 2, toolCall: { type: "toolCall", id: "c1", name: "read", arguments: { path: "a" } } }, { type: "done", ...done }]),
      sse([{ type: "start" }, { type: "error", ...done, reason: "error", errorMessage: "broke" }]),
    ];
  }
  throw new Error(`no replies for ${api}`);
}

// --- Both programs ---------------------------------------------------------------------------

function startPib(variables) {
  const probe = spawn(resolve("bin/pib-probe"), [], { env: variables, stdio: ["pipe", "pipe", "inherit"] });
  const answers = [];
  createInterface({ input: probe.stdout }).on("line", (line) => answers.shift()?.(JSON.parse(line)));
  return {
    ask: (question) => new Promise((done) => {
      answers.push(done);
      probe.stdin.write(`${JSON.stringify(question)}\n`);
    }),
    end: () => probe.stdin.end(),
  };
}
const pibProgram = startPib(env);
const askPib = pibProgram.ask;

// The AWS SDK takes no other `fetch`, so its requests go to a server here.
let served;
const server = createServer((request, response) => {
  const parts = [];
  request.on("data", (d) => parts.push(d));
  request.on("end", () => {
    served.request = { url: `http://${request.headers.host}${request.url}`, headers: request.headers, body: Buffer.concat(parts).toString() };
    response.writeHead(200, { "content-type": "application/vnd.amazon.eventstream" });
    response.end(served.reply);
  });
});
await new Promise((ready) => server.listen(0, "127.0.0.1", ready));

const models = builtinModels();

async function askPi(model, context, level, reply, tuning) {
  const seen = { reply };
  const options = { sessionId: "session-1", maxRetries: 0, reasoning: level === "off" ? undefined : level };
  if (tuning) Object.assign(options, { cacheRetention: "long", thinkingBudgets: tuning.budgets });
  let used = model;
  if (model.api === "bedrock-converse-stream") {
    served = seen;
    used = { ...model, baseUrl: `http://127.0.0.1:${server.address().port}` };
  } else {
    options.fetch = async (url, init) => {
      const request = new Request(url, init);
      seen.request = { url: request.url, headers: Object.fromEntries(request.headers), body: await request.text() };
      return new Response(reply, { status: 200, headers: { "content-type": "text/event-stream" } });
    };
  }
  const message = await models.streamSimple(used, normalizeContext(context), options).result();
  return { ...seen.request, message };
}

// --- Comparison ------------------------------------------------------------------------------

/** Headers that say who asks or how, not what. */
const PLAIN = /^(user-agent|accept|accept-encoding|accept-language|connection|content-length|host|sec-fetch-mode|x-stainless-.*|x-goog-api-client|http-referer|x-openrouter-title|x-openrouter-categories|x-billing-invoke-origin|x-opencode-client|amz-sdk-.*|x-amz-user-agent|anthropic-dangerous-direct-browser-access|expect)$/;

/** What pib does on purpose in another way: [api or provider, path, reason]. */
const KNOWN = [
  ["anthropic", /^header\.anthropic-version$/, "the API's current version"],
  ["anthropic", /^header\.anthropic-beta$/, "the beta of the next one"],
  ["anthropic", /^body\.fallbacks/, "the API chooses the fallback model"],
  ["anthropic-messages", /^url$/, "the SDK's ?beta=true, which means nothing to the API"],
  ...["kimi-coding", "opencode-go", "qwen-token-plan", "qwen-token-plan-individual", "qwen-token-plan-cn", "qwen-token-plan-individual-cn", "xiaomi-token-plan-cn", "xiaomi-token-plan-ams", "xiaomi-token-plan-sgp"].map((plan) => [plan, /^message\.usage\.cost\./, "the plan is paid already, so no money is counted"]),
];

function differences(a, b, path, out) {
  if (JSON.stringify(a) === JSON.stringify(b)) return;
  if (Array.isArray(a) && Array.isArray(b)) {
    for (let i = 0; i < Math.max(a.length, b.length); i++) differences(a[i], b[i], `${path}[${i}]`, out);
  } else if (a && b && typeof a === "object" && typeof b === "object" && !Array.isArray(a) && !Array.isArray(b)) {
    for (const key of new Set([...Object.keys(a), ...Object.keys(b)])) differences(a[key], b[key], path ? `${path}.${key}` : key, out);
  } else if (!(typeof a === "number" && typeof b === "number" && Math.abs(a - b) < 1e-12)) {
    // The room left for the reply is an estimate, and the two count a little differently.
    if (/max\w*tokens$/i.test(path) && Math.abs(a - b) <= 100) return;
    // Holds a place for tools that pi adds later, with message threads.
    if (b === undefined && a?.name === "__pi_deferred_placeholder__") return;
    out.push({ path, pi: a, pib: b });
  }
}

const tidyHeaders = (headers) => Object.fromEntries(Object.entries(headers ?? {}).map(([k, v]) => [k.toLowerCase(), v]).filter(([k]) => !PLAIN.test(k)));

function tidyMessage(m) {
  if (!m) return m;
  const { role, content, responseModel, providerThinkingLevel, stopReason, errorMessage } = m;
  const { input, output, cacheRead, cacheWrite, totalTokens, cost } = m.usage;
  const blocks = content.map((b) => Object.fromEntries(Object.entries(b).filter(([k, v]) => v !== undefined && v !== "" && !(k === "redacted" && !v))));
  return JSON.parse(JSON.stringify({ role, content: blocks, responseModel, providerThinkingLevel, stopReason, errorMessage, usage: { input, output, cacheRead, cacheWrite, totalTokens, cost: { ...cost, totalFromProvider: cost.totalFromProvider || undefined } } }));
}

const found = new Map();

function expect(what, wanted, got) {
  if (wanted === got) return;
  found.set(what, { count: 1, models: new Set(["one"]), first: { pi: wanted, pib: got, model: "accounts", case: what, level: "off" } });
}

/** AWS signatures and Google sign-ins, which need more than a key. */
async function checkAccounts() {
  const { SignatureV4 } = await import(join(root, "@smithy/signature-v4/dist-es/index.js")).catch(() => import(join(root, "@smithy/signature-v4/dist-cjs/index.js")));
  class Sha256 {
    constructor(secret) {
      this.hash = secret ? createHmac("sha256", secret) : createHash("sha256");
    }
    update(data) {
      this.hash.update(data);
    }
    async digest() {
      return new Uint8Array(this.hash.digest());
    }
  }
  const clean = { PATH: env.PATH, HOME: home, PIB_AGENT_DIR: env.PIB_AGENT_DIR };
  const question = { system: "Be brief.", messages: [user("hello é", 1)], tools, level: "off", session: "s" };
  const keys = { accessKeyId: "AKID", secretAccessKey: "secret", sessionToken: "session/token+=" };
  const aws = startPib({ ...clean, AWS_ACCESS_KEY_ID: keys.accessKeyId, AWS_SECRET_ACCESS_KEY: keys.secretAccessKey, AWS_SESSION_TOKEN: keys.sessionToken, AWS_REGION: "eu-west-1" });
  const signed = await aws.ask({ ...question, provider: "amazon-bedrock", model: "eu.anthropic.claude-opus-5-5" });
  aws.end();
  const url = new URL(signed.url);
  expect("aws host", "bedrock-runtime.eu-west-1.amazonaws.com", url.hostname);
  const stamp = signed.headers["x-amz-date"];
  const when = new Date(stamp.replace(/^(....)(..)(..)T(..)(..)(..)Z$/, "$1-$2-$3T$4:$5:$6Z"));
  const signer = new SignatureV4({ service: "bedrock", region: "eu-west-1", credentials: keys, sha256: Sha256 });
  const own = await signer.sign({ method: "POST", protocol: "https:", hostname: url.hostname, path: url.pathname, query: {}, headers: { host: url.hostname, "content-type": "application/json" }, body: signed.body }, { signingDate: when });
  expect("aws signature", own.headers.authorization, signed.headers.authorization);

  // A service account: the claim must be signed with its key, and the token used.
  const { publicKey, privateKey } = generateKeyPairSync("rsa", { modulusLength: 2048 });
  let claim;
  const tokens = createServer((request, response) => {
    let body = "";
    request.on("data", (d) => (body += d));
    request.on("end", () => {
      claim = new URLSearchParams(body);
      response.end(JSON.stringify({ access_token: "token-1", expires_in: 3600 }));
    });
  });
  await new Promise((ready) => tokens.listen(0, "127.0.0.1", ready));
  const file = join(home, "service.json");
  writeFileSync(file, JSON.stringify({ type: "service_account", client_email: "a@b", private_key: privateKey.export({ type: "pkcs8", format: "pem" }), token_uri: `http://127.0.0.1:${tokens.address().port}/token` }));
  const google = startPib({ ...clean, GOOGLE_APPLICATION_CREDENTIALS: file, GOOGLE_CLOUD_PROJECT: "project", GOOGLE_CLOUD_LOCATION: "europe-west1" });
  const vertex = await google.ask({ ...question, provider: "google-vertex", model: "gemini-3-flash-preview" });
  google.end();
  tokens.close();
  expect("google url", "https://europe-west1-aiplatform.googleapis.com/v1/projects/project/locations/europe-west1/publishers/google/models/gemini-3-flash-preview:streamGenerateContent?alt=sse", vertex.url);
  expect("google token", "Bearer token-1", vertex.headers.authorization);
  const [head, body, signature] = (claim?.get("assertion") ?? "..").split(".");
  expect("google claim", true, verify("sha256", Buffer.from(`${head}.${body}`), publicKey, Buffer.from(signature, "base64url")));
}

/** Which models a pattern of `--models` names, for patterns made of real names and mistakes. */
async function checkScopes() {
  const { resolveModelScopeFromModels } = await import(join(root, "@earendil-works/pi-coding-agent/dist/core/model-resolver.js"));
  const known = builtinProviders().filter((p) => !LEFT_OUT.includes(p.id)).flatMap((p) => p.getModels());
  let seed = 7;
  const pick = (list) => list[(seed = (seed * 48271) % 2147483647) % list.length];
  const shapes = [
    (m) => m.id,
    (m) => `${m.provider}/${m.id}`,
    (m) => m.id.toUpperCase(),
    (m) => m.id.slice(0, -2) || m.id,
    (m) => m.id.slice(2, 9) || m.id,
    (m) => m.name,
    (m) => m.name.split(" ").slice(0, 2).join(" "),
    (m) => `${m.provider}/${m.id.slice(0, 6)}`,
    (m) => `${m.provider}/*`,
    (m) => `*${m.id.slice(3, 8)}*`,
    (m) => `${m.provider}/*{${m.id.slice(-3)},mini}*`,
    (m) => `${m.id.slice(0, -1)}?`,
    (m) => `${m.id.slice(0, 4)}[a-z0-9-]*`,
    () => "no-such-model",
    () => "nothing/*",
  ];
  const endings = ["", "", "", ":high", ":off", ":xhigh", ":nonsense", ":high:low", ":"];
  const tidy = ({ scopedModels, diagnostics }) => ({ models: scopedModels.map((s) => `${s.model.provider}/${s.model.id}|${s.thinkingLevel ?? ""}`), warnings: diagnostics.map((d) => d.message) });
  let count = 0;
  for (; count < 1500; count++) {
    const patterns = Array.from({ length: 1 + (count % 3) }, () => pick(shapes)(pick(known)) + pick(endings));
    const pi = tidy(resolveModelScopeFromModels(patterns, known));
    const pib = await askPib({ patterns });
    const out = [];
    differences(pi.models, pib.models, "scope.models", out);
    differences(pi.warnings, pib.warnings, "scope.warnings", out);
    for (const d of out) {
      const key = d.path.replace(/\[\d+\]/g, "[]");
      const entry = found.get(key) ?? { count: 0, models: new Set(), first: { ...d, model: "patterns", case: JSON.stringify(patterns), level: "" } };
      entry.count++;
      found.set(key, entry);
    }
  }
  console.log(`${count} lists of model patterns compared`);
}

let compared = 0;
for (const provider of builtinProviders()) {
  if (LEFT_OUT.includes(provider.id) || (only && provider.id !== only)) continue;
  for (const model of provider.getModels()) {
    const cases = Object.entries(conversations(model));
    const canned = replies(model.api);
    const levels = ["off", "low", "high", "max"];
    for (let i = 0; i < (all ? cases.length * levels.length : Math.max(cases.length, levels.length, canned.length)); i++) {
      const [name, messages] = cases[i % cases.length];
      const wanted = levels[(i + (model.id.length % 4)) % 4];
      const level = clampThinkingLevel(model, wanted);
      const reply = canned[i % canned.length];
      const context = { systemPrompt: "Be brief.", messages, tools };
      // Every second request asks for a long cache, with token budgets of its own.
      const tuning = compared % 2 ? { longCache: true, budgets: { minimal: 1100, low: 3000, medium: 5000, high: 9000 } } : undefined;
      const pi = await askPi(model, context, level, reply, tuning);
      const pib = await askPib({ provider: model.provider, model: model.id, level: wanted, session: "session-1", system: context.systemPrompt, messages, tools, ...tuning, reply: Buffer.from(reply).toString("base64") });
      compared++;
      const out = [];
      const url = (u) => (model.api === "bedrock-converse-stream" ? new URL(u).pathname : u);
      if (!pib.url || !pi.url) {
        out.push({ path: "request", pi: pi.url ?? pi.message.errorMessage, pib: pib.url });
      } else {
        differences(url(pi.url), url(pib.url), "url", out);
        differences(tidyHeaders(pi.headers), tidyHeaders(pib.headers), "header", out);
        differences(JSON.parse(pi.body), JSON.parse(pib.body), "body", out);
        differences(tidyMessage(pi.message), tidyMessage(pib.message), "message", out);
        differences(getSupportedThinkingLevels(model), pib.levels, "levels", out);
      }
      for (const d of out) {
        if (KNOWN.some(([who, path]) => (who === model.api || who === model.provider) && path.test(d.path))) continue;
        const key = `${model.api} ${d.path.replace(/\[\d+\]/g, "[]")}`;
        const entry = found.get(key) ?? { count: 0, models: new Set(), first: { ...d, model: `${model.provider}/${model.id}`, case: name, level } };
        entry.count++;
        entry.models.add(`${model.provider}/${model.id}`);
        found.set(key, entry);
      }
    }
  }
}
if (!only) await checkScopes();
pibProgram.end();
server.close();
await checkAccounts();
const brief = (v) => (JSON.stringify(v) ?? "nothing").slice(0, show ? 2000 : 160);
for (const [key, e] of found) {
  console.log(`${key}: ${e.count} times in ${e.models.size} models, first in ${e.first.model} (${e.first.case}, ${e.first.level})\n    pi:  ${brief(e.first.pi)}\n    pib: ${brief(e.first.pib)}`);
}
console.log(`${compared} requests compared, ${found.size} kinds of difference`);
process.exit(found.size === 0 ? 0 : 1);
