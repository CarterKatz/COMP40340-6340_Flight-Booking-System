# Catalog checkpoint A: separate access interfaces

Branch: `p3/catalog-sharding`, based on Project-3 commit b9341b9. This checkpoint
changes the access boundary only; the catalog is not yet split across nodes.

## Implemented

- `catalog_flights`: the ten static catalog columns, excluding seats_sold.
  Search route discovery, airport validation, and hold itinerary validation read
  this interface. The application does not write scheduled-flight data.
- `flight_inventory`: flight_id, capacity, seats_sold. Holds, bookings,
  cancellations, admin flight counts and resets use this interface for mutable
  inventory, including the existing ordered row-lock protocol.
- `db/02_catalog_access.sql`: additive, repeatable view creation. Both interfaces
  currently refer to the existing flights table. No rows, constraints, indexes,
  foreign keys or booked seats are removed by this migration.

This retains one authoritative inventory and permits the next checkpoint to
replace static catalog access without rewriting booking SQL. The local inventory
can remain inside the synchronously replicated booking database. No connection
settings or API fields have changed, and no distributed transactions are added.

## Apply before starting changed application code

Fresh databases run 01_schema.sql and then 02_catalog_access.sql automatically
through PostgreSQL's Docker initialization directory. Existing Docker volumes do
not rerun initialization scripts. Apply the additive migration explicitly:

```powershell
docker compose up -d db
docker compose exec -T db psql -U airline -d airline --single-transaction -v ON_ERROR_STOP=1 -f /docker-entrypoint-initdb.d/02_catalog_access.sql
docker compose up -d --build app
```

Do not delete pgdata to apply this migration. The command can be rerun against the
legacy combined-table layout. It is not intended to overwrite interfaces after a
future physical split migration. Older application code can still use flights,
so reverting code alone remains compatible while the additive views are present.

## Tests and current verification status

The PostgreSQL search fixture now loads both schema files. Three added tests
cover repeatable migration with existing holds, locking the underlying flight row
through the inventory view using two connections, and the HTTP lifecycle after
physically separating schedule and inventory tables inside an isolated fixture.
That last fixture removes the combined flights table to expose accidental
application dependencies on it. It is not the production migration or a
two-node experiment.

Run:

```powershell
docker compose -f compose.test.yaml up -d --wait
$env:SEARCH_TEST_DATABASE_URL = 'postgresql://search_test:search_test@127.0.0.1:55432/search_test'
uv run pytest tests/test_search.py -v -x
```

Validation: all 54 PostgreSQL/HTTP search tests passed in 11.84 seconds, including
the new repeatable-migration, two-connection locking and separate-storage tests.
An initial host run exposed a grouping error in seat_counts: PostgreSQL inferred
capacity/seats_sold from the primary key on the old table but not through the new
view. Explicitly grouping by flight_id, capacity and seats_sold fixed it without
changing seat-count semantics. Python compilation and whitespace checks passed.
The running airline's traffic tests have not yet been rerun for this checkpoint.

## Next checkpoint

Checkpoint B is now implemented in a separate isolated lab; see
[CATALOG_NODES.md](CATALOG_NODES.md). The view-only description above records
checkpoint A and the compatibility path for existing Project 2 volumes.

After the boundary tests pass, implement the physical catalog layout: loader for
the expanded 2027/2028 schedule, a single-node catalog configuration, and a
two-node configuration with a common `catalog_flights` interface. Move foreign-key
targets to local authoritative inventory in the physical migration before removing
the combined table. Keep hold creation valid without a prior search. Then test
cross-node connections and capture coordinator/node plans and paired workloads.
Do not describe these views alone as satisfying the two-node requirement.

For the replication owner: use `flight_inventory` as the local write relation;
the later physical split must keep its three-column interface and ordered
locking semantics. Coordinate the foreign-key migration with catalog work.
