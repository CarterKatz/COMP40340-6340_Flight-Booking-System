"""Kill only an isolated recovery primary during traffic; reconcile an external ledger."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import threading
import time
from uuid import uuid4

import httpx
import psycopg

from app.replication_setup import status, verify
from experiments.flightcontrol_ab import metadata


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


class Ledger:
    def __init__(self, path):
        self.file = path.open("x", encoding="utf-8")
        self.lock = threading.Lock()
        self.events = []
        self.fatal_errors = []

    def add(self, kind, **values):
        event = dict(kind=kind, monotonic=time.monotonic(), utc=datetime.now(timezone.utc).isoformat(), **values)
        with self.lock:
            self.file.write(canonical(event) + "\n")
            self.file.flush()
            os.fsync(self.file.fileno())
            self.events.append(event)
        return event

    def snapshot(self):
        with self.lock:
            return list(self.events)

    def close(self):
        self.file.close()


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True, timeout=45)


def inspect_primary(project):
    ids = docker("compose", "-f", "compose.replication.yaml", "-f", "compose.recovery.yaml",
                 "-p", project, "ps", "--quiet", "primary").split()
    if len(ids) != 1:
        raise ValueError("expected exactly one running recovery primary")
    value = json.loads(docker("inspect", ids[0]))[0]
    labels = value["Config"]["Labels"]
    if labels.get("com.docker.compose.project") != project or labels.get("com.docker.compose.service") != "primary":
        raise ValueError("container identity does not match the isolated trial")
    if value["HostConfig"]["RestartPolicy"]["Name"] not in ("", "no"):
        raise ValueError("primary has an automatic restart policy; cannot safely fence it")
    return ids[0]


def worker(number, args, ledger, stop):
    rng = random.Random(args.seed + number)
    routes = [("BOI", "JFK"), ("DEN", "ORD"), ("LAX", "SFO"), ("SEA", "ATL")]
    with httpx.Client(base_url=args.url, headers={"Authorization": "Bearer dev-key"},
                      timeout=4, trust_env=False) as client:
        while not stop.is_set():
            started = time.monotonic()
            try:
                origin, destination = rng.choice(routes)
                query = dict(origin=origin, destination=destination,
                             date=f"2027-03-{rng.randint(1,28):02}", passengers=1)
                response = client.get("/search", params=query)
                response.raise_for_status()
                choices = response.json()["itineraries"]
                if not choices:
                    stop.wait(args.workers / args.rate)
                    continue
                held = client.post("/holds", json=dict(itinerary_id=choices[0]["itinerary_id"], passengers=1))
                if held.status_code == 409:
                    stop.wait(args.workers / args.rate)
                    continue
                held.raise_for_status()
                payload = dict(hold_id=held.json()["hold_id"], passengers=[{"name": f"Recovery traveler {number}"}],
                               payment_token="tok_ok_recovery", idempotency_key="recovery-" + uuid4().hex)
                intent = ledger.add("intent", worker=number, payload=payload)
                while not stop.is_set():
                    request_started = time.monotonic()
                    try:
                        booked = client.post("/bookings", json=payload)
                        if booked.status_code == 201:
                            ledger.add("ack", worker=number, payload=payload, body=booked.json(),
                                       intent_started=intent["monotonic"], request_started=request_started)
                            break
                        if booked.status_code in (402, 409, 410, 422):
                            ledger.add("definitive_response", key=payload["idempotency_key"], status=booked.status_code)
                            break
                        ledger.add("unknown", key=payload["idempotency_key"], status=booked.status_code)
                    except httpx.HTTPError as exc:
                        ledger.add("unknown", key=payload["idempotency_key"], error=type(exc).__name__)
                    stop.wait(.25)
            except (httpx.HTTPError, KeyError, ValueError) as exc:
                ledger.add("traffic_error", worker=number, error=type(exc).__name__)
            remaining = args.workers / args.rate - (time.monotonic() - started)
            stop.wait(max(0, remaining))


def guarded_worker(number, args, ledger, stop):
    try:
        worker(number,args,ledger,stop)
    except Exception as exc:
        with ledger.lock:
            ledger.fatal_errors.append(f"worker {number}: {type(exc).__name__}: {exc}")
        stop.set()


def reconcile(events, client):
    confirmed = {event["body"]["booking_id"]: event["body"] for event in events if event["kind"] == "ack"}
    missing, changed = [], []
    for booking_id, expected in confirmed.items():
        response = client.get("/bookings/" + booking_id)
        if response.status_code != 200:
            missing.append(booking_id)
        elif response.json() != expected:
            changed.append(booking_id)
    # Resolve all uncertain outcomes using the original payload and key.
    acknowledged_keys = {event["payload"]["idempotency_key"] for event in events if event["kind"] == "ack"}
    resolved, failed, unresolved = [], [], []
    intents = {event["payload"]["idempotency_key"]: event["payload"] for event in events if event["kind"] == "intent"}
    for key, payload in intents.items():
        if key in acknowledged_keys:
            continue
        try:
            response = client.post("/bookings", json=payload)
            if response.status_code == 201:
                resolved.append(dict(key=key, booking_id=response.json()["booking_id"]))
            elif response.status_code in (402, 409, 410, 422):
                failed.append(dict(key=key, status=response.status_code))
            else:
                unresolved.append(dict(key=key, status=response.status_code))
        except httpx.HTTPError as exc:
            unresolved.append(dict(key=key, error=type(exc).__name__))
    return dict(acknowledged_unique=len(confirmed), lost_confirmed=missing, changed_confirmed=changed,
                unknown_resolved_confirmed=resolved, unknown_resolved_failed=failed, unresolved=unresolved)


def run(args):
    if not args.project.startswith("flight-recovery-"):
        raise ValueError("only explicitly isolated flight-recovery-* projects may be stopped")
    if args.output.exists():
        raise ValueError("output already exists; preserve the earlier trial")
    container = inspect_primary(args.project)  # Fail before traffic if Docker is unavailable.
    initial = status(args.primary_url, args.standby_url)
    verify(initial)
    with psycopg.connect(args.primary_url, connect_timeout=5) as conn:
        counts = conn.execute("SELECT (SELECT count(*) FROM bookings),(SELECT count(*) FROM holds)").fetchone()
        if any(counts):
            raise ValueError("recovery experiment requires a fresh empty lab; no automatic reset is allowed")
        manifest = conn.execute("SELECT manifest FROM catalog_deployment").fetchone()[0]
        if manifest["years"] != [2027] or manifest["layout"] != "split":
            raise ValueError("recovery trial requires the split 2027 catalog")
    args.output.mkdir(parents=True)
    ledger = Ledger(args.output / "acknowledgements.jsonl")
    stop = threading.Event()
    threads = [threading.Thread(target=guarded_worker, args=(i,args,ledger,stop), daemon=True) for i in range(args.workers)]
    report = dict(schema=1, project=args.project, seed=args.seed, initial_replication=initial,
                  implementation=metadata("p3",args.primary_url),
                  catalog=manifest, rate=args.rate, workers=args.workers,
                  promotion_method="manual pg_promote after Docker SIGKILL and inspected fencing",
                  times={}, errors=[])
    try:
        for thread in threads:
            thread.start()
        print(f"Booking traffic active; failure after {args.before}s", flush=True)
        stop.wait(args.before)
        if stop.is_set():
            raise RuntimeError("booking traffic stopped before failure injection")
        events = ledger.snapshot()
        if sum(event["kind"] == "ack" for event in events) < 10:
            raise ValueError("fewer than ten acknowledged bookings; refusing an empty failover demonstration")
        report["replication_before_failure"] = status(args.primary_url, args.standby_url)
        verify(report["replication_before_failure"])
        failure = ledger.add("failure_command_started", container=container)
        report["times"]["failure_started"] = failure["monotonic"]
        docker("kill", "--signal", "KILL", container)
        inspected = json.loads(docker("inspect", container))[0]
        if inspected["State"]["Running"]:
            raise ValueError("old primary is still running; refusing promotion")
        report["primary_fenced"] = True
        report["fenced_container"] = dict(state=inspected["State"],
                                          restart_policy=inspected["HostConfig"]["RestartPolicy"])
        report["times"]["primary_stopped"] = time.monotonic()
        ledger.add("primary_fenced", container=container)
        with psycopg.connect(args.standby_url, autocommit=True, connect_timeout=5,
                             options="-c statement_timeout=15000") as conn:
            if not conn.execute("SELECT pg_is_in_recovery()").fetchone()[0]:
                raise ValueError("standby was already promoted")
            if not conn.execute("SELECT pg_promote(true,10)").fetchone()[0]:
                raise ValueError("promotion did not complete")
            conn.execute("ALTER SYSTEM SET synchronous_standby_names = ''")
            conn.execute("SELECT pg_reload_conf()")
            if conn.execute("SELECT pg_is_in_recovery()").fetchone()[0]:
                raise ValueError("standby is not writable after promotion")
            settings=conn.execute("SELECT current_setting('synchronous_commit'),"
                                  "current_setting('synchronous_standby_names'),"
                                  "current_setting('fsync'),current_setting('full_page_writes')").fetchone()
            report["promoted_settings"]=dict(zip(["synchronous_commit","synchronous_standby_names","fsync","full_page_writes"],settings))
        promoted = ledger.add("promotion_completed")
        report["times"]["promotion_completed"] = promoted["monotonic"]
        print("Primary fenced; standby promoted. Traffic continues through the same API.", flush=True)
        stop.wait(args.after)
    except Exception as exc:
        report["errors"].append(f"{type(exc).__name__}: {exc}")
    finally:
        stop.set()
        for thread in threads:
            if thread.ident is not None:
                thread.join(timeout=10)
        if any(thread.is_alive() for thread in threads):
            report["errors"].append("traffic workers did not stop cleanly")
        report["errors"].extend(ledger.fatal_errors)
        try:
            events = [json.loads(line) for line in (args.output / "acknowledgements.jsonl").read_text().splitlines()]
        except (OSError, ValueError) as exc:
            report["errors"].append(f"external ledger cannot be read: {exc}")
            events = ledger.snapshot()
        promoted = report["times"].get("promotion_completed")
        candidates = [event for event in events if event["kind"] == "ack" and promoted is not None
                      and event["intent_started"] >= promoted]
        first = min((event["monotonic"] for event in candidates), default=None)
        report["recovery_seconds"] = first - report["times"]["failure_started"] if first else None
        report["first_new_booking_after_promotion"] = first
        try:
            with httpx.Client(base_url=args.url, headers={"Authorization":"Bearer dev-key"},
                              timeout=10, trust_env=False) as client:
                report["reconciliation"] = reconcile(events, client)
        except Exception as exc:
            report["errors"].append(f"reconciliation failed: {type(exc).__name__}: {exc}")
        ledger.close()
        report["ledger_sha256"] = hashlib.sha256((args.output / "acknowledgements.jsonl").read_bytes()).hexdigest()
        report["completed_utc"] = datetime.now(timezone.utc).isoformat()
        reconciliation = report.get("reconciliation", {})
        report["passed"] = bool(first and not report["errors"] and report.get("primary_fenced")
                                and reconciliation.get("acknowledged_unique",0) >= 10
                                and not reconciliation.get("lost_confirmed")
                                and not reconciliation.get("changed_confirmed")
                                and not reconciliation.get("unresolved"))
        (args.output / "recovery.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({key:report.get(key) for key in ["passed","recovery_seconds","reconciliation","errors"]},indent=2))
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project",required=True)
    parser.add_argument("--output",required=True,type=Path)
    parser.add_argument("--url",default="http://127.0.0.1:18581")
    parser.add_argument("--primary-url",default="postgresql://airline:airline@127.0.0.1:55543/airline")
    parser.add_argument("--standby-url",default="postgresql://airline:airline@127.0.0.1:55544/airline")
    parser.add_argument("--before",type=float,default=15)
    parser.add_argument("--after",type=float,default=20)
    parser.add_argument("--rate",type=float,default=5)
    parser.add_argument("--workers",type=int,default=4)
    parser.add_argument("--seed",type=int,default=4340)
    args=parser.parse_args()
    if args.before <= 0 or args.after <= 0 or args.rate <= 0 or args.workers < 1:
        parser.error("positive timings, rate and worker count required")
    run(args)
