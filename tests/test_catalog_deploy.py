"""Real postgres_fdw checks using disposable databases, never the airline DB.

The test server must allow CREATE DATABASE/EXTENSION. FDW connects from inside
PostgreSQL: its port normally differs from the host's published Docker port.
"""

import importlib
import os
from datetime import date, datetime, timezone
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

from test_search import TestConnections, search_database  # noqa: F401
from app.catalog_deploy import deploy, shard_for


@pytest.fixture
def catalog_databases(search_database):
    names = ["catalog_test_" + uuid4().hex + suffix for suffix in ("_booking", "_one", "_two")]
    created = []
    with psycopg.connect(search_database, autocommit=True, connect_timeout=5) as admin:
        try:
            for name in names:
                admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
                created.append(name)
            urls = [make_conninfo(search_database, dbname=name) for name in names]
            remote = [make_conninfo(url, host=os.getenv("SEARCH_TEST_FDW_HOST", "127.0.0.1"),
                                   port=os.getenv("SEARCH_TEST_FDW_PORT", "5432")) for url in urls[1:]]
            yield urls[0], urls[1:], remote
        finally:
            for name in reversed(created):
                admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


def sample_flights():
    from flightcontrol.catalog import Flight
    def flight(fid, origin, destination, departure, arrival):
        dep, arr = (datetime.fromisoformat(s).replace(tzinfo=timezone.utc) for s in (departure, arrival))
        return Flight(fid, fid, origin, destination, dep, arr, dep.date(), 10, 10000, 100)
    return [flight("B", "BOI", "DEN", "2027-03-15T15:00", "2027-03-15T17:00"),
            flight("C", "DEN", "JFK", "2027-03-15T18:00", "2027-03-15T21:00"),
            flight("R", "JFK", "BOI", "2027-03-16T12:00", "2027-03-16T18:00"),
            flight("Y", "BOI", "DEN", "2028-03-15T15:00", "2028-03-15T17:00")]


def test_cross_node_booking_and_layout_change(catalog_databases, monkeypatch):
    booking, nodes, remote = catalog_databases
    flights = sample_flights()
    manifest = dict(fingerprint="controlled-two-year-fixture", rows=len(flights), years=[2027, 2028])
    assert shard_for("BOI") != shard_for("DEN")
    result = deploy(booking, nodes, flights, manifest, "split", fdw_urls=remote)
    assert all(result["node_rows"])
    contents = []
    for url in nodes:
        with psycopg.connect(url) as conn:
            contents.append({row[0] for row in conn.execute("SELECT flight_id FROM catalog_schedule")})
    assert not contents[0] & contents[1]
    assert contents[0] | contents[1] == {f.flight_id for f in flights}

    def client_for(conn):
        from fastapi.testclient import TestClient
        pool = TestConnections(conn)
        monkeypatch.setenv("DATABASE_URL", booking)
        monkeypatch.setenv("API_KEY", "catalog-test")
        main = importlib.import_module("app.main")
        for module in ("db", "main", "search", "holds", "bookings", "admin"):
            monkeypatch.setattr(importlib.import_module(f"app.{module}"), "pool", pool)
        monkeypatch.setattr(main, "EXPECTED_AUTH", b"Bearer catalog-test")
        return TestClient(main.app, headers={"Authorization": "Bearer catalog-test"})

    params = dict(origin="BOI", destination="JFK", date="2027-03-15", passengers=2)
    with psycopg.connect(booking, row_factory=dict_row) as conn:
        assert conn.execute("SELECT to_regclass('public.flights') AS name").fetchone()["name"] is None
        conn.commit()
        with pytest.raises(psycopg.Error) as rejected:
            with conn.transaction():
                conn.execute("UPDATE catalog_remote.node_1 SET capacity = 999")
        assert rejected.value.sqlstate == "55000"  # FDW relation disallows writes
        client = client_for(conn)
        try:
            found = client.get("/search", params=params)
            assert found.status_code == 200, found.text
            assert found.json()["itineraries"][0]["itinerary_id"] == "B+C"
            held = client.post("/holds", json=dict(itinerary_id="B+C", passengers=2))
            assert held.status_code == 201, held.text
            payload = dict(hold_id=held.json()["hold_id"], passengers=[{"name": "Ada"}, {"name": "Lee"}],
                           payment_token="tok_ok_test", idempotency_key="cross-node-booking")
            booked = client.post("/bookings", json=payload)
            assert booked.status_code == 201, booked.text
            assert client.post("/bookings", json=payload).json() == booked.json()
            before = client.get("/search", params=params).json()
            assert before["itineraries"][0]["seats_available"] == 8
        finally:
            client.close()
    # Repointing the catalog must preserve booking and idempotency records.
    result = deploy(booking, nodes, flights, manifest, "single", fdw_urls=remote)
    assert result["node_rows"] == [len(flights), 0]
    with psycopg.connect(booking, row_factory=dict_row) as conn:
        client = client_for(conn)
        try:
            assert client.get("/search", params=params).json() == before
            assert client.post("/bookings", json=payload).json() == booked.json()
            assert client.delete("/bookings/" + booked.json()["booking_id"]).status_code == 200
            assert client.get("/search", params=params).json()["itineraries"][0]["seats_available"] == 10
            assert client.get("/admin/stats").json()["seats_sold"] == 0
            # The extra year is queryable but cannot leak into 2027 searches.
            other = client.get("/search", params=dict(params, destination="DEN", date="2028-03-15"))
            assert other.json()["itineraries"][0]["itinerary_id"] == "Y"
            assert client.post("/admin/reset").status_code == 200
        finally:
            client.close()


