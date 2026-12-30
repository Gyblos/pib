# Using pib

[Commands](#commands-in-the-interface) · [Without the interface](#without-the-interface) · [Keys and configuration](#keys-and-configuration) · [Sessions](#sessions) · [Settings](#settings) · [Tools](#tools) · [Project trust](#project-trust) · [Spending limit](#spending-limit) · [Good to know](#good-to-know)

`pib --help` lists every option.

## Commands in the interface

| Command | What it does |
|---|---|
| `/threads` | List the threads |
| `/go <id\|name>` | Watch and talk to a thread (`/main` to return) |
| `/stop <id\|name>` | Stop a thread |
| `/model`, `/thinking` | Show or change the model and thinking level |
| `/new`, `/resume`, `/tree`, `/fork`, `/clone`, `/name` | Sessions |
| `/compact`, `/session`, `/quit` | Compact, show cost, exit |
| `!command`, `!!command` | Shell (`!!` stays out of the conversation) |
| `/max-cost`, `/trust` | Show or change the [spending limit](#spending-limit) and the [trust](#project-trust) in this folder |

Enter sends (while the agent works, the message is delivered after the current tool calls), Alt+Enter sends when it stops, Ctrl+J adds a line, Esc interrupts, Ctrl+C twice quits.

## Without the interface

```sh
pib -p "summarize this repository"        # print the answer and exit
pib -p @notes.md @screenshot.png "..."    # attach files
git diff | pib -p "review this"           # piped input goes first
pib --mode json "..."                     # every event as a JSON line
pib --mode rpc                            # drive it over JSON lines on stdin and stdout
```

Add `--threads` to `-p` or `--mode json` to let the model use [threads](threads.md). As in pi, `-p` reads piped input until it closes: in a script that leaves stdin open, add `< /dev/null`.

## Keys and configuration

The key of a provider comes from, in this order, `--api-key`, `auth.json` (`api_key` entries only), `models.json`, or its environment variable: `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY` and so on. [Model providers](providers.md) lists the 40 there are and what each one needs. pib does not read `.env` files.

pib has **no** OAuth or subscription login. If you use pi with a subscription, `--engine pi` makes every session a real `pi`, with its own login.

The configuration directory is `PIB_AGENT_DIR`, else `PI_CODING_AGENT_DIR`, else `~/.pib`. Its `models.json` and `settings.json` use pi's formats; [Compatibility](pi-compatibility.md) says which settings count.

## Sessions

Every session is saved, unless you use `--no-session`, in pi's format and one folder for each project.

```sh
pib -c                             # continue the last one of this project
pib --session 01a2                 # open one by its file or the start of its id
pib --session-id nightly -p "..."  # the one with exactly this id, new if there is none
pib --fork 01a2                    # work on a copy, even of another project's session
pib --export session.jsonl         # turn one into a web page
```

The page is plain HTML without scripts. It has everything that the session has, so look at it before you share it.

## Settings

`settings.json` in the configuration directory holds yours, and `.pib/settings.json` or `.pi/settings.json` the ones of a project that you [trust](#project-trust). These are the most useful; the names are pi's.

| Setting | What it does |
|---|---|
| `defaultProvider`, `defaultModel`, `defaultThinkingLevel` | Where a new session starts |
| `modelThinkingLevels` | The thinking level of some models: `{"anthropic/claude-opus-5-6": "high"}` |
| `enabledModels` | The models to switch among, as with `--models`: `["anthropic/*", "*sonnet*:high"]` |
| `thinkingBudgets` | Tokens to think with, for models that take a number: `{"low": 3000}` |
| `compaction` | When to summarize: `enabled`, `reserveTokens`, `keepRecentTokens`, and `modelOverrides` for one model |
| `retry` | What to do when a request fails: `maxRetries`, `baseDelayMs`, and `provider` for retries that nobody sees |
| `httpProxy`, `httpIdleTimeoutMs` | The proxy, and how long a provider may be silent (5 minutes) |
| `shellPath`, `shellCommandPrefix` | The shell of `bash`, and what goes before every command |
| `skills`, `prompts` | More files and folders to load. `!pattern` leaves some out |
| `images.blockImages` | Never send images |
| `sessionDir` | Where to save sessions |
| `quietStartup` | Start without the first lines (`true`), or with only them (`"header"`) |

`PI_CACHE_RETENTION=long` asks the provider to keep its cache for longer: an hour with Claude, where writing to it costs more. It pays off when you take more than five minutes between messages.

## Tools

The model starts with `read`, `bash`, `edit` and `write`. There are three more: `grep` searches in files, `find` looks for files and `ls` lists a folder. With `bash` the model can already do all that, so they are for sessions that go without it:

```sh
pib --tools read,grep,find,ls "how does this work?"    # it can look but not touch
pib --tools +grep,-write                               # change the usual ones
pib --exclude-tools bash                               # all but this one
```

`"defaultTools": ["+grep", "-write"]` in `settings.json` does the same for every session. A project's list replaces yours, unless it only has entries with `+` and `-`.

`grep` and `find` need [ripgrep](https://github.com/BurntSushi/ripgrep) and [fd](https://github.com/sharkdp/fd). pib uses the ones in its `bin` folder or on your system. If there are none, the first search downloads their latest release from GitHub over HTTPS, as pi does. `--offline` or `PI_OFFLINE=1` prevents it. It is the only time that pib contacts anything but the model provider.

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
- Costs come from list prices, not from your bill. OpenRouter says what each reply cost, and pib uses that. The model needs a known price: those in the catalog have one, others need `"cost"` in `models.json`. With `--engine pi`, prices are pi's.

## Good to know

- With an Anthropic key the default model is Claude Opus 5.6, which requires 30-day data retention. Under zero data retention, use `--provider anthropic --model claude-opus-5-5`.
- Tools are sent as *strict* to the models that allow it, so that they can't write malformed calls. If the provider refuses, pib sends them again without that.
- As in pi, there are no permissions and no sandbox: `bash` runs whatever the model asks for. A key written as `!command` in `models.json` or `auth.json` is also executed.
- Commands don't get the provider keys in their environment: neither the usual variables (`ANTHROPIC_API_KEY`...) nor the ones named in `models.json`. `"bashApiKeys": true` in your `settings.json` passes them on. This avoids accidental leaks; a command that goes looking for a key can still find it. It does not apply to `--engine pi`.
- `https` honors `https_proxy`, `all_proxy`, `no_proxy`, `CURL_CA_BUNDLE`, `SSL_CERT_FILE` and `SSL_CERT_DIR`. It does not read `~/.curlrc`.
- An idle `https` connection is reused for up to 60 seconds. If the server closed it meanwhile, pib reconnects and sends the request again.
- With the official Anthropic API, pib enables server-side fallbacks by default (`fallbacks: "default"`): if the model declines a request, the API may retry it on another one. It also asks for thinking blocks that don't match the conversation to be dropped instead of failing the request.
- With the official Anthropic API, pib sends only what is new in each request and the API puts it after the rest, as pi does. These *message threads* are in beta. The API keeps the conversation in memory for up to an hour, so they are not covered by a zero data retention agreement. The session on your disk always has everything: if the API has lost the conversation, pib sends it whole. To turn this off, put `"compat": {"supportsMessageThreads": false}` in the `anthropic` provider of `models.json`. The same field with `true` turns it on for a gateway that supports them.
- The thinking level is `medium` unless you or your settings say otherwise, as in pi. A model that lacks the level you ask for gets the closest one: recent Claude models can't turn thinking off, so `--thinking off` means `low` for them.
