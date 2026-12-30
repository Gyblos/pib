# Is pib better than pi?

It depends on what you mean, so here is each part with its evidence.

| Question | Answer today |
|---|---|
| Does the program use less time and memory? | **Yes.** Measured below: it starts about 11 times faster and takes about 14 times less memory. |
| Will you notice with a real model? | **At the start and in memory, yes. In the total time of a task, little**: most of it goes into waiting for the model. |
| Does it solve tasks as well? | **Not measured yet.** The [benchmark for it](#does-it-solve-tasks-as-well) is ready, but has not been run with a real model. |
| Does it do things pi doesn't? | Yes, [threads](threads.md). |
| Does pi do things pib doesn't? | Yes, [quite a few](pi-compatibility.md#not-ported), and it is a mature program. |

So nobody can say that pib is better in general. It is lighter, and that is proven.

## The weight of the program

`bench/bench.py` runs both programs against a local mock model that answers at once, so this is the cost of the program alone. Medians of 20 rounds (7 with eight processes or threads, 3 for the idle interface) over `https`, on an M1 Max. In each round pi and pib run one after the other in random order, because the machine was busy with other work: absolute times would be lower on a quiet one, for both. The last column is how many times more pi uses, with its 95% interval.

| Scenario | | pi 1.12.0 | pib | pi / pib |
|---|---|---|---|---|
| One question and its answer | time | 545 ms | 50 ms | 11x (10 to 16) |
| | memory | 143 MB | 10 MB | 14x (14 to 14) |
| | CPU | 385 ms | 12 ms | 33x (32 to 34) |
| Answer in 20,000 pieces | time | 895 ms | 114 ms | 7.8x (5.2 to 10) |
| 30 file reads | time per call | 23 ms | 14 ms | 1.6x (1.4 to 1.8) |
| | memory | 290 MB | 36 MB | 8.1x (7.9 to 8.4) |
| 30 shell commands | time per call | 15 ms | 8 ms | 1.8x (1.6 to 2.2) |
| Resume a session of 803 messages | time | 774 ms | 91 ms | 8.5x (7.0 to 9.6) |
| Interface left alone | memory | 141 MB | 15 MB | 9.7x (9.6 to 9.9) |
| Eight processes at once | time | 3.0 s | 1.3 s | 2.3x (2.0 to 2.5) |
| | memory | 1296 MB | 80 MB | 16x (16 to 16) |
| A session with eight threads | time | — | 1.4 s | |
| | memory | — | 99 MB | |

The binary is 1.5 MB; pi is 165 MB of `node_modules` plus 122 MB of Node. With `--engine pi`, eight threads take 4.4 s and 1.5 GB (a single, earlier measurement).

### Where the difference comes from

- **Starting.** Node alone takes 55 ms to start and `pi --version` 357 ms, so most of the wait is loading pi's own code. pib is a compiled program with nothing to load: `pib --version` takes 14 ms.
- **Memory.** An empty Node process already takes 46 MB, more than three times a whole pib.
- **During the work.** pib spends less CPU on each piece of an answer and on each tool call. In time, this is the smallest gain: 7 to 9 ms per call.

### What it means for you

Each start saves about half a second and each tool call a few milliseconds. A model takes seconds to answer, so in a single task the difference is hard to see. It adds up when you start many sessions, in scripts, in threads, or on a machine short of memory.

TLS comes from libcurl, because Blood's own is unaudited. pib keeps the connection open between requests, so only the first one pays for the handshake.

### Repeat it

```sh
python3 bench/bench.py --agent pi=/path/to/pi --agent pib=./bin/pib --tls      # without --tls for http
```

It takes about four minutes. The results with every sample, over `https` and `http`, are in `bench/results/`.

## Does it solve tasks as well?

Both use the same model, so we expect them to solve about the same. But the system prompt, the tools and what each program sends to the model are different, and that can change the result. It has to be measured.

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

### Already found with it

Models sometimes write tool arguments that are not quite valid JSON. pi repairs them; pib used to send them back as an error, which cost another request. Now it repairs them too.

### Two differences we already know

- pi uses Anthropic's message threads: after the first request it sends only what is new. pib sends the whole conversation every time. The price is the same, but in long sessions pi may get its answers sooner.
- pi lets a model write up to 128,000 tokens in one answer, and pib 64,000.

### Run it

It needs Docker, and it calls a real model, so it costs money. The gateway stops at the limit you give, and the key never enters the containers.

```sh
set -a; . ./.env; set +a                               # a file with ANTHROPIC_API_KEY=...
python3 bench/quality.py --max-cost 5                 # Claude Haiku 5.5 and 5 runs per task, unless you say otherwise
python3 bench/quality.py --selftest                    # only check the tasks, free
```
