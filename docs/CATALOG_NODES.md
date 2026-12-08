# Catalog checkpoint B: physical single/split layouts

This branch adds an isolated catalog lab. It does not migrate the existing
Project 2 volume, add booking replication, or replace the normal startup command.

## Storage and application boundary

The booking coordinator stores `flight_inventory`, holds, bookings, passengers
and idempotency records. It stores no scheduled-flight table. Its
`catalog_flights` view reads PostgreSQL foreign tables through `postgres_fdw`.
The application uses the same search and reservation code in both layouts.

| Layout | Catalog 1 | Catalog 2 | Booking coordinator |
| --- | --- | --- | --- |
| single | Entire generated schedule | Empty, stop for measurements | Local inventory plus one foreign table |
| split | Origins with even ASCII-byte sum | Origins with odd ASCII-byte sum | Local inventory plus UNION ALL of two foreign tables |

The partition function is deterministic across Python processes. It places each
flight on exactly one node. Connections may cross nodes: BOI departures and DEN
departures have different owners. Both origin/date and origin/departure indexes
exist on each catalog node. All hold and booking locks still target local
inventory; catalog nodes contain no sold-seat counters or reservation records.
Foreign servers disallow updates through their foreign tables. Setup uses the
lab's administrator account; this is not a separate restricted database role.

## Start the lab

Run from the repository root in PowerShell:

```powershell
$env:CATALOG_LAYOUT = 'split'
$env:CATALOG_YEARS = '2027,2028'
docker compose -f compose.catalog.yaml up -d --build
docker compose -f compose.catalog.yaml logs catalog-setup
curl.exe -H 'Authorization: Bearer dev-key' http://localhost:18080/health
```

The API listens on **http://localhost:18080**, key **dev-key**. The loader
generates the contract's unmodified 2027 catalog plus 2028 for scale experiments.
It records CSV SHA-256 hashes, a shared dataset fingerprint, row counts and
origin assignments in `data/project3/catalog/manifest-split.json` and in the
coordinator. Generated files are ignored by Git and can be reproduced.

Database ports are loopback-only: coordinator 55433, catalog 1 55434, catalog 2
55435. These differ from both the regular airline and search-test database.
Every database has its own named volume under the `flight-catalog-lab` Compose
project. Dataset changes are refused on existing lab databases: use a new Compose
project name (`-p`) and free port assignments for a different dataset. Do not
delete Project 2 volumes.

For graded Flight Control checks use a separate lab initialized with
`CATALOG_YEARS='2027'`. Do not change the two-year scale dataset in place or use
its experiment results as the required paired Project 2/3 Flight Control runs.

## Switch layouts with the same dataset

Stop traffic first. This is offline reconfiguration: node loads commit
independently, so a failed setup must be rerun successfully before restarting
the application. Reconfiguration retains inventory, holds, bookings and saved
idempotent responses; it never resets reservations.

```powershell
docker compose -f compose.catalog.yaml stop app
$env:CATALOG_LAYOUT = 'single'
docker compose -f compose.catalog.yaml up -d --wait db catalog1 catalog2
docker compose -f compose.catalog.yaml run --rm catalog-setup
docker compose -f compose.catalog.yaml stop catalog2
docker compose -f compose.catalog.yaml up -d --no-deps app
```

To return to `split`, use the same commands with `CATALOG_LAYOUT='split'` and
omit the `stop catalog2` command. Check loader exit status and manifest before
starting the API. Both layouts use the same catalog rows, indexes, API and local
inventory. Node 2 is stopped during single-node measurements. Each active
database container has one CPU and 512 MiB: the two-node catalog has twice the
aggregate catalog CPU/memory. Report that difference alongside results. All
containers still share the same physical host.

## Verify the physical boundary

The integration tests create three disposable databases on the search-test
PostgreSQL server, exercise real foreign-table connections, then remove only
their uniquely named test databases. They require CREATE DATABASE and extension
privileges. They do not use the airline's database or volumes.

```powershell
docker compose -f compose.test.yaml up -d --wait
$env:SEARCH_TEST_DATABASE_URL = 'postgresql://search_test:search_test@127.0.0.1:55432/search_test'
$env:SEARCH_TEST_FDW_HOST = '127.0.0.1'
$env:SEARCH_TEST_FDW_PORT = '5432'
$env:CATALOG_TEST_EVIDENCE_DIR = 'data/project3/validation'
uv run pytest tests/test_search.py tests/test_catalog_deploy.py -v -x -s
```

The FDW port is 5432 because the connection originates inside PostgreSQL, whereas
the host-side test connects through published port 55432. Adapt these two FDW
variables if the test server has a different internal address.

Coverage includes cross-node search/hold/book/idempotent retry/cancel/reset;
preservation of confirmed bookings during layout changes; refusal to modify an
unmanaged booking database; and full generated 2027/2028 catalog comparisons
against Flight Control's itinerary oracle, including year boundaries and daylight
saving dates. Optional evidence files include manifests and EXPLAIN ANALYZE,
BUFFERS, VERBOSE JSON plans for both layouts.

These functional tests use three databases in one PostgreSQL instance. Their
diagnostic plan times are **not** one-vs-two-container benchmark results.

## Remaining acceptance work

Current validation: the full local suite passed **80 tests in 85.17 seconds**.
See [CATALOG_VALIDATION.md](CATALOG_VALIDATION.md) for evidence and limitations.

- Actual Compose startup and read-only API/database checks succeeded; see the
  validation record. Full traffic acceptance is still pending.
- Replay an identical saved search workload against single and split layouts;
  record repeated timings, warmup policy, resource limits and dataset hashes.
  The runner is ready: see [CATALOG_COMPARISON.md](CATALOG_COMPARISON.md).
- Capture coordinator and remote-node plans on that topology and explain remote
  filters, scans and connection joins. Compare correctness before performance.
- Run the required same-seed Flight Control tests 2–5 on preserved Project 2 and
  final Project 3 builds. Booking replication and failover belong on the separate
  replication branch and must be integrated before final Project 3 measurements.
