"""Build an isolated single/split catalog lab; never migrate the P2 volume.

Run with python -m app.catalog_deploy. The HTTP app uses the same SQL interfaces
in either layout. Foreign tables are read-only; all seat changes remain local.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict

FIELDS = ("flight_id", "flight_number", "origin", "destination",
          "scheduled_departure", "scheduled_arrival", "origin_local_date",
          "capacity", "base_fare_cents", "distance_mi")
STATIC_DEFINITION = """
    flight_id TEXT NOT NULL, flight_number TEXT NOT NULL,
    origin CHAR(3) NOT NULL, destination CHAR(3) NOT NULL,
    scheduled_departure TIMESTAMPTZ NOT NULL,
    scheduled_arrival TIMESTAMPTZ NOT NULL, origin_local_date DATE NOT NULL,
    capacity INTEGER NOT NULL, base_fare_cents INTEGER NOT NULL,
    distance_mi INTEGER NOT NULL
"""


def shard_for(origin: str) -> int:
    """Stable origin partition, independent of Python's randomized hash()."""
    if len(origin) != 3 or not origin.isascii() or not origin.isalpha() or origin != origin.upper():
        raise ValueError("origin must be a three-letter uppercase airport code")
    return sum(origin.encode("ascii")) % 2


def flight_row(flight):
    return (flight.flight_id, flight.flight_number, flight.origin, flight.destination,
            flight.departure, flight.arrival, flight.origin_local_date, flight.capacity,
            flight.base_fare_cents, flight.distance_mi)


def generate_dataset(years, output=None):
    from flightcontrol.catalog import generate

    years = tuple(sorted(set(years)))
    if not years:
        raise ValueError("at least one year is required")
    flights, files = [], []
    for year in years:
        cat = generate(year)
        payload = cat.to_csv().encode()
        name = f"flights-{year}.csv"
        files.append(dict(name=name, year=year, rows=len(cat.flights),
                          sha256=hashlib.sha256(payload).hexdigest()))
        if output:
            Path(output).mkdir(parents=True, exist_ok=True)
            (Path(output) / name).write_bytes(payload)
        flights.extend(cat.flights)
    fingerprint = hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
    return flights, dict(years=list(years), files=files, rows=len(flights), fingerprint=fingerprint)


def _initialize_booking(conn):
    marker = conn.execute("SELECT to_regclass('public.catalog_deployment')").fetchone()[0]
    if marker:
        return
    existing = conn.execute("""
        SELECT tablename FROM pg_tables WHERE schemaname = 'public'
    """).fetchall()
    if existing:
        raise ValueError("booking database is not an empty catalog lab; refusing to alter existing tables")
    # Reuse the reservation DDL while changing only its flight reference target.
    original = (Path(__file__).resolve().parents[1] / "db/01_schema.sql").read_text()
    reservation_ddl = original[original.index("CREATE TABLE holds"):original.index("CREATE INDEX flights_by_origin_date")]
    reservation_ddl = reservation_ddl.replace("REFERENCES flights (flight_id)",
                                              "REFERENCES flight_inventory (flight_id)")
    conn.execute("""
        CREATE TABLE flight_inventory (
            flight_id TEXT PRIMARY KEY, capacity INTEGER NOT NULL CHECK (capacity > 0),
            seats_sold INTEGER NOT NULL DEFAULT 0 CHECK (seats_sold BETWEEN 0 AND capacity)
        );
    """ + reservation_ddl + """
        CREATE TABLE catalog_deployment (
            singleton BOOLEAN PRIMARY KEY DEFAULT true CHECK (singleton),
            fingerprint TEXT NOT NULL, manifest JSONB NOT NULL
        );
    """)


