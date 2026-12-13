# Synchronous booking replication and recovery

## Start

```powershell
docker compose -f compose.replication.yaml up -d --build
curl.exe -H 'Authorization: Bearer dev-key' http://localhost:18081/health
```

This is a separate `flight-replication-lab` Compose project. API port 18081;
primary 55443, standby 55444, catalog nodes 55445/55446, all published on loopback.
Every database has a separate named volume. Startup generates the original
2027-only catalog and splits it across the two catalog nodes.

The first startup creates a replication role, takes a physical `pg_basebackup`
into an empty standby volume, and starts streaming replication. The readiness
job checks cluster identity, primary/standby roles and durability settings before
enabling `FIRST 1 (booking_standby)`. The catalog loader and API start only after
the standby is verified in synchronous state. Synchronous replication is not
enabled during initial primary initialization, which avoids waiting for a
standby that cannot yet connect. No existing P2 database is migrated or reset.

## What is protected

The primary uses `synchronous_commit=remote_apply`, `fsync=on` and
`full_page_writes=on`. Inventory, holds, bookings, passengers and idempotent
responses replicate together through WAL. A successful transaction waits until
the named synchronous standby has applied its WAL before returning to the API.
The static catalog is on independent nodes; catalog contents are not sold-seat
state and do not require a distributed booking transaction.

The API uses one libpq connection string with `host=primary,standby` and
`target_session_attrs=read-write`. It checks pooled connections before reuse and
uses bounded connection attempts. A failure can still leave a client uncertain
whether an in-flight booking committed. The client must retry that request with
its original idempotency key; an HTTP timeout is not proof of rollback.

Stopping only the standby is not a failover test: new synchronous commits will
wait for it. Never disable synchronous replication silently to make such a test
appear available.

## Reproduce primary failure under booking traffic

After the graded load tests finish, run:

```powershell
pwsh -NoProfile -File scripts/run-recovery-trials.ps1
```

The default is three independent trials. Each uses a fresh `flight-recovery-*`
project and ports 18581/55543–55546, so the ordinary airline and paired-test lab
remain intact. It requires empty reservation state and never invokes reset.
There are four booking workers targeting five bookings/s, with fifteen seconds
of traffic before failure and twenty seconds after promotion. At least ten
acknowledged bookings and a currently synchronous standby are required before
failure injection.

The driver records each booking intent and every received confirmation in a
host-side JSONL ledger, flushing and fsyncing the file before proceeding. It then:

1. Inspects the primary's Compose identity and confirms no automatic restart.
2. Records failure-command start and sends Docker SIGKILL to that primary only.
3. Inspects the stopped container to verify fencing before promotion.
4. Promotes the recovering standby with `pg_promote` and allows degraded writes.
5. Continues through the same API, without changing the application connection.
6. Checks every acknowledged booking's full response after recovery and retries
   uncertain requests using their saved original payloads and keys.

Recovery time is failure-command start to the first acknowledgement for a new
booking intent created after promotion completed. This includes fencing,
promotion, connection recovery and the traffic generator's scheduling interval.
It excludes in-flight responses from before failure and cached retries of old
bookings. Other timestamps are retained for interpretation.

Each trial saves `recovery.json`, the durable acknowledgement ledger and hash,
replication state before traffic/failure, errors, lost/changed confirmations and
uncertain outcomes separately. It passes only if a fresh post-promotion booking
succeeds, all confirmations survive unchanged and no uncertain outcome remains
unresolved. Claim zero lost confirmations only from the actual reconciliation.

## After a trial

The script stops the trial containers and removes their network, retaining their
database volumes and external evidence. It never restarts the fenced primary.
The promoted standby cannot simply be restarted using its old standby entrypoint;
that entrypoint refuses a volume without `standby.signal`. For another trial use
a new project and new volumes, as the script does. Rejoining the old primary
would require a controlled rewind/rebuild, outside this experiment.

After promotion there is temporarily one writable booking node. Zero loss during
the injected failure does not imply continued synchronous protection against
another failure before a replacement standby is established. All nodes share one
laptop, so this experiment does not test loss of the host or independent disks.

The application restart test is different: its process exits abruptly, records a
thirty-second restart deadline outside process memory, then its Docker restart
policy restarts it. No database promotion occurs in Flight Control test 4.
