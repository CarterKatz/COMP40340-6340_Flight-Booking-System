# Flight Booking System — Project 3

FastAPI airline backend with two PostgreSQL catalog nodes and a synchronously
replicated booking database. All reservation state remains in one transaction
domain. The original Project 2 build is preserved for comparison.

## Start the airline

Use the **Project-3** branch. Requires Docker Desktop running Linux containers
with Docker Compose v2. From an existing checkout, first get the latest code:

```powershell
git switch Project-3
git pull --ff-only origin Project-3
```

For a new checkout:

```powershell
git clone --branch Project-3 https://github.com/CarterKatz/COMP40340-6340_Flight-Booking-System.git
cd COMP40340-6340_Flight-Booking-System
```

From the repository root, start and load the airline with one command:

```powershell
docker compose -f compose.replication.yaml up -d --build
```

- API: **http://localhost:18081**
- API key: **not required** by the current Flight Control contract.

Startup generates and loads the unchanged 2027 Flight Control catalog, starts
both catalog nodes, verifies the synchronous booking standby, then starts the
API. These volumes are separate from the original Project 2 installation.

```powershell
curl.exe http://localhost:18081/health
```

Wait for `{"status":"ok",...}` before testing. The first build and catalog load
take longer than later starts. PostgreSQL data persists in named Docker volumes.

If startup fails, inspect:

```powershell
docker compose -f compose.replication.yaml logs sync-ready catalog-setup app
```

To stop without removing booking data:

```powershell
docker compose -f compose.replication.yaml down
```

A promoted standby must not be reused as an uninitialized replica. The recovery
runner uses independent trial projects and retains their volumes.

## Run Flight Control