def _load_node(url, flights, fingerprint):
    with psycopg.connect(url, connect_timeout=5) as conn:
        exists, managed = conn.execute("""
            SELECT to_regclass('public.catalog_schedule'), to_regclass('public.catalog_node_metadata')
        """).fetchone()
        if exists and not managed:
            raise ValueError("unmanaged catalog table; refusing to replace it")
        if not managed:
            conn.execute("CREATE TABLE catalog_schedule (" + STATIC_DEFINITION + ", PRIMARY KEY (flight_id))")
            conn.execute("CREATE INDEX catalog_origin_date ON catalog_schedule (origin, origin_local_date)")
            conn.execute("CREATE INDEX catalog_origin_departure ON catalog_schedule (origin, scheduled_departure)")
            conn.execute("CREATE TABLE catalog_node_metadata (fingerprint TEXT NOT NULL)")
        previous = conn.execute("SELECT fingerprint FROM catalog_node_metadata").fetchone()
        if previous and previous[0] != fingerprint:
            raise ValueError("catalog dataset changed; use a separate lab database for the new dataset")
        conn.execute("TRUNCATE catalog_schedule")
        with conn.cursor().copy("COPY catalog_schedule (" + ", ".join(FIELDS) + ") FROM STDIN") as copy:
            for flight in flights:
                copy.write_row(flight_row(flight))
        conn.execute("TRUNCATE catalog_node_metadata")
        conn.execute("INSERT INTO catalog_node_metadata VALUES (%s)", (fingerprint,))
        conn.execute("ANALYZE catalog_schedule")


def _foreign_tables(conn, urls):
    conn.execute("CREATE EXTENSION IF NOT EXISTS postgres_fdw WITH SCHEMA public")
    conn.execute("CREATE SCHEMA IF NOT EXISTS catalog_remote")
    for i in (1, 2):
        conn.execute(sql.SQL("DROP SERVER IF EXISTS {} CASCADE").format(sql.Identifier(f"p3_catalog_{i}")))
    tables = []
    for i, url in enumerate(urls, 1):
        settings = conninfo_to_dict(url)
        for required in ("host", "dbname", "user", "password"):
            if not settings.get(required):
                raise ValueError(f"catalog FDW connection must specify {required}")
        server, table = f"p3_catalog_{i}", f"node_{i}"
        conn.execute(sql.SQL("""
            CREATE SERVER {} FOREIGN DATA WRAPPER postgres_fdw
            OPTIONS (host {}, port {}, dbname {}, connect_timeout '3',
                     updatable 'false', fetch_size '1000')
        """).format(sql.Identifier(server), sql.Literal(settings["host"]),
                    sql.Literal(settings.get("port", "5432")), sql.Literal(settings["dbname"])))
        conn.execute(sql.SQL("""
            CREATE USER MAPPING FOR CURRENT_USER SERVER {} OPTIONS (user {}, password {})
        """).format(sql.Identifier(server), sql.Literal(settings["user"]), sql.Literal(settings["password"])))
        conn.execute(sql.SQL("CREATE FOREIGN TABLE catalog_remote.{} (")
                     .format(sql.Identifier(table)) + sql.SQL(STATIC_DEFINITION) +
                     sql.SQL(") SERVER {} OPTIONS (schema_name 'public', table_name 'catalog_schedule')")
                     .format(sql.Identifier(server)))
        tables.append(sql.SQL("SELECT * FROM catalog_remote.{}").format(sql.Identifier(table)))
    conn.execute(sql.SQL("CREATE VIEW catalog_flights AS ") + sql.SQL(" UNION ALL ").join(tables))
    for i in range(1, len(urls) + 1):
        conn.execute(sql.SQL("ANALYZE catalog_remote.{}").format(sql.Identifier(f"node_{i}")))


