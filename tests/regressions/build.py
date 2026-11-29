"""Write the regression cases in this folder, in Flagsmith engine-test-data format (.jsonc, Given/When/Then).

Each case is a counterexample from pgsmith's differential fuzzing, or from comparing Flagsmith's own engines,
reduced to one condition. The expected result is whatever the official engine (flagsmith-flag-engine) returns, so
the cases marked `upstream` can be contributed to engine-test-data as they are. See README.md.

    .venv/bin/python tests/regressions/build.py
"""
from __future__ import annotations

import json
import pathlib
from importlib.metadata import version

from flag_engine.engine import get_evaluation_result

HERE = pathlib.Path(__file__).resolve().parent
SCHEMA = "https://raw.githubusercontent.com/Flagsmith/engine-test-data/refs/tags/v2.0.0/schema.json"


def context(condition: dict, traits: dict, identifier: str = "user_1", segment: str = "segment_under_test",
            features: dict | None = None) -> dict:
    ctx = {
        "environment": {"key": "key", "name": "Environment"},
        "identity": {"identifier": identifier, "key": f"key_{identifier}", "traits": traits},
        "segments": {"1": {"key": "1", "name": segment, "rules": [{"type": "ALL", "conditions": [condition]}]}},
    }
    if features:
        ctx["features"] = features
    return ctx


# name: (given, when, then, context, upstream). Upstream cases are proposed for engine-test-data; the others pin
# Python's number formatting and whitespace rules, which pgsmith follows but other languages legitimately differ on.
CASES = {
    "test_in_condition_integer_zero_trait__should_match": (
        'A segment with IN condition using comma-separated values "0,1,2"',
        "An evaluation context with an identity that has level = 0 (integer zero)",
        "The context should be considered part of the segment",
        context({"operator": "IN", "property": "level", "value": "0,1,2"}, {"level": 0}, "zero_level", "levels"),
        True),
    "test_in_condition_json_array_of_numbers__should_match": (
        'A segment with IN condition using JSON array format for numeric values "[1,2,3]"',
        "An evaluation context with an identity that has level = 2 (integer)",
        "The context should be considered part of the segment: JSON numbers compare as their string form",
        context({"operator": "IN", "property": "level", "value": "[1,2,3]"}, {"level": 2}, "level_two", "levels"),
        True),
    "test_in_condition_json_array_of_numbers_string_trait__should_match": (
        'A segment with IN condition using JSON array format for numeric values "[1,2,3]"',
        'An evaluation context with an identity that has level = "2" (string)',
        "The context should be considered part of the segment: JSON numbers compare as their string form",
        context({"operator": "IN", "property": "level", "value": "[1,2,3]"}, {"level": "2"}, "level_two", "levels"),
        True),
    "test_in_condition_json_array_float_shortest_repr__should_match": (
        'A segment with IN condition using JSON array format with a float "[1.9237469644761165e-215]"',
        'An evaluation context with an identity whose trait is the float\'s shortest round-trip form, as a string',
        "The context should be considered part of the segment",
        context({"operator": "IN", "property": "t", "value": "[1.9237469644761165e-215]"},
                {"t": "1.9237469644761165e-215"}),
        False),
    "test_in_condition_json_array_float_other_repr__should_not_match": (
        'A segment with IN condition using JSON array format with a float "[1.9237469644761165e-215]"',
        "An evaluation context with an identity whose trait is another spelling of the same float, as a string",
        "The context should not be considered part of the segment: values compare as strings",
        context({"operator": "IN", "property": "t", "value": "[1.9237469644761165e-215]"},
                {"t": "1.9237469644761164e-215"}),
        False),
    "test_in_condition_empty_string_empty_trait__should_match": (
        'A segment with IN condition whose value is the empty string ""',
        'An evaluation context with an identity that has t = "" (empty string)',
        'The context should be considered part of the segment: "".split(",") is [""]',
        context({"operator": "IN", "property": "t", "value": ""}, {"t": ""}),
        True),
    "test_in_condition_empty_string_other_trait__should_not_match": (
        'A segment with IN condition whose value is the empty string ""',
        'An evaluation context with an identity that has t = "a"',
        "The context should not be considered part of the segment",
        context({"operator": "IN", "property": "t", "value": ""}, {"t": "a"}),
        True),
    "test_not_in_condition_empty_string_empty_trait__should_not_match": (
        'A segment with NOT_IN condition whose value is the empty string ""',
        'An evaluation context with an identity that has t = "" (empty string)',
        "The context should not be considered part of the segment",
        context({"operator": "NOT_IN", "property": "t", "value": ""}, {"t": ""}),
        True),
    "test_greater_than_inclusive_integer__vertical_tab_condition__should_match": (
        'A segment with GREATER_THAN_INCLUSIVE condition whose value "21\\u000b" ends in a vertical tab',
        "An evaluation context with an identity that has age = 21 (integer)",
        "The context should be considered part of the segment: whitespace around a number is ignored",
        context({"operator": "GREATER_THAN_INCLUSIVE", "property": "age", "value": "21\u000b"}, {"age": 21}),
        False),
    # JSONPath over the context's own features: Python resolves it; not a documented feature, so pgsmith-only
    "test_in_condition_empty_string_feature_value__should_match": (
        'A segment with IN condition on "$.features.basic.value" whose value is the empty string ""',
        'An evaluation context whose feature "basic" has the value "" (empty string)',
        "The context should be considered part of the segment",
        context({"operator": "IN", "property": "$.features.basic.value", "value": ""}, {}, features={
            "basic": {"key": "2", "name": "basic", "enabled": False, "value": "", "metadata": {"id": 2}}}),
        False),
}


def render(name: str, given: str, when: str, then: str, ctx: dict) -> str:
    res = get_evaluation_result(ctx)
    body = json.dumps({"$schema": SCHEMA, "context": ctx,
                       "result": {"flags": res["flags"], "segments": res["segments"]}}, indent=2, ensure_ascii=True)
    head, rest = body.split("\n", 1)
    return f"{head}\n  // Given: {given}\n  // When: {when}\n  // Then: {then}\n{rest}\n"


def main() -> None:
    for old in [*HERE.glob("test_*.json"), *HERE.glob("test_*.jsonc")]:
        old.unlink()
    for name, (given, when, then, ctx, _) in CASES.items():
        (HERE / f"{name}.jsonc").write_text(render(name, given, when, then, ctx))
    (HERE / "upstream.txt").write_text("".join(f"{n}.jsonc\n" for n, c in CASES.items() if c[4]))
    print(f"wrote {len(CASES)} cases with flagsmith-flag-engine {version('flagsmith-flag-engine')}")


if __name__ == "__main__":
    main()
