"""Preserve completed raw experiments with checksums and a concise results page."""

import argparse
import hashlib
import json
from pathlib import Path


def load(path):
    return json.loads(path.read_text())


def archive(source):
    target=Path("experiments/results")/source.name
    target.mkdir(parents=True,exist_ok=True)
    hashes={}
    for path in sorted(source.rglob("*")):
        if not path.is_file() or path.name=="SHA256SUMS.json":
            continue
        relative=path.relative_to(source)
        data=path.read_bytes()
        destination=target/relative
        if destination.exists() and destination.read_bytes()!=data:
            raise ValueError(f"archive conflict at {destination}; preserve both runs separately")
        destination.parent.mkdir(parents=True,exist_ok=True)
        if not destination.exists():
            destination.write_bytes(data)
        hashes[relative.as_posix()]=hashlib.sha256(data).hexdigest()
    (target/"SHA256SUMS.json").write_text(json.dumps(hashes,indent=2)+"\n")
    return target


def run(args):
    p2,p3=[load(args.paired/label/"run.json") for label in ("p2","p3")]
    if p2["seed"]!=p3["seed"] or p2["metadata"]["grader_sha256"]!=p3["metadata"]["grader_sha256"]:
        raise ValueError("paired tests have different seed or grader")
    if p2["metadata"]["client"]!=p3["metadata"]["client"]:
        raise ValueError("paired tests have different clients")
    baseline_hash=p2["metadata"]["application"]["files"]["db/flights.csv"]
    catalog_hash=next(row["sha256"] for row in p3["metadata"]["catalog"]["files"] if row["year"]==2027)
    if baseline_hash!=catalog_hash:
        raise ValueError("contract catalog hashes differ")
    scores={}
    for label in ("p2","p3"):
        scores[label]=[]
        for number in (2,3,4,5):
            result=load(args.paired/label/f"test-{number}.json")
            details=load(args.paired/label/f"test-{number}.metadata.json")
            if details["seed"]!=p2["seed"] or details["test"]!=number:
                raise ValueError("per-test metadata mismatch")
            scores[label].append(result)
    trials=[load(p) for p in sorted(args.recovery.glob("trial-*/recovery.json"))]
    if not trials:
        raise ValueError("no completed recovery trials")
    for path in args.recovery.glob("trial-*/recovery.json"):
        report=load(path)
        actual=hashlib.sha256((path.parent/"acknowledgements.jsonl").read_bytes()).hexdigest()
        if actual!=report["ledger_sha256"]:
            raise ValueError("recovery ledger checksum mismatch")
    paired_archive=archive(args.paired)
    recovery_archive=archive(args.recovery)
    lines=["# Project 3 measured results", "",
           f"Paired checks use seed **{p2['seed']}**, the same unmodified grader and client, and the same 2027 catalog.", "",
           "| Flight Control test | Project 2 score | Project 3 score | P2 rules kept | P3 rules kept |",
           "| --- | ---: | ---: | --- | --- |"]
    for index,number in enumerate((2,3,4,5)):
        first,second=scores["p2"][index],scores["p3"][index]
        lines.append(f"| {number} | {first['score']:.2f} | {second['score']:.2f} | {first['gates_ok']} | {second['gates_ok']} |")
    lines += ["", "The original baseline was not repaired to improve its results. Full failures, steps and timings are retained.",
              "Project 3 has additional database nodes and a synchronous standby; total resources differ.",
              "", f"Raw paired evidence: [{paired_archive.name}](../{paired_archive.as_posix()}/).", "",
              "## Booking database failure", "",
              "| Trial | Recovery seconds | Acknowledged bookings | Lost confirmations | Changed confirmations | Unresolved outcomes | Passed |",
              "| --- | ---: | ---: | ---: | ---: | ---: | --- |"]
    for index,trial in enumerate(trials,1):
        r=trial.get("reconciliation",{})
        def count(key):
            return len(r[key]) if key in r else "unknown"
        seconds=trial.get("recovery_seconds")
        seconds=f"{seconds:.3f}" if seconds is not None else "Not recovered"
        lines.append(f"| {index} | {seconds} | {r.get('acknowledged_unique','unknown')} | "
                     f"{count('lost_confirmed')} | {count('changed_confirmed')} | "
                     f"{count('unresolved')} | {trial['passed']} |")
    lines += ["", "Recovery is measured from the SIGKILL command start to the first new booking acknowledgement after promotion.",
              "The old primary is inspected as stopped before promotion. Every acknowledged booking is checked against the external fsynced ledger.",
              "Unknown requests are replayed with their original keys and reported separately. After promotion there is temporarily only one booking node.",
              "All containers share a physical host; this does not test loss of the laptop or separate storage devices.", "",
              f"Raw recovery evidence: [{recovery_archive.name}](../{recovery_archive.as_posix()}/).", "",
              "## Catalog comparison and charts", "",
              "See [the reviewed catalog results](CATALOG_RESULTS.md) for the four-phase one/two-node experiment and query-plan findings.",
              "The two-node variant was slower in that warm-cache workload; no general speedup is claimed.", "",
              "![Catalog comparison](figures/catalog-comparison.png)", "",
              "![Paired Flight Control load test](figures/flightcontrol-load.png)", "",
              "![Flight Control scores](figures/flightcontrol-scores.png)", "",
              "![Recovery times](figures/booking-recovery.png)", "",
              "Raw results include source commits and dirty-tree fingerprints. Record the final integration commit when submitting or presenting."]
    Path("docs/PROJECT3_RESULTS.md").write_text("\n".join(lines)+"\n")
    print(json.dumps(dict(paired=str(paired_archive),recovery=str(recovery_archive),
                          report="docs/PROJECT3_RESULTS.md"),indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paired",type=Path,required=True)
    parser.add_argument("--recovery",type=Path,required=True)
    run(parser.parse_args())
