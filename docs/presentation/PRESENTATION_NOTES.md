# Project 3 presentation materials

The presentation has been condensed to **five slides**. Use [the concise notes](five-slides/SPEAKING_NOTES.md) and [five-slide preview](five-slides/five-slide-visuals.pdf). The longer running order below is retained as background reference.

Prepared for Thursday, December 10, 2026. Target: **10 minutes**, inside the rubric's 8–12 minute range. No PowerPoint file is included. Use whichever PNG/SVG figures help your own slides.

The supplied assignment and rubric are the basis for this outline. The separate Canvas presentation page and the rubric's collapsed longer descriptions were not supplied, so check those for exact required slide titles or content before finalizing.

## What is in this package

| File | Suggested use |
| --- | --- |
| `images/01-system-architecture.png` | Explain why schedules are sharded and booking writes stay together. |
| `images/02-booking-api-sequence.png` | API sequence diagram: search, hold, book, synchronous acknowledgement. |
| `images/03-last-seat-locking.png` | Explain the concurrency mechanism with a one-seat example. |
| `images/04-catalog-one-vs-two.png` | Same-workload scale comparison, including the slower two-node result. |
| `images/05-project2-vs-project3.png` | Latest A/B scores and Test 5 endpoint p95 server latency. |
| `images/06-booking-recovery.png` | Three recovery times, lost confirmations and pre-failure counts. |
| `images/07-query-plan-evidence.png` | Selected actual plan evidence and the interpretation. |
| Matching `.svg` files | Vector copies for sharp resizing. PNG is the simplest PowerPoint import. |
| `images/ui-*.jpg` | Existing repository screenshots of search, confirmation and cancellation, copied unchanged. |
| `visuals-preview.pdf` | One figure per page, for reviewing or printing; not a slide deck file. |
| `visuals-overview.png` | Thumbnail overview of all seven figures. |
| `query-plan-evidence.json` | Full coordinator and two node plans underlying the plan figure. |
| `measurements.json` | Measurements used in the charts, with source archive paths. |
| `build_assets.py` | Reproducible figure generator. |

PNG figures are **2560 × 1440**, 16:9, on a light background. Keep their aspect ratio. Each already has a headline, so avoid adding another large title over the image. The figures can also go into the shared paper, with source captions.

## Suggested running order

This is a proposed structure, not a claim about the unseen required-slides list. Speaker assignments are suggestions; agree on roles together, and everyone should understand every section.

| Time | Content | Visual / action | Suggested lead |
| --- | --- | --- | --- |
| 0:00–0:30 | Goal, repository and reviewed commit | Team/title slide you make; link and `51d131e` | Carter |
| 0:30–1:20 | Architecture and why writes stay together | Figure 01 | Carter |
| 1:20–2:25 | Booking sequence and last-seat protection | Figures 02–03 | Tate |
| 2:25–3:30 | Live search, hold/book and cancel | Gradio UI; show booking ID and cancelled status | Carter |
| 3:30–4:35 | One-node vs. two-node measurements | Figure 04 | Ethan |
| 4:35–5:10 | What the actual query plan shows | Figure 07 | Ethan |
| 5:10–6:15 | Project 2/3 A/B results and audit | Figure 05 | Ethan |
| 6:15–8:00 | Live isolated primary failure and reconciliation | Prepared recovery terminal; Figure 06 after output | Tate |
| 8:00–9:00 | Recovery interpretation and limitations | Figure 06 | Tate |
| 9:00–9:25 | Closing: what worked and what remains | Brief closing slide you make | Ethan |
| 9:25–10:00 | Transition/demo buffer | Keep the presentation within 8–12 minutes | All |

Do not assume questions are included in the timed presentation; confirm the instructor's format. The rubric awards **40 points for individual questions**, so rehearse outside your assigned speaking section.

## Speaking cues

### Opening and architecture

“We continued our PostgreSQL airline and tested two changes: splitting the schedule across database nodes, and keeping a synchronous copy of the booking database. The main design choice was to keep every reservation write in one database transaction, even when a connecting flight's schedule comes from different catalog nodes.”

