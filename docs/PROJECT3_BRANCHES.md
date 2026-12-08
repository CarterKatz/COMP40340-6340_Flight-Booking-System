# Project 3 branches and integration plan

Current implementation and commit-packaging workflow:
[PROJECT3_STATUS.md](PROJECT3_STATUS.md). The observed-state section below
records the original setup history; it is not a current progress report.

## Implemented replacement interfaces

- `catalog_flights`: ten static columns, read by SQL search and itinerary
  validation. `CATALOG_LAYOUT=single|split` is an offline loader setting, not an
  application mode flag. There is no implemented `CATALOG_MODE` flag.
- `flight_inventory`: local flight_id/capacity/seats_sold; ordered row locks and
  hold-leg foreign keys stay inside the booking transaction domain.
- `DATABASE_URL`: writable booking connection. The replication lab uses libpq
  multihost read-write selection; replacement replication setups must retain a
  writable connection through this setting.
- Each replaceable feature includes its own Compose files, setup/validation,
  recovery driver where relevant, and tests. The experiment wrapper consumes
  `app.replication_setup.status/verify`; a teammate's replication implementation
  should supply that adapter or update its experiment integration explicitly.
- The final packaging script produces separate feature diffs with shared
  dependencies, not unrelated branches that independently rename the same schema.
  Pick one complete implementation of each feature and integrate in dependency
  order. See the status guide for the tested packaging procedure.

## Observed state

The user authorized feature branches and autonomous preparation. GitHub inspection
found newer team work than the local checkout:

| Ref | Observed commit | Meaning |
| --- | --- | --- |
| Local Ethan | d6d4764 | Original SQL search milestone; stale versus GitHub |
| GitHub Ethan | aa047b327e0a28ac4fec88f7a0741a9dc9979979 | Includes later team changes, frontend and restart support |
| GitHub Project-3 | b9341b9655070db22a31e7c946caabd026d900a9 | Six commits after d6d4764; same files as remote Ethan at inspection |

Do not base new work solely on the stale local checkout. Preserve the fetched
remote Ethan as the final Project 2 candidate baseline and inspect it before A/B
measurement. Keep d6d4764 as the earlier search milestone, not proof of complete
Project 2 coverage. The restart endpoint exists upstream, but its observed
implementation schedules immediate process exit; verify the contract's required
downtime rather than assuming that implementation passes test 4.

No feature branches have been created by the agent: local Git fetch cannot write
FETCH_HEAD, and the GitHub integration rejected branch creation with HTTP 403.
The setup script below is prepared for the user's PowerShell session. No team
application files have been changed in this preparation step.

Update after user setup: all four feature branches and p2/baseline now exist
locally and track origin; the active branch is p3/catalog-sharding at b9341b9.
Catalog checkpoint A has begun on that branch; see docs/CATALOG_CHECKPOINT.md
for the implemented access interfaces and verified migration tests. The physical
catalog lab is described in docs/CATALOG_NODES.md; its functional PostgreSQL
checks are distinct from the pending multi-container performance experiment.

## Create the branches once

From the repository root, preview without Git operations:

```powershell
pwsh -NoProfile -File scripts/prepare-project3-branches.ps1 -Plan -Push -Checkout p3/catalog-sharding
```

Then execute:

```powershell
pwsh -NoProfile -File scripts/prepare-project3-branches.ps1 -Push -Checkout p3/catalog-sharding
```

The script fetches origin, captures one integration commit for every newly created
feature branch, and preserves the final fetched Ethan at p2/baseline. Existing
local or remote branches are retained without resetting or overwriting them.
Push applies only to branches newly created by this invocation. If a prior attempt
created a local branch but its push failed, inspect and push it explicitly; the
script will not publish existing local work automatically. A requested checkout
is optional. No branch is merged or deleted. Untracked documents carry across a
switch unless Git detects a path conflict, in which case it safely stops.

Validation: PowerShell 7 plan mode executed successfully. A mocked Git run
verified the captured shared base, preservation of existing local and remote
branches, pushes only for newly created branches, an idempotent second run, and
stopping before fetch on tracked changes. These are setup checks, not proof of
real branch creation. Windows PowerShell 5.1 blocked unsigned script execution
under this environment's policy; no policy was changed. Use an allowed PowerShell
7 session, or enter the equivalent Git commands manually after inspecting refs.

## Feature boundaries

| Branch | Responsibility | Expected files | Acceptance |
| --- | --- | --- | --- |
| p3/catalog-sharding | Catalog/inventory boundary, two catalog nodes, loaders, search across nodes | app/catalog_access.py, search modules, db/catalog/, compose.catalog.yaml, focused tests | Identical eligible routes on single/split layouts; cross-node and overnight connections; no oversell regression |
| p3/booking-replication | Synchronous booking standby, promotion and reconnection | deploy/replication/, compose.replication.yaml, booking connection settings, recovery tests | Verified sync state before writes; primary stopped during traffic; independent ledger reconciles confirmed bookings |
| p3/experiments | Paired P2/P3 tests, fixed search workload, recovery measurements, result export | experiments/, scripts/run_experiments.py, measurement tests | Raw JSON includes commit/config/seed; matched workload and dataset; no concurrent resetting tests |
| p3/docs | Shared decisions, reproducible README, diagrams, paper/presentation materials | docs/, final README integration | All commands replayed from a clean setup; charts reflect actual results; attribution is correct |

