# Compatibility with pi

pib follows pi 1.12.0. A test keeps this page honest: it goes through everything that pi has a name for (options, commands, tools, settings, keys, RPC commands, events, environment variables) and fails if pib lacks something that is not listed here.

## Ported

- The `read`, `bash`, `edit` and `write` tools, with the same results; the exception is under [Tools](#not-ported-yet).
- Sessions in pi's format, with branches and compaction. Either program opens the sessions of the other.
- `AGENTS.md` and `CLAUDE.md`, skills, prompt templates, and `@file`, images included.
- Text, JSON and RPC modes. The same RPC conversation gives the same answers, events and requests to the model, except for what is listed below.
- [40 model providers](providers.md), with their models, prices and thinking levels. For every model, the requests are the same as pi's except for a few [known differences](providers.md#how-well-tested-they-are).
- These settings: the default provider, model, thinking level and project trust, `compaction`, `retry`, `steeringMode` and `followUpMode`.

<!-- From tests/inventory.json: node tests/inventory.mjs NODE_MODULES --write -->

## Not ported yet

- **Tools**: `grep`, `find` and `ls`, and choosing tools with `--exclude-tools`, `--no-builtin-tools` or the `defaultTools` setting. `edit` does not find text that only matches after Unicode's NFKC normalization.
- **Message threads and cache warming**: pib sends Anthropic the whole conversation with every request, and pi only what is new. Neither the longer cache nor keeping a cache warm is there either.
- **Sessions**: `--session-id`, `--fork`, `/export`, `/import`, `/share`, `/copy` and `--export`, the RPC command `export_html`, the `sessionDir` setting, compaction settings for one model, and labels in the tree.
- **Choosing models**: `--models`, `/scoped-models` and the `enabledModels` setting, a thinking level per model, and token budgets for thinking.
- **Describing models**: A few fields of `models.json`: `oauth`, `inputLimits`, `samplingParams`, prices of generated images, and models that make images or classify.
- **Settings and resources**: `/settings`, `/reload`, `/hotkeys`, `--skill` and `--verbose`, and the settings for the shell, the network, images (pib does not resize them) and where skills and prompts are.
- **The editor**: Completing file names, pasting images, undo, history search, an external editor, and choosing the keys (`keybindings.json`).
- **MCP**: `/mcp`, `pib mcp` and `--no-mcp`.
- **Sign-in**: `/login`, `/logout`, `pib auth`, OAuth and subscriptions, and so the providers that have nothing else: GitHub Copilot and ChatGPT (`openai-codex`).
- **Themes and the screen**: Themes, the full-screen mode, and fine control of what the terminal can do.
- **Local models**: `/llama`, which manages a llama.cpp server. One that is already running works, through `models.json`.
- **Code mode**: Tools called from scripts that the model writes, with the structured results that they use, and searching for tools.
- **Environment**: The variables that tell a command that an agent runs it.

## Not planned

- **TypeScript extensions**: They need a JavaScript engine. `pib --engine pi` runs each session with pi itself, extensions included. The same goes for packages, custom providers, virtual models and the SDK.
- **Windows**: The `powershell` tool, and pib on Windows without WSL.
- **pi's own upkeep**: Its changelog, bug reports, update checks and usage statistics.

## Different on purpose

- **The system prompt is not a message**: pi stores its prompt and its tools as the first message of a session, and RPC clients see it. pib builds them for each request, and skips that message in sessions that pi wrote.
- **Always offline**: pib never contacts anything but the model provider, so `PI_OFFLINE` has nothing to turn off. `--offline` is accepted.
- **Proxies**: `HTTPS_PROXY` and the others are read by libcurl. As in curl, for plain HTTP the name has to be `http_proxy`.

<!-- End of the generated part -->