Point to the catalog nodes and say they contain different schedule rows. Point to the standby and say it copies the booking database. Explain that these are separate operations: partitioning data and replicating data.

The latest reviewed integrated branch is `Project-3` at `51d131e`. If new fixes are committed after this review, use that new integration commit in the presentation and paper and identify which commits produced the archived measurements. Do not label all historical experiments as measured at the final documentation commit.

### Booking and concurrency

“Search shows what was available when the query ran. A hold checks again while locking the relevant inventory rows. The hold lasts 60 seconds. Booking converts that hold into a sale and saves the booking, passengers and retry response in the same transaction.”

For the last-seat illustration: “The competing requests all need the same row lock. The first successful transaction records its hold before releasing the lock. The next request sees that hold and cannot reserve the same remaining capacity.”

The important details to remember are `ORDER BY flight_id FOR UPDATE`, active/unexpired hold accounting, and commit before the HTTP success response. The database's sold-seat constraint is extra protection; it does not replace the hold calculation.

“If a booking commits but the response is lost, the client repeats the original idempotency key. We return the saved original response instead of booking again. Cancelling repeatedly returns seats only once.”

Payment is a contract simulation using `tok_ok_` tokens, not a real card processor. The system reserves seat quantities rather than numbered seats.

### Live UI

Use BOI → JFK, March 15, 2027, one passenger and a demo name. Click search, choose an itinerary, then **Hold seats and book**. Explain that this button issues two API calls. Show the booking ID and confirmed status, then cancel and show `cancelled`.

Say which backend the UI is using: the ordinary Project 3 API on port 18081. Do not accidentally demonstrate the toy in-memory airline or a different port.

### Catalog comparison — Ethan's main explanation

“We used 350,784 generated flights covering 2027 and 2028. Both layouts received the same 96 saved searches. We warmed the system, repeated the measurements and used single, split, split, single order. Every measured response hash matched.”

“One catalog node handled 97.12 searches per second, compared with 72.62 for two. HTTP p95 increased from 68.53 to 89.31 milliseconds. Distributing this catalog did not improve this workload.”

Avoid reading every number on the figure. Explain the result: a small indexed query can cost less on one node than coordinating remote queries across two. Extra remote work is a plausible explanation supported by the plans, not a separately isolated cause.

The origin-based byte-sum partition is deterministic but imbalanced, about 31%/69%. Both nodes share the same laptop, and two catalog nodes receive twice the catalog CPU/memory allocation. These limitations prevent a broad conclusion about larger distributed deployments.

### Query plan

“These are actual recorded query plans. The coordinator sends airport/date filters to the remote tables, and the nodes use indexes. Connection lookups also receive departure-time bounds. However, the catalog view still contacts both foreign tables, even when one contains no matching origin.”

Figure 07 shows one split-layout BOI–JFK coordinator probe at 22.402 ms, plus separate node-side diagnostic queries at 0.095 and 0.068 ms. **Do not add those node timings together or call them HTTP latency.** They are different probes. Keep the full JSON accessible in case the instructor asks for the actual plan rather than the annotated summary.

### A/B load results and Test 5 — Ethan's main explanation

“Both versions used the same seed, current grader and 2027 catalog. Project 2 received only the change needed to accept the new grader without an API key. Tests 3, 4 and 5 passed on both projects. Test 2 hit the overall 15-minute limit on both, so that remains unresolved.”

“Test 5 keeps its own booking record while it sends duplicates, cancellations and abandoned holds. Our exported bookings, inventory and financial totals matched that external record.”

Be precise about the latest Project 3 run: the audit score is 1.00, but 1,751 of 1,752 travelers completed correctly because one search timed out. A full audit score does not mean every request succeeded.

The bars are Test 5 p95 **server handling** times, not HTTP round-trip times and not a successful Test 2 capacity measurement. P3 search p95 is 272.7 ms versus 10.5 ms in P2 in this particular paired run. We have not isolated that regression's cause. The deployments differ in several ways and have different total resources; do not attribute the entire change to synchronous replication.

