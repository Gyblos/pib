# Phase V · Historical repairs on Mistral Vibe

36 scored outputs · 63 Vibe CLI invocations including excluded calibration · 453,018 reported tokens · 14 nonzero CLI exits. Costs reported by the CLI are not a balance statement.

| Model or workflow | Env | Short help | macOS | Equality | Pass | Median model seconds | Tokens |
|---|---|---|---|---|---:|---:|---:|
| mistral-5-0-flash | pass | pass | pass | fail | 3/4 | 24.4 | 34,722 |
| mistral-5-0-nano | pass | pass | pass | pass | 4/4 | 29.3 | 37,404 |
| mistral-large-4-0 | pass | pass | pass | CLI | 3/4 | 21.0 | 28,371 |
| zai-glm-5-3 | format | pass | CLI | pass | 2/4 | 16.6 | 25,781 |
| zai-glm-5-3-flash | pass | pass | pass | pass | 4/4 | 11.4 | 25,908 |
| deepseek-v4-1-flash-1017 | pass | pass | pass | CLI | 3/4 | 25.0 | 30,723 |
| nano-review | pass | pass | pass | pass | 4/4 | 57.1 | 66,369 |
| flash-review | pass | CLI | pass | fail | 2/4 | 55.5 | 54,906 |
| team | pass | pass | pass | pass | 4/4 | 51.2 | 133,710 |

Pass requires every applicable test in the fixed upstream module. CLI denotes a failed turn, format a missing parseable definition. Review rows reuse the same draft and include its cost. Model seconds are summed across roles, even when concurrent. Compare workflow totals separately from unique calls.

## Branch selection and independent test writing

| Task | Files selected | Different patches | New test catches bug and passes reference | Selected | Outcome |
|---|---:|---|---|---|---|
| help | 0 | True | False | fallback | pass |
| mac | 0 | True | False | fallback | pass |
| eq | 1 | True | True | repair | pass |
| env | 2 | True | False | deepseek | pass |

## Upstream fixes

- [pallets/click · env](https://github.com/pallets/click/commit/c53d3732b98c764932e146c007146ad402acb229) · tests/test_options.py
- [pallets/click · help](https://github.com/pallets/click/commit/f67c2bb6c2f055c1c7a57cd46c3697fc26a7742e) · tests/test_utils/test_make_default_short_help.py
- [pypa/packaging · mac](https://github.com/pypa/packaging/commit/3350c96791d3fd6252e38e6fb67478436f087cb2) · tests/test_tags.py
- [pypa/packaging · eq](https://github.com/pypa/packaging/commit/452aeb73d130d1741a9f376cb84a0cfe9327eeed) · tests/test_specifiers.py
