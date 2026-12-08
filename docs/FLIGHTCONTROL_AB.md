# Repeat the Project 2 / Project 3 checks

Run from the repository root with Docker Desktop. Do not run other tests, change
application files or reset either airline during this procedure.

```powershell
pwsh -NoProfile -File scripts/run-paired-tests.ps1
```

The script exports the preserved Project 2 commit to an ignored build context,
starts the baseline and Project 3 laboratories on separate networks/volumes, and
runs **tests 2, 3, 4, 5 in that order**, first on Project 2, then Project 3. Both
use seed 4340 and the same unmodified Flight Control source. Each test resets
only its target experiment airline. Expect roughly twenty to thirty minutes.

The baseline is commit `aa047b327e0a28ac4fec88f7a0741a9dc9979979`, originally
preserved as `p2/baseline`. It is exported without modifying the current branch,
and all exported files are hashed. Its original application, database schema,
catalog and restart behavior are retained. The baseline API is on port 18082.
Project 3 uses the synchronous replication lab on 18081 with the split 2027
catalog; synchronous state is checked before and after each test.

The graded client runs in a Linux container on each target Compose network,
contacting `http://app:8080`. This keeps the same client/runtime and avoids the
Windows published-port path in the final pair. It does not change Flight
Control's checks, timeouts, workload or score. Record the client location rather
than comparing these runs silently with earlier Windows-host results.

An earlier Windows-host Project 3 run is retained separately. It exhibited
timeouts in higher rush stages despite low reported server execution times.
Whether the container path improves that result is an experiment, not an
assumed outcome. Preserve all completed results, including failures.

The timestamped output directory contains:

- `p2/run.json` and `p3/run.json`: seed, source/commit, client platform and versions,
  PostgreSQL version, grader fingerprint and catalog metadata.
- Per-test raw JSON, unmodified from Flight Control, plus stderr files.
- Per-test metadata, exit status and elapsed time; Project 3 additionally records
  verified synchronous replication state before and after every test.

The API/primary and catalog containers each have one CPU and 512 MiB. Project 3
has additional catalog nodes and a standby; this is a deployment comparison with
different total resources. Do not attribute differences to one database feature
alone. The local chart renderer checks matching seed, grader and client metadata.

The script preserves score-zero results and continues when the grader returns
valid JSON. A client/setup crash that produces no result stops the runner and
leaves its stderr and raw output for diagnosis. These must be distinguished from
a measured grading failure.

To run only one configuration from a host terminal instead:

```powershell
uv run python -m experiments.flightcontrol_ab --label p3 --url http://127.0.0.1:18081 --database-url postgresql://airline:airline@127.0.0.1:55443/airline --output data/project3/another-p3-run
```

Use a fresh output directory. The wrapper bypasses environment HTTP proxies only
for the explicitly allowed local airline path. It does not modify grader code.
