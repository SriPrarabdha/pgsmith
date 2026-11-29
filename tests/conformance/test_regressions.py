"""Fuzzer-found regression cases (tests/regressions/, engine-test-data format): each one against the official
engine, to keep the expected results honest, and against both pgsmith tiers."""
from __future__ import annotations

import json
import pathlib

import psycopg
import pytest
from flag_engine.engine import get_evaluation_result

from tests import corpus
from tests.strict import diff

CASES = sorted((pathlib.Path(__file__).resolve().parents[1] / "regressions").glob("test_*.jsonc"))
IDS = [p.stem.removeprefix("test_") for p in CASES]


def _load(path: pathlib.Path) -> dict:
    return corpus.load_case(path)  # JSONC, normalised exactly as engine-test-data cases are


def test_cases_exist():
    assert len(CASES) >= 10


@pytest.mark.parametrize("path", CASES, ids=IDS)
def test_reference_engine_agrees(path):
    case = _load(path)
    got = get_evaluation_result(case["context"])
    assert diff(case["result"], {"flags": got["flags"], "segments": got["segments"]}) == []


@pytest.mark.parametrize("tier", ["interpreter", "compiled"])
@pytest.mark.parametrize("path", CASES, ids=IDS)
def test_pgsmith(cur, path, tier):
    case = _load(path)
    try:
        cur.execute("SELECT flagsmith.evaluate_context(%s::json, %s)",
                    (json.dumps(case["context"]), tier == "compiled"))
    except psycopg.errors.RaiseException as e:
        if "has no compiled code" in str(e):
            pytest.xfail("not compiled by design: " + str(e).split("compiled code", 1)[1].strip(" ()"))
        raise
    problems = diff(case["result"], cur.fetchone()[0])
    assert problems == [], "\n".join(problems)
