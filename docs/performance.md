# Is pib better than pi?

It depends on what you mean, so here is each part with its evidence.

| Question | Answer today |
|---|---|
| Does the program use less time and memory? | **Yes.** Measured below: it starts about 15 times faster and takes about 15 times less memory. The [more agents at once](#many-agents-at-once), the more it shows. |
| Will you notice with a real model? | **A little.** In small tasks pib took about 10% less time in total: most of it goes into waiting for the model. |
| Does it solve tasks as well? | **About as well in small tasks**: 272 of 420 against pi's 280, a difference that can be chance. [Details](#does-it-solve-tasks-as-well). |
| Is it cheaper? | **No.** The cost is the same. |
| Does it do things pi doesn't? | Yes, [threads](threads.md). |
| Does pi do things pib doesn't? | Yes, [quite a few](pi-compatibility.md#not-ported-yet), and it is a mature program. |

So pib is not better than pi in general. It is lighter, and in small tasks it works about as well for the same money.

## The weight of the program

`bench/bench.py` runs both programs against a local mock model that answers at once, so this is the cost of the program alone. Medians of 20 rounds (7 with eight processes or threads, 3 for the idle interface) over `https`, on an M1 Max. In each round pi and pib run one after the other in random order, because the machine was busy with other work: absolute times would be lower on a quiet one, for both. The last column is how many times more pi uses, with its 95% interval.

| Scenario | | pi 1.12.0 | pib | pi / pib |
|---|---|---|---|---|
| One question and its answer | time | 280 ms | 19 ms | 15x (13 to 16) |
| | memory | 143 MB | 10 MB | 15x (15 to 15) |
| | CPU | 345 ms | 11 ms | 32x (32 to 33) |
| Answer in 20,000 pieces | time | 482 ms | 60 ms | 8.0x (7.9 to 8.3) |
| 30 file reads | time per call | 11 ms | 10 ms | 1.1x (1.1 to 1.1) |
| | memory | 307 MB | 33 MB | 9.3x (9.2 to 9.4) |
| 30 shell commands | time per call | 7.7 ms | 3.6 ms | 2.2x (1.9 to 2.3) |
| Resume a session of 803 messages | time | 318 ms | 46 ms | 6.9x (6.4 to 7.2) |
| Interface left alone | memory | 141 MB | 14 MB | 10x (10 to 10) |
| Eight processes at once | time | 1.8 s | 1.2 s | 1.5x (1.4 to 1.5) |
| | memory | 1297 MB | 75 MB | 17x (17 to 17) |
| A session with eight threads | time | — | 1.3 s | |
| | memory | — | 93 MB | |

With `--engine pi`, eight threads take 4.4 s and 1.5 GB (a single, earlier measurement).

### Where the difference comes from

- **Starting.** Node alone takes 34 ms to start and `pi --version` 192 ms, so most of the wait is loading pi's own code. pib is a compiled program with nothing to load: `pib --version` takes 7 ms.
- **Memory.** An empty Node process already takes 46 MB, more than three times a whole pib.
- **During the work.** pib spends less CPU on each piece of an answer and on each tool call. In time, this is the smallest gain: 1 ms for each file read and 4 for each command.

### What it means for you

Each start saves about a quarter of a second and each tool call a few milliseconds. A model takes seconds to answer, so in a single task the difference is small. It adds up when you start many sessions, in scripts, in threads, or on a machine short of memory.

TLS comes from libcurl, because Blood's own is unaudited. pib keeps the connection open between requests, so only the first one pays for the handshake.

### Repeat it

```sh
python3 bench/bench.py --agent pi=/path/to/pi --agent pib=./bin/pib --tls      # without --tls for http
```

It takes about four minutes. The results, with every sample, are in `bench/results/`; the ones over `http` are from an earlier version of pib.

The next two sections have their own:

```sh
python3 bench/swarm.py --agent pi=/path/to/pi --agent pib=./bin/pib
python3 bench/footprint.py --pi-modules /path/to/node_modules --pi-source /path/to/pi
```

## Many agents at once

`bench/swarm.py`, with the same mock model. Every agent makes two tool calls and gets an answer that takes one second to arrive, so nothing can end in less than about 1.1 seconds. Medians of 3 rounds in random order, on the same busy M1 Max with 64 GB.

| Agents | pi: time | pib: time | pib, threads: time | pi: memory | pib: memory | pib, threads: memory |
|---|---|---|---|---|---|---|
| 1 | 1.6 s | 1.3 s | 1.3 s | 118 MB | 2 MB | 7 MB |
| 4 | 1.6 s | 1.2 s | 1.3 s | 478 MB | 10 MB | 15 MB |
| 8 | 1.8 s | 1.3 s | 1.3 s | 933 MB | 20 MB | 26 MB |
| 16 | 2.4 s | 1.3 s | 1.3 s | 1.9 GB | 40 MB | 47 MB |
| 32 | 3.8 s | 1.3 s | 1.3 s | 3.8 GB | 80 MB | 88 MB |
| 64 | 6.5 s | 1.5 s | 1.5 s | 7.5 GB | 160 MB | 173 MB |

"pi" and "pib" are that many separate processes, since pi has no threads. "Threads" is one pib session that starts them, waits and gets their reports, so it does more. With 64, pi used 31.1 seconds of processor and pib's threads 1.1. The hub itself took 0.1. From the end of a thread to its report reaching the parent there are 1 to 3 ms.

Memory here is what macOS calls the footprint, which counts once what several processes share. Adding up the resident memory of each process, as in the table above, gives 10.2 GB for 64 of pi and 491 MB for pib's threads.

[What goes wrong in a swarm](architecture.md#what-goes-wrong-and-what-happens-then) has its own tests.

### How fast the screen answers

Time until the terminal shows it, with a model that answers at once:

| | pi, median | pi, slowest 5% | pib, median | pib, slowest 5% |
|---|---|---|---|---|
| A key, with nothing going on | 1.5 ms | 4.5 ms | 0.3 ms | 1.3 ms |
| A key, during an answer | 1.5 ms | 3.4 ms | 0.2 ms | 0.9 ms |
| A key, with 32 threads at work | — | — | 0.2 ms | 1.5 ms |
| From Enter to the answer | 52 ms | | 4 ms | |

Nobody notices the difference in a key: both are far faster than a screen can draw.

### A long session

1,000 tool calls in one conversation, medians of 3:

| | pi | pib |
|---|---|---|
| Total time | 12.4 s | 4.9 s |
| Each call, first 100 and last 100 | 7 → 16 ms | 4 → 6 ms |
| Memory, at most | 431 MB | 26 MB |
| Processor instructions | 94.7 thousand million | 14.9 thousand million |
| Session file | 993 KB | 991 KB |
| Sent to the model | 180 MB | 178 MB |

An earlier round, with the machine busier, took 22.7 and 14.3 seconds; the processor instructions were the same. Both slow down as the conversation grows, because this API gets all of it every time. On disk and on the network they are the same.

## Does a change make pib heavier?

`bench/compare.py` compares two builds of pib in about a minute, and can be trusted while the machine is busy:

```sh
python3 bench/compare.py origin/main bin/pib     # commits, or programs already built
```

Both do the same work against the mock model, taking turns in random order: start, answer, use tools, resume a session, wait in the interface, run four threads. It shows three groups:

- **Exact**: the size of the program, and the tokens of instructions and tools that go with every request.
- **Measured**: processor instructions, memory, and how often the idle interface wakes up. Other programs hardly change these. A row says `HEAVIER` only if the whole 99% interval of the change is above zero and the change is above a floor: 3% for instructions, 5% for memory, 10% for wakeups. The floor is there because a change in one place makes the compiler arrange the rest differently: we saw 2% in code that nobody had touched. `unclear` means that more `--rounds` are needed.

- **Only a hint**: times and CPU, which a busy machine does change. They count with `--times`.

Changes below the floor can add up, so now and then compare with an older commit too.

`--selftest` compares a build with itself, which must show nothing, and with three that are worse on purpose: slower, with more memory and with a longer prompt.

It is not part of CI. If one day it is, these limits would be reasonable for one pull request: 2% for the size, 25 tokens of instructions and tools, 3% for instructions, 5% for memory and 10% for wakeups, unless the pull request says why it needs more. Linux does not let a program count its instructions without special rights, so there only the exact rows, and the memory and wakeups of the interface, would decide.

## Building and installing

`bench/footprint.py`, medians of 3 builds:

| | pi | pib |
|---|---|---|
| Build from nothing | 7.0 s | 2.3 s |
| Build after changing one line | 2.0 s | 1.0 s |
| Memory of the largest build process | 787 MB | 638 MB |
| Installed | 248 MB with Node, 16,369 files | 2.9 MB, 1 file |
| Packages it needs | 121 | none, only the system's libcurl |
| Lines of code, without the model list | 153,000 | 23,000 |

pi does more than pib, extensions among other things, so fewer lines is not all merit. More aggressive compiler options (`--lto`, `--opt 3`) make the build up to eleven times slower and the program at most 7% smaller; we did not measure whether they make it faster.

## Does it solve tasks as well?

Both use the same model, but the system prompt, the tools and what each program sends are different, and that can change the result. So we measured it on 2026-12-30 with Claude Haiku 5.5 at medium thinking: 84 tasks, 5 times each, 840 runs, $2.07.

| | pi 1.12.0 | pib | pib against pi (95% interval) |
|---|---|---|---|
| Tasks solved | 280 of 420 | 272 of 420 | -1.9 points (-8.3 to +4.5) |
| Our tasks | 69 of 70 | 65 of 70 | |
| Python exercises | 106 of 170 | 99 of 170 | |
| Go exercises | 105 of 180 | 108 of 180 | |
| Median time | 17.0 s | 15.0 s | pi takes 1.10x (1.04 to 1.16) |
| Waiting for the model | 13.3 s | 13.0 s | no clear difference |
| The agent and its tools | 2.5 s | 0.5 s | pi takes 4.1x (3.2 to 5.2) |
| Mean cost | $0.0025 | $0.0024 | no clear difference |

By the rule set before the first run, pib is **as good as pi, within 10 points**. That does not rule out that it is a few points worse: the interval reaches -8.

### What pi does better

pi asks the API for *strict* tools, and when we measured this pib did not. It does now, but we have not repeated the benchmark, so the numbers here are from before. In that mode the model can't write malformed tool arguments, and it has to state every option of a tool, even if only to leave it empty. The results show both effects:

- **Malformed tool calls**: 31 with pib and none with pi. pib repairs the simple ones and returns the rest to the model as an error.
- **Commands without a time limit**: 5 runs of pib ran out of time, against 1 of pi, and they were stuck in a slow command that the model had started. In the sessions we kept, those of unsolved tasks, the model stated the time limit option in all 338 commands with pi and in none of 326 with pib.

This may explain part of the difference in our own tasks, where pib lost 3 of 5 runs of one of them that way. We have not measured how much.

### How it works

`bench/quality.py` gives both the same 84 programming tasks. Each run happens in a new container, and a hidden check decides whether the job is done.

- **14 of ours**: fixing bugs, writing code from a specification, finding the commit that broke something, editing one line in a huge file, following a project's rules or a user who changes their mind.
- **70 public exercises** in Python and Go, from the [set that Aider uses](https://github.com/Aider-AI/polyglot-benchmark). We added them after a trial run in which the model solved nearly all of ours: when everything gets solved, a tie says little.

What makes it fair:

- Same model, same thinking level, same starting files. Each program keeps its own prompt and tools, because they are part of what we compare.
- The agents run one after another in random order, several times per task, because the same model does not always answer the same.
- A gateway measures time, tokens and cost for both in the same way. It also warns if they ask the model for different effort.
- Every check has to reject the starting files and accept a known solution.
- An agent has 5 minutes per task. If it has to be stopped, the task counts as not solved.
- The rule was set before the first run: pib is "as good" only if the 95% interval of the difference in tasks solved stays within 10 points. With too few runs the answer is "not settled".

What it cannot tell: the tasks are small, so they say little about long sessions or large projects, and the model may have seen the public exercises before. For that, the next step would be a public benchmark such as Terminal-Bench.

### What has changed since

When we ran it, pi already used Anthropic's message threads, which send only what is new, and let a model write up to 128,000 tokens in one answer. pib did neither, and now does both. We have not repeated the benchmark.

We did check message threads alone, with Claude Haiku 5.5 reading 12 files one by one. In 3 complete runs with them, pib sent 116 KB per run. Without them it had sent 530 KB after 10 or 11 of the 13 requests, when our spending limit stopped it. The wait for the first word was the same, 0.9 seconds, and each token costs the same either way. So in a conversation of this size they save sending, not time or money.

### Run it

It needs Docker, and it calls a real model, so it costs money. The gateway stops at the limit you give, and the key never enters the containers.

```sh
set -a; . ./.env; set +a                               # a file with ANTHROPIC_API_KEY=...
python3 bench/quality.py --max-cost 5                 # Claude Haiku 5.5 and 5 runs per task, unless you say otherwise
python3 bench/quality.py --selftest                    # only check the tasks, free
python3 bench/quality.py --report bench/results/quality-claude-haiku-5-5.json
```

## Does telling the model about Blood's manual help?

In a project written in Blood, pib tells the model once to read [the language's manual](usage.md#its-own-documentation-and-source) before writing. On 2026-12-31 Claude Haiku 5.5 wrote ten small programs with and without that note, in 31 pairs of runs, and a hidden check judged each one:

| | Without the note | With it |
|---|---|---|
| Solved | 29 of 31 | 30 of 31 |
| Cost for each solved program | $0.0205 | $0.0133 |
| Median time | 78 s | 65 s |

So it is **cheaper, not better**: 35% less for each solved program (95% interval: 22% to 45%), and the difference in what it solves can be chance. The compiler was installed in both, and it brings a longer guide that the model nearly always found alone. The money ended before the 50 pairs we had planned. [The plan, the rule and what went wrong](https://github.com/gilbertsahumada/pib/blob/main/bench/manual/PLAN.md).
