# Giving back to Flagsmith

pgsmith re-implements Flagsmith's engine, so it checks Flagsmith's behaviour more closely than an ordinary user of it
does. These are the findings that matter beyond pgsmith. Each one is confirmed by running the engines involved, and
each can be reproduced with one command.

## 1. The Node SDK and the Python engine disagree on `IN`

Reported as [Flagsmith/flagsmith-nodejs-client#335](https://github.com/Flagsmith/flagsmith-nodejs-client/issues/335).

Flagsmith's API and the Python SDK evaluate with the Python engine (flagsmith-flag-engine). The Node SDK
(`@flagsmith/nodejs` 9.5.0, the latest; local evaluation) has its own engine, and for these segment conditions it
disagrees:

| Segment condition | Trait | Python engine (API, Python SDK) | Node SDK 9.5.0 |
|---|---|---|---|
| `level IN "0,1,2"` | `level = 0` | match | no match |
| `level IN "[1,2,3]"` | `level = 2` or `"2"` | match | no match |
| `t IN ""` | `t = ""` | match | no match |

So a Node service in local evaluation puts these users in a different segment than Flagsmith's API and the
dashboard's identity view do. This was checked against a live self-hosted Flagsmith 2.295.2: its API (remote
evaluation) and the Python SDK (local evaluation) serve the segment's value, and the Node SDK serves the default
([repro](../tests/engines/repro/)). Integer zero is an ordinary trait value (`orders = 0`, `tier = 0`).

The cause is in `evaluateIn` (`flagsmith-engine/segments/models.ts`):

```js
if (!traitValue || typeof traitValue === 'boolean') return false;       // 0 and "" are falsy in JavaScript
...
const parsed = JSON.parse(this.value);
if (Array.isArray(parsed)) return parsed.includes(traitValue.toString()); // [1,2,3].includes("2") is false
```

The Python engine never tests truthiness. It turns an integer trait (not a boolean) into its string, looks it up in a
set of strings, and builds that set from a JSON list with `str(v)` for each value. A fix needs a `null`/`undefined`
check in place of `!traitValue`, plus a string conversion of each parsed JSON value. That conversion must match
Python's `str()`: JavaScript's `String(1.0)` is `"1"`, but Python's `str(1.0)` is `"1.0"`.

Reproduce it:

```bash
npm install --prefix /tmp/fs-node @flagsmith/nodejs@9.5.0
.venv/bin/python tests/engines/cross_engine.py /tmp/fs-node/node_modules/@flagsmith/nodejs
```

The same run shows the Node SDK passing 227 of engine-test-data v3.13.2's 230 cases. The other three were added after
v3.12.1, the version its tests pin. The CI job "Flagsmith engines agree?" reruns the comparison on every push.

## 2. New engine-test-data cases

Contributed as [Flagsmith/engine-test-data#67](https://github.com/Flagsmith/engine-test-data/pull/67).

No version of engine-test-data covers the conditions above, which is why the Node SDK passes its suite while
disagreeing with the API. Five cases in [tests/regressions](../tests/regressions/) ([upstream.txt](../tests/regressions/upstream.txt))
are proposed for engine-test-data:

- `IN` on an integer `0`
- `IN` on a JSON list of numbers, with an integer trait and with a string trait
- `IN ""` against an empty trait and against another value

They follow engine-test-data's v3.13 conventions: `.jsonc`, `test_<operator>_condition_<scenario>__should_<outcome>`
names, Given/When/Then comments, and results written by flagsmith-flag-engine 11.1.2. They validate against its
`schema.json`, and four of the five fail on the Node SDK.

## 3. A Postgres dialect for flagsmith-sql-flag-engine (next)

[flagsmith-sql-flag-engine](https://github.com/Flagsmith/flagsmith-sql-flag-engine) translates segments to ClickHouse
SQL and invites other dialects. pgsmith's compiler already turns every segment operator into Postgres SQL that
matches Python's semantics, including the cases above. A Postgres dialect there would bring that work to Flagsmith's
own analytics path.
