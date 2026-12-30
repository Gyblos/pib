#!/usr/bin/env node
// Sits between the agents of bench/quality.py and the Anthropic API, so both are measured with the
// same ruler: it times every request, reads the tokens the API reports, prices them and refuses
// to go over a spending limit. The API key stays here: the agents get a made-up one, which also
// tells which run a request belongs to ("<token>.<run>").
//
// usage: ANTHROPIC_API_KEY=... node bench/gateway.mjs --cert FILE --key FILE --token T --log FILE --max-cost USD
//        [--port 8443] [--bind 127.0.0.1] [--upstream https://api.anthropic.com]
// prints "listening <port>"; writes one JSON line per request to --log.

import fs from "node:fs";
import http from "node:http";
import http2 from "node:http2";
import https from "node:https";

const argv = process.argv.slice(2);
const opt = (name, fallback) => {
	const i = argv.indexOf(name);
	if (i === -1 && fallback === undefined) throw new Error(`missing ${name}`);
	return i === -1 ? fallback : argv[i + 1];
};
const upstream = new URL(opt("--upstream", "https://api.anthropic.com"));
const token = opt("--token");
const log = opt("--log");
const limit = Number(opt("--max-cost"));
const apiKey = process.env.ANTHROPIC_API_KEY ?? "";
if (!(limit >= 0)) throw new Error("--max-cost must be an amount in dollars");

// Dollars per million tokens. `long` replaces the prices of a request over `over` input tokens.
const PRICES = {
	"claude-haiku-5-5": { input: 0.1, output: 0.5, read: 0.01, over: 100_000, long: { input: 0.5, output: 2.5, read: 0.05 } },
	"claude-sonnet-5-6": { input: 2, output: 10, read: 0.1 },
	"claude-opus-5-6": { input: 4, output: 20, read: 0.2 },
};

function cost(model, usage) {
	const total = usage.input + usage.read + usage.write5m + usage.write1h;
	const table = PRICES[model];
	const p = table.over && total > table.over ? table.long : table;
	return (usage.input * p.input + usage.output * p.output + usage.read * p.read
		+ usage.write5m * p.input * 1.25 + usage.write1h * p.input * 2) / 1e6;
}

/** The most a request can cost: every byte a token written to the longest cache, and a full-length reply. */
const worst = (model, body, raw) =>
	cost(model, { input: 0, read: 0, write5m: 0, write1h: raw.length, output: body.max_tokens ?? 0 });

let spent = 0;
let reserved = 0;
const agent = new (upstream.protocol === "https:" ? https : http).Agent({ keepAlive: true });

function refuse(res, status, message) {
	res.writeHead(status, { "content-type": "application/json" });
	res.end(JSON.stringify({ type: "error", error: { type: "invalid_request_error", message } }));
}

/** Collects the usage from the server-sent events that pass through. */
function usageReader() {
	const usage = { input: 0, output: 0, read: 0, write5m: 0, write1h: 0 };
	let pending = "";
	let final = false; // the API has reported what the whole reply used
	let malformed = 0; // tool calls whose arguments are not valid JSON, as the model wrote them
	const inputs = new Map();
	const take = (u) => {
		if (!u) return;
		usage.input = u.input_tokens ?? usage.input;
		usage.output = u.output_tokens ?? usage.output;
		usage.read = u.cache_read_input_tokens ?? usage.read;
		usage.write1h = u.cache_creation?.ephemeral_1h_input_tokens ?? usage.write1h;
		if (u.cache_creation_input_tokens !== undefined) usage.write5m = (u.cache_creation_input_tokens ?? 0) - usage.write1h;
	};
	return {
		usage,
		get final() { return final; },
		get malformed() { return malformed; },
		push(text) {
			pending += text;
			const lines = pending.split("\n");
			pending = lines.pop();
			for (const line of lines) {
				if (!line.startsWith("data:")) continue;
				try {
					const event = JSON.parse(line.slice(5));
					if (event.delta?.type === "input_json_delta") inputs.set(event.index, (inputs.get(event.index) ?? "") + event.delta.partial_json);
					if (event.type === "content_block_stop" && inputs.get(event.index)) {
						try { JSON.parse(inputs.get(event.index)); } catch { malformed++; }
					}
					take(event.message?.usage);
					take(event.usage);
					if (event.type === "message_delta" && event.usage) final = true;
				} catch {}
			}
		},
	};
}

