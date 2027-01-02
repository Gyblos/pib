# Phase 21 | Native pib on Daytona

Revision `4704343b7f1e86c265c2e6af0886bb3df276a286`. 124/124 primary assignments. Each assignment has one vote. Only an independently green patch counts. A failed process can leave a passing patch. A missing patch counts as a delivery failure. Transport retries are separate.

## Decision

Keep one writer by default. In the matched Haiku and Mistral runs, solo, adaptive and mixed each passed 8/12 with median client times of 34, 40 and 96 seconds. The adaptive lead used a child only once. The four multi-writer attempts passed but took 1.6–2.3 times as long as their passing solo counterparts. Tools share a checkout and repository operations are serialized, which limits this comparison.

Native pib delivered 26/64 on B and 36/36 on C. External solo clients delivered 9/16 and 6/8. These totals weight the policies differently. Comparing only the 24 matched solo pairs, each side delivered 15 patches. Mistral Flash passed the same five of six tasks through either route. Django 15629 was the hardest case. Only Vibe with DeepSeek propagated the collation change and passed the full oracle, despite a turn limit exit.

The next useful test is a paired run on unfamiliar repositories with independent streams of work and a behavior-level reproduction before editing. Keep the same lead and tool access, randomize order and repeat each task. Report first-attempt pass rate, clean completion, elapsed time and cost per green patch.

## A · Native checks

Blood 0.0.28 on Linux, scripted model. The 2, 4, 8, 16 and 32 worker barriers required every worker to arrive and publish. Stale acknowledgment and cyclic watch scenarios passed, along with ten targeted end-to-end cases. These are concurrency checks, not 32 live LLMs. The optional pi engine suite was unavailable. Log

## B and C · First attempts

