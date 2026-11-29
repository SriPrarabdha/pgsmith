-- Analytics: join live flag state with your own data, in one query, with no export and no SDK.
--
-- Who is on each checkout version and pricing banner, and what they are worth. Swap in your own tables:
-- anything with an identifier and traits can be evaluated.
--
--   psql postgresql://postgres:pgfs@127.0.0.1:55433/postgres -f examples/03_analytics_by_flag.sql

SET jit = off;

SELECT f.feature,
       CASE WHEN f.enabled THEN coalesce(f.value #>> '{}', 'on') ELSE 'off' END AS served,
       count(*)                                                     AS users,
       round(avg((u.traits ->> 'ltv')::numeric), 2)                  AS avg_ltv,
       round(avg((u.traits ->> 'orders')::numeric), 1)               AS avg_orders,
       round(100.0 * avg(((u.traits ->> 'plan') = 'enterprise')::int), 1) AS pct_enterprise
FROM app.users u, LATERAL flagsmith.flags(u.identifier, u.traits) f
WHERE f.feature IN ('new_checkout', 'pricing_banner')
GROUP BY 1, 2
ORDER BY 1, 3 DESC;

-- Segment membership is queryable too: how big is each segment, by country?
SELECT s.name AS segment, u.traits ->> 'country' AS country, count(*) AS users
FROM (SELECT * FROM app.users ORDER BY identifier LIMIT 20000) u,
     LATERAL flagsmith.get_segments(u.identifier, u.traits) s
GROUP BY 1, 2
ORDER BY 1, 3 DESC;
