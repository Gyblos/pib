# MCP servers

An [MCP](https://modelcontextprotocol.io) server gives the model tools for something else: Notion, a browser, a database. Any that runs as a program on your computer works with pib. Those at an address are [not there yet](#what-is-missing).

## Adding one

```sh
pib mcp add notion --env 'NOTION_TOKEN=${NOTION_TOKEN}' -- npx -y @notionhq/notion-mcp-server
```

Or write `/mcp` and press Ctrl+N. pib shows what it runs and asks you once. If you say yes, it starts the server, says which tools it has, and the sessions that are open have them from their next message on.

| | |
|---|---|
| `/mcp` | The servers you have and what each one is doing. Enter looks inside, where you can also turn it off or start it again |
| `pib mcp` | The same from a terminal |
| `pib mcp check [name]` | Starts it and says which tools it has, or why it does not work |
| `pib mcp allow <name>` | For one that is written down and has not been allowed |
| `pib mcp off <name>`, `pib mcp on <name>` | Leaves it out for a while |
| `pib mcp remove <name>` | Takes it off |
| `pib --no-mcp` | None of them this time |

## Before you say yes

**A server can do anything that you can on this computer**, and the model decides when to use its tools. Only add those you trust. What pib does:

- **Nothing runs until you allow it.** That also goes for what you copy from elsewhere and for what comes with a project. With another command, folder or variable it is another server, and pib asks again. An entry such as `npx -y something` runs whatever its author publishes next: write the version (`something@1.2.3`) if that matters to you.
- **It does not get the keys of your model providers**, only the variables that its entry names. The question shows them, and says so when one is a key of a provider.
- **Yours start in your home folder**, not in the one that pib is in, where a file could take the place of what you allowed. With `cwd` they start where it says, which `pib mcp add` writes down when the command names a file of the folder you are in. Those of a project start in its folder.
- **What its tools return is data.** pib tells the model so, which helps and is no guarantee: a page that it reads may still try to give it orders.

It runs on your computer also when a plugin runs pib's own tools somewhere else.

A [plugin](plugins.md) can look at each call before it runs, and stop it or ask you: its tool is `mcp_call`, with `server`, `tool` and `arguments`.

## What it costs

The tools of one server can take more than all the rest of a request: those of Notion are about 19,000 tokens, and pib's own tools and instructions about 2,000. So the model doesn't get them. It gets one line for each server, about 200 tokens in all, and two tools: `mcp_tools` looks up the ones it needs, and `mcp_call` uses them.

That line is what the model has to know that a server is of use. If you write what it is for (`--about "our tasks and notes"`), it says that; otherwise, what the server says of itself. It also has the names of the first tools.

**All your threads share one process of each server.** It starts when the first one needs it, and ends with pib. So what a server keeps, such as the open page of a browser, is the same for all of them. Esc stops only the call at work, if the server knows how to do that.

Without servers, pib sends and weighs the same as before.

## The file

`~/.pib/agent/mcp.json` is in the format of pi, Claude and others, so you can copy their entries into it:

```json
{
  "mcpServers": {
    "notion": {
      "command": "npx",
      "args": ["-y", "@notionhq/notion-mcp-server"],
      "env": { "NOTION_TOKEN": "${NOTION_TOKEN}" },
      "description": "Our tasks and notes",
      "timeout": 120
    }
  }
}
```

- `command` is one program, and `args` what comes after it. They are not a line for a shell.
- `${NAME}` is the value of one of your variables, and `${NAME:-other}` has something for when there is none. It works in `command`, `args`, `env` and `cwd`.
- `timeout` is how many seconds a call may take, 60 if you don't say. A server that says how it is doing has more.
- `enabled: false` leaves it out.

A project can have its own in `.pib/mcp.json` or `.pi/mcp.json` (`pib mcp add -l` writes the first). They count once you [trust](usage.md#project-trust) the folder, and you allow each one. One with the name of yours takes its place there. An entry with only `"enabled"` turns one of yours on or off in that project.

What you allowed is in `mcp-allowed.json`.

## What is missing

- **Servers at an address** (`url`), and signing in to them. pib lists them in `/mcp` and does not use them.
- **Resources and prompts** of a server, and what it asks of you or of the model in the middle of a call. Only its tools.
- **Values that run a command** (`"!command"`) in `env`.
- pi's `exposure`: all tools are looked up, whatever a server says.

With `--engine pi`, the servers are pi's: `pi mcp list`.
