# Project 3: code and presentation study guide

Reviewed December 9, 2026, against remote `Project-3` commit `51d131e`.
This guide describes that revision, not the older local checkout at `11e8c5c`.
The fresh review checkout is under `data/review-project3-20261209`; existing application files and databases were left alone.

## What Tate just completed

Five commits by `tatertot456` were added after our checkpoint, all dated December 8:

| Commit | Change | Why it matters |
| --- | --- | --- |
| `cdfe477` | Removed the backend API key requirement | The updated instructor client sends no Authorization header. |
| `c44f55d` | Archived three completed booking failover trials and recovery charts | Recovery is now measured rather than merely implemented. |
| `400950b` | Pinned comparisons to `p2/baseline-nokey` | Project 2 gets the same authentication compatibility change, preserving its other behavior. |
| `cba60a7` | Updated the bundled instructor code to upstream `f30d666`; removed `--key` from the A/B runner | Both projects are tested using the same newer grader. The upstream client's no-auth behavior was checked directly. |
| `51d131e` | Archived a new paired run, seed 4340 | Tests 3–5 pass on both; Test 2 reaches the 15-minute limit on both. |

Of the airline modules in `app/`, only `main.py` changed in these commits. Search, seat locking, booking, cancellation, sharding and replication implementation are the earlier integrated work. These latest commits finish important verification and compatibility work.

The named `Tate's-branch` is still at the older `9960185`; the new work is already on `Project-3`. Carter's named branch is also an older UI branch. Use the integrated `Project-3` revision when preparing together.

## The design everyone should be able to explain

We distribute the flight schedule, which is read-only during reservations. We keep every seat counter, hold, booking, passenger and retry record in one writable booking database. This lets a connecting itinerary be reserved in one database transaction even when its schedule comes from different catalog nodes.

```mermaid
flowchart TD
    C["Gradio UI or Flight Control"] --> A["FastAPI airline"]
    A --> P["Booking primary: inventory and reservations"]
    P -->|"Read-only foreign tables"| N1["Catalog node 1"]
    P -->|"Read-only foreign tables"| N2["Catalog node 2"]
    P -->|"Synchronous WAL replication"| S["Booking standby"]
    A -. "Reconnect after promotion" .-> S
```

Sharding divides different schedule rows between nodes. Replication copies the same booking database to a standby. They solve different problems: splitting a catalog does not protect bookings, and copying a booking database does not divide its write workload.

The application uses two SQL interfaces: `catalog_flights` for schedule reads and `flight_inventory` for capacity and seats sold. In Project 3 the first is a view over remote tables; the second is a local table. The compatibility migration in `db/02_catalog_access.sql` exposes those names in the original single-database installation as well.

## Code reading map

Paths below are relative to the reviewed repository. Read them at the reviewed revision.

| File | What to understand |
| --- | --- |
| `app/main.py` | Creates FastAPI, opens/closes the pool, registers routers, adds Server-Timing, serves health and a process boot ID. |
| `app/db.py` | Psycopg connection pool: 4–20 connections; checks connections before use; supports a configurable pool timeout. |
| `app/search.py` | Validates search inputs and airports; formats SQL results into API JSON. |
| `app/search_routes.py` | Builds direct and connecting routes, counts remaining seats, selects and orders results. |
| `app/holds.py` | Validates an itinerary, locks inventory rows, checks availability and creates a 60-second hold. |
| `app/bookings.py` | Claims retry keys, converts holds into bookings, reads bookings, and cancels safely. |
| `app/admin.py` | Audit totals, per-flight availability, booking export, reset and application restart. |
| `db/01_schema.sql` | Original schema, keys, relationships and inventory constraints. Project 3 setup adapts reservation foreign keys to its inventory table. |
| `app/catalog_deploy.py` | Generates and partitions flights, loads catalog nodes and local inventory, creates foreign tables and the catalog view. |
| `app/replication_setup.py` | Verifies the standby and enables synchronous commits only after it is streaming. |
| `compose.replication.yaml` | Main Project 3 deployment, dependencies, volumes, ports, resource limits and multi-host connection string. |
| `experiments/recovery.py` | Generates booking traffic, records an external ledger, kills the primary, promotes the standby and reconciles outcomes. |
| `experiments/catalog_benchmark.py` | Repeats identical searches and saves timings, result hashes and query plans. |
| `experiments/flightcontrol_ab.py` | Runs the instructor's tests and records source, catalog, environment and replication metadata. |
| `app/gradio_ui.py` | UI HTTP client; its booking button calls hold and then book. The backend owns correctness. |
| `scripts/run-*.ps1` | Reproducible experiment entry points. The filename suffix is `.ps1`. |

