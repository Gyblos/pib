# Compatibility with pi

pib follows pi 1.12.0. A test keeps this page honest: it goes through everything that pi has a name for (options, commands, tools, settings, keys, RPC commands, events, environment variables) and fails if pib lacks something that is not listed here.

## Ported

- The `read`, `bash`, `edit` and `write` tools, with the same results; the exception is under [Tools](#not-ported-yet).
- Sessions in pi's format, with branches and compaction. Either program opens the sessions of the other.
- `AGENTS.md` and `CLAUDE.md`, skills, prompt templates, and `@file`, images included.
- The interface: the lists of models, sessions and settings, the session tree, suggestions while you type, and pi's keys with `keybindings.json`. The input box, the tree and the searches behave like pi's for thousands of random keys, sessions and words.
- Text, JSON and RPC modes. The same RPC conversation gives the same answers, events and requests to the model, except for what is listed below.
- [40 model providers](providers.md), with their models, prices and thinking levels. For every model, the requests are the same as pi's except for a few [known differences](providers.md#how-well-tested-they-are).
- pi's settings, except the ones that belong to what is listed below.

<!-- From tests/inventory.json: node tests/inventory.mjs NODE_MODULES --write -->

## Not ported yet

- **Tools**: `edit` does not find text that only matches after Unicode's NFKC normalization.
- **Warm caches**: Keeping the provider's cache warm while pib waits, and other cache times that `models.json` may give.
- **Sessions**: Sharing a session through Radius, and searching sessions with regular expressions (`re:`).
- **Describing models**: A few fields of `models.json`: `oauth`, `inputLimits`, `samplingParams`, prices of generated images, and models that make images or classify.
- **Images**: Making large images smaller before sending them, other than those you drop or paste in the terminal.
- **MCP**: Servers at an address and signing in to them, resources, and choosing how each tool reaches the model (`exposure`). Those that run on your computer [work](mcp.md).
- **Sign-in**: The plans of GitHub Copilot, Claude, xAI and Meta, the sign-in of Kimi Code, whose keys do work, and Radius's ([why](providers.md#sign-ins-that-pib-does-not-have)). pib signs in with ChatGPT in the way OpenAI documents for other apps, not as pi's `openai-codex`, and so without its WebSocket. `pib auth` has no `check`, `print-api-key` or `print-bearer-token`.
- **Themes and the screen**: Theme files (pib has its own colors: dark, light, black and blood), the full-screen mode, and fine control of what the terminal can do.
- **Local models**: `/llama`, which manages a llama.cpp server. One that is already running works, through `models.json`.
- **Code mode**: Tools called from scripts that the model writes, with the structured results that they use, and searching for tools.

## Not planned

- **TypeScript extensions**: They need a JavaScript engine. pib has [plugins of its own](plugins.md), which add tools and commands, hear of what happens, and have a say in it, but can't draw on the screen. `pib --engine pi` runs each session with pi itself, extensions included. The same goes for packages, custom providers, virtual models and the SDK.
- **Windows**: The `powershell` tool, and pib on Windows without WSL.
- **pi's own upkeep**: Its changelog, bug reports, update checks and usage statistics.

## Different on purpose

- **The system prompt is not a message**: pi stores its prompt and its tools as the first message of a session, and RPC clients see it. pib builds them for each request, and skips that message in sessions that pi wrote.
- **Proxies**: `HTTPS_PROXY` and the others are read by libcurl. As in curl, for plain HTTP the name has to be `http_proxy`.
- **Private sessions**: pib makes session files and the record of threads readable by you alone (mode 600, in folders of mode 700), since they hold what the tools gave. One that others could read is closed to them when pib next writes to it. Folders that were already there keep their mode.
- **A session is for one at a time**: pib does not open a session that another pib has open, and offers a copy instead. pi opens it, and what one of the two says is then left out of the conversation.
- **Exported pages**: The page that `--export` writes has no scripts and loads nothing. It shows the current branch, and not the whole tree as pi's does.
- **The interface**: It prints into the terminal's own scrollback, so what is already there stays as it was: showing tool output in full (Ctrl+O) prints the last one again. `/share` asks before it uploads, and `/import` does not ask. A session of another folder opens as a copy in this one. The times of labels are in UTC.
- **Programs that search**: pi downloads the latest ripgrep and fd. pib downloads fixed releases, and installs one only if its SHA-256 is the one it expects.

<!-- End of the generated part -->