function handle(req, res) {
	const started = performance.now();
	const chunks = [];
	req.on("data", (c) => chunks.push(c));
	req.on("end", () => {
		const raw = Buffer.concat(chunks);
		const given = req.headers["x-api-key"] ?? (req.headers.authorization ?? "").replace(/^Bearer /, "");
		if (!given.startsWith(`${token}.`)) return refuse(res, 401, "unknown benchmark key");
		const run = given.slice(token.length + 1);
		const path = new URL(req.url, upstream);
		if (req.method !== "POST" || path.pathname !== "/v1/messages") return refuse(res, 404, `the benchmark does not serve ${req.method} ${path.pathname}`);
		let body;
		try { body = JSON.parse(raw); } catch { return refuse(res, 400, "not JSON"); }
		// pi keeps the top-level effort fixed and sends the real one in a message, to save its cached prompt.
		const marker = (body.messages ?? []).findLast((m) => m.role === "system" && m.output_config?.effort);
		const record = {
			run, model: body.model, effort: (marker ?? body).output_config?.effort ?? null, thinking: body.thinking?.type ?? null,
			max_tokens: body.max_tokens, thread: body.thread?.type ?? null, messages: body.messages?.length ?? 0,
			tools: (body.tools ?? []).map((t) => t.name ?? t.type), system_bytes: JSON.stringify(body.system ?? "").length,
			request_bytes: raw.length, http: req.httpVersion,
		};
		const finish = (extra) => fs.appendFileSync(log, `${JSON.stringify({ ...record, start_ms: started, end_ms: performance.now(), ...extra, spent })}\n`);
		if (!Object.hasOwn(PRICES, body.model)) {
			finish({ status: 400, refused: "model" });
			return refuse(res, 400, `the benchmark has no price for ${body.model}`);
		}
		const hold = worst(body.model, body, raw);
		if (spent + reserved + hold > limit) {
			finish({ status: 400, refused: "budget" });
			return refuse(res, 400, "the benchmark reached its spending limit");
		}
		reserved += hold;
		let settled = false;
		const settle = (amount, extra) => {
			if (settled) return;
			settled = true;
			reserved -= hold;
			spent += amount;
			finish({ cost: amount, ...extra });
		};

		const headers = { host: upstream.host, "x-api-key": apiKey, "content-length": raw.length };
		for (const [name, value] of Object.entries(req.headers)) {
			if (/^(anthropic-|content-type$|accept$|user-agent$)/.test(name)) headers[name] = value;
		}
		const send = upstream.protocol === "https:" ? https.request : http.request;
		const out = send({ hostname: upstream.hostname, port: upstream.port || undefined, path: path.pathname + path.search, method: "POST", headers, agent }, (answer) => {
			const reader = usageReader();
			const decoder = new TextDecoder();
			const ok = answer.statusCode === 200;
			let first = null;
			let error = "";
			const passed = {};
			for (const [name, value] of Object.entries(answer.headers)) {
				if (!/^(connection|keep-alive|transfer-encoding|content-length)$/.test(name)) passed[name] = value;
			}
			res.writeHead(answer.statusCode, passed);
			answer.on("data", (chunk) => {
				first ??= performance.now();
				const text = decoder.decode(chunk, { stream: true });
				if (ok) reader.push(text);
				else error += text;
				res.write(chunk);
			});
			const done = (complete) => {
				// A successful reply cut before its final usage arrives is charged at its worst.
				const amount = !ok ? 0 : reader.final ? cost(body.model, reader.usage) : hold;
				settle(amount, { status: answer.statusCode, first_ms: first, complete, usage: reader.usage, malformed: reader.malformed || undefined, error: error.slice(0, 500) || undefined });
				if (complete) res.end();
				else res.destroy();
			};
			answer.on("end", () => done(true));
			answer.on("error", () => done(false));
			answer.on("close", () => done(answer.complete));
		});
		out.on("error", (error) => {
			// Unless it never got there, the API may charge for it: count it at its worst.
			settle(/ECONNREFUSED|ENOTFOUND|EAI_AGAIN/.test(error.code) ? 0 : hold, { status: 502, error: String(error) });
			if (!res.headersSent) refuse(res, 502, "the benchmark could not reach the API");
		});
		// An agent that gives up (or is killed) stops the request, as it would with the real API.
		res.on("close", () => settled || out.destroy());
		out.end(raw);
	});
}

const tls = { cert: fs.readFileSync(opt("--cert")), key: fs.readFileSync(opt("--key")), allowHTTP1: true };
const server = http2.createSecureServer(tls, handle);
server.listen(Number(opt("--port", "8443")), opt("--bind", "127.0.0.1"), () => console.log(`listening ${server.address().port}`));
