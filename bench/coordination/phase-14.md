# Phase XIV · Four coding systems on twelve matched tasks

**Use native pib with Haiku as the low-cost baseline for the next coordination study. Keep Claude Code as a reference and Mistral Flash as a second native arm.** Claude Code passed all twelve frozen tasks. The entire difference from native Haiku was one task. The sample cannot establish a stable ranking.

| System | Frozen pass | Median elapsed | Project operations | API meter |
| --- | ---: | ---: | ---: | ---: |
| Claude Code · Haiku 5.5 | 12/12 | 41.4 s | 115 | Team session |
| pib · Haiku 5.5 | 11/12 | 29.8 s | 98 | $0.0281 |
| pib · Mistral 5 Flash | 10/12 | 32.5 s | 139 | $0.1134 |
| Vibe CLI · Flash | 9/12 | 40.5 s | 138 | Subscription |

The tools ran in Daytona, the hidden checks in separate network-disabled Docker containers. All 48 primary sessions used project tools. One failed Claude login before any project activity was retried and excluded. All 49 attempts recorded release and a second Daytona lookup by run label found zero active instances. Public and hidden tests are limited to the selected scope. The tasks share a few libraries. There was one trial per task and route.

## Where the results differed

- **Click help** accounted for three failures. Only Claude Code handled all 36 help checks. Native Haiku missed six and the two Flash routes missed two each. Both Flash patches failed the lowercase-after-period cases.
- **Chunks** failed a lazy iteration and boundary test under Vibe. The frozen test covers zero-length reads, lazy consumption, invalid sizes and strict grouping.
- **Extras and ANSI** failed wiring checks under native Mistral and Vibe respectively. These checks replace real functions with stubs. A mismatch between a keyword in the implementation and a parameter in the stub can reject a valid call.

## Cost interpretation

The combined API meter was **$0.14151665** against $15 authorized. It covers 71 Anthropic requests and 86 Mistral reservations. One Mistral prefix request lacked a usage adjustment, leaving its $0.00451875 reservation in the total. Mistral input was priced without a cache discount. The Claude Code CLI reported $0.05496 of estimated usage across its twelve scored sessions. That figure is separate from the API meter. The login probe, plan quotas and Daytona credit use are outside the API estimate. No billing settings were changed. These measurements do not establish actual invoiced charges.

## What to test next

Keep the project tools and test oracle fixed. Pair native solo and delegated runs on multi-file tasks. Include a verifier for each external effect before introducing interrupted retries. The current runner disables native threads and built-in shell tools and routes project commands through the plugin. Phase XIII-B's native shell journal would not intercept those plugin calls. Add the equivalent operation ID and receipt boundary to the sandbox adapter before claiming recovery on real workloads.

## Independent replay

All 48 scoped patches reproduced the frozen verdicts. The exact Git tree matched in 47 cases. For native Haiku on ANSI, the reconstructed source passed all three checks under both graders, but the full tree hash differed for an undetermined reason. Only approved source diffs were retained.

Regrading the 24 eligible patches with the previously defined keyword and alias adjustments changed exactly two verdicts. Native Mistral on extras and Vibe on ANSI now pass. The sensitivity totals are Claude Code 12, native Haiku 11, native Flash 11 and Vibe 10 out of twelve each. Keep the original 42/48 and adjusted 44/48 separate.
