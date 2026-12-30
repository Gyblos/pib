# pib

[pi](https://github.com/earendil-works/pi) rewritten in [Blood](https://github.com/anomalyco/blood), plus what pi was missing: a **main session that launches other sessions as threads**, talks to them, watches them and collects their reports.

**Status: prototype.** Blood is in pre-alpha (v0.0.26). The test suites use a local mock model. pib has also passed a short trial against the real Anthropic API (Claude Haiku 5.5, Sonnet 5.6 and Opus 5.6): fixing a bug, parallel threads, the interactive UI, switching models, interrupting, steering, compaction and images. **Long sessions, large projects, OpenAI and OpenRouter have not been tried with a real model.** It has only been tested on macOS (Apple Silicon).

## Build

You need Blood 0.0.26, libcurl (part of macOS) and `git` (only for threads with a worktree). Node and Python are only needed for the tests and benchmarks.

```sh
export PATH="$HOME/.blood/bin:$PATH"
blood build pib.main -o bin/pib
```

## Usage

```sh
export ANTHROPIC_API_KEY=...            # or OPENAI_API_KEY, OPENROUTER_API_KEY, etc.
./bin/pib                               # interactive UI, with threads
./bin/pib -p "summarize this repository"  # answer and exit
./bin/pib -p --threads "review the tests and the docs in parallel"
./bin/pib --mode json "..."             # events as JSON
./bin/pib --mode rpc                    # JSON lines on stdin/stdout
./bin/pib -c                            # continue the latest session of this directory
./bin/pib --model sonnet:high           # model and thinking level
./bin/pib --max-cost 2                  # stop after spending 2 dollars, threads included
./bin/pib --engine pi                   # run every session on your installed pi
./bin/pib --help
```

Keys come from `--api-key`, `models.json`, `auth.json` (`api_key` entries only) or environment variables. pib has **no** OAuth or subscription login: if you use pi with a subscription, `--engine pi` makes every session a real `pi`, with its own login.

Config directory: `PIB_AGENT_DIR`, else `PI_CODING_AGENT_DIR`, else `~/.pib`. `models.json` and `settings.json` use pi's formats.

## Project trust

The first time you start pib in a folder that has files for the agent, it lists them and asks whether you trust the folder: `AGENTS.md`, `CLAUDE.md` (also in the folders above), `.agents/skills`, and settings, skills, prompts and system prompts in `.pib/` or `.pi/`. Until you do, they are left out. Your own files, in your home and in pib's directory, are always used.

- Answers are saved in `trust.json`, in pi's format, and cover the folders below. `/trust yes` and `/trust no` change them.
- Without a terminal (`-p`, `--mode json`, `--mode rpc`) pib cannot ask: it leaves the files out and says so on stderr. `--approve` and `--no-approve` decide for one run, and `"defaultProjectTrust"` in your `settings.json` (`ask`, `always` or `never`) for every folder without an answer.
- A thread in the same folder, below it or in a worktree inherits the answer. One that is sent elsewhere needs that folder to be trusted too.
- Unlike pi, pib also holds back `AGENTS.md` and `CLAUDE.md`. With `--engine pi`, a folder you don't trust runs with `--no-context-files`, which leaves out your global `AGENTS.md` as well.

**Trust is not a sandbox.** The model can still read any file and be misled by what it says.

## Spending limit

`--max-cost <dollars>`, or `"maxCost"` in your `settings.json`, limits what one run of pib may spend: the main session, all its threads and the summaries. When it is used up, every session stops. A project's settings cannot change it.

- `/max-cost` shows what the run has spent, `/max-cost 5` sets a new limit and `/max-cost none` removes it.
- It counts from when pib starts: resuming a session does not add its earlier cost, and `/new` does not reset it.
- The cost of a reply is only known when it ends, so the total can go over by the replies in progress, at most one per working session. A reply cut short counts only what the API had reported by then.
- Costs come from list prices, not from your bill. The model needs a known price: the Claude models listed by `--list-models` have one, others need `"cost"` in `models.json`. With `--engine pi`, prices are pi's.

## Threads

Every session, the main one included, is a separate process (`pib --mode rpc`). The UI process acts as the hub: it starts the processes, routes messages and keeps the records.

The model gets these tools:

| Tool | What it does |
|---|---|
| `thread_spawn` | Starts a thread on a task. Accepts `name`, `model`, `cwd`, `context` (`fresh`, or `fork` to copy the conversation) and `worktree` |
| `thread_send` | Writes to a thread or to the parent (`parent`): `steer` (after the current tool calls) or `follow_up` (when it would stop) |
| `thread_list` | Status, activity and task of each thread |
| `thread_read` | Latest messages and tool calls of a thread |
| `thread_wait` | Waits and returns the final reports (600 s by default) |
| `thread_stop` | Stops a thread and the ones under it |

- If a session is not waiting, reports reach it as a message once it is idle and none of its children are still working. It is not woken after an Esc, and there is a limit of 20 wake-ups.
- Limits: 4 threads at once (`--max-threads`), 2 levels deep (`--max-depth`), 64 in total. A waiting thread does not take up a slot.
- With `worktree: true` the thread works in `<pib directory>/worktrees/...`, on a `pib/...` branch. **Worktrees are never deleted automatically.**
- Threads are saved next to the session and are still available when it is resumed.
- Threads are available in the UI (on by default; `--no-threads` turns them off) and in `-p` / `--mode json` with `--threads`. `--mode rpc` on its own does not offer them.

In the UI:

| Command | What it does |
|---|---|
| `/threads` | List the threads |
| `/go <id\|name>` | Watch and talk to a thread (`/main` to return) |
| `/stop <id\|name>` | Stop a thread |
| `/model`, `/thinking` | Show or change the model and thinking level |
| `/new`, `/resume`, `/tree`, `/fork`, `/clone`, `/name` | Sessions |
| `/compact`, `/session`, `/quit` | Compact, show cost, exit |
| `!command`, `!!command` | Shell (`!!` stays out of the conversation) |

Enter sends (while the agent works, the message is delivered after the current tool calls), Alt+Enter sends when it stops, Ctrl+J adds a line, Esc interrupts, Ctrl+C twice quits.

## Compatibility with pi

Ported: the `read`, `bash`, `edit` and `write` tools (same results in 29 cases compared with pi 1.12.0), JSONL v3 sessions with branches, compaction, retries, `AGENTS.md`/`CLAUDE.md`, skills, prompt templates, `@file` (images too), text, JSON and RPC modes, and the Anthropic messages and OpenAI chat completions APIs (compatible providers included).

**Not ported:**

- TypeScript extensions (except through `--engine pi`), MCP, themes and the `pi install/update/list/config/auth/mcp` commands.
- OAuth and subscriptions, `/login`, the `openai-responses` API.
- Flags: `--agent-dir`, `--exclude-tools`, `--no-builtin-tools`, `--extension`, `--no-extensions`, `--no-mcp`, `--export`, `--fork`, `--session-id`, `--models`, `--skill`, `--theme`, `--use-theme`, `--no-themes`, `--tui-mode`, `--verbose`.
- The `sessionDir` setting, image resizing, fuzzy matching with Unicode normalization in `edit`, file autocompletion and image pasting in the editor, `/reload`, `/export`.

## Performance

Measured with a local mock model, so this is **the cost of the program alone**, with no network and no model. M1 Max, medians of 7 runs (3 for the rows with 8 processes or threads and for the UI), alternating pi and pib because the machine was heavily loaded (load average 120–220). pi 1.12.0 on Node 24; pi 1.5.0 performs almost the same as pi 1.12.0. Memory is resident size, shared system libraries included.

### Over `https`, as with a real provider

| Scenario | pi | pib |
|---|---|---|
| One turn (`-p`) | 435 ms · 145 MB | 37 ms · 10 MB |
| Reply of 20,000 chunks | 828 ms · 239 MB | 107 ms · 14 MB |
| 30 `read` calls | 1206 ms (23 ms/call) · 295 MB | 521 ms (16 ms/call) · 36 MB |
| 30 `bash` calls | 939 ms (16 ms/call) · 183 MB | 282 ms (8 ms/call) · 11 MB |
| Resume 803 messages | 388 ms · 152 MB | 48 ms · 21 MB |
| 8 processes at once | 1971 ms · 1303 MB | 1196 ms · 80 MB |
| Main + 8 threads | — | 1268 ms · 99 MB |

TLS comes from libcurl, because Blood's own is unaudited; pib speaks HTTP/1.1 over it and keeps the connection open between requests, so only the first one pays for the handshake. Against real servers (rejected requests with an invalid key, so no model time) the first request took 280–460 ms and the next ones about 90–120 ms.

libcurl adds about 4 MB to each process's resident size, most of it shared between processes: an idle session's private memory is 1.7 MB.

### Over `http`

| Scenario | pi | pib |
|---|---|---|
| `--version` | 207 ms · 128 MB | 9 ms · 6 MB |
| One turn (`-p`) | 302 ms · 142 MB | 10 ms · 8 MB |
| Reply of 20,000 chunks | 557 ms · 234 MB | 55 ms · 9 MB |
| 30 `read` calls | 805 ms (15 ms/call) · 283 MB | 227 ms (7 ms/call) · 34 MB |
| 30 `bash` calls | 573 ms (9 ms/call) · 178 MB | 172 ms (5 ms/call) · 8 MB |
| Resume 803 messages | 344 ms · 150 MB | 32 ms · 19 MB |
| RPC ready · idle memory | 307 ms · 133 MB | 8 ms · 7 MB |
| Idle UI | 144 MB | 14 MB |
| 8 processes at once | 2058 ms · 1288 MB | 1177 ms · 60 MB |
| Main + 8 threads | — | 1215 ms · 76 MB |

The binary is 1.5 MB; pi is 165 MB of `node_modules` plus 122 MB of Node.

With `--engine pi`, 8 threads take 4.4 s and 1.5 GB (a single, earlier measurement): the hub weighs almost nothing, each pi is the expensive part.

To reproduce:

```sh
python3 bench/bench.py --agent pi=/path/to/pi --agent pib=./bin/pib          # add --tls for https
```

Saved results are in `bench/results/`.

## Good to know

- With an Anthropic key the default model is Claude Opus 5.6, which requires 30-day data retention. Under zero data retention, use `--provider anthropic --model claude-opus-5-5`.
- As in pi, there are no permissions and no sandbox: `bash` runs whatever the model asks for. A key written as `!command` in `models.json` or `auth.json` is also executed.
- Commands don't get the provider keys in their environment: neither the usual variables (`ANTHROPIC_API_KEY`...) nor the ones named in `models.json`. `"bashApiKeys": true` in your `settings.json` passes them on. This avoids accidental leaks; a command that goes looking for a key can still find it. It does not apply to `--engine pi`.
- `https` honors `https_proxy`, `all_proxy`, `no_proxy`, `CURL_CA_BUNDLE`, `SSL_CERT_FILE` and `SSL_CERT_DIR`. It does not read `~/.curlrc`.
- An idle `https` connection is reused for up to 60 seconds. If the server closed it meanwhile, pib reconnects and sends the request again.
- With the official Anthropic API, pib enables server-side fallbacks by default (`fallbacks: "default"`): if the model declines a request, the API may retry it on another one. It also asks for `eager_input_streaming` on tools, and for thinking blocks that don't match the conversation to be dropped instead of failing the request.
- `--thinking off` does not ask for any thinking level: each model applies its own default. Recent Claude models may still think.

## Tests

```sh
blood test                              # unit tests (65)
python3 tests/e2e.py                    # end to end (55), with the mock model; PI=/path/to/pi
PI=/path/to/pi python3 tests/parity.py  # tools return the same as in pi (29 cases)
```

## Code

The source is Blood. GitHub shows it as Rust because it does not support Blood yet and Rust has the closest syntax (see `.gitattributes`).

| File | Contents |
|---|---|
| `src/agent.blood` | Agent loop |
| `src/llm.blood`, `src/http.blood`, `src/curl.blood` | Model APIs, HTTP and TLS |
| `src/tools.blood`, `src/edit.blood`, `src/bash.blood`, `src/truncate.blood` | Tools |
| `src/session.blood`, `src/compaction.blood` | Sessions and compaction |
| `src/hub.blood`, `src/thread_tools.blood`, `src/pi_engine.blood` | Threads |
| `src/trust.blood`, `src/config.blood`, `src/setup.blood` | Project trust, configuration and session setup |
| `src/tui.blood`, `src/editor.blood` | Interactive UI |
| `src/rpc.blood`, `src/print.blood`, `src/hub_print.blood` | Non-interactive modes |
| `bench/`, `tests/` | Mock model, benchmarks and tests |

## License

[MIT](LICENSE). pib derives from pi, also under the MIT license: see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md). pib is an independent project, not affiliated with pi or Blood.
