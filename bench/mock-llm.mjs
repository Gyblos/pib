#!/usr/bin/env node
// A scripted fake LLM for benchmarks and parity tests. It speaks OpenAI Chat
// Completions and Anthropic Messages streaming, costs nothing and is deterministic,
// so what gets measured is the agent harness and not a model.
//
// A user message carries its script: <<SCN {"steps":[...],"delay":0} SCN>>
//   step = {"text": "hi"} | {"n": 200, "size": 5}          (streamed text)
//        | {"tool": "read", "args": {...}}                  (one tool call)
//        | {"tool": "read", "raw": "{\"pa"}                 (the arguments exactly as written, valid or not)
//        | {"parallel": [{"tool": "...", "args": {...}}]}   (several in one turn)
//        | {"status": 529}                                  (fail this request; "retryAfter" is the seconds it asks to wait)
//        | {"wait": 500, ...}                             (say nothing for that long, the first time)
//        | {"cut": true}                                    (drop the connection mid-reply)
//        | {"hangup": true}                                 (drop it unanswered, once)
//        | {"echo": true}                                   (say what the last tool printed)
//        | {"decline": true}                                (stop_reason "refusal" within a message thread)
// The k-th reply after the script's message runs steps[k]; past the end it answers "done".
// A later user message without a script (a thread's report, a steer) is answered "noted". The one
// that ends a pause of the spending limit is not: the script goes on.
//
// usage: node mock-llm.mjs [--port N] [--log FILE] [--bodies FILE] [--cert FILE --key FILE [--http1]] [--idle MS]
// (prints "listening <port>"). With a certificate it serves https: HTTP/2, or HTTP/1.1 only.
// --bodies FILE keeps every request exactly as it came. --fail-summaries N refuses the first N summaries.
// Anthropic's message threads work as in the API: it keeps the conversations, and refuses what the
// API refuses. --no-threads refuses them all; --forget N loses the first N that are continued.
// --ends FILE notes when each reply was complete, with the first 60 characters of its script.
// --idle closes connections left unused for that long. The log numbers the connections in "conn".

import http from "node:http";
import http2 from "node:http2";
import https from "node:https";
import fs from "node:fs";

const argv = process.argv.slice(2);
let summariesToFail = argv.includes("--fail-summaries") ? Number(argv[argv.indexOf("--fail-summaries") + 1]) : 0;
const refusesThreads = argv.includes("--no-threads");
const opt = (name, fallback) => {
	const i = argv.indexOf(name);
	return i === -1 ? fallback : argv[i + 1];
};
const port = Number(opt("--port", "0"));
const logPath = opt("--log", "");
const bodiesPath = opt("--bodies", "");
const endsPath = opt("--ends", "");
let threadsToForget = Number(opt("--forget", "0"));
const threads = new Map(); // reply id -> { body, betas, reply, used }
const connections = new WeakMap(); // socket -> number
let connectionCount = 0;
const fails = new Map(); // script text -> times already failed

const textOf = (content) =>
	typeof content === "string"
		? content
		: Array.isArray(content)
			? content.map((b) => (b.type === "text" ? b.text : "")).join("")
			: "";

/** Flattens either wire format to [{role: "user"|"assistant"|"tool", text}] */
function normalize(body, anthropic) {
	const out = [];
	for (const m of body.messages ?? []) {
		if (anthropic && m.role === "user" && Array.isArray(m.content)) {
			const results = m.content.filter((b) => b.type === "tool_result");
			for (const r of results) out.push({ role: "tool", text: textOf(r.content), isError: !!r.is_error });
			const rest = textOf(m.content.filter((b) => b.type === "text"));
			if (rest) out.push({ role: "user", text: rest });
			continue;
		}
		if (m.role === "system" || m.role === "developer") continue;
		out.push({ role: m.role === "tool" ? "tool" : m.role, text: textOf(m.content) });
	}
	return out;
}

const FIXED = ["model", "tool_choice", "thinking", "output_config", "fallbacks"];

