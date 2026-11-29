"""The SQL in examples/ runs as written, against the demo environment (examples/fixtures, a document exported
from the demo Flagsmith) and the demo users (demos/sql/app_users.sql), and gives what the official SDK gives.

01_rls_policy.sql uses Supabase's auth.uid() and roles. Where they do not exist (plain Postgres, or Supabase's
image without its auth service), the test creates stand-ins with Supabase's definitions and drops them after."""
from __future__ import annotations

import json
import pathlib
import random
import re

import pytest
from flag_engine.engine import get_evaluation_result
from flagsmith.local_evaluation import LocalEvaluation

ROOT = pathlib.Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "examples"
DOC = json.loads((EXAMPLES / "fixtures/production.environment-document.json").read_text())


def statements(sql: str) -> list[str]:
    """Split a SQL script on top-level semicolons, as psql does (quotes, dollar quotes and comments respected)."""
    out, start, i, n = [], 0, 0, len(sql)
    while i < n:
        c = sql[i]
        if sql.startswith("--", i):
            i = sql.find("\n", i) if "\n" in sql[i:] else n
        elif sql.startswith("/*", i):
            i = sql.index("*/", i) + 2
        elif c in "'\"":
            i = sql.index(c, i + 1) + 1
            while i < n and sql[i] == c:  # doubled quote
                i = sql.index(c, i + 1) + 1
        elif c == "$" and (m := re.match(r"\$[A-Za-z_]*\$", sql[i:])):
            i = sql.index(m.group(), i + len(m.group())) + len(m.group())
        elif c == ";":
            out.append(sql[start:i].strip())
            start = i = i + 1
        else:
            i += 1
    out.append(sql[start:].strip())
    return [s for s in out if s and not all(line.lstrip().startswith("--") or not line.strip()
                                            for line in s.splitlines())]


def _run(conn, name: str) -> None:
    """Run an example the way psql -f does: one statement at a time, so its BEGIN/ROLLBACK blocks mean the same."""
    with conn.cursor() as cur:
        for stmt in statements((EXAMPLES / name).read_text()):
            cur.execute(stmt)


@pytest.fixture(scope="module")
def demo(conn):
    """Serve the demo environment and load the demo users, unless this database already has them."""
    with conn.cursor() as cur:
        default = cur.execute("SELECT env_key FROM flagsmith.health() WHERE is_default").fetchone()
        loaded = default is None
        if loaded:
            cur.execute("SELECT * FROM flagsmith.load_document(%s::json, 'examples')", (json.dumps(DOC),))
        elif default[0] != DOC["api_key"]:
            pytest.skip("this database already serves another default environment; run on a fresh one")
        made_users = cur.execute("SELECT to_regclass('app.users') IS NULL").fetchone()[0]
        if made_users:
            cur.execute((ROOT / "demos/sql/app_users.sql").read_text())
    yield
    with conn.cursor() as cur:
        cur.execute("RESET ROLE")
        cur.execute("DROP SCHEMA IF EXISTS examples CASCADE")
        if made_users:
            cur.execute("DROP TABLE app.users")
        if loaded:
            cur.execute("SELECT flagsmith.remove_environment(%s)", (DOC["api_key"],))


SDK = LocalEvaluation.from_environment_document(DOC)


def _sdk_flags(identifier: str, traits: dict) -> dict:
    """What the official Python SDK serves this identity in local evaluation, identity overrides included."""
    ctx, _ = SDK.get_identity_context(identifier, traits)
    return get_evaluation_result(ctx)["flags"]


def _text(v):
    return None if v is None else v if isinstance(v, str) else json.dumps(v)


def test_backfill_matches_the_sdk(conn, demo):
    _run(conn, "02_backfill_assignments.sql")
    with conn.cursor() as cur:
        users = cur.execute("SELECT count(*) FROM app.users").fetchone()[0]
        rows = cur.execute("SELECT count(*) FROM examples.flag_assignments").fetchone()[0]
        assert rows == users * len(DOC["feature_states"])
        pct = cur.execute("SELECT avg(enabled::int) * 100 FROM examples.flag_assignments "
                          "WHERE feature = 'dark_mode' AND reason NOT LIKE '%identity_overrides%'").fetchone()[0]
        assert 24 < pct < 26  # a 25% split
        sample = cur.execute("SELECT identifier, traits FROM app.users").fetchall()
        sample = random.Random(42).sample(sample, 300) + [r for r in sample if r[0] in ("user42", "vip-1", "007")]
        got = {}
        for ident, feature, enabled, value in cur.execute(
                "SELECT identifier, feature, enabled, value FROM examples.flag_assignments "
                "WHERE identifier = ANY(%s)", ([r[0] for r in sample],)):
            got[(ident, feature)] = (enabled, value)
    for ident, traits in sample:
        for name, flag in _sdk_flags(ident, traits).items():
            assert got[(ident, name)] == (flag["enabled"], _text(flag["value"])), (ident, name)


def test_analytics_runs(conn, demo):
    _run(conn, "03_analytics_by_flag.sql")


@pytest.fixture()
def supabase_auth(conn, demo):
    """Supabase's auth.uid() and API roles, as stand-ins where this database has none."""
    made = []
    with conn.cursor() as cur:
        for role in ("anon", "authenticated"):
            if not cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone():
                cur.execute(f"CREATE ROLE {role} NOLOGIN")
                made.append(f"DROP ROLE {role}")
        if cur.execute("SELECT to_regprocedure('auth.uid()') IS NULL").fetchone()[0]:
            schema = cur.execute("SELECT to_regnamespace('auth') IS NULL").fetchone()[0]
            cur.execute("CREATE SCHEMA IF NOT EXISTS auth")
            cur.execute("""CREATE FUNCTION auth.uid() RETURNS uuid LANGUAGE sql STABLE AS $$
                             SELECT coalesce(nullif(current_setting('request.jwt.claim.sub', true), ''),
                                             (nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'sub'))::uuid
                           $$""")
            made.insert(0, "DROP SCHEMA auth CASCADE" if schema else "DROP FUNCTION auth.uid()")
    yield
    with conn.cursor() as cur:
        cur.execute("RESET ROLE")
        cur.execute("DROP SCHEMA IF EXISTS examples CASCADE")
        for stmt in made:
            cur.execute(stmt)


def test_rls_policy_serves_each_user_their_checkout(conn, demo, supabase_auth):
    _run(conn, "01_rls_policy.sql")
    with conn.cursor() as cur:
        offers = cur.execute("SELECT checkout, title FROM examples.offers").fetchall()
        for who in ("user-100", "user-10008", "user42"):
            traits = cur.execute("SELECT traits FROM app.users WHERE identifier = %s", (who,)).fetchone()[0]
            flag = _sdk_flags(who, traits)["new_checkout"]
            want = sorted(t for c, t in offers if c == (flag["value"] if flag["enabled"] else "v1"))
            with conn.transaction(force_rollback=True):
                cur.execute("SELECT pg_temp.signed_in_as(%s)", (who,))
                cur.execute("SET LOCAL ROLE authenticated")
                seen = sorted(r[0] for r in cur.execute("SELECT title FROM examples.offers"))
            assert seen == want, who
            assert seen, who
