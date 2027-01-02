# Phase XIX · Solo agents and model teams on Mistral

**Start focused repairs with Mistral 5 Flash alone. Retain DeepSeek V4.1 Flash as an escalation candidate.** GLM research followed by DeepSeek implementation tied two DeepSeek sessions on native pib at five solves from six tasks. A mixed pair gained one solve over the matched solo writers across 18 native comparisons. Vibe showed two gains and two losses. These results do not support automatically paying for another agent on every task. A conditional escalation policy still needs its own test.

## Results

Six real issues from Django, SymPy and Sphinx, ten configurations per issue and two execution routes. Each configuration ran once. The same named tests were applied to each scoped patch in a fresh Daytona environment. The 12 original and reference controls passed. This is a selected, adapted SWE-bench Verified subset. It is not a leaderboard score.

| Researchers → writer | Native solves | Native median s | Native API estimate | Vibe solves | Vibe passing patches |
| --- | ---: | ---: | ---: | ---: | ---: |
| Mistral 5 Flash | 4/6 | 71.4 | $0.48 | 4/6 | 4/6 |
| DeepSeek V4.1 Flash | 4/6 | 164.6 | $1.48 | 3/6 | 4/6 |
| GLM 5.3 Flash | 2/6 | 84.9 | $0.19 | 2/6 | 2/6 |
| Mistral → Mistral | 3/6 | 100.4 | $0.76 | 3/6 | 3/6 |
| DeepSeek → DeepSeek | 5/6 | 186.1 | $1.49 | 3/6 | 4/6 |
| GLM → GLM | 3/6 | 39.4 | $0.08 | 1/6 | 2/6 |
| DeepSeek → Mistral | 4/6 | 93.0 | $0.45 | 4/6 | 4/6 |
| GLM → DeepSeek | 5/6 | 149.9 | $1.54 | 3/6 | 3/6 |
| Mistral → GLM | 2/6 | 67.8 | $0.13 | 2/6 | 2/6 |
| DeepSeek and GLM → Mistral | 4/6 | 98.3 | $0.72 | 3/6 | 3/6 |

- **Native pib** solved 36/60, with 57 graded patches. Median duration was 93.0 seconds. The only additional solve for mixed pairs over matched solo writers was sphinx-10673, where GLM assisted DeepSeek. Adding GLM to the DeepSeek → Mistral team changed zero verdicts in six comparisons.
- **Vibe CLI** solved 28/60 end to end. It produced 31 passing patches among 54 graded candidates. Three correct patches reached the turn cap. Seven Vibe writers hit the turn cap and one was interrupted. Median duration was 104.8 seconds. Subscription cost accounting differs from API billing.
- **Matched clients** favored native pib in 12 cases and Vibe in four, with 44 ties. The clients differ in system prompts, reasoning controls, tools, token budgets, time limits and Mistral aliases. There is no isolated causal estimate of the client or model effect.
- **Handoffs** delivered 47 of 48 requested notes on native pib and 46 of 48 on Vibe. One native GLM pair and two Vibe trios lacked a required publication. These blocked runs count as failures. No configuration solved sympy-20438. Six distinct issues and one sample per configuration give little evidence about generalization.

## What was consolidated

Blood owns publication, closure, cancellation, per-reader receipts, revision invalidation, the writer gate, filtered Watch summaries and recording/replaying operation outcomes. The host bridge supplies identities, locking, wakeups and transport. A private journal replaces the earlier SQLite reducer state. The isolated patch leaves main unchanged and includes the overlapping-wait guard. The Daytona regression lab checked two producers and 32 readers, rejection of stale acknowledgements, replay after restart, uncertain effects and the native wait scenarios. These were scripted checks, not 32 paid workers.

The matrix used a fixed controller for both clients. Native pib ran each assigned API session. Vibe ran each assigned CLI session through a restricted MCP bridge. With two researchers they ran concurrently. The implementation session started only when the controller had received and acknowledged all notes. The study did not test autonomous swarm selection, natural model acknowledgement, cross-host coordination or an interactive UI. Replay needs a retained operation identity and cannot guarantee exactly-once effects across fresh model calls.

## Integrity and spend

- The eight calibration attempts and three alias probes are separate. One Vibe launch failed authentication before model usage or tools were recorded. Its record was preserved and that cell alone was replaced. Probe, calibration and main logs remain available. No model miss was rerolled in the primary matrix.
- In the native GLM → DeepSeek attempt on django-13121 a grep continued after the client stopped listening. We stopped that exact remote operation after the writer had finished. The exported patch matched a separate read-only copy byte for byte and passed 169 checks. Its elapsed time includes delayed bridge shutdown. Future runs should propagate disconnects to the adapter.
- Native estimates total **$7.3278** for the matrix plus **$0.4026** for calibration. This includes $0.1709 of retained reservations across four API requests without final usage. Vibe exports reported $0 for the 106 primary CLI sessions, with 33,624,369 cumulative tokens including repeated context. This does not establish a free quota or the remaining balance. Daytona spend is separate.
- The audit reconciled 107 native and 106 Vibe sessions using gateway model records per assignment and active CLI aliases respectively. It checked 84 coordination journals and 246 completed edit receipts, with zero unresolved effects. All 256 observed Daytona labels were closed. The panel passed 480 programmatic selection checks. The source and result files remain local.

## Next decision

Before adding larger groups, repeat a predeclared Mistral-only baseline and GLM → DeepSeek fallback on new, separable tasks. Compare with DeepSeek → DeepSeek and a single session at the same total budget. Test recovery of a missing publication and export at client termination separately. Preserve independent verification even when the writer exits early.
