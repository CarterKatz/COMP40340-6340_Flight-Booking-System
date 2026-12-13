# Project 3 handoff

**Historical handoff:** the active branch and implementation have advanced.
Read [PROJECT3_STATUS.md](PROJECT3_STATUS.md) for the current verified state and
remaining work. The notes below preserve the original planning context.

## Start here

Continue the existing airline in the same repository. The user authorized feature
branch preparation and autonomous work; final architecture and teammate ownership
still need coordination. Preserve Project 2 for comparisons. Read
`docs/PROJECT3_BRANCHES.md` first: fresh GitHub inspection found newer team code
than the local checkout, including a UI and application restart endpoint.

- Workspace: `C:\Users\emcca\Documents\GitBranch\COMP40340-6340_Flight-Booking-System`
- Repository: https://github.com/CarterKatz/COMP40340-6340_Flight-Booking-System
- Current local branch: `Ethan`
- Project 2 baseline: `d6d4764` (Implement SQL flight search with availability and ranking).
- Update: d6d4764 is the search milestone. GitHub Ethan now points at aa047b3
  and Project-3 at b9341b9, with the same files. Preserve the newer fetched Ethan
  for the complete Project 2 comparison; do not discard the newer UI/restart work.
- At handoff, local `Ethan` matches the locally recorded `origin/Ethan`; no fresh
  remote fetch was performed. The only pre-existing untracked entry was `.vs/`.
- This handoff document is newly created and uncommitted. No branch was created
  or switched while preparing it. Leave unrelated IDE files alone.
- Project 3 target branch: `Project-3`, already created by the user. It was not
  present in this checkout's local branch list when inspected; fetch remote refs
  and locate it rather than creating a differently named replacement.

To locate and switch to the existing branch in the user's terminal:

```powershell
cd C:\Users\emcca\Documents\GitBranch\COMP40340-6340_Flight-Booking-System
git status --short --branch
git fetch origin
git switch Project-3
```

Git normally creates the local tracking branch when the name uniquely matches
origin/Project-3. Inspect its history and confirm it includes d6d4764; do not
reset it or overwrite other work. The untracked handoff file should
carry into the new branch. A separate checkout will need this file copied or
committed first. Do not force-push or alter the baseline branch.

## User preferences and ownership

Ethan explicitly confirmed ownership of test 5 (Audit). Do not infer ownership
of all Project 3 requirements. Carter and Tate are teammates. Tate supplied the
schema and reservation/audit infrastructure; Ethan replaced the temporary search
with SQL, built verification tools, and optimized its query plans.

Work in small checkpoints and report results. Distinguish observed results from
assumptions and tests that have not run. The user prefers plain explanations with
concrete details and dislikes long write-ups and buzzwords. The paper is shared;
Ethan's contribution should be proportionate to actual work, not a separate
full-length report. For Project 2, he requested at most about 25 percent.

## Current implementation

FastAPI + PostgreSQL 17 + psycopg pool + Docker Compose. One database currently
stores both scheduled-flight information and all reservation state.

- `compose.yaml`: app on port 8080 and one PostgreSQL database, persistent pgdata.
- Development API key: `dev-key`; all endpoints require bearer authentication.
- `app/search.py`: validates airports, calls SQL search, formats UTC JSON.
- `app/search_routes.py`: route discovery, availability, ranking, selection.
- `app/holds.py`: exact inventory decisions with flight locks.
- `app/bookings.py`: bookings, saved idempotent responses, cancellations.
- `app/admin.py`: audit endpoints. Reinspect restart support rather than assuming
  test 4 has been implemented or verified in the final baseline.
- `db/01_schema.sql`: flights, holds, hold_legs, bookings, passengers, idempotency.
- `tests/test_search.py`: PostgreSQL and HTTP correctness checks.
- `tests/search_benchmark.py`: original-versus-current handler diagnostics.
- `compose.test.yaml`: separate ephemeral test database on loopback port 55432.
- `tests/SEARCH.md`: reproducible validation instructions.
- `docs/SEARCH_DESIGN.md`: design, attribution, limitations and recorded results.
- `CONTRACT.md`: checked-in specification; compare with current upstream before
  implementation and report meaningful differences. Do not silently modify grader.

The flights table combines static schedule fields with mutable `seats_sold`.
`hold_legs` references flights. Holds/bookings assume transactions and flight
locks in one database. Splitting the catalog therefore requires a shared decision
about where authoritative inventory and foreign-key targets will live.

Search supports one or two legs, first-leg origin-local date, inclusive 45-240
minute layovers, active unexpired holds, whole-party availability, required
nonstop inclusion, at most twenty results, and deterministic ordering. Price is
per passenger. Ranking adds 3300 cents per trip hour and 8700 cents per stop.

The first SQL version scanned the full 175,224-flight catalog unnecessarily.
LATERAL connection lookups with OFFSET 0 and inventory ID-array lookups enabled
existing indexes to avoid those scans. These deliberate query shapes should be
understood before changing distributed search. Search does not reserve seats;
the hold endpoint remains the exact authority.

## Verified Project 2 evidence

Historical results, not fresh executions during handoff:

