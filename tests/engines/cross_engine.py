"""Do Flagsmith's own engines agree? Run engine-test-data and pgsmith's regression cases through the Node SDK's
engine (@flagsmith/nodejs, local evaluation) and compare with the expected results, which are the Python engine's
(flagsmith-flag-engine: Flagsmith's API and the Python SDK).

    npm install --prefix /tmp/fs-node @flagsmith/nodejs@9.5.0
    .venv/bin/python tests/engines/cross_engine.py /tmp/fs-node/node_modules/@flagsmith/nodejs

Prints a Markdown report. With --expect FILE, exits 1 unless the disagreements are exactly the ones listed there.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tests import corpus  # noqa: E402


def _expected(case: dict) -> tuple[dict, list]:
    flags = {n: [f["enabled"], f.get("value")] for n, f in case["result"]["flags"].items()}
    return flags, sorted(s["name"] for s in case["result"]["segments"])


def _conditions(case: dict) -> str:
    out = []
    for seg in case["context"].get("segments", {}).values():
        stack = list(seg["rules"])
        while stack:
            r = stack.pop()
            stack.extend(r.get("rules", []))
            out += [f'{c["property"]} {c["operator"]} {json.dumps(c.get("value"))}' for c in r.get("conditions", [])]
    return "; ".join(out)[:90]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("node_package", help="path to an installed @flagsmith/nodejs (or flagsmith-nodejs) package")
    ap.add_argument("--expect", type=pathlib.Path, help="JSON list of the case names expected to disagree")
    a = ap.parse_args()
    version = json.loads((pathlib.Path(a.node_package) / "package.json").read_text())["version"]

    sources = {"engine-test-data": corpus.cases(), "pgsmith regressions": sorted((ROOT / "tests/regressions").glob("*.jsonc"))}
    with tempfile.TemporaryDirectory() as d:
        files, origin, cases = [], {}, {}
        for src, paths in sources.items():
            for p in paths:
                case = corpus.load_case(p)
                f = pathlib.Path(d) / (p.stem + ".json")
                f.write_text(json.dumps(case))
                files.append(str(f))
                origin[f.name], cases[f.name] = src, case
        out = subprocess.run(["node", str(ROOT / "tests/engines/node_engine.mjs"), a.node_package, *files],
                             capture_output=True, text=True, check=True).stdout

    differ = []
    for line in out.splitlines():
        got = json.loads(line)
        flags, segments = _expected(cases[got["case"]])
        if "error" in got or got["flags"] != flags or got["segments"] != segments:
            differ.append((got["case"], segments, got.get("segments"), got.get("error")))

    print(f"# Flagsmith engines: Python (flagsmith-flag-engine) vs Node (@flagsmith/nodejs {version})\n")
    for src, paths in sources.items():
        n = sum(1 for c, *_ in differ if origin[c] == src)
        print(f"- {src}: {len(paths) - n}/{len(paths)} cases agree")
    if differ:
        print("\n| Case | Condition | Python (expected) segments | Node segments |\n|---|---|---|---|")
        for c, want, got, err in differ:
            print(f"| `{c.removesuffix('.json')}` ({origin[c]}) | `{_conditions(cases[c])}` | {want} | "
                  f"{err or got} |")
    if a.expect:
        expected = set(json.loads(a.expect.read_text()))
        found = {c.removesuffix(".json") for c, *_ in differ}
        if found != expected:
            print(f"\nunexpected: {sorted(found - expected)}; no longer differ: {sorted(expected - found)}")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
