# Phase XII · Native coordination under interruption

Fetched origin/main before starting. Both builds use [bde435b](https://github.com/Gyblos/pib/tree/bde435bdb80a1fe47dcfaf42a7ff32170e5e3f1a). The experiment compiles an isolated copy of pib with Blood 0.0.28. The changes are confined to that build. Python scripts the model through pib's local provider fixture, controls the interruption and grades the observed tool responses and files. The session process runs the commands. The native hub owns the revision checks. No inference services or Daytona instances were used.

## The decision

Keep an explicit identity for actions that can be retried. A command that reached the OS and lost its reply has an unknown outcome. Never treat that as permission to repeat it. If the caller has no stable operation ID, today's shell behavior remains unchanged. The next integration question is who issues the ID and preserves it across provider retries. The mock supplied stable IDs here.

## Results

The unmodified binary produced three side effects for one command and two explicit reissues following a hub kill. The unkeyed control in the experimental build produced the same three. Both binaries passed the same 16 selected upstream regression tests.

| Native shell case | Effects | Observation |
| --- | ---: | --- |
| Kill inside the command before its effect | 0 | Reissues require inspection. This sacrifices automatic completion. |
| Kill inside the command after its effect | 1 | Same uncertainty as the previous case |
| Kill after successful command completion | 1 | Confirmed status on both reissues |
| Nonzero exit after writing | 1 | Reissues require inspection |
| Two sibling workers request one key | 1 | Exclusive creation admits one command |
| Different command reuses the key | 1 | Conflict |
| New key for the same command | 2 | Deliberate repetition allowed |
| Unkeyed | 3 | Ordinary shell behavior |

A fresh journal directory scopes each scenario. The session claims the key by exclusive file creation before launching bash. A fingerprint binds the effective script and working directory. A separate atomic confirmation records a successful process return. Replays return status only. Neither a changed environment nor a different model can be inferred from that fingerprint. There is no protection for unkeyed writes, lost directories, a hostile shell, disk failure or two distinct keys describing the same action.

## Delegated work

Each fixture assigns a direct worker, publishes two contracts and has the worker inspect the current version, submit an outdated report, submit the current report and attempt unauthorized acceptance. The main session must see a completed worker and a matching candidate, then verify its exact bytes against the external fixture before accepting. An acceptance here is a local receipt. It grants no permission to merge, deploy or perform an external action.

The seven variants cover ordinary acceptance, mutation after verification, a wrong candidate, two resumes after acceptance, an outstanding blocker, a still-running worker and a peer attempting to report for the owner. Five end accepted after the required conditions hold. The two incorrect candidates remain unaccepted. The modified candidate must also appear stale on inspection.

The experimental subscription delivers revision, blocker and acceptance events with the subscriber's next thread list request. Duplicate blocker and acceptance calls produce a single notification each. The second list read must not repeat the digest. This tests passive delivery without a background wake. The cursor moves on read, so a crash before delivery can still lose a notification. The durable receipt is the recovery source.

## Limits and reproduction

The evaluation covers a single local hub, one contract stream, one text artifact and a trusted fixture directory. State and event files are separate writes. The prototype has no arbitrary-depth dependency proof, fully transactional outbox, distributed ownership, automatic retry planner or general test-suite verifier. This is a targeted native test, not a replay of the 720 Python permutations or the 726 historical model trials. No cost or latency improvement for real models can be inferred.

Run `python3 -B bench/research-coordination/phase12.py` with Blood, Node, Python 3 and git on PATH. It checks layers, type-checks and compiles the experimental binary, runs the cases and regressions, then writes runs12.json. The separate unmodified baseline was built from the same git archive without applying the overlay. The unkeyed case reproduces its command sequence.
