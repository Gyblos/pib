# Compatibility with pi

## Ported

The following works as in pi: the `read`, `bash`, `edit` and `write` tools (same results in 29 cases compared with pi 1.12.0), JSONL v3 sessions with branches, compaction, retries, `AGENTS.md`/`CLAUDE.md`, skills, prompt templates, `@file` (images too), text, JSON and RPC modes, and [40 model providers](providers.md), with their models, prices and thinking levels. For every model, the requests are the same as pi's except for a few [known differences](providers.md#how-well-tested-they-are).

## Not ported

- **Extensions and add-ons**: TypeScript extensions (except through `--engine pi`), MCP, themes, code mode, tool search, and the `pi install/update/list/config/auth/mcp` commands.
- **Sign-in**: `/login`, `/logout`, OAuth and subscriptions, and so the providers that have nothing else: GitHub Copilot and ChatGPT (`openai-codex`).
- **Tools**: `grep`, `find`, `ls` and `powershell`.
- **Commands**: `/settings`, `/scoped-models`, `/export`, `/import`, `/share`, `/bug`, `/copy`, `/changelog`, `/hotkeys`, `/reload`.
- **Flags**: `--agent-dir`, `--exclude-tools`, `--no-builtin-tools`, `--extension`, `--no-extensions`, `--no-mcp`, `--export`, `--fork`, `--session-id`, `--models`, `--skill`, `--theme`, `--use-theme`, `--no-themes`, `--tui-mode`, `--verbose`.
- **Settings**: pib reads the default provider, model, thinking level and project trust, `compaction` and `retry`. It ignores the rest, about 55, `sessionDir` and `keybindings.json` among them.
- **Anthropic's message threads and cache warming**: pib sends the whole conversation with every request, and pi only what is new.
- **RPC**: `export_html`.
- **Small things**: image resizing, fuzzy matching with Unicode normalization in `edit`, and completing file names and pasting images in the editor.
