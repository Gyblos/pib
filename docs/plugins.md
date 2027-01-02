# Plugins

A plugin is one file that adds something to pib:

- **A tool** for the model.
- **A `/command`** for you, which says something or sends the model a message.
- **A say in what happens**: before a tool runs, in what it gives, in what you write and in the instructions of the model.
- **An ear for the rest**: when a session, a reply or a step starts and ends, what is said, or every so many seconds.

They work the same in the main session, in every thread and with `-p`.

## Have one made

Ask for it:

> make me a plugin that stops forced pushes

The model writes it and tries it, and then tells you what to write: `/plugins allow /path/to/no-force.blood`. pib shows what the plugin can reach, and it is in place only if you say yes.

`/plugins` lists the ones you have, `/plugins remove <name>` turns one off, and `/plugins allow` again takes a new version. In a terminal, `pib plugins` does the same. From a script, `pib plugins allow <file> --yes` answers for you.

## Write one

This is all of [`permission-gate.blood`](../examples/plugins/permission-gate.blood), without its comments:

```rust
namespace plugin;

const DANGEROUS: [str; 5] = ["rm -r", "rm -fr", "rm --recursive", "sudo ", " 777"]

pub fn offers() -> Vec<Offer> { [on("tool_call").of("bash")] }

pub fn answer(ask: Ask) -> Answer {
    let words: Vec<str> = std.text.split(std.text.replace(std.text.lower(ask.arg("command")), "\n", " "), " ")
    let command: str = ""
    for w in words {
        if w.len() > 0 { command.push("$w ") }
    }
    for risky in DANGEROUS {
        if command.contains(risky) { return ask_user("This has \"${risky.trim()}\". Let it run?") }
    }
    allow()
}
```

With it, pib asks you and shows the command. In a thread it is the same: the thread says "needs you" while it waits, and you answer from whichever chat you are in. The question waits if you are writing something. With `-p`, or with nobody to answer, the call does not run.

