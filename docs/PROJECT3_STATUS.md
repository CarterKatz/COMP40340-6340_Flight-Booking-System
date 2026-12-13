# Current Project 3 status

This file supersedes the historical handoff's branch and implementation notes.
This publication checkpoint was prepared from `p3/catalog-sharding`, based on
`b9341b9`. Features are organized into separate catalog, replication, experiment
and documentation commits. The preserved P2 baseline is `aa047b3`.

| Area | Verified state |
| --- | --- |
| Catalog split | One/two-node layouts; 2027/2028 catalog; 350,784 rows; matching oracle and HTTP results |
| Scale comparison | Four phases, 1,152 measured requests, identical results; archived raw data and plans; PNG/SVG chart |
| Booking replication | Live physical standby streaming in synchronous state; `remote_apply`, fsync and full-page writes verified |
| Host-side P3 tests | Seed 4340: rush 0.50, last-seat 1.00, restart 1.00, audit 1.00; audit 1,862/1,862 correct |
| Restart | Abrupt process exit, persisted deadline, observed return after 31 seconds with bookings retained |
| Paired Linux-client tests | Complete: both projects scored 0.50, 1.00, 1.00, 1.00 on tests 2–5; every gate passed |
| Database failover | Isolated three-trial driver and external fsynced ledger prepared; actual primary-stop trials pending |
| UI | Browser-verified search, hold/book and cancel; screenshots saved; own test records cleaned up |
| Documentation | Project 3 README, experiment guides, transaction sequence and demo notes prepared |
| Paper | No paper writing requested by the COMP40340 user; no PDF prepared |

Python verification: full suite passed 106 tests before the last two added
checks; the expanded 28-test unit/Git-packaging subset then passed. The packaging
test created four real commits in a disposable repository, verified separate
branch contents and preserved working files and unrelated IDE data. It did not
modify the team's Git metadata.

## Finish and preserve evidence

1. The paired run is complete and archived under
   `experiments/results/paired-20261207-162647`, including all eight raw JSON
   files and metadata. P2 audit: 1,792/1,792; P3 audit: 1,774/1,774 correct.
2. With other load tests finished, run `scripts/run-recovery-trials.ps1`.
   Verify each trial's recovery time, acknowledged count, loss and unknown outcomes.
3. Generate A/B and recovery charts from those actual results. Archive the raw
   evidence and record what succeeded and failed; no recovery values are assumed.
4. Freeze final files, prepare the feature snapshots and preview the commit plan.
   Commit only after experiments finish so source metadata stays stable.

The agent can read the live APIs and databases but cannot access the Docker
engine pipe or write this repository's Git metadata. Docker orchestration and
final Git operations therefore use scripts in the user's terminal.

## Separate feature commits

The packaging workflow prepares one commit per feature, with dependencies:

`catalog → booking replication → experiments → documentation`

Each feature branch points to its corresponding commit. Project-3 points to the
final integrated commit. Individual feature diffs can be reviewed or cherry-picked
when replacing a teammate's implementation behind the same interfaces.

After final measurements and documentation are frozen:

```powershell
uv run python -m experiments.package_features
pwsh -NoProfile -File scripts/commit-project3-features.ps1 -Plan
pwsh -NoProfile -File scripts/commit-project3-features.ps1
```

The first command creates hashed snapshots without touching refs or the index.
The plan verifies source/snapshot hashes, branch bases and an empty staging area.
Execution builds the four commits in a detached worktree, then advances the local
refs atomically and updates only HEAD and the index to Project-3. Working files,
volumes, ignored datasets and unrelated IDE files remain in place. No branch is
force-pushed or sent to GitHub. A branch that has advanced since the reviewed
base causes a refusal rather than replacement of another contributor's commits.

The workflow is one-time for this original uncommitted checkout. Do not rerun it
after creating feature commits; use ordinary reviewed follow-up commits instead.
The final commit IDs are saved in the snapshot directory's `commits.json`.

If the commits were published from an isolated checkout because the agent cannot
write the original checkout's Git metadata, synchronize the original checkout in
your terminal with `pwsh -NoProfile -File scripts/sync-published-project3.ps1`.
It fetches and verifies the exact published heads, advances only unchanged local
feature refs, and selects Project-3 by updating HEAD and the index. It does not
rewrite working files or delete ignored data. Do not recreate the same published
commits with the packaging script.