`src/flightcontrol/` is the bundled instructor test system. `app/` is our airline. Do not describe the grader's traveler simulator as our reservation implementation.

## Follow one traveler through the code

### 1. Search finds candidates; it does not reserve seats

`GET /search` calls `selected_routes()` in `app/search_routes.py`.

1. Filter first legs by origin and the departure airport's local date.
2. Include direct flights. For connections, look up a second flight from the intermediate airport to the destination, departing 45–240 minutes after arrival, inclusive. The second leg may be on the next day.
3. Find each candidate flight once and subtract sold seats and active, unexpired holds from capacity. A connection's availability is the smaller of its two legs.
4. Remove routes that cannot fit the passenger group. Select up to 20, giving nonstops inclusion priority, then display by score and itinerary ID.

The ranking score is fare in cents plus `3300 × elapsed hours + 8700 × stops`. That score chooses useful itineraries; it does not change the charged fare. The fare is the sum of the legs' base fares, multiplied by passenger count when holding.

Search takes no inventory locks. Another traveler can take the last seat after a search; the hold endpoint must check again. This avoids treating a displayed search result as a promise.

### 2. A hold arbitrates the last seat

`POST /holds` calls `create_hold()` in `app/holds.py`.

The handler validates flight IDs and connection rules, then locks all requested `flight_inventory` rows using `ORDER BY flight_id FOR UPDATE`. While those locks are held, it recalculates availability. Enough seats means it inserts the hold and ordered legs; insufficient seats means HTTP 409. The successful transaction commits before returning HTTP 201.

For one seat and forty simultaneous requests, one transaction can acquire the flight lock first. Once it commits its hold, the next transaction counts that hold and rejects a request that no longer fits. Every seat-changing path uses the same inventory locks. Sorting flight IDs gives multi-leg transactions a consistent lock order and reduces deadlock risk.

The system reserves a quantity of seats, not numbered seat assignments. A database constraint also prevents `seats_sold` going below zero or above capacity, but that constraint alone would not account for outstanding holds.

Expired holds do not require an immediate deletion job: availability queries ignore them by checking expiration. Booking also rechecks expiration after acquiring locks, using the current database clock.

### 3. Booking is one transaction, including the retry answer

`POST /bookings` calls `create_booking()` and `book()` in `app/bookings.py`.

The caller supplies an idempotency key. The handler inserts that key into a table with a unique primary key and a hash of the request. A concurrent duplicate waits on that database conflict. An identical retry receives the saved HTTP status and response body; a reused key with a different request receives HTTP 422.

For a new request, the code locks the flight rows and the hold, then checks that the hold is active and unexpired and that passenger names match its party size. Payment is simulated: tokens starting with `tok_ok_` succeed. A decline releases the hold and returns HTTP 402.

Success changes the hold to `booked`, increases seats sold on each leg, inserts the booking and passenger rows, and saves the response under the retry key. Those writes commit together before HTTP 201 is returned. An exception rolls back the transaction.

This handles the difficult case where a booking commits but the response is lost: the client repeats the original key and receives the original outcome instead of purchasing again. The saved original response is replayed even if the booking was later cancelled.

### 4. Cancellation returns seats once

`DELETE /bookings/{booking_id}` locks the flight inventory rows and booking. It decrements sold seats only when the booking is still `confirmed`, then marks it `cancelled`. A repeated cancellation returns the cancelled booking without decrementing again. The booking remains in the database for audit history.

### 5. Audit checks a separate account of the answers

Test 5's external grader records successful bookings and cancellations, sends duplicate requests and abandons holds. After holds have had time to expire, it compares its own record with booking exports, aggregate statistics and flight inventory. Matching a booking count alone would not prove totals, passengers or seat counts are correct.

For your portion, Ethan, connect the search rules, inventory formula, retry behavior and cancellation behavior to this audit. You can explain how your search work fits Tate's booking code without claiming to have authored every part of it.

## How the catalog is split, and what the plan tells us

