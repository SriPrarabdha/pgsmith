# Regression cases

Counterexamples found by pgsmith's differential fuzzing, or by comparing Flagsmith's own engines, each reduced to
one condition. They are in [engine-test-data](https://github.com/Flagsmith/engine-test-data) format (v3.13 naming,
Given/When/Then comments), and the expected result is what the official engine (flagsmith-flag-engine 11.1.2)
returns. [build.py](build.py) writes them.

CI replays every case against the official engine and both pgsmith tiers on PostgreSQL 14–18 and Supabase
([test_regressions.py](../conformance/test_regressions.py)). It also runs them, and all of engine-test-data, through
the Node SDK's engine ([tests/engines](../engines/cross_engine.py)).

| Case | Found by | pgsmith before the fix | Node SDK 9.5.0 |
|---|---|---|---|
| `in_condition_empty_string__should_match_empty_trait` | fuzzing (CI, Supabase job) | no match: `string_to_array('', ',')` is `{}` | no match |
| `not_in_condition_empty_string__should_not_match_empty_trait` | fuzzing | matched | agrees |
| `in_condition_empty_string__should_not_match_other_value` | reduction | agrees | agrees |
| `in_condition_empty_string__should_match_empty_feature_value` | fuzzing | no match | no match |
| `greater_than_inclusive_condition_trailing_vertical_tab__should_match` | fuzzing (CI, PG 14–16) | no match: `E'\v'` is `v` before PG 17 | agrees |
| `in_condition_json_array_float__should_match_shortest_repr` | fuzzing (CI, PG 14–15) | no match: inexact `power()` before PG 16 | no match |
| `in_condition_json_array_float__should_not_match_longer_repr` | reduction | agrees | agrees |
| `in_condition_integer_zero_trait__should_match` | comparing engines | agrees | **no match** |
| `in_condition_json_array_of_numbers__should_match` | comparing engines | agrees | **no match** |
| `in_condition_json_array_of_numbers_string_trait__should_match` | comparing engines | agrees | **no match** |

All but `..._empty_feature_value` (JSONPath into the context's own features, which is undocumented) are proposed for
engine-test-data: see [docs/upstream.md](../../docs/upstream.md).
