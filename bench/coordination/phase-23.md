# Phase 23 · What changes when the lead delegates?

## Recommendation

Keep a single writer by default. When a user or the lead chooses delegation, ask the researcher for the cause, affected callers, file and symbol references, and a distinguishing input with its expected result. In these four issues that request produced 7/8 passes, two more than basic delegation and one more than solo. Median client time was about 56 seconds versus 26 seconds solo. The two gains over basic delegation came from different issues, 15957 and 16938. Neither issue was solved consistently by every policy.

Do not expand specialist permissions based on these results. Switching to a regular child yielded exactly the same paired outcomes as the read-only specialist. Adding a mandatory reproduction instruction did not improve delivery. Only three of eight Accept runs show the narrow before-and-after proxy. This measures the instruction, not the value of a correctly executed reproduction. One Accept run created two child sessions, and is retained as assigned.

River's delegated strategy passed the same six Haiku cells as River solo. The earlier single-delegate advantage did not repeat. On 15268 River twice asked for input while delegating and once while working alone after old test expectations disagreed with the requested behavior. All three patches passed independent grading. This explains the distinction between correctness and unattended completion.

Only four distinct issues were tested. The two repetitions disagree in six of 28 issue-policy pairs. A one-cell lead is insufficient evidence for a general ranking. For a follow-up, compare solo and evidence on previously unseen repositories, and treat all repetitions of one issue as a cluster.

## Delivery and service limits

49/72 independent passes, including 46 with client exit zero. There were 17 graded failures, three stops at the 65-call limit, two River timeouts without a patch and one scope rejection. The full sample overweights pib policies and must not be used as a head-to-head ranking. Project usage was estimated at USD 0.4811 for Anthropic and USD 5.2031 for Mistral, including USD 0.2609 reserved without confirmed usage. Four Anthropic requests returned HTTP 502. Three Mistral requests returned 429.

The additional models ran on 14559 and 15957 only. On 15957, both delegated DeepSeek runs and River solo DeepSeek reached the call ceiling. Those sandboxes closed without extracting partial edits. Durations are omitted for groups with missing times. River Mistral hit rate limits and timed out in both variants on 15957. pib solo Mistral timed out with a failing patch. River solo DeepSeek on 14559 edited documentation in addition to the permitted Python files. These outcomes measure delivery under limits, not model capability in isolation.

## Haiku 5.5 · Two repetitions per issue

| Client | Policy | Passed | Clean | Median s | API USD | Wins / losses / ties against own solo |
|---|---|---:|---:|---:|---:|---|
| pib | solo | 6/8 | 6/8 | 26.0 | 0.0253 | - |
| pib | delegate | 5/8 | 5/8 | 53.9 | 0.0694 | 1 / 2 / 5 |
| pib | regular | 5/8 | 5/8 | 34.5 | 0.0360 | 1 / 2 / 5 |
| pib | evidence | 7/8 | 7/8 | 55.8 | 0.0545 | 1 / 0 / 7 |
| pib | accept | 5/8 | 5/8 | 72.1 | 0.0991 | 1 / 2 / 5 |
| river | solo | 6/8 | 5/8 | 50.8 | 0.0609 | - |
| river | delegate | 6/8 | 4/8 | 85.9 | 0.1358 | 0 / 0 / 8 |

### Matched contrasts

* river solo against pib solo (wins / losses / ties): 1 / 1 / 6.
* river delegate against pib delegate (wins / losses / ties): 1 / 0 / 7.
* pib regular against pib delegate (wins / losses / ties): 0 / 0 / 8.
* pib evidence against pib delegate (wins / losses / ties): 2 / 0 / 6.
* pib accept against pib evidence (wins / losses / ties): 0 / 2 / 6.
* pib accept against pib delegate (wins / losses / ties): 0 / 0 / 8.

### Per issue

| Issue | pib solo | pib delegate | pib regular | pib evidence | pib accept | river solo | river delegate |
|---|---:|---:|---:|---:|---:|---:|---:|
| 14559 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 |
| 15957 | 1/2 | 1/2 | 1/2 | 2/2 | 1/2 | 2/2 | 2/2 |
| 15268 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 | 2/2 |
| 16938 | 1/2 | 0/2 | 0/2 | 1/2 | 0/2 | 0/2 | 0/2 |

## Other models · One repetition per issue

| Model | Client | Policy | Passed | Clean | Median s | API USD |
|---|---|---|---:|---:|---:|---:|
| Mistral 5 Flash | pib | solo | 1/2 | 1/2 | 191.8 | 0.2171 |
| Mistral 5 Flash | pib | delegate | 2/2 | 2/2 | 195.7 | 0.2611 |
| Mistral 5 Flash | river | solo | 1/2 | 1/2 | 199.7 | 0.6196 |
| Mistral 5 Flash | river | delegate | 1/2 | 1/2 | 283.7 | 0.7114 |
| DeepSeek V4.1 Flash | pib | solo | 2/2 | 2/2 | 70.0 | 0.1875 |
| DeepSeek V4.1 Flash | pib | delegate | 1/2 | 1/2 | — | 1.1254 |
| DeepSeek V4.1 Flash | river | solo | 0/2 | 0/2 | — | 1.1749 |
| DeepSeek V4.1 Flash | river | delegate | 1/2 | 1/2 | — | 0.9060 |

## Observed tool activity

* pib solo: 0/8 requested a child. 0 had inline Python requests bracketing explicit edits.
* pib delegate: 8/8 requested a child. 0 had inline Python requests bracketing explicit edits.
* pib regular: 8/8 requested a child. 0 had inline Python requests bracketing explicit edits.
* pib evidence: 8/8 requested a child. 0 had inline Python requests bracketing explicit edits.
* pib accept: 8/8 requested a child. 3 had inline Python requests bracketing explicit edits.
* river solo: 0/8 requested a child. 0 had inline Python requests bracketing explicit edits.
* river delegate: 8/8 requested a child. 0 had inline Python requests bracketing explicit edits.

A paired win means only the first policy passed. Repetition indices pair experimental conditions, not random seeds. A clean pass also requires exit zero. Tool ordering approximates an attempted reproduction and cannot establish that the same behavior was checked. Shell-only writes, scripts and parallel requests may be missed.

### Behavior by implementation path (post hoc)

On 16938, 2/2 Haiku patches touching both the Python and XML serializers passed, versus 0/12 touching only the Python serializer. This is a diagnostic association. File choice was observed after treatment. The private grader, not path matching, determines the score.

A targeted reproduction can pass on the originally reported code path and miss another implementation with the same behavior. Ask the investigator to enumerate adjacent implementations, then have the lead check each affected path. For 15957, include reverse relations and both directions of many-to-many prefetch.

### Failed publication attempts and repeated outcomes

22 failed pib publication calls across 22 runs. 17 of the same runs also recorded a successful publication. 16/22 passed the independent tests. 19 failed calls included a nonempty author in post-pilot telemetry. This is a lower bound for the entire run, not proof of which validation failed.

River Delegate recorded 12 failed spawn requests, 8 successful spawn requests and 8 successful finish requests. A result not present in a later request history is unobserved.

6/28 repeated issue-policy pairs had a different grade on the second run.

Gateway estimates including reservations: USD 5.6841. 72 attempts. Daytona credits are separate.
