# pib

[pi](https://github.com/earendil-works/pi) rewritten in [Blood](https://github.com/anomalyco/blood), plus what pi was missing: a **main session that launches other sessions as threads**, talks to them, watches them and collects their reports.

**Status: prototype.** Blood is in pre-alpha (v0.0.26). Everything has been tested against a local mock model, **never against a real API**, and only on macOS (Apple Silicon).

## Build

You need Blood 0.0.26, `curl` (for `https`) and `git` (only for threads with a worktree). Node and Python are only needed for the tests and benchmarks.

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
./bin/pib --engine pi                   # run every session on your installed pi
./bin/pib --help
```

Keys come from `--api-key`, `models.json`, `auth.json` (`api_key` entries only) or environment variables. pib has **no** OAuth or subscription login: if you use pi with a subscription, `--engine pi` makes every session a real `pi`, with its own login.

Config directory: `PIB_AGENT_DIR`, else `PI_CODING_AGENT_DIR`, else `~/.pib`. `models.json` and `settings.json` use pi's formats.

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
- Flags: `--agent-dir`, `--approve`/`--no-approve`, `--exclude-tools`, `--no-builtin-tools`, `--extension`, `--no-extensions`, `--no-mcp`, `--export`, `--fork`, `--session-id`, `--models`, `--skill`, `--theme`, `--use-theme`, `--no-themes`, `--tui-mode`, `--verbose`.
- The `sessionDir` setting, image resizing, fuzzy matching with Unicode normalization in `edit`, file autocompletion and image pasting in the editor, `/reload`, `/export`.

## Performance

Measured with a local mock model, so this is **the cost of the program alone**, with no network and no model. M1 Max, medians of 7 runs (3 for the rows with 8 processes or threads and for the UI), alternating pi and pib because the machine was heavily loaded (load average 40–160). pi 1.12.0 on Node 24; pi 1.5.0 performs almost the same as pi 1.12.0.

### Over `http`

| Scenario | pi | pib |
|---|---|---|
| `--version` | 240 ms · 127 MB | 9 ms · 2 MB |
| One turn (`-p`) | 381 ms · 141 MB | 17 ms · 3 MB |
| Reply of 20,000 chunks | 752 ms · 232 MB | 87 ms · 5 MB |
| 30 `read` calls | 1233 ms · 282 MB | 388 ms · 30 MB |
| 30 `bash` calls | 901 ms · 179 MB | 374 ms · 4 MB |
| Resume 803 messages | 697 ms · 149 MB | 83 ms · 14 MB |
| RPC ready · idle memory | 422 ms · 133 MB | 10 ms · 3 MB |
| Idle UI | 140 MB | 6 MB |
| 8 processes at once | 2129 ms · 1297 MB | 1260 ms · 25 MB |
| Main + 8 threads | — | 1354 ms · 34 MB |

The binary is 1.5 MB; pi is 165 MB of `node_modules` plus 122 MB of Node.

With `--engine pi`, 8 threads take 4.4 s and 1.5 GB (a single measurement): the hub weighs almost nothing, each pi is the expensive part.

### Over `https`, as with a real provider

| Scenario | pi | pib |
|---|---|---|
| One turn (`-p`) | 409 ms | **49 ms** |
| Reply of 20,000 chunks | 635 ms | **64 ms** |
| Resume 803 messages | 492 ms | **102 ms** |
| 30 `read` calls | **1297 ms** (25 ms/call) | 2635 ms (86 ms/call) |
| 30 `bash` calls | **975 ms** (19 ms/call) | 1582 ms (51 ms/call) |
| 8 processes at once | 2178 ms · 1308 MB | **1363 ms · 71 MB** |
| Main + 8 threads | — | 1570 ms · 79 MB |

**pib loses in tool loops here.** pi keeps the connection open; pib runs one `curl` per request, which starts a process and repeats the TLS handshake every time (`curl` is used because Blood's own TLS is unaudited). With a remote API, each request also pays the network round trips of the handshake. That is small next to model replies that take seconds, but it is not zero. The fix is to reuse connections: native TLS once Blood's can be trusted, or a persistent helper process.

To reproduce:

```sh
python3 bench/bench.py --agent pi=/path/to/pi --agent pib=./bin/pib          # add --tls for https
```

Saved results are in `bench/results/`.

## Good to know

- With an Anthropic key the default model is Claude Opus 5.6, which requires 30-day data retention. Under zero data retention, use `--provider anthropic --model claude-opus-5-5`.
- **There is no trust prompt.** Project resources (`.pib/`, `.pi/`, `.agents/skills`, `AGENTS.md`, `CLAUDE.md`) are loaded without asking. Be careful with repositories you don't trust.
- As in pi, there are no permissions and no sandbox: `bash` runs whatever the model asks for. A key written as `!command` in `models.json` or `auth.json` is also executed.
- Over `https`, headers (with the key) reach `curl` through stdin, not its arguments; the request body goes in a `0600` temporary file that is deleted afterwards.
- With the official Anthropic API, pib enables server-side fallbacks by default (`fallbacks: "default"`): if the model declines a request, the API may retry it on another one. It also asks for `eager_input_streaming` on tools, and for thinking blocks that don't match the conversation to be dropped instead of failing the request.
- `--thinking off` does not ask for any thinking level: each model applies its own default. Recent Claude models may still think.

## Tests

```sh
blood test                              # unit tests (60)
python3 tests/e2e.py                    # end to end (32), with the mock model; PI=/path/to/pi
PI=/path/to/pi python3 tests/parity.py  # tools return the same as in pi (29 cases)
```

## Code

The source is Blood. GitHub shows it as Rust because it does not support Blood yet and Rust has the closest syntax (see `.gitattributes`).

| File | Contents |
|---|---|
| `src/agent.blood` | Agent loop |
| `src/llm.blood`, `src/http.blood` | Model APIs and transport |
| `src/tools.blood`, `src/edit.blood`, `src/bash.blood`, `src/truncate.blood` | Tools |
| `src/session.blood`, `src/compaction.blood` | Sessions and compaction |
| `src/hub.blood`, `src/thread_tools.blood`, `src/pi_engine.blood` | Threads |
| `src/tui.blood`, `src/editor.blood` | Interactive UI |
| `src/rpc.blood`, `src/print.blood`, `src/hub_print.blood` | Non-interactive modes |
| `bench/`, `tests/` | Mock model, benchmarks and tests |