Install [uv](https://docs.astral.sh/uv/). Host-side commands use Python 3.12 or
later; the experiment scripts also require PowerShell 7 (`pwsh`). Then run:

```powershell
uv sync
uv run flightcontrol test --url http://localhost:18081 --test 5 --seed 4340 --json
```

The updated grader sends no Authorization header and has no `--key` option.
Do not use older examples containing `--key dev-key`.

Use test 2, 3, 4 or 5 as required. Each graded test resets its target airline.
Run tests sequentially and do not create bookings through the UI during them.

The startup command already generates and loads the contract's **2027** catalog.
To export a separate copy of the contract CSV files for inspection:

```powershell
uv run flightcontrol catalog --out catalog
```

This export writes files; it does not load a running database. Use the startup
and experiment setup commands for loading. The scale comparison adds **2028**;
graded tests keep the unchanged 2027 catalog.

## Repeat the Project 3 experiments

Run these scripts sequentially from a Docker-enabled PowerShell 7 terminal:

```powershell
pwsh -NoProfile -File scripts/run-paired-tests.ps1
pwsh -NoProfile -File scripts/run-catalog-comparison.ps1
pwsh -NoProfile -File scripts/run-recovery-trials.ps1
```

| Experiment | What it repeats | Guide |
| --- | --- | --- |
| Project 2 vs. Project 3 | Tests 2–5, seed 4340, same unmodified Linux client | [A/B tests](docs/FLIGHTCONTROL_AB.md) |
| One vs. two catalog nodes | Identical 2027/2028 searches, repeated timings and plans | [Catalog procedure](docs/CATALOG_COMPARISON.md) |
| Primary failure | Three synchronous booking failovers with an external ledger | [Replication and recovery](docs/REPLICATION.md) |

The paired runner tests Project 2 and Project 3 with seed 4340. Its Project 2
baseline is `p2/baseline-nokey` at `454ec25`: the submitted Project 2 version plus
only removal of the obsolete API-key check. The same Linux grader/client is used
for both. Allow roughly 45-60 minutes if Test 2 reaches its 15-minute limit on
each version; startup and machine speed affect the total.

The catalog comparison requires an empty scale lab. It preserves reservation
data and refuses to benchmark a lab containing bookings or holds. The recovery
runner creates a fresh isolated project for every trial. Do not run the scripts
concurrently or reset a lab someone else is using.

Scripts retain timestamped raw JSON and logs under `data/project3/`. Reviewed
results are preserved separately under `experiments/results/`. See
[measured catalog results](docs/CATALOG_RESULTS.md) and the
[API sequence diagram](docs/API_SEQUENCE.md).

The catalog scale lab uses port 18080, the pinned baseline 18082 and recovery
trials 18581. The 2028 catalog is for scale comparisons only. Graded checks use
2027. Experiments do not modify the original airline's volumes.

### Demonstrate primary failure and recovery

To run one complete isolated trial instead of the default three:

```powershell
pwsh -NoProfile -File scripts/run-recovery-trials.ps1 -Trials 1
```

The runner builds a fresh lab, verifies synchronous replication, generates
booking traffic, kills and fences the primary, promotes the standby, and
continues through the same API. It then checks acknowledged bookings against
an external fsynced ledger. The final report includes `passed`,
`recovery_seconds`, lost/changed confirmations and unresolved outcomes. Setup
time is separate from the measured recovery interval.

Recovery trials use port **18581**, leaving the ordinary UI/API on **18081**.
The runner stops the trial containers afterward and retains its volumes and
evidence. Use a new trial for a repeat; do not restart the fenced primary or
reuse a promoted standby as an untouched replica. After promotion, redundancy
must be rebuilt separately. Flight Control Test 4 restarts the application;
this experiment fails the database primary.

### Reviewed results

The latest paired archive is
[`paired-20261208-203245`](experiments/results/paired-20261208-203245/), seed 4340:

| Flight Control test | Project 2 score | Project 3 score |
| --- | ---: | ---: |
| 2: load/rush | 0.00 (15-minute timeout) | 0.00 (15-minute timeout) |
| 3: last seats | 1.00 | 1.00 |
| 4: application restart | 1.00 | 1.00 |
| 5: audit | 1.00 | 1.00 |

Test 2 remains unresolved. The latest Project 3 Test 5 audit matched, with
1,751 of 1,752 travelers correct and one search timeout; a full audit score
does not mean every request succeeded.

The one/two-node comparison measured **97.12 vs. 72.62 searches/s**, with HTTP
p95 **68.53 vs. 89.31 ms**. Two catalog nodes were slower for this workload.
Three primary-failure trials recovered in **4.922, 4.968 and 6.172 seconds**,
with zero lost or changed confirmed bookings and zero unresolved outcomes.
There were 476 acknowledged bookings across the trials, including 224
acknowledged before failure. All database nodes share one physical host.

See [the consolidated results](docs/PROJECT3_RESULTS.md),
[catalog analysis and query plans](docs/CATALOG_RESULTS.md), and the
[recovery evidence](experiments/results/recovery-20261208-171255/).

### Regenerate charts

Generate charts from the archived JSON, or substitute the paths printed by a
new completed run:

```powershell
uv run --no-sync --with matplotlib python -m experiments.render_results --catalog experiments/results/catalog-20261207-155026 --p2 experiments/results/paired-20261208-203245/p2 --p3 experiments/results/paired-20261208-203245/p3 --recovery experiments/results/recovery-20261208-171255 --output docs/figures
```

PNG and SVG outputs contain actual measurements; incompatible metadata is
rejected. The latest Test 2 timeout summaries have no load-stage measurements,
so the renderer produces a score chart without inventing a rush-load curve.

## Optional UI

```powershell
$env:FLIGHT_API_URL = 'http://localhost:18081'
uv run python -m app.gradio_ui
```

Open the printed URL, normally http://127.0.0.1:7860. Search, choose an itinerary,
enter passenger names, hold/book, and cancel using the returned booking ID.
For a repeatable demo, use BOI to JFK on **2027-03-15** with one passenger.
The **Hold seats and book** button calls both endpoints; payment is simulated.
[Search](docs/figures/ui-search.jpg), [booking](docs/figures/ui-booked.jpg) and
[cancellation](docs/figures/ui-cancelled.jpg) screenshots show the verified UI.

## Verification and compatibility

- [Search and catalog tests](tests/SEARCH.md)
- [Catalog setup and migrations](docs/CATALOG_NODES.md)
- [Project 2 additive migration](docs/CATALOG_CHECKPOINT.md)
- [Preserved Project 2 README](docs/PROJECT2_README.md)
- [Feature branch boundaries](docs/PROJECT3_BRANCHES.md)

The original `docker compose up -d --build` layout remains available on port
8080. Existing volumes need the additive migration documented above before using
new application code. Do not delete a volume to apply that migration.
