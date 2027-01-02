# Phase VII · When does teamwork pay off?

**Choose Single by default for small Python changes.** It was fastest and least expensive. Hierarchical achieved the highest assigned success count, two more than Single. One of those 34 successes lacked the expected nested delegation. Neither swarm strategy increased the total number of accepted changes relative to Single. The tasks are too small and the sample too narrow to infer a universal policy.

## Results

The independent evaluator accepted **192/216 (88.9%)**. Requiring both an accepted result and the expected role evidence leaves **191/216**. Each strategy attempted the same 12 tasks three times on Claude Haiku 5.5 at low effort with an 8,192-token reply limit. Fourteen of 72 task–strategy combinations produced different verdicts across repetitions.

| Assigned strategy | Accepted | Accepted with role evidence | Median pib s | Median end-to-end s | Estimated USD | USD per accepted change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Single | 32/36 | 32 | 14.4 | 35.0 | 0.0737 | 0.00230 |
| Delegate | 32/36 | 32 | 19.3 | 41.3 | 0.1018 | 0.00318 |
| Reviewer | 33/36 | 33 | 25.9 | 45.5 | 0.1421 | 0.00431 |
| Swarm | 31/36 | 31 | 25.7 | 47.7 | 0.1511 | 0.00488 |
| Collaborative | 30/36 | 30 | 29.8 | 48.7 | 0.1729 | 0.00576 |
| Hierarchical | 34/36 | 33 | 28.6 | 49.8 | 0.1547 | 0.00455 |

Times include retries. End-to-end time also includes setup, waiting for provisioning capacity within the active batch, teardown and grading. Costs include unsuccessful attempts. The model gateway estimated **USD 0.796382** for 13,195,587 tokens including cache and 2,309 requests. Combined with the preceding phase the model estimate is USD 0.923036. These are local estimates, excluding Daytona compute and unrelated account usage. All 216 trial environments confirmed release.

## Results by task family

Each cell counts accepted changes out of nine attempts across three tasks.

| Family | Single | Delegate | Reviewer | Swarm | Collaborative | Hierarchical |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Historical localized fixes | 6 | 7 | 6 | 4 | 5 | 8 |
| Independent edits | 9 | 9 | 9 | 9 | 9 | 9 |
| Linked changes | 9 | 7 | 9 | 9 | 7 | 8 |
| Shared refactors | 8 | 9 | 9 | 9 | 9 | 9 |

The nine controlled tasks have targeted checks and high pass rates. All 54 independent-edit attempts passed, even though this was the natural case for parallel work. Single took 12.1 seconds at the median on those tasks versus 16.9 for Swarm. On linked changes the Swarm median rose to 78.9 seconds. Some workers waited for files with shell sleeps. These results apply to one shared directory and small changes. They do not assess merging parallel worktrees.

## What changed versus Single?

Matched on task and repetition. A win means the alternative passed while Single did not. Only pairs with two accepted solutions enter the final column.

| Alternative | Wins | Losses | Ties | Faster among paired successes |
| --- | ---: | ---: | ---: | ---: |
| Delegate | 2 | 2 | 32 | 6/30 |
| Reviewer | 2 | 1 | 33 | 3/31 |
| Swarm | 2 | 3 | 31 | 2/29 |
| Collaborative | 3 | 5 | 28 | 1/27 |
| Hierarchical | 3 | 1 | 32 | 3/31 |

The hierarchical advantage comes from three matching rounds (ANSI extraction, Click environment and short help) offset by one loss on lazy chunks. The ANSI result is sensitive to the verifier, and the environment result involved a timeout for Single. The four discordant pairs do not establish a reliable general advantage. Matching repetitions controls task mix, not stochastic sampling or provider load.

## Failure review

- **16 private-test failures.** Twelve concern short help in Click. Three concern the zero-size behavior of the iterator helper. One concerns the ANSI wiring test. The original primary score remains unchanged.
- **Six timeouts**, all on the Click environment task. Workers sometimes ran a broader suite that depended on uninstalled package metadata, then tried other long commands. The CLI had a 230-second deadline. The missing snapshots cannot be graded retroactively.
- **Two scope rejections** for Python bytecode files alongside source edits. The assigned source-only policy was strict. There is no evidence that either patch would have passed if the bytecode had been ignored.
- **Five attempts lacked the expected role sequence.** Four failed or timed out. The successful exception was chunks-hierarchical-1. Tool events are a proxy for role activity. They cannot establish how useful an agent's feedback was.
- **72 API schema rejections**, one on every Swarm and Collaborative trial. The gateway recorded 2,237 HTTP 200 responses. pib retried after strict-schema rejection. This is a systematic confound for latency and an actionable harness issue. The 2,117 remote tool operations included 88 error results. No response hit the output cap.
- Of 210 normally completed CLI processes, every one returned zero. Eighteen of these still failed grading or scope checks. Keep a separate acceptance status in the product.

## Robustness and next work

The frozen test doubles for ANSI, display width and extras could reject keyword arguments even when the helper satisfied the stated interface. Reference probes reproduce this. The exact failed ANSI patch was not retained, so its verdict is uncertain. Removing these three entire tasks yields 24/27 each for Single, Delegate and Reviewer, 22/27 each for Swarm and Collaborative, and 25/27 for Hierarchical. Removing the ambiguous chunks task as well yields 21, 22, 21, 19, 20 and 23 successes respectively, each out of 24. These are exploratory comparisons.

1. Reduce union-heavy tool schemas and verify zero provider rejections without removing validation.
2. Give workers a reproducible test command with installed dependencies. Distinguish optional full-suite failures, stale checks, deadline expiry and verified completion. Ignore known build artifacts before assessing scope in the next protocol.
3. Correct the test doubles and clarify zero-size behavior. Retain failed candidate patches for regrading under a bounded retention policy.
4. Test larger cross-module changes with competing edits, explicit contracts and integration checks. Keep the current default until the time or quality benefit repeats on fresh tasks.
