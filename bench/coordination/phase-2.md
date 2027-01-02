# Phase II · Can a replacement reader recover a missed contract?

This first mechanism check exercises the actual Blood hub over RPC on main 85d6f35. A local scripted provider controls the turns. No model subscription or API billing is required. Run `python3 -B recovery.py` here with Blood 0.0.28, Python 3, Node and git. The driver builds the pinned revision in a temporary directory and prints JSON on stdout.

## Observations

Each cell was repeated three times in shuffled order. All readers received the latest marker. Numbers below are per run during repair only, measured after the normal delivery opportunity.

| Strategy | Notification | Delivered | Peer sends | File reads | Producer turns | Reader turns |
|---|---|---:|---:|---:|---:|---:|
| Direct | Received | 3/3 | 0 | 0 | 0 | 0 |
| Record | Received | 3/3 | 0 | 0 | 0 | 0 |
| Direct | Withheld | 3/3 | 2 | 0 | 3 | 3 |
| Record | Withheld | 3/3 | 0 | 1 | 0 | 2 |

A file read recovered the marker without another producer turn in this script. Keep direct replies as a fallback and test a passive shared artifact with real consumers. The turn difference depends on this prescribed protocol. It cannot estimate real costs or prove an autonomous agent will seek the record.

## Controls and scope

The first attempt with thread_open inherited v1 from main. That failed isolation and was excluded. The driver now uses thread_spawn with fresh context, checks for a clean initial reader history and keeps the same hub, writer and sibling. A replacement session models loss of reader context. The old reader is idle, not killed. The sibling retains both versions. The controller withholds a send before dispatch to simulate loss. It does not fault the transport.

D uses a single controller writer, immutable files per version and an atomically replaced current link in a temporary workspace. A duplicate v2 write must fail. The replacement reads a stable path through pib's read tool. C uses thread_send to request and return the current marker. The controller scripts the response. The check inspects user messages or tool results rather than trusting an agent's claim of success. Turn totals count only the reader and producer. Publishing and initial delivery costs are excluded.

## Next experiment

Give readers an executable consumer with a hidden integration check. Withhold the update without telling the model. Randomize healthy and missed delivery, allow direct requests in both arms, and add read access only in D. Keep source ownership and total budgets constant. Verify current-version behavior after restart, reject stale submissions and charge all turns including publication. Test selective handoffs and dependency ordering separately to avoid conflating scheduling with recovery.
