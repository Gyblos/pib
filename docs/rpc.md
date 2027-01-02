# Driving pib from another program

`pib --mode rpc --threads` lets a program do what the terminal interface does: talk to the main session, follow its [threads](threads.md), answer them, stop them and keep an eye on the money. A desktop app, an editor extension or a script can be built on it.

It reads commands on stdin and writes answers and events on stdout, each one a line of JSON. No port is opened. Without `--threads`, `--mode rpc` is [pi's protocol](usage.md#without-the-interface) for a single session, as always.

## A first client

This one asks for two threads, shows how each one is, and leaves when all is done:

```python
import json, subprocess, sys

pib = subprocess.Popen(["pib", "--mode", "rpc", "--threads", "--approve"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
threads, run = {}, {}

def send(**command):
    print(json.dumps(command), file=pib.stdin, flush=True)

send(id="1", type="prompt", message=sys.argv[1])
for line in pib.stdout:
    event = json.loads(line)
    if event["type"] == "thread_state":
        thread = threads.setdefault(event["thread"], {})
        thread.update(event["state"])
        print(thread["name"], thread["status"], thread["activity"])
        if event["thread"] == "main" and thread["status"] == "done" and thread["turns"] > 0:
            break
    elif event["type"] == "run_state":
        run.update(event["state"])
    elif event["type"] == "response" and not event["success"]:
        sys.exit(event["error"])
print(threads["main"]["report"])
pib.stdin.close()
pib.wait()
```

`--approve` is about [trust](#trust): leave it out in a folder that you have not written yourself, and answer the question.

## Commands

A command has a `type`, and an `id` if you want to know its answer when it comes:

```json
{"id":"7","type":"prompt","thread":"t3","message":"yes, blue"}
{"id":"7","type":"response","command":"prompt","success":true,"thread":"t3","data":{"disposition":"taken"}}
```

When it could not be done, `success` is false and `error` says why. Answers may come in another order than the commands.

`thread` says which session it is for, by its id. Without it, it is for the main session, whose id is `main`. A thread keeps its id while pib runs and when the session is resumed; no other one gets it.

### Messages

| Command | Fields | Does |
|---|---|---|
| `prompt` | `message`, `images`, `streamingBehavior`, `words` | Gives a session a message. If it is at work it hears of it when it ends, or after the current step with `"streamingBehavior":"steer"` |
| `steer`, `follow_up` | The same | A `prompt` with one behavior or the other |
| `abort` | | Stops what the session is doing. Its threads go on |

The answer to a message says that it was taken, not that it was read: `"disposition"` is `taken`, or `held` when the spending limit has everything paused. If the session refuses it later there is a `thread_notice`. An image is `{"type":"image","data":"<base64>","mimeType":"image/png"}`.

**Text that your user did not write.** In a message to the main session, words such as [`swarm it`](threads.md#starting-a-swarm) start agents, which cost money. A web page or a file may have them too. When you send text that was pasted or comes from elsewhere, add `"words":false`, and nothing in it counts as an order.

### Threads

| Command | Fields | Does |
|---|---|---|
| `thread_open` | `message` | Starts a thread without the main session. It knows what was said there. Gives its id |
| `thread_stop` | `thread` | Stops a thread and those under it. `grind` and `delusional` stop those. Gives how many were `stopped` |
| `thread_read` | `thread`, `leave` | The user has read what the thread reported. With `"leave":true`, its question doesn't wait for them either |
| `follow` | `threads` or `all` | Whose text you want as it is written. At first that of the main session only. It also keeps those threads at hand, so their next answer starts sooner |
| `plan_swarm` | `message` | What a message would start, before you send it: `word`, how many agents (`least`, `most`), `costOfEach` in dollars, and a `summary` to show. `word` is null if it starts nothing |

### Its work

What [`/diff`, `/apply` and `/discard`](threads.md#its-work) do with what a thread changed in its worktree:

| Command | Fields | Does |
|---|---|---|
| `thread_diff` | `thread` | Gives what it changed since it started. It can be asked while the thread works |
| `thread_apply` | `thread` | Puts its changes in your folder, without a commit. After an earlier one, only what is new |
| `thread_discard` | `thread`, `yes` | Gives what would be lost. With `"yes":true` it removes the worktree and its branch |

The answer comes when git has finished, and others may come before it. Its `data` has a `state`, and `text` says it in words when there is something to add:

| `state` | |
|---|---|
| `diff`, `plan` | What `thread_diff` and `thread_discard` found |
| `folder` | The thread works in your folder: `paths` are the files that pib saw it change, and `patch` is the diff of your folder for them |
| `applied`, `removed` | Done |
| `nothing`, `already` | There is nothing to do: it changed nothing, or your folder has it already |
| `blocked` | Your folder changes the same files, `clashes`. Commit, stash or undo those first |
| `moved_on` | It does not fit your folder as it is now. `committedOn` is the branch where pib left its work, or null |
| `submodule`, `refused`, `busy`, `gone`, `failed` | `error` says why |

From `blocked` down nothing was done in your folder: `success` is false, and `error` is the sentence to show. What can be told at once, such as that the thread is still at work, or has no worktree, comes without `data`.

| Field | In | |
|---|---|---|
| `files` | `thread_diff`, `thread_discard`, `thread_apply` | `path`, `change` (`added`, `changed`, `deleted`, `renamed` or `type`), `from` if it was renamed, lines `added` and `removed`, `binary`, `submodule` |
| `patch`, `patchCut` | `thread_diff` | As git writes it, to be shown. Over 2 MB it is cut, and `patchCut` is true |
| `worktree`, `branch`, `headBranch`, `base` | `thread_diff`, `thread_discard` | Where the work is, and the commit it started from. `headBranch` is the one the thread left there, or null |
| `commits`, `uncommitted` | `thread_diff`, `thread_discard` | How many commits it made, and how many files are in none |
| `ignored` | `thread_diff`, `thread_discard` | Files that git ignores, which are not in `files` and `thread_apply` leaves out: how many, `count`, and the `first` ones. null if they could not be counted |
| `atWork` | `thread_diff` | It is still changing things |
| `sinceLast` | `thread_apply` | Whether `files` are only what is new since an earlier one |
| `clashes`, `committedOn` | `thread_apply` | See above |

### The run

| Command | Fields | Does |
|---|---|---|
| `get_hub_state` | | Gives [the whole state](#the-state) |
| `answer` | `question`, `yes` | Answers what a [plugin](plugins.md) asks about a call |
| `set_limit` | `limit` | Changes the [spending limit](usage.md#spending-limit), in dollars. `null` takes it away. One that comes before the session has said its model, and can't be kept because that model has no price, goes back to the one before with a `thread_notice` |
| `go_on` | | Goes on after the limit, which grows by `goOnAdds`; or with what an earlier run left |
| `let_go` | | Leaves what an earlier run had paused as it is |

### What a session understands

Every other command goes to the session as it is, and is [pi's](usage.md#without-the-interface): `get_state`, `get_messages`, `get_entries`, `get_tree`, `set_model`, `set_thinking_level`, `get_available_models`, `compact`, `bash`, `fork`, `export_html` and so on, for any thread. `new_session` and `switch_session` are only for the main one, and end its threads.

## Events

| Event | Fields | Says |
|---|---|---|
| `thread_state` | `thread`, `state` | What has changed of a thread, or a new one |
| `thread_gone` | `thread` | It is no longer there: the main session went to another conversation |
| `run_state` | `state` | What has changed of the run |
| `events_lost` | `state` | You were [too slow](#a-slow-client), and here is everything again |
| `thread_event` | `thread`, `event` | What a thread does: one of the events of `--mode json` |
| `thread_status` | `thread`, `status` | A thread started, waits, ended |
| `thread_notice` | `thread`, `message` | Something for the user to read |

Those of the main session come as in `--mode json`, without a wrapper: `message_start`, `message_update`, `message_end`, `tool_execution_start` and the rest. Pieces of an answer that arrive together come in one `message_update`.

To show a list you only need the state; to show a conversation, ask for `get_messages` and add what each `message_end` brings. In a long one, `"last": 100` brings only the last 100 messages, and `earlier` says how many came before.

## The state

It has two parts, `threads` and `run`. You can keep it in two ways that give the same: ask for `get_hub_state`, or start with nothing and put the fields of each `thread_state` and `run_state` over the ones you had. Everything is told from the start, so a client that reads from the first line never has to ask. Changes that come close together are told once, ten times a second at most.

The main session is the first of the `threads`. Each one has:

| Field | |
|---|---|
| `id`, `name`, `parent`, `depth`, `task` | Who it is, who started it and for what |
| `status` | `queued`, `running`, `waiting` for its threads, `paused` by the limit, `done`, `failed` or `stopped` |
| `attention` | Where to show it: `needs_you`, `working`, `paused`, `ready` to be read, or `idle`. It is [the same rule](usage.md#the-view-with-columns) as in the terminal |
| `question` | What it asked at the end of its report, or "" |
| `activity` | The tool at work, such as `bash npm test`, or "" |
| `report`, `error` | The last text that it wrote, and what made it fail |
| `model`, `thinking`, `contextTokens`, `contextWindow` | |
| `turns`, `toolCalls`, `cost`, `planCost` | What it took, in dollars; `planCost` is the part that a plan paid |
| `files` | What it changed: `path`, lines `added` and `removed` |
| `tests` | How its last tests went: `passed`, `failed`, `unclear`, or null |
| `quiet` | It has given no news for two minutes |
| `cwd`, `worktree`, `branch` | Where it works |
| `sessionId`, `sessionFile`, `sessionName` | |
| `role` | `try` for one of `grind it`, `scout`, `builder` or `doubter` for one of `delusional:`, or "" |
| `startedAt`, `endedAt` | Milliseconds since 1970, or null |

And the run:

| Field | |
|---|---|
| `limit`, `spent`, `planCost` | Dollars. `limit` is null without one |
| `paused` | Why everything is paused, or null |
| `canGoOn`, `goOnAdds` | Whether `go_on` does something, and what it adds to the limit, or null |
| `leftOver` | An earlier run left something paused |
| `questions` | What plugins ask: `id`, `thread`, `title`, `text`, and `until` when it stops waiting by itself |
| `conflicts` | Files that several threads changed: `path` and `threads` |
| `notes` | What plugins show under the box: `plugin` and `text` |
| `trust` | Whether the files of the folder count: `yes`, `no`, or "" when it has none |
| `grind` | The last [`grind it`](threads.md#grinding), or null: `start`, `best`, `aim`, `unit`, what it is `doing`, and each of its `tries` |
| `delusional` | The last [`delusional:`](threads.md#delusional), or null: its `ideas` and `prototypes` |

Fields may be added: leave alone those that you don't know.

## Trust

In a folder with files that tell the agent how to behave, and that nobody has decided about, pib asks before it starts:

```json
{"type":"trust_request","folder":"/work/shop","files":["AGENTS.md"],"plugins":false,"answers":["Trust it","Trust it this time only","Don't trust it: leave those files out","Leave them out this time only"]}
```

Answer with the number of one, from 1: `{"type":"trust","answer":1}`. Show the question to your user: [what they say matters](usage.md#project-trust). Commands that you send before wait for it. `--approve` and `--no-approve` skip it.

## A slow client

pib never waits for you to read. When a few megabytes are waiting, it leaves out text on its way, which comes whole in `message_end`. When much more is, it leaves out events too. Once you read again you get `events_lost` with the whole state, and everything after that. Answers are never left out.

## The end

When stdin closes, pib answers what it was asked, stops every session and leaves, also if they are at work: warn your user before that. What they did is in the session, and `pib --mode rpc --threads -c` goes on with it. It ends with 0, or with 1 and the reason on stderr if it could not start or the main session was lost.

One program drives one pib. For several projects, start one in each folder; each has a spending limit of its own.

`--engine pi` does not work in this mode, and signing in is done with [`pib auth`](providers.md#connecting-an-account).
