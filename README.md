# Flight Booking System — Project 3

FastAPI airline backend with two PostgreSQL catalog nodes and a synchronously
replicated booking database. All reservation state remains in one transaction
domain. The original Project 2 build is preserved for comparison.

## Start the airline

Requires Docker Desktop. From the repository root:

```powershell
docker compose -f compose.replication.yaml up -d --build
```

- API: **http://localhost:18081**
- Bearer API key: **dev-key**

Startup generates and loads the unchanged 2027 Flight Control catalog, starts
both catalog nodes, verifies the synchronous booking standby, then starts the
API. These volumes are separate from the original Project 2 installation.

```powershell
curl.exe -H 'Authorization: Bearer dev-key' http://localhost:18081/health
```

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

Install [uv](https://docs.astral.sh/uv/), then:

```powershell
uv sync
uv run flightcontrol test --url http://localhost:18081 --key dev-key --test 5 --seed 4340 --json
```

Use test 2, 3, 4 or 5 as required. Each graded test resets its target airline.
Run tests sequentially and do not create bookings through the UI during them.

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

Scripts retain timestamped raw JSON and logs under `data/project3/`. Reviewed
results are preserved separately under `experiments/results/`. See
[measured catalog results](docs/CATALOG_RESULTS.md) and the
[API sequence diagram](docs/API_SEQUENCE.md).

The catalog scale lab uses port 18080, the pinned baseline 18082 and recovery
trials 18581. The 2028 catalog is for scale comparisons only. Graded checks use
2027. Experiments do not modify the original airline's volumes.

Generate charts from completed JSON, using the paths printed by the scripts:

```powershell
uv run --no-sync --with matplotlib python -m experiments.render_results --catalog experiments/results/catalog-20261207-155026 --output docs/figures
```

Add `--p2 <paired-run>/p2 --p3 <paired-run>/p3` for A/B charts and
`--recovery <recovery-run>` for recovery times. PNG and SVG outputs contain actual
measurements; incompatible or incomplete evidence is rejected.

## Optional UI

```powershell
$env:FLIGHT_API_URL = 'http://localhost:18081'
uv run python -m app.gradio_ui
```

Open the printed URL, normally http://127.0.0.1:7860. Search, choose an itinerary,
enter passenger names, hold/book, and cancel using the returned booking ID.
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
