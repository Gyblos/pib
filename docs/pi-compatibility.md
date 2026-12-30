# Compatibility with pi

## Ported

The following works as in pi: the `read`, `bash`, `edit` and `write` tools (same results in 29 cases compared with pi 1.12.0), JSONL v3 sessions with branches, compaction, retries, `AGENTS.md`/`CLAUDE.md`, skills, prompt templates, `@file` (images too), text, JSON and RPC modes, and the Anthropic messages and OpenAI chat completions APIs (compatible providers included).

## Not ported

- TypeScript extensions (except through `--engine pi`), MCP, themes and the `pi install/update/list/config/auth/mcp` commands.
- OAuth and subscriptions, `/login`, the `openai-responses` API.
- Flags: `--agent-dir`, `--exclude-tools`, `--no-builtin-tools`, `--extension`, `--no-extensions`, `--no-mcp`, `--export`, `--fork`, `--session-id`, `--models`, `--skill`, `--theme`, `--use-theme`, `--no-themes`, `--tui-mode`, `--verbose`.
- Strict tools in Anthropic's API, which keep the model from writing malformed tool calls ([why it matters](performance.md#what-pi-does-better)).
- Anthropic's message threads: pib sends the whole conversation with every request, and pi only what is new.
- The `sessionDir` setting, image resizing, fuzzy matching with Unicode normalization in `edit`, file autocompletion and image pasting in the editor, `/reload`, `/export`.
