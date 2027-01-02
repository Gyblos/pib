---
title: pib
---
<img class="mark" src="assets/logo.svg" alt="" width="72" height="72">

# The coding agent for delusional engineers

Write one line and start as many agents as you want. pib is one small program for the terminal: [pi](https://github.com/earendil-works/pi), rewritten in [Blood](https://github.com/anomalyco/blood), with swarms.

```sh
curl -fsSL https://raw.githubusercontent.com/gilbertsahumada/pib/main/install.sh | sh
cd ~/my-project
pib --max-cost 5
```

It runs on macOS 15 or newer and on Linux, and inside WSL on Windows. The first time, type `/login` to [connect a model](providers.md#connecting-an-account).

![Someone types "Make this shop feel instant, swarm it 12" and presses Enter: twelve agents start at once, each on its own line](assets/swarm.gif)

The real interface, driven by a scripted model.
{: .caption}

## What to say

| You say | pib does |
|---|---|
| `make this shop feel instant, swarm it 12` | Twelve agents at once, each with its part |
| `zerg it` | As many agents as your limit allows |
| `megacook the search page` | Three agents solve the same thing, and the best one stays |
| `grind it: make startup 2x faster, stop at $5` | One change after another, each measured; only what wins stays |
| `delusional: this app should feel instant everywhere` | 30 wild ideas, the best 6 built, and other agents try to break them |

Before you press Enter, pib says how many agents start and about what they cost. [How each one works](threads.md#starting-a-swarm).

## Where to go next

- [Using pib](usage.md): commands, keys, projects, the view with columns, settings.
- [Threads and swarms](threads.md): how agents share the work, ask you things and report back.
- [Models and accounts](providers.md): 40 providers, a ChatGPT plan, or a model on your own computer.
- [MCP servers](mcp.md): tools for Notion, a browser and the like, that the model looks up when it needs them.
- [Plugins](plugins.md): ask pib for one, and allow it after seeing what it can reach.
- [Driving pib from another program](rpc.md): threads, questions and limits over JSON, for an app or a script.
- [What's new](changelog.md): what changed in each version.
- [Compared with pi](performance.md): what was measured, and what the numbers don't say.

## Before you trust it

pib is an alpha: things will change and break. It runs the commands that the model asks for with your permissions, without a sandbox. Use it in a folder that is in git, and set a [spending limit](usage.md#spending-limit). If something fails, [open an issue](https://github.com/gilbertsahumada/pib/issues).