`shard_for(origin)` computes the sum of the three ASCII airport-code bytes modulo two. Every flight departing from that origin goes to the same catalog node; it is deterministic across processes. The actual dataset is imbalanced, about 31%/69% of rows.

`postgres_fdw` lets the booking database query the remote PostgreSQL catalog tables. `catalog_flights` combines them with `UNION ALL`. Local inventory and remote schedules share flight IDs, but reservation writes stay local to the booking database. There is no cross-shard booking commit protocol.

The important query-plan detail is predicate pushdown: airport/date and connection-time filters reach indexed remote tables. The lateral second-leg lookup uses bounded departure times for each first leg. However, the union still contacts both nodes, including a node with no matching rows. The layout does not guarantee automatic shard pruning.

The scale experiment used 350,784 flights across 2027 and 2028, 96 saved search requests, four concurrent clients, warmup and three measured passes per phase. Phase order was single, split, split, single; all response hashes matched.

| Metric | One catalog node | Two catalog nodes |
| --- | ---: | ---: |
| Measured requests | 576 | 576 |
| Throughput | 97.12 searches/s | 72.62 searches/s |
| HTTP p95 | 68.53 ms | 89.31 ms |

Two nodes were slower in this workload: about 25.2% less throughput and 30.3% higher p95. Extra remote/coordinator work is a plausible explanation supported by the plans, not a separately isolated causal measurement. Both layouts run on the same laptop; the split layout also has twice the catalog CPU/memory allocation. Do not claim that sharding always speeds up a database.

Read `docs/CATALOG_RESULTS.md` and the raw `experiments/results/catalog-20261207-155026/` plans for supporting evidence. Its older remaining-work paragraph predates the completed recovery and paired runs.

## How confirmed bookings survive primary failure

The booking standby is a physical PostgreSQL replica. Write-ahead log records describe the primary's changes; the standby receives and replays them. Setup verifies matching database system identifiers, a streaming standby, durability settings, and the named synchronous standby.

`synchronous_commit=remote_apply` together with `synchronous_standby_names='FIRST 1 (booking_standby)'` means commits wait for the named standby to apply their WAL before completing. This adds latency and makes the standby's availability part of normal write availability.

The recovery experiment records request intents and successful responses in an external, flushed and fsynced ledger. It kills the primary with SIGKILL, confirms that it is stopped, promotes the standby with `pg_promote`, and continues traffic through the same API. Confirming the primary is stopped is fencing: it prevents two writable primaries accepting divergent bookings.

The app's database string lists both hosts with `target_session_attrs=read-write`; new connections can use the promoted standby. Pool connection checks discard broken connections. Promotion is explicitly orchestrated by the experiment; this is not automatic failover management.

After promotion, the missing-standby requirement is cleared so the remaining node can accept writes. There is temporarily only one booking node: redundancy must be restored separately before another failure would have the same protection.

| Trial | Recovery time | Confirmations before failure | Total acknowledged during trial | Lost / changed / unresolved |
| --- | ---: | ---: | ---: | --- |
| 1 | 4.922 s | 74 | 160 | 0 / 0 / 0 |
| 2 | 4.968 s | 74 | 160 | 0 / 0 / 0 |
| 3 | 6.172 s | 76 | 156 | 0 / 0 / 0 |

Recovery time starts when the failure command starts and ends at the first acknowledged booking whose intent was created after promotion. It includes fencing, promotion and reconnection; it is not simply the promotion command's duration. The ledger contains 476 total acknowledged bookings, of which 224 were acknowledged before the failure commands. Do not call all 476 pre-crash bookings.

All three saved reports pass, and every recorded acknowledged booking was reconciled. Unknown request outcomes are handled by replaying the same original keys. These trials establish the observed outcome for this failure model; all containers are on one physical host, so laptop or shared-storage loss was not tested.

Flight Control Test 4 is a different experiment: it restarts the application process and checks that bookings persist. The latest Project 3 run recorded about 29.6 seconds down and no lost bookings. That result does not by itself demonstrate database promotion.

## Latest grader results and issues to finish

The current paired run is `experiments/results/paired-20261208-203245/`, seed 4340, using the same Linux client and 2027 catalog for both projects.

| Test | Project 2 | Project 3 | Interpretation |
| --- | ---: | ---: | --- |
| 2: load/rush | 0.00 | 0.00 | Both hit the 15-minute overall limit. Diagnosis remains open. |
| 3: last seats | 1.00 | 1.00 | Concurrency checks pass. |
| 4: restart | 1.00 | 1.00 | Grader restart/durability rules pass. |
| 5: audit | 1.00 | 1.00 | Recorded booking/inventory/financial audit matches. |