| Check | Result |
| --- | --- |
| Full repository pytest suite | 72 passed, one known TestClient deprecation warning |
| Controlled search suite | 50 checks, including 56 full-catalog route searches and 112 HTTP result comparisons |
| Test 3 on Tate's initial baseline | 10/10 rounds; not rerun for final search changes |
| Test 1 before final query optimization | 110/110 correct |
| Optimized test 5, seed 4340 | 1783/1783 correct, score 1.00, search p95 server 12.9 ms |
| Optimized test 5, seed 4341 | 1743/1743 correct, score 1.00, search p95 server 9.9 ms |

Both optimized audits reported exact reconciliation and rules kept. Complete,
same-seed tests 2-5 on both versions are still required for Project 3. Final
optimized steady rerun and final baseline test 4 are not established by this
history. Do not substitute historical search-only benchmarks for the new scale
experiment or database failover requirement.

## Project 3 assignment supplied by the user

Presentation: Thursday, December 10, 2026, in class.
Submission: Saturday, December 12, 2026, 11:59 p.m. Mountain; 200 points.

Required experiments:

1. Run Flight Control tests 2-5 on Project 2 and Project 3 with the same seed.
   Preserve JSON results and comparable environment settings for A/B charts.
2. Split the flight catalog across two database nodes. Compare the same search
   workload on one and two nodes and include a query plan. Keep the 2027 catalog
   for Flight Control checks; add at least one more generated year for the scale
   comparison. Both scale configurations must use the same expanded dataset.
3. Use synchronous replication for the booking database. Stop its primary during
   booking traffic, switch to standby, measure recovery time and any lost
   confirmed bookings. Manual failover is allowed.

Submission:

- README commands for startup, catalog loading, repeatable search and recovery tests.
- Shared PDF continuing Project 2: repository link and commit, API sequence
  diagram, UI screenshot or short video link, A/B load-test chart,
  one-versus-two-catalog-node chart, and recovery-time chart.
- Each teammate submits the same PDF and their own work-effort .txt separately.
- COMP6340: 5-8 pages including the replication comparison; same PDF also goes
  to Project 3 Research Paper. Confirm Ethan's section before fixing length.
- Presentation details and Canvas grading rubric still need to be provided/read.

Links:

- Contract: https://github.com/enochlev/flight-control/blob/main/CONTRACT.md
- Grader: https://github.com/enochlev/flight-control
- Presentation: https://nnu.instructure.com/courses/40574/pages/project-3-presentation

Attempts to retrieve the current contract and Canvas presentation through the
web tool failed in the previous turn. The assignment text above is available;
additional presentation/rubric details are not verified. Do not invent them.
The requested UI evidence needs clarification because Project 2 made a frontend
optional; do not assume an API docs screenshot satisfies it.

## Proposed direction, not an approved architecture

Separate scheduled-flight catalog data from authoritative reservation state.
Split the static catalog across two nodes and keep transactional inventory,
holds, bookings and idempotency together in the synchronously replicated booking
database. Determine how search joins catalog routes to current inventory and how
foreign keys and flight locks remain supported before editing schema.

Departure-airport partitioning is a candidate, not a decision. Handle connections
whose legs occupy different nodes. Compare application fan-out versus a database
coordinator/foreign tables using actual project constraints. Avoid a partition
that leaves one node unused by the measured workload and misleading speed claims.

For failover, verify replication is actually synchronous before taking bookings.
Record successful booking responses independently of the primary, stop it during
traffic, promote standby, redirect/reconnect the app, and reconcile all confirmed
bookings. Define recovery from failure injection to successful booking service,
including manual intervention. Prevent the old primary from returning as a
second writer. Flight Control test 4's app restart is a separate experiment.

## First checkpoints for the new conversation

1. Confirm branch/workspace, team responsibilities, course section and missing
   presentation/rubric requirements. Read fresh files and Git status.
2. Preserve d6d4764 and plan repeatable baseline tests 2-5 at seed 4340.
3. Agree on catalog partitioning, inventory ownership and failover interfaces
   with the team; define each experiment's dataset, workload and timing method.
4. Produce an implementation plan with checkpoints before coding.
5. Implement only the agreed portion; validate contract behavior after changes.
6. Save raw measurements/plans, create charts from measured data, update the
   shared paper and README, and prepare the presentation before December 10.

## Execution constraints encountered previously

Git metadata writes and Docker engine access were denied from the agent shell.
The user successfully ran those commands in PowerShell. Recheck current
capabilities; do not claim commits, starts or tests succeeded without output.
Direct access to the isolated PostgreSQL test container worked in some sessions.
In another session localhost:8080 returned 404 instead of the airline health
response; that steady run was stopped and is not valid regression evidence.
Check authenticated /health before starting long traffic runs. Environment proxy
configuration also interfered with one CLI attempt. Avoid hours of repeated
setup errors: use bounded connectivity checks and stop on infrastructure failure.

Do not delete Docker volumes to prepare experiments; retain existing data unless
the user authorizes its deletion. Audit tests themselves reset bookings/holds as
part of their documented operation. Do not run resetting tests concurrently.
