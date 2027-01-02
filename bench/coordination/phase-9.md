# Phase IX · When should pib delegate?

**Use a single session by default on this workload.** Across 72 assignments all four policies reached the same acceptance rate. Each of the 18 times Sonnet could choose, it completed the change itself. This measures the effect of giving the conductor discretion on these briefs. It provides no evidence of a benefit from automatic delegation.

| Policy | Accepted | Median end to end | Model USD | USD per pass |
| --- | ---: | ---: | ---: | ---: |
| Auto, always chose solo | 18/18 | 39.0 s | 1.145 | 0.064 |
| Solo Sonnet high | 18/18 | 42.5 s | 1.280 | 0.071 |
| Sonnet + two Haiku low, mail | 18/18 | 92.5 s | 1.549 | 0.086 |
| Sonnet + two Haiku low, Pool available | 18/18 | 94.8 s | 1.512 | 0.084 |

Auto finished sooner in 14 of 18 matched comparisons against solo, using the same model without workers. Prompt wording, scheduling and request variability could explain the difference. Pool finished sooner than mail in 6 of 18 pairs and sooner than solo in none. These timings include sandbox setup, integration, release and grading. Model estimates exclude hosting. A separate controlled experiment would be needed to attribute latency to the models or the sandbox lifecycle.

## What the teams accomplished

- Both fixed teams used both workers and the conductor integrated the results in all 36 assignments. All 12 intentionally overlapping submissions generated a conflict and passed after reconciliation. The integration tool kept competing files separate and returned both candidate texts for explicit resolution.
- Pool delivered a matching version in 18/18 trials, including v2 in all 12 revision trials. Worker A also used direct mail in 8 of 18 Pool runs. A receipt establishes delivery only. The direct-mail policy solved all 12 revised tasks as well.
- The 72 primary runs used 144 isolated leases. The gateway recorded 833 successful HTTP responses and no HTTP errors. The primary model estimate is USD 5.485870.

## Comparison with phase VIII

Both phases used identical Blood source fingerprints and package seed trees. On the base subset, Solo, Mail and Pool each passed 6/6. In phase VIII those arms had 6/6, 5/6 and 6/6 respectively under the alias-aware rule. The one remaining rejected mixed-mail trial in VIII was a competing edit with a functional final patch. IX permits explicit reconciliation. We cannot assign the difference to agent performance.

The other 48 primary trials exercise new versions and file overlap. Only three package families recur, with two trials per condition. The all-pass result limits how much these tests can tell us about relative quality. Each revision was small, and the conductor could repair worker errors. Keep the conflict review and version delivery features experimental. A stronger benchmark would require independent evidence from different workers and a later change invalidating an already implemented interface.

## Exploratory worker selection

With delegation required, the nine follow-up trials passed all checks. Sonnet chose Haiku for all 18 workers. It selected high effort for 1/6 workers on base tasks, 5/6 on contract changes and 4/6 on overlaps. Four teams mixed levels. None required an expensive Sonnet worker. This demonstrates role-level configuration at launch. It does not show a benefit from effort escalation. The median was 110.0 s and the model estimate USD 0.847. See the separate ledger summary.

## Reconciliation

Across both blocks the gateway recorded 1,035 HTTP 200 responses. Estimated model cost was USD 6.332779 of USD 16. No additional calls were made to exhaust the balance. The controller recorded 171 leases in 81 trials. A follow-up provider query found no active leases for these run tags. All 81 retained final patches reconstructed the exact submitted Git tree. Verification
