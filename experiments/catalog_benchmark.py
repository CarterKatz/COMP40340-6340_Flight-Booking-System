"""Fixed, read-only HTTP search comparison. Run with python -m experiments.catalog_benchmark."""

import argparse
import asyncio
import calendar
from datetime import date, datetime, timedelta, timezone
import hashlib
from importlib.metadata import version
import json
import math
from pathlib import Path
import platform
import random
import re
import subprocess
import time

import httpx
import psycopg

from flightcontrol.catalog import AIRPORT_BY_CODE
from app.search_routes import SELECTED_ROUTES_SQL


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def percentile(values, fraction):
    values = sorted(values)
    # Nearest rank; recorded explicitly so summary values are reproducible.
    return values[max(0, min(len(values) - 1, math.ceil(len(values) * fraction) - 1))]


def workload(path, seed, count):
    rng = random.Random(seed)
    codes = sorted(AIRPORT_BY_CODE)
    queries = []
    for year in (2027, 2028):
        for origin, destination in [("BOI", "JFK"), ("DEN", "ORD"), ("LAX", "SFO"), ("SEA", "ATL")]:
            queries.append(dict(origin=origin, destination=destination, date=f"{year}-03-15", passengers=2))
    while len(queries) < count:
        origin, destination = rng.sample(codes, 2)
        year = rng.choice([2027, 2028])
        day = date(year, 1, 1) + timedelta(days=rng.randrange(366 if calendar.isleap(year) else 365))
        queries.append(dict(origin=origin, destination=destination, date=day.isoformat(), passengers=rng.choice([1, 2, 4, 9])))
    value = dict(version=1, seed=seed, requests=queries[:count])
    if path.exists():
        if json.loads(path.read_text()) != value:
            raise ValueError("saved workload differs; choose a new workload filename")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value, indent=2) + "\n")
    return value


def source_state():
    root = Path(__file__).resolve().parents[1]
    paths = sorted([*root.glob("app/*.py"), *root.glob("db/*.sql"),
                    root / "compose.catalog.yaml", root / "Dockerfile", root / "Dockerfile.catalog",
                    root / "pyproject.toml", root / "uv.lock", root / "requirements.txt",
                    Path(__file__).resolve()])
    fingerprint = hashlib.sha256()
    for path in paths:
        fingerprint.update(path.relative_to(root).as_posix().encode())
        fingerprint.update(path.read_bytes())
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True, text=True, check=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True, check=True).stdout
    return dict(commit=commit, dirty=bool(dirty.strip()), source_sha256=fingerprint.hexdigest())


def database_snapshot(url, layout):
    with psycopg.connect(url, connect_timeout=5, options="-c statement_timeout=15000") as conn:
        conn.execute("SET TRANSACTION READ ONLY")
        manifest = conn.execute("SELECT manifest FROM catalog_deployment").fetchone()[0]
        if manifest["layout"] != layout or manifest["years"] != [2027, 2028]:
            raise ValueError("expected requested layout with exactly the unchanged 2027/2028 scale dataset")
        state = conn.execute("SELECT (SELECT count(*) FROM bookings), (SELECT count(*) FROM holds), "
                             "(SELECT coalesce(sum(seats_sold),0) FROM flight_inventory)").fetchone()
        if any(state):
            raise ValueError("scale benchmark requires empty reservation state; use a separate empty lab")
        settings = dict(conn.execute("SELECT name,setting FROM pg_settings WHERE name = ANY(%s)",
                                    (["jit", "jit_above_cost", "shared_buffers", "work_mem", "random_page_cost"],)).fetchall())
        return dict(manifest=manifest, settings=settings,
                    postgres_version=conn.execute("SELECT version()").fetchone()[0])


