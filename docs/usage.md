# Using pib

[Commands](#commands-in-the-interface) · [Several leaders](#several-leaders) · [The board](#the-board-of-threads) · [Colors and fonts](#colors-and-fonts) · [Without the interface](#without-the-interface) · [Keys and configuration](#keys-and-configuration) · [Sessions](#sessions) · [Settings](#settings) · [Tools](#tools) · [Project trust](#project-trust) · [Spending limit](#spending-limit) · [Good to know](#good-to-know)

`pib --help` lists every option.

## Commands in the interface

| Command | What it does |
|---|---|
| `/threads`, `/go <id\|name>`, `/main`, `/stop <id\|name>` | Open the [board](#the-board-of-threads), talk to a thread, come back, stop one |
| `/model`, `/thinking` | Choose the model and how much it thinks. Ctrl+S in the list makes it the usual one |
| `/scoped-models` | Choose the models that Ctrl+P goes through |
| `/new`, `/resume`, `/clone`, `/name` | Start a session, go on with another one, copy it, name it |
| `/tree` | The whole session with its branches. Go on from any point, with a summary of what you leave if you want |
| `/fork` | A new session from before one of your messages |
| `/export [path]`, `/import <path.jsonl>` | Save the session as a web page or as `.jsonl`; go on with a file from elsewhere |
| `/copy`, `/share` | Copy the last reply; upload the session as a secret gist. It asks first and needs [GitHub's `gh`](https://cli.github.com/) |
| `/compact`, `/session` | Summarize the older part now; tokens, cost and what fills the context |
| `/voice` | [Talk](#talking) instead of typing |
| `/settings`, `/reload` | Change the usual settings; read settings, keys, skills and prompts again |
| `/leaders`, `/leader`, `/close` | See, start and close [main sessions beside this one](#several-leaders) |
| `/max-cost`, `/trust` | Show or change the [spending limit](#spending-limit) and the [trust](#project-trust) in this folder |
| `/hotkeys`, `/help` | |
| `/exit`, `/quit` | Leave pib |
| `!command`, `!!command` | Shell (`!!` stays out of the conversation) |

Commands, their arguments and files after `@` are offered while you type: the arrows choose and Tab completes. In every list, typing searches.

### Keys

The keys are pi's; `/hotkeys` lists them all.

| Key | What it does |
|---|---|
| Enter, Alt+Enter | Send. While the agent works: after the current tool calls, or when it stops |
| Shift+Enter, Ctrl+J, `\` and Enter | Add a line |
| Tab, in an empty box | The [board of threads](#the-board-of-threads), once there are some |
| Left, in an empty box | The screen of [leaders](#several-leaders) |
| Alt+1 to Alt+9 | Go to that leader |
| Esc | Stop. What was waiting to be sent comes back to the box. Twice in an empty box: `/tree` |
| Alt+Up | Take back what is waiting |
| Ctrl+C twice, Ctrl+D, Ctrl+Z | Quit, quit when the box is empty, go to the shell until `fg` |
| Ctrl+L, Ctrl+P, Shift+Tab | Choose the model, next model, next thinking level |
| Ctrl+O, Ctrl+T | Show what tools give in full; hide what it thinks |
| Ctrl+R | [Talk](#talking): start and stop listening |
| Ctrl+G, Ctrl+V, Ctrl+X | Write in your own editor; paste files, an image or text; copy the last reply |

`keybindings.json` in the configuration directory changes them, in pi's format:

```json
{ "app.session.tree": "ctrl+y", "tui.input.newLine": ["shift+enter", "ctrl+j"], "app.suspend": [] }
```

### Swarms

`swarm it`, `zerg it` and `megacook` in a message start several agents at once: see [Starting a swarm](threads.md#starting-a-swarm).

### Grinding

`grind it` in a message improves one number, try by try, and pib measures each one: see [Grinding](threads.md#grinding). Meanwhile you see it under the chat:

```
  100 ms → 37 ms  2.7x   4 tries, 2 kept   $0.84 of $5   to 10 ms
  100 ms  ●─
              ·
            ●───✗─
   37 ms          ●─✗─
```

`●` is the start and each try that was kept, `·` one that was measured and not kept, and `✗` one that failed before that. Esc or `/stop grind` ends it, and what was kept stays on its branch.

### The box

The bar at its left has the color of the session that gets what you type. Inside are the model, how much it thinks, the context in use, the cost and the folder. The line below fills as the context does: it turns gold at 70% and orange at 90%.

### Talking

Ctrl+R or `/voice` starts listening, and what you say appears where the cursor is. Ctrl+R or Enter writes the last words and stops; Esc or Ctrl+C leaves the box as it was. Any other key stops it too, and does what it always does once the text is there. pib never sends the text by itself: read it, change it and press Enter.

It understands English, Spanish, Italian and Portuguese, and tells them apart. If it takes yours for another one, choose it in `/settings` → "The language you speak to pib", or give several with `"voiceLanguage": "es,en"`.

**Everything happens on your computer.** The sound is not saved or sent anywhere. For that pib needs two things that it does not come with:

- `pib-ear`, a small program that listens and writes. There is nothing to download yet, so build it from a copy of the repository: `sh voice/build.sh`. It needs [Rust](https://rustup.rs) and git, takes about 20 seconds and puts it in the `bin` folder of the configuration directory.
- Its models. The first time, pib asks before it downloads them: 38 MB from huggingface.co, 44 MB on disk. It keeps them only if they have the SHA-256 written in [`src/voice_setup.blood`](../src/voice_setup.blood). Deleting `bin/pib-ear-models` in the configuration directory removes them.

On macOS the system asks once whether your terminal may use the microphone. If you said no, pib hears only silence and tells you: allow it in System Settings → Privacy & Security → Microphone. On Linux it records with `parecord`, `arecord` or `pw-record`, the first that is installed.

`swarm it`, `zerg it`, `megacook`, `grind it` and `delusional` are not in any dictionary, so pib puts right what usually comes out in their place, such as "su armis", and says so. Undo (Ctrl+-) brings back what was heard. As they start agents that cost money, it only does it when nothing else could be meant: it often misses them, above all in a Spanish sentence, and then you have to type them. Say them in English, after a short pause. A line under the box says what Enter is about to start.

### Several leaders

A leader is a main session, the kind you talk to. One terminal has room for nine, each with its own conversation, folder, model and threads. `/leader` starts another:

```
/leader                  in this folder
/leader docs             the same, with a name
/leader ~/work/api       in another folder
/leader server ~/work/api
```

With more than one, a line under the box shows them all: how many threads each has at work, `✓` when it ended while you were elsewhere, "asks you" when its last reply is a question, and "failed". To change, press Left in an empty box, choose with the arrows and press Enter. What it did meanwhile comes under "while you were away". Alt+1 to Alt+9 are a shortcut; on macOS they need Option to work as Meta or Esc+, a setting of your terminal.

Left in an empty box, or `/leaders`, shows a card for each one:

![Four leaders as cards: what each was asked, what it does now, its context, threads, cost and folder](assets/leaders.svg)

| Key | What it does |
|---|---|
| Arrows, Enter | Choose one and go to it |
| 1 to 9 | Go straight to that one |
| `n` | Start another |
| `x` | Close it. It asks first if it is at work. `/resume` goes on with its session |
| Tab, Esc, `q` | Back to the chat |

Leaders do not know of each other. Two in the same folder can write over each other's changes, and pib says so when you start the second. A folder that you have not [trusted](#project-trust) is used without its instructions and settings. The [spending limit](#spending-limit) is one for the whole terminal. Quitting while others work asks twice.

### The board of threads

`/threads`, or Tab in an empty box, shows every session on one line of time: who is thinking, writing, reading, editing or running a command, for how long, and what each one costs. It is not a progress bar: it goes from when they started to now, and each mark is what the session did then. Below is the chosen one in detail, with its report when it is done.

![The board of threads: every session on one line of time, and the chosen one in detail](assets/board.svg)

| Mark | What it did |
|---|---|
| `⣀` grey | Thought |
| `⠶` white | Wrote an answer, or gave work to a thread |
| `⣤` violet | Read or searched files |
| `⣶` gold | Wrote a change to a file |
| `⣿` red | Ran a command |
| `·` | Waited for its threads |

Threads that start their own hang from them, as in a tree. Each line says its model, without the `claude-` of Claude's, and how much it thinks; in a wide window, also how full its context is and how many tools it used. A narrow one leaves these out. The chosen one tells the rest: which tools, which skills, its folder and branch, whether it has a worktree to itself, its repository online, and what everything under it costs. In the chat a context is only mentioned once it is 70% full.

What took most of a stretch of time gets its mark. Something brief, such as reading a file, gets one too, so that it shows.

| Key | What it does |
|---|---|
| Up, Down | Choose a session |
| Enter | Go into it |
| `m` | Send it a message |
| `s` | Stop it and the threads under it. It asks first |
| Tab, Esc, `q` | Back to the chat |

### Colors and fonts

The colors are the reds of Blood, for dark and for light backgrounds. pib asks the terminal which one it has; `/settings` → Colors, or `"theme": "dark"` or `"light"` in `settings.json`, decides it for good. Green is what went well and orange what failed, so that a failure is never one more red.

Terminals with 256 or 16 colors get the closest ones. `NO_COLOR=1` turns colors off, and `PIB_ASCII=1` keeps to characters that every font has.

The font is the one of your terminal: a program can't choose it. Any monospaced font works. To have icons, use **Pib Mono**, which is Roboto Mono with 24 icons from [Hugeicons](https://hugeicons.com), each as wide as a letter:

1. Install the four files of [`fonts/`](../fonts). On macOS: `cp fonts/PibMono-*.ttf ~/Library/Fonts/`. On Linux: copy them to `~/.local/share/fonts/` and run `fc-cache`.
2. Choose "Pib Mono" in the settings of your terminal.
3. In pib, `/settings` → Icons, or `"icons": true` in `settings.json`. pib can't tell which font you have, so it is off until you say so.

A light goes over the tools and threads that are working, and leaves them in their own colors when they end. `/settings` → "A light over what is working", or `"shine": false`, turns it off.

When a long turn ends and you are in another window, the terminal rings. Its title says what pib is doing.

## Without the interface

```sh
pib -p "summarize this repository"        # print the answer and exit
pib -p @notes.md @screenshot.png "..."    # attach files
git diff | pib -p "review this"           # piped input goes first
pib --mode json "..."                     # every event as a JSON line
pib --mode rpc                            # drive it over JSON lines on stdin and stdout
```

RPC is [pi's](https://github.com/earendil-works/pi). pib adds what pi only does with the keyboard: `navigate_tree` (`entryId`, `summarize`, `customInstructions`, `label`), `set_label` (`entryId`, `label`), `set_scope` (`models`), `reload`, `"direction": "backward"` in `cycle_model`, and `"parts": true` in `get_session_stats`, which says what the context is made of.

Add `--threads` to `-p` or `--mode json` to let the model use [threads](threads.md). As in pi, `-p` reads piped input until it closes: in a script that leaves stdin open, add `< /dev/null`.

## Keys and configuration

The key of a provider comes from, in this order, `--api-key`, `auth.json` (`api_key` entries only), `models.json`, or its environment variable: `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY` and so on. [Model providers](providers.md) lists the 40 there are and what each one needs. pib does not read `.env` files.

pib has **no** OAuth or subscription login. If you use pi with a subscription, `--engine pi` makes every session a real `pi`, with its own login.

The configuration directory is `PIB_AGENT_DIR`, else `PI_CODING_AGENT_DIR`, else `~/.pib`. Its `models.json` and `settings.json` use pi's formats; [Compatibility](pi-compatibility.md) says which settings count.

## Sessions

Every session is saved, unless you use `--no-session`, in pi's format and one folder for each project.

```sh
pib -c                             # continue the last one of this project
pib --resume                       # choose one from a list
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
| `branchSummary.skipPrompt` | Move in `/tree` without asking about a summary |
| `externalEditor` | The editor of Ctrl+G, instead of `$VISUAL` or `$EDITOR` |
| `theme`, `icons`, `shine` | The [colors](#colors-and-fonts), `system`, `dark` or `light`; whether your font has the icons; the light over what is working |
| `voiceLanguage` | The languages you [talk](#talking) in: `auto`, or some of `en`, `es`, `it` and `pt` with commas between them |
| `hideThinkingBlock`, `doubleEscapeAction`, `treeFilterMode`, `editorPaddingX`, `autocompleteMaxVisible` | How the interface behaves. `/settings` explains them |

`PI_CACHE_RETENTION=long` asks the provider to keep its cache for longer: an hour with Claude, where writing to it costs more. It pays off when you take more than five minutes between messages.

## Tools

The model starts with `read`, `bash`, `edit` and `write`. There are three more: `grep` searches in files, `find` looks for files and `ls` lists a folder. With `bash` the model can already do all that, so they are for sessions that go without it:

```sh
pib --tools read,grep,find,ls "how does this work?"    # it can look but not touch
pib --tools +grep,-write                               # change the usual ones
pib --exclude-tools bash                               # all but this one
```

`"defaultTools": ["+grep", "-write"]` in `settings.json` does the same for every session. A project's list replaces yours, unless it only has entries with `+` and `-`.

`grep` and `find` need [ripgrep](https://github.com/BurntSushi/ripgrep) and [fd](https://github.com/sharkdp/fd). pib uses the ones in its `bin` folder or on your system. If there are none, the first search downloads ripgrep 16.0.0 or fd 10.5.2 from GitHub over HTTPS, for macOS or Linux on ARM64 or x86-64. pib unpacks and runs it only if the archive has the SHA-256 written in [`src/search.blood`](../src/search.blood); otherwise it deletes the download and the search fails with the reason. It needs `sha256sum` or `shasum` for that. A program that is already in the `bin` folder is not checked again: delete one that an earlier pib downloaded to get the fixed version. `--offline` or `PI_OFFLINE=1` prevents downloads. That, `/share` and the model for [talking](#talking), which it asks about first, are the only times that pib contacts anything but the model provider.

### pib's own configuration

Unlike pi, `write` and `edit` refuse to change what configures pib, so that a model misled by a file or a web page can't quietly send your key to another server or change what later sessions do. In the configuration directory, and always in `~/.pib`, these are:

- `models.json`, `auth.json`, `settings.json`, `trust.json` and `keybindings.json`
- `AGENTS.md`, `CLAUDE.md`, `SYSTEM.md`, `APPEND_SYSTEM.md`, `skills/` and `prompts/`
- `bin/` and `pib-threads.ts`, which are run
- `mcp.json`, `extensions/`, `themes/`, `git/` and `npm/`, which pi loads when you share its directory

The check follows symbolic links, `..` and `~`, ignores capitals, and also covers the place a linked file really is, as in a folder of dotfiles. Sessions, worktrees and anything else there can still be written. To change a protected file, do it yourself.

**This is a guard rail, not a sandbox.** `bash` can change all of these files, and a model that has been told to can use it. If that matters to you, leave it out (`--exclude-tools bash`, which also keeps it from your threads) or run pib in a container or as another user. Nor does the guard cover:

- What pib reads from elsewhere: `~/.agents/skills`, `AGENTS.md` and `CLAUDE.md` in your home and in folders above the project, the `.pib/` and `.pi/` of a project you trust, and folders that your settings name.
- The files that a link *inside* `skills/` or another protected folder points to, when they are written by their real path, and files in them that are hard linked from elsewhere.
- Sessions, which pib reads back when you resume them.
- `--engine pi`, where the tools are pi's.

## Project trust

The first time you start pib in a folder that has files for the agent, it lists them and asks whether you trust the folder: `AGENTS.md`, `CLAUDE.md` (also in the folders above), `.agents/skills`, and settings, skills, prompts and system prompts in `.pib/` or `.pi/`. Until you do, they are left out. Your own files, in your home and in pib's directory, are always used.

- Answers are saved in `trust.json`, in pi's format, and cover the folders below. `/trust yes` and `/trust no` change them.
- If `trust.json` is there but cannot be read or is not valid, no folder is trusted, whatever `defaultProjectTrust` says, and pib writes nothing to it until you fix or remove it. `--approve` still works.
- Without a terminal (`-p`, `--mode json`, `--mode rpc`) pib cannot ask: it leaves the files out and says so on stderr. `--approve` and `--no-approve` decide for one run, and `"defaultProjectTrust"` in your `settings.json` (`ask`, `always` or `never`) for every folder without an answer. `--approve` is only for the folder you start pib in: leaders in other folders need those to be trusted.
- A thread in the same folder, below it or in a worktree inherits the answer. One that is sent elsewhere needs that folder to be trusted too.
- Unlike pi, pib also holds back `AGENTS.md` and `CLAUDE.md`. With `--engine pi`, a folder you don't trust runs with `--no-context-files`, which leaves out your global `AGENTS.md` as well.

**Trust is not a sandbox.** The model can still read any file and be misled by what it says.

## Spending limit

`--max-cost <dollars>`, or `"maxCost"` in your `settings.json`, limits what one run of pib may spend: all its leaders, their threads and the summaries. When it is used up, every session stops. A project's settings cannot change it.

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
