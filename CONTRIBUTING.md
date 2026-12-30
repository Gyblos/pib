# Contributing to pib

Thanks for taking a look. pib is a young prototype, so small things count: a bug report, a test on a machine we don't have, a clearer sentence in the docs.

## Setup

Follow the [quick start](README.md#quick-start) to install Blood and build pib. The tests also need Node, Python 3 and `git`; there is nothing to install with npm or pip.

```sh
blood check                             # type-check, almost instant
blood build pib.main -o bin/pib         # build
```

## Try it without a key

The repository has a mock model that needs no account and costs nothing. Start it:

```sh
node bench/mock-llm.mjs --port 8799
```

In another terminal, point pib at it with a throwaway configuration:

```sh
export PIB_AGENT_DIR="$(mktemp -d)"
cat > "$PIB_AGENT_DIR/models.json" <<'EOF'
{"providers": {"mock": {"baseUrl": "http://127.0.0.1:8799/v1", "api": "openai-completions",
  "apiKey": "none", "models": [{"id": "mock-model"}]}}}
EOF
bin/pib --model mock/mock-model
```

It answers `noted:` and your message, unless the message carries a script with the replies to play:

```text
<<SCN {"steps": [{"tool": "bash", "args": {"command": "ls"}}, {"text": "Done."}]} SCN>>
```

## Tests

```sh
blood test                              # unit tests, next to the code they test
python3 tests/e2e.py                    # the real binary against the mock model
python3 tests/e2e.py threads tui_chat   # only some of them
```

`tests/e2e.py` tests `bin/pib`, so build first. A test that fails leaves its folder behind and prints where it is.

Some tests compare pib with pi or run pi inside it. They are skipped if you don't have it; to include them, install pi and give its path:

```sh
PI=/path/to/pi python3 tests/e2e.py
PI=/path/to/pi python3 tests/parity.py  # the tools return the same as pi's
```

No test calls a real model. If you try your change with one, set `--max-cost`.

GitHub runs all of this on Linux for every pull request that touches the code, and compares pib with a pinned version of pi. While the repository is private, macOS only runs when someone starts it by hand (Actions → Tests → Run workflow).

## Finding your way around

A session is an agent loop that talks to a model and runs tools. The interface does not contain one: it runs each session as a `pib --mode rpc` process and passes messages between them. That is the hub.

```text
interface or -p --threads
          │
         hub ──┬── main session   (pib --mode rpc)
               ├── thread t1      (pib --mode rpc)
               └── thread t2      (pib --mode rpc)
```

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
| `bench/bench.py`, `bench/quality.py` | Benchmarks against pi: [weight of the program and tasks solved](docs/performance.md) |
| `bench/mock-llm.mjs`, `tests/` | Mock model and tests |

GitHub shows the code as Rust because it does not support Blood yet and Rust has the closest syntax.

## If Blood is new to you

It reads a lot like Rust. Three things to know before you start:

- A function lists the system services it uses, as in `needs { std.sys.Fs }`. If the compiler asks for one, add it to the signature.
- `$name` inside a string inserts a value, so a literal dollar sign is written `$$`.
- `blood guide` has the manual, and `blood guide ffi` or any other topic opens a chapter.

The version is pinned in `package.blood`. Blood changes fast, so please leave upgrades to their own pull request.

## Where to start

- **Linux.** The tests pass on Ubuntu, but nobody has used the interface there for real work. Try it in your terminal and tell us what looks wrong.
- **Other providers.** OpenAI and OpenRouter have only been tested with the mock model.
- **The editor.** Completing file names and pasting images.
- **Missing parts of pi.** There is a [list](docs/pi-compatibility.md#not-ported). `/export` and `/reload` are among the small ones.

## Pull requests

- For anything big, open an issue first so we can agree on the approach.
- Add a test that fails without your change. For behavior people can see, that is usually one in `tests/e2e.py`.
- pib behaves like pi unless there is a reason not to. If yours differs, say why and note it in `docs/`.
- Run `blood test` and `python3 tests/e2e.py` before you send it.
- Code, comments, commits and issues are in English.

## Reporting bugs

Tell us the command, what you expected, what happened, and your macOS or Linux version. Session files help, but they hold the whole conversation, including file contents: read them before you share one, and never post an API key. For a security problem, follow [SECURITY.md](SECURITY.md) instead.
