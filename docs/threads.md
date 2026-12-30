# Threads

Every session, the main one included, is a separate process (`pib --mode rpc`). The UI process acts as the hub: it starts the processes, routes messages and keeps the records.

The model gets these tools:

| Tool | What it does |
|---|---|
| `thread_spawn` | Starts a thread on a task. Accepts `name`, `model`, `cwd`, `context` (`fresh`, or `fork` to copy the conversation) and `worktree` |
| `thread_send` | Writes to a thread or to the parent (`parent`): `steer` (after the current tool calls) or `follow_up` (when it would stop) |
| `thread_list` | Status, activity and task of each thread |
| `thread_read` | Latest messages and tool calls of a thread |
| `thread_wait` | Waits and returns the final reports (600 s by default) |
| `thread_stop` | Stops a thread and the ones under it |

- If a session is not waiting, reports reach it as a message once it is idle and none of its children are still working. It is not woken after an Esc, and there is a limit of 20 wake-ups.
- Limits: 4 threads at once (`--max-threads`), 2 levels deep (`--max-depth`), 256 unfinished and 2,000 in total. A waiting thread does not take up a slot.
- With `worktree: true` the thread works in `<pib directory>/worktrees/...`, on a `pib/...` branch. **Worktrees are never deleted automatically.**
- The process of a finished thread closes after a second. If someone writes to the thread, it comes back from its file.
- `edit` and `write` lock the file, so two threads can change it at the same time without losing either change. Commands run with `bash` don't use the lock: for work on the same files, prefer worktrees.
- Threads are saved next to the session and are still available when it is resumed.
- Threads are available in the UI (on by default; `--no-threads` turns them off) and in `-p` / `--mode json` with `--threads`. `--mode rpc` on its own does not offer them.

To watch, talk to or stop a thread yourself, see the [commands in the interface](usage.md#commands-in-the-interface).

## Running pi in the threads

`--engine pi` runs every session, the main one included, on your installed `pi`, with its login, models and extensions. pib remains the interface and the hub. `--engine /path/to/pi` picks a specific one.
