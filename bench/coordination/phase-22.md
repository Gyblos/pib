# Phase 22 · pib and River Pilot on Daytona

Both native Linux clients used Haiku 5.5, requested low effort, an 8,192-token response ceiling and a separate, offline checkout per attempt. The same relay metered the API. Each first attempt counts even when no patch was returned. A clean pass requires a green patch and exit 0.

## Decision

Keep one lead as the default. Prioritize testing the single-delegate workflow on previously unseen issues. On the four Verified issues, pib solo won 2/4 versus River solo 1/4. With one requested child River passed 3/4, pib 0/4. Both two-child policies scored 0/4. For the five- and six-module requests both clients passed all six assignments. A repeated template across many files is not equivalent to a difficult bug.

One of River’s three green delegated Verified patches was accompanied by a question rather than autonomous completion (14631). On 16560 River's delegated patch covered equality and representation of violation error codes. On 11885 pib Team reverted its changes after discrepancies in query counts. All six variants failed 15629. Preserve these as diagnostic cases, but select fresh issues before assessing an improvement.

The data cannot identify which internal mechanism caused the gap. A useful follow-up is to require a reproduction and an explicit list of affected callers before the lead edits. Compare this with the existing handoff on repeated blind tasks using the same model budget.

## By client and instruction

| Client | Policy | Green | Clean pass | Median client s | API USD | Tool requests |
|---|---|---:|---:|---:|---:|---:|
| pib | solo | 5/7 | 5/7 | 26.7 | 0.0332 | 44 |
| pib | delegate | 3/7 | 3/7 | 47.5 | 0.0670 | 117 |
| pib | team | 3/7 | 3/7 | 87.3 | 0.1021 | 224 |
| pib | all | 11/21 | 11/21 | 60.2 | 0.2023 | 385 |
| river | solo | 4/7 | 4/7 | 52.8 | 0.0662 | 50 |
| river | delegate | 6/7 | 5/7 | 103.0 | 0.1493 | 154 |
| river | team | 3/7 | 3/7 | 112.6 | 0.2031 | 217 |
| river | all | 13/21 | 12/21 | 89.7 | 0.4186 | 421 |

## Paired outcomes

| Group | pib | River | Both pass | pib only | River only | Neither |
|---|---:|---:|---:|---:|---:|---:|
| Verified | 2/12 | 4/12 | 1 | 1 | 3 | 7 |
| 5-6 modules | 6/6 | 6/6 | 6 | 0 | 0 | 0 |
| 15 modules | 3/3 | 3/3 | 3 | 0 | 0 | 0 |
| All | 11/21 | 13/21 | 10 | 1 | 3 | 7 |

## Per task

| Task | pib solo | River solo | pib delegate | River delegate | pib team | River team |
|---|---|---|---|---|---|---|
| custom-django-10 | pass | pass | pass | pass | pass | pass |
| custom-django-11 | pass | pass | pass | pass | pass | pass |
| custom-django-12 | pass | pass | pass | pass | pass | pass |
| django__django-11885 | pass | pass | fail | pass | no patch | fail |
| django__django-14631 | pass | fail | fail | pass (2) | fail | fail |
| django__django-15629 | fail | fail | fail | fail | fail | fail |
| django__django-16560 | fail | fail | fail | pass | fail | fail |

## Client behavior

* pib: exits {'0': 21}. 284 model requests. 0 green patches without a clean exit.
* river: exits {'0': 20, '2': 1}. 389 model requests. 1 green patches without a clean exit.

A River exit of 2 indicates human input was required. The benchmark did not answer questions or approvals. A CLI exit alone cannot verify a solution.

### Disconnect fixture

Foreground client killed during a scripted response. Columns indicate whether the next model request contained the earlier completed prompt, the interrupted question and its delayed answer. River retained its daemon. A negative result concerns the context passed to the model, not the contents of all files on disk.

| Client | Scenario | Earlier prompt | Interrupted question | Delayed answer |
|---|---|---|---|---|
| pib | First turn | - | False | False |
| river | First turn | - | True | True |
| pib | Existing conversation | True | True | False |
| river | Existing conversation | True | True | True |

Gateway estimate: USD 0.6209 across 673 requests. Daytona credit use is separate.

## Interpretation limits

The four Django issues come from SWE-bench Verified. We applied its test patches and checked named failures and regressions in a fresh environment. This is a custom subset runner. The three synthetic features use the same upstream base. Multiple policies on one issue are correlated. The 15-module task measures repetitive cross-file integration, not open-ended multi-repository engineering.

Teams were prompted to coordinate. Spawn requests are attempts, not proof of completed child work. River may retire threads before the final list. Blank action fields indicate unavailable metadata. Different built-in system prompts, runtime defaults, and tool interfaces remain part of the treatment. Client wall time includes relay and startup overhead.
