# Catalog search comparison

All response hashes match across layouts.

| Layout | Run | Round | Requests/s | HTTP p50 ms | HTTP p95 ms | Server p95 ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| single | 1-single | 0 | 96.48 | 36.69 | 69.89 | 60.20 |
| single | 1-single | 1 | 89.88 | 40.80 | 69.57 | 56.10 |
| single | 1-single | 2 | 102.34 | 34.59 | 60.62 | 48.70 |
| split | 2-split | 0 | 73.75 | 48.21 | 94.91 | 84.20 |
| split | 2-split | 1 | 74.40 | 48.35 | 82.63 | 72.20 |
| split | 2-split | 2 | 76.36 | 49.37 | 81.62 | 65.90 |
| split | 3-split | 0 | 73.02 | 49.16 | 89.72 | 73.70 |
| split | 3-split | 1 | 71.50 | 52.20 | 90.53 | 75.60 |
| split | 3-split | 2 | 67.38 | 57.53 | 91.39 | 74.00 |
| single | 4-single | 0 | 94.92 | 33.56 | 87.01 | 77.10 |
| single | 4-single | 1 | 106.09 | 36.05 | 58.07 | 41.00 |
| single | 4-single | 2 | 94.73 | 37.96 | 67.78 | 53.40 |

Warm caches; one full warmup per run; fixed concurrency; HTTP time excludes client queue wait.
Two catalog nodes have twice the aggregate catalog CPU/memory. All containers share a host.
This is a read-only scale experiment, separate from Flight Control tests 2–5.
