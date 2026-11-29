-- The doctor: checks the setup pgsmith depends on, including settings that live in Flagsmith, and says how to fix
-- each problem. health() is the machine-readable status; doctor() is the explanation.

-- The environment document settings that change what pgsmith (and the SDKs in local evaluation) can serve.
CREATE FUNCTION flagsmith._document_settings(doc json) RETURNS jsonb
LANGUAGE sql IMMUTABLE PARALLEL SAFE
SET search_path = pg_catalog, flagsmith, pg_temp AS $$
  SELECT jsonb_strip_nulls(jsonb_build_object(
    'use_identity_overrides_in_local_eval', (doc -> 'use_identity_overrides_in_local_eval')::jsonb,
    'use_identity_composite_key_for_hashing', (doc -> 'use_identity_composite_key_for_hashing')::jsonb,
    'hide_disabled_flags', (doc -> 'hide_disabled_flags')::jsonb,
    'updated_at', (doc -> 'updated_at')::jsonb))
$$;

-- Record them for an environment (load_document() and the sync service call this after each document).
CREATE FUNCTION flagsmith.record_document_settings(env text, settings jsonb) RETURNS void
LANGUAGE sql VOLATILE SECURITY DEFINER
SET search_path = pg_catalog, flagsmith, pg_temp AS $$
  UPDATE flagsmith.environment e
  SET doc_settings = (SELECT jsonb_object_agg(k, v) FROM jsonb_each(settings) AS t(k, v)
                      WHERE k IN ('use_identity_overrides_in_local_eval', 'use_identity_composite_key_for_hashing',
                                  'hide_disabled_flags', 'updated_at'))
  WHERE e.env_key = env AND jsonb_typeof(settings) = 'object'
$$;

-- '42 s', '3 min', '5 h', '2 d': how long ago, for people.
CREATE FUNCTION flagsmith._ago(i interval) RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE
SET search_path = pg_catalog, flagsmith, pg_temp AS $$
  SELECT CASE WHEN i IS NULL THEN 'never'
              WHEN extract(epoch FROM i) < 120 THEN round(extract(epoch FROM i))::bigint || ' s'
              WHEN extract(epoch FROM i) < 7200 THEN round(extract(epoch FROM i) / 60)::bigint || ' min'
              WHEN extract(epoch FROM i) < 172800 THEN round(extract(epoch FROM i) / 3600)::bigint || ' h'
              ELSE round(extract(epoch FROM i) / 86400)::bigint || ' d' END
$$;

CREATE FUNCTION flagsmith.doctor(env text DEFAULT NULL, stale_after interval DEFAULT '5 minutes')
RETURNS TABLE (environment text, topic text, status text, detail text, fix text)
LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path = pg_catalog, flagsmith, pg_temp AS $$
DECLARE
  h record; e flagsmith.environment; s record; src record; pr record; w record; q record;
  n_io bigint; has_cron boolean := to_regclass('cron.job') IS NOT NULL; cron_active boolean; label text;
