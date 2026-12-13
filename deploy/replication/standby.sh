#!/bin/bash
set -euo pipefail
if [ "$(id -u)" = 0 ]; then
    mkdir -p "$PGDATA"
    chown postgres:postgres "$PGDATA"
    chmod 700 "$PGDATA"
    exec gosu postgres "$0" "$@"
fi
if [ ! -s "$PGDATA/PG_VERSION" ]; then
    if [ -n "$(find "$PGDATA" -mindepth 1 -maxdepth 1 -print -quit)" ]; then
        echo 'Refusing to overwrite a nonempty standby directory after incomplete initialization.' >&2
        exit 1
    fi
    export PGPASSWORD="$REPLICATION_PASSWORD"
    pg_basebackup --dbname="host=primary port=5432 user=booking_replicator application_name=booking_standby connect_timeout=5" \
        --pgdata="$PGDATA" --write-recovery-conf --wal-method=stream --checkpoint=fast --no-password
fi
# A promoted standby is intentionally not silently converted back into a replica.
if [ ! -f "$PGDATA/standby.signal" ]; then
    echo 'This volume has been promoted. Keep the old primary fenced and use a new lab for a new trial.' >&2
    exit 1
fi
exec postgres -c listen_addresses='*' -c hot_standby=on -c jit=off \
    -c cluster_name=project3_booking_standby
