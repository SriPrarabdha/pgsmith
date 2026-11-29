"""make proof: run the evidence behind the README's Proof table and print one summary.

The suites load test configurations, roles and environments, so they run against a scratch database:
`make db` starts one (a disposable Postgres 17 on port 55417). Live parity uses the quickstart stack.

  make db && make proof                       # against $PGSMITH_DSN (default: the make db database)
  PGSMITH_FUZZ_EXAMPLES=5000 make proof       # more fuzzing per property
  PROOF_PARITY_SAMPLE=10000 make proof        # live parity sample size (needs make quickstart + demos/.env)
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY = sys.executable
FUZZ = os.environ.setdefault("PGSMITH_FUZZ_EXAMPLES", "1000")


def pytest(*args: str) -> tuple[list[tuple[str, str]], float]:
    """Run pytest and return [("module::test name", outcome)] from its JUnit report."""
    with tempfile.TemporaryDirectory() as d:
        xml = Path(d) / "r.xml"
        t = time.monotonic()
        subprocess.run([PY, "-m", "pytest", *args, "-q", "-p", "no:warnings", f"--junitxml={xml}"],
                       cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        took = time.monotonic() - t
        if not xml.exists():
            return [], took
        out = []
        for tc in ET.parse(xml).iter("testcase"):
            kinds = {c.tag for c in tc}
            if kinds & {"failure", "error"}:
                outcome = "failed"
            elif "skipped" in kinds:
                msg = next(c for c in tc if c.tag == "skipped").get("type", "")
                outcome = "xfailed" if "xfail" in msg else "skipped"
            else:
                outcome = "passed"
            module = tc.get("classname", "").rsplit(".", 1)[-1]
            out.append((f"{module}::{tc.get('name', '')}", outcome))
        return out, took


def tally(rows, pick=lambda n: True):
    sel = [o for n, o in rows if pick(n)]
    return sel.count("passed"), len(sel) - sel.count("skipped") - sel.count("xfailed"), sel.count("failed")


TTY = sys.stdout.isatty()


def mark(ok: bool) -> str:
    return ("\033[32mPASS\033[0m" if ok else "\033[31mFAIL\033[0m") if TTY else ("PASS" if ok else "FAIL")


def line(label: str, passed: int, total: int, failed: int, note: str = "") -> bool:
    ok = failed == 0 and total > 0 and passed == total
    print(f"  {mark(ok)}  {label:<60} {passed:>5}/{total:<5} {note}")
    return ok


def main() -> int:
    dsn = os.environ.get("PGSMITH_DSN", "postgresql://postgres:pgfs@127.0.0.1:55417/pgfs")
    print(f"\npgsmith proof  ·  {re.sub(r':[^:@/]*@', ':***@', dsn)}  ·  {FUZZ} fuzz examples per property\n")
    ok = True
    try:
        import psycopg
        psycopg.connect(dsn, connect_timeout=3).close()
    except Exception as e:  # noqa: BLE001 - any connection failure gets the same hint
        print(f"no scratch database at that address ({type(e).__name__}).\n"
              "  make db                 # a disposable Postgres 17 with pgsmith on 127.0.0.1:55417\n"
              "  PGSMITH_DSN=... make proof   # or any scratch database with pgsmith installed (never production)")
        return 2

    rows, took = pytest("tests/conformance")
    for tier in ("interpreter", "compiled"):
        pick = lambda n, tier=tier: n.startswith("test_corpus::test_pgsmith[") and n.endswith(f"-{tier}]")  # noqa: E731
        p, t, f = tally(rows, pick)
        by_design = sum(1 for n, o in rows if pick(n) and o == "xfailed")
        note = f"+{by_design} served by the interpreter by design" if by_design else ""
        ok &= line(f"Flagsmith engine-test-data, {tier} tier", p, t, f, note)
    p, t, f = tally(rows, lambda n: n.startswith("test_corpus::test_reference_engine"))
    ok &= line("  same cases through the official Python engine", p, t, f)
    p, t, f = tally(rows, lambda n: n.startswith("test_regressions::"))
    ok &= line("Fuzzer-found regression cases (tests/regressions), all checks", p, t, f, f"({took:.0f}s)")

    rows, took = pytest("tests/fuzz")
    p, t, f = tally(rows, lambda n: n.startswith("test_engine::test_engine_parity"))
    ok &= line("Random configurations vs flagsmith-flag-engine (both tiers)", p, t, f, f"{FUZZ} configs each")
    p, t, f = tally(rows, lambda n: not n.startswith("test_engine::test_engine_parity"))
    ok &= line("Python primitives (int, float, repr, %, hash, semver, regex)", p, t, f, f"({took:.0f}s)")

    rows, took = pytest("tests/sql/test_mapper.py")
    p, t, f = tally(rows)
    ok &= line("SQL mapper vs the official SDK mapper", p, t, f, f"({took:.0f}s)")

    rows, took = pytest("tests/sql/test_security.py", "tests/sql/test_properties.py")
    p, t, f = tally(rows)
    ok &= line("Security (search_path, roles) and atomic reload properties", p, t, f, f"({took:.0f}s)")

    env = ROOT / "demos/.env"
    if env.exists():
        vals = dict(re.findall(r"^\s*(?:export\s+)?([A-Z_]+)=['\"]?([^'\"\n]*)", env.read_text(), re.M))
        if vals.get("FLAGSMITH_API_URL") and vals.get("PROD_SERVER_KEY"):
            sample = os.environ.get("PROOF_PARITY_SAMPLE", "1000")
            cmd = [str(ROOT / ".venv/bin/pgsmith"), "parity", "--api", vals["FLAGSMITH_API_URL"],
                   "--server-key", vals["PROD_SERVER_KEY"],
                   "--population", "SELECT identifier, traits FROM app.users", "--sample", sample]
            appdb = f"postgresql://postgres:pgfs@127.0.0.1:{os.environ.get('APPDB_PORT', '55433')}/postgres"
            penv = {**os.environ, "PGSMITH_DSN": os.environ.get("PROOF_PARITY_DSN", appdb)}
            r = subprocess.run(cmd, cwd=ROOT, env=penv, capture_output=True, text=True, check=False, timeout=900)
            out = r.stdout.strip().splitlines()
            last = next((x for x in out if x.startswith("parity ")), (out or r.stderr.strip().splitlines() or ["no output"])[-1])
            ok &= r.returncode == 0
            print(f"  {mark(r.returncode == 0)}  Live parity vs self-hosted Flagsmith ({sample} identities)   {last[:80]}")
    else:
        print("  ----  Live parity: skipped (run `make quickstart` first; it writes demos/.env)")

    print("\n" + ("all checks passed" if ok else "SOME CHECKS FAILED") + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