async def traffic(url, key, queries, rounds, concurrency):
    semaphore = asyncio.Semaphore(concurrency)
    fingerprints = {}
    rows, summaries = [], []
    async with httpx.AsyncClient(base_url=url, headers={"Authorization": f"Bearer {key}"},
                                 trust_env=False, timeout=30,
                                 limits=httpx.Limits(max_connections=concurrency,
                                                    max_keepalive_connections=concurrency)) as client:
        async def request(index, query, round_number):
            async with semaphore:
                start = time.perf_counter()
                response = await client.get("/search", params=query)
                elapsed = (time.perf_counter() - start) * 1000
                response.raise_for_status()
                body = response.json()
                if set(body) != {"itineraries"}:
                    raise ValueError("unexpected search response")
                fingerprint = digest(body)
                if index in fingerprints and fingerprints[index] != fingerprint:
                    raise ValueError(f"search result changed during read-only run at request {index}")
                fingerprints[index] = fingerprint
                timing = re.search(r"(?:^|[, ])app;dur=([0-9.]+)", response.headers.get("Server-Timing", ""))
                if not timing:
                    raise ValueError("missing app Server-Timing")
                return dict(request=index, round=round_number, http_ms=elapsed,
                            server_ms=float(timing[1]), result_sha256=fingerprint,
                            itineraries=len(body["itineraries"]), status=response.status_code)
        # One complete warmup with the same connection pool, omitted from timings.
        print(f"Warming {len(queries)} searches at concurrency {concurrency}", flush=True)
        await asyncio.gather(*(request(i, query, -1) for i, query in enumerate(queries)))
        for number in range(rounds):
            start = time.perf_counter()
            batch = await asyncio.gather(*(request(i, query, number) for i, query in enumerate(queries)))
            seconds = time.perf_counter() - start
            rows.extend(batch)
            summaries.append(dict(round=number, requests=len(batch), seconds=seconds,
                                  requests_per_second=len(batch)/seconds,
                                  http_p50_ms=percentile([r["http_ms"] for r in batch], .5),
                                  http_p95_ms=percentile([r["http_ms"] for r in batch], .95),
                                  server_p95_ms=percentile([r["server_ms"] for r in batch], .95)))
            print(f"Round {number + 1}/{rounds}: {len(batch)/seconds:.2f} searches/s, "
                  f"HTTP p95 {summaries[-1]['http_p95_ms']:.2f} ms", flush=True)
    return rows, summaries


def plans(booking_url, node_urls, layout):
    result = {}
    with psycopg.connect(booking_url, connect_timeout=5, options="-c statement_timeout=15000") as conn:
        conn.execute("SET TRANSACTION READ ONLY")
        for origin, destination in [("BOI", "JFK"), ("DEN", "ORD"), ("LAX", "SFO")]:
            params = dict(origin=origin, destination=destination, day=date(2027, 3, 15),
                          passengers=2, hour_value=3300, connection_cost=8700, max_results=20)
            result[f"coordinator-{origin}-{destination}"] = conn.execute(
                "EXPLAIN (ANALYZE, BUFFERS, VERBOSE, FORMAT JSON) " + SELECTED_ROUTES_SQL, params).fetchone()[0][0]
    # Actual node-side plans, separate from the coordinator's Remote SQL text.
    for number, url in enumerate(node_urls[:1] if layout == "single" else node_urls, 1):
        with psycopg.connect(url, connect_timeout=5, options="-c statement_timeout=15000") as conn:
            conn.execute("SET TRANSACTION READ ONLY")
            for origin in ("BOI", "DEN"):
                query = "SELECT * FROM catalog_schedule WHERE origin=%s AND origin_local_date=%s"
                result[f"node{number}-{origin}-day"] = conn.execute(
                    "EXPLAIN (ANALYZE, BUFFERS, VERBOSE, FORMAT JSON) " + query,
                    (origin, date(2027, 3, 15))).fetchone()[0][0]
            query = ("SELECT flight_id,destination,scheduled_arrival,base_fare_cents FROM catalog_schedule "
                     "WHERE origin='DEN' AND destination='JFK' AND scheduled_departure "
                     "BETWEEN '2027-03-15 15:00+00'::timestamptz AND '2027-03-15 18:15+00'::timestamptz")
            result[f"node{number}-connection-window"] = conn.execute(
                "EXPLAIN (ANALYZE, BUFFERS, VERBOSE, FORMAT JSON) " + query).fetchone()[0][0]
    return result


