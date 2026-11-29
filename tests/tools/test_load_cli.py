"""`pgsmith load`: environment documents from files, e.g. written by the official Flagsmith CLI
(`flagsmith get -e environment`)."""
from __future__ import annotations

import json
import pathlib

import pytest

from tests.conftest import DSN
from tools.pgsmith.cli import main

DOC = json.loads((pathlib.Path(__file__).resolve().parents[2]
                  / "examples/fixtures/production.environment-document.json").read_text())
KEY = "pgsmith_load_cli_test"


def test_load_a_document_file(tmp_path, cur, capsys):
    doc = {**DOC, "api_key": KEY, "name": "Load CLI Test"}
    f = tmp_path / "flagsmith.json"
    f.write_text(json.dumps(doc))
    try:
        assert main(["load", "--dsn", DSN, str(f)]) == 0
        out = json.loads(capsys.readouterr().out)
        assert out["env_key"] == KEY and out["outcome"] == "loaded"
        assert main(["load", "--dsn", DSN, str(f)]) == 0  # the same document again is a no-op
        assert json.loads(capsys.readouterr().out)["outcome"] in ("reused", "unchanged")
        topics = {t: s for _, t, s, _, _ in cur.execute("SELECT * FROM flagsmith.doctor(%s)", (KEY,))}
        assert topics["identity overrides"] == "ok"  # the document's settings were recorded
        n = cur.execute("SELECT count(*) FROM flagsmith.get_flags('user42', '{}', %s)", (KEY,)).fetchone()[0]
        assert n == len(DOC["feature_states"])
    finally:
        cur.execute("SELECT flagsmith.remove_environment(%s)", (KEY,))


def test_rejects_what_is_not_an_environment_document(tmp_path):
    f = tmp_path / "flags.json"
    f.write_text(json.dumps([{"feature": {"name": "x"}, "enabled": True}]))  # `flagsmith get` without -e environment
    with pytest.raises(SystemExit, match="not an environment document"):
        main(["load", "--dsn", DSN, str(f)])
