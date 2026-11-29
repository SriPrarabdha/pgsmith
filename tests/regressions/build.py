"""Write the regression cases in this folder, in Flagsmith engine-test-data format.

Each case is a counterexample pgsmith's differential fuzzing found (see README.md), reduced by hand to one
condition. The expected result is whatever the official engine (flagsmith-flag-engine) returns, so the cases
can be contributed to engine-test-data as they are.

    .venv/bin/python tests/regressions/build.py
"""
from __future__ import annotations

import json
import pathlib
from importlib.metadata import version

from flag_engine.engine import get_evaluation_result

HERE = pathlib.Path(__file__).resolve().parent
SCHEMA = "https://raw.githubusercontent.com/Flagsmith/engine-test-data/refs/tags/v2.0.0/schema.json"


def context(condition: dict, traits: dict, extra_features: dict | None = None) -> dict:
    features = {"gated": {"key": "1", "name": "gated", "enabled": False, "value": "off", "metadata": {"id": 1}}}
    features.update(extra_features or {})
    return {
        "environment": {"key": "regr_env", "name": "Test Environment"},
        "identity": {"identifier": "user_1", "key": "regr_env_user_1", "traits": traits},
        "features": features,
        "segments": {
            "1": {
                "key": "1",
                "name": "segment_under_test",
                "rules": [{"type": "ALL", "conditions": [condition]}],
                "overrides": [{"key": "1", "name": "gated", "enabled": True, "value": "on", "priority": 0,
                               "metadata": {"id": 1}}],
            }
        },
    }


BASIC = {"basic": {"key": "2", "name": "basic", "enabled": False, "value": "", "metadata": {"id": 2}}}

CASES = {
    # Python: ''.split(',') == [''];  Postgres: string_to_array('', ',') = {}
    "in_empty_string_matches_empty_trait":
        context({"operator": "IN", "property": "t", "value": ""}, {"t": ""}),
    "not_in_empty_string_excludes_empty_trait":
        context({"operator": "NOT_IN", "property": "t", "value": ""}, {"t": ""}),
    "in_empty_string_does_not_match_other_values":
        context({"operator": "IN", "property": "t", "value": ""}, {"t": "a"}),
    "in_empty_string_matches_empty_flag_value":
        context({"operator": "IN", "property": "$.features.basic.value", "value": ""}, {}, BASIC),
    # Python's float() strips a vertical tab; E'\v' is the letter v before PostgreSQL 17
    "numeric_condition_value_with_vertical_tab":
        context({"operator": "GREATER_THAN_INCLUSIVE", "property": "age", "value": "21\u000b"}, {"age": 21}),
    # IN over a JSON list compares str(float): repr must be Python's shortest round-trip form
    "in_json_list_float_uses_python_repr":
        context({"operator": "IN", "property": "t", "value": "[1.9237469644761165e-215]"},
                {"t": "1.9237469644761165e-215"}),
    "in_json_list_float_repr_is_exact":
        context({"operator": "IN", "property": "t", "value": "[1.9237469644761165e-215]"},
                {"t": "1.9237469644761164e-215"}),
}


def main() -> None:
    for old in HERE.glob("test_*.json"):
        old.unlink()
    for name, ctx in CASES.items():
        res = get_evaluation_result(ctx)
        case = {"$schema": SCHEMA, "context": ctx,
                "result": {"flags": res["flags"], "segments": res["segments"]}}
        (HERE / f"test_{name}.json").write_text(json.dumps(case, indent=2, ensure_ascii=True) + "\n")
    print(f"wrote {len(CASES)} cases with flagsmith-flag-engine {version('flagsmith-flag-engine')}")


if __name__ == "__main__":
    main()
