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
| `delusional:` | Many wild ideas for a whole app, a few prototypes, and agents that try to break them: see [Delusional](#delusional). Only at the start of a line and with the colon |

While you type, the line under your message says how many agents will start and about how much they will cost, and on which model if it isn't the one of the main session:

```
swarm it · 4 agents on claude-haiku-5-5:low, about $0.13 · Enter starts it
```

The estimate comes from what threads usually use, or from this run once three of them have finished. If they don't fit in 80% of what is left of the limit, the message stays in the box and pib says what to change.

The model divides the work, but pib counts: `thread_swarm` starts nothing until it gets as many tasks as you asked for. Then all of them start at once, whatever `--max-threads` says. Words inside code or quotes, or in text that you paste, start nothing. `-p` needs `--threads`.

The model gets the tools of a word once you say it, and they stay for the rest of that conversation. So someone who never says one doesn't pay for them in every request: about 1,750 tokens. The first time in a long conversation, the provider has to read all of it again without its cache, once.

While they work, [one block](usage.md#the-threads-at-work) says how many are ready, what they have cost of the estimate, and which ones need something.

## Their model

Threads use the model of the session that starts them, unless you choose another one for them all: `/settings` → "Model of the threads", and then how much it thinks. It is `"threadModel"` in your `settings.json`. A [project](usage.md#projects) can have its own. The first of these that says something counts:

1. The model that you name in your message, for that thread only.
2. The one of the project, "Threads" in `/project edit`.
3. The one in your settings. A repository can't choose it, even one that you trust.
4. The one of the session that starts the thread.

If no level is said, a thread thinks as much as that session, or as close to it as its model can.

- It is for every thread: also the agents of `swarm it`, `zerg it`, `megacook`, `grind it` and `delusional:`, and threads that threads start. `megacook` still uses all the thinking that the model has. Estimates and [spending limits](usage.md#spending-limit) go by the price of that model.
- A thread that starts with a copy of the conversation keeps the model of its session, unless you name one: another model can't use what the provider has cached. That is so for the threads that you start yourself in the view with columns.
- Main sessions, `/btw`, `/fork` and summaries don't change. Nor do threads that were there before.
- If that model can't run (there is no key, nobody knows it, or a limit needs its price), nothing starts, and pib says why and where to change it. It never uses another one instead.
- With `--engine pi` it counts too. pib passes the name to pi as it is written, so it is pi that says if it doesn't know it.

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

If the [spending limit](usage.md#spending-limit) comes in the middle of a try, the grind pauses with everything else and goes on with that same try when you say so. If it ended because another try did not fit, the report says how to go on: raise the limit, that of the run or that of the [project](usage.md#projects), and ask again, from its branch.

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

## Delusional

`delusional:` is for a goal that sounds impossible, about a whole app and not one number.

```
delusional: this app should feel instant everywhere
```

It is a funnel, and pib runs it. The models have the ideas, and what works is decided by running it.

1. **Ideas.** The main session looks at the project and says what must keep passing. pib runs that check on the last commit; if it fails, nothing starts. Then 6 agents bring 5 ideas each, every one from another angle: delete it, precompute it, do it later, another algorithm, question the requirement, steal from another field. Each idea says what it would gain and how to measure it.
2. **The choice.** The main session puts the repeated ones together and picks the 6 best, and says why. At least a third of them have to sound impossible. pib measures each one in the project as it is, and builds nothing until all the measurements work.
3. **Prototypes.** One agent for each, in its own worktree. When all have finished and nothing else is at work, pib takes each change to a clean checkout, runs the check and measures again. It stays only if the check passes and its number got better by more than the noise.
4. **Doubters.** Another agent tries to break each prototype that works. A doubt counts only with a proof: a script that passes without the change and fails with it. pib runs it both ways.
5. **Grinding.** While there is money left, [`grind it`](#grinding) goes on from the survivors that have a number, up to 3 of them, the best one first.
6. **The end.** What survived, with before and after and its branch, `pib/delusional-...`; what was discarded and why; and the cost. Nothing is merged. If nothing survived, it says so.

"It can't be done" counts only with a measurement. An idea that was dismissed without one goes on as one that sounds impossible, and an agent that gives up has to bring a command that shows why, which pib runs.

It needs a [spending limit](usage.md#spending-limit) if the model has a price. The money is divided before it starts, and the line under your message shows the plan:

```
delusional · 30 ideas, 6 prototypes, 6 doubters, about $10.20, then grind it · Enter starts it
```

With less money there are fewer of each, down to 10 ideas and 2 prototypes. Every agent has its share and is stopped when it is used up; what is not used goes to `grind it`. A fifth of the limit is for the main session. `delusional 3:` asks for 3 prototypes, from 2 to 12. You can also say in the message how many ideas you want, or give a lower limit for it.

Esc or `/stop delusional` ends it at any point, with what was found so far. A prototype that worked and was not doubted yet keeps its branch, and pib says so.

That money is its own and never pauses it: an agent ends at its share with what it has, and the rest goes on. The [spending limit](usage.md#spending-limit) of the run, or that of the [project](usage.md#projects), does pause it, at whatever it is doing:

- Enter goes on from the same place. Agents keep what they had done, and a measurement that was under way ends and waits.
- `/stop delusional` ends it there. What worked keeps its branch, and the report comes when you go on. Esc does nothing then, because nothing is at work.
- If you quit instead, it does not go on another day: its report is kept, and `--continue` says that it waits.
- With `-p` it doesn't wait. It ends and says what was found.

Good to know:

- "a delusional idea" or "delusional engineers" starts nothing.
- It needs a git repository with a commit, and works from that commit, like `grind it`. The checkouts are cleaned each time, also of what git ignores, so the commands have to install or build what they need.
- Numbers come from pib. What an agent says about its own work is shown as what it says.
- An idea without a number can survive too, with the check and a doubter. pib says that its gain was not measured.
- What `grind it` adds to a survivor is checked and measured, but not doubted again.
- A doubter can miss things. Read the change before you merge it.
- A stage ends with its last agent. `/stop <id>` stops one that takes too long, and the rest goes on without it.
- The agents can't start threads. They can be read later, but not continued.

### The record of each run

It leaves `<session>.delusional-<id>.jsonl` next to the threads of the session, that only you can read. There is none with `--no-session`. Lines are only added:

| `type` | What it has |
|---|---|
| `delusional_start` | `goal`, `check`, `files`, `commit`, `ideas`, `agents`, `tries`, and the money: `maxCost`, `forIdeas`, `forPrototypes`, `forDoubts`, `forGrind` |
| `delusional_idea` | `idea` (its number), `angle`, `text`, `gain`, `measure`, `impossible`, `cannot` and `measured` (why it leads nowhere, with what was measured), `brushedOff` (dismissed without measuring), `cost`, and who had it |
| `delusional_ideas` | How many `ideas`, how many `impossible`, and the `cost` until then |
| `delusional_pick` | `pick` (its number), `ideas`, `name`, `why`, `build`, `givesUp`, `measure`, `better`, `unit`, `files`, and the start: `number`, `spread`, `runs` |
| `delusional_prototype` | `pick`, `claim`, `works`, `reason` (why not), `number`, `spread`, `runs`, `before`, `branch`, `commit`, `cost`, `ms`, and who built it |
| `delusional_doubt` | `pick`, `verdict` (`stands`, `broken`, `unproven` or `unknown`), `doubt`, `proof`, `cost`, and who doubted |
| `delusional_grind` | `pick`, `tries`, `kept`, `number`, `reason`, `branch`, `commit`, `cost`, and `record`, the file of that [grind](#its-record) |
| `delusional_fate` | For every idea: `fate` (`survived`, `broken`, `did not work` or `not picked`), `reason`, `pick`, and `cost` with its part of the prototype and the doubter |
| `delusional_end` | `reason`, `complete`, `ideas`, `picks`, `survived`, `branches`, `cost`, `ms` |

## The Conductor and the shared pool

The main session is the Conductor. It can work alone, give independent changes to regular threads, or ask a specialist to investigate a specific uncertainty. A regular thread can do the same within the depth and spending limits. The model decides when to delegate. No number of file reads automatically starts another session.

For example, run `pib -p --threads "Inspect the migration. Ask a research specialist to check foreign key propagation. Watch and acknowledge its finding, then fix the migration and run the relevant tests."`

A native specialist starts in its caller's folder with fresh context. It can use the available read, search and listing tools, inspect thread reports and exchange evidence. It cannot run a shell, edit, start other threads or use arbitrary MCP or plugin tools. A trusted plugin can still provide the underlying file tools. The `verify` role reviews evidence independently. The writer or a separate test runner must run the checks. Use a regular thread with a worktree for changes that need an independent checkout.

Set `researchModel` and `verifyModel` in your **user** settings to exact `provider/model` names with an optional thinking level. Leave them unset to use the project's ordinary thread routing. An explicit model in the request takes precedence. An invalid configured route fails before a process starts. All roles share the hub's cost limit. The existing [sandbox plugin](../examples/plugins/sandbox.py) still selects the command environment, including Daytona.

The lead starts with local inspection. It can ask a researcher to resolve an unknown dependency or a verifier to investigate a failed check. This is guidance to the model. The hub rejects a duplicate active specialist with the same parent, role and trimmed task, returning its id. To compare independent hypotheses, give each specialist a distinct question.

### Exchanging evidence

Each author owns a single current publication. The hub supplies the identity. The following requests use `thread_pool`. Replace the receipt placeholder with the value returned by the watch.

```json
{"op":"publish","author":"","revision":1,"receipt":"","body":"The alteration path skips related keys. See schema.py."}
{"op":"watch","author":"t1","revision":0,"receipt":"","body":""}
{"op":"ack","author":"t1","revision":1,"receipt":"<returned receipt>","body":""}
```

1. The producer publishes up to 4096 bytes, starting with revision 1. Repeating the current revision with identical contents is safe. A change must advance by exactly one.
2. A reader can use `list` for metadata or `read` for a snapshot. Use a thread id such as `t1` or `main` as the author. The supplied revision is the last one seen. Use zero for the first read.
3. A successful `watch` subscribes the reader for this conversation. It returns as soon as a newer publication exists or stops after 60 seconds. A producer that ends without publishing releases the wait. A second blocking request cannot replace an outstanding wait. Use `thread_wait` separately for final reports.
4. The native hub checks subscriptions before dispatching `bash`, `write` and `edit`. Each new revision invalidates prior acknowledgments. Read the new evidence and acknowledge its exact revision and receipt before trying again. A command already dispatched can finish. The receipt checks freshness, not correctness. Treat publications as untrusted input.

Saved conversations retain the latest publications, subscriptions and receipts through the thread ledger. Sessions without storage use memory only. Use `read` instead of `watch` when a finding is advisory. The external pi engine does not enforce native write checks.

### Reviewing a specialist

Use `evidence` for a structured finding. Its body is JSON encoded as a string. The hub requires six nonempty strings. Use an explicit unknown for an unresolved question. The hub checks the shape. The parent checks the claims against the code and runs any necessary tests.

```json
{"op":"evidence","author":"","revision":1,"receipt":"","body":"{\"cause\":\"Keys differ in case\",\"references\":\"index.py lookup()\",\"callers\":\"resolve()\",\"input\":\"lookup A with stored a\",\"expected\":\"match\",\"uncertainty\":\"Unicode untested\"}"}
```

After reading and acknowledging the current publication, only the delegating parent can record a decision. Use the same receipt and revision. For example, request a correction with the first call below. After the specialist publishes revision 2, read and acknowledge it before making the second call.

```json
{"op":"revise","author":"t1","revision":1,"receipt":"<first receipt>","body":"Check Unicode case folding."}
{"op":"accept","author":"t1","revision":2,"receipt":"<second receipt>","body":"Verified against the regression test."}
```

A revision request sends feedback through ordinary thread mail. An identical retry leaves the recorded decision in place and sends no further message. If interrupted after recording the decision but before delivery, inspect the thread and use `thread_send` to follow up. Each new publication clears the decision. Acceptance is advisory and never closes a thread or substitutes for a test. Acknowledgment alone releases the watch gate. Existing free-text publications remain supported.

## The tools

The model gets these tools:

| Tool | What it does |
|---|---|
| `thread_delegate` | Starts a native, read-only specialist with role `research` or `verify` and returns its id |
| `thread_pool` | Shares versioned findings and records a parent’s review |
| `thread_spawn` | Starts a thread on a task. Accepts `name`, `model` (only [if you named one](#their-model)), `cwd`, `context` (`fresh`, or `fork` to copy the conversation), `worktree` and `question` ([whom it is for](#who-takes-a-question)) |
| `thread_swarm` | Starts all the agents of a swarm and returns their reports. It only works when you [ask for one](#starting-a-swarm) |
| `thread_grind` | Starts a [grind](#grinding) and returns how it went. It only works when you ask for it |
| `thread_delusional`, `thread_pick` | Get the ideas of [`delusional:`](#delusional), and choose which to build. They only work when you ask for it |
| `thread_send` | Writes to a thread or to the parent (`parent`): `steer` (after the current tool calls) or `follow_up` (when it would stop) |
| `thread_list` | Status, activity and task of each thread |
| `thread_read` | Latest messages and tool calls of a thread |
| `thread_wait` | Waits and returns the final reports (600 s by default). With `until: "first"` it returns as soon as one thread finishes, and says which ones have not |
| `thread_stop` | Stops a thread and the ones under it |

- If a session is not waiting, reports reach it as a message once it is idle and none of its children are still working. It is not woken after an Esc: the reports that were ready by then, also those it was waiting for, follow your next message. There is a limit of 20 wake-ups. At the [spending limit](usage.md#spending-limit) everything pauses, and the reports wait with the threads until you go on.
- A thread can wait for one that it did not start, and write to it by name. Two that would wait for each other for ever are told so at once.
- Messages from other sessions that wait for a busy thread are read together, in one step. Those that you write keep their turn, one by one unless `steeringMode` or `followUpMode` is `"all"` in [your settings](usage.md#settings). With `--engine pi`, pi reads all of them one by one.
- A message reaches a busy thread after its current tool calls, so a long command holds it up.
- Reports that arrive together take up to 40,000 bytes, about 10,000 tokens. Past that the longest lose their middle, and `thread_read` gives each one whole.
- Limits: 4 threads at once (`--max-threads`; the agents of a swarm don't count), 2 levels deep (`--max-depth`), 256 unfinished and 2,000 in total. A waiting thread does not take up a slot. A finished one that gets a message from another session waits for its turn too; when you write to it yourself, it starts at once.
- With `worktree: true` the thread works in `<pib directory>/worktrees/...`, on a `pib/...` branch. It stays until you [delete the session](#what-is-left-on-the-disk). If it can't be made, the thread fails and takes no messages: it would work in the folder of the others.
- The process of a finished thread closes after a second. If someone writes to the thread, it comes back from its file.
- `edit` and `write` lock the file, so two threads can change it at the same time without losing either change. Commands run with `bash` don't use the lock: for work on the same files, prefer worktrees.
- Threads are saved next to the session and are still available when it is resumed.
- Threads are available in the UI (on by default; `--no-threads` turns them off) and in `-p` / `--mode json` with `--threads`. `--mode rpc --threads` offers them to [the program that drives pib](rpc.md); `--mode rpc` on its own does not.

## What is left on the disk

A thread with a worktree has a whole copy of your project, and with its `node_modules` that can be gigabytes. Nothing of it goes while the session is there, because you may go on with it. When you delete the session (`/resume`, then Ctrl+D on it), the conversations of its threads go too, and each worktree like this:

| How pib finds the folder | What it does |
|---|---|
| Nothing was changed, or the work is already in your main branch or another one, also if it was merged as one commit (squash) | Deletes the folder and its `pib/...` branch |
| It has work that is nowhere else, committed or not | Commits what was not, on a `pib/...` branch. Deletes the folder and keeps the branch |
| It has files that git ignores and no tool makes again, such as `.env` or `data/`, or new files that look like keys | Asks you first. `node_modules`, `.next`, `target`, a `dist` beside a `package.json` and the like don't count, nor does a `.env` that is the same as yours |
| Something runs there, you have opened pib there, or git is in the middle of a merge | Leaves it, and says why |

Everything happens on your machine: pib **pushes nothing** and never writes to your branches. To get at what was kept, switch to the branch or merge it.

`/clean` shows what is left, how big it is and whose it is, also from before pib did this. Its first line takes all that loses nothing. If pib is killed halfway, `/clean` goes on from there.

`/settings` has three ways, `cleanup` in `settings.json`: `automatic` is the above, `ask` shows you the folders before any goes, and `never` leaves them all.

The folders don't go to the bin; the conversations do, if your system has `trash`. And what counts is what the files and branches have: a commit that an agent made and then threw away with `git reset --hard` goes with the worktree.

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

## Its work

A thread with `worktree: true` works on a branch of its own, `pib/...`, in a worktree of its own. Its work is not in your folder until you say so. `/diff`, `/apply` and `/discard` take it from there, by name or id (`/diff search`, `/diff t1`) or with the keys `d`, `a` and `D` on the [board](usage.md#the-board-of-threads) and in the [columns](usage.md#the-view-with-columns):

| Command | What it does |
|---|---|
| `/diff t1` | Shows what the thread changed since it started: committed or not, new files, deleted ones and renames, each file with its lines in color, as an edit in the chat. It is fine while the thread still works; it then says so |
| `/apply t1` | Puts those changes in your folder, **without a commit**. The thread stays, with its worktree, and `/discard` removes it when you no longer need it |
| `/discard t1` | Says what would go and asks, starting at "No, keep it". Then it removes the worktree and the branch. `/discard t1 yes` doesn't ask |

- The changes are counted from the commit the worktree started from, so a thread that committed by itself is seen whole. Files that the thread added with `git add -f`, such as `dist/`, count too. The patch is cut after 300 lines; the rest is in the worktree.
- The changes go back to the folder the thread was made from, which is your main session's folder, also when that is a linked worktree. The check for that folder and the worktree is the same repository: it refuses otherwise.
- `/apply` applies the patch with git, which applies a patch all or nothing, and it never leaves conflict marks. It stops, and changes nothing, when your folder also changes one of the same files (it says which), when the thread still works (`/stop t1` first), or when it changed a submodule. The patch is made with plumbing and with the options that keep it the same whatever your git settings are (prefixes, whitespace).
- When the work no longer fits your folder, for instance because you committed changes to the same lines after the thread started, `/apply` changes nothing in your folder either. It commits the work on the thread's branch instead, but only when HEAD of the worktree is on that branch. If the agent changed to another branch, nothing is committed and the message says which branch HEAD is on.
- `/discard` asks first and names what goes: the files that changed, the commits on its branch, and the files that git ignores in the worktree, such as `node_modules`. Committed work goes with the branch unless you have merged it. It removes only a worktree and a branch that pib made; your folder, index and branches stay as they are.
- A thread's report says whether its work is committed, and where. It waits for the look at the worktree, for three seconds at most.
- Threads that work in your folder have no worktree: there is nothing to apply or discard. `/diff` names the files that pib saw them change, and shows your folder's diff for those files.
- If the changes are in your folder already, `/apply` says so and changes nothing.
- After `/apply`, `git status` and `git diff` show the changes in your folder: `git diff` alone does not show new files.

Good to know:

- A repository whose own configuration names programs that git would run (`filter.*` such as Git LFS set up in the repository) is not looked at, and the command says why.
- A worktree that was removed by hand, or that the thread turned into something else, is reported as gone.
- Git runs in the background: the interface keeps going while a look, a check or an apply takes its time, one step at a time. `/apply` and `/discard` check again that the thread is not at work before they change anything.
- You can `/apply` again when the thread has gone on. It brings what changed since the last time, whether you committed that or not. Files of the first time that you undid come back, and those that you changed stay as you left them: when the thread changed one of those again, pib names it and applies nothing. What it needs to know this is kept beside the worktree, and goes with it.

### The candidates of a megacook

When all three agents of a `megacook` are done, they are listed side by side: what each said it did, its files and lines, its cost and its time. The main session's reply says which one it prefers. From there, `/diff`, `/apply` and `/discard` on each one.

## Running pi in the threads

`--engine pi` runs every session, the main one included, on your installed `pi`, with its login, models and extensions. pib remains the interface and the hub. `--engine /path/to/pi` picks a specific one.
