"""Enable synchronous replication only after the isolated standby is streaming."""

import json
import os
import time

import psycopg
from psycopg.rows import dict_row


def status(primary_url, standby_url):
    with psycopg.connect(primary_url, autocommit=True, connect_timeout=3, row_factory=dict_row,
                         options="-c statement_timeout=5000") as primary:
        settings = primary.execute("""
            SELECT pg_is_in_recovery() AS recovery,
                   current_setting('cluster_name') AS cluster,
                   current_setting('synchronous_commit') AS synchronous_commit,
                   current_setting('synchronous_standby_names') AS synchronous_standby_names,
                   current_setting('fsync') AS fsync,
                   current_setting('full_page_writes') AS full_page_writes,
                   (pg_control_system()).system_identifier::text AS system_identifier
        """).fetchone()
        replicas = primary.execute("""
            SELECT application_name,state,sync_state,flush_lsn::text,replay_lsn::text
            FROM pg_stat_replication WHERE application_name='booking_standby'
        """).fetchall()
    with psycopg.connect(standby_url, connect_timeout=3, row_factory=dict_row) as standby:
        replica = standby.execute("""
            SELECT pg_is_in_recovery() AS recovery,
                   current_setting('cluster_name') AS cluster,
                   (pg_control_system()).system_identifier::text AS system_identifier
        """).fetchone()
    return dict(primary=settings, standby=replica, replicas=replicas)


def verify(value, *, require_sync=True):
    primary, standby = value["primary"], value["standby"]
    if primary["recovery"] or not standby["recovery"]:
        raise ValueError("expected a writable primary and a recovering standby")
    if primary["cluster"] != "project3_booking_primary" or standby["cluster"] != "project3_booking_standby":
        raise ValueError("refusing to configure a database outside the isolated replication lab")
    if primary["system_identifier"] != standby["system_identifier"]:
        raise ValueError("standby is not a physical copy of this primary")
    if primary["synchronous_commit"] != "remote_apply" or primary["fsync"] != "on" or primary["full_page_writes"] != "on":
        raise ValueError("required durability settings are not active")
    rows = value["replicas"]
    if len(rows) != 1 or rows[0]["state"] != "streaming":
        raise ValueError("exactly one named streaming standby is required")
    if require_sync and (rows[0]["sync_state"] != "sync" or
                         primary["synchronous_standby_names"] != "FIRST 1 (booking_standby)"):
        raise ValueError("standby has not joined synchronous commit")


def enable(primary_url, standby_url, timeout=90):
    deadline = time.monotonic() + timeout
    last = None
    while time.monotonic() < deadline:
        try:
            value = status(primary_url, standby_url)
            verify(value, require_sync=False)
            with psycopg.connect(primary_url, autocommit=True, connect_timeout=3) as conn:
                conn.execute("ALTER SYSTEM SET synchronous_standby_names = 'FIRST 1 (booking_standby)'")
                conn.execute("SELECT pg_reload_conf()")
            break
        except (psycopg.Error, ValueError) as exc:
            last = exc
            time.sleep(1)
    else:
        raise TimeoutError(f"standby did not stream before deadline: {last}")
    while time.monotonic() < deadline:
        value = status(primary_url, standby_url)
        try:
            verify(value)
            return value
        except ValueError:
            time.sleep(.5)
    raise TimeoutError("standby did not become synchronous")


if __name__ == "__main__":
    print(json.dumps(enable(os.environ["PRIMARY_DATABASE_URL"], os.environ["STANDBY_DATABASE_URL"]), indent=2))
