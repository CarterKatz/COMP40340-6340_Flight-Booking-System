# Five-slide presentation — target 10 minutes

Use exactly these five content slides. Put the team names, repository link and commit (`51d131e`, or the final integration commit) in the first slide's surrounding PowerPoint text. There is no separate title or closing slide. Check the separate Canvas required-slides list, which was not included in the supplied instructions.

| Slide | Time | Main point | Demo |
| --- | --- | --- | --- |
| 1. Design | 1:15 | Schedule rows are divided between two catalog nodes; all reservation writes remain in one synchronously replicated database. | None |
| 2. Booking and correctness | 2:15 | Ordered inventory locks prevent overselling; retry keys prevent duplicate bookings; holds expire; cancellation returns seats once. | Search → hold/book → show booking ID → cancel. |
| 3. Catalog and query plan | 1:30 | Same searches and results: one node was faster. Filters use remote indexes, but both nodes are contacted. | Point to the plan summary. Keep full JSON available if asked. |
| 4. Project 2 vs. Project 3 | 1:30 | Same seed and grader. Tests 3–5 pass on both; Test 2 times out on both. Latest P3 audit matched despite one search timeout. | None |
| 5. Recovery and conclusion | 3:00 | Stop and fence the primary, promote the standby, reconnect and reconcile confirmations. Archived recovery: 4.9–6.2 seconds, zero lost confirmations. | Run the prepared isolated recovery trial, then interpret its actual output. |

Suggested participation: Carter leads slide 1 and the UI portion of slide 2; Tate explains correctness in slide 2 and recovery in slide 5; Ethan leads slides 3–4. Agree on this together. Everyone should be able to answer questions about every section.

## Short speaking cues

**1 — Design:** “We split the read-only flight schedule, but kept inventory, holds, bookings and retry answers in one writable database. That keeps a connecting reservation atomic even when its flight schedule spans catalog nodes. The standby is a physical copy of that booking database.”

**2 — Correctness:** “Search is a snapshot. Holding locks the flight inventory rows in flight-ID order and counts active, unexpired holds before accepting a request. Booking saves the sale and its retry answer together. We acknowledge success after commit; identical retries replay the original answer.” Demonstrate one booking and cancellation. Payment is simulated, and the UI's booking button calls hold and then book.

**3 — Catalog:** “Using the same 350,784 flights and repeated searches, one node handled 97.12 searches per second versus 72.62 for two. p95 rose from 68.53 to 89.31 milliseconds. Results matched. Actual plans show indexed remote filtering, but also queries to both nodes. More remote work may explain the slowdown; we did not isolate each cost.” All nodes share one laptop, and the split layout has twice the catalog resources. The displayed node timings are separate diagnostic probes, not components to add to the coordinator time.

**4 — A/B:** “Both versions used seed 4340 and the same current grader. Project 2 received only the required API-key compatibility change. Tests 3–5 passed; Test 2 hit the 15-minute limit on both. The chart's latency bars are Test 5 server p95, not Test 2 capacity. P3 had one search timeout, although its booking audit matched.” Different deployment resources and multiple changes prevent attributing all slowdown to replication.

**5 — Recovery:** “Synchronous commits wait until the standby applies the log. We record received confirmations outside the database, kill the primary, verify it stays stopped, promote the standby and continue through the same API.” Show the live report's recovery time, lost/changed confirmations, unresolved outcomes and pass status. “Across the archived trials, 476 bookings were acknowledged, including 224 before failure; none were lost or changed. Recovery took 4.922–6.172 seconds.” Conclude: “Correctness and failover held in these experiments; distributing the catalog did not improve this workload, and Test 2's timeout remains unresolved.”

## Demo preparation

Use the latest integrated Project-3 checkout. Before the timer starts, start the ordinary airline/UI and build a fresh isolated recovery lab. Exact commands are in the parent `PRESENTATION_NOTES.md` under **Live demonstration runbook**. A copy of that command section is provided below so these concise notes are sufficient during rehearsal.

Ordinary airline and UI, in a separate terminal:

```powershell
docker compose -f compose.replication.yaml up -d --build
curl.exe http://localhost:18081/health
$env:FLIGHT_API_URL = 'http://localhost:18081'
uv run python -m app.gradio_ui
```

Fresh recovery lab, before class; retain these variables in this terminal:

```powershell
$demoProject = 'flight-recovery-demo-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
$demoEvidence = 'data/project3/' + $demoProject
$demoCompose = @('compose', '-f', 'compose.replication.yaml', '-f', 'compose.recovery.yaml', '-p', $demoProject)
docker @demoCompose up -d --build
curl.exe http://localhost:18581/health
```

Wait for successful health. Keep this recovery database empty until slide 5. For the live trial:

```powershell
uv run python -m experiments.recovery --project $demoProject --output $demoEvidence
```

Rehearse its complete duration; traffic, metadata collection and reconciliation take longer than just the failure/promotion interval. The driver verifies synchronous state and at least ten confirmations before killing the isolated primary. Explain the recovery chart while it runs. Show the observed live result rather than promising the archived time. Afterward:

```powershell
docker @demoCompose down
```

Retain volumes and evidence. Do not restart the fenced primary; use a new project for another rehearsal. Do not run graded tests during the UI demo. Use 2027-03-15, BOI → JFK, one demo passenger. API keys are no longer required by the latest grader. These commands were prepared from the reviewed code; no live trial was run while creating these presentation materials.

## Four answers everyone should know

- **Why can't two requests sell the last seat?** All seat-changing operations use the same ordered inventory locks and include live holds in availability.
- **What if a booking response is lost?** Retry the original idempotency key; the booking and its saved response committed together.
- **Why fence before promotion?** Prevent two writable primaries accepting divergent bookings.
- **What are the limits?** Same physical host, orchestrated promotion, temporarily one booking node afterward, slower two-node searches, and unresolved Test 2 timeouts.

The figures are based on reviewed commit `51d131e` and the archived catalog, paired and recovery runs identified in `measurements.json`. Full query plans are in `query-plan-evidence.json`. No PowerPoint is included.
