# Changelog

## Unreleased

### Fixed
- `flagsmith.unpin()` now serves the configuration the source sent last. When Flagsmith went back to an earlier
  configuration (the load reused an older snapshot), unpin served the highest snapshot id instead, which was the
  change that had been reverted. A revert that arrives while pinned is now recorded too. Found with the
  [playground](https://sriprarabdha.github.io/pgsmith-playground/)'s SQL examples.

## 0.1.0 (2026-11-29)

The first release.

**Evaluation**
- Flagsmith flag evaluation inside PostgreSQL, matching `flag_engine.get_evaluation_result` (flagsmith-flag-engine
  11.1.2): every operator, splits, multivariate variants, segment and identity overrides, flag dependencies.
- Two tiers: a PL/pgSQL interpreter, and a compiler that turns each snapshot into an inlinable, parallel-safe
  SQL-standard function.
- Atomic, deduplicated snapshot loads; pin and unpin; health; garbage collection.

**Sync**
- `pgsmith sync` / `pgsmith serve`: the sync service, with signed webhooks and polling, using the official SDK's
  mapper.
- In-database sync for Supabase: a SQL port of the SDK's mapper, the http or pg_net transport, Vault-held keys,
  pg_cron scheduling.

**Experiments**
- An exposure and event queue (`track_exposure`, `track_event`, `track_variant`), delivered to Flagsmith's events API
  from the database or by `pgsmith events`.

**FlagShift**
- `flagshift plan / apply / pin / unpin / history`, plans in SQL, and a GitHub Action that comments plans on pull
  requests.

**Packaging**
- A plain extension (PGXS), a pg_tle installer (Supabase, Amazon RDS / Aurora) and a database.dev package.
- Least-privilege roles: `flagsmith_reader`, `flagsmith_tracker`, `flagsmith_planner`, `flagsmith_loader`.

**Operations**
- `pgsmith doctor` / `flagsmith.doctor()`: checks each environment, Flagsmith's own settings included ("Use identity
  overrides in local evaluation", "Use consistent hashing"), and says how to fix what it finds; exits 1 on failure.
- `pgsmith load FILE`: environment documents from files, such as the official Flagsmith CLI's
  `flagsmith get -e environment` output.

**Examples**
- `examples/`: a Supabase RLS policy gated by a flag, a backfill, and analytics, each run in CI and checked against
  the official SDK.

**Verification**
- 230/230 engine-test-data cases; differential fuzzing against the official engine and the official SDK mapper; live
  parity against self-hosted Flagsmith 2.295.2; PostgreSQL 14–18 and Supabase in CI.
- `make proof`: the whole Proof table in one command.
- `tests/regressions`: fuzzer and cross-engine counterexamples in engine-test-data format, replayed on both tiers.
- A CI job comparing the Node SDK's engine with engine-test-data and the regression cases.

**Fixed**
- Found by fuzzing: `IN ""` never matched an empty value (`string_to_array('', ',')` is empty; Python's `''.split(',')` is `['']`).
- Found by fuzzing: numeric condition values with a vertical tab failed to parse on PostgreSQL 14–16 (`E'\v'` is `v` there).
- Found by fuzzing: `repr()` of very small floats was off by one digit on PostgreSQL 14–15 (`power(10::numeric, -n)` is inexact).
- `health()` reported parity results left by a removed environment with the same key.

**Upstream**
- Flagsmith/flagsmith-nodejs-client#335: the Node SDK's `IN` disagrees with Flagsmith's API.
- Flagsmith/engine-test-data#67: five `IN` cases.
