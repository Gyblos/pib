# Phase XI · Coordination reliability with scripted interruptions

**Inspect before retrying.** A resumed session can see the correct file even if a repeated command has already produced a second effect. The next change worth testing in the native hub is a record that distinguishes an unconfirmed action from an action that definitely never ran.

## What ran

Fetched origin/main before testing. Local main matched [bde435b](https://github.com/Gyblos/pib/tree/bde435bdb80a1fe47dcfaf42a7ff32170e5e3f1a). Built from a temporary git archive of that commit. The first suite uses the actual Blood binary, scripted loopback provider, session files, CLI, shell tools and process termination. The second suite is a separate Python design model. No paid inference, Daytona, real provider sessions or changes to the production harness.

## Native baseline

| Script | Solo | One child | Child and grandchild | Outcome |
| --- | ---: | ---: | ---: | --- |
| Inspect on two resumes | 2 | 4 | 4 | 10/10 preserved v2 with one effect |
| Explicitly repeat on both resumes | 1 | 1 | 1 | 3/3 produced three effects with the same final file |

Each case starts in a new sandbox. A command appends an effect to an independent log and writes v2. After reaching a marker in a subsequent tool the driver kills the hub, waits for descendants to exit and reopens the session twice with -c. The first two interruption points follow a write and a separate content check. Delegated runs also cut after delivery to the parent and after the root copies a receipt. The receipt is a test fixture. No production acceptance operation was added. The repeated-command controls cut after the write.

Both delegated depths showed a stopped thread before report delivery and a done thread afterwards on both inspections. The runner detects status text anywhere in the returned list, so it cannot attribute every nested transition individually. Delivery is observed in the provider tool results. The file digest is identical in all 13 runs. The command is intentionally non-idempotent. A new explicit invocation is legitimate input to pib. The controls demonstrate the risk of a retry policy, with no evidence of spontaneous duplicate execution.

The 16 selected upstream tests passed, including sibling waits, reports after Esc, spending pauses, same-file edits, leader resume and model selection. Names are in the evidence file. The 13 scripted cases also met their expected outcomes, including the three negative controls.

The hub was killed after observable checkpoints with a live filesystem. These results do not cover power loss, a remote side effect interrupted before a local write, concurrent retries or natural model behavior. The 33 historical green-but-unsuccessful trials remain unrescored.

## Independent protocol simulations

**Acceptance.** A single request targets revision 2. Six events include current and outdated reports and verification, child resolution and owner acceptance. All 720 permutations passed with duplicate delivery, a foreign approver, a mismatched tree and an outdated approval injected at every step. SQLite was closed and reopened twice per ordering between committed transactions. Exactly 180 orders allowed immediate acceptance. The other 540 required a fresh owner action once all three prerequisites existed. Each run ended with one outcome row for each of two recipients. These counts follow from ordering, not real-world probabilities. Outcome rows demonstrate uniqueness in the store only. Delivery to consumers and crash consistency during a transaction remain untested.

**Operation journal.** Four cut points crossed with normal recovery, user stop and budget pause gave 12 cases with two recovery attempts each. Eight stayed held, two had a confirmed effect by the end and two required inspection. The latter pair had the same pending record but different real outcomes, zero versus one effect. No duplicate effects appeared. This single-operation fixture uses local text files and sequential steps. A pending record alone cannot prove whether an external service applied a change.

**Watch.** A synthetic five-worker trace contains 50 progress events, one blocker, one revision and five results. A tick is a logical time unit. The first-report model assumes all pending signals are visible at the next result. Digests flush every ten ticks.

| Policy | Items | Distinct delivery ticks | Blocker delay | Revision delay |
| --- | ---: | ---: | ---: | ---: |
| Every event | 57 | 55 | 0 | 0 |
| Read issues at first result | 7 | 5 | 39 | 28 |
| Latest update per worker | 30 | 6 | lost | lost |
| Filter progress and retain by worker and kind | 7 | 3 | 9 | 8 |

The trace favors filtering by construction. Multiple distinct blockers of the same kind within a batch still need independent identifiers. Counts are neither model calls nor measured latency. The filtered batch also delays final results. Test immediate blocker and result delivery with progress batching before selecting a policy.

## Decision

Start a native, opt-in experiment that records request, operation ID, revision, candidate digest, verifier and owner decision. Preserve a pending state when the outcome is uncertain. A repeated message with the same operation ID should retrieve the recorded outcome or request inspection. A deliberate new command can have a new ID. Verify this distinction with two competing consumers and interruption inside a tool, including a stop during recovery. Keep irreversible actions behind their existing permission checks. Defer model and daemon comparisons until the native experiment can reproduce these invariants.

## Reproduce

From this directory with Blood 0.0.28, Node, Python 3 and git available, run the following. Both scripts replace their respective evidence JSON only after checks pass.

```sh
python3 -B phase11.py
python3 -B protocol11.py
```
