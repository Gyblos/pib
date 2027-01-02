# Phase IV · Paired repairs

192 trials · 392 requests · USD 1.244868 in metered HTTP 200 responses · USD 1.244868 including reservations for uncertain requests. Gateway rates, not an invoice.

| Approach | Draft pairs | Final pairs | Functions | Both repeats | Median s | Calls | Reads | Tests | Cap hits¹ | USD | USD / pass |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| sonnet | 10/12 | 10/12 | 20/24 | 4/6 | 7.4 | 18 | 4 | 2 | 0 | 0.17351 | 0.01735 |
| haiku | 8/12 | 8/12 | 16/24 | 3/6 | 10.3 | 16 | 0 | 4 | 4 | 0.02239 | 0.00280 |
| parallel | 11/12 | 11/12 | 23/24 | 5/6 | 7.4 | 28 | 2 | 2 | 2 | 0.02370 | 0.00215 |
| handoff | 9/12 | 9/12 | 21/24 | 4/6 | 15.2 | 29 | 3 | 2 | 2 | 0.02546 | 0.00283 |
| pool | 8/12 | 8/12 | 20/24 | 3/6 | 15.2 | 27 | 1 | 2 | 2 | 0.02552 | 0.00319 |
| adaptive | 11/12 | 12/12 | 24/24 | 6/6 | 9.2 | 27 | 0 | 2 | 2 | 0.03477 | 0.00290 |
| hierarchy | 7/12 | 7/12 | 16/24 | 3/6 | 17.3 | 30 | 1 | 5 | 6 | 0.09182 | 0.01312 |
| longsolo | 8/12 | 8/12 | 19/24 | 3/6 | 10.3 | 13 | 0 | 1 | 1 | 0.02071 | 0.00259 |
| longpair | 11/12 | 11/12 | 23/24 | 5/6 | 10.9 | 26 | 1 | 1 | 1 | 0.02844 | 0.00259 |
| private | 12/12 | 12/12 | 24/24 | 6/6 | 10.7 | 24 | 24 | 0 | 0 | 0.02638 | 0.00220 |
| cached | 9/12 | 9/12 | 21/24 | 4/6 | 10.3 | 25 | 12 | 1 | 1 | 0.03051 | 0.00339 |

¹ Trials with at least one response at the token ceiling. Reads count controller read actions including mandatory indexes, tests count pre-merge test actions. Costs include successful requests on retried jobs. Timing excludes setup and includes contention.

## Passing repeats by paired repair

| Repair | sonnet | haiku | parallel | handoff | pool | adaptive | hierarchy | longsolo | longpair | private | cached |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| options | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |
| cli | 2 | 1 | 2 | 1 | 2 | 2 | 0 | 1 | 2 | 2 | 2 |
| wheel | 2 | 1 | 2 | 2 | 1 | 2 | 2 | 0 | 2 | 2 | 0 |
| dist | 1 | 2 | 2 | 2 | 1 | 2 | 1 | 2 | 2 | 2 | 2 |
| windows | 2 | 0 | 1 | 0 | 0 | 2 | 0 | 1 | 1 | 2 | 1 |
| split | 1 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |

## Diagnostics

- 12 of 37 failing drafts in the first 168 trials passed all six public checks.
- 31 drafts missed at least one parseable function. 17 of these also hit the token ceiling.

## Matched differences

| Approach vs control | Wins | Losses | Ties |
|---|---:|---:|---:|
| parallel vs haiku | 3 | 0 | 9 |
| handoff vs parallel | 0 | 2 | 10 |
| pool vs handoff | 1 | 2 | 9 |
| hierarchy vs parallel | 0 | 4 | 8 |
| adaptive vs parallel | 1 | 0 | 11 |
| longsolo vs haiku | 1 | 1 | 10 |
| longpair vs parallel | 0 | 0 | 12 |
| private vs longpair | 1 | 0 | 11 |
| cached vs private | 0 | 3 | 9 |
| longpair vs sonnet | 2 | 1 | 9 |

## Replication at 3,000 tokens

After observing one escalation in the first block, we repeated three configurations twice more per pair. These are fresh attempts on the same functions. The table above uses only the original attempts.

| Configuration | Original | Repeat | Combined | Correct before repair | Escalations | Median s | USD | USD/pass |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| sonnet | 10/12 | 8/12 | 18/24 | 18/24 | 0 | 8.1 | 0.36458 | 0.02025 |
| parallel | 11/12 | 10/12 | 21/24 | 21/24 | 0 | 8.8 | 0.05138 | 0.00245 |
| adaptive | 12/12 | 10/12 | 22/24 | 20/24 | 2 | 10.1 | 0.08075 | 0.00367 |

## Sonnet submission diagnostic

All six failed solo Sonnet trials in the original and repeat blocks lacked both parseable functions. This conflates delivery and parsing with solution quality. We ran 24 additional solo Sonnet attempts. Only on missing definitions did we request a fresh plain-code submission. This grants another inference and can change the solution. It cannot isolate parser errors or be pooled with the original ranking.

Initial passes 15/24. Fresh submissions requested 8. Still incomplete 0. Final passes 23/24. USD 0.47692 total. Median 8.7 s.

Both accepted adaptive repairs restored a missing windowed implementation. The other two failures involved wheel handling and passed the public gate. The hierarchy chose SOLO every time, and no optional pool record was forwarded. These runs cannot establish whether hierarchical swarms or knowledge sharing improve correctness.
