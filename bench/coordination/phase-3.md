# Phase III · Model allocation on real Python packages

312 completed trials across 12 functions, two runs each per configuration. H = Haiku 5.5, S = Sonnet 5.6, O = Opus 5.6. Read left to right as [planner,] author, reviewer. H defaults to disabled thinking, S and O to adaptive low. High applies to both calls. Excerpts and public test feedback are included except where indicated.

| Configuration | Roles | Draft /24 | Final /24 | Hidden /24 | Both runs /12 | Fixes / regressions | Median s | USD successful calls | USD/pass |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| blind | HH | 11 | 12 | 12 | 5 | 1 / 0 | 3.7 | 0.01432 | 0.00119 |
| source | HH | 17 | 17 | 17 | 8 | 0 / 0 | 3.5 | 0.01770 | 0.00104 |
| tests | HH | 11 | 12 | 12 | 4 | 1 / 0 | 3.8 | 0.01456 | 0.00121 |
| small | HH | 16 | 17 | 17 | 8 | 1 / 0 | 4.1 | 0.01798 | 0.00106 |
| small_high | HH | 21 | 22 | 22 | 10 | 2 / 1 | 10.6 | 0.04088 | 0.00186 |
| medium | SS | 23 | 24 | 24 | 12 | 1 / 0 | 5.8 | 0.29519 | 0.01230 |
| medium_high | SS | 24 | 24 | 24 | 12 | 0 / 0 | 8.5 | 0.45857 | 0.01911 |
| small_team | HHH | 13 | 12 | 12 | 4 | 0 / 1 | 5.6 | 0.02600 | 0.00217 |
| planner | SHH | 19 | 20 | 20 | 9 | 1 / 0 | 6.7 | 0.13621 | 0.00681 |
| cheap_review | HSH | 24 | 15 | 15 | 5 | 0 / 9 | 6.5 | 0.20578 | 0.01372 |
| reviewer | HHS | 14 | 23 | 23 | 11 | 9 / 0 | 7.1 | 0.22336 | 0.00971 |
| team | SSS | 24 | 24 | 24 | 12 | 0 / 0 | 8.7 | 0.44318 | 0.01847 |
| mixed | SHO | 18 | 24 | 24 | 12 | 6 / 0 | 9.4 | 0.53286 | 0.02220 |

Blind gets neither input, source gets only excerpts, tests gets only public feedback. Final requires every case. Hidden considers only cases outside the two public examples. Time includes Docker and concurrent queue contention, excluding setup. Successful call costs use the last complete role sequence per trial. Total includes earlier attempts and conservative reservations.

Gateway recorded 779 requests. HTTP 200 responses with usage cost USD 2.458154 at gateway rates. Including uncertain calls, the upper bound is USD 2.658963. This is not an invoice.

## Paired differences

| Candidate vs reference | Wins | Losses | Ties | Functions improved / worse (net across repeats) |
|---|---:|---:|---:|---:|
| source vs blind | 5 | 0 | 19 | 4 / 0 |
| tests vs blind | 2 | 2 | 20 | 2 / 2 |
| small vs blind | 5 | 0 | 19 | 4 / 0 |
| small vs source | 1 | 1 | 22 | 1 / 1 |
| small vs tests | 6 | 1 | 17 | 5 / 1 |
| small_high vs small | 6 | 1 | 17 | 3 / 0 |
| medium_high vs medium | 0 | 0 | 24 | 0 / 0 |
| medium vs small | 7 | 0 | 17 | 4 / 0 |
| small_team vs small | 1 | 6 | 17 | 1 / 5 |
| team vs medium | 0 | 0 | 24 | 0 / 0 |
| planner vs small_team | 10 | 2 | 12 | 7 / 2 |
| cheap_review vs small_team | 6 | 3 | 15 | 3 / 1 |
| reviewer vs small_team | 11 | 0 | 13 | 8 / 0 |
| mixed vs team | 0 | 0 | 24 | 0 / 0 |

## Can two examples decide whether to escalate?

Across all configurations, 284 drafts passed both public cases. Of these, 49 failed held-out checks. Escalation triggered solely by these examples would flag 28 of 77 incorrect drafts. Review repaired 8 of the missed drafts. This is a retrospective diagnostic, not a deployed routing policy.

## Passing repeats by function

| Function | blind | source | tests | small | small_high | medium | medium_high | small_team | planner | cheap_review | reviewer | team | mixed |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| join_options | 0 | 2 | 0 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |
| make_default_short_help | 0 | 0 | 1 | 0 | 1 | 2 | 2 | 0 | 2 | 0 | 2 | 2 | 2 |
| windowed | 0 | 0 | 0 | 1 | 1 | 2 | 2 | 0 | 1 | 1 | 2 | 2 | 2 |
| split_at | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |
| parse_sdist_filename | 1 | 2 | 1 | 2 | 2 | 2 | 2 | 1 | 2 | 1 | 2 | 2 | 2 |
| parse_wheel_filename | 0 | 1 | 0 | 0 | 2 | 2 | 2 | 0 | 2 | 1 | 1 | 2 | 2 |
| _unpack_args | 2 | 2 | 1 | 2 | 2 | 2 | 2 | 1 | 2 | 1 | 2 | 2 | 2 |
| split_arg_string | 0 | 0 | 0 | 0 | 2 | 2 | 2 | 1 | 0 | 0 | 2 | 2 | 2 |
| nth_permutation | 2 | 2 | 1 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 |
| chunked_even | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 1 | 2 | 2 | 2 | 2 |
| _py_interpreter_range | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 0 | 2 | 2 | 2 | 2 | 2 |
| _mac_binary_formats | 1 | 2 | 2 | 2 | 2 | 2 | 2 | 1 | 2 | 1 | 2 | 2 | 2 |
