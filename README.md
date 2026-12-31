# pib

**The coding agent for delusional engineers.**

Ask for something unreasonable and say `swarm it`: pib splits the work among as many agents as you want, all at once, in one small and fast program for the terminal.

pib is [pi](https://github.com/earendil-works/pi) rewritten in [Blood](https://github.com/anomalyco/blood), with one big addition: threads. The session you talk to can start other sessions, give each one a task, follow what they do and bring their reports together.

[Quick start](#quick-start) · [Threads](#threads) · [Documentation](#documentation) · [Contributing](CONTRIBUTING.md)

![pib with ten threads at work: how many are ready, the time and the cost, and a line for each with a strip that shows what it has been doing](docs/assets/threads.svg)

<sub>The real interface, driven by a scripted model.</sub>

> [!WARNING]
> **pib is a prototype.** It has passed a short trial with real Claude models, but long sessions and large projects are untested, and the other providers have only been checked against the requests that pi makes. On Linux it passes all the tests, and nobody has used it day to day yet. Blood itself is in pre-alpha. pib runs the commands the model asks for with your permissions, without a sandbox.

## Why pib

- **Swarms.** `swarm it 14` starts fourteen agents together, `zerg it` as many as your spending limit allows, and `megacook` has three of them solve the same thing and keeps the best ([how](docs/threads.md#starting-a-swarm)).
- **Grinding.** `grind it: make startup 2x faster, stop at $5` tries one change after another, measures each, and keeps only what wins ([how](docs/threads.md#grinding)).
- **Delusions.** `delusional: this app should feel instant everywhere` gets 30 wild ideas, builds the best 6, sends another agent to break each one, and shows what is left with numbers that pib measured ([how](docs/threads.md#delusional)).
- **Threads.** The model can also start sessions on its own, up to four at once, each with its own context and, if you want, its own git worktree. You can step into any of them and talk to it.
- **Several projects in one terminal.** Up to nine [main sessions](docs/usage.md#several-leaders) side by side. A line of tabs says who is working, who is done and who has a question for you, and [`/projects`](docs/usage.md#projects) keeps a list of your folders with their changes and chats.
- **Light.** One 3 MB binary. Eight sessions at once take 20 MB, against 940 MB for pi ([measurements](docs/performance.md)).
- **Your choice of model.** Claude, GPT, Gemini, and over a thousand more from [40 providers](docs/providers.md), or your own server.
- **Careful with your money.** `--max-cost 2` stops everything, threads included, once a run has spent about 2 dollars.
- **Careful with other people's code.** pib asks before it follows the instructions, settings or skills of a folder you have not opened before.
- **Plugins.** Ask for one, "make me a plugin that stops forced pushes", and allow it after seeing what it can reach ([how](docs/plugins.md)).
- **At home with pi.** Same session files, settings, skills, prompt templates and JSON modes. It can also run your installed pi in every thread.

If you want a mature agent with extensions that change the screen, MCP or a GitHub Copilot login, use [pi](https://github.com/earendil-works/pi). See [what pib does not have](docs/pi-compatibility.md#not-ported-yet).

## Quick start

You need one of these:

- **macOS** 15 or newer on Apple Silicon, with the Xcode Command Line Tools.
- **Linux** on x86_64 or arm64, with Clang 16 or newer and the libcurl headers: `sudo apt install clang libcurl4-openssl-dev` on Ubuntu 24.04.

1. Install Blood, if you don't have it. It downloads the version that pib needs by itself.

   ```sh
   curl -fsSL https://blood-lang.org/install.sh | sh
   export PATH="$HOME/.blood/bin:$PATH"
   ```

2. Build pib. It takes a few seconds.

   ```sh
   git clone https://github.com/Gyblos/pi-blood.git
   cd pi-blood
   blood build pib.main -o bin/pib
   ```

3. Set a key and start it in one of your projects.

   ```sh
   export PATH="$PWD/bin:$PATH"
   export ANTHROPIC_API_KEY=...      # or OPENAI_API_KEY, GEMINI_API_KEY...
   cd ~/my-project
   pib --max-cost 2
   ```

   Or start pib without a key and type `/login`: it signs in with your ChatGPT plan or OpenRouter, or saves a key ([how](docs/providers.md#connecting-an-account)). The two sign-ins are new and nobody has tried them with a real account yet.

No key at hand? You can [try it with the mock model](CONTRIBUTING.md#try-it-without-a-key).

## Everyday use

```sh
pib                                       # interactive
pib -c                                    # continue the latest session of this folder
pib -p "summarize this repository"        # answer and exit
pib -p --threads "review the tests and the docs in parallel"
pib --model sonnet:high                   # model and thinking level
pib --help                                # everything else
```

In the interface, `/help` lists the commands and Esc interrupts.

## Threads

Just ask: "use threads to check the tests, the docs and the error handling". The model decides how to split the work, and you can watch. To start a whole swarm at once, say `swarm it`, or `swarm it 14` for exactly fourteen agents ([more words](docs/threads.md#starting-a-swarm)).

![A message that ends in "swarm it 6", the line under it with 6 agents and about what they cost, and then the six agents at work: how many are ready, and first the one that asks something](docs/assets/swarm.svg)

<sub>Before and after Enter: how many agents start and about what they cost, then the six in one block, with whoever asks something first. More in [Swarms](docs/usage.md#swarms).</sub>

| Command | What it does |
|---|---|
| `/threads`, or Tab | See all the threads on one [board](docs/usage.md#the-board-of-threads) |
| `/go <name>` | Watch a thread and talk to it (`/main` to return) |
| `/stop <name>` | Stop a thread |

![The board of threads: a tree with the model, activity, context, time and cost of each session, and the chosen one in detail below](docs/assets/board.svg)

<sub>The board: what every thread has been doing, and the chosen one in detail. More in [The board of threads](docs/usage.md#the-board-of-threads).</sub>

Each session is a separate process, so a thread that crashes does not take the others with it. More in [Threads](docs/threads.md).

### Several projects

`/leader ~/api` starts another main session next to yours, in that folder, and `/leaders` shows them all.

![Four main sessions as cards: two at work, one with a question and one done, each with its task, threads, cost and folder](docs/assets/leaders.svg)

<sub>Four main sessions in one terminal: two work, one asks you something and one is done. More in [Several leaders](docs/usage.md#several-leaders).</sub>

## Documentation

- [Using pib](docs/usage.md): commands, keys, configuration, project trust and spending limits
- [Threads](docs/threads.md): how they work and what the model can do with them
- [Compatibility with pi](docs/pi-compatibility.md): what is ported and what is not
- [Architecture](docs/architecture.md): how it is built, and where it is going
- [Is pib better than pi?](docs/performance.md): what is measured, what is not, and how to repeat it

## Contributing

Help is welcome, and there is plenty to do: using pib on Linux, testing other providers, or porting a missing piece of pi. You don't need to know Blood or have an API key to start. [CONTRIBUTING.md](CONTRIBUTING.md) explains the setup, the code and where to begin.

Found a bug? [Open an issue](https://github.com/Gyblos/pi-blood/issues/new/choose) with the command you ran and what happened. Security problems go [another way](SECURITY.md).

## License

[MIT](LICENSE). pib derives from pi, also under the MIT license: see [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md). pib is an independent project, not affiliated with pi or Blood.
