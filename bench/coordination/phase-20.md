# Phase 20 · When should pib delegate?

**Keep Mistral solo as the default on native pib.** It solved the same number of tasks as DeepSeek solo with about half the estimated API spend. Neither adaptive policy gained a single native solve over Mistral in a paired comparison. Vibe gained one solve with model-directed delegation, at a median paired increase of 47.7 seconds. With nine tasks and one draw per configuration, that is a lead for further experiments.

## Outcomes

Nine new SWE-bench Verified issues across Django, Sphinx and SymPy. Reference fixes touched 2–4 implementation files and changed 34–130 lines. All nine final red and green controls passed. This selected sample uses an adapted grader. It cannot support a leaderboard claim. Each cell below covers the same nine issues.

| Strategy | Native solves | Native median s | Native USD incl. reserves | Vibe solves | Vibe median s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Mistral 5 Flash | 6 | 68.7 | 0.91 | 4 | 59.4 |
| DeepSeek V4.1 Flash | 6 | 84.7 | 1.83 | 3 | 120.0 |
| DeepSeek research → Mistral | 5 | 78.1 | 0.98 | 5 | 100.7 |
| Mistral chooses after inspection | 4 | 66.3 | 0.80 | 5 | 132.4 |
| Exploratory threshold of ten inspections | 5 | 104.0 | 1.24 | 4 | 119.8 |

The first four rows form the 72-run primary experiment. The last 18 runs were added after the first five adaptive choices were solo. Keep the extension separate when interpreting results. Of 90 assignments, 86 produced graded patches, 48 passed and 47 also finished normally. A DeepSeek Vibe patch for SymPy 13877 passed after the writer hit its turn limit. Four missing patches count as failures.

## What helped

- Mistral chose to work alone 14 times. It requested DeepSeek four times, never GLM. All four responses were acknowledged, and one of those tasks passed. Harder cases may attract delegation, so the conditional success rate cannot measure a specialist's benefit.
- On Sphinx 8548, Vibe solved the issue with both fixed and discretionary assistance where both solo runs failed. The threshold policy still failed. Native Mistral and DeepSeek each solved it alone.
- The threshold requested assistance 17 times in 18 runs, including all nine native tasks. It lost one native solve against Mistral alone. On Vibe it gained Django 16560 and lost Django 11885. The number of reads was a poor discriminator in this sample.
- Both four-file issues defeated every configuration. All ten Django 15629 patches missed foreign key propagation when an existing primary key's collation changes. Django 16263 exposed unused annotation handling, and all five native writers reached their deadline. Longer time budgets and semantic coverage are confounded there.

## Next experiment

Test a second pass triggered by concrete evidence. For migrations, have the writer demonstrate both object creation and later alteration. For query rewrites, compare generated SQL with and without a dependent annotation. If a public reproduction still fails or a relevant path has no check, give a reviewer the failing output and current diff. Compare against an equally budgeted solo retry and a longer solo run on fresh issues. Keep grader tests hidden. Repeat with multiple seeds before changing the default.

## Execution and cost

The experimental controller coordinates separate native pib sessions or separate Vibe sessions through MCP. Blood records the dependency handoff. A single writer owns edits. The research code is outside production src/. The run used main 4180ea4 and Daytona for project tools and grading.

- Verified model identities for 64 native and 65 Vibe sessions. Of 39 research sessions, 38 published and all 38 were acknowledged. One Vibe helper hit its turn limit before publishing and the writer continued independently. All 67 recorded effects completed.
- Five native writer timeouts, six Vibe turn limits across writers and helpers, and one interrupted Vibe session were retained. The final native timeout coincided with an SSL write error in the local gateway. Its patch was independently graded and failed one named test. No pre-inference exclusions or model reruns.
- Metered token estimates total $5.55. Twelve unmatched reservations bring the conservative ledger to $5.76, including $4.53 primary and $1.24 exploratory before rounding differences. This is not a billing statement. Vibe reported $0 incremental charges. Subscription and Daytona costs are outside the API estimate.
- 198 distinct Daytona labels checked after release, covering 90 assignments, 86 patch checks and 22 control attempts. None remained active. Removed the 2.25 GiB temporary staging tree including session data and ephemeral certificates. Retained the research scripts, metrics, checks and patches for offline review.
