# Plugins

A plugin is one file that adds something to pib:

- **A tool** for the model.
- **A `/command`** for you, which says something or sends the model a message.
- **A look at each call before it runs**, to let it run, block it with a reason, change it or ask you.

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

pub fn offers() -> Vec<Offer> { [before("bash")] }

pub fn answer(ask: Ask) -> Answer {
    let words: Vec<str> = std.text.split(std.text.replace(std.text.lower(ask.text("command")), "\n", " "), " ")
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

`pib plugins guide` has the rest: tools, commands, files, and how to write one in Python or any other language. It is what the model reads. Two more examples are next to that one: [`protected-paths`](../examples/plugins/protected-paths.blood) and [`todo`](../examples/plugins/todo.blood).

```sh
pib plugins check my.blood      # see what it offers and what it can reach
pib plugins try my.blood '{"event": "before", "name": "bash", "args": {"command": "sudo ls"}}'
```

**Both run the file, because you ask for it.** Use them for what you wrote, not to look at what somebody sent you: a plugin that is not in Blood can do anything that you can.

Plugins in Blood need its compiler. In other languages they need whatever runs them.

## What keeps you safe

- **Nothing runs until you allow it.** `/plugins allow` asks first. One in Blood is compiled, and tells you what it offers before you answer: that part of it is given no files, network or programs, or it does not compile. One in another language has to run to say what it offers, so pib warns you that it can do anything that you can, and runs it only after your yes. If what it says then is wrong, it is not kept.
- **The model can't allow one.** It can write a plugin and try it. pib gives it no tool or command to put it in place, and `write` and `edit` refuse to touch the files where plugins are kept.
- **What runs is what you allowed.** pib keeps its own copy. If the file changes, pib tells you and goes on with the old one.
- **The plugins of a project**, in `.pib/plugins/`, need two things: that you [trust the folder](usage.md#project-trust), and that you allow each one. Until you trust it, nothing runs or compiles them, `check` and `try` included. Then they also go with the threads that it starts, even in another folder.
- **You see what it can reach.** One in Blood has to name the files, network or programs that it uses, or it does not compile. One in another language can do anything that you can.
- **It gets no keys** of the model providers, nor your sign-ins, neither in its environment nor in what it is asked. But one that can use your files or run programs could read them in `auth.json`: pib says so before you allow it.
- **If it fails, the call does not run.** That goes for a crash, an answer that makes no sense, and one that takes too long: 5 seconds for a look at a call and 60 for a tool or a command, unless the plugin asks for more, up to 10 minutes. The screen goes on meanwhile, and Esc stops it. Your own answer has no limit of time, except for those agents.

**It sees the calls of the model, not what pib runs by itself.** Those include the tools for threads: a look at `thread_spawn` or at `*` sees them. But the check and the measurement of `grind it` and `delusional`, and the proof of a doubter, are commands that a model wrote and pib runs. Of these a plugin only sees what is in the calls to `thread_grind`, `thread_delusional` and `thread_pick`, and never a proof.

**None of this is a sandbox.** `bash` can write any of your files, those of plugins included. And a plugin that looks for words in a command stops mistakes, not someone who wants to get around it.

## What it costs

With no plugins, next to nothing: against pib without this feature, one question took 0.1 ms more (95% interval: 0.0 to 0.2) and eight threads 0.3 ms more (−0.2 to 0.7). The interface left alone took 14.0 MB instead of 13.8, and next to no CPU in both. The program grew 6%, 215 KB.

Each look at a call adds about 3 ms on macOS, and plugins that look at the same call go one after another: 30 commands took 106 ms without any, 187 ms with one and 503 ms with five. These are provisional numbers of a busy M1 Max; `python3 bench/plugins/cost.py` repeats them.

A tool also adds its description to every request, as pib's own do. A command or a look at calls adds nothing. A message of yours with the word "plugin" brings a line that says where the guide is, once for each session.

On disk, all of it is in pib's configuration directory:

| | |
|---|---|
| `plugins/` | Your plugins |
| `plugins.json` | Those you allowed, and what each one offers |
| `plugin-cache/` | A program for each one, of up to 1 MB if it is in Blood. The others are deleted |

## Why a program for each call

A plugin has to be safe to stop and cheap when it does nothing. We tried five ways with the same small plugin, which looks for `rm -rf` in a command:

| | Each call (slowest 5%) | Eight at once | If it crashes | If it hangs |
|---|---|---|---|---|
| **A program for each call** | 3.2 ms (5.0) | 3.9 ms | That call is blocked | It is stopped |
| A program that stays | 0.007 ms (0.04) | 0.02 ms | It has to start again | It is stopped |
| A shared library | 0.0004 ms | 0.0004 ms | Running out of stack ends pib | Nothing can stop it |
| WebAssembly, with wasm3 | 0.018 ms (0.019) | | Only its call should fail; we did not try it | Needs a runtime that can stop it |
| Compiled into your own pib | 0.0004 ms | 0.0003 ms | pib ends | Nothing can stop it |

WebAssembly was measured on Linux in Docker, and the others on macOS. On Linux a program for each call takes 0.35 ms.

- A program that stays is faster, but it takes over 1 MB in each session and thread even when nobody uses it, and somebody has to watch over it. Against a model that takes seconds, 3 ms don't show.
- A shared library, or code compiled into pib, can do all that pib can, keys included. Compiling pib again takes 1.4 s and needs its source.
- WebAssembly can reach nothing by itself, which is good. But it needs a linker that macOS does not bring, adds 200 KB, and pib would have to write each thing that a plugin may touch. It is the one to look at again if calls get too slow.

[`bench/plugins/`](../bench/plugins) has them all.

## pi's extensions

These are not pi's extensions, which are TypeScript and need a JavaScript engine: `pib --engine pi` runs those. Of the 78 examples that come with pi 1.12.0, going by what each one uses:

| | | |
|---|---|---|
| **Possible now** | 10 | `bash-spawn-hook` `hello` `permission-gate` `protected-paths` `send-user-message` `subagent` `todo`* `tool-override` `truncated-tool` `with-deps` |
| **With a bit more** | 34 | |
| Other moments: the start and end of a session or a turn, your message, the prompt, a summary | 14 | `auto-commit-on-exit` `claude-rules` `confirm-destructive` `custom-compaction` `dirty-repo-guard` `git-checkpoint` `git-merge-and-resolve` `inline-bash` `input-transform` `input-transform-streaming` `notify` `pirate` `prompt-customizer` `trigger-compact` |
| Questions for you from a tool or a command | 3 | `question` `questionnaire` `timed-confirm` |
| Changing the session, or reading it | 13 | `bookmark` `commands` `handoff` `plan-mode` `preset` `qna` `reload-runtime` `session-name` `shutdown-command` `ssh` `structured-output` `summarize` `tools` |
| A line of status, or skills that come with it | 4 | `dynamic-resources` `model-status` `status-line` `system-prompt-header` |
| **Never** | 34 | |
| They draw on the screen or take the keys | 24 | `border-status-editor` `built-in-tool-renderer` `custom-footer` `custom-header` `doom-overlay` `entry-renderer` `github-issue-autocomplete` `hidden-thinking-label` `interactive-shell` `mac-system-theme` `message-renderer` `minimal-mode` `modal-editor` `overlay-qa-tests` `overlay-test` `rainbow-editor` `rpc-demo` `snake` `space-invaders` `tic-tac-toe` `titlebar-spinner` `widget-placement` `working-indicator` `working-message-test` |
| They are model providers, or change what travels to them | 5 | `custom-provider-anthropic` `custom-provider-gitlab-duo` `debug-provider` `jev-router` `provider-payload` |
| They need to stay running, to offer tools that you have not seen, or to decide what you trust | 5 | `dynamic-tools` `event-bus` `file-trigger` `gondolin` `project-trust` |

\* Not the same as pi's: `todo` keeps its list in `TODO.md` and not in the session.

"Never" means while plugins stay this simple. We wrote three of the ten; the rest is from reading them.
