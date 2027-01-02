# Contributing to pib

Thanks for taking a look. pib is a young alpha, so small things count: a bug report, a test on a machine we don't have, a clearer sentence in the docs.

pib itself can help you: ask it to change pib, and it reads `pib self guide` for the steps and `pib docs blood` for the language.

## Setup

You need the Xcode Command Line Tools on macOS with Apple Silicon, or Clang 16 or newer and the libcurl headers on Linux (`sudo apt install clang libcurl4-openssl-dev` on Ubuntu 24.04). The first build takes about half a minute.

```sh
curl -fsSL https://blood-lang.org/install.sh | sh      # Blood, if you don't have it
export PATH="$HOME/.blood/bin:$PATH"
git clone https://github.com/gilbertsahumada/pib.git
cd pib
blood build pib.main -o bin/pib
bin/pib
```

The tests also need Node, Python 3 and `git`; there is nothing to install with npm or pip. While you work:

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
python3 tests/layers.py                 # no file uses a layer above its own; see docs/architecture.md
python3 tests/cleanup.py                # what /clean may never lose, without pib or a model
python3 tests/install.py                # install.sh, against a stand-in for the releases
```

`tests/e2e.py` tests `bin/pib`, so build first. A test that fails leaves its folder behind and prints where it is.

Some tests compare pib with pi or run pi inside it. They are skipped if you don't have it; to include them, install pi and give its path:

```sh
PI=/path/to/pi python3 tests/e2e.py
PI=/path/to/pi python3 tests/parity.py  # the tools return the same as pi's
blood build pib.probe.main -o bin/pib-probe
node tests/providers.mjs /path/to/node_modules   # the requests to every model are the same as pi's
node tests/edits.mjs /path/to/node_modules       # thousands of random edits end the same
node tests/search.mjs /path/to/node_modules      # hundreds of grep, find and ls calls answer the same
node tests/keyboard.mjs /path/to/node_modules    # random keys, trees and searches end the same
node tests/inventory.mjs /path/to/node_modules   # what pib lacks is written down
```

The ones that end in `.mjs` take the `node_modules` folder where pi is installed.

`tests/providers.mjs` makes both programs write their requests for the same conversations and read the same replies, without a network. Add a provider's name to check only that one, and `--show` for longer output. What pib does differently on purpose is listed in the test.

`tests/inventory.mjs` goes through everything pi has (options, commands, tools, settings, keys, RPC, environment variables) and looks for it in pib. It also has the same RPC conversation with both and compares every answer and event. It fails when something is missing or different and `tests/inventory.json` does not say so, when the note is no longer true, and when something is ported but no test uses it. After you port something, take it out of that file and run it with `--write`, which updates [Compatibility](docs/pi-compatibility.md). `--list` prints every item.

No test calls a real model. If you try your change with one, set `--max-cost`.

`tests/e2e.py` also runs `tests/e2e_tui.py`, the interface, `tests/e2e_crew.py`, [the threads at work](docs/usage.md#the-threads-at-work), `tests/e2e_columns.py` and `tests/e2e_columns_projects.py`, [the view with columns](docs/usage.md#the-view-with-columns), `tests/e2e_swarm.py`, [what goes wrong with many threads](docs/architecture.md#what-goes-wrong-and-what-happens-then), `tests/e2e_grind.py`, [`grind it`](docs/threads.md#grinding), `tests/e2e_delusional.py`, [`delusional:`](docs/threads.md#delusional), `tests/e2e_pause.py`, [the spending limit as a pause](docs/usage.md#spending-limit), `tests/e2e_projects.py`, [projects](docs/usage.md#projects), `tests/e2e_review.py`, what a review of the code found, `tests/e2e_plan.py`, [limits with a plan](docs/usage.md#with-a-plan), `tests/e2e_plugins.py`, `tests/e2e_plugin_events.py` and `tests/e2e_plugin_ts.py`, [plugins](docs/plugins.md) (those in TypeScript also with Bun and Deno, if you have them), `tests/e2e_effects.py`, [effects](docs/usage.md#effects), `tests/e2e_thread_model.py`, [the model of the threads](docs/threads.md#their-model), `tests/e2e_sessions.py`, [a session for one pib at a time](docs/usage.md#sessions), `tests/e2e_cleanup.py`, [what is left on the disk](docs/threads.md#what-is-left-on-the-disk), `tests/e2e_hub_rpc.py`, [another program that drives pib](docs/rpc.md), `tests/e2e_work.py`, [its work](docs/threads.md#its-work), `tests/e2e_self.py`, [what pib carries of itself](docs/usage.md#its-own-documentation-and-source), and `tests/e2e_login.py`, signing in. That one runs its own OpenAI and OpenRouter: `PIB_SIGNIN_SERVER` puts a server of this machine in their place, and `PIB_BROWSER` a program in the browser's. `tests/e2e_mcp_signin.py`, [signing in to MCP servers](docs/mcp.md#signing-in), has a service of its own too.

GitHub runs all of this on Linux for every pull request that touches the code, and compares pib with a pinned version of pi. The Macs run it after the merge, because GitHub often has none free. If your change may behave differently on macOS (processes, signals, the terminal, files), test your branch there before it is merged: Actions → Tests → Run workflow, or `gh workflow run tests.yml --ref <branch>`.

## Releases

1. Change `VERSION` in `src/cli.blood`, the only place that has it. In `docs/changelog.md`, give what is under `Unreleased` a heading with that version and the date. Merge both.
2. Wait until the tests of `main` have passed, those on macOS too. Then tag that commit and push the tag: `git tag v0.1.3-alpha && git push origin v0.1.3-alpha`.

The [release workflow](.github/workflows/release.yml) fails if the tag and `VERSION` differ, or if the changelog has nothing for that version: that part becomes the notes of the release. It builds pib for each system, installs every archive with `install.sh` in clean containers and Macs, and then publishes the release, with SHA-256 sums and a record of where each file was built. Started by hand (Actions → Release → Run workflow), it does all but publish.

A version such as `0.1.3-alpha` says that it is an alpha in its title and notes. Don't mark it as a prerelease on GitHub: `install.sh` would not find it.

`tools/release.sh` does the building and also works on your machine. What it builds carries its own source: the files that git tracks, as they are on disk. On Linux the same source gives the same bytes, here and on GitHub; on macOS they also depend on the version of Xcode. To try the archives in the systems they are for, with Docker:

```sh
python3 tests/install.py --dist dist --images ubuntu:22.04 debian:12 fedora:latest
```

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
| `src/words.blood`, `src/system.blood` | Small things that every file uses: what is done to a text, and what is asked of the machine |
| `src/providers.blood`, `src/cloud.blood`, `src/catalog_data.blood` | Providers, accounts and the catalog of models, generated by `tools/gen_catalog.py` |
| `src/accounts.blood`, `src/login.blood`, `src/tui_login.blood`, `src/plans.blood` | `auth.json`, connecting and disconnecting providers, `pib auth`, `/login`, and the plans that work with a key |
| `src/signin.blood`, `src/chatgpt.blood`, `src/rsa.blood` | Signing in with ChatGPT and OpenRouter, using and renewing a ChatGPT plan, and checking who signed in |
| `src/request.blood`, `src/history.blood`, `src/levels.blood`, `src/strict.blood` | What every request needs: headers, a history the model accepts, thinking levels, strict tools |
| `src/server_thread.blood` | Anthropic's message threads: what the API already has of a conversation |
| `src/anthropic.blood`, `src/openai_chat.blood`, `src/responses.blood`, `src/google.blood`, `src/mistral.blood`, `src/bedrock.blood`, `src/pi_messages.blood` | One module for each API: its requests and its replies |
| `src/llm.blood`, `src/assemble.blood`, `src/http.blood`, `src/curl.blood` | Sending a request, putting the reply together, HTTP and TLS |
| `src/tools.blood`, `src/edit.blood`, `src/diff.blood`, `src/search.blood`, `src/bash.blood`, `src/truncate.blood` | Tools |
| `src/guard.blood` | The files that `write` and `edit` leave alone, and the one that `read` and `grep` don't show |
| `src/plugins.blood`, `src/plugin_*.blood`, `src/agent_plugins.blood`, `src/hub_plugins.blood` | [Plugins](docs/plugins.md): the ones that the user allowed, compiling and asking them, those that stay, `pib plugins`, what they ask and tell the user, and their place in the agent loop |
| `src/self_pack.blood`, `src/genome.blood`, `src/self_cli.blood`, `src/self_guide.blood`, `src/blood_docs.blood`, `src/pack_main.blood` | [What pib carries of itself](docs/usage.md#its-own-documentation-and-source): which files go in, the constant that has them in a build (empty here, and it stays so), `pib docs` and `pib self`, what the model is told, the documentation of Blood, and the program that packs for `tools/release.sh` |
| `src/prompt.blood`, `src/skills.blood`, `src/ignore.blood` | System prompt, context files, prompt templates and skills |
| `src/session.blood`, `src/compaction.blood`, `src/aside.blood` | Sessions, compaction and side questions |
| `src/hub.blood`, `src/hub_pool.blood`, `src/hub_mail.blood`, `src/hub_ledger.blood`, `src/pause.blood`, `src/hub_tools.blood`, `src/hub_route.blood` | Threads: the core, their processes, messages and reports, what they spent, the pause at the limit, their tools, and who takes each question |
| `src/thread_life.blood` | The states of a thread and every way from one to another |
| `src/pause_view.blood` | The pause at the limit as it is seen, and the Enter that goes on |
| `src/orders.blood` | What a word in a message (`swarm it`, `grind it`, `delusional:`) asks for, and what the model is told about it |
| `src/watch.blood`, `src/bell.blood` | Waiting for every session, the keyboard, signals and the size of the window at once |
| `src/work.blood`, `src/work_jobs.blood`, `src/work_view.blood`, `src/work_json.blood` | [Its work](docs/threads.md#its-work): what a thread changed in its worktree, putting it in your folder, and removing the worktree. The logic and its git scripts, the runs the hub steps through, the commands and keys, and the answers in JSON |
| `src/thread_model.blood`, `src/thread_model_view.blood` | [The model of the threads](docs/threads.md#their-model): who chooses it, whether it can be used, and its lists in `/settings` |
| `src/thread_tools.blood`, `src/word_tools.blood`, `src/pi_engine.blood` | How the model sees the thread tools, when it gets those of a word, and running pi in the threads |
| `src/trust.blood`, `src/config.blood`, `src/settings_file.blood`, `src/setup.blood` | Project trust, configuration and session setup |
| `src/tui*.blood`, `src/crew.blood`, `src/editor.blood`, `src/keys.blood`, `src/picker.blood`, `src/complete.blood`, `src/at_files.blood`, `src/drops.blood`, `src/thumbs.blood`, `src/tree_view.blood` | The interface: its loop and commands, what stays on screen (`tui_transcript`), what moves (`tui_live`), the threads at work as the block draws them (`crew`), and the box, keys and lists (`at_files`: the files after `@`; `drops`: what is dropped on the terminal; `thumbs`: how images look on it) |
| `src/changes.blood`, `src/crew_ledger.blood` | What a thread changes on disk, also through `bash`, and whose a change is when several work in the same folder |
| `src/crew_state.blood`, `src/pulse.blood` | What the threads at work are, as the hub keeps them: their changes, tests, questions and who needs the user, and what each one did and when |
| `src/terminal.blood` | Taking the keyboard from the terminal, with what was already typed, and giving it back |
| `src/effects.blood`, `src/repaint.blood` | The blood in the branches and [how a swarm appears](docs/usage.md#effects), and writing only what changed of what moves |
| `src/board.blood` | The board of threads |
| `src/projects.blood`, `src/project_facts.blood`, `src/project_open.blood` | The list of projects on disk, what is known of each one, and opening them |
| `src/projects_view.blood`, `src/project_form.blood` | How they are drawn: the list and the form |
| `src/columns.blood`, `src/columns_threads.blood`, `src/columns_projects.blood`, `src/terminal_guard.blood` | The view with columns: its chat, its threads, the projects, and leaving the terminal as it was even if pib is killed |
| `src/icons.blood`, `fonts/` | The icons, and the font that has them. `python3 fonts/build.py` makes it again from the drawings in `fonts/icons` |
| `src/markdown_text.blood` | What a line of Markdown says, and the first thing that a report says, without how they look |
| `src/paint.blood`, `src/spans.blood`, `src/markdown.blood`, `src/highlight.blood`, `src/cards.blood`, `src/pulse_view.blood`, `src/word_light.blood` | How it looks: colors, styled text, Markdown, code, a card for each tool, the strip of what each thread did, and the light of words such as `swarm it` |
| `src/welcome.blood` | What a new person sees, until there is an account |
| `src/rpc.blood`, `src/print.blood`, `src/hub_print.blood` | Non-interactive modes |
| `install.sh`, `tools/release.sh` | Installing pib, and building what a release has |
| `bench/` | Benchmarks against pi: [weight of the program, many agents, builds and tasks solved](docs/performance.md), `compare.py`, which compares two builds of pib, `block.py`, which measures the interface while many agents work, and `manual/`, which tries if [the note about Blood's manual](docs/performance.md#does-telling-the-model-about-bloods-manual-help) helps |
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
- **Providers.** Only Anthropic has been tried for real. If you have an account with [another one](docs/providers.md), try it and tell us how it went.
- **The editor.** Completing file names and pasting images.
- **Missing parts of pi.** There is a [list](docs/pi-compatibility.md#not-ported-yet). Start with one of the small ones.

## Pull requests

- For anything big, open an issue first so we can agree on the approach.
- Add a test that fails without your change. For behavior people can see, that is usually one in `tests/e2e.py`.
- pib behaves like pi unless there is a reason not to. If yours differs, say why and note it in `docs/`.
- Run `blood test` and `python3 tests/e2e.py` before you send it.
- With your branch up to date with `main`, run `python3 bench/compare.py origin/main bin/pib` too. It takes about a minute and says whether your change makes pib [heavier](docs/performance.md#does-a-change-make-pib-heavier). Put what it calls `HEAVIER` in the pull request, with the reason why it is worth it.
- If whoever uses pib will notice, add a line to `Unreleased` in `docs/changelog.md`: what they can do now, not how it is made.
- Code, comments, commits and issues are in English.

## Reporting bugs

Tell us the command, what you expected, what happened, and your macOS or Linux version. Session files help, but they hold the whole conversation, including file contents: read them before you share one, and never post an API key. For a security problem, follow [SECURITY.md](SECURITY.md) instead.
