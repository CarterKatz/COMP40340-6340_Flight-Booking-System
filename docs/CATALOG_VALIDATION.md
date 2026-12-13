# Physical catalog checkpoint: validation evidence

The feature is on `p3/catalog-sharding`. Changes are not yet committed. These
results verify functionality, not the assignment's final performance experiment.

Final local validation: **80 passed in 85.17 seconds** with
`SEARCH_TEST_DATABASE_URL` configured and `python -m pytest -q`. This includes
the existing search and grader regressions plus four physical-catalog checks.
Python compilation, `git diff --check`, and `docker compose -f
compose.catalog.yaml config --quiet` also passed.

## Dataset and equivalence

The deterministic Flight Control generators produced 175,224 flights for 2027
and 175,560 for 2028, totaling **350,784**. Both layouts use the same fingerprint:

`51cdd93f0d6340957fb572c86fd2e853c6f47d88f7e68cc8396415e857979707`

| Layout | Catalog 1 rows | Catalog 2 rows | Oracle comparisons |
| --- | ---: | ---: | ---: |
| single | 350,784 | 0 | 32 |
| split | 108,576 | 242,208 | 32 |

All comparisons matched selected itinerary IDs, legs, fares, times, available
seats and ordering. Cases span both years, year boundaries, daylight saving dates,
nonstops and connections. The split is intentionally simple and reproducible;
it is uneven (roughly 31%/69%), which must be considered when discussing scaling.
It does not demonstrate balanced work or an expected speedup.

The HTTP lifecycle check places a connection's first and second legs on different
catalog databases, then creates a hold, books, retries with the same idempotency
key, changes to a single catalog, verifies the saved booking, cancels and resets.
The coordinator has no combined `flights` table. Reservation state remains local.

## Query-plan finding and fix

The initial foreign-table plan sent the origin/destination predicates to the node
but kept the connection window local. That could fetch matching routes across
two full years for every first leg. The query now computes connection bounds in
the materialized first-leg set and passes timestamps to the remote lookup.

The verified remote SQL for a connection contains:

```sql
SELECT flight_id, destination, scheduled_arrival, base_fare_cents
FROM public.catalog_schedule
WHERE scheduled_departure >= $1::timestamp with time zone
  AND scheduled_departure <= $2::timestamp with time zone
  AND origin = $3::character(3)
  AND destination = 'JFK';
```

The existing `(origin, scheduled_departure)` index can serve this bounded lookup.
The coordinator EXPLAIN output confirms remote predicates; inspect an actual
node-side plan during the container experiment before claiming that remote index
usage or throughput has been measured. Query results still satisfy inclusive
45–240 minute connection boundaries in the existing regression checks.

Optional raw manifests and EXPLAIN (ANALYZE, BUFFERS, VERBOSE, FORMAT JSON)
outputs are written under `data/project3/validation/` by the documented test run.
They are reproducible diagnostics, ignored by Git. Single execution times from
this shared PostgreSQL test instance must not be plotted as the assignment's
single-node vs. two-node results.

## Runtime limits of this verification

The PostgreSQL integration tests ran against the existing search-test server,
using three uniquely named disposable databases and real `postgres_fdw`
connections. The Compose file passed configuration validation. The user then
built and started the actual Compose topology from the host terminal. Direct
checks confirmed HTTP 200 for health, empty reservation statistics, and a
BOI-DEN-JFK search on port 18080. Database queries confirmed the expected dataset
fingerprint, 108,576 rows on catalog 1, 242,208 on catalog 2, and no combined
`flights` table on the coordinator. The returned itinerary
`FC160-20270315+FC263-20270315` has its BOI-DEN leg on catalog 1 and DEN-JFK leg
on catalog 2.

Docker engine pipe access remains blocked in the agent session; startup was
performed by the user, while API and database checks were performed directly.
Repeated workload measurements are still pending. No Flight Control traffic
scores, failover recovery times or confirmed-booking loss measurements are
claimed for this checkpoint.

See [CATALOG_NODES.md](CATALOG_NODES.md) for startup and verification commands.
