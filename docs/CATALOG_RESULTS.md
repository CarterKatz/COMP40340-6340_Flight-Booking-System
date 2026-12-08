# One versus two catalog nodes: measured results

The completed four-phase comparison used single, split, split, single layouts.
Every measured response hash matched across all layouts and repeats. Raw
evidence, including every HTTP sample, workload, coordinator/node plans,
container states and resource limits, is preserved in
[`experiments/results/catalog-20261207-155026`](../experiments/results/catalog-20261207-155026/).
`SHA256SUMS.json` records hashes of the 14 original evidence files.

## Configuration

- 350,784 generated flights: unchanged 2027 catalog plus 2028.
- Dataset fingerprint:
  `51cdd93f0d6340957fb572c86fd2e853c6f47d88f7e68cc8396415e857979707`.
- 96 fixed search requests, seed 4340, both years and both origin partitions.
- Four concurrent HTTP clients, one full warmup per phase, three measured passes.
- Two phases per layout: 576 measured requests per layout, 1,152 total.
- JIT disabled in every measured coordinator session; other recorded database
  settings, PostgreSQL version, workload hash and source fingerprint matched.
- Actual container status confirms catalog 2 was stopped in both single phases
  and running in both split phases. Containers have one CPU and 512 MiB each;
  setup has no such limits but had exited before measurements. Two active
  catalog nodes get twice the aggregate catalog resources. Same physical laptop.
- Base commit `b9341b9655070db22a31e7c946caabd026d900a9`, uncommitted feature
  changes present. Measured source fingerprint:
  `d3bf621dd27667dc61bd0f57808ed54e7575627663f4d0e14de5d0355176cbea`.
  Record the eventual feature/integration commit in the final paper; this base
  commit alone does not identify the measured implementation.

## Pooled results

| Metric | One catalog node | Two catalog nodes |
| --- | ---: | ---: |
| Measured HTTP requests | 576 | 576 |
| Throughput | 97.12 searches/s | 72.62 searches/s |
| HTTP median | 36.77 ms | 51.34 ms |
| HTTP p95 | 68.53 ms | 89.31 ms |
| Per-round throughput range | 89.88–106.09 searches/s | 67.38–76.36 searches/s |

Throughput is total requests divided by the sum of measured batch durations.
Latency percentiles are nearest-rank percentiles of all 576 individual samples
per layout, not averages of per-round percentiles. See the archived
`comparison.md` for all twelve measured rounds. Warmup and setup time are excluded.
HTTP latency excludes time waiting for a client concurrency slot; throughput
includes the complete measured batch.

For this workload, splitting lowered throughput by approximately **25.2%** and
increased HTTP p95 by approximately **30.3%**. Every single-node round was faster
in throughput than every split round. This is a repeatable result within this
small experiment, not proof of performance at other scales or loads.

## What the plans show

The coordinator sends airport/date and connection-time predicates to the remote
tables. Actual node-side plans include the origin/date and origin/departure
indexes; bounded connection probes take under a millisecond. Splitting retains
UNION ALL over both foreign tables, so a search contacts both nodes, including
the node without matching rows. Connection legs also require remote lookups.

Coordinator plan probes for BOI–JFK were approximately 13–14 ms on one node and
22–25 ms on two. DEN–ORD was approximately 22–27 ms versus 48–50 ms. LAX–SFO
was approximately 19–22 ms versus 38–43 ms. These are individual diagnostic
execution times, separate from HTTP percentiles.

The extra remote work and coordinator overhead are a plausible explanation for
the slowdown. This experiment does not isolate their individual costs. It shows
that distributing a catalog does not automatically accelerate selective searches
when one indexed node already handles the workload efficiently. The 31%/69%
partition imbalance and shared host also limit scaling conclusions.

## Acceptance and remaining work

The one/two-node scale comparison now has paired timings, identical-result
checks, resource records and coordinator plus actual node query plans. The
script restores the split layout after the final single-node measurement.

Still separate: paper charts, paired Project 2/3 Flight Control tests 2–5,
synchronous booking replication and the failure/recovery experiment. This
read-only benchmark supplies no evidence about lost confirmed bookings during
failover. Longer measurement windows and additional concurrency levels would be
useful before making broader throughput claims.