The requested load-comparison evidence is incomplete in the sense that Test 2 produced timeout summaries rather than stage-by-stage successful capacity results. Show those failures honestly; ask the instructor if the available endpoint latency comparison and timeout evidence meet the requested figure, or finish a diagnostic rerun before submission.

### Live failover and recovery

“Before failure, commits wait for the standby to apply the write-ahead log. We keep successful responses in a separate fsynced ledger. We kill the primary, verify that it stays stopped, promote the standby and continue booking through the same API.”

Explain fencing: “We must prevent the old primary from writing again, or two primaries could accept conflicting bookings.”

Explain reconnecting: “The application's connection string lists both database hosts and accepts a writable server. Connections can use the standby after promotion.”

After the report prints: point to `passed`, `recovery_seconds`, `acknowledged_unique`, `lost_confirmed`, `changed_confirmed`, `unresolved` and `errors`. Empty failure lists and `passed: true` are the result to demonstrate, not just a healthy HTTP response.

### Recovery interpretation and closing

“Our three archived trials recovered in 4.922, 4.968 and 6.172 seconds. We checked 476 acknowledged bookings across the trials, including 224 acknowledged before the failures. None were lost or changed, and no unknown outcome remained unresolved.”

“Recovery time includes failure injection, fencing, promotion and the first acknowledgement for a new booking intent created after promotion. It is not just the time to run the promote command.”

“This is orchestrated failover, not an automatic failover service. After promotion there is one booking node until we rebuild redundancy. All containers share a laptop, so this experiment does not protect against loss of the entire host.”

Close with: “The reservation rules and recovery checks held in these experiments. Partitioning alone did not make selective searches faster. The remaining performance issue is the Test 2 timeout and understanding the slower searches in the newest paired run.”

## Live demonstration runbook

These commands are for the **latest integrated Project-3 code**, not the five-commit-older application still in the original local checkout at review time. Resolve the local branch update before rehearsing; preserve any uncommitted work. The visual generator itself does not merge code, run traffic or change a database.

### Before class: ordinary airline and UI

```powershell
docker compose -f compose.replication.yaml up -d --build
curl.exe http://localhost:18081/health
$env:FLIGHT_API_URL = 'http://localhost:18081'
uv run python -m app.gradio_ui
```

The latest Flight Control CLI does not accept `--key`. Do not run a graded test during the UI demonstration because tests reset their target airline. The ordinary UI API is 18081; the isolated recovery demonstration API is 18581.

### Before class: prepare one fresh recovery project

Use a separate terminal. Keep these variables in that terminal for the live command and cleanup.

```powershell
$demoProject = 'flight-recovery-demo-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
$demoEvidence = 'data/project3/' + $demoProject
$demoCompose = @('compose', '-f', 'compose.replication.yaml', '-f', 'compose.recovery.yaml', '-p', $demoProject)
docker @demoCompose up -d --build
curl.exe http://localhost:18581/health
```

Check Docker's exit status and wait for a successful health response. All images and the new catalog should be prepared before the presentation clock starts. The recovery lab must be fresh, with no holds or bookings; do not point the UI at it. Port 18581 must be free, so stop an earlier recovery lab before preparing the next.

### During class: run booking traffic and inject failure

```powershell
uv run python -m experiments.recovery --project $demoProject --output $demoEvidence
```

The existing driver runs four workers targeting five bookings/second, waits 15 seconds before failure, then continues 20 seconds after promotion and reconciles the ledger. It requires at least ten confirmations and verified synchronous state before killing anything. Setup, metadata capture and final reconciliation add time; rehearse the whole command on this laptop rather than promising a fixed duration.

While traffic runs, explain the architecture and fencing. Show the final report and connect its fields to the saved chart. The new live result may differ from the archived 4.9–6.2 second range; report the result actually observed.

If the command fails, show the error and use the archived reports to explain the completed experiment. Archived results or screenshots support an explanation but do not replace the rubric's live recovery demonstration. A short rehearsal recording can be a backup if the instructor permits it; none was recorded during preparation of this package.

### After the demonstration

```powershell
docker @demoCompose down
```

