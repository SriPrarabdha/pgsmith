-- Backfill: every user's flag state, written to a table in one parallel query, bucketed exactly as the SDKs do.
--
-- Splits hash "<environment key>_<identifier>" the way Flagsmith's SDKs do, so these rows agree with what each user
-- gets from the app. Check any sample against the official SDK with:
--   pgsmith parity --population "SELECT identifier, traits FROM app.users" --sample 10000
--
--   psql postgresql://postgres:pgfs@127.0.0.1:55433/postgres -f examples/02_backfill_assignments.sql

SET jit = off;  -- whole-table evaluations: JIT compiles the generated expressions for ~2 s and saves nothing

CREATE SCHEMA IF NOT EXISTS examples;
DROP TABLE IF EXISTS examples.flag_assignments;

-- one row per user and flag, with the engine's reason (DEFAULT, TARGETING_MATCH; segment=..., SPLIT; weight=...)
CREATE TABLE examples.flag_assignments AS
SELECT u.identifier, f.feature, f.enabled, f.value #>> '{}' AS value, f.variant, f.reason,
       (SELECT s.snapshot_id FROM flagsmith.health() s WHERE s.is_default) AS snapshot_id
FROM app.users u, LATERAL flagsmith.flags(u.identifier, u.traits) f;

CREATE INDEX ON examples.flag_assignments (feature, value);

-- the dark_mode rollout: a 25% percentage split
SELECT enabled, reason, count(*) AS users, round(100.0 * count(*) / sum(count(*)) OVER (), 1) AS pct
FROM examples.flag_assignments WHERE feature = 'dark_mode'
GROUP BY 1, 2 ORDER BY 3 DESC;

-- new_checkout: who gets which version, and why
SELECT value, reason, count(*) AS users
FROM examples.flag_assignments WHERE feature = 'new_checkout'
GROUP BY 1, 2 ORDER BY 3 DESC;