BEGIN
  FOR h IN SELECT * FROM flagsmith.health(stale_after) hh
           WHERE env IS NULL OR env IN (hh.env_key, hh.alias, hh.name) LOOP
    SELECT * INTO e FROM flagsmith.environment ee WHERE ee.env_key = h.env_key;
    label := coalesce(h.alias, h.name, h.env_key);
    environment := label;

    -- configuration
    IF h.snapshot_id IS NULL THEN
      topic := 'configuration'; status := 'fail'; detail := 'no configuration loaded';
      fix := 'run `pgsmith sync`, or flagsmith.add_remote_source() and flagsmith.sync_run()';
      RETURN NEXT; CONTINUE;
    END IF;
    topic := 'configuration'; status := 'ok'; fix := NULL;
    detail := format('serving snapshot %s, loaded %s ago from %s', h.snapshot_id,
                     flagsmith._ago(clock_timestamp() - h.loaded_at), h.source);
    RETURN NEXT;

    -- freshness
    topic := 'freshness';
    IF h.age > stale_after THEN
      status := 'warn';
      detail := format('last sync or check %s ago (stale after %s)', flagsmith._ago(h.age), stale_after);
      fix := 'check the sync service (`pgsmith serve`) or SELECT * FROM flagsmith.sync_status()';
    ELSE
      status := 'ok'; detail := format('last sync or check %s ago', flagsmith._ago(h.age)); fix := NULL;
    END IF;
    RETURN NEXT;

    -- pinned
    IF h.pinned THEN
      topic := 'pinned'; status := 'warn';
      detail := 'pinned: syncs load new configurations but do not serve them';
      fix := format('SELECT flagsmith.unpin(%L) once the incident is over', label);
      RETURN NEXT;
    END IF;

    -- identity overrides: only in the document when Flagsmith is told to put them there
    topic := 'identity overrides';
    SELECT CASE WHEN json_typeof(sn.identity_overrides) = 'object'
                THEN (SELECT count(*) FROM json_object_keys(sn.identity_overrides)) ELSE 0 END
      INTO n_io FROM flagsmith.snapshot sn WHERE sn.snapshot_id = h.snapshot_id;
    IF e.doc_settings IS NULL OR NOT e.doc_settings ? 'use_identity_overrides_in_local_eval' THEN
      status := 'info'; fix := NULL;
      detail := format('%s identity overrides served; loaded from an evaluation context, so Flagsmith''s '
                       'environment settings are unknown', n_io);
    ELSIF e.doc_settings -> 'use_identity_overrides_in_local_eval' = 'false'::jsonb THEN
      status := 'warn';
      detail := 'Flagsmith leaves identity overrides out of this environment''s document, so pgsmith, like the SDKs '
                'in local evaluation, never applies them; Flagsmith''s API does';
      fix := 'Flagsmith > Environment Settings > SDK Settings > turn on "Use identity overrides in local evaluation"';
    ELSE
      status := 'ok'; fix := NULL;
      detail := format('%s identity overrides served, as in Flagsmith', n_io);
    END IF;
    RETURN NEXT;

    -- the identity key that percentage splits hash
    topic := 'split hashing';
    IF e.doc_settings -> 'use_identity_composite_key_for_hashing' = 'false'::jsonb THEN
      status := 'warn';
      detail := 'Flagsmith''s API hashes this environment''s splits by internal identity ids, while pgsmith and the '
                'SDKs in local evaluation hash "<environment key>_<identifier>": a user can land in different buckets';
      fix := 'Flagsmith > Environment settings > turn on "Use consistent hashing" '
             '(use_identity_composite_key_for_hashing)';
    ELSE
      status := 'ok'; fix := NULL;
      detail := format('splits hash "%s_<identifier>", as the SDKs do', h.env_key);
    END IF;
    RETURN NEXT;

    -- compiled or interpreted
    topic := 'evaluation';
    IF h.compiled THEN
      status := 'ok'; detail := 'compiled to SQL the planner inlines'; fix := NULL;
    ELSE
      status := 'warn'; detail := 'served by the interpreter: ' || coalesce(h.interpreted_reason, 'not compiled');
      fix := 'correct, but slower; see docs/how-it-works.md for what is not compiled';
    END IF;
    RETURN NEXT;

    -- load warnings and errors
    SELECT count(*) FILTER (WHERE sw.severity = 'error') AS errors, count(*) FILTER (WHERE sw.severity = 'warning') AS warnings,
           string_agg(DISTINCT sw.code, ', ') AS codes
      INTO w FROM flagsmith.snapshot_warning sw WHERE sw.snapshot_id = h.snapshot_id;
    topic := 'configuration warnings';
    IF w.errors > 0 THEN
      status := 'fail'; detail := format('%s errors, %s warnings: %s', w.errors, w.warnings, w.codes);
      fix := 'docs/how-it-works.md#known-divergences explains each code';
    ELSIF w.warnings > 0 THEN
      status := 'warn'; detail := format('%s warnings: %s', w.warnings, w.codes);
      fix := 'docs/how-it-works.md#known-divergences explains each code';
    ELSE
      status := 'ok'; detail := 'none'; fix := NULL;
    END IF;
    RETURN NEXT;

    -- live parity against Flagsmith
    topic := 'parity';
    SELECT * INTO pr FROM flagsmith.parity_run p
    WHERE p.env_key = h.env_key AND p.started_at >= e.created_at  -- not from a removed environment of the same key
    ORDER BY p.run_id DESC LIMIT 1;
    IF pr.run_id IS NULL THEN
      status := 'warn'; detail := 'never checked against your Flagsmith';
      fix := 'pgsmith parity --population "SELECT identifier, traits FROM your_users" --sample 10000';
    ELSIF pr.mismatches > 0 THEN
      status := 'fail';
      detail := format('%s mismatches in %s comparisons, %s ago', pr.mismatches, pr.flags_compared,
                       flagsmith._ago(clock_timestamp() - pr.started_at));
      fix := 'the details are in the parity output; please report them: github.com/SriPrarabdha/pgsmith/issues';
    ELSIF pr.snapshot_id IS DISTINCT FROM h.snapshot_id THEN
      status := 'warn';
      detail := format('0 mismatches over %s identities, but against snapshot %s, not the current %s',
                       pr.identities, pr.snapshot_id, h.snapshot_id);
      fix := 'rerun pgsmith parity';
    ELSE
      status := 'ok'; fix := NULL;
      detail := format('0 mismatches over %s identities x flags (%s comparisons), %s ago', pr.identities,
                       pr.flags_compared, flagsmith._ago(clock_timestamp() - pr.started_at));
    END IF;
    RETURN NEXT;

    -- how it is kept in sync
    topic := 'sync';
    SELECT * INTO src FROM flagsmith.remote_source r WHERE r.env_key = h.env_key ORDER BY r.name LIMIT 1;
    IF src.name IS NULL THEN
      status := 'info'; fix := NULL;
      detail := format('synced from outside the database (last source: %s)', h.source);
    ELSIF NOT src.enabled THEN
      status := 'warn'; detail := format('in-database source %s is disabled', src.name);
      fix := 'enable it, or remove it with flagsmith.remove_remote_source()';
    ELSIF src.consecutive_failures > 0 THEN
      status := 'fail';
      detail := format('in-database source %s failed %s times in a row: %s', src.name, src.consecutive_failures,
                       left(src.last_error, 200));
      fix := 'SELECT * FROM flagsmith.sync_status()';
    ELSE
      cron_active := false;
      IF has_cron THEN
        EXECUTE 'SELECT EXISTS (SELECT 1 FROM cron.job WHERE jobname = $1 AND active)' INTO cron_active
          USING 'pgsmith_sync';
      END IF;
      IF NOT cron_active THEN
        status := 'warn'; detail := format('in-database source %s, but no active pg_cron schedule', src.name);
        fix := 'SELECT flagsmith.schedule_sync(''30 seconds'')';
      ELSE
        status := 'ok'; fix := NULL;
        detail := format('in-database source %s on pg_cron, last success %s ago', src.name,
                         flagsmith._ago(clock_timestamp() - src.last_success_at));
      END IF;
    END IF;
    RETURN NEXT;

    -- experiment events waiting for delivery
    SELECT * INTO q FROM flagsmith.events_pending() ep WHERE ep.env_key = h.env_key;
    IF q.queued > 0 AND clock_timestamp() - q.oldest > stale_after THEN
      topic := 'events'; status := 'warn';
      detail := format('%s exposures and events queued, the oldest %s ago', q.queued,
                       flagsmith._ago(clock_timestamp() - q.oldest));
      fix := 'SELECT flagsmith.schedule_events(''10 seconds''), or run `pgsmith events`';
      RETURN NEXT;
    END IF;
  END LOOP;

  IF NOT FOUND AND env IS NOT NULL THEN
    environment := env; topic := 'configuration'; status := 'fail'; detail := 'no such environment'; fix := NULL;
    RETURN NEXT;
  END IF;

  -- session settings that matter for whole-table evaluation
  IF current_setting('jit') = 'on' THEN
    environment := NULL; topic := 'jit'; status := 'info';
    detail := 'jit is on: whole-table evaluations spend about 2 s compiling expressions and save nothing';
    fix := 'ALTER ROLE <reporting role> SET jit = off';
    RETURN NEXT;
  END IF;
END $$;
