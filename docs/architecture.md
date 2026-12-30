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
- A single session without threads (`-p`, `--mode rpc`) has no hub: it is just the session process.

### Inside a session

| Part | Does | Files in `src/` |
|---|---|---|
| Front end | The interface, printing, the command line | `main` `cli` `setup` `print` `hub_print` `tui*` `editor` `keys` `picker` `complete` `desk` `tree_view` |
| Hub | Threads and their tools | `hub` `thread_tools` `pi_engine` |
| Session | The agent loop, the saved conversation, summaries, settings, trust | `rpc` `agent` `session*` `compaction` `prompt` `skills` `trust` `config` `message` `events` |
| Tools | `bash` `read` `write` `edit` `grep` `find` `ls` | `tools` `bash` `edit` `search` `diff` `truncate` `ignore` |
| Models | One request format for each API, over one HTTP client | `llm` `anthropic` `openai_chat` `responses` `google` `mistral` `bedrock` `http` `curl` `catalog_data` |

One turn: `agent` builds a request → the API's file writes it → `http` streams the reply → `assemble` puts it together → `agent` runs the tools it asks for and goes round again. Every step is also an event, a JSON line for whoever is listening.

### What already holds, and what doesn't

`tests/e2e_swarm.py` puts many threads through what goes wrong in practice. On 2026-12-30:

| What happens | Result |
|---|---|
| The hub is killed | Good: every session and command ends |
| The provider tells 20 threads at once to slow down | Good: all retry and finish |
| The provider goes silent for one thread | Good: that one fails, the others finish |
| Messages of 700 KB to a busy thread | Good |
| Four threads edit different lines of one file | Good: no change lost |
| Resuming after a crash | Good: finished reports are still there |
| A thread's process is killed | **Half**: its parent hears, but the command it was running stays alive |
| A thread finishes | **Bad**: its process stays open, about 7 MB each, until pib ends |
| `git` takes long to make a worktree | **Bad**: every session waits for it |
| More than 64 threads in one session | **Bad**: refused, even when the others finished long ago |

Two smaller limits seem to come from how the hub waits: it listens to one session at a time, for up to 20 ms (10 ms in the interface), instead of all of them at once. A report takes longer to arrive the more threads there are (12 ms with one, 113 ms with 64, though there the processor is also busy), and one key in twenty typed during an answer takes 18 ms or more to show, where pi needs 4. Beside a model that takes seconds, neither is urgent. The [measurements](performance.md#many-agents-at-once) have the details.

## Where it is going

The processes stay: 64 agents fit in less than 200 MB, and none can bring down another. What changes is the hub, from one file that does everything to a small core with clear parts.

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

### 1. A solid base

- **Pool**: wait for all the sessions at once, and wake up only when there is something to read. Close a thread's process when it finishes, and open it again from its session file if someone writes to it. End its commands if it dies.
- **Side jobs**: `git` runs apart, so it never holds up the others.
- **Limits by what is running**, not by how many there have been.
- **Order in the code**: the hub in the parts above, states as types instead of text, and the 322-line `handle()` split by command.
- Every row of the table above has to say "Good", and the tests run on every change.

### 2. Swarms

- **Roles**: a role has a model, tools, a spending limit and a time limit. "Workers use model X, at most $0.10 and 10 minutes each" is one setting.
- **Escalation**: a worker that fails or gives up is tried again, on a stronger model if there is one.
- **One brake for each provider**: when it says "slow down" to one thread, the others wait too, instead of each finding out.
- **Short reports**: the parent gets a summary, and the full text stays in a file it can read. Otherwise 50 reports fill its context.
- **Worktrees from start to end**: see what a thread changed, merge it or drop it.
- **The board**: every thread with its state, cost and last action. Enter one, write to it, stop it.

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
