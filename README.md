<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
    <img alt="pgsmith" src="assets/logo-light.svg" width="380">
  </picture>
</p>

<h3 align="center">Flagsmith feature flags, evaluated inside Postgres.</h3>

<p align="center">
  <b>A complete Flagsmith engine that runs where your data lives.</b><br>
  The same answers as Flagsmith's own engine · compiled to SQL the planner inlines · keeps itself in sync
</p>

<p align="center">
  <a href="https://github.com/SriPrarabdha/pgsmith/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/SriPrarabdha/pgsmith/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <img alt="Flagsmith engine tests: 230/230" src="https://img.shields.io/badge/Flagsmith%20engine%20tests-230%2F230-8B5CF6">
  <img alt="Live parity: 0 mismatches" src="https://img.shields.io/badge/live%20parity-0%20mismatches-2ea44f">
  <img alt="PostgreSQL 14 to 18" src="https://img.shields.io/badge/PostgreSQL-14%E2%80%9318-336791?logo=postgresql&logoColor=white">
  <img alt="Supabase via pg_tle" src="https://img.shields.io/badge/Supabase-pg__tle-3FCF8E?logo=supabase&logoColor=white">
  <img alt="Licence: BSD-3-Clause" src="https://img.shields.io/badge/licence-BSD--3--Clause-blue">
</p>

<p align="center">
  <a href="#quickstart">Quickstart</a> ·
  <a href="examples/">Examples</a> ·
  <a href="docs/README.md">Docs</a> ·
  <a href="docs/flagshift.md">FlagShift</a> ·
  <a href="docs/how-it-works.md">How it works</a> ·
  <a href="bench/RESULTS.md">Benchmarks</a> ·
  <a href="SECURITY.md">Security</a>
</p>

