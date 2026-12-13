# Reproduce the catalog search comparison

The four-phase host-terminal run is complete. See
[CATALOG_RESULTS.md](CATALOG_RESULTS.md) for the reviewed results and preserved
raw evidence. The commands below reproduce the experiment.

Use the isolated lab with the full 2027 and 2028 dataset. Stop other airline tests
and background work while measuring. The benchmark is read-only and refuses a
lab containing bookings, holds or sold seats. It never calls reset. Preserve any
existing reservation data and use an empty lab for this experiment.

From the repository root, run in a terminal that can operate Docker Desktop:

```powershell
pwsh -NoProfile -File scripts/run-catalog-comparison.ps1
```

This runs four phases in order: **single, split, split, single**, then restores
split. It stops the API during each offline topology change, retains volumes,
loads the identical catalog, builds current application code, and waits for
health. Node 2 is stopped during single-node measurements. Each phase warms the
same saved 96-request workload once, then measures three passes with four
concurrent HTTP clients. Both years, both origin partitions, nonstops and
connections are represented. The request seed is 4340.

The run takes several minutes. Do not run Flight Control alongside it or edit
application/configuration files while it is running. The script attempts to
restore split even if measurement fails. If restoration itself fails, leave the
API stopped and rerun the documented split setup successfully before use.

## Evidence

A new timestamped directory under `data/project3/comparison-*` contains:

- `workload.json`: exact saved query parameters, reused in every phase.
- Four raw measurement JSON files: every response hash and HTTP/server timing,
  per-round throughput and p50/p95, dataset fingerprint, database version and
  settings, source commit and file fingerprint, dirty status, client versions,
  machine details, and coordinator plus actual catalog-node query plans.
- Container status and configured CPU/memory limits for each phase.
- `comparison.md`: results table, generated only after validating compatible
  workload, dataset, source, settings and identical responses across layouts.

Each active PostgreSQL container has one CPU and 512 MiB. Two catalog nodes
therefore get twice the aggregate catalog CPU and memory; coordinator and API
limits stay fixed. All containers share one laptop. Consult the saved actual
container limits rather than assuming the policy text proves allocation.

The workload uses persistent HTTP connections. HTTP latency starts after a
request acquires a client concurrency slot, so it excludes client queue time.
Throughput covers the complete measured batch. Server times come from the
application's `Server-Timing` header. Percentiles use nearest rank. These are
warm-cache measurements, not a cold-start experiment or Flight Control score.

Report all rounds and differences between the two runs of each layout. Do not
select only the fastest round. Charts and interpretation should follow the
complete paired run; no speedup is assumed.

## Initial live finding: JIT compilation

An initial split-only live run with PostgreSQL's default JIT setting returned
matching results through one warmup and three measured passes. It sustained
4.65–5.24 searches/s; HTTP p95 was 1.92–2.19 seconds. This is diagnostic evidence,
not the final paired comparison. Raw data:
`data/project3/split-initial-measurement.json`.

The coordinator's plans showed about 0.42–0.52 seconds of LLVM compilation for
some searches. Actual catalog-node plan probes were under a millisecond. A
session-local JIT on/off check on the live coordinator produced identical
itineraries and these individual diagnostic query times:

| Search | JIT on | JIT off |
| --- | ---: | ---: |
| DEN–ORD | 478.86 ms | 56.11 ms |
| LAX–SFO | 460.84 ms | 34.17 ms |
| BOI–JFK | 7.41 ms | 6.45 ms |

Raw plans are in `data/project3/jit-diagnostic.json`. These are individual SQL
diagnostics, not repeated end-to-end benchmark results. The initial run used
different source/configuration from the forthcoming paired run and must not be
combined with it as though all settings matched.

`compose.catalog.yaml` now sets `jit=off` for every PostgreSQL container in both
layouts. The comparison script recreates containers with that command while
retaining volumes. The measurement CLI verifies the coordinator's actual setting
and records it. Until those containers are recreated, the existing API still uses
the previous setting. This configuration change applies only to the isolated lab.

## Individual measurement and comparison commands

For an already configured, empty lab with the expected JIT setting:

```powershell
uv run python -m experiments.catalog_benchmark measure --layout split --output data/project3/my-split.json
```

The CLI refuses to overwrite raw measurement files. To compare saved compatible
single and split files:

```powershell
uv run python -m experiments.catalog_benchmark compare data/project3/my-single.json data/project3/my-split.json --output data/project3/comparison.md
```

Validation completed before the host-terminal paired run: a real split-layout
warmup plus 288 measured requests; nine Python evidence-validation checks;
PowerShell syntax validation; and mocked orchestration success/failure checks
covering phase order, stopping node 2, and restoring split after an error. The
agent cannot operate the Docker engine pipe, so it cannot switch the live layouts
itself. The user subsequently completed the paired run in the host terminal;
the agent independently revalidated its four measurement files and container
status records. See the results linked above.