These are work areas, not final ownership assignments to Carter or Tate. The
existing Gradio UI in app/gradio_ui.py is preserved; do not implement another UI
merely because the previous plan listed a possible frontend branch. Frontend
changes can receive a separate branch if a demonstrated need arises.

Feature owners include their own tests and startup notes. Experiments consume
those implementations; they are not a substitute for feature correctness checks.

## Shared interfaces (proposed defaults)

These interfaces make replacing one team's implementation practical. They are
proposals until implemented and verified; no new environment setting works yet.

1. Preserve every CONTRACT.md HTTP request, status and response shape. The UI and
   Flight Control continue to use the same endpoints and bearer key.
2. Keep DATABASE_URL as the booking write connection. Replication exposes a
   writable-primary connection through that existing setting; catalog work must
   not independently replace it with a catalog-node URL.
3. Proposed catalog modes: local (Project 2), single and split (Project 3), selected
   by CATALOG_MODE. Catalog connection settings use a separate CATALOG_ prefix.
4. Static route lookup accepts origin, destination and origin-local date and
   returns complete candidates: ordered flight IDs, airports/times required for
   hold validation, base fares and capacities. It does not reserve inventory or
   apply the twenty-result limit. Alternatives must preserve these semantics.
5. Authoritative seats_sold, holds, bookings and idempotency remain in one booking
   transaction domain, replicated together. Flight locks remain in consistent ID
   order. Split catalog nodes do not independently sell seats.
6. Agree on the local inventory/reference table and foreign-key migration before
   coding. Current flights holds static and mutable columns and is referenced by
   hold_legs. Neither branch should rename/drop it without the other's migration
   and rollback plan. Static lookup for direct holds must work without a prior
   search; the contract allows that.
7. Catalog node boundaries must permit connections across nodes. Partition by
   departure airport is a candidate, not an approved implementation. Choose
   application fan-out versus database federation after evaluating the plan.
8. Keep the base Compose startup functional. Feature overlays add services and
   settings without renaming another feature's services or sharing experiment
   volumes with the preserved baseline. Compose combinations must be tested.

## Experiment contract

Use seed 4340 for paired Flight Control tests 2-5, the same grader revision and
2027 catalog, and sequential runs. Save full JSON, not just terminal summaries.
Record application commit, grader revision, database version, run/configuration
label, machine/resources and timestamp. Tests reset airline state; never overlap.

For catalog scale comparison, generate 2027 and 2028 once and record row counts
and hashes. Use that identical expanded catalog and saved request list in both
single/split layouts. Include both years and cross-node connections in the
workload. Report resource allocation and keep booking/replication settings fixed
while comparing catalog topology. Include end-to-end latency, throughput,
correctness and coordinator/node query plans where applicable. Two nodes need
not be faster. Do not compare a cold one-node run with a warmed two-node run.

Recovery output must record failure injection time, first successful booking
after promotion/reconnection, promotion details, confirmed-booking loss and any
unknown outcomes separately. Check actual synchronous replication state before
injecting failure. Track acknowledged booking IDs outside the database primary.
Retry unknown bookings with their original idempotency keys. Fence the old primary
before enabling the promoted standby for writes. Test 4's application restart
does not replace this experiment. Do not claim RPO=0 without reconciliation.

## Integration and replacement

Work from each feature branch and merge reviewed changes into Project-3. Neither
Ethan nor main is the integration target. Do not merge directly between competing
implementations of one feature: compare them, select one complete implementation,
then merge its branch. Include its migrations, tests and Compose files together.

Recommended order:

1. Settle the inventory/schema and connection interfaces.
2. Establish P2 results and fixed workloads on p3/experiments.
3. Merge catalog/inventory migration and distributed search after isolated tests.
4. Merge replication after validating it against the agreed booking schema.
5. Run combined configuration and tests 2-5; run primary failure and reconciliation.
6. Merge final documentation and measured charts; rehearse UI/presentation.

Do not pre-merge placeholder migration or replication code. Teammates can implement
different internals behind the agreed interfaces. When replacing an already merged
implementation, use reviewed follow-up or revert commits, not reset/force-push.

## Concrete next implementation checkpoints

- Catalog A: read upstream app/search_routes.py and app/holds.py together; propose
  and test the inventory/reference migration before moving static data.
- Catalog B: build single-node catalog adapter preserving existing search results.
- Catalog C: add split layout and fixtures with one leg on each node; compare full
  route/availability/ranking outputs and inspect plans.
- Replication A: boot standby and expose verified sync status; then implement a
  bounded manual failover/reconnect procedure and isolated recovery test.
- Experiments A: collect tests 2-5 against pinned Project 2; record all failures,
  especially restart behavior, before changes obscure the baseline.
- Documentation A: obtain Canvas presentation/rubric details and the team's task
  split. Presentation is December 10; submission December 12, 11:59 p.m. Mountain.

The agent can proceed with implementation once the target feature checkout is
available. Current local Ethan is deliberately unchanged so it is not mistaken
for the newer integration branch.
