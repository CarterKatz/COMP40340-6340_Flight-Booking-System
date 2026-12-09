# Project 3 measured results

Paired checks use seed **4340**, the same unmodified grader and client, and the same 2027 catalog.

| Flight Control test | Project 2 score | Project 3 score | P2 rules kept | P3 rules kept |
| --- | ---: | ---: | --- | --- |
| 2 | 0.00 | 0.00 | False | False |
| 3 | 1.00 | 1.00 | True | True |
| 4 | 1.00 | 1.00 | True | True |
| 5 | 1.00 | 1.00 | True | True |

The original baseline was not repaired to improve its results. Full failures, steps and timings are retained.
Project 3 has additional database nodes and a synchronous standby; total resources differ.

Raw paired evidence: [paired-20261208-203245](../experiments/results/paired-20261208-203245/).

## Booking database failure

| Trial | Recovery seconds | Acknowledged bookings | Lost confirmations | Changed confirmations | Unresolved outcomes | Passed |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 4.922 | 160 | 0 | 0 | 0 | True |
| 2 | 4.968 | 160 | 0 | 0 | 0 | True |
| 3 | 6.172 | 156 | 0 | 0 | 0 | True |

Recovery is measured from the SIGKILL command start to the first new booking acknowledgement after promotion.
The old primary is inspected as stopped before promotion. Every acknowledged booking is checked against the external fsynced ledger.
Unknown requests are replayed with their original keys and reported separately. After promotion there is temporarily only one booking node.
All containers share a physical host; this does not test loss of the laptop or separate storage devices.

Raw recovery evidence: [recovery-20261208-171255](../experiments/results/recovery-20261208-171255/).

## Catalog comparison and charts

See [the reviewed catalog results](CATALOG_RESULTS.md) for the four-phase one/two-node experiment and query-plan findings.
The two-node variant was slower in that warm-cache workload; no general speedup is claimed.

![Catalog comparison](figures/catalog-comparison.png)

![Paired Flight Control load test](figures/flightcontrol-load.png)

![Flight Control scores](figures/flightcontrol-scores.png)

![Recovery times](figures/booking-recovery.png)

Raw results include source commits and dirty-tree fingerprints. Record the final integration commit when submitting or presenting.
