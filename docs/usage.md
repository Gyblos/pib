# Using pib

[Installing](#installing) · [Commands](#commands-in-the-interface) · [The view with columns](#the-view-with-columns) · [Several leaders](#several-leaders) · [Projects](#projects) · [The board](#the-board-of-threads) · [Colors and fonts](#colors-and-fonts) · [Without the interface](#without-the-interface) · [Keys and configuration](#keys-and-configuration) · [Sessions](#sessions) · [Settings](#settings) · [Tools](#tools) · [Project trust](#project-trust) · [Spending limit](#spending-limit) · [Its own documentation and source](#its-own-documentation-and-source) · [Good to know](#good-to-know)

```sh
pib                                       # interactive
pib -c                                    # continue the latest session of this folder
pib -p "summarize this repository"        # answer and exit
pib --model sonnet:high                   # model and thinking level
pib --help                                # everything else
```

In the interface, `/help` lists the commands and Esc interrupts.

## Installing

```sh
curl -fsSL https://raw.githubusercontent.com/gilbertsahumada/pib/main/install.sh | sh
```

[`install.sh`](../install.sh) downloads the latest release for your computer, checks its SHA-256 and puts one program in `~/.local/bin`. It uses no `sudo` and does not touch the files of your shell: if that folder is not in your `PATH`, it says which line to add.

| To | Do |
|---|---|
| Update | Run the same line again. pib never looks for new versions by itself |
| Install a version | `curl -fsSL https://raw.githubusercontent.com/gilbertsahumada/pib/main/install.sh \| sh -s -- --version 0.1.0-alpha` |
| Choose the folder | `curl -fsSL https://raw.githubusercontent.com/gilbertsahumada/pib/main/install.sh \| PIB_INSTALL_DIR=~/bin sh` |
| Uninstall | `rm ~/.local/bin/pib`, and `rm -r ~/.pib` to also delete your sessions, settings and keys |

| System | Needs |
|---|---|
| macOS, Apple silicon or Intel | macOS 15 or newer |
| Linux, x86-64 or arm64 | glibc 2.34 or newer (Ubuntu 22.04, Debian 12, Fedora, RHEL 9...) and libcurl. Not Alpine, which has another C library |
| Windows | WSL, with one of those Linux systems |

You can also download the archive from [Releases](https://github.com/gilbertsahumada/pib/releases). With GitHub's `gh`, `gh attestation verify pib-linux-x86_64.tar.gz --repo gilbertsahumada/pib` checks that it was built from this repository. On macOS, a program downloaded with a browser is blocked because it is not signed by Apple: use the line above.

## Commands in the interface

| Command | What it does |
|---|---|
| `/threads`, `/go <id\|name>`, `/main`, `/stop <id\|name>` | Open the [board](#the-board-of-threads), talk to a thread, come back, stop one |
| `/diff <id\|name>`, `/apply <id\|name>`, `/discard <id\|name>` | See what a thread changed in its worktree, put it in your folder without a commit, or remove its worktree. [Details](threads.md#its-work) |
| `/columns` | The chat and its threads [side by side](#the-view-with-columns), or back |
| `/btw <question>` | A [side question](#side-questions): answered now, without tools, and it doesn't stay in the conversation |
| `/login`, `/logout` | [Connect a provider](providers.md#connecting-an-account): ChatGPT, OpenRouter, a plan or a key; or disconnect it |
| `/model`, `/thinking` | Choose the model and how much it thinks. Ctrl+S in the list makes it the usual one |
| `/scoped-models` | Choose the models that Ctrl+P goes through |
| `/new`, `/resume`, `/clone`, `/name` | Start a session, go on with another one, copy it, name it |
| `/tree` | The whole session with its branches. Go on from any point, with a summary of what you leave if you want |
| `/fork` | A new session from before one of your messages |
| `/clean` | [What sessions have left on the disk](threads.md#what-is-left-on-the-disk): the folders of their threads, how big they are, and deleting them |
| `/export [path]`, `/import <path.jsonl>` | Save the session as a web page or as `.jsonl`; go on with a file from elsewhere |
| `/copy`, `/share` | Copy the last reply; upload the session as a secret gist. It asks first and needs [GitHub's `gh`](https://cli.github.com/) |
| `/compact`, `/session` | Summarize the older part now; tokens, cost and what fills the context |
| `/settings`, `/reload` | Change the usual settings; read settings, keys, skills and prompts again |
| `/leaders`, `/leader`, `/close` | See, start and close [main sessions beside this one](#several-leaders) |
| `/projects`, `/project` | Your [projects](#projects): what each one does, and a form to make one |
| `/plugins` | The [plugins](plugins.md) you have, allow one or remove it |
| `/mcp` | The [MCP servers](mcp.md) you have: what each one does, adding one, signing in to it, turning it off |
| `/references` | Folders and files from outside that you want [at hand](#references) in this project |
| `/max-cost`, `/trust` | Show or change the [spending limit](#spending-limit) and the [trust](#project-trust) in this folder |
| `/hotkeys`, `/help` | |
| `/exit`, `/quit` | Leave pib |
| `!command`, `!!command` | Shell (`!!` stays out of the conversation) |

Commands, their arguments and files after `@` are offered while you type: the arrows choose and Tab completes. In every list, typing searches.

### Files with `@`

`@` lists the folder you are in. ↑ and ↓ choose, → opens a folder, ← goes back to the one above, and Enter puts the path in your message, of a file or of a whole folder. In a wide terminal the chosen file is shown beside the list, [images too](#seeing-images), except those that may have keys, like `.env`. An [icon](#icons) says what each one is: a folder, text, code, an image, sound or video, a configuration, an archive, or something that may have keys.

Type to search the whole project by name, files and folders alike: `@button`, or just some of its letters, `@paybt`. What git ignores stays out. `@~/`, `@../` and `@/` leave the project. The [references](#references) you have saved come first.

### Dropping files

Drop files or folders on the terminal, as many as you want, or paste them with Ctrl+V. The box shows a short name, such as `▣ mockup.png`, and the model gets the path. Backspace takes the whole name out.

Images go with the message, so the model sees them at once, also the preview of a screenshot that macOS deletes right after. One that is too big for providers, or in a format they don't take such as HEIC, goes smaller: macOS does that by itself, and Linux with ImageMagick. Under the box you see what happens to each one.

After `!`, or where a command takes a path, such as `/import`, you get the path as it is.

### References

A reference is a folder or a file from outside that you want at hand in a project: a design system, another repository, the documents of an API. It has a name and, if you like, when to use it.

Drop a folder from outside and pib asks whether to keep it. Enter saves it, and Esc uses it only in this message: pib does not ask about that folder again in this project. For a file, or to write the path yourself, use `/references`, which lists those of the project. There Enter changes one, Ctrl+N adds one, and Ctrl+D takes it off and deletes no file. One that was moved or deleted says "not there any more".

In `@` they come first, and typing their name finds them. → opens a folder, and Enter puts the path in your message.

The model and its threads get a short list, with each name, path and use, and read one when it fits the task. Nothing of what is in them is sent until then. One that you save during a chat is told with your next message, and threads that are already at work don't hear of it. `--no-context-files` leaves the list out.

They belong to the repository, and its worktrees have them too. They are kept in `references.json` in the configuration directory, on your computer and not in the repository, because the paths are yours.

### Seeing images

The image you drop is shown small under the box until you send the message. With more than one, it is the one before the cursor. `@` shows the one you are on beside the list.

| Terminal | How it looks |
|---|---|
| Ghostty, Kitty | The image itself, sharp |
| Others, and inside tmux, screen or Zellij | The same image in blocks of color, enough to tell one from another |
| With fewer than 256 colors, or `NO_COLOR` | Only its name |

The small copy is made by macOS itself, and on Linux by ImageMagick. Without that, Ghostty and Kitty still show PNG files. "Show images in the terminal" in `/settings` turns them off.

### Keys

The keys are pi's; `/hotkeys` lists them all.

| Key | What it does |
|---|---|
| Enter, Alt+Enter | Send. While the agent works: after the current tool calls, or when it stops |
| Shift+Enter, Ctrl+J, `\` and Enter | Add a line |
| Tab, in an empty box | The [board of threads](#the-board-of-threads), once there are some |
| Left, in an empty box | The screen of [leaders](#several-leaders) |
| Ctrl+N | The [view with columns](#the-view-with-columns), or back |
| Alt+1 to Alt+9 | Go to that leader |
| Esc | Stop. What was waiting to be sent comes back to the box. Twice in an empty box: `/tree` |
| Alt+Up | Take back what is waiting |
| Ctrl+C twice, Ctrl+D, Ctrl+Z | Quit, quit when the box is empty, go to the shell until `fg` |
| Ctrl+L, Ctrl+P, Shift+Tab | Choose the model, next model, next thinking level |
| Ctrl+O, Ctrl+T | Show what tools give in full; hide what it thinks |
| Ctrl+G, Ctrl+V, Ctrl+X | Write in your own editor; paste files, an image or text; copy the last reply |

`keybindings.json` in the configuration directory changes them, in pi's format:

```json
{ "app.session.tree": "ctrl+y", "tui.input.newLine": ["shift+enter", "ctrl+j"], "app.suspend": [] }
```

### Swarms

`swarm it`, `zerg it` and `megacook` in a message start several agents at once: see [Starting a swarm](threads.md#starting-a-swarm).

### Grinding

`grind it` in a message improves one number, try by try, and pib measures each one: see [Grinding](threads.md#grinding). Meanwhile you see it under the chat:

```
  100 ms → 37 ms  2.7x   4 tries, 2 kept   $0.84 of $5   to 10 ms
  100 ms  ●─
              ·
            ●───✗─
   37 ms          ●─✗─
```

`●` is the start and each try that was kept, `·` one that was measured and not kept, and `✗` one that failed before that. Esc or `/stop grind` ends it, and what was kept stays on its branch.

### Delusional

`delusional:` at the start of a message brings many wild ideas for a whole app, builds a few and tries to break them: see [Delusional](threads.md#delusional). Meanwhile you see how far it is:

```
Building prototypes  ███████░░░░░░░░  3 of 6                             4m10s · $1.21
├─● Search in the keystroke    ⣤⣀⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿  Run npm test                4m10s
├─✓ Answer from the pack file  ⣤⣿⣿⣿⣿⠶··········  +27 -8 · tests pass         1m36s
...
  30 ideas › 6 picked › prototypes › doubters › grind it   $1.84 of $12
```

The rows are the agents of the stage it is at, like those of [the threads at work](#the-threads-at-work). The last line is the whole way. While pib measures or runs the proofs it also says how many it has done, such as `prototypes 2/6`.

Esc or `/stop delusional` ends it with what was found so far. At the [spending limit](#spending-limit) it pauses, and Enter goes on from there.

### The box

The bar at its left has the color of the session that gets what you type. Under your text are the model, how much it thinks, the context in use, the cost and the folder, and, with threads or several leaders, who you are writing to: `to main`, or `to main › search` inside a thread. The line below fills as the context does: it turns gold at 70% and orange at 90%.

A message that you send while it works stays above the box until it is read, with a line that says who reads it, when, and that Alt+Up takes it back. Your messages of today have their time at the right.

### The threads at work

Threads that work at the same time are one block above the box, from when the first one starts until all have finished:

```
swarm it  █████░░░░░░░░░░  2 of 6   ? 1 asks   ▲ 1          2m10s · $0.21 of about $0.60
├─? cart      ⣀⣤⣿⣿············  Round the total up or down?                    waits 20s
├─▲ invoices  ⣀⣤⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿⣿  quiet for 2m · Run sh check.sh                    2m10s
├─● search    ⣀⣤⣿⣿⣶⣶⣿⣿⣶⣿⣿⣿⣿⣿⣿⣿  Run npm test                                       2m10s
╰─✓ login     ⣀⣶⣶⣿⣿⣿··········  +27 -8 · tests pass                                  44s
```

| Mark | What it says |
|---|---|
| `?` | It ended with a question. It "asks" while whoever started it, or the main session, is still at work, and "needs you" once both have stopped. Or a [plugin](plugins.md) asks you about a call of it, and it goes on with your answer. A line above the box repeats a question that has gone up out of the screen |
| `▲` | It has given no news for 2 minutes (`PIB_QUIET_MS` changes it), or two threads changed the same file |
| `✗` | It failed |
| `●` `◌` | It works; it waits for its own threads, or for its turn |
| `■` | The [spending limit](#spending-limit) paused it, and it goes on when you do. Or it was stopped |
| `✓` | It is ready: the lines it added and removed, and how its tests went |

Those that need something go first. It shows seven, or up to sixteen in a taller window; the rest is a count, and Tab opens [the board](#the-board-of-threads). "tests pass" and "tests fail" come from the exit code of the last command that clearly ran tests, such as `npm test` or `pytest`. If its exit code doesn't tell (`npm test | tail`), or the thread changed a file afterwards, nothing is said. Lines are counted as in `git diff`, whichever tool changed them: pib looks at the git repository before and after each command of a thread, and writes nothing in it. Not counted: what git ignores, what a command changes elsewhere or after it has ended, and any command in a folder without git or where looking takes over half a second. When commands of several threads run at the same time and see the same change, it counts for all of them together and for none of them alone.

The cost comes with the one expected at the start, as in `$0.21 of about $0.60`, or `$0.75, $0.60 expected` once it is over it. The [spending limit](#spending-limit) does not end the block: it says how many are paused, and after Enter it goes on with the same count. When all have finished, two lines stay in the chat, and one more for each that failed or asks:

```
? swarm it  5 of 6   +76 -18 in 6 files · tests pass                       3m02s · $0.58
├─coupons  login  search  emails  invoices  cart   Tab opens their reports
╰─? cart  Round the total up or down?
```

A thread that works alone leaves one line, with the start of its report.

### The view with columns

Ctrl+N, or `/columns`, shows the main chat in the middle, its threads at the right and your [projects](#projects) at the left, on a screen of its own. The same key goes back to the usual screen, which is as you left it plus what was said meanwhile. With one project, or none, there are two columns:

```
 Web  ● free, you can keep asking                   $0.21 │ Threads             ? 1  ● 1  ✓ 1
                                                          │
 ❯ did we overwrite anything from before?           02:29 │ NEEDS YOU
 ╰─? messaging  asks something                            │ ? messaging              waits 1s
                                                          │ │ Merge PR 2023?
 I gave it to messaging, which has that part open.        │ ╰─y yes · n no · Enter talk to it
                                                          │
 ❯ can you make the front page load faster?         02:29 │ WORKING
 ├─● hero  new thread · Run sleep 9                    3s │ ● hero     ⣶⣶⣶⣿⣿⣿⣿⣿⣿⣿⣿⣿       3s
 ╰─✓ spanish  answered in 2.4s                            │ │ Run sleep 9
                                                          │ ╰─+31 -12 · 1 file · $0.02
 hero measures and changes the page, and spanish          │
 translates it.                                           │ READY TO READ
                                                          │ ✓ spanish  The 14 texts are…   0s
 ▌ Ask Web for anything…                                  │ ╰─+14 -3 · 1 file · $0.03
 ▌ to Web, it chooses the thread    demo/strong  medium   │
```

**You can keep asking.** Here the main session is told to stay free: it answers questions that take a look or two, and gives changes and long searches to a thread that has that part open or to a new one. It decides, and a question can go to several threads or to none. The lines under each question say where it went and how it is going, and the answer of a thread comes to the chat by itself.

| Key | What it does |
|---|---|
| Enter | Send. The line under the box says to whom |
| Tab | Change to whom: the main session, a new thread, or one of those there are. A new one knows what was said in the main chat |
| Ctrl+R | Give a question to someone else. Whoever had it leaves it, and a thread that was only for it stops |
| → in an empty box | Go to the threads: ↑ ↓ choose, Enter opens its chat, `y` and `n` answer a question, `s` stops it, `x` leaves it for later, `w` hides the column or brings it back, Esc comes back |
| Esc, in the chat of a thread | Back to the main one |
| ← in an empty box | Go to the [projects](#the-projects-at-the-left) |
| ↑ ↓ in an empty box, the wheel, PgUp, PgDn | Go through the chat. End goes to its end |
| Ctrl+↑, Ctrl+↓ | What you wrote before |
| Ctrl+X | Copy the last reply |

**Talking to a thread.** What you write in its chat goes to it directly. The main session gets a short note with its next message, so that it knows, but it doesn't start working because of it. If you quit before, it gets it when the session goes on.

**Which goes where.** A thread *needs you* when it ended with a question and nobody at work can answer it: neither the session that started it nor the main session is running or waiting for its threads. The same rule decides it in the block and in the view. So does one that waits because a [plugin](plugins.md) asks you about a call of it: the question opens under the chat. It is *ready to read* until you open it or go on asking. It is *paused* when a [limit](#spending-limit) holds it: the line over the box says so, and Enter goes on. The agents of `grind` and `delusional` stay in the main chat, with their stage. The marks are those of [the threads at work](#the-threads-at-work).

**Copying.** pib leaves the mouse to your terminal, so you select text as always. A selection takes every column: hide the others first (→ and `w`, ← and `w`).

A window with less than 100 columns shows only the chat, with the count of the threads at the top, and → brings them.

#### The projects at the left

With several projects, the view has them at the left by itself:

```
 ◆ pib              5 projects │ Web  ● free, you can keep asking          $0.10 of $20 │ Threads
                               │                                                        │
 + New project               n │ ❯ did we overwrite anything from before?         03:44 │ NEEDS YOU
 / Search                    / │ ╰─? messaging  asks something                          │ ? messaging
                               │                                                        │ │ Merge PR 2023?
 Web                   ? 1 ● 1 │ messaging has that part open, so it looks.             │ ╰─y yes · n no
 │ ~/work/web · main           │                                                        │
 │ +48 −12 · $0.10 of $20      │ ❯ can you make the front page load faster?       03:44 │ WORKING
 ├─Main chat               now │ ╰─● hero  new thread · Run sleep 40                 2s │ ● hero
 ├─Launch texts             2d │                                                        │ │ Run sleep 40
 ╰─Old footer               6d │ hero measures it and changes the page.                 │ ╰─+2 -1 · 1 file
                               │                                                        │
 Node                      ● 2 │                                                        │
 ╰─~/work/node · sync          │ ▌ Ask Web for anything…                                │
                               │ ▌ to Web, it chooses the thread    demo/strong  medium │
```

Opening one puts its main chat in the middle and its threads at the right. The one you leave goes on working, and its marks tell you about it from any other: `?` and how many questions wait for you, `●` how many are at work, `■` paused by a [limit](#spending-limit), `✗` failed, `✓` ready to read. Under the chosen one are its folder and branch, the lines that differ from the last commit, what it has spent and its latest chats.

| Key, after ← | What it does |
|---|---|
| ↑ ↓, Enter | Choose a project and open it |
| Tab | Choose one of its chats. An older one opens next to the main one, and both can work |
| `/` | Search by name, folder, branch or repository |
| `n`, `e`, `x` | Make a project with [the form](#projects), change this one, take it off the list |
| `w` | Hide the column, or bring it back |
| → or Esc | Back to the chat |

A chat that is open in a folder that is no project is there too, at the end: `e` makes it a project and `x` closes it. The order doesn't change while the view is open.

The columns are 31, 72 and 47 wide in a window of 150. Below 136 the projects go away and below 100 the threads too, and ← and → bring each one, the projects in the place of the threads. While the projects are away, a line under the box says how the chats that are open are doing, as in [the usual screen](#several-leaders).

**How fresh it is.** Marks change as things happen. Branch and changes are counted again every 5 seconds where something works and for the project you have chosen with ←, and every minute for the rest; a folder where git is slow is asked less often. When you go to another window nothing is counted, and it catches up as soon as you come back. If your terminal doesn't tell pib about that, it stops after five minutes without a key and with nothing at work.

### Side questions

`/btw which port does the server use?` asks the model on the side, also while it works. It answers from what the session already knows, without tools, and neither the question nor the answer stays in the conversation. It costs one request, which counts for the [spending limit](#spending-limit). It works in both screens and inside a thread, but not with `--engine pi`.

### Several leaders

A leader is a main session, the kind you talk to. One terminal has room for nine, each with its own conversation, folder, model and threads. `/leader` starts another:

```
/leader                  in this folder
/leader docs             the same, with a name
/leader ~/work/api       in another folder
/leader server ~/work/api
```

With more than one, a line under the box shows them all: `●` and how many threads it has at work, `✓` when it ended while you were elsewhere, `?` and how many ask something, itself included, `■` when a [spending limit](#spending-limit) paused it, and `✗` when it failed. To change, press Left in an empty box, choose with the arrows and press Enter. What it did meanwhile comes under "while you were away". Alt+1 to Alt+9 are a shortcut; on macOS they need Option to work as Meta or Esc+, a setting of your terminal.

Left in an empty box, or `/leaders`, shows a card for each one (in [the view with columns](#the-view-with-columns) Left goes to the projects):

![Four leaders as cards: what each was asked, what it does now, its context, threads, cost and folder](assets/leaders.svg)

| Key | What it does |
|---|---|
| Arrows, Enter | Choose one and go to it |
| 1 to 9 | Go straight to that one |
| `n` | Start another |
| `x` | Close it. It asks first if it is at work. `/resume` goes on with its session |
| Tab, Esc, `q` | Back to the chat |

Leaders do not know of each other. Two in the same folder can write over each other's changes, and pib says so when you start the second. A folder that you have not [trusted](#project-trust) is used without its instructions and settings. The [spending limit](#spending-limit) is one for the whole terminal. Quitting while others work asks twice.

### Projects

A project is a name for a folder, usually a git repository, and the chats you have in it. `/projects` lists them:

![Five projects: each with its folder, branch, changes and what its leader does. Below the chosen one, its latest chats](assets/projects.svg)

Each row has the lines that differ from the last commit, the files that git doesn't know ("7 new"), and what its leaders do: `?` needs you, `●` at work and with how many threads, `■` paused at a [limit](#spending-limit), `✗` failed, `✓` ready and not seen yet, or for how long it has been quiet. Enter goes to its leader. If it has none, one starts there and goes on with the latest chat.

| Key | What it does |
|---|---|
| Typing, arrows | Search by name, folder, branch or repository, and choose |
| Enter | Open the project |
| Right or Tab | Choose one of its chats. An older one opens in a leader of its own |
| Ctrl+N, Ctrl+R, Ctrl+D | Make a project, change this one, take it off the list |
| Esc | Back |

```
/project new                           the form, with this folder in it
/project new Shop ~/work/shop          the same, filled in
/project new github.com/acme/shop      a repository to bring from GitHub
/project shop                          open it
/project edit, rename, remove [name]   without a name, the one of this folder
```

The form asks for five things:

- **Name.** It follows the folder until you write one.
- **Folder.** Tab completes it, and says the branch and the repository of each folder. With nothing written it offers folders that already have chats, but nothing becomes a project until you make it one. For an address of GitHub, pib asks where to put it and then runs your `git clone`, with your own access; Esc stops it and leaves nothing behind.
- **Model**, if you want. New chats in that folder start with it, also with `pib` or `/leader`. Chats that are there keep the one they have, and `--model`, `--provider` or `--thinking` come first.
- **Threads**, if you want. The [model of the threads](threads.md#their-model) that start from its chats, instead of the one in `/settings`.
- **Limit**, if you want. What all the leaders in that folder may spend in one run of pib, besides [the limit of the run](#spending-limit). When it is used up they pause, and Enter adds the same amount again.

Taking a project off the list deletes no file and no chat. Changing its folder moves nothing: its chats stay with the old one. A folder with instructions that you have never opened gets [the usual question](#project-trust) first. There is still room for nine leaders: with nine open, close one to open another project. [The view with columns](#the-projects-at-the-left) keeps the list at the left of the chat.

The list is `projects.json` in the configuration directory, which only you can read. Several pibs can use it at once, and if it is damaged pib says so and writes nothing to it. To count the changes pib runs `git` apart, so a slow one never holds up the keys. It runs no program that a repository's configuration names, so with filters of its own, such as a local Git LFS setup, a repository shows no count.

### The board of threads

`/threads`, or Tab in an empty box, shows every session on one line of time: who is thinking, writing, reading, editing or running a command, for how long, and what each one costs. It is not a progress bar: it goes from when they started to now, and each mark is what the session did then. Below is the chosen one in detail, with its report when it is done.

![The board of threads: every session on one line of time, and the chosen one in detail](assets/board.svg)

| Mark | What it did |
|---|---|
| `⣀` grey | Thought |
| `⠶` white | Wrote an answer, or gave work to a thread |
| `⣤` violet | Read or searched files |
| `⣶` gold | Wrote a change to a file |
| `⣿` red | Ran a command |
| `·` | Waited for its threads |

Threads that start their own hang from them, as in a tree. Each line says its model, without the `claude-` of Claude's, and how much it thinks; in a wide window, also how full its context is and how many tools it used. A narrow one leaves these out. The chosen one tells the rest: which tools, which skills, its folder and branch, whether it has a worktree to itself, its repository online, and what everything under it costs. In the chat a context is only mentioned once it is 70% full.

What took most of a stretch of time gets its mark. Something brief, such as reading a file, gets one too, so that it shows.

| Key | What it does |
|---|---|
| Up, Down | Choose a session |
| Enter | Go into it |
| `m` | Send it a message |
| `s` | Stop it and the threads under it. It asks first |
| `d`, `a`, `D` | Show what it changed, apply it to your folder, or throw it away: it says what would go and asks first |
| Tab, Esc, `q` | Back to the chat |

### Colors and fonts

pib brings a black background of its own, with greys and the reds of Blood only where they say something. Green is what went well and orange what failed, so that a failure is never one more red. `/settings` → Colors, or `"theme"` in `settings.json`, changes it:

| `theme` | Colors |
|---|---|
| `black` | Black and greys, with red only where it says something. The one you start with |
| `blood` | A dark red behind everything |
| `system` | On the background of your terminal, light or dark: pib asks which one it is |
| `dark`, `light` | The same, without asking |

`black` and `blood` change the text, the background and the cursor of the terminal while pib is open, and give them back when it ends, when you leave it with Ctrl+Z and even when it is killed. A terminal with fewer than 256 colors, or a light one that does not take the background, stays as it is and gets the colors of `system`.

What pib printed stays in the terminal after it ends, in colors for a dark background. If yours is light, `system` or `light` read better then.

Terminals with 256 or 16 colors get the closest ones. `NO_COLOR=1` turns colors off, and `PIB_ASCII=1` keeps to characters that every font has.

#### Icons

The font is the one of your terminal: a program can't choose it. Any monospaced font works.

| Terminal | Icons |
|---|---|
| Ghostty, Kitty, WezTerm | Those of [Nerd Fonts](https://www.nerdfonts.com) for files and tools, which these terminals have inside: nothing to install |
| Others, and inside tmux, screen or Zellij | Characters that most fonts have, such as `▸` and `▣`. If your font is a Nerd Font, choose `nerd-font` |
| Any, with Pib Mono | Its own, everywhere in pib |

`/settings` → Icons changes them: `auto`, `pib-mono`, `nerd-font` or `off`.

**Pib Mono** is Roboto Mono with 31 icons from [Hugeicons](https://hugeicons.com), each as wide as a letter:

1. Install the four files of [`fonts/`](../fonts). On macOS: `cp fonts/PibMono-*.ttf ~/Library/Fonts/`. On Linux: copy them to `~/.local/share/fonts/` and run `fc-cache`.
2. Choose "Pib Mono" in the settings of your terminal.
3. In pib, `/settings` → Icons → `pib-mono`, or `"icons": true` in `settings.json`. pib can't tell which font you have, so it waits until you say so.

A light goes over the tools and threads that are working, and leaves them in their own colors when they end. `/settings` → "A light over what is working", or `"shine": false`, turns it off.

When a long turn ends and you are in another window, the terminal rings. Its title says what pib is doing.

### Effects

Blood flows in the branches of the threads that work, with a beat now and then; those that have ended have gray ones. A swarm also appears with an effect, which takes two and a half seconds and only draws over its lines: the agents have started already, and every key works. It is seen once, and gives way at once to an agent that asks something.

| Setting | Values, the first one if you say nothing |
|---|---|
| `swarmEffect` | `veins`: blood goes down from each letter to an agent. `swarm`: dots fly and become the text |
| `zergEffect` | `plague`: it covers everything and leaves the agents behind. `stampede`: a herd runs by |
| `megacookEffect` | `fire`: the agents are there when it goes out. `charge`: it gathers in the word and explodes |
| `effects` | `on`, or `off` for none of this, blood included |

Each of the first three can be `off` too. `/settings` has them all. There are none without at least 256 colors. [The view with columns](#the-view-with-columns) has none either: it writes only what changes, a few times a second.

## Without the interface

```sh
pib -p "summarize this repository"        # print the answer and exit
pib -p @notes.md @screenshot.png "..."    # attach files
git diff | pib -p "review this"           # piped input goes first
pib --mode json "..."                     # every event as a JSON line
pib --mode rpc                            # drive it over JSON lines on stdin and stdout
pib --mode rpc --threads                  # the same with threads, as the interface does
```

RPC is [pi's](https://github.com/earendil-works/pi). pib adds what pi only does with the keyboard: `navigate_tree` (`entryId`, `summarize`, `customInstructions`, `label`), `set_label` (`entryId`, `label`), `set_scope` (`models`), `reload`, `"direction": "backward"` in `cycle_model`, and `"parts": true` in `get_session_stats`, which says what the context is made of. What the command of a [plugin](plugins.md) says arrives as pi sends it, in an `extension_ui_request` with `"method": "notify"`. When a plugin speaks by itself, `"plugin"` says which one. What it shows under the box comes with `"method": "setStatus"`. What one asks about a call comes with `"method": "confirm"`: the call waits for your `extension_ui_response`, and does not run if it is `cancelled`. `plugin_check` (`plugin`) makes one ready and says what it offers. If it is not in Blood that runs it, so it also needs `agreed`, the SHA-256 of the file that the user said yes to.

Add `--threads` to `-p` or `--mode json` to let the model use [threads](threads.md). With `--mode rpc` it lets your program follow them, answer them and stop them too: [driving pib from another program](rpc.md) has the protocol. As in pi, `-p` reads piped input until it closes: in a script that leaves stdin open, add `< /dev/null`.

## Keys and configuration

`/login` connects a provider and `/logout` disconnects it; outside the interface, `pib auth` does the same ([how](providers.md#connecting-an-account)). The key of a provider comes from, in this order, `--api-key`, `auth.json`, where `/login` saves, `models.json`, or its environment variable: `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY` and so on. [Model providers](providers.md) lists the 40 there are and what each one needs. pib does not read `.env` files.

pib can use a ChatGPT plan, and others that give a key; not GitHub Copilot's or Claude's ([which and why](providers.md#sign-ins-that-pib-does-not-have)). If you use one of those with pi, `--engine pi` makes every session a real `pi`, with its own login: `pi auth login` instead of `/login`.

The configuration directory is `PIB_AGENT_DIR`, else `PI_CODING_AGENT_DIR`, else `~/.pib`. Its `models.json` and `settings.json` use pi's formats; [Compatibility](pi-compatibility.md) says which settings count.

## Sessions

Every session is saved, unless you use `--no-session`, in pi's format and one folder for each project.

```sh
pib -c                             # continue the last one of this project
pib --resume                       # choose one from a list
pib --session 01a2                 # open one by its file or the start of its id
pib --session-id nightly -p "..."  # the one with exactly this id, new if there is none
pib --fork 01a2                    # work on a copy, even of another project's session
pib --export session.jsonl         # turn one into a web page
```

**One pib at a time.** If two went on with the same session, what one of them says would be lost, so a session that is open in another pib can't be opened again:

- In a terminal, `pib -c` and `pib --session` say so and offer a copy, a new session, or to leave. `/resume` offers the copy, and doesn't rename or delete one that is open.
- With `-p`, `--mode json` and `--mode rpc` pib ends with an error, and `switch_session` over RPC is refused. `--fork` works on a copy, also while the session is open.

There is no lock file to clean up: the session is free as soon as its pib ends, also when it was killed. pi does not look at the lock, so don't open a session in pi while pib has it. Some network file systems have no locks, and there nothing keeps two apart.

The page is plain HTML without scripts. It has everything that the session has, so look at it before you share it.

## Settings

`settings.json` in the configuration directory holds yours, and `.pib/settings.json` or `.pi/settings.json` the ones of a project that you [trust](#project-trust). These are the most useful; the names are pi's.

| Setting | What it does |
|---|---|
| `defaultProvider`, `defaultModel`, `defaultThinkingLevel` | Where a new session starts |
| `threadModel` | The [model of the threads](threads.md#their-model), whole and with a level if you want: `"anthropic/claude-haiku-5-5:low"`. Only yours counts, not a project's file |
| `cleanup` | What becomes of the [folders of the threads](threads.md#what-is-left-on-the-disk) when you delete their session: `"automatic"`, `"ask"` or `"never"`. Only yours counts, not a project's file |
| `modelThinkingLevels` | The thinking level of some models: `{"anthropic/claude-opus-5-6": "high"}` |
| `enabledModels` | The models to switch among, as with `--models`: `["anthropic/*", "*sonnet*:high"]` |
| `thinkingBudgets` | Tokens to think with, for models that take a number: `{"low": 3000}` |
| `compaction` | When to summarize: `enabled`, `reserveTokens`, `keepRecentTokens`, and `modelOverrides` for one model |
| `retry` | What to do when a request fails: `maxRetries`, `baseDelayMs`, and `provider` for retries that nobody sees |
| `httpProxy`, `httpIdleTimeoutMs` | The proxy, and how long a provider may be silent (5 minutes) |
| `shellPath`, `shellCommandPrefix` | The shell of `bash`, and what goes before every command |
| `bashHiddenEnv` | More variables that commands don't get, besides the provider keys: `["EXA_API_KEY"]` ([who sees what](#who-sees-your-keys)) |
| `skills`, `prompts` | More files and folders to load. `!pattern` leaves some out |
| `images.blockImages` | Never send images |
| `terminal.showImages`, `terminal.images` | Show [small images](#seeing-images) in the terminal (`true`), and how: `"auto"`, or `"kitty"` for a terminal that shows them as Kitty does and pib does not know. `"iterm2"` gives blocks of color |
| `sessionDir` | Where to save sessions |
| `quietStartup` | Start without the first lines (`true`), or with only them (`"header"`) |
| `branchSummary.skipPrompt` | Move in `/tree` without asking about a summary |
| `externalEditor` | The editor of Ctrl+G, instead of `$VISUAL` or `$EDITOR` |
| `theme`, `icons`, `shine` | The [colors](#colors-and-fonts), `system`, `dark`, `light`, `black` or `blood`; the [icons](#icons), `auto`, `true` for Pib Mono, `nerd-font` or `false`; the light over what is working |
| `effects`, `swarmEffect`, `zergEffect`, `megacookEffect` | Blood in the branches, and [how a swarm appears](#effects) |
| `hideThinkingBlock`, `doubleEscapeAction`, `treeFilterMode`, `editorPaddingX`, `autocompleteMaxVisible` | How the interface behaves. `/settings` explains them |

`PI_CACHE_RETENTION=long` asks the provider to keep its cache for longer: an hour with Claude, where writing to it costs more. It pays off when you take more than five minutes between messages.

## Tools

The model starts with `read`, `bash`, `edit` and `write`. There are three more: `grep` searches in files, `find` looks for files and `ls` lists a folder. With `bash` the model can already do all that, so they are for sessions that go without it:

```sh
pib --tools read,grep,find,ls "how does this work?"    # it can look but not touch
pib --tools +grep,-write                               # change the usual ones
pib --exclude-tools bash                               # all but this one
```

`"defaultTools": ["+grep", "-write"]` in `settings.json` does the same for every session. A project's list replaces yours, unless it only has entries with `+` and `-`.

`grep` and `find` need [ripgrep](https://github.com/BurntSushi/ripgrep) and [fd](https://github.com/sharkdp/fd). pib uses the ones in its `bin` folder or on your system. If there are none, the first search downloads ripgrep 16.0.0 or fd 10.5.2 from GitHub over HTTPS, for macOS or Linux on ARM64 or x86-64. pib unpacks and runs it only if the archive has the SHA-256 written in [`src/search.blood`](../src/search.blood); otherwise it deletes the download and the search fails with the reason. It needs `sha256sum` or `shasum` for that. A program that is already in the `bin` folder is not checked again: delete one that an earlier pib downloaded to get the fixed version. `--offline` or `PI_OFFLINE=1` prevents downloads. That, `/share`, a [repository that you ask for](#projects), and signing in, renewing or signing out are the only times that pib contacts anything but the model provider.

### pib's own configuration

Unlike pi, `write` and `edit` refuse to change what configures pib, so that a model misled by a file or a web page can't quietly send your key to another server or change what later sessions do. In the configuration directory, and always in `~/.pib`, these are:

- `models.json`, `auth.json`, `settings.json`, `trust.json`, `keybindings.json`, `projects.json` and `references.json`
- `AGENTS.md`, `CLAUDE.md`, `SYSTEM.md`, `APPEND_SYSTEM.md`, `skills/` and `prompts/`
- `bin/` and `pib-threads.ts`, which are run
- `plugins/`, `plugins.json` and `plugin-cache/`, the [plugins](plugins.md) that you allowed
- `mcp.json`, `mcp-allowed.json` and `mcp-auth.json`, the [MCP servers](mcp.md), which ones you allowed and your sign-ins to them
- `extensions/`, `themes/`, `git/` and `npm/`, which pi loads when you share its directory

`read` and `grep` don't show `auth.json` and `mcp-auth.json` either, which have your keys and sign-ins.

The check follows symbolic links, `..` and `~`, ignores capitals, and also covers the place a linked file really is, as in a folder of dotfiles. Sessions, worktrees and anything else there can still be written. To change a protected file, do it yourself.

**This is a guard rail, not a sandbox.** `bash` can read and change all of these files, and a model that has been told to can use it. If that matters to you, leave it out (`--exclude-tools bash`, which also keeps it from your threads) or run pib in a container or as another user. Nor does the guard cover:

- What pib reads from elsewhere: `~/.agents/skills`, `AGENTS.md` and `CLAUDE.md` in your home and in folders above the project, the `.pib/` and `.pi/` of a project you trust, and folders that your settings name.
- The files that a link *inside* `skills/` or another protected folder points to, when they are written by their real path, and files in them that are hard linked from elsewhere.
- Sessions, which pib reads back when you resume them.
- `--engine pi`, where the tools are pi's.

### Who sees your keys

A command that the model runs starts without the provider keys in its environment: neither the usual variables (`ANTHROPIC_API_KEY`...) nor the ones named in `models.json` or `auth.json`. `"bashApiKeys": true` passes them on. Any other variable gets through, unless you name it:

```json
{"bashHiddenEnv": ["EXA_API_KEY", "GITHUB_TOKEN"]}
```

| | Provider keys | The ones in `bashHiddenEnv` | The rest |
|---|---|---|---|
| Commands: `bash`, yours with `!`, those that `grind it` and `delusional` measure and check with, and git's hooks when pib makes a worktree. In every thread too | Only with `bashApiKeys` | No | Yes |
| [Plugins](plugins.md) that you allowed | Never | **Yes** | Yes |

- **Plugins get them because one may need them**: a web search needs the key of its service. If a plugin should not have a variable, don't export it where you start pib.
- **Only your own `settings.json` counts** for both settings. A project can't even add names: without some variables, such as `NPM_CONFIG_IGNORE_SCRIPTS`, a command does more, not less.
- They are exact names. pib warns you about what can't be one.
- Hiding `GITHUB_TOKEN` also takes it from the `gh` and `git` that the model runs.
- **This avoids accidental leaks, and stops nobody.** A command that goes looking for a key can still find it: in your files, in what your shell loads, or in the pib process itself.
- What you set up yourself gets every variable: your editor, and a key written as `!command`. None of it applies to `--engine pi`.

## Project trust

The first time you start pib in a folder that has files for the agent, it lists them and asks whether you trust the folder: `AGENTS.md`, `CLAUDE.md` (also in the folders above), `.agents/skills`, settings, skills, prompts and system prompts in `.pib/` or `.pi/`, and each [plugin](plugins.md) in `.pib/plugins/`, which you also have to allow. Until you do, they are left out. Your own files, in your home and in pib's directory, are always used.

- It starts at "Leave those files out, this time only", so Enter risks nothing. A number goes to its answer, and Enter gives it; Ctrl+C leaves pib.
- Answers are saved in `trust.json`, in pi's format, and cover the folders below. `/trust yes` and `/trust no` change them.
- If `trust.json` is there but cannot be read or is not valid, no folder is trusted, whatever `defaultProjectTrust` says, and pib writes nothing to it until you fix or remove it. `--approve` still works.
- With `--mode rpc --threads`, pib asks [the program that drives it](rpc.md#trust).
- Otherwise, without a terminal (`-p`, `--mode json`, `--mode rpc`) pib cannot ask: it leaves the files out and says so on stderr. `--approve` and `--no-approve` decide for one run, and `"defaultProjectTrust"` in your `settings.json` (`ask`, `always` or `never`) for every folder without an answer. `--approve` is only for the folder you start pib in: leaders in other folders, and sessions that go on in another one, need those to be trusted.
- A thread in the same folder, below it or in a worktree inherits the answer. One that is sent elsewhere needs that folder to be trusted too.
- Unlike pi, pib also holds back `AGENTS.md` and `CLAUDE.md`. With `--engine pi`, a folder you don't trust runs with `--no-context-files`, which leaves out your global `AGENTS.md` as well.

**Trust is not a sandbox.** The model can still read any file and be misled by what it says.

## Spending limit

`--max-cost <dollars>`, or `"maxCost"` in your `settings.json`, limits what one run of pib may spend: all its leaders, their threads and the summaries. A project's settings cannot change it. pib warns you once, when 80% is spent.

When it is used up, everything **pauses** and nothing is lost. The line over the box says so:

```
▲ $5.00 of $5 used · Enter adds $5 and continues · /max-cost for another amount
```

Enter in an empty box adds the same amount again and lets everyone go on, in all your leaders. A higher `/max-cost`, or `/max-cost none`, does too. Only you can do it: the model has no way to raise the limit.

- Each session goes on from where it was, without repeating what it had finished. A command that the limit cut short is marked as aborted, and the model is told to look at what it did before running it again. Reports that were ready are delivered, and so are messages that nobody had read yet.
- A message you write to a thread during the pause is kept, and sent when you go on. One to the main session stays in the box.
- You can leave it for another day. When you come back to the session with `--continue` or `/resume`, pib says what is waiting: Enter goes on and Esc leaves it as it is. If you write something else, the reports go with it and the threads keep waiting. A swarm that was cut comes back as separate threads. A [grind](threads.md#grinding) and [`delusional`](threads.md#delusional) do not go on after you quit: their report is kept.
- With `--mode rpc --threads` it waits for [the program that drives it](rpc.md#the-run).
- With `-p` and `--mode json` nothing waits: pib ends with an error, and the session keeps what was left for later.

Also:

- `/max-cost` shows what the run has spent, `/max-cost 5` sets a new limit and `/max-cost none` removes it.
- A [project](#projects) can have a limit of its own, for the leaders in its folder. When it is used up, those pause and the rest go on. The line over the box then says `$2.00 of $2 for Shop used`, and Enter raises that limit, for this run of pib and for all of them; `/project edit` changes the one in the list. If both limits are used up, each Enter raises one. pib warns once for each limit at 80%. The one of a project counts in the interface only, not with `-p`, and pib warns when it can't be kept because the price of the model is not known.
- It counts from when pib starts: resuming a session does not add its earlier cost, and `/new` does not reset it.
- The cost of a reply is only known when it ends, so the total can go over by the replies in progress, at most one per working session. A reply cut short counts only what the API had reported by then.
- Costs come from list prices, not from your bill. OpenRouter says what each reply cost, and pib uses that. The model needs a known price: those in the catalog have one, others need `"cost"` in `models.json`. With `--engine pi`, prices are pi's.
- With `--engine pi`, a plan is not told from a key: pib shows pi's prices as money.

### With a plan

A plan is not charged by the reply, but it has an end. So pib counts what the same reply would cost with a key, at list prices, and every limit works on that number: yours, the one of a project, and those of `zerg it`, `grind it` and `delusional`. Everywhere else it says `~$0.21 plan`:

```
▲ ~$5.12 of $5 used of your plan, not charged · Enter adds $5 and continues · /max-cost for another amount
```

It says nothing about how much of your plan is left: only its owner knows that. Look at what one task takes and choose from there. That is so for ChatGPT and [the plans with a key](providers.md#plans-that-work-with-a-key), except Z.AI's, which look like money.

- Some plans have no prices. pib then takes those of who sells the same model by use, the highest if there are several. If nobody sells it, no limit can be kept, and pib says so before it starts: use another model, or say how many agents, as in `zerg it with 10`.
- If you use a plan and a key in the same run, both count for the limit, and pib says `part plan`.

**When the plan itself runs out** and there are threads at work, everything pauses as with a spending limit, and nothing is asked again by itself:

```
▲ The usage limit of your ChatGPT plan is reached · Enter tries again · /model for another model
```

- Enter goes on from the same place, once the plan has renewed. If it has not, it pauses again. You can quit and come back with `--continue`.
- If you choose another model first, the threads that used that plan go on with it too, unless you quit in between. If the plan was only that of [the threads' own model](threads.md#their-model), choose another one for them in `/settings`: `/model` does not change it. pib never does that by itself, because a key costs money.
- `/max-cost` does not end this pause: more money is not what is missing.
- With `-p` pib ends and says why. A session without threads just shows the error, and your next message tries again.
- ChatGPT, OpenCode and Z.AI say clearly that a plan ran out. With the others, pib takes it from a "too many requests" that is still there after the last retry.

## Its own documentation and source

pib carries this documentation and the source that it was built from. Reading them needs no network, no account and no compiler.

| Command | What it does |
|---|---|
| `pib docs` | Lists the pages, `pib docs usage` prints one, and `pib docs find spending limit` prints each line that has those words, as `page:line: text` |
| `pib docs blood` | Lists the topics of the documentation of [Blood](https://blood-lang.org), the language that pib is written in, and `pib docs blood traps` prints one. If its compiler is installed, that is the compiler's own, right for your version. If not, it is the one that this pib was built with, and it says which |
| `pib self unpack <folder>` | Writes the source, with its tests, in a new or empty folder |
| `pib self build <folder>` | Compiles the source in a folder, with what you changed, and leaves the program in its `bin/pib`. That one carries the changed source, and can build the next. It needs [Blood](https://blood-lang.org) and takes about as long as [a build from source](../CONTRIBUTING.md#setup) |
| `pib self guide` | How to change pib, step by step, for the model or for you |

So you can ask pib about itself, or to change itself: "how do I make pib use less color?", "unpack pib's source and add a command that...". A message that names pib brings the model a line that says where all this is, once in each session. Other messages bring nothing, and "PIB" in capitals does not count.

In a project in Blood (one with a `package.blood`), or when your message names a `.blood` file or something written "in Blood", the model gets another line, also once in each session: that Blood is newer than what it knows, and to read `pib docs blood` first. Each thread gets it too.

- **The pib that you use never changes by itself.** Nothing is written where it is: try the new one by its path, and copy it over yours if you want it.
- If the build fails or you stop it, the folder stays as it was.
- In a git repository only the files that git tracks go in, and pib names those it leaves out: `git add` a new one first. No pictures, fonts or results of benchmarks go in.
- A pib made with `blood build` alone carries nothing and says so. Those of the releases do, and so does what `pib self build` makes.

## Good to know

- With an Anthropic key the default model is Claude Opus 5.6, which requires 30-day data retention. Under zero data retention, use `--provider anthropic --model claude-opus-5-5`.
- Tools are sent as *strict* to the models that allow it, so that they can't write malformed calls. If the provider refuses, pib sends them again without that.
- As in pi, there are no permissions and no sandbox: `bash` runs whatever the model asks for. A key written as `!command` in `models.json` or `auth.json` is also executed.
- `https` honors `https_proxy`, `all_proxy`, `no_proxy`, `CURL_CA_BUNDLE`, `SSL_CERT_FILE` and `SSL_CERT_DIR`. It does not read `~/.curlrc`.
- An idle `https` connection is reused for up to 60 seconds. If the server closed it meanwhile, pib reconnects and sends the request again.
- With the official Anthropic API, pib enables server-side fallbacks by default (`fallbacks: "default"`): if the model declines a request, the API may retry it on another one. It also asks for thinking blocks that don't match the conversation to be dropped instead of failing the request.
- With the official Anthropic API, pib sends only what is new in each request and the API puts it after the rest, as pi does. These *message threads* are in beta. The API keeps the conversation in memory for up to an hour, so they are not covered by a zero data retention agreement. The session on your disk always has everything: if the API has lost the conversation, pib sends it whole. To turn this off, put `"compat": {"supportsMessageThreads": false}` in the `anthropic` provider of `models.json`. The same field with `true` turns it on for a gateway that supports them.
- The thinking level is `medium` unless you or your settings say otherwise, as in pi. A model that lacks the level you ask for gets the closest one: recent Claude models can't turn thinking off, so `--thinking off` means `low` for them.
