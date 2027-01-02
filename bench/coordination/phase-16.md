# Phase XVI · Two public SymPy issues with native pib

**Keep single as the baseline. Require a reproduction of the reported behavior before treating public tests as evidence of completion.** The larger repository exposed a verification gap. On the multi-file issue all four policies ran the public test module successfully after editing. Every patch still failed both benchmark assertions. The reference change passed all 95 named tests on the same infrastructure.

## Pilot results

All eight assignments used the native pib host from phase XV (40da147), Haiku 5.5 and project tools in Daytona. Each patch was independently checked in a fresh Daytona sandbox. These are adapted runs on public data, not an official score. The host was kept constant despite newer main changes including PR 106 on plugin test accounting. The verdicts come from independent pytest runs.

| Requested configuration | Lite 23262 | Session s | Verified 20438 | Session s |
| --- | ---: | ---: | ---: | ---: |
| Single | 62/62 | 38.67 | 93/95 | 36.85 |
| Direct message | 62/62 | 51.38 | 93/95 | 62.32 |
| Activity notices | 62/62 | 41.65 | 93/95 | 51.84 |
| Version and acknowledgment | 62/62 | 69.53 | 93/95 | 61.22 |

- **Lite 23262** used 1,968 files. The starting snapshot failed test_issue_14941. The reference passed. All four candidates fixed the one-element tuple. None of the agents ran the public command after its final edit. Independent replays confirmed correctness on the selected tests.
- **Verified 20438** used 1,830 files. The starting failures were test_Eq and test_issue_19378. The reference touched three implementation files. The candidates changed one or two files, retained all 93 baseline passes and left both required failures unresolved. Counting passed test functions would mask a completely unresolved issue.
- **Coordination fidelity** was limited. All six paired runs used two thread_spawn calls and a consumer wait. None used the requested thread_swarm. Only the parent sent native messages. Treat the mode labels as assigned instructions. They do not identify a causal effect of worker-to-worker messages.
- **Versioned diagnosis** reached publish, consume and acknowledgment of revision 1 on both issues. All four successful edit calls under this mode carried the acknowledged revision. This verifies ordering for those edits. It cannot show that the diagnosis was correct, and the two real runs never needed revision 2. Revision invalidation was exercised separately in a scripted check and eight unit controls.

## Next experiment

Allow a user-issue reproduction step in the network-blocked agent sandbox, separate from the unseen benchmark patch. Require the failing behavior before editing, then rerun the same reproduction after the final edit. Keep the independent grader unchanged. Record whether a worker actually sent a message to its peer before comparing the communication policies. Test repeated runs across the 14 candidate multi-file issues from Django, SymPy and Sphinx after validating each environment. Include equivalent single-agent controls. Do not tune on the two pilot tasks and reuse them as a held-out sample.

## Audit

The API gateway recorded 145 HTTP 200 requests and USD 0.05691757 estimated usage. Daytona credits are separate. The release audit found zero remaining environments across 24 labels including both failed environment setups. The scoped audit and table generator are in report16.py. The harness integration lives in pilot16.py and handoff16.py. No production code changed.
