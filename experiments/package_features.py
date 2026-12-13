"""Prepare reviewed feature snapshots without modifying branches or the index."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess

BASE = "b9341b9655070db22a31e7c946caabd026d900a9"


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def prepare(output):
    root = Path(__file__).resolve().parents[1]
    if git("rev-parse", "HEAD") != BASE or git("branch", "--show-current") != "p3/catalog-sharding":
        raise ValueError("packaging expects the original catalog feature checkout; inspect existing commits instead")
    if subprocess.run(["git", "diff", "--cached", "--quiet"]).returncode:
        raise ValueError("index contains staged work; preserve it before packaging")
    if output.exists():
        raise ValueError("snapshot directory already exists")
    catalog = [".gitattributes", "app/search.py", "app/search_routes.py", "app/holds.py", "app/bookings.py", "app/admin.py",
               "app/catalog_deploy.py", "db/02_catalog_access.sql", "Dockerfile.catalog", "compose.catalog.yaml",
               "tests/test_search.py", "tests/test_catalog_deploy.py", "tests/test_catalog_benchmark.py",
               "tests/test_catalog_runner.ps1", "tests/SEARCH.md", "pyproject.toml",
               "experiments/catalog_benchmark.py", "scripts/run-catalog-comparison.ps1"]
    catalog += [p.relative_to(root).as_posix() for p in (root/"docs").glob("CATALOG_*.md")]
    catalog += [p.relative_to(root).as_posix() for p in (root/"experiments/results").glob("catalog-*/*") if p.is_file()]
    replication = ["app/db.py", "app/main.py", "app/admin.py", "app/restart.py", "app/replication_setup.py",
                   "Dockerfile.replication", "compose.replication.yaml", "compose.recovery.yaml",
                   "experiments/recovery.py", "scripts/run-recovery-trials.ps1", "tests/test_replication.py",
                   "tests/test_recovery_ledger.py", "tests/test_recovery_runner.ps1", "tests/test_search.py", "docs/REPLICATION.md", "docs/API_SEQUENCE.md"]
    replication += [p.relative_to(root).as_posix() for p in (root/"deploy/replication").rglob("*") if p.is_file()]
    claimed=set(catalog+replication)
    experiments=[]
    for folder in ("experiments", "scripts"):
        for p in (root/folder).rglob("*"):
            name=p.relative_to(root).as_posix()
            if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc" and name not in claimed:
                experiments.append(name)
    experiments += ["Dockerfile.experiments", "compose.experiments.yaml", "compose.baseline.yaml"]
    experiments += [p.relative_to(root).as_posix() for p in (root/"tests").iterdir()
                    if p.is_file() and p.suffix in (".py", ".ps1") and p.relative_to(root).as_posix() not in claimed]
    experiments.append("docs/FLIGHTCONTROL_AB.md")
    claimed.update(experiments)
    documentation=["README.md"] + [p.relative_to(root).as_posix() for p in (root/"docs").rglob("*")
                                  if p.is_file() and p.relative_to(root).as_posix() not in claimed]
    phases=[("catalog","p3/catalog-sharding","Split catalog from local booking inventory",catalog),
            ("replication","p3/booking-replication","Add synchronous booking replication and failover experiment",replication),
            ("experiments","p3/experiments","Add pinned baseline and reproducible paired experiments",experiments),
            ("docs","p3/docs","Document Project 3 startup, evidence and demonstration",documentation)]
    manifest=dict(base=BASE, checkout="p3/catalog-sharding", phases=[], source_files={})
    tracked=set(git("diff", "--name-only").splitlines())
    included=set(catalog+replication+experiments+documentation)
    if tracked-included:
        raise ValueError(f"unassigned tracked changes: {sorted(tracked-included)}")
    for name,branch,message,paths in phases:
        if git("rev-parse",branch) != BASE:
            raise ValueError(f"{branch} has advanced; refusing to replace another contributor's commits")
        phase=dict(name=name,branch=branch,message=message,files={})
        for path in sorted(set(paths)):
            source=root/path
            data=source.read_bytes()
            manifest["source_files"][path]=hashlib.sha256(data).hexdigest()
            if name=="catalog" and path=="app/admin.py":
                data=source.read_text().replace("from app.restart import record_restart\n","").replace("    record_restart()\n","").encode()
            if name=="catalog" and path=="tests/test_search.py":
                data=source.read_text().replace("def test_restart_endpoint_schedules_process_exit(airline, monkeypatch, tmp_path):",
                                               "def test_restart_endpoint_schedules_process_exit(airline, monkeypatch):")
                data=data.replace('    monkeypatch.setenv("RESTART_STATE_FILE", str(tmp_path / "restart-until"))\n',"").encode()
            target=output/name/path
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(data)
            phase["files"][path]=hashlib.sha256(data).hexdigest()
        manifest["phases"].append(phase)
    (output/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n")
    print(json.dumps(dict(output=str(output),phases=[dict(branch=p["branch"],files=len(p["files"])) for p in manifest["phases"]]),indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,default=Path("data/project3/feature-snapshots"))
    prepare(parser.parse_args().output)