- The agents of a [swarm](threads.md#starting-a-swarm), [`grind it`](threads.md#grinding) and [`delusional`](threads.md#delusional) work while you may be away, so they wait two minutes. Then that call does not run, and the agent is told and goes on. What they ask after that does not run either, without waiting, until you press a key. It is never taken for a yes.
- A leader that is not on the screen shows `? 1` next to its name, and keeps the question until you go there.
- The [spending limit](usage.md#spending-limit) takes the question away with everything it pauses. When you go on, the model is told that the call was cut, and if it makes it again you are asked again.

`pib plugins guide` has the rest: tools, commands, files, and how to write one in Python or any other language. It is what the model reads. Next to that one there are more:

| | |
|---|---|
| [`protected-paths`](../examples/plugins/protected-paths.blood) | Keeps `write` and `edit` away from secrets |
| [`folder-rules`](../examples/plugins/folder-rules.blood) | Adds the rules of the folder to the instructions |
| [`branch`](../examples/plugins/branch.blood) | Shows the branch and how many files changed under the box, and stays running |
| [`todo`](../examples/plugins/todo.blood) | A list for the model, and `/todos` for you |
| [`web`](../examples/plugins/web.blood) | [Searches the web](#search-the-web) and reads its pages |
| [`sandbox`](../examples/plugins/sandbox.py) | Runs the commands of the model [in a sandbox](#run-commands-in-a-sandbox): Docker, InstaBox or Daytona |
| [`package-manager`](../examples/plugins/package-manager.ts) | Stops `npm install` in a project of pnpm, Yarn or Bun. It is [in TypeScript](#in-typescript) |

```sh
pib plugins check my.blood      # see what it offers and what it can reach
pib plugins try my.blood '{"event": "tool_call", "name": "bash", "args": {"command": "sudo ls"}}'
```

**Both run the file, because you ask for it.** Use them for what you wrote, not to look at what somebody sent you: a plugin that is not in Blood can do anything that you can.

Plugins in Blood need its compiler. In other languages they need whatever runs them.

## In TypeScript

This is all of [`package-manager.ts`](../examples/plugins/package-manager.ts), without its comment:

```ts
#!/usr/bin/env node
import { existsSync } from "node:fs"
import { on, plugin } from "./pib.ts"

const LOCKS = { "pnpm-lock.yaml": "pnpm", "yarn.lock": "yarn", "bun.lock": "bun", "package-lock.json": "npm" }

plugin([
  on("tool_call", "bash", ({ args, cwd }) => {
    const right = Object.entries(LOCKS).find(([file]) => existsSync(`${cwd}/${file}`))?.[1]
    const used = /(?:^|[;&|(])\s*(npm|pnpm|yarn|bun)\s+(?:install|i|ci|add|remove)\b/m.exec(args.command)?.[1]
    if (right && used && used !== right) return { block: `This project uses ${right}, not ${used}` }
  }),
])
```

pib puts `pib.ts` beside the copy that it runs, so there is nothing to install. It has the types of every question and answer, and `on`, `every`, `command`, `tool`, `stay` and `tell`. For your editor to find it too, put it next to your file: `pib plugins types > pib.ts`.

What runs it is what its first line says:

| | First line | Each question | Memory, if it stays |
|---|---|---|---|
| Node 22.18 or later | `#!/usr/bin/env node` | 73 ms | 38 MB |
| Bun | `#!/usr/bin/env -S bun --no-install --no-env-file --config=/dev/null` | 32 ms | 16 MB |
| Deno | `#!/usr/bin/env -S deno run --no-remote --no-npm --allow-read=.` | 42 ms | 23 MB |
| *In Blood, to compare* | | 5 ms | 1.2 MB |

- **Deno, when you want limits.** Without more options it reads no files, uses no network and runs no programs. `--allow-read=.` lets it read the folder of the session. With `--allow-run` there are no limits left. pib does not look at these options: it still says that the plugin can do anything that you can.
- **Bun, with those options.** Without them it runs what the `bunfig.toml` of the folder where you work names, before the plugin and also if you don't trust the folder. pib tells you when `--config` is missing.
- **In a swarm, one in Blood is lighter.** One that [stays](#one-that-stays) and has a say runs once in each session: with eight threads, nine times those megabytes. One that does not stay takes them only while it answers.
- **Only one file.** What it imports from elsewhere, such as an npm package, an address or a second file of yours, is not in what you allow: it may be missing, or change later without pib noticing. pib tells you what it finds, before you allow it and in `pib plugins check`. It only reads the imports, so it does not find all that a plugin can load. To bring something along, make one file of it all first, as with `bun build my.ts --target=node --outfile=my.js`.

Those numbers are of a busy M1 Max. This is pib's own way of writing plugins, not pi's: [pi's extensions](#pis-extensions) don't run with it.

## Search the web

pib has no web search of its own. [`web`](../examples/plugins/web.blood) gives the model two tools, through [Context.dev](https://docs.context.dev/keyless), which needs no account:

| | |
|---|---|
| `web_search` | The title, address and description of five pages |
| `web_read` | A public page as Markdown, 20,000 bytes at a time |

Nothing uses it until you switch it on. It needs Blood's compiler, as any plugin in Blood, and `curl`:

```sh
curl -fsSLO https://raw.githubusercontent.com/gilbertsahumada/pib/main/examples/plugins/web.blood
pib plugins allow web.blood
```

- **What it searches for and the addresses that it reads leave your computer for Context.dev**, whole, with whatever the model puts in them. `--offline` does not stop that. `/plugins remove web` does.
- **Without a key there is a limit for each day**, which all your threads share. Context.dev does not say how much it is. When it runs out, the model is told that it is the limit, until when, and not to try again.
- **With a key** the limits are those of your account. Export it as `CONTEXT_DEV_API_KEY` where you start pib. The commands of the model can see it, unless you put it in [`bashHiddenEnv`](usage.md#who-sees-your-keys).
- **It is started for each call**, and so is `curl`: with any number of threads, nothing stays running. A call takes at most 50 seconds.
- **What comes from the web is marked as data for the model. That does not protect you from a page that tries to give it orders**: the model may still follow them, and with `bash` it can do anything that you can.
- The two tools add about 160 tokens to each request of each thread.

### With another service

Change `SEARCH`, `READ`, the name of the key, the body that `answer` writes, and the name of the service in the texts. We have not tried these with a key; they are what their documentation says:

| | Search | Read | Without a key, on 31 December 2026 |
|---|---|---|---|
| [Exa](https://exa.ai/docs/reference/search) | `https://api.exa.ai/search` `{"query": "...", "numResults": 5, "contents": {"highlights": true}}` | `https://api.exa.ai/contents` `{"urls": ["..."], "text": true}` | These addresses ask for one. Its MCP server, `https://mcp.exa.ai/mcp`, did answer |
| [Firecrawl](https://docs.firecrawl.dev/api-reference/endpoint/search) | `https://api.firecrawl.dev/v2/search` `{"query": "...", "limit": 5}` | `https://api.firecrawl.dev/v2/scrape` `{"url": "...", "formats": ["markdown"]}` | Its documentation says that it works. It refused our calls |

They take the key in the same header, but **they answer in JSON, not in text**. The model can read that as it comes; taking only the fields that matter costs fewer tokens. What `refusal` knows of errors is Context.dev's: with the others it still tells a limit (429) and a wrong key (401) by their number. Have one of them at a time: each adds its tools to every request.

## Run commands in a sandbox

With [`sandbox`](../examples/plugins/sandbox.py) the commands of the model, in the main session and in every thread, run in a container or on another machine, and not on your computer. It needs `python3` and `git`:

```sh
curl -fsSLO https://raw.githubusercontent.com/gilbertsahumada/pib/main/examples/plugins/sandbox.py
chmod +x sandbox.py
pib plugins allow sandbox.py
docker pull node:24
```

Set where they run before you start pib:

| `PIB_SANDBOX` | Needs | The first command | Each one after it adds about |
|---|---|---|---|
| `docker`, or nothing | Docker, and an image with `bash` and `git`: `node:24`, or yours in `PIB_SANDBOX_IMAGE` | 6 s | 0.8 s |
| `daytona` | `DAYTONA_API_KEY`, of [Daytona](https://www.daytona.io) | 13 s | 1 s |
| `instabox` | `INSTABOX_API_KEY`, of [InstaBox](https://instabox.sh) | 23 s | 2.5 s |

Those times are of one run with this repository, 364 files, from a Mac on 1 January 2027.

**Your files stay in your folder.** pib reads and edits them there, as always. Before each command, what changed in the folder goes to the sandbox, and after it, what changed in the sandbox comes back. So `/diff`, `/apply` and your editor work as before.

- **What git ignores goes neither way**, such as `.env` or `node_modules`: the agent installs its own there, and can't read yours here. Everything else in the project goes, so with a service it leaves your computer, and so do its last 50 commits.
- **The model reads nothing outside of the project here**, but for your skills and the folders that you name in `PIB_SANDBOX_READ`, with `:` between them. Put [saved references](usage.md#references) there too if it has to read them.
- **A commit made there stays there.** Its files come back without the commit, and the model is told.
- **A command that deletes most of the project** does not delete it here.
- **Each project has one sandbox**, for all its threads and worktrees. They don't get in each other's files, but it does not keep one thread from another.
- **It goes by itself** when nobody has used it for half an hour; on InstaBox it is paused then, and deleted after two hours. `/sandbox` says which one there is, and `/sandbox stop` deletes it. The next command makes another.
- **A command can take ten minutes at most.** A server can stay in the background.
- **Its network is open.** With Docker, `PIB_SANDBOX_DOCKER="--network none"` closes it. Any other option of `docker run` can go there too.

**What it does not do.** What comes back is code that an agent wrote: look at it before you run it on your computer. Your own commands with `!`, and [those that pib runs by itself](#what-keeps-you-safe), still run here. And a container shares the kernel of its computer, so for code that you distrust a machine of a service keeps it further away.

For another provider, add a class with `create`, `run` and `delete` to the file. `Docker` is the shortest one.

## Do the work of pib's tools

A plugin can offer a tool called `read`, `bash`, `edit`, `write`, `grep`, `find` or `ls`. Then it does that work in pib's place: in a container, on another computer, or with a check of its own. The model is told nothing new: it has the same tool, with the same description.

```python
elif q["event"] == "tool":     # {"event": "tool", "name": "read", "args": {"path": "a.txt"}, "cwd": ..., "thread": ...}
    a = {"text": from_elsewhere(q)} if q.get("thread") else {}    # {} leaves this call to pib
```

- **The question says it**: "Let the plugin x run, and do the work of read, bash in the place of pib?". One plugin for each tool.
- **The others still have their say.** Those that look at calls are asked before it, and those that look at results see what it gave.
- **If it fails, pib does not do the call itself.** The model is told that it failed.
- **It answers with text.** Images can't come back this way, and the output of a command shows when it ends, not as it comes.
- **It is for the calls of the model.** What you run with `!`, and [the commands that pib runs by itself](#what-keeps-you-safe), still run here. `/diff` and `/apply` look at the folders here too.
- **Esc stops the plugin at once**, without telling it. If it started something elsewhere, something of its own has to notice and stop that.

## What it can hear of

The names are pi's, but for `tick`. On the first four pib waits for the answer:

| | When | What it can do |
|---|---|---|
| `tool_call` | Before a tool runs | Let it, block it, change its arguments, or ask you |
| `tool_result` | After it | Give the model another text |
| `input` | You send a message, or ask something with `/btw` | Send another text, or don't send it |
| `before_agent_start` | Before the reply | Add to the instructions, until the reply ends |
| `session_start` `session_shutdown` | A session opens or closes. The first says why: `startup`, `resume`, `new`, `fork` or `reload` | |
| `agent_start` `agent_settled` | The model starts on what you asked, or is done with it. The second says how it went and how long it took | |
| `turn_start` `turn_end` | Each step of that | |
| `message_end` | Something was said: by you, by the model or by a tool | |
| `tick` | Every so many seconds, as the plugin asked | |

The others are only told, and nobody waits for them. In reply they can tell you something, show it under the box, keep a note in the session, or send the model a message. After ten of those in a row without one from you, pib sends no more. With `-p`, pib gives them up to 5 seconds after the reply.

**A thread asks only those with a say.** Those that look on hear of the main session, so they run once however many threads there are, and don't hear what threads do.

What a plugin adds to the instructions goes at their end. If it is the same each time, the provider's cache still works.

## One that stays

Most plugins are started for each question. One that offers `stay()` is started once and gets its questions one after another. That is for one that takes long to start, like a server, or that has to speak first: in any language but Blood it can write a line whenever it likes, and in Blood it can ask for a `tick`. In Blood, `answer` keeps no variables either way: use a file or a note.

- **It ends with its session**, and so does all that it started, also when pib is killed with `kill -9`: a small shell process watches for that.
- **If it dies or doesn't answer in time**, what waited for it fails, as with any other. It starts again when it is needed, and after three times not until you write `/reload`.
- **Each session has its own.** The main session starts all of them when it opens; a thread, only those with a say, the first time that it needs them. So with eight threads, one that looks at commands is nine processes.
- **Its memory** depends on what it is. One in Blood takes 1.2 MB, and the shell that watches as much again: 2.4 MB in each session, and 21 MB with eight threads.

## What keeps you safe

- **Nothing runs until you allow it.** `/plugins allow` asks first. One in Blood is compiled, and tells you what it offers before you answer: that part of it is given no files, network or programs, or it does not compile. One in another language has to run to say what it offers, so pib warns you that it can do anything that you can, and runs it only after your yes. If what it says then is wrong, it is not kept.
- **The model can't allow one.** It can write a plugin and try it. pib gives it no tool or command to put it in place, and `write` and `edit` refuse to touch the files where plugins are kept.
- **What runs is what you allowed.** pib keeps its own copy. If the file changes, pib tells you and goes on with the old one. That is of the file alone, not of [what it imports](#in-typescript).
- **The plugins of a project**, in `.pib/plugins/`, need two things: that you [trust the folder](usage.md#project-trust), and that you allow each one. Until you trust it, nothing runs or compiles them, `check` and `try` included. Then they also go with the threads that it starts, even in another folder.
- **You see what it can reach.** One in Blood has to name the files, network or programs that it uses, or it does not compile. One in another language can do anything that you can.
- **Reading the whole conversation, changing what the model is told, or doing the work of pib's tools, is in the question itself**: "Let the plugin x run, and read the whole conversation?". The first is `message_end`; the second, `tool_result`, `input` and `before_agent_start`; the third, a tool with the name of one of pib's. When one in another language turns out to want any of that, pib asks you again.
- **It gets no keys** of the model providers, nor your sign-ins, neither in its environment nor in what it is asked. But one that can use your files or run programs could read them in `auth.json`: pib says so before you allow it. The variables that you hide from commands with `bashHiddenEnv` [do reach it](usage.md#who-sees-your-keys).
- **If one with a say fails, what it had to decide on does not go on.** The call does not run, the model does not get what the tool gave, your message is not sent, or the reply does not start, and you are told why. That goes for a crash, an answer that makes no sense, and one that takes too long: 5 seconds, or 60 for a tool or a command, unless the plugin asks for more, up to 10 minutes. The screen goes on meanwhile, and Esc stops it. Only your own answer has no limit of time, except for [those agents](#write-one).
- **If one that only looks on fails**, you are told and all goes on. After three times it is told nothing more in that session.

**It sees the calls of the model, not what pib runs by itself.** Those include the tools for threads: a look at `thread_spawn` or at `*` sees them. But the check and the measurement of `grind it` and `delusional`, and the proof of a doubter, are commands that a model wrote and pib runs. Of these a plugin only sees what is in the calls to `thread_grind`, `thread_delusional` and `thread_pick`, and never a proof.

**None of this is a sandbox**: that is [another plugin](#run-commands-in-a-sandbox). `bash` can write any of your files, those of plugins included. And a plugin that looks for words in a command stops mistakes, not someone who wants to get around it.

## What it costs

With no plugins, next to nothing: against pib without this feature, one question took 0.1 ms more (95% interval: 0.0 to 0.2) and eight threads 0.3 ms more (−0.2 to 0.7). The interface left alone took 14.0 MB instead of 13.8, and next to no CPU in both. The program grew 9%, 298 KB, and what is sent to the model is the same.

Each question to a plugin takes about 3 ms on macOS, and plugins that look at the same call go one after another. One that stays takes a tenth of that:

| 30 commands | |
|---|---|
| Without plugins | 91 ms |
| With one that looks at each | 170 ms |
| With five | 444 ms |
| With one that stays | 98 ms |

`branch` left alone, which looks at git every five seconds, takes under 1 ms of CPU each second, without that of git.

These are provisional numbers of a busy M1 Max; `python3 bench/plugins/cost.py` repeats them.

A tool also adds its description to every request, as pib's own do. A command or an event adds nothing. A message of yours with the word "plugin" brings a line that says where the guide is, once for each session.

On disk, all of it is in pib's configuration directory:

| | |
|---|---|
| `plugins/` | Your plugins |
| `plugins.json` | Those you allowed, and what each one offers |
| `plugin-cache/` | A program for each one, of 1 to 6 MB if it is in Blood: it depends on the C compiler that Blood finds. The others are deleted |

## Why a program for each question

A plugin has to be safe to stop and cheap when it does nothing. We tried five ways with the same small plugin, which looks for `rm -rf` in a command:

| | Each call (slowest 5%) | Eight at once | If it crashes | If it hangs |
|---|---|---|---|---|
| **A program for each call** | 3.2 ms (5.0) | 3.9 ms | That call is blocked | It is stopped |
| A program that stays | 0.007 ms (0.04) | 0.02 ms | It has to start again | It is stopped |
| A shared library | 0.0004 ms | 0.0004 ms | Running out of stack ends pib | Nothing can stop it |
| WebAssembly, with wasm3 | 0.018 ms (0.019) | | Only its call should fail; we did not try it | Needs a runtime that can stop it |
| Compiled into your own pib | 0.0004 ms | 0.0003 ms | pib ends | Nothing can stop it |

WebAssembly was measured on Linux in Docker, and the others on macOS. On Linux a program for each call takes 0.35 ms.

- A program that stays is faster, but it takes over 1 MB in each session and thread even when nobody uses it, and somebody has to watch over it. Against a model that takes seconds, 3 ms don't show. So a plugin [stays](#one-that-stays) only if it asks to.
- A shared library, or code compiled into pib, can do all that pib can, keys included. Compiling pib again takes 1.4 s and needs its source.
- WebAssembly can reach nothing by itself, which is good. But it needs a linker that macOS does not bring, adds 200 KB, and pib would have to write each thing that a plugin may touch. It is the one to look at again if calls get too slow.

[`bench/plugins/`](../bench/plugins) has them all.

## pi's extensions

These are not pi's extensions, which are TypeScript and need a JavaScript engine: `pib --engine pi` runs those. Of the 78 examples that come with pi 1.12.0, going by what each one uses:

| | | |
|---|---|---|
| **Possible now** | 20 | `auto-commit-on-exit` `bash-spawn-hook` `claude-rules` `file-trigger` `git-merge-and-resolve` `hello` `inline-bash` `input-transform` `input-transform-streaming`* `notify`* `permission-gate` `pirate` `protected-paths` `send-user-message` `status-line` `subagent` `todo`* `tool-override` `truncated-tool` `with-deps` |
| **With a bit more** | 26 | |
| Other moments: before a session is left or shortened, a change of model, or all of the instructions | 8 | `confirm-destructive` `custom-compaction` `dirty-repo-guard` `git-checkpoint` `model-status` `prompt-customizer` `system-prompt-header` `trigger-compact` |
| Questions for you from a tool or a command | 3 | `question` `questionnaire` `timed-confirm` |
| Changing the session, or reading it | 12 | `bookmark` `commands` `handoff` `plan-mode` `preset` `qna` `reload-runtime` `session-name` `shutdown-command` `structured-output` `summarize` `tools` |
| Doing the work of pib's own tools | 2 | `gondolin` `ssh` |
| Skills that come with it | 1 | `dynamic-resources` |
| **Never** | 32 | |
| They draw on the screen or take the keys | 24 | `border-status-editor` `built-in-tool-renderer` `custom-footer` `custom-header` `doom-overlay` `entry-renderer` `github-issue-autocomplete` `hidden-thinking-label` `interactive-shell` `mac-system-theme` `message-renderer` `minimal-mode` `modal-editor` `overlay-qa-tests` `overlay-test` `rainbow-editor` `rpc-demo` `snake` `space-invaders` `tic-tac-toe` `titlebar-spinner` `widget-placement` `working-indicator` `working-message-test` |
| They are model providers, or change what travels to them | 5 | `custom-provider-anthropic` `custom-provider-gitlab-duo` `debug-provider` `jev-router` `provider-payload` |
| They offer tools that you have not seen, talk to other extensions, or decide what you trust | 3 | `dynamic-tools` `event-bus` `project-trust` |

\* Not the same as pi's: `todo` keeps its list in `TODO.md` and not in the session, `notify` has to run a program because it has no terminal, and `input-transform-streaming` can't tell a message that interrupts.

"Never" means while plugins stay this simple. We wrote four of the twenty (`folder-rules` is `claude-rules`); the rest is from reading them.

## Could one bring MCP?

On paper, yes; nobody has written it. It would be a plugin that stays, in Python or any other language. It starts the MCP server, answers `offers` with the server's tools, and passes each `tool` question on to it. Several questions can be open at once, and it may answer them in any order. A server has 20 seconds to say what it offers and up to 10 minutes for each call.

What would be missing:

- **A list of tools that changes.** They are the ones that you allowed: after a change you have to allow it again. And what you allow is the plugin's file, not the server that it starts.
- **Images and files.** A tool of a plugin gives only text.
- **Stopping one call.** Esc ends the whole server, which starts again when it is needed.
- **One server for all.** Each thread that uses it would start its own.
- **Finding tools when they are needed.** All of them go with every request, with what they cost.
- **What a server asks of you or of the model.** For signing in, it can show you an address.