This stops the trial and retains evidence and database volumes. Do not use `down -v` or restart the fenced primary. For another rehearsal, choose a new project name and fresh volumes; the promoted standby is no longer an untouched standby.

## Individual question practice

Have each person answer without reading, then point to the code.

| Question | Essential answer | Code |
| --- | --- | --- |
| Where is the last-seat decision made? | Under ordered inventory row locks, with live holds included. | `app/holds.py:create_hold` |
| Why does search not lock inventory? | It is advisory; a later hold rechecks availability. | `app/search_routes.py:available_routes` |
| Why does expiry not need a cleanup timer? | Expired holds are excluded by timestamp conditions. | `app/holds.py:seat_counts` |
| What prevents duplicate booking? | Unique retry key, request hash, saved answer and booking commit together. | `app/bookings.py:create_booking` |
| Can cancelling twice return seats twice? | Only the confirmed-to-cancelled transition decrements sold seats. | `app/bookings.py:cancel_booking` |
| How can a connection cross shards safely? | Schedule reads can cross shards; reservation writes remain one local transaction. | `app/catalog_deploy.py`, `app/bookings.py` |
| What does remote_apply buy us? | A successful commit waits for the synchronous standby to apply WAL. | `app/replication_setup.py`, Compose |
| What if only the standby fails? | New synchronous commits can wait; this availability cost is part of the choice. | Synchronous standby settings |
| What if the response times out after commit? | Outcome is uncertain; retry the original key. | Retry table and recovery reconciliation |
| What avoids two primaries? | Verify the failed primary is stopped before promoting the standby. | `experiments/recovery.py` |
| What does zero lost mean here? | Acknowledged responses were reconciled against the recovered database. | External JSONL ledger and recovery reports |
| Did two nodes improve search speed? | No, and the plans show remote coordination work; broader scaling is untested. | Catalog results and query plans |
| Is a 1.00 Test 5 score perfect request reliability? | No; latest P3 audit matched despite one timed-out search. | Latest raw Test 5 JSON |
| What does Test 4 prove compared with the recovery trial? | Application restart persistence versus primary database failover. | `app/restart.py` versus `experiments/recovery.py` |

## Rubric and submission reminders

| Requirement | Material available / remaining action |
| --- | --- |
| Booking correctness, partitioning and recovery · 80 points | Code walkthrough, raw test evidence, plan evidence and three failover reports. Test 2 remains unresolved. |
| Reproducible runs and measurements · 40 | README/script procedures and source archives exist. Correct stale `--key` examples before submission. |
| Individual questions · 40 | Rehearse the table above with everyone. |
| Paper · 20 total | The supplied instructions require the shared short PDF for COMP40340 too. Finish the P2 paper; include repository + commit, API sequence, UI evidence and the three comparisons. Only COMP6340 has the stated 5–8 page research-paper requirement. |
| Presentation · 20 total | 8–12 minutes, required slides checked against the separate page, live UI and recovery, clear participation. |
| Individual work effort | Each person submits their own `.txt` separately. Record actual contributions and distinguish implementation from experiment/review work. |

Do not claim full rubric compliance from these materials alone. The team must finish its slides, shared paper, individual statements and live rehearsal. Submission is Saturday, December 12 at 11:59 p.m. Mountain time.

## Provenance and regeneration

Reviewed repository: https://github.com/CarterKatz/COMP40340-6340_Flight-Booking-System/tree/51d131e

Latest paired archive: `experiments/results/paired-20261208-203245/`.
Recovery archive: `experiments/results/recovery-20261208-171255/`.
Catalog archive: `experiments/results/catalog-20261207-155026/`.
Historical experiment commits and source fingerprints are retained in their metadata; the catalog experiment predates the latest compatibility update.

From a current integrated checkout containing those archives:

```powershell
uv run --no-project --with matplotlib --with pillow python docs/presentation/build_assets.py
```

For this review's separate fresh checkout, pass `--source data/review-project3-20261209`. Re-rendering reads archived files and writes presentation files only. No airline is started, reset or failed over. The included UI screenshots are existing evidence; the charts and diagrams were newly rendered from the source and recorded results.
