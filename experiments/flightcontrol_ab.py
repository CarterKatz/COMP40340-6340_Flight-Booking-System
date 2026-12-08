"""Run unmodified Flight Control tests sequentially and preserve every raw result."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
import platform
from importlib.metadata import version as package_version
from pathlib import Path
import subprocess
import sys
import time
from urllib.parse import urlsplit

import psycopg

from app.replication_setup import status, verify


def tree_hash(paths, root):
    value = hashlib.sha256()
    for path in sorted(paths):
        value.update(path.relative_to(root).as_posix().encode())
        value.update(path.read_bytes())
    return value.hexdigest()


def metadata(label, database_url):
    root = Path(__file__).resolve().parents[1]
    with psycopg.connect(database_url, connect_timeout=5) as conn:
        version = conn.execute("SELECT version()").fetchone()[0]
        if label == "p3":
            manifest = conn.execute("SELECT manifest FROM catalog_deployment").fetchone()[0]
            if manifest["years"] != [2027] or manifest["layout"] != "split":
                raise ValueError("P3 checks require the split 2027-only catalog")
        else:
            rows = conn.execute("SELECT count(*) FROM flights").fetchone()[0]
            if rows != 175224:
                raise ValueError("baseline does not have the contract's full 2027 catalog")
            manifest = dict(years=[2027], rows=rows)
    if label == "p2":
        exported = json.loads((root / "data/project3/p2-baseline/export.json").read_text())
        application = exported
    else:
        paths = [*root.glob("app/*.py"), *root.glob("deploy/replication/*.sh"),
                 root / "compose.replication.yaml", root / "Dockerfile", root / "Dockerfile.replication"]
        application = dict(commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
                           dirty=bool(subprocess.check_output(["git", "status", "--porcelain"], text=True).strip()),
                           source_sha256=tree_hash(paths, root))
    return dict(label=label, application=application, postgres_version=version, catalog=manifest,
                client=dict(platform=platform.platform(), python=platform.python_version(),
                            httpx=package_version("httpx"), psycopg=package_version("psycopg"),
                            container=os.environ.get("FLIGHT_CONTROL_CONTAINER") == "1"),
                grader_sha256=tree_hash(list((root / "src/flightcontrol").rglob("*.py")), root))


def run(args):
    host = urlsplit(args.url).hostname
    container_client = os.environ.get("FLIGHT_CONTROL_CONTAINER") == "1" and args.url == "http://app:8080"
    if host not in ("127.0.0.1", "localhost", "::1") and not container_client:
        raise ValueError("this isolated experiment runner accepts loopback airline URLs only")
    args.output.mkdir(parents=True, exist_ok=False)
    before = metadata(args.label, args.database_url)
    common = dict(schema=1, seed=args.seed, url=args.url, metadata=before,
                  started_utc=datetime.now(timezone.utc).isoformat())
    (args.output / "run.json").write_text(json.dumps(common, indent=2) + "\n")
    for number in args.tests:
        sync_before = None
        if args.label == "p3":
            sync_before = status(args.database_url, args.standby_url)
            verify(sync_before)
        print(f"Starting {args.label} test {number}, seed {args.seed}", flush=True)
        start = time.monotonic()
        command = [sys.executable, "-c", "from flightcontrol import main; main()", "test",
                   "--url", args.url, "--key", "dev-key", "--test", str(number),
                   "--seed", str(args.seed), "--json"]
        raw = args.output / f"test-{number}.json"
        stderr = args.output / f"test-{number}.stderr.txt"
        with raw.open("w") as output, stderr.open("w") as errors:
            # Work Mode may supply a SOCKS proxy. Local airline traffic must go
            # directly to loopback without changing the unmodified grader.
            child_env = {key: value for key, value in os.environ.items()
                         if key.lower() not in ("http_proxy", "https_proxy", "all_proxy")}
            child_env["NO_PROXY"] = "127.0.0.1,localhost,::1"
            process = subprocess.Popen(command, stdout=output, stderr=errors, env=child_env)
            try:
                while process.poll() is None:
                    elapsed = time.monotonic() - start
                    if elapsed > 960:
                        process.kill()
                        process.wait()
                        raise TimeoutError(f"Flight Control test {number} exceeded 16 minutes")
                    print(f"  test {number}: {elapsed:.0f}s elapsed", flush=True)
                    time.sleep(10)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
        try:
            result = json.loads(raw.read_text())
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"grader produced no valid result; inspect {stderr}; raw files preserved") from exc
        sync_after = None
        if args.label == "p3":
            sync_after = status(args.database_url, args.standby_url)
            verify(sync_after)
        after = metadata(args.label, args.database_url)
        if before != after:
            raise ValueError("application, grader or catalog changed during the run")
        details = dict(test=number, seed=args.seed, exit_code=process.returncode,
                       elapsed_seconds=time.monotonic()-start, metadata=before,
                       synchronous_state_before=sync_before, synchronous_state_after=sync_after)
        (args.output / f"test-{number}.metadata.json").write_text(json.dumps(details, indent=2) + "\n")
        print(f"{args.label} test {number}: score={result.get('score')}, "
              f"gates={result.get('gates_ok')}, {result.get('summary')}", flush=True)
    print(f"All requested tests finished; raw evidence: {args.output}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--label", choices=["p2", "p3"], required=True)
    parser.add_argument("--url", required=True)
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--standby-url", default="postgresql://airline:airline@127.0.0.1:55444/airline")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=4340)
    parser.add_argument("--tests", nargs="+", type=int, choices=[2, 3, 4, 5], default=[2, 3, 4, 5])
    run(parser.parse_args())