def test_refuses_existing_airline_database(catalog_databases):
    # Guard executes before any catalog-node connection or mutation.
    booking, nodes, remote = catalog_databases
    with psycopg.connect(booking) as conn:
        conn.execute("CREATE TABLE existing_bookings (id INTEGER)")
        conn.execute("INSERT INTO existing_bookings VALUES (42)")
    with pytest.raises(ValueError, match="not an empty catalog lab"):
        deploy(booking, nodes, [], dict(fingerprint="unused"), "single", fdw_urls=remote)
    with psycopg.connect(booking) as conn:
        assert conn.execute("SELECT id FROM existing_bookings").fetchall() == [(42,)]


def test_rejects_aliases_of_the_same_database(catalog_databases):
    booking, nodes, remote = catalog_databases
    alias = make_conninfo(nodes[0], application_name="different-url-same-database")
    with pytest.raises(ValueError, match="three distinct databases"):
        deploy(booking, [nodes[0], alias], sample_flights(), dict(fingerprint="unused"),
               "split", fdw_urls=remote)
    with psycopg.connect(booking) as conn:
        assert conn.execute("SELECT to_regclass('flight_inventory')").fetchone()[0] is None


def test_expanded_catalog_matches_oracle_in_both_layouts(catalog_databases):
    from fractions import Fraction
    from flightcontrol.catalog import Catalog
    from flightcontrol.oracle import itineraries
    from app.catalog_deploy import generate_dataset
    from app.search_routes import selected_routes, SELECTED_ROUTES_SQL
    import json
    from pathlib import Path

    booking, nodes, remote = catalog_databases
    flights, manifest = generate_dataset([2027, 2028])
    cat = Catalog(2027, flights)
    cases = [(origin, destination, day) for day in
             [date(2027, 1, 1), date(2027, 3, 14), date(2027, 11, 7), date(2027, 12, 31),
              date(2028, 1, 1), date(2028, 3, 12), date(2028, 11, 5), date(2028, 12, 31)]
             for origin, destination in [("BOI", "JFK"), ("DEN", "ORD"), ("LAX", "SFO"), ("SEA", "ATL")]]
    expected = []
    for origin, destination, day in cases:
        candidates = [dict(itinerary_id=i.itinerary_id, flight_ids=[f.flight_id for f in i.legs],
                           departure=i.departure, arrival=i.arrival, stops=i.stops,
                           price_cents=i.base_fare_cents, seats_available=min(f.capacity for f in i.legs))
                      for i in itineraries(cat, origin, destination, day)]
        def score(row):
            seconds = int((row["arrival"] - row["departure"]).total_seconds())
            return row["price_cents"] + Fraction(3300 * seconds, 3600) + 8700 * row["stops"]
        chosen = sorted(candidates, key=lambda r: (r["stops"], score(r), r["itinerary_id"]))[:20]
        expected.append(sorted(chosen, key=lambda r: (score(r), r["itinerary_id"])))

    for layout in ("single", "split"):
        result = deploy(booking, nodes, flights, manifest, layout, fdw_urls=remote)
        with psycopg.connect(booking, row_factory=dict_row, options="-c statement_timeout=15000") as conn:
            for (origin, destination, day), wanted in zip(cases, expected):
                assert selected_routes(conn, origin, destination, day, 2) == wanted, (layout, origin, destination, day)
            plan = conn.execute("EXPLAIN (ANALYZE, BUFFERS, VERBOSE, FORMAT JSON) " + SELECTED_ROUTES_SQL,
                                dict(origin="BOI", destination="JFK", day=date(2027, 3, 15),
                                     passengers=2, hour_value=3300, connection_cost=8700, max_results=20)
                                ).fetchone()["QUERY PLAN"][0]
            assert "Foreign Scan" in json.dumps(plan)
            def scans(node):
                if node["Node Type"] == "Foreign Scan":
                    yield node["Remote SQL"]
                for child in node.get("Plans", []):
                    yield from scans(child)
            connection_queries = [query for query in scans(plan["Plan"]) if "destination = 'JFK'" in query]
            assert len(connection_queries) == (1 if layout == "single" else 2)
            assert all("scheduled_departure >=" in query and "scheduled_departure <=" in query
                       for query in connection_queries)
            # Optional diagnostic artifacts describe one PostgreSQL instance,
            # not a measured two-container performance comparison.
            output = os.getenv("CATALOG_TEST_EVIDENCE_DIR")
            if output:
                target = Path(output)
                target.mkdir(parents=True, exist_ok=True)
                (target / f"{layout}-plan.json").write_text(json.dumps(plan, indent=2) + "\n")
                (target / f"{layout}-manifest.json").write_text(json.dumps(result, indent=2) + "\n")
            print(f"\n{layout}: {manifest['rows']} flights, node rows {result['node_rows']}, "
                  f"32 oracle comparisons, diagnostic execution {plan['Execution Time']:.2f} ms")
