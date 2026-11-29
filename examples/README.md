# Examples

Each example answers "would a team actually use this?" with something that runs. They work on the
`make quickstart` stack as written, and CI runs them on PostgreSQL 14–18 and Supabase against
[an environment document exported from the demo Flagsmith](fixtures/production.environment-document.json). The
backfill is checked user by user against the official Python SDK ([tests/examples](../tests/examples/test_examples.py)).

| Example | What it shows | No SDK can do it because |
|---|---|---|
| [01_rls_policy.sql](01_rls_policy.sql) | A Supabase row-level security policy gated by a flag: each signed-in user sees the rows for the checkout version Flagsmith serves them | the policy runs inside Postgres, for every query, including ones from PostgREST and SQL clients |
| [02_backfill_assignments.sql](02_backfill_assignments.sql) | Every user's flag state written to a table in one parallel query, bucketed exactly as the SDKs do, with the engine's reason for each | 100,000 users × 5 flags is one `CREATE TABLE AS`, not 100,000 SDK calls |
| [03_analytics_by_flag.sql](03_analytics_by_flag.sql) | Live flag state and segment membership joined with your own data: users, value and plan mix per variant | the join happens where the data is; nothing is exported |
| [demos/search_ab](../demos/search_ab/) | An A/B test of a SQL ranking formula on Flagsmith Experimentation: Postgres picks the arm and ranks in the same query, and exposures and conversions flow to Flagsmith | the ranking is a SQL `ORDER BY` |
| [FlagShift PR action](../demos/flagshift/github/flagshift.yml) | `terraform plan` for flags as a GitHub Action ([action.yml](../action/action.yml)): every pull request that changes flag configuration gets a comment showing who changes, and why | it evaluates the live and proposed configurations over your real users |

```bash
make quickstart                                        # Flagsmith + Supabase Postgres + pgsmith + 100k demo users
DB=postgresql://postgres:pgfs@127.0.0.1:55433/postgres
psql $DB -f examples/01_rls_policy.sql
psql $DB -f examples/02_backfill_assignments.sql
psql $DB -f examples/03_analytics_by_flag.sql
```

Then change `new_checkout` in Flagsmith (http://localhost:8000) and run `01_rls_policy.sql` again: once the sync
has run, the same users see different rows. Rows for users in percentage splits vary between installations, because
splits hash each environment's own key.

Output of `01_rls_policy.sql` on the demo stack:

```
 signed_in_as |   checkout    |                title
--------------+---------------+-------------------------------------
 user-100     | v1            | Classic checkout: free shipping over $50
 user-10008   | v2-enterprise | Enterprise checkout: pay by invoice
 user42       | v2            | New checkout: one-click upsell
 user42       | v2            | New checkout: saved carts
```

The policy calls a `SECURITY DEFINER` wrapper bound to `auth.uid()`. Never grant `flagsmith_reader` to `anon` or
`authenticated`: readers can evaluate any identifier with any traits
([SQL reference](../docs/sql-reference.md#supabase-flags-for-the-signed-in-user)).