def deploy(booking_url, node_urls, flights, manifest, layout, *, fdw_urls=None):
    """Offline setup for managed lab DBs. Reconfiguration preserves bookings.

    fdw_urls are addresses reachable from PostgreSQL itself, which can differ
    from host-side loader addresses. Dataset changes require a separate lab.
    """
    if layout not in ("single", "split") or len(node_urls) != 2:
        raise ValueError("choose single or split with exactly two catalog node URLs")
    if len({booking_url, *node_urls}) != 3:
        raise ValueError("booking and catalog databases must have distinct connection URLs")
    if len({f.flight_id for f in flights}) != len(flights):
        raise ValueError("duplicate flight IDs in dataset")
    if fdw_urls is not None and len(fdw_urls) != 2:
        raise ValueError("exactly two PostgreSQL-side catalog URLs are required")
    # Different URL spellings can still identify the same database. Detect this
    # before any loader truncation; setup requires the lab's PostgreSQL admin.
    identities = []
    for url in (booking_url, *node_urls):
        with psycopg.connect(url, connect_timeout=5) as check:
            identities.append(check.execute(
                "SELECT current_database(), (pg_control_system()).system_identifier"
            ).fetchone())
    if len(set(identities)) != 3:
        raise ValueError("booking and catalog URLs must identify three distinct databases")
    # Keep the coordinator transaction open so failure rolls back its metadata.
    # Node loads are independent commits; stop the app before changing topology.
    with psycopg.connect(booking_url, connect_timeout=5) as conn:
        _initialize_booking(conn)
        previous = conn.execute("SELECT fingerprint FROM catalog_deployment").fetchone()
        if previous and previous[0] != manifest["fingerprint"]:
            raise ValueError("booking catalog dataset changed; use a new isolated lab")
        groups = [[], []]
        for flight in flights:
            groups[shard_for(flight.origin) if layout == "split" else 0].append(flight)
        for url, rows in zip(node_urls, groups):
            _load_node(url, rows, manifest["fingerprint"])
        conn.execute("CREATE TEMP TABLE inventory_load (flight_id TEXT PRIMARY KEY, capacity INTEGER) ON COMMIT DROP")
        with conn.cursor().copy("COPY inventory_load FROM STDIN") as copy:
            for f in flights:
                copy.write_row((f.flight_id, f.capacity))
        changed = conn.execute("""
            SELECT i.flight_id FROM flight_inventory i JOIN inventory_load n USING (flight_id)
            WHERE i.capacity <> n.capacity LIMIT 1
        """).fetchone()
        if changed:
            raise ValueError("inventory capacity changed; refusing to overwrite reservation state")
        conn.execute("INSERT INTO flight_inventory (flight_id, capacity) SELECT * FROM inventory_load ON CONFLICT DO NOTHING")
        conn.execute("ANALYZE flight_inventory")
        remote = fdw_urls or node_urls
        _foreign_tables(conn, remote[:1] if layout == "single" else remote)
        result = dict(manifest, layout=layout, node_rows=[len(rows) for rows in groups],
                      origins=[[code for code in sorted({f.origin for f in rows})] for rows in groups])
        from psycopg.types.json import Jsonb
        conn.execute("""
            INSERT INTO catalog_deployment (fingerprint, manifest) VALUES (%s, %s)
            ON CONFLICT (singleton) DO UPDATE SET manifest = EXCLUDED.manifest
        """, (manifest["fingerprint"], Jsonb(result)))
        count = conn.execute("SELECT COUNT(*) FROM catalog_flights").fetchone()[0]
        if count != len(flights):
            raise ValueError("foreign catalog row count does not match the generated dataset")
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layout", choices=("single", "split"), default=os.getenv("CATALOG_LAYOUT", "split"))
    parser.add_argument("--years", default=os.getenv("CATALOG_YEARS", "2027,2028"))
    parser.add_argument("--output", default=os.getenv("CATALOG_OUTPUT", "data/project3/catalog"))
    args = parser.parse_args()
    flights, manifest = generate_dataset([int(y) for y in args.years.split(",")], args.output)
    nodes = [os.environ[f"CATALOG_NODE{i}_URL"] for i in (1, 2)]
    remote = [os.getenv(f"CATALOG_FDW_NODE{i}_URL", nodes[i - 1]) for i in (1, 2)]
    result = deploy(os.environ["BOOKING_DATABASE_URL"], nodes, flights, manifest, args.layout, fdw_urls=remote)
    (Path(args.output) / f"manifest-{args.layout}.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