<p align="center">
  <a href="https://youtu.be/dwxJUWwjV-E"><img alt="Watch the demo on YouTube: a multivariate experiment run end to end inside Postgres, and FlagShift catching a bad release" src="assets/demo-video.jpg" width="720"></a><br>
  <a href="https://youtu.be/dwxJUWwjV-E"><b>▶ Watch the demo on YouTube (2:45)</b></a> (captioned; the experiment's traffic is simulated; also as an <a href="demos/pgsmith-launch.mp4">mp4</a>)
  &nbsp;·&nbsp; <a href="https://sriprarabdha.github.io/pgsmith-playground/"><b>Try it live in your browser</b></a>
</p>

<p align="center">
  <b>Live playground:</b> PostgreSQL 19 runs in your browser with the pgsmith 0.1.0 release installed. Write your
  own SQL against it, run Flagsmith's 230 engine tests (then break pgsmith and watch them fail), compare it with
  Flagsmith's Python engine on made-up inputs, and load a live environment from Flagsmith's API. No install:
  <a href="https://sriprarabdha.github.io/pgsmith-playground/">sriprarabdha.github.io/pgsmith-playground</a>
</p>

<p align="center">
  <a href="https://sriprarabdha.github.io/pgsmith-playground/#/tests"><img alt="The playground's Tests page: Flagsmith's 230 engine tests pass on both tiers; Break pgsmith turns 74 cases red on each tier; Repair turns them green again" src="assets/playground-tests.gif" width="720"></a>
</p>

---

```sql
-- every flag for one user, from any query, view, policy or job
SELECT * FROM flagsmith.flags('user-42', '{"plan": "pro", "country": "IN"}');

-- who in my user table gets the new checkout, and why
SELECT f.reason, count(*)
FROM app.users u, LATERAL flagsmith.flags(u.id::text, u.traits) f
WHERE f.feature = 'new_checkout' AND f.enabled
GROUP BY 1;

-- rank search results by the experiment arm this user is in, in the same query
WITH v AS MATERIALIZED (SELECT flagsmith.variant('search_ranking', $1, $2) AS arm)
SELECT p.* FROM products p, v
ORDER BY CASE v.arm WHEN 'boosted' THEN p.relevance * p.popularity ELSE p.relevance END DESC;
```

pgsmith keeps a read-only replica of your [Flagsmith](https://github.com/Flagsmith/flagsmith) environments in Postgres and
evaluates flags there: segments, every operator, percentage splits, multivariate variants, segment and identity
overrides, and flag dependencies. It is pure SQL, so it installs on **Supabase** and **Amazon RDS** as a Trusted
Language Extension and on any **PostgreSQL 14–18** as a plain extension.

## Try it in two minutes

1. Open the playground's [Tests page](https://sriprarabdha.github.io/pgsmith-playground/#/tests) and press **Run the 230 cases**. Your browser downloads Flagsmith's
   engine-test-data from Flagsmith's repository and evaluates every case on both tiers in PostgreSQL, running in
   the page. Then press **Break it and run the cases**: it replaces one hashing function and 74 cases fail on each
   tier. **Repair it and run the cases** puts it back.
2. On the same page, press **Make up 300 inputs and compare**. It installs Flagsmith's own engine,
   `flagsmith-flag-engine`, from PyPI into Pyodide and checks pgsmith against it on inputs made up on the spot.
3. In the [SQL console](https://sriprarabdha.github.io/pgsmith-playground/#/sql), run the examples *Row-level security gated by a flag* and *EXPLAIN a flag check
   over 10,000 users*, or write your own SQL.
4. Watch the [2:45 video](https://youtu.be/dwxJUWwjV-E) for the whole stack: Flagsmith, Supabase, an experiment, and
   FlagShift catching a bad release. Run that stack yourself with [`make quickstart`](#quickstart).

## Why

- **Flags where your data is.** Use flags in policies, reports, batch jobs and ranking queries, with no SDK and no
  network call. A whole user table is evaluated in one parallel query: 1M users × 50 flags in 6 seconds.
- **See who a change moves before you ship it.** [FlagShift](docs/flagshift.md) is a `terraform plan` for flags. It
  evaluates the live and the proposed configuration over your real users, in a CLI or as a pull-request comment.
  Change Requests are a paid Flagsmith feature (Scale-Up and Enterprise); FlagShift gives open-source self-hosters a
  review step.
- **Postgres that keeps itself in sync.** A small service follows Flagsmith's webhooks, or on Supabase the database
  fetches its own configuration with pg_cron. Every change is one transaction, and if Flagsmith is down the last
  configuration keeps serving.
- **Experiments from SQL.** Record exposures and conversions in SQL; pgsmith delivers them to Flagsmith
  Experimentation in the SDK's format.
- **Provably the same answers.** It passes Flagsmith's own engine test suite, and it agrees with the official engine
  on thousands of random configurations and with your live Flagsmith on your real users.
- **A doctor for the whole setup.** `pgsmith doctor` checks the Flagsmith settings pgsmith depends on (identity
  overrides in local evaluation, consistent hashing), as well as sync freshness and parity, and says how to fix each.
- **It checks Flagsmith too.** Comparing Flagsmith's own engines found the Node SDK disagreeing with the API, now
  [reported upstream](#giving-back-to-flagsmith) with new engine-test-data cases.

## Why not just use the SDK?

Keep using it in your application. pgsmith is for the places an SDK cannot reach:

| Where | With an SDK | With pgsmith |
|---|---|---|
| Row-level security | a policy cannot call your application | `USING (checkout = (SELECT my_checkout()))` ([example](examples/01_rls_policy.sql)) |
| Ranking and search | fetch the arm, pass it into SQL, and keep two code paths in step | the arm picks the `ORDER BY` in the same query ([demo](demos/search_ab/)) |
| Backfills and batch jobs | 100,000 SDK calls from a script | one parallel `CREATE TABLE AS`, bucketed the same way ([example](examples/02_backfill_assignments.sql)) |
| Analytics and reports | export flag state, then join it | join live flag state with your tables ([example](examples/03_analytics_by_flag.sql)) |
| Reviewing a change | a diff of the configuration | who the change moves, over your real users ([FlagShift](docs/flagshift.md)) |

## How pgsmith uses Flagsmith

Flagsmith stays the source of truth. You manage flags, segments and experiments in Flagsmith as usual, and pgsmith
makes them usable inside Postgres.

- **Configuration.** pgsmith reads Flagsmith's environment document (`GET /api/v1/environment-document/` with a
  server-side key). It gets there through a sync service that follows Flagsmith's webhooks, through pg_cron from
  inside Supabase, or from a file written by the official Flagsmith CLI (`flagsmith get -e environment`).
- **Evaluation.** pgsmith implements the rules of Flagsmith's engine (`flagsmith-flag-engine` 11.1.2): segments, every
  operator, percentage splits, multivariate variants, identity overrides and flag dependencies. It is checked
  against Flagsmith's [engine-test-data](https://github.com/Flagsmith/engine-test-data) and the official engine, and,
  user by user, against a running Flagsmith's `/identities/` API ([Proof](#proof)).
- **Experimentation.** `flagsmith.track_exposure()` and `track_event()` record who saw which variant and what they
  did. pgsmith delivers both to Flagsmith Experimentation in the format the SDKs use. The
  [search A/B demo](demos/search_ab/) runs the hackathon's four steps from SQL: a multivariate flag, a metric, a
  traffic split and shipping the winner. Its traffic is simulated.
- **Changes.** [FlagShift](docs/flagshift.md) plans a flag change over your users, then `flagshift apply` writes it
  through Flagsmith's Admin API.
- **Settings.** `pgsmith doctor` reads the environment's own Flagsmith settings ("Use identity overrides in local
  evaluation", "Use consistent hashing") and says when they change pgsmith's answers.
- **Self-hosted.** `make quickstart` runs open-source Flagsmith in Docker next to Supabase Postgres.

## Quickstart

In a clone of this repository, with Docker:

```bash
make quickstart
```

This starts self-hosted Flagsmith and a Supabase Postgres, seeds a demo project (two environments, segments, identity
overrides), installs pgsmith the way Supabase would (pg_tle), loads 100,000 demo users and syncs. It takes about a
minute once the images are downloaded. Then:

```bash
psql postgresql://postgres:pgfs@127.0.0.1:55433/postgres \
  -c "SELECT feature, enabled, value, reason FROM flagsmith.flags('user42', '{\"plan\": \"pro\"}')"

PGSMITH_DSN=postgresql://postgres:pgfs@127.0.0.1:55433/postgres \
  .venv/bin/flagshift plan --env production --promote-from staging --population app.users
```

<p align="center">
  <img alt="flagshift plan output: who a staging to production promotion moves, and why" src="assets/flagshift-plan.svg" width="900">
</p>

Your numbers will differ: splits hash each environment's own key, which is the point of the `dark_mode` warning.

## Use it on your database

| Where | Install |
|---|---|
| **Supabase**, **Amazon RDS / Aurora** | `curl -sL https://github.com/SriPrarabdha/pgsmith/releases/download/v0.1.0/pgsmith--0.1.0.pgtle.sql \| psql "$DATABASE_URL"` (pg_tle) |
| **Any PostgreSQL 14–18** | copy `pgsmith--0.1.0.sql` and `pgsmith.control` from the [release](https://github.com/SriPrarabdha/pgsmith/releases/tag/v0.1.0) into `$(pg_config --sharedir)/extension/` (or `make install` from a clone), then `CREATE EXTENSION pgsmith;` |
| **database.dev** | `dbdev publish` from the release's `pgsmith-0.1.0-dbdev.tar.gz`, then `select dbdev.install('<handle>@pgsmith')` |
| **From a clone** | `python3 extension/build.py` writes all of these to `extension/dist/` |

Then keep it in sync, with the service or from inside the database:

```bash
export PGSMITH_DSN=postgresql://...  FLAGSMITH_WEBHOOK_SECRET=...        # a flagsmith_loader role; the webhook secret
pgsmith serve --api https://flagsmith.example.com/api/v1/ --server-key ser.xxx   # signed webhooks + polling
```

```sql
select vault.create_secret('ser.xxx', 'flagsmith_production');           -- Supabase: no service at all
select flagsmith.add_remote_source('production', 'https://flagsmith.example.com/api/v1/', 'flagsmith_production');
select flagsmith.schedule_sync('30 seconds');
```

Then check the whole setup with `pgsmith doctor`, Flagsmith's own settings included. It catches identity overrides
left out of the environment document, and percentage splits that Flagsmith's API hashes differently from the SDKs, and
it says how to fix each ([doctor](docs/operations.md#doctor)).

Step by step: [install](docs/install.md) · [sync](docs/sync.md) · [SQL reference and roles](docs/sql-reference.md) ·
[experiments](docs/experiments.md) · [operations](docs/operations.md).

## How it works

```mermaid
flowchart LR
  FS["Flagsmith<br/>(self-hosted or cloud)"] -->|environment document| SYNC["pgsmith serve<br/>or pg_cron in Postgres"]
  SYNC -->|one transaction| SNAP[("immutable<br/>snapshots")]
  SNAP --> COMP["compiler:<br/>SQL functions the planner inlines"]
  SNAP --> INT["interpreter"]
  COMP --> APP["flagsmith.flags() in your queries,<br/>policies, views and jobs"]
  INT --> APP
  APP -->|track_exposure, track_event| Q[("event queue")]
  Q -->|batches| FS
  SNAP --> SHIFT["FlagShift:<br/>plan, apply, pin"]
  SHIFT -->|Admin API| FS
```

Each configuration is normalised into immutable snapshot tables and compiled into a SQL function. Condition values
are parsed at load, segments are evaluated once per identity, and constant `IN` lists are hashed; the planner inlines
the function into your query and runs it in parallel. A PL/pgSQL interpreter serves any snapshot and is the
correctness baseline. Details: [how it works](docs/how-it-works.md).

## Proof

| Checked against | Result |
|---|---|
| Flagsmith's [engine-test-data](https://github.com/Flagsmith/engine-test-data) v3.13.2 | **230/230** cases |
| The official engine (flagsmith-flag-engine 11.1.2) on random configurations | **5,000** configurations, both tiers, **0** differences |
| The official SDK's mapper, for in-database sync | **10,000** documents (half deliberately broken), **0** differences |
| A live self-hosted Flagsmith 2.295.2, through the official SDK | **10,000** identities × every flag, **0** mismatches |
| Counterexamples from fuzzing and from comparing Flagsmith's engines, as engine-test-data cases ([tests/regressions](tests/regressions/)) | **9** cases, official engine and both tiers |
| The [examples](examples/), against the official SDK's local evaluation | every flag of 303 users, identity overrides included, **0** differences |

CI runs all of it on PostgreSQL 14, 15, 16, 17 and 18 and on Supabase's image through pg_tle, in a non-C locale.
`make db && make proof` reruns the table in one command and prints a summary (with `make quickstart` running, it
adds a live parity check). `pgsmith parity` checks your own live Flagsmith against your own users.

**What fuzzing found.** Fuzzing finds real bugs: three this week, each now fixed and pinned as a regression case. Python's `''.split(',')` is `['']`, but Postgres' `string_to_array('', ',')` is empty,
so `IN ''` missed empty values on every version. `E'\v'` is a vertical tab in PostgreSQL 17 but the letter `v` before
it, so `float('21\v')` failed on 14–16. `power(10::numeric, -n)` is inexact for large `n` before PostgreSQL 16,
which changed `repr()` of tiny floats on 14 and 15.

## Giving back to Flagsmith

Re-implementing Flagsmith's engine meant checking it closely, and some of what turned up matters to Flagsmith itself
([details](docs/upstream.md)):

- **Flagsmith's engines disagree.** The Node SDK (9.5.0, local evaluation) and the Python engine behind Flagsmith's
  API put different users in a segment for `IN` conditions on integer `0`, on a JSON list of numbers, and on an
  empty string. This is confirmed against a live Flagsmith API and reported upstream:
  [Flagsmith/flagsmith-nodejs-client#335](https://github.com/Flagsmith/flagsmith-nodejs-client/issues/335). A CI job
  reruns the comparison on every push ([tests/engines](tests/engines/cross_engine.py)).
- **Five new engine-test-data cases**, contributed upstream in
  [Flagsmith/engine-test-data#67](https://github.com/Flagsmith/engine-test-data/pull/67) ([tests/regressions](tests/regressions/)).
  No version of engine-test-data covers these conditions, which is how the Node SDK passes the suite while
  disagreeing with the API.

## Performance

| Flagsmith's Edge Proxy benchmark profile (50 features, 15 segments, 750 overrides) | |
|---|---|
| 1M users × 50 flags, 8 parallel workers | **5.95 s** (8.4M flag evaluations/s) |
| One identity, all 50 flags, one core | **47 µs** (official Python engine: 204 µs) |
| Point lookup, one flag / all flags | 0.28 ms / 0.47 ms |
| In-database sync pass on Supabase, unchanged / changed | 22 ms / 39 ms |
| Record an exposure (32 clients) | 30,000/s; 113,000/s with `synchronous_commit = off` |

Full tables and scripts: [bench/RESULTS.md](bench/RESULTS.md), [bench/STRETCH.md](bench/STRETCH.md).

## Security

- No pgsmith routine resolves names through the caller's `search_path`. A test plants 727 lookalike built-in
  functions and operators ahead of `pg_catalog`, and none is ever called.
- Least-privilege roles (`flagsmith_reader`, `flagsmith_tracker`, `flagsmith_planner`, `flagsmith_loader`), tested
  action by action. Nothing is granted to `PUBLIC`.
- Configuration values never become code, and server-side keys stay in Vault.

[SECURITY.md](SECURITY.md) has the threat model, the test behind each claim, and the decisions left to you.

## Related projects

| | Evaluates in | Full flags (values, variants, overrides) | Checked against engine-test-data |
|---|---|---|---|
| **pgsmith** | Postgres (SQL) | yes | yes, 230/230 |
| Flagsmith SDKs, local evaluation | your application | yes | yes |
| [Flagsmith Edge Proxy](https://github.com/Flagsmith/edge-proxy) | a proxy service | yes | yes |
| [flagsmith-sql-flag-engine](https://github.com/Flagsmith/flagsmith-sql-flag-engine) | ClickHouse (SQL) | segment membership only | yes |
| [KirioXX/pg_flagsmith](https://github.com/KirioXX/pg_flagsmith) | Postgres, wrapping the Flagsmith Rust client | enabled state only | not stated |

## Repository

```
extension/sql/   the extension, in load order         tools/pgsmith/   pgsmith and flagshift (Python)
extension/       build.py: plain, pg_tle, database.dev tests/           conformance, fuzzing, security, Supabase
docs/            guides and reference                  bench/           benchmark profile, runners, results
demos/           FlagShift and search A/B walkthroughs infra/           Flagsmith + Supabase Postgres (compose)
examples/        RLS, backfill, analytics (CI-tested)  video/           the demo video's source (Remotion)
action/          the FlagShift GitHub Action           scripts/         quickstart, reinstall, test matrix
```

## Contributing

Issues and pull requests are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) explains the development setup and the
conformance rules every change keeps. Please report vulnerabilities privately (see [SECURITY.md](SECURITY.md)).

## Licence

[BSD-3-Clause](LICENSE), the same licence as Flagsmith.

Built for [Toggle Wars](https://www.wemakedevs.org/hackathons/flagsmith), the Flagsmith Experimentation Hackathon
(Track 3: Build on Open Source Flagsmith). Flagsmith is a trademark of its owners; pgsmith is an independent
community project.
