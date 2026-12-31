# Threads

Every session, the main one included, is a separate process (`pib --mode rpc`). The UI process acts as the hub: it starts the processes, routes messages and keeps the records.

## Starting a swarm

Say one of these words anywhere in your message:

| Word | What starts |
|---|---|
| `swarm it` | From 2 to 8 agents, each with a part of the work |
| `swarm it 14` | Exactly 14 (`swarm it with 14 agents` too), up to 48 |
| `zerg it` | As many as your [spending limit](usage.md#spending-limit) allows. Models with a price need one |
| `megacook` | 3 agents that do the same task, each in its own way and with all the thinking the model has. The main session picks the best |
| `grind it` | One try after another at improving one number: see [Grinding](#grinding) |

While you type, the line under your message says how many agents will start and about how much they will cost. The estimate comes from what threads usually use, or from this run once three of them have finished. If they don't fit in 80% of what is left of the limit, the message stays in the box and pib says what to change.

The model divides the work, but pib counts: `thread_swarm` starts nothing until it gets as many tasks as you asked for. Then all of them start at once, whatever `--max-threads` says. Words inside code or quotes, or in text that you paste, start nothing. `-p` needs `--threads`.

While they work, [one block](usage.md#the-threads-at-work) says how many are ready, what they have cost of the estimate, and which ones need something.

## Grinding

`grind it` improves one number in a loop: try a change, measure it, keep it only if the number got better, and again.

```
grind it: make startup 100x faster, accept nothing under 2x, every test must pass, stop at $5
```

1. **The main session looks at the project** and says what to measure: a command that prints the number, whether lower or higher is better, a command that must keep passing, and the files that belong to the measurement. pib runs the check once and the measurement six times. The first run doesn't count; the other five give the start, which is their median, and the noise, which is how far apart they are. If something fails, nothing starts.
2. **Every try is a thread** in its own worktree. It starts from the best version so far and knows what was tried before and how it went.
3. **pib judges it, not the model.** It takes what the try changed to a clean checkout, runs the check there, and measures as it did at the start. The change is kept only if the check passes and the number got better by more than the noise. A try that changes a file of the measurement is thrown away without running it.
4. **What is kept** becomes a commit on a branch, `pib/grind-...`, and the next try starts there. The rest goes, with its worktree and branch.

It stops at the target, after 5 tries in a row without a win (or as many as you say), when another try does not fit in the money, or when you say so: Esc, or `/stop grind`. That an agent sees nothing left to improve does not stop it.

At the end you have the number before and after, what was kept, the cost and the branch. Nothing is merged, and your files, your index and your branch stay as they were.

Good to know:

- It needs a git repository with a commit. It works from the last commit: what you have not committed is left out, except the files of the measurement, which are taken as they are.
- The checkouts don't have what git ignores, such as `node_modules`, so the commands have to install or build what they need.
- What a try costs is known after the first one. That one may use up to 80% of the money, and is cut short there.
- Only the files that the main session names are guarded. The line that says where it starts lists them: if one is missing, stop it and say so.
- "Accept nothing under 2x" does not throw smaller wins away, because they may add up. If the end falls short, pib says so.
- One try at a time, or up to 4 if you ask for it. Measurements never overlap, but tries at work can slow each other's measurements down. [Leaders](usage.md#several-leaders) don't know of each other: two that grind at once can measure at the same time.
- A try can't start threads. It can be read later, but not continued, because its folder is gone.
- Submodules are not checked out.

### Its record

Each grind leaves a file next to the threads of the session, `<session>.grind-<id>.jsonl`, that only you can read. There is none with `--no-session`. Lines are only added:

| `type` | What it has |
|---|---|
| `grind_start` | `goal`, `measure`, `check`, `better`, `unit`, `target`, `minimum`, `files`, `patience`, `maxCost`, `atOnce`, `commit`, and the start: `number`, `spread` and `runs` |
| `grind_try` | `try`, `idea`, `number`, `spread`, `runs`, `before` (the best until then), `kept`, `reason` (why not), `commit`, `base`, `cost`, `ms`, `model`, `thinking`, `thread`, `sessionFile` |
| `grind_end` | `reason`, `before`, `after`, `tries`, `kept`, `cost`, `ms`, `branch`, `commit` |

`number` is `null` for a try that was not measured, for example because the check failed.

## The tools

The model gets these tools:

| Tool | What it does |
|---|---|
| `thread_spawn` | Starts a thread on a task. Accepts `name`, `model`, `cwd`, `context` (`fresh`, or `fork` to copy the conversation), `worktree` and `question` ([whom it is for](#who-takes-a-question)) |
| `thread_swarm` | Starts all the agents of a swarm and returns their reports. It only works when you [ask for one](#starting-a-swarm) |
| `thread_grind` | Starts a [grind](#grinding) and returns how it went. It only works when you ask for it |
| `thread_send` | Writes to a thread or to the parent (`parent`): `steer` (after the current tool calls) or `follow_up` (when it would stop) |
| `thread_list` | Status, activity and task of each thread |
| `thread_read` | Latest messages and tool calls of a thread |
| `thread_wait` | Waits and returns the final reports (600 s by default) |
| `thread_stop` | Stops a thread and the ones under it |

- If a session is not waiting, reports reach it as a message once it is idle and none of its children are still working. It is not woken after an Esc: the reports that were ready by then, also those it was waiting for, follow your next message. There is a limit of 20 wake-ups.
- Limits: 4 threads at once (`--max-threads`; the agents of a swarm don't count), 2 levels deep (`--max-depth`), 256 unfinished and 2,000 in total. A waiting thread does not take up a slot. A finished one that gets a message from another session waits for its turn too; when you write to it yourself, it starts at once.
- With `worktree: true` the thread works in `<pib directory>/worktrees/...`, on a `pib/...` branch. **Worktrees are never deleted automatically.**
- The process of a finished thread closes after a second. If someone writes to the thread, it comes back from its file.
- `edit` and `write` lock the file, so two threads can change it at the same time without losing either change. Commands run with `bash` don't use the lock: for work on the same files, prefer worktrees.
- Threads are saved next to the session and are still available when it is resumed.
- Threads are available in the UI (on by default; `--no-threads` turns them off) and in `-p` / `--mode json` with `--threads`. `--mode rpc` on its own does not offer them.

## Who takes a question

In [the view with columns](usage.md#the-view-with-columns), each message to the main session carries a line that asks it to stay free: to answer what takes a look or two, and give changes and long searches to a thread. That line is about 150 tokens. The model decides, and pib shows under each question what it does with `thread_spawn` and `thread_send`:

- Both tools have a `question`, where the model says which questions the thread is for. If it says none, pib goes by the order: the first question it has just read that nobody has yet, or else the last one.
- The main session has answered when it writes a reply and has nothing else to do, so a question that it looks into while others come is still "on it".
- While the view is open, reports reach the main session with a line that says you have read them, so that it doesn't tell them again.
- When you give a question to someone else, a thread that was started only for it stops. Others are told to leave it.
- A thread that you start yourself is a copy of the main conversation, and has the same limits as those of the model: threads at once, depth, number and cost.
- When you talk to a thread, its answer doesn't go to the main session as a report. With its next message, it gets a note with what you said and how the thread ended. If the thread was working for it, it also gets the report that it waits for.

On the usual screen messages have no such line, and Enter and Alt+Enter say when they are read.

To watch, talk to or stop a thread yourself, see the [commands in the interface](usage.md#commands-in-the-interface).

## Running pi in the threads

`--engine pi` runs every session, the main one included, on your installed `pi`, with its login, models and extensions. pib remains the interface and the hub. `--engine /path/to/pi` picks a specific one.
