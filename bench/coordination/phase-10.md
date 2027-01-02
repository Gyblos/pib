# Phase X · Comparing two agent systems on the same work

**Use native pib with Anthropic for cross-module orchestration today. Keep Vibe as an optional provider for focused edits.** On 363 matched assignments the native path completed 333 (91.7%) and Vibe completed 183 (50.4%). Every assignment on both sides used project tools. The difference reflects two entire systems, including different limits, models, delegation mechanics and permission handling. It does not measure the intrinsic quality of either model family.

## Results

The primary rule requires a successful main process and a passing patch. The patch-only columns ignore main process failures, preserving the same tests. The denominators are per provider.

| Original assignments | Pairs | Anthropic accepted | Vibe accepted | Anthropic green patches | Vibe green patches |
| --- | ---: | ---: | ---: | ---: | ---: |
| VI · historical fixes | 24 | 16 | 16 | 16 | 20 |
| VI · short help sensitivity | 6 | 3 | 1 | 3 | 3 |
| VII · six policies | 216 | 197 | 161 | 200 | 178 |
| VIII · cross-module changes | 36 | 36 | 5 | 36 | 9 |
| IX · revisions and competing edits | 72 | 72 | 0 | 72 | 3 |
| IX · model selection | 9 | 9 | 0 | 9 | 0 |
| **Total** | **363** | **333** | **183** | **336** | **213** |

Both passed 174 pairs. Only Anthropic passed 159, only Vibe passed 9 and neither passed 21. Median total runtime was 64.3 seconds and 116.5 seconds respectively. Trials were concurrent and include infrastructure time. The historical Anthropic score was 323/363 under the original criteria. The rerun includes changes in validation, integration and scheduling, so the difference cannot be attributed to a single fix.

## When did workers help?

Phase VII has the broadest repeated policy comparison. Each cell includes 12 tasks repeated three times.

| Policy | Anthropic / 36 | Vibe / 36 |
| --- | ---: | ---: |
| Single | 34 | 25 |
| Delegate | 34 | 30 |
| Reviewer | 33 | 25 |
| Swarm | 32 | 28 |
| Collaborative | 34 | 29 |
| Hierarchical | 30 | 24 |

Delegating to one worker is worth testing on more Vibe tasks. Its five extra successes over single are concentrated in a small set of repeated tasks. For native pib, single tied the best success count. No evidence here supports forcing swarms on every task. In VIII, 24 Anthropic assignments and 13 Vibe assignments showed worker workspace activity. In IX's nine required teams with model choice, the counts were nine and six. Use observed roles to interpret assigned strategies.

## Why the integration gap is large

All 72 Vibe main IX assignments had an interrupted session. Three still produced green patches. Across all blocks 30 Vibe green patches ended in a CLI failure and three Anthropic green patches ended in a timeout. The 144 Vibe main CLI failures include several causes. The interruption label alone cannot tell whether cumulative token limits, time, provider access or other tool problems ended a session. One closed loopback response produced a broken pipe. One exploratory attempt reported expired Vibe sign-in and the next independent CLI probe worked. The study made no account changes.

An exploratory comparison repeated the six IX first-block revision tasks with 12 tests each. The original Large trials produced zero green patches. With Flash as conductor, five patches passed and one main session finished successfully with a passing patch. Large without the cumulative token guard produced one passing patch and one accepted session. Five main sessions in that last control reached the deadline. A separate Click overlap retry also ran out of time after both workers finished. The evidence favors reducing context and tool overhead and testing Flash again. It does not justify blaming a single limit or a specific model. The 14 exploratory executions are excluded from the primary score.

## Source revision

The benchmark compiled base 172e76b with the recorded local overlays. During the run the shared checkout advanced to bde435b. These scores describe the pinned build. The source fingerprints document the difference. The current checkout has not been benchmarked here.

## Verification and costs

- The retained-source check reproduced 737 of 740 complete Git trees. The patch exporter excludes caches and keeps only permitted source diffs. Three exact tree mismatches remained unexplained. Regrading all three source patches reproduced the original verdicts. Seven Vibe VII failures passed the alias-aware, keyword-compatible wiring checks. If only those are corrected, Vibe moves to 190/363 (52.3%) and 220 green patches. The main table remains frozen. Verification ledger
- The model gateway recorded 4,094 Anthropic requests, 4,092 HTTP 200 and two HTTP 502. Estimated spend was USD 9.709994 of USD 12. The Vibe main matrix used 798 CLI sessions with zero reported incremental charge. The shared Pro gauge read 1% before and 5% near the end, with pay-as-you-go off. That is not a token-to-dollar conversion or an API balance. Daytona credits are separate.
- The main trials recorded 970 leases. Including diagnostics the total was 998. Releases were confirmed and provider checks for the 740 trial tags found no active sandboxes. The runs used 16 fixture groups, not 363 independent projects. Results are suitable for selecting defaults to validate on new tasks.

## Implications for pib

1. Keep the conductor, thread lifecycle, permissions and acceptance state in the hub. Expose project selection on the left, the conductor in the center and a right-hand thread list with expandable detail. Show worker ownership, last check, pending approval and integration status separately.
2. T3 already has an experimental server-side Captain and durable workflows. Pulse adds comparison, review and handover actions. Borrow the interaction patterns and keep verification independently observable. Pinned implementation review
3. Provide Vibe through an authenticated external-agent integration with capability discovery. Separate provider quota, model estimates and sandbox cost. Compare Mistral via its separately credentialed API in the native loop before making claims about the model itself. Vibe audit
4. Prioritize concise tool results, resumable integration and a durable worker handoff. Test on new repositories where required information is distributed and specialists can uncover facts the conductor cannot infer from the prompt.
