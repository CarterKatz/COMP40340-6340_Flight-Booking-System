#!/bin/bash
set -euo pipefail
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set ON_ERROR_STOP=1 \
    --set replica_password="$REPLICATION_PASSWORD" <<'SQL'
CREATE ROLE booking_replicator WITH REPLICATION LOGIN PASSWORD :'replica_password';
SQL
printf '\nhost replication booking_replicator 0.0.0.0/0 scram-sha-256\n' >> "$PGDATA/pg_hba.conf"
