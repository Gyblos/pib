# Phase XV · When should pib delegate?

**Start with a single session on small changes. Give the Conductor the option to delegate when there is a concrete reason to split work.** Across 48 matched comparisons, delegation rescued two failures and lost two successes. The median paired cost in time was 15.2 seconds. A two-worker swarm gained two and lost three, adding 28.9 seconds. We have little evidence here for automatically spawning workers on routine tasks.

## Results

At [40da147](https://github.com/Gyblos/pib/tree/40da1472d08ae2769199c8d8c846b05763854efd) the four routes ran the same 12 tasks under six policies. All 288 sessions used project tools. Each assignment had its own Daytona project. 286 patches went to independent Daytona graders. Two submissions included out-of-scope files. All 12 unchanged seeds failed their tests and all 12 reference fixes passed.

| Route | Successful assignments | Passing patches | Median session | API meter |
| --- | ---: | ---: | ---: | ---: |
| Native pib + Haiku 5.5 | 68/72 | 68 | 29.9 s | $0.27155 |
| Claude Code + Haiku 5.5 | 61/72 | 61 | 53.6 s | Team plan |
| Native pib + Mistral 5 Flash | 57/72 | 57 | 37.3 s | $1.31824 |
| Vibe CLI + Flash | 49/72 | 60 | 87.6 s | Subscription |

The frozen result was **235/288**. The alternative grader raised it to 244. Twelve applied patches differed from the full snapshot tree. The exporter excludes Python and pytest cache paths. We cannot independently attribute every discrepancy to a particular cache file. Requiring full-tree identity drops the score to 224. The first-place route stays the same. Policy order changes, so the observed tie is sensitive to the criterion.

Vibe's main session reported interruption 14 times, including 11 passing patches. The specific causes are unresolved. On patch quality alone Vibe exceeded native Flash by three. With successful completion required, native Flash led Vibe by eight. A recovery path should verify a retained patch before deciding whether to repeat work. A passing patch alone cannot authorize an external action. Claude Code submitted an extra runs15.jsonl in two workspaces. Both failed scope checks. Their contents and origin were not established.

## What coordination accomplished

| Policy | Passed | Observed structure | Passed with structure | Median session |
| --- | ---: | ---: | ---: | ---: |
| Single | 41/48 | 48 | 41 | 26.6 s |
| Delegate | 41/48 | 48 | 41 | 45.3 s |
| Reviewer | 36/48 | 48 | 36 | 45.5 s |
| Swarm | 40/48 | 48 | 40 | 50.2 s |
| Collaborative | 37/48 | 31 | 21 | 65.3 s |
| Hierarchical | 40/48 | 48 | 40 | 54.5 s |

The collaborative policy exposed a coordination problem. All 48 assignments had two active workers. Only 31 showed the expected wait followed by project activity. Sixteen of the 37 successful assignments lacked that evidence. An explicit send appeared in 33 collaborative runs. No trace proves that a worker used the intended revision. The next experiment should require an acknowledged artifact revision and compare it to messages and passive notices.

The bridge attached activity to 586 tool replies across 240 multi-agent assignments. The recording shows requests, outcomes and notice references. It does not establish whether these notices improved results. The native 32-worker recovery study used simulated inference. Phase XV uses real inference with at most two workers per assignment and does not enable that experimental recovery implementation.

The 12 tasks span three libraries with one trial per cell. Click help and chunks account for 32 of 53 unsuccessful assignments. Several tasks passed under every policy. More varied work and repeated measurements are needed before recommending a stable ranking. CLI orchestration uses the benchmark coordinator, while API orchestration uses pib. Session time excludes provisioning and grading, so avoid direct comparison with phase XIV timings.

## Audit

The combined API meter was **$1.58979086 of $14**. The Anthropic ledger recorded 763 HTTP 200 responses and one 502. Mistral retained one unmatched reservation across 1,045 requests. Claude Code reported $0.63785 of estimated plan usage, excluded from the API sum. The figures exclude subscription charges and Daytona credit use. No invoice balance was inferred.

The audit verified coverage, controls, accounting and zero active instances across 599 run labels. These cover 288 assignments, 286 grading jobs, 24 controls and one retried control setup. The raw attempts preserve provisional local grades from before the change to Daytona. Use only Daytona evidence for grading, plus control outcomes, release records and patches. The report generator joins by attempt tag. The panel's rendering logic was exercised for every assignment and all four tabs with a simulated DOM.