/** Puts what the server keeps of a thread in front of `body`. Returns why it can't: [status, code]. */
function continueThread(body, betas) {
	if (!body.thread) return null;
	if (refusesThreads || !betas.includes("message-threads-")) return [400, "thread_unsupported_request"];
	if (body.thread.type === "create") return null;
	const kept = threads.get(body.thread.previous_message_id);
	if (!kept || threadsToForget-- > 0) return [404, "thread_not_found"];
	if (kept.used) return [400, "thread_already_continued"];
	if ("system" in body || "tools" in body || body.messages[0]?.role === "assistant") return [400, "invalid_continue"];
	if (kept.betas !== betas || FIXED.some((f) => JSON.stringify(kept.body[f]) !== JSON.stringify(body[f]))) return [400, "thread_fingerprint_mismatch"];
	kept.used = true;
	body.system = kept.body.system;
	body.tools = kept.body.tools;
	body.messages = [...kept.body.messages, kept.reply, ...body.messages];
	return null;
}

function plan(messages) {
	let at = -1;
	let script = null;
	for (let i = messages.length - 1; i >= 0; i--) {
		// What pib tells may quote a request with its script: that isn't a new one.
		if (messages[i].role !== "user" || messages[i].text.startsWith("[Message from pib]\n")) continue;
		const found = messages[i].text.split("\n\n<pib-")[0].match(/<<SCN ([\s\S]*) SCN>>/);
		if (found) {
			try {
				script = JSON.parse(found[1]);
			} catch {
				continue; // A message that only quotes part of a script.
			}
			at = i;
			break;
		}
	}
	const last = messages[messages.length - 1];
	// What pib says when a pause of the spending limit ends: the script goes on where it was.
	const goesOn = last && last.role === "user" && script && /^\[Message from pib\]\nThe (spending limit|limit of the user's plan)/.test(last.text);
	if (last && !goesOn && last.role === "user" && messages.length - 1 !== at) {
		return { step: { text: `noted: ${last.text.split("\n\n<pib-")[0].slice(0, 60)}` }, delay: 0, k: -1, key: "" };
	}
	if (!script) return { step: { text: "ok" }, delay: 0, k: -1, key: "" };
	const k = messages.slice(at + 1).filter((m) => m.role === "assistant").length;
	const step = script.steps[k] ?? { text: "done" };
	if (step.echo) step.text = (messages.findLast((m) => m.role === "tool") ?? last).text;
	return { step, delay: script.delay ?? 0, k, key: messages[at].text };
}

function words(step) {
	if (step.text !== undefined) return [step.text];
	const size = step.size ?? 5;
	const out = [];
	for (let i = 0; i < (step.n ?? 1); i++) out.push(`w${i}`.padEnd(size - 1, "x") + " ");
	return out;
}

/** How many image blocks a request carries, in either wire format. */
const imagesIn = (value) =>
	Array.isArray(value)
		? value.reduce((n, v) => n + imagesIn(v), 0)
		: value && typeof value === "object"
			? (value.type === "image" || value.type === "image_url" ? 1 : imagesIn(value.content))
			: 0;

const isSummaryRequest = (body, anthropic) =>
	textOf(anthropic ? body.system : (body.messages ?? []).find((m) => m.role === "system")?.content).startsWith(
		"You are a context summarization assistant",
	);

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
let serial = 0;

async function reply(res, anthropic, step, delay, promptTokens, asked = {}) {
	res.writeHead(200, { "content-type": "text/event-stream", "cache-control": "no-cache" });
	const calls = step.parallel ?? (step.tool ? [{ tool: step.tool, args: step.args ?? {}, raw: step.raw }] : []);
	const deltas = calls.length ? [] : words(step);
	let buffer = "";
	const flush = async () => {
		if (!buffer) return;
		if (!res.write(buffer)) await new Promise((resolve) => res.once("drain", resolve));
		buffer = "";
	};
	const push = async (event, data) => {
		buffer += event ? `event: ${event}\ndata: ${JSON.stringify(data)}\n\n` : `data: ${JSON.stringify(data)}\n\n`;
		if (delay > 0) {
			await flush();
			await sleep(delay);
		} else if (buffer.length > 16384) {
			await flush();
		}
	};
	const outputTokens = deltas.length || calls.length;

	if (anthropic) {
		const id = `msg_${++serial}`;
		const said = [];
		await push("message_start", {
			type: "message_start",
			message: {
				id, type: "message", role: "assistant", model: asked.body?.model ?? "mock", content: [], stop_reason: null,
				usage: { input_tokens: promptTokens, output_tokens: 0 },
			},
		});
		let index = 0;
		if (deltas.length) {
			await push("content_block_start", { type: "content_block_start", index, content_block: { type: "text", text: "" } });
			for (const text of deltas) {
				await push("content_block_delta", { type: "content_block_delta", index, delta: { type: "text_delta", text } });
			}
			await push("content_block_stop", { type: "content_block_stop", index });
			said.push({ type: "text", text: deltas.join("") });
			index++;
		}
		for (const call of calls) {
			const callId = `toolu_${++serial}`;
			await push("content_block_start", {
				type: "content_block_start", index, content_block: { type: "tool_use", id: callId, name: call.tool, input: {} },
			});
			const json = call.raw ?? JSON.stringify(call.args);
			for (let i = 0; i < json.length; i += 40) {
				await push("content_block_delta", {
					type: "content_block_delta", index, delta: { type: "input_json_delta", partial_json: json.slice(i, i + 40) },
				});
			}
			await push("content_block_stop", { type: "content_block_stop", index });
			said.push({ type: "tool_use", id: callId, name: call.tool, input: call.args ?? {} });
			index++;
		}
		if (asked.body?.thread) threads.set(id, { body: asked.body, betas: asked.betas, reply: { role: "assistant", content: said }, used: false });
		await push("message_delta", {
			type: "message_delta", delta: { stop_reason: step.decline ? "refusal" : calls.length ? "tool_use" : "end_turn" },
			usage: { output_tokens: outputTokens },
		});
		await push("message_stop", { type: "message_stop" });
	} else {
		const chunk = (delta, finish = null) => ({
			id: `chatcmpl-${serial}`, object: "chat.completion.chunk", created: 0, model: "mock",
			choices: [{ index: 0, delta, finish_reason: finish }],
		});
		serial++;
		await push("", chunk({ role: "assistant", content: "" }));
		for (const content of deltas) await push("", chunk({ content }));
		for (const [index, call] of calls.entries()) {
			const id = `call_${++serial}`;
			await push("", chunk({ tool_calls: [{ index, id, type: "function", function: { name: call.tool, arguments: "" } }] }));
			const json = call.raw ?? JSON.stringify(call.args);
			for (let i = 0; i < json.length; i += 40) {
				await push("", chunk({ tool_calls: [{ index, function: { arguments: json.slice(i, i + 40) } }] }));
			}
		}
		await push("", chunk({}, calls.length ? "tool_calls" : "stop"));
		await push("", {
			id: `chatcmpl-${serial}`, object: "chat.completion.chunk", created: 0, model: "mock", choices: [],
			usage: { prompt_tokens: promptTokens, completion_tokens: outputTokens, total_tokens: promptTokens + outputTokens },
		});
		buffer += "data: [DONE]\n\n";
	}
	await flush();
	res.end();
}

const cert = opt("--cert", "");
const tls = cert ? { cert: fs.readFileSync(cert), key: fs.readFileSync(opt("--key", "")) } : null;

const handle = (req, res) => {
	const socket = req.stream?.session?.socket ?? req.socket;
	if (!connections.has(socket)) connections.set(socket, ++connectionCount);
	const chunks = [];
	req.on("data", (c) => chunks.push(c));
	req.on("end", async () => {
		const raw = Buffer.concat(chunks).toString("utf8");
		const anthropic = req.url.includes("/messages");
		if (req.method !== "POST") {
			res.writeHead(200, { "content-type": "application/json" });
			return res.end(JSON.stringify({ data: [{ id: "mock-model", object: "model" }] }));
		}
		let body;
		try {
			body = JSON.parse(raw);
		} catch (error) {
			res.writeHead(400);
			return res.end(String(error));
		}
		if (bodiesPath) fs.appendFileSync(bodiesPath, `${raw}\n`);
		const sent = body.messages?.length;
		const betas = req.headers["anthropic-beta"] ?? "";
		const problem = anthropic ? continueThread(body, betas) : null;
		const promptTokens = Math.ceil((body.thread ? JSON.stringify(body) : raw).length / 4);
		const messages = normalize(body, anthropic);
		const summary = isSummaryRequest(body, anthropic);
		// A summarization request quotes the conversation, scripts included: do not run them.
		const { step, delay, k, key } = summary
			? summariesToFail-- > 0 ? { step: { status: 529 }, delay: 0, k: -1, key: "" } : { step: { text: "## Goal\nmock summary of the conversation" }, delay: 0, k: -1, key: "" }
			: plan(messages);
		if (logPath) {
			const tail = [];
			for (let i = messages.length - 1; i >= 0 && messages[i].role === "tool"; i--) {
				tail.unshift({ text: messages[i].text, isError: messages[i].isError ?? false });
			}
			const last = messages[messages.length - 1];
			fs.appendFileSync(
				logPath,
				`${JSON.stringify({
					t: Date.now(), path: req.url, bytes: raw.length, messages: messages.length, k, model: body.model,
					tools: (body.tools ?? []).map((t) => t.name ?? t.function?.name), toolResults: tail,
					thread: problem?.[1] ?? body.thread?.type, sent, conversation: anthropic ? body.messages : undefined,
					summary, images: imagesIn(body.messages), conn: connections.get(socket),
					system: textOf(anthropic ? body.system : (body.messages ?? []).find((m) => m.role === "system")?.content),
					auth: req.headers.authorization ?? req.headers["x-api-key"],
					lastUser: last?.role === "user" ? last.text.slice(0, 2000) : undefined,
				})}\n`,
			);
		}
		if (problem) {
			res.writeHead(problem[0], { "content-type": "application/json" });
			const error = { type: problem[0] === 404 ? "not_found_error" : "invalid_request_error", message: `mock: ${problem[1]}`, details: { error_code: problem[1] } };
			return res.end(JSON.stringify({ type: "error", error }));
		}
		if (step.wait && !fails.has(key)) {
			fails.set(key, 1);
			await sleep(step.wait);
		}
		if (step.decline) {
			const answer = body.thread ? { n: 0, decline: true } : { text: "answered by the fallback" };
			return reply(res, anthropic, answer, 0, promptTokens, { body, betas });
		}
		if (step.hangup) {
			if (fails.has(key)) return reply(res, anthropic, { text: "answered" }, 0, promptTokens, { body, betas });
			fails.set(key, 1);
			return socket.destroy();
		}
		if (step.cut && !fails.has(key)) {
			fails.set(key, 1);
			res.writeHead(200, { "content-type": "text/event-stream" });
			res.write('data: {"choices":[{"index":0,"delta":{"content":"half a"}}]}\n\n', () => (res.stream ?? res.socket).destroy());
			return;
		}
		if (step.cut) return reply(res, anthropic, { text: "recovered" }, 0, promptTokens, { body, betas });
		if (step.status) {
			const seen = fails.get(key) ?? 0;
			if (seen < (step.times ?? 1)) {
				fails.set(key, seen + 1);
				res.writeHead(step.status, { "content-type": "application/json", "retry-after": String(step.retryAfter ?? 0) });
				return res.end(JSON.stringify({ type: "error", error: { type: "overloaded_error", message: "mock overload" } }));
			}
			return reply(res, anthropic, { text: "recovered" }, 0, promptTokens, { body, betas });
		}
		await reply(res, anthropic, step, delay, promptTokens, { body, betas });
		if (endsPath) fs.appendFileSync(endsPath, `${JSON.stringify({ t: Date.now(), k, key: key.slice(0, 60) })}\n`);
	});
};
const server = !tls
	? http.createServer(handle)
	: argv.includes("--http1")
		? https.createServer(tls, handle)
		: http2.createSecureServer({ ...tls, allowHTTP1: true }, handle);
server.keepAliveTimeout = Number(opt("--idle", "60000"));
server.listen(port, "127.0.0.1", () => console.log(`listening ${server.address().port}`));
