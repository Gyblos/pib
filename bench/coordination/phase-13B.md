# Phase XIII-B · Recovery and passive Watch at 32 workers

**Keep operation-specific verification and attach activity to existing tool replies.** The combination restored the 48 missing effects in this controlled workload while preserving zero duplicates. The results apply to a local append fixture with trusted evidence and stable operation IDs.

Fetched origin/main before starting. HEAD and origin/main matched [bde435b](https://github.com/Gyblos/pib/tree/bde435bdb80a1fe47dcfaf42a7ff32170e5e3f1a). Two isolated Blood builds ran the Phase XIII Watch control and the new candidate. The candidate ran once per condition with the previous Watch path and once with inline delivery. No production changes, paid models or cloud sandboxes.

## Results

| Measure across 18 runs per version | XIII Watch | Recovery only | Recovery + inline Watch |
| --- | ---: | ---: | ---: |
| Expected effects | 390 | 390 | 390 |
| Observed effects | 342 | 390 | 390 |
| Missing | 48 | 0 | 0 |
| Duplicates | 0 | 0 | 0 |
| Confirmed from evidence after interruption | 0 | 144 | 144 |
| Retried after verified absence | 0 | 48 | 48 |
| Revision digests observed | 384 | 384 | 384 |
| Mock provider requests | 3,492 | 3,492 | 2,148 |
| Tool result text bytes | 4,114,995 | 4,068,449 | 185,618 |

Each of three passes rotated the version order. Six scenarios per version reached 32 simultaneous shell processes below the native hub. One flat and one nested run each contended for one shared operation. Four interruption runs targeted 32 operations each, with cuts after 5, 16 or 27 effects and before 16 effects. Two explicit resumes followed each cut. These are repeated deterministic scenarios with fixed seeds. There is no estimate of real-world failure probability. The independent append logs supply the effect counts. Inspect the uncertain field separately from missing effects since a concurrent loser can see an in-progress claim.

## Recovery boundary

Before execution, the driver binds an operation key, effective script and working directory to a pre-created local log. The driver grants recovery only after the original writer processes exit. Blood handles the decision on reissue. A single valid marker confirms a previous effect. An intact empty log permits a single exclusive retry. A missing or invalid record cannot authorize another write. A second interruption can leave a ticket pending for inspection.

Nine additional controls passed. Missing, malformed, duplicated, mismatched and unregistered evidence, absent shutdown confirmation and a second cut all stayed uncertain. A changed command produced a conflict. Eight competing workers requesting the same retry produced one effect.

This trusts the fixture directory, the shutdown signal and the append-only behavior of the tool. An empty file that was externally truncated would invalidate the inference. A generic shell command cannot inherit this retry rule. Each real tool needs its own authoritative read-only lookup or provider idempotency guarantee. The controller supplied stable IDs and requested both resumes.

## Watch trade-off

The candidate appends activity to a successful contract read or to verification and acceptance responses. In the inline arm the scripted workers omit the dedicated subscribe call and two list reads. Across 18 runs that avoids 576 subscriptions and 768 list reads. Requests fell 38.5% relative to recovery alone. Tool result text fell 95.4% on the same comparison, mostly from avoiding large thread lists. Neither figure measures billed tokens or monetary savings. The script still uses contract reads.

There were 384 observed worker revision digests per arm. The inline checks also count distinct actor cursor files and verify blocker and acceptance messages in uninterrupted cases. A cursor records a read before confirmed model receipt. An idle subscriber can miss a time-sensitive event until its next eligible call. The result establishes neither guaranteed delivery nor immediate notification. The prototype reads the whole event log and shares one contract stream. A longer-lived deployment needs bounded cursors, explicit acknowledgement and a separate policy for urgent blockers.

## Reproduction

With Blood 0.0.28, Python 3, Node and git on PATH, run `python3 -B bench/research-coordination/phase13b.py`. This compiles both builds in a temporary directory, checks the layers and types, and runs the matrix and nine controls. Additional validation on the same candidate passed all 15 Phase XII cases and 16 selected upstream regressions with the experimental flags off. Timing fields include local scheduling and some overlapping regression work. They are diagnostic only.