The Project 2 comparison is original commit `aa047b3` plus only the key-check removal at `454ec25`. Disclose that compatibility adjustment. Project 3 has additional database nodes and different total resources, so these results cannot isolate the cost of replication alone.

Latest Project 3 Test 5 had 1,751 of 1,752 travelers correct: one search timed out, although the audit score was 1.00 with no mismatches. Its search p95 server time was 272.7 ms in this paired run. Earlier successful runs with lower latency are different evidence; do not mix their figures into the newest comparison.

Before presenting, address these concrete items:

1. Everyone should use the current remote `Project-3` revision. The original local checkout inspected for this review is five commits behind; this review did not merge or overwrite it.
2. Remove `--key dev-key` from the README's Flight Control command. The latest CLI has no `--key` argument. The airline no longer requires a bearer key; leftover UI headers and Compose key variables are ignored by this backend.
3. `docs/PROJECT3_RESULTS.md` links `figures/flightcontrol-load.png`, which is absent at the reviewed revision. Score, catalog and recovery charts exist. Check whether the presentation needs a separate load/latency chart rather than treating a score chart as equivalent.
4. Treat Test 2 as unresolved. Its saved JSON says only that the overall timeout elapsed; the archived stderr is empty. That does not identify the bottleneck or prove a grader bug. A focused diagnostic rerun is separate work.
5. Use the newest results page and raw evidence; several older status/remaining-work paragraphs predate the completed experiments.

Correct latest smoke-test command, after starting the main Project 3 deployment:

```powershell
docker compose -f compose.replication.yaml up -d --build
curl.exe http://localhost:18081/health
uv run flightcontrol test --url http://localhost:18081 --test 5 --seed 4340 --json
```

Graded tests reset their target database. Do not run them while someone is demonstrating bookings in the UI.

## Rehearse these questions together

| Question | Answer everyone should be able to give |
| --- | --- |
| Where is the protection against overselling? | All seat-changing transactions lock the same inventory rows before checking/changing state; holds count against capacity. |
| Why is a second search result allowed to become unavailable? | Search is a read-only snapshot. Only a successfully committed hold reserves capacity. |
| What if the client never sees a successful booking response? | It retries the original idempotency key; the saved response and booking committed together. |
| What happens to abandoned holds? | They stop counting when their database expiration time passes. |
| Why not put mutable seats on both catalog shards? | Keeping all reservation writes together lets a two-leg booking commit atomically without a distributed write transaction. |
| What differs between sharding and replication? | Shards store different schedule rows; the standby copies the booking primary. |
| Why use synchronous rather than asynchronous replication? | The confirmed response waits for the standby to apply the transaction, reducing the acknowledged-booking loss window at a latency/availability cost. |
| Why fence the old primary? | To prevent two writable primary databases after promotion. |
| Was two-node search faster? | No. It was slower for the measured indexed, warm-cache workload, and the query plans show extra remote work. |
| Did every graded test pass? | No. Tests 3–5 passed; Test 2 timed out on both projects. |
| Does Test 5's full score mean every request succeeded? | No. The latest P3 audit matched, but one traveler had a search timeout. |
| What is still manual or outside the demonstration? | Promotion is orchestrated, rebuilding redundancy is separate, and all nodes share one physical host. |

For a shared rehearsal, have each person trace search → hold → book → duplicate retry → cancel, then explain what changes when the primary dies. Each person should be able to point to the relevant function and explain one measured result and one limitation.

## Review validation

The 26 files listed in the newest paired-run SHA256 manifest and the 15 files listed in the recovery manifest all matched their recorded hashes in the fresh clone. The pre-failure acknowledgement counts above were calculated from the saved ledgers using each report's failure timestamp. Hash agreement confirms archive consistency; it does not independently rerun the experiments.

The source review checked the latest modules, Compose configuration, raw reports and instructor client's upstream no-auth implementation. No live booking database was reset or failed over during this review.

The latest bundled grader's `tests/test_basics.py` and `tests/test_grading.py` passed locally: 25 tests in 42.42 seconds. These are catalog/client/grader regression tests, not a fresh run of the airline's database integration tests or the full load/failover experiments.
