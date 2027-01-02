# Phase XVII · When should pib delegate a repair?

**Default to one implementer for focused repairs.** In the primary sample, a single session without a mandatory reproduction solved the most assignments and had the lowest median duration. Give the Conductor a way to commission a genuinely independent check when needed. Acknowledging a diagnosis worked mechanically, but did not establish that the diagnosis was right.

## What ran

The native pib binary at `85cabe51` used two API routes, Claude Haiku 5.5 and Mistral 5 Flash, at requested low effort. No Claude Code or Vibe CLI was involved. The host ran pib and the gateways. All repository work and test execution used Daytona. Each exported patch was tested in a fresh sandbox. This is an adapted subset of SWE-bench Verified, with a custom grader and one public test command per issue. It cannot be compared directly to official leaderboard scores.

There were 14 Django, SymPy and Sphinx issues, four configurations, two models and three repetitions. The reference patch passed on every issue. Two Django baselines differed from the published failures and account for 48 supplementary assignments. Of all 336 attempts, 310 produced independently graded patches and 92 solved their issue. The remaining 26 count as failures. The primary comparison below covers 12 issues and 288 attempts. The 72 attempts per row are repeated measurements of those same issues.

| Configuration | Solved | Rate | Median seconds | API estimate |
| --- | ---: | ---: | ---: | ---: |
| Single | 23/72 | 31.9% | 50.0 | $3.95 |
| Single with required reproduction | 20/72 | 27.8% | 66.4 | $3.72 |
| Diagnosis and implementation pair | 17/72 | 23.6% | 82.4 | $5.78 |
| Pair with required reproduction | 19/72 | 26.4% | 107.2 | $6.65 |

- Delegation gained two solves and lost nine across 144 matched comparisons. The other 133 tied. It improved the aggregate result on one issue and hurt four. Median elapsed time increased by 31.4 seconds among timed pairs. The total metered difference was +$4.77.
- Requiring reproduction gained five solves and lost six. Median elapsed time increased by 16.5 seconds. The difference in success was small and changed direction between single and paired modes.
- Haiku solved 33/144 for $1.03, with a 51.2 s median. Flash solved 46/144 for $19.08, with a 107.9 s median. These are route-level observations, with different caching, pricing, tool loops and sampling. No mixed-model escalation policy was tested.
- Six primary issues had zero solutions. Two issues accounted for 47 of 79 successes. Removing the previously used SymPy issue leaves the same 79 successes across 264 attempts. This small, selected sample cannot determine a generally optimal architecture.

## Why an independent check matters

Of 109 graded attempts that turned a failing agent-written example green, only 33 solved the issue. Even when both that example and the public command passed, 54 of 80 failed independent evaluation. Haiku solved 10/39 of those double passes and Flash solved 16/41. These conditional counts describe selection, not the effect of requiring reproduction.

For example, on sympy__sympy-20438 all 12 required reproductions passed on replay. None of the 24 attempts solved it. In one patch, the public run reported 95 passes and four expected failures. The fresh grader found failures in test_Eq and test_issue_19378. A passing local example is useful debugging evidence. It is insufficient as a completion criterion.

## Execution integrity

Seven Flash assignments hit the 360 second timeout. One further Flash session wrote malformed tool arguments into its trace. The batch exited with a parsing error. We recovered the 36 recorded tool results directly from that session and graded its original patch without resampling. Its exit status and elapsed time are unknown. It is the failed SymPy example above. Timings omit missing durations and exclude provisioning and independent grading.

The main matrix was metered at $21.9211, including $1.2233 on Anthropic and $20.6978 on Mistral. Mistral reported usage for 5,114 of 5,128 requests. The meter kept $0.2794 in reservations for the remaining 14. This is an estimate under the local rate table, not an invoice. Daytona credits are separate.

## What the workers actually did

A pair had a coordinating main session and two roles. The first worker published a diagnosis and the second acknowledged the revision before editing the same workspace. Of 144 primary pairs, 142 had two active workers and 141 had at least one successful edit with the revision acknowledged for every successful edit.

**Correction to the earlier interpretation.** The prose instruction to use thread_swarm did not expose it in any of the 1,753 recorded Haiku requests in paired modes. Across both providers the main matrix recorded 333 thread_spawn results and zero thread_swarm results. Flash's meter does not record its tool menu. A missing call cannot be interpreted as a model rejecting an available swarm. The native order check requires a recognized order. We therefore ran a separate follow-up using the prefix `swarm it 2 `.

## Explicit swarm follow-up

One Haiku run per pair mode per primary issue, 24 assignments total, cost $0.1873. The tool appeared in all 24 and was requested in all 24, with 25 requests because one session asked twice. In 23 assignments at least one successful result returned. Two workers completed repository operations in 22, a revision was acknowledged in 22, 21 made an edit, 20 exported a graded patch and four solved the issue. Each mode solved 2/12. This diagnostic has one repetition and one provider. It does not estimate a reliable difference from ordinary threads.

Two coordination failures deserve deterministic tests before another paid trial.

1. **Waiting for a diagnosis.** On django__django-13195 and django__django-11734 the implementer made nine and six unsuccessful consumption attempts respectively. Its last attempt preceded publication by 2.071 s and 30.008 s. Neither produced a patch. Have the harness wait for a particular revision, wake the recipient on publication and return a distinct timeout or producer failure. Test publication before and after subscription, duplicates and cancellation.
2. **Finishing the parent.** On sympy__sympy-20438 the parent requested thread_swarm and thread_wait in one turn. Both workers recorded their final stop within 47 seconds of the session start, but the parent had no swarm result at the 360 second timeout. The patch was never exported. Reproduce the combined request with a scripted provider and compare it with serial calls. This trace establishes timing, not a root cause.

## Decision and next experiment

Keep a single implementer as the default. Let the Conductor request a separate verifier with an independent test plan when a repair affects several behaviors. First test the two coordination cases above without model spend. Then compare single, ordinary pair, explicit swarm and implementer plus independent verifier on new issues, with both providers, equal per-issue budgets and predeclared grading rules. Include work with separable subtasks before judging parallelism. Track task completion, elapsed time, cost, blocked handoffs and false confidence separately.

The total metered API estimate was **$22.1084**. The final audit reconciled all 336 matrix assignments and 24 order checks and verified the absence of active Daytona leases under all 758 observed run labels, including controls and grading attempts.