def measure(args):
    if args.output.exists():
        raise ValueError("output already exists; choose a new file to preserve raw evidence")
    queries = workload(args.workload, args.seed, args.requests)
    before = database_snapshot(args.database_url, args.layout)
    if before["settings"]["jit"] != args.expected_jit:
        raise ValueError("coordinator JIT setting differs from --expected-jit; restart the lab with current Compose configuration")
    state = source_state()
    rows, summaries = asyncio.run(traffic(args.url, args.key, queries["requests"], args.rounds, args.concurrency))
    after = database_snapshot(args.database_url, args.layout)
    if before != after or source_state() != state:
        raise ValueError("database or source changed during measurement")
    value = dict(schema=1, timestamp_utc=datetime.now(timezone.utc).isoformat(), layout=args.layout,
                 source=state, database=before, workload=queries, workload_sha256=digest(queries),
                 concurrency=args.concurrency, measured_rounds=args.rounds, warmup_passes=1,
                 percentile_method="nearest rank", url=args.url,
                 host=dict(platform=platform.platform(), processor=platform.processor(), python=platform.python_version(),
                           httpx=version("httpx"), psycopg=version("psycopg")),
                 resource_policy="compose.catalog.yaml: each DB 1 CPU/512 MiB; coordinator and API fixed; shared host",
                 rounds=summaries, samples=rows,
                 plans=plans(args.database_url, [args.node1_url, args.node2_url], args.layout))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(value, indent=2) + "\n")
    print(json.dumps(dict(output=str(args.output), layout=args.layout, rounds=summaries), indent=2))


def compare(args):
    runs = [json.loads(path.read_text()) for path in args.inputs]
    if {r["layout"] for r in runs} != {"single", "split"}:
        raise ValueError("comparison requires both layouts")
    first = runs[0]
    expected = {sample["request"]: sample["result_sha256"] for sample in first["samples"]}
    for run in runs:
        for key in ("source", "host", "workload_sha256", "concurrency", "measured_rounds", "warmup_passes", "resource_policy"):
            if run[key] != first[key]:
                raise ValueError(f"incompatible experiment setting: {key}")
        if run["database"]["manifest"]["fingerprint"] != first["database"]["manifest"]["fingerprint"]:
            raise ValueError("datasets differ")
        if run["database"]["postgres_version"] != first["database"]["postgres_version"]:
            raise ValueError("database versions differ")
        if run["database"]["settings"] != first["database"]["settings"]:
            raise ValueError("database settings differ")
        coverage = {(sample["round"], sample["request"]) for sample in run["samples"]}
        wanted = {(r, i) for r in range(run["measured_rounds"]) for i in range(len(run["workload"]["requests"]))}
        if coverage != wanted or len(run["samples"]) != len(wanted):
            raise ValueError("missing or duplicate request measurements")
        if any(sample["status"] != 200 for sample in run["samples"]):
            raise ValueError("failed requests in measurement")
        if any(sample["result_sha256"] != expected[sample["request"]] for sample in run["samples"]):
            raise ValueError("search responses differ across runs")
    lines = ["# Catalog search comparison", "", "All response hashes match across layouts.", "",
             "| Layout | Run | Round | Requests/s | HTTP p50 ms | HTTP p95 ms | Server p95 ms |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for path, run in zip(args.inputs, runs):
        for row in run["rounds"]:
            lines.append(f"| {run['layout']} | {path.stem} | {row['round']} | {row['requests_per_second']:.2f} | "
                         f"{row['http_p50_ms']:.2f} | {row['http_p95_ms']:.2f} | {row['server_p95_ms']:.2f} |")
    lines += ["", "Warm caches; one full warmup per run; fixed concurrency; HTTP time excludes client queue wait.",
              "Two catalog nodes have twice the aggregate catalog CPU/memory. All containers share a host.",
              "This is a read-only scale experiment, separate from Flight Control tests 2–5."]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("measure")
    run.add_argument("--layout", choices=["single", "split"], required=True)
    run.add_argument("--output", type=Path, required=True)
    run.add_argument("--workload", type=Path, default=Path("data/project3/workload-4340.json"))
    run.add_argument("--seed", type=int, default=4340)
    run.add_argument("--requests", type=int, default=96)
    run.add_argument("--rounds", type=int, default=3)
    run.add_argument("--concurrency", type=int, default=4)
    run.add_argument("--url", default="http://127.0.0.1:18080")
    run.add_argument("--key", default="dev-key")
    run.add_argument("--expected-jit", choices=["on", "off"], default="off")
    run.add_argument("--database-url", default="postgresql://airline:airline@127.0.0.1:55433/airline")
    run.add_argument("--node1-url", default="postgresql://airline:airline@127.0.0.1:55434/airline")
    run.add_argument("--node2-url", default="postgresql://airline:airline@127.0.0.1:55435/airline")
    comparison = commands.add_parser("compare")
    comparison.add_argument("inputs", nargs="+", type=Path)
    comparison.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "measure":
        if args.requests < 8 or args.rounds < 1 or args.concurrency < 1:
            parser.error("requests >= 8, rounds >= 1 and concurrency >= 1 required")
        measure(args)
    else:
        compare(args)


if __name__ == "__main__":
    main()