B uses Django 11885, 14631, 15629 and 16560 from [SWE-bench Verified](https://huggingface.co/datasets/princeton-nlp/SWE-bench_Verified), graded on Daytona with the dataset test patches and named FAIL_TO_PASS and PASS_TO_PASS checks. This is a subset with a custom runner, not an official score. C uses the 16560 base with two original tasks, missing-value formatting across five modules and lazy batching across six. Their 13 and 10 private checks run alongside public tests. The C11 control exposed two unrelated runtime failures. We narrowed HTML and functional to test_escape and test_lazy before scoring any candidates, retaining dateparse, text, HTTP and encoding. All six final controls fail on base and pass on reference.

H = Haiku 5.5, M = Mistral 5 Flash, D = DeepSeek V4.1 Flash, G = GLM 5.3 Flash. Native rows use pib and API gateways. External rows are solo CLI controls using the project MCP bridge. Model aliases, prompts and tool schemas differ.

| Client | Writer | B | C | Median s | API USD | Wins / losses / ties vs native solo |
|---|---|---|---|---:|---:|---|
| pib | H | 1/4 | 2/2 | 34 | 0.0353 | - |
| claude | H | 2/4 | 2/2 | 36 | plan | 1 / 0 / 5 |
| pib | M | 3/4 | 2/2 | 37 | 0.3333 | - |
| vibe | M | 3/4 | 2/2 | 50 | plan | 0 / 0 / 6 |
| pib | D | 2/4 | 2/2 | 78 | 1.0545 | - |
| vibe | D | 3/4 | 1/2 | 131 | plan | 1 / 1 / 4 |
| pib | G | 1/4 | 2/2 | 30 | 0.1055 | - |
| vibe | G | 1/4 | 1/2 | 83 | plan | 0 / 1 / 5 |

### Native policy comparison

Matched comparisons use the same task and lead model. The table measures the instruction given. Children, acknowledgments, depth and writer counts below show whether the intended collaboration happened. Seconds cover the client, including remote tools, excluding provisioning and grading.

| Policy | H B | M B | H C | M C | Median s | API USD | Wins / losses / ties vs solo | Child present | Main ack |
|---|---|---|---|---|---:|---:|---|---:|---:|
| solo | 1/4 | 3/4 | 2/2 | 2/2 | 34 | 0.3686 | - | 0/12 | 0/12 |
| delegate | 1/4 | 1/4 | 2/2 | 2/2 | 56 | 0.9920 | 0 / 2 / 10 | 11/12 | 3/12 |
| review | 1/4 | 2/4 | 2/2 | 2/2 | 57 | 0.9751 | 1 / 2 / 9 | 11/12 | 1/12 |
| pool | 0/4 | 3/4 | 2/2 | 2/2 | 57 | 0.8174 | 0 / 1 / 11 | 12/12 | 12/12 |
| adaptive | 2/4 | 2/4 | 2/2 | 2/2 | 40 | 0.4430 | 1 / 1 / 10 | 1/12 | 1/12 |
| mixed | 2/4 | 2/4 | 2/2 | 2/2 | 96 | 0.8363 | 1 / 1 / 10 | 12/12 | 12/12 |
| hierarchy | 1/4 | 2/4 | 2/2 | 2/2 | 111 | 1.8760 | 1 / 2 / 9 | 12/12 | 1/12 |
| parallel | - | - | 2/2 | 2/2 | 50 | 0.1074 | 0 / 0 / 4 | 4/4 | 2/4 |

* mixed: 12/12 with both requested API models. Green among those: 8/12.

* pool: 12/12 with a publication acknowledged by main. Green among those: 7/12.

* hierarchy: 12/12 with depth two. Green among those: 7/12.

* parallel: 4/4 with at least two child writers. Green among those: 4/4.

* adaptive: 1/12 with a child thread. Green among those: 1/1.

### What the Conductor could see

* adaptive: 10/12 ran a passing public command after the final successful edit. Of those, 4 failed independent grading.
* solo: 17/24 ran a passing public command after the final successful edit. Of those, 5 failed independent grading.
* mixed: 9/12 ran a passing public command after the final successful edit. Of those, 3 failed independent grading.
* parallel: 4/4 ran a passing public command after the final successful edit. Of those, 0 failed independent grading.

The public checkout lacks the new regression tests. A public pass can miss a requested behavior, and a public failure can reflect an obsolete expectation. For the next experiment, require the lead to name an untested behavior and assign an independent reproduction when the behavior crosses module boundaries. Keep the private oracle outside the agent workspace.

### Paired cost and time on the two features

| Task | Lead | Solo seconds | Parallel seconds | Solo USD | Parallel USD | Child writers | Solo / parallel |
|---|---|---:|---:|---:|---:|---:|---|
| custom-django-10 | H | 21.49 | 33.85 | 0.0045 | 0.0076 | 2 | pass / pass |
| custom-django-10 | M | 33.8 | 57.08 | 0.0193 | 0.0382 | 2 | pass / pass |
| custom-django-11 | H | 22.38 | 51.78 | 0.0062 | 0.0092 | 2 | pass / pass |
| custom-django-11 | M | 30.26 | 48.32 | 0.0165 | 0.0524 | 2 | pass / pass |

### By task

| Task | Native H/M solo | Native H/M coordinated or adaptive | Native D/G | External |
|---|---|---|---|---|
| custom-django-10 | 2/2 | 14/14 | 2/2 | 4/4 |
| custom-django-11 | 2/2 | 14/14 | 2/2 | 2/4 |
| django__django-11885 | 1/2 | 9/12 | 0/2 | 2/4 |
| django__django-14631 | 2/2 | 8/12 | 1/2 | 3/4 |
| django__django-15629 | 0/2 | 0/12 | 0/2 | 1/4 |
| django__django-16560 | 1/2 | 2/12 | 2/2 | 3/4 |

## Reliability and spend

Primary outcomes: {'pass': 77, 'fail': 43, 'no patch': 3, 'scope rejected': 1}. Clean client exit and green patch: 76/124. Setup attempts excluded before live work: 6. Separate native retries for 502/429 without a patch: 0/2 green.

Six pilot starts failed before model use because the plugin directory was missing. The fixture now creates the directory. Nonzero exits are retained even when the extracted patch passes. The GLM Vibe attempt on 11885 left fastdel.log outside the allowed file list, so its snapshot was rejected.

* p21-0-pib-H-delegate-c18ff5fe01 — fail (no client error)
* p21-1-pib-G-solo-e5a3102c65 — fail (no client error)

API meters including retries: USD 7.6086 (Anthropic 0.4000, Mistral 7.2085, including 0.2212 held without confirmed usage). Claude Code reported an estimate of 0.0493, Vibe reported 0.0000. These are gateway estimates and subscription telemetry, not invoices. Model budget ceiling USD 20. Daytona uses separate credits.

One assignment per combination, four related issues and two constructed features from one repository. Repeated use of the same cases does not produce independent samples. The experiment measures delivery under bounded access. It cannot establish universal model rankings, true parallel speedup or an optimal team size.
