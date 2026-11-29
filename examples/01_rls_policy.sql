-- Row-level security gated by a Flagsmith flag (Supabase).
--
-- Each signed-in user sees the checkout offers for the checkout version Flagsmith serves them
-- (new_checkout: v1 when the flag is off, v2, v2-enterprise...). Change the flag in Flagsmith,
-- and after the next sync the same query returns different rows. No application code is involved.
--
--   psql postgresql://postgres:pgfs@127.0.0.1:55433/postgres -f examples/01_rls_policy.sql   (after make quickstart)

CREATE SCHEMA IF NOT EXISTS examples;
DROP TABLE IF EXISTS examples.offers, examples.profiles CASCADE;
DROP FUNCTION IF EXISTS examples.my_checkout();

-- Supabase auth user -> the identity and traits Flagsmith knows. Three demo users from app.users.
CREATE TABLE examples.profiles (id uuid PRIMARY KEY, identifier text NOT NULL, traits jsonb NOT NULL DEFAULT '{}');
INSERT INTO examples.profiles
SELECT md5(u.identifier)::uuid, u.identifier, u.traits
FROM app.users u WHERE u.identifier IN ('user42', 'user-100', 'user-10008');

CREATE TABLE examples.offers (id int PRIMARY KEY, checkout text NOT NULL, title text NOT NULL);
INSERT INTO examples.offers VALUES
  (1, 'v1',            'Classic checkout: free shipping over $50'),
  (2, 'v2',            'New checkout: one-click upsell'),
  (3, 'v2',            'New checkout: saved carts'),
  (4, 'v2-enterprise', 'Enterprise checkout: pay by invoice'),
  (5, 'v3-preview',    'Preview: checkout in chat');
ALTER TABLE examples.offers ENABLE ROW LEVEL SECURITY;

-- The flag, bound to the caller. Never grant flagsmith_reader to anon or authenticated: readers can evaluate any
-- identifier with any traits. This wrapper evaluates only auth.uid()'s own identity.
CREATE FUNCTION examples.my_checkout() RETURNS text
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = '' AS $$
  SELECT CASE WHEN f.enabled THEN f.value #>> '{}' ELSE 'v1' END
  FROM examples.profiles p, flagsmith.flag('new_checkout', p.identifier, p.traits) f
  WHERE p.id = (SELECT auth.uid())
$$;
REVOKE ALL ON FUNCTION examples.my_checkout() FROM PUBLIC, anon;
GRANT USAGE ON SCHEMA examples TO authenticated;
GRANT SELECT ON examples.offers TO authenticated;
GRANT EXECUTE ON FUNCTION examples.my_checkout() TO authenticated;

CREATE POLICY offers_for_my_checkout ON examples.offers FOR SELECT TO authenticated
  USING (checkout = (SELECT examples.my_checkout()));

-- What each user sees: sign in as them the way PostgREST does (JWT claims and the authenticated role).
-- auth.uid() reads request.jwt.claims on current Supabase and request.jwt.claim.sub on older images: set both.
CREATE OR REPLACE FUNCTION pg_temp.signed_in_as(who text) RETURNS void LANGUAGE sql AS $$
  SELECT set_config('request.jwt.claim.sub', md5(who)::uuid::text, true),
         set_config('request.jwt.claims', json_build_object('sub', md5(who)::uuid, 'role', 'authenticated')::text, true)
$$;

BEGIN;
DO $$ BEGIN PERFORM pg_temp.signed_in_as('user-100'); END $$;
SET LOCAL ROLE authenticated;
SELECT 'user-100' AS signed_in_as, examples.my_checkout() AS checkout, title FROM examples.offers ORDER BY id;
ROLLBACK;

BEGIN;
DO $$ BEGIN PERFORM pg_temp.signed_in_as('user-10008'); END $$;
SET LOCAL ROLE authenticated;
SELECT 'user-10008' AS signed_in_as, examples.my_checkout() AS checkout, title FROM examples.offers ORDER BY id;
ROLLBACK;

BEGIN;
DO $$ BEGIN PERFORM pg_temp.signed_in_as('user42'); END $$;
SET LOCAL ROLE authenticated;
SELECT 'user42' AS signed_in_as, examples.my_checkout() AS checkout, title FROM examples.offers ORDER BY id;
ROLLBACK;
