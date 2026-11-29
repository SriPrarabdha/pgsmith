"""flagsmith.doctor() and `pgsmith doctor`: each check, including the Flagsmith settings read from the environment
document (identity overrides in local evaluation, the identity key splits hash)."""
from __future__ import annotations

import copy
import json
import pathlib

import pytest

from tests.conftest import DSN
from tools.pgsmith.cli import _doctor

DOC = json.loads((pathlib.Path(__file__).resolve().parents[2]
                  / "examples/fixtures/production.environment-document.json").read_text())
KEY = "pgsmith_doctor_test"


def _load(cur, **settings) -> int:
    doc = copy.deepcopy(DOC)
    doc.update(api_key=KEY, name="Doctor Test", **settings)
    if settings.get("use_identity_overrides_in_local_eval") is False:
        doc["identity_overrides"] = []  # what Flagsmith sends then
    return cur.execute("SELECT snapshot_id FROM flagsmith.load_document(%s::json, 'test')",
                       (json.dumps(doc),)).fetchone()[0]


def _doctor_rows(cur) -> dict[str, tuple[str, str, str | None]]:
    return {topic: (status, detail, fix)
            for _, topic, status, detail, fix in cur.execute("SELECT * FROM flagsmith.doctor(%s)", (KEY,))}


@pytest.fixture()
def env(cur):
    yield
    cur.execute("SELECT flagsmith.remove_environment(%s)", (KEY,))


def test_a_healthy_document(cur, env):
    _load(cur)
    d = _doctor_rows(cur)
    assert d["configuration"][0] == "ok"
    assert d["freshness"][0] == "ok"
    assert d["identity overrides"][:2] == ("ok", "3 identity overrides served, as in Flagsmith")
    assert d["split hashing"] == ("ok", f'splits hash "{KEY}_<identifier>", as the SDKs do', None)
    assert d["evaluation"][0] == "ok"
    assert d["configuration warnings"][0] == "ok"
    assert d["parity"][0] == "warn" and "never checked" in d["parity"][1]
    assert d["sync"][0] == "info"
    assert "pinned" not in d


def test_identity_overrides_left_out_of_the_document(cur, env):
    _load(cur, use_identity_overrides_in_local_eval=False)
    status, detail, fix = _doctor_rows(cur)["identity overrides"]
    assert status == "warn" and "never applies them" in detail
    assert "Use identity overrides in local evaluation" in fix


def test_splits_hashed_by_internal_ids(cur, env):
    _load(cur, use_identity_composite_key_for_hashing=False)
    status, detail, fix = _doctor_rows(cur)["split hashing"]
    assert status == "warn" and "different buckets" in detail
    assert "use_identity_composite_key_for_hashing" in fix


def test_settings_follow_the_latest_document(cur, env):
    _load(cur, use_identity_composite_key_for_hashing=False)
    _load(cur)  # fixed in Flagsmith: the next sync clears the warning, even if the configuration is unchanged
    assert _doctor_rows(cur)["split hashing"][0] == "ok"


def test_parity_results(cur, env):
    sid = _load(cur)
    cur.execute("SELECT flagsmith.record_parity(%s, %s, 'sdk', 100, 500, 0, NULL)", (KEY, sid))
    assert _doctor_rows(cur)["parity"][0] == "ok"
    cur.execute("SELECT flagsmith.record_parity(%s, %s, 'sdk', 100, 500, 0, NULL)", (KEY, sid - 1))
    assert _doctor_rows(cur)["parity"][0] == "warn"  # checked against an older configuration
    cur.execute("SELECT flagsmith.record_parity(%s, %s, 'sdk', 100, 500, 3, NULL)", (KEY, sid))
    assert _doctor_rows(cur)["parity"][0] == "fail"
    assert _doctor(DSN, KEY, "5 minutes") == 1  # pgsmith doctor exits 1 on a failure


def test_pinned_and_stale(cur, env):
    sid = _load(cur)
    cur.execute("SELECT flagsmith.pin(%s, %s)", (KEY, sid))
    d = _doctor_rows(cur)
    assert d["pinned"][0] == "warn" and "unpin" in d["pinned"][2]
    cur.execute("SELECT flagsmith.unpin(%s)", (KEY,))
    rows = cur.execute("SELECT topic, status FROM flagsmith.doctor(%s, '0 seconds')", (KEY,)).fetchall()
    assert ("freshness", "warn") in rows


def test_unknown_environment(cur):
    rows = cur.execute("SELECT topic, status, detail FROM flagsmith.doctor('no-such-env') WHERE environment IS NOT NULL")
    assert rows.fetchall() == [("configuration", "fail", "no such environment")]
