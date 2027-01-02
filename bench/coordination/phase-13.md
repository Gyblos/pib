# Phase XIII · 32 simultaneous workers

**The journal prevented repeated effects when the same ID was supplied. Recovery still needs evidence from the tool.** A process can disappear on either side of an external action and leave exactly the same pending record.

Fetched origin/main before testing. Both builds used [bde435b](https://github.com/Gyblos/pib/tree/bde435bdb80a1fe47dcfaf42a7ff32170e5e3f1a). The baseline was unmodified. The other three arms used the same Phase XII Blood overlay with different tool sequences. The local model fixture scripted the decisions. Native pib ran all sessions, commands, journal operations and coordination tools. No external inference or cloud sandboxes were used.

## Controlled comparison

Each of 24 runs reached a barrier with 32 distinct live shell PIDs under the same hub before release. The main session is additional. Each arm ran six scenarios once. The tests checked all expected outcomes, including incomplete work. The counts below are actual writes, measured by independent append logs.

| Scenario | Intended writes | Stock | Journal | Journal + Pool | Journal + Pool + Watch |
| --- | ---: | ---: | ---: | ---: | ---: |
| 32 workers request one action | 1 | 32 | 1 | 1 | 1 |
| Four parents with seven children each request one action | 1 | 32 | 1 | 1 | 1 |
| Kill after 5 effects | 32 | 69 | 32 | 32 | 32 |
| Kill after 16 effects | 32 | 80 | 32 | 32 | 32 |
| Kill after 27 effects | 32 | 91 | 32 | 32 | 32 |
| Kill before 16 claimed actions take effect | 32 | 64 | 16 | 16 | 16 |
| **Total** | **130** | **368** | **114** | **114** | **114** |

The stock arm received separate, valid unkeyed commands. Its 238 excess writes were induced by the workload. Nothing here estimates spontaneous duplicate rates. Experimental arms shared one ID for contention and used 32 distinct IDs for recovery. In the four interruption scenarios, a seeded subset entered a command while the remaining workers waited. After killing the hub and waiting for descendants, the driver reopened the main session twice and explicitly requested every command on both resumes. No worker was assumed to resume automatically.

After the 5, 16 and 27 cuts, the independent logs showed all 96 effects once per experimental arm. The 48 originally interrupted actions remained uncertain to the harness. In the pre-effect case, all 16 pending actions actually had zero effects. The journal correctly refused automatic replay in both situations. Add an operation-specific read-only reconciliation step and retain manual review for unknown outcomes before using this on external writes.

## Coordination overhead

The shared fixture published two revisions, rejected stale reads and checked current content. The single designated owner also reported a candidate in the two uninterrupted scenarios. A pending blocker prevented verification until resolved. Watch delivered 128 revision digests in aggregate across six runs, matching the expected count of workers released to read. This counts observed digests, without proving per-recipient exactly-once delivery.

| Arm | Scripted provider requests |
| --- | ---: |
| Stock | 434 |
| Journal | 434 |
| Journal + Pool | 716 |
| Journal + Pool + Watch | 1,164 |

Watch adds subscription and two explicit list calls per released worker, plus subscriptions from workers stopped at the barrier. This measures the cost of this script. It cannot establish token savings or real latency. Next compare passive delivery on already necessary calls and measure missed blockers, input tokens and time to action. No additional duplicate prevention was observed from Pool or Watch.

## Real-provider plan, not executed

1. **Native pib** — compare Anthropic API and Mistral API under pib with identical tools, repository commits, permissions, test oracle, reasoning settings where comparable, operation IDs and limits. Compare baseline and journal within each provider first.
2. **External systems** — run Claude Code and Vibe CLI with the same fixtures and verifier. Expose equivalent operations through a measured bridge where supported. Account for which harness controls retries, tool calls and delegation. Separate unsupported cases from model failures.
3. **Attribution** — pair API and CLI within each family only where effective model and tool access are documented. Report native orchestration separately from end-to-end systems. A CLI launched as a pib worker is another distinct experiment.
4. **Pilot** — begin with a small matched set of solo, contention, nested delegation and interruption tasks. Record patch correctness, process completion, duplicate and missing effects, uncertain outcomes, latency, tokens, API spend and subscription quota separately. Require explicit new budget before paid trials.

## Reproduction

Run `python3 -B bench/research-coordination/phase13.py` with Blood 0.0.28, Node, git and Python 3 on PATH. The runner compiles both binaries in a unique temporary directory. It replaces runs13.json only after the matrix completes. No changes to production source are required.
