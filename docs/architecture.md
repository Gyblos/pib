# Architecture

How pib is built today, and where it is going: a program that runs one agent well, and many at once.

## Today

```mermaid
flowchart LR
    you([You]) --> front
    subgraph one["pib: the process you start"]
        front["Front end<br/>interface, -p or json"] <--> hub["Hub<br/>starts sessions, carries messages,<br/>keeps the record and the spending"]
    end
    hub <-- "JSON lines<br/>over pipes" --> main["Main session<br/>pib --mode rpc"]
    hub <--> t1["Thread 1<br/>pib --mode rpc"]
    hub <--> t2["Thread 2<br/>pib --mode rpc"]
    main --> api[("Model APIs")]
    t1 --> api
    t2 --> api
    main --- files[("Session files")]
    t1 --- files
    t2 --- files
```

- **Every session is a process.** A thread that crashes or hangs can't take the others with it, and threads use several cores without sharing memory.
- **Sessions never talk to each other.** A thread tool, such as `thread_spawn`, is a request to the hub, which answers it. The hub never calls a model.
- **The protocol is pi's RPC**, so the hub can also run pi itself (`--engine pi`).
- **The hub waits for all of them at once**, and wakes up when there is something to read. `git` runs apart, so a slow one holds up nobody.
- **With nothing at work, pib sleeps** until a key, a line or the end of a session, a signal or another size of the window, and so does each session. What changes only because time passes, such as a hint that goes away, is in `rest_until`: anything new of that kind has to be there too, or it shows late.
- **Each leader has a hub of its own.** With [several in one terminal](usage.md#several-leaders), one loop serves them all: the hub on screen also listens for the others, and only the spending is shared.
- **A [project](usage.md#projects) is only a name for a folder.** `projects` keeps the list, `project_facts` finds out the rest from git, the session files and the leaders, and returns it all as a `ProjectState`; `projects_view` draws that. Another view, such as a column, needs only `project_states`.
- **Another program can take the place of the interface.** `hub_rpc` does over [JSON](rpc.md) what the keyboard does, and sends what `hub_state` says of each thread, only the fields that change. What waits to be read is in `outbox`, so that a slow reader holds up no session.
- A single session without threads (`-p`, `--mode rpc`) has no hub: it is just the session process.

### Inside a session

| Part | Does | Files in `src/` |
|---|---|---|
| Front end | The interface, printing, the command line, connecting accounts | `main` `cli` `setup` `welcome` `login` `print` `hub_print` `hub_rpc` `work_json` `outbox` `tui*` `editor` `keys` `picker` `complete` `desk` `tree_view` `leaders` `terminal` `project*` `references_view` `board` `crew` `columns*` `terminal_guard` `testing` `paint` `icons` `spans` `markdown` `highlight` `cards` `effects` `repaint` `pulse_view` `word_light` `pause_view` `thread_model_view` |
| Hub | Threads and their tools, and what the threads at work are: the block, who needs the user, what each did | `hub` `hub_pool` `hub_mail` `hub_ledger` `pause` `hub_tools` `hub_route` `watch` `bell` `thread_life` `orders` `swarm` `grind*` `delusional*` `thread_tools` `word_tools` `pi_engine` `hub_state` `crew_state` `crew_ledger` `pulse` |
| Session | The agent loop, the saved conversation, summaries, settings, trust | `rpc` `agent` `session*` `compaction` `prompt` `skills` `references` `trust` `config` `message` `events` `aside` |
| Plugins | [What the user adds](plugins.md): what is allowed, compiling it, one program for each question, and those that stay | `plugins` `plugin_*` `agent_plugins` `hub_plugins` `plugins_tui` |
| MCP | [Servers](mcp.md) that the user allows, and talking to them. Under a hub it has them, one of each for all its sessions | `mcp` `mcp_run` `mcp_http` `mcp_signin` `mcp_grant` `agent_mcp` `hub_mcp` `mcp_cli` `mcp_view` |
| Tools | `bash` `read` `write` `edit` `grep` `find` `ls` | `tools` `guard` `bash` `edit` `search` `diff` `truncate` `ignore` |
| Models | One request format for each API, over one HTTP client | `llm` `anthropic` `openai_chat` `responses` `google` `mistral` `bedrock` `http` `curl` `catalog_data` `accounts` `plans` `signin` `chatgpt` `rsa` |

One turn: `agent` builds a request → the API's file writes it → `http` streams the reply → `assemble` puts it together → `agent` runs the tools it asks for and goes round again. Every step is also an event, a JSON line for whoever is listening.

### Which way things may point

Sessions are actors: a process each, which talk by messages. The hub is a core without a screen. Four rules keep that easy to change:

1. **A file uses its own layer and those below, never one above.** So the screen can change without touching the hub.
2. **A rule has one owner.** Whether a thread needs you, may go on or is paused is decided in one function, and everybody else asks it. Before you write a condition on the state of a thread, look for the function that has it. Its state itself changes only in `thread_life`.
3. **Deciding and drawing are apart.** What decides returns data and is tested without a terminal. What draws gets that data and changes nothing. When something has both, it is two files: `pulse` says what each thread did and `pulse_view` draws it, `markdown_text` reads Markdown and `markdown` gives it its looks.
4. **Sessions are never called, only written to.**

| Layer, the lowest first | What belongs there |
|---|---|
| `base` | Files, network, time, comparing texts. Knows nothing of pib |
| `models` | Providers, their accounts and their settings, and the form of a message |
| `session` | One agent: its loop, tools, plugins and saved conversation |
| `hub` | Many agents: their mail, money, pauses, modes and worktrees |
| `front` | What a person or another program sees: the interface, `-p`, JSON, and colors |
| `program` | What starts it all |

`tests/layers.py` keeps the first rule. The layer of each file is in `tests/layers.json`, with the uses that still point up. They are debts, and the list only gets shorter: when what two layers need is in the upper one, move it down. It also fails when a file other than `thread_life` changes the state of a thread, and when a layer below `front` writes colors or other codes of the terminal by hand. `--selftest` breaks each of these in a copy and sees that it is caught. CI runs both for every change, in a job of its own, `rules`.

A program can't see the rest, so look for it in a review: a condition that another function already has, a function of `front` that decides something, and words for the screen written in the hub.

### The life of a thread

```mermaid
stateDiagram-v2
    [*] --> Queued: started
    Queued --> Running: its turn comes
    Running --> Waiting: for its threads
    Waiting --> Running: they report
    Running --> Over: done, failed or stopped
    Waiting --> Over
    Queued --> Over: stopped
    Over --> Running: a message
    Over --> Queued: a message, and no room
    Queued --> Paused: the spending limit
    Running --> Paused
    Waiting --> Paused
    Over --> Paused: a message during the pause
    Paused --> Queued: you let it go on
    Paused --> Running
    Paused --> Waiting
    Paused --> Over: you leave it, or stop it
```

Each arrow is a function of `thread_life`, and who calls it tells the others, writes the record and talks to the process. What a paused thread was at is in `halt`, so that it goes on from there.

### What goes wrong, and what happens then

`tests/e2e_swarm.py` puts many threads through what goes wrong in practice, on every change:

| What happens | Result |
|---|---|
| The hub is killed | Every session and command ends |
| A thread's process is killed | Its parent hears, its commands end and the others go on |
| The provider tells 20 threads at once to slow down | All retry and finish |
| The provider goes silent for one thread | That one fails, the others finish |
| Messages of 700 KB to a busy thread | They arrive |
| Two threads wait for each other | The second one is told so, and goes on |
| Many threads end with long reports | The longest are cut to what fits, and can be read whole |
| Threads edit the same file at once | One edit waits for the other, so none is lost |
| A thread finishes | Its process closes a second later. Write to it and it comes back from its file |
| `git` takes long to make a worktree | Only the thread that asked for it waits |
| Twelve worktrees at once | They are made one by one, because `git` fails otherwise |
| Hundreds of threads in one session | Up to 256 unfinished ones, and 2,000 in all |
| The system allows few open files | pib asks for more. If it can't have them, the threads that don't fit wait their turn |
| The spending limit is reached | Every session pauses, and [goes on where it was](usage.md#spending-limit) when you say so |
| Resuming after a crash | Finished reports are still there |

What the file lock does not solve: a thread can still decide on a change after reading a file that another has changed since, and commands run with `bash` don't use the lock. For threads that touch the same files, use worktrees.

## Where it is going

The processes stay: 64 agents fit in less than 200 MB, and none can bring down another. The hub is now a small core with clear parts, and the next ones go around it: a scheduler that knows roles and providers, and a board to see it all.

```mermaid
flowchart TB
    you([You]) --> front["Front end<br/>chat + board of threads"]
    front <--> hub
    subgraph hub["Hub"]
        direction LR
        sched["Scheduler<br/>queue, limits, retries,<br/>which model for which job"]
        pool["Pool<br/>starts, watches and closes<br/>processes, all at once"]
        mail["Mailbox<br/>messages and reports"]
        ledger["Ledger<br/>what each thread did,<br/>spent and changed"]
        jobs["Side jobs<br/>git, without blocking"]
    end
    pool <--> lead["Main session<br/>strong model: plans and reviews"]
    pool <--> w1["Worker"]
    pool <--> w2["Worker"]
    pool <--> w3["Worker ..."]
    lead --> strong[("Anthropic, OpenAI ...")]
    w1 --> cheap[("Gyblos and other<br/>low-cost models")]
    w2 --> cheap
    w3 --> cheap
    w1 --- wt[("A worktree each")]
    w2 --- wt
    w3 --- wt
    wt -- "reviewed, then merged" --> repo[("Your project")]
```

`-p` and `--mode rpc` without threads keep working as now, without a hub.

### 1. A solid base: done

The table above had one "half" and three "bad" before this step, and the tests found one more: threads that edited the same file lost each other's changes. What it changed in numbers, with 3 rounds before and after:

| | Before | After |
|---|---|---|
| A report reaches the parent, with 64 threads | 113 ms | 3 ms |
| A key shows during an answer, slowest 5% | 18 ms | 0.9 ms |
| A key shows with 32 threads at work, slowest 5% | 17 ms | 1.5 ms |
| Time and memory of 64 threads | 1.5 s, 177 MB | 1.5 s, 173 MB |

### 2. Swarms

- **Roles**: a role has a model, tools, a spending limit and a time limit. "Workers use model X, at most $0.10 and 10 minutes each" is one setting. [The model of the threads](threads.md#their-model) is there, and would be that of the usual role.
- **Escalation**: a worker that fails or gives up is tried again, on a stronger model if there is one.
- **One brake for each provider**: when it says "slow down" to one thread, the others wait too, instead of each finding out.
- **Short reports**: the parent gets a summary written for it. Long ones are only [cut](threads.md#the-tools) for now.
- **Worktrees from start to end**: see what a thread changed, merge it or drop it.
- **The board**: every thread with its state, cost and last action. Enter one, write to it, stop it. [Its first form is there](usage.md#the-board-of-threads).

### 3. Gyblos

- A provider of its own: models and prices as they are at that moment, and the real charge of each answer.
- Workers on Gyblos by default, the main session on whatever you choose.
- The [task benchmark](performance.md#does-it-solve-tasks-as-well) for each model there: tasks solved, time and cost, alone and as workers under a strong model.

### How we know each step helped

The same measurements before and after, against pi and against the pib of the step before:

| Question | Measured by |
|---|---|
| Is it still light? | `bench/bench.py`, `bench/footprint.py` |
| Does it hold many agents? | `bench/swarm.py`, `tests/e2e_swarm.py` |
| Does it solve tasks as well, for how much? | `bench/quality.py`, with the same model and API for both |
| Is a swarm better than one agent? | To be made: larger tasks that can be split, solved by one agent and by a main session with workers |

The last one matters most. If a swarm isn't faster or cheaper for the same result, the rest is decoration.
