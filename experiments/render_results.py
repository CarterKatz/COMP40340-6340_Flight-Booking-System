"""Generate publication charts from measured JSON only; requires matplotlib."""

import argparse
import json
import math
import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", str(Path(__file__).resolve().parents[1] / "data/project3/matplotlib-cache"))
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def load(path):
    return json.loads(path.read_text())


def percentile(values):
    values = sorted(values)
    return values[math.ceil(len(values)*.95)-1]


def save(fig, output, name):
    fig.tight_layout()
    for suffix in ("png", "svg"):
        fig.savefig(output / f"{name}.{suffix}", dpi=180, bbox_inches="tight")
    plt.close(fig)


def catalog(path, output):
    from experiments.catalog_benchmark import compare
    from types import SimpleNamespace
    inputs = sorted(path.glob("[1-4]-*.json"))
    inputs = [p for p in inputs if p.stem.endswith(("single", "split"))]
    # Revalidate the evidence before plotting, leaving original files unchanged.
    compare(SimpleNamespace(inputs=inputs, output=output / "catalog-rounds.md"))
    runs = [load(p) for p in inputs]
    summary = {}
    for layout in ("single", "split"):
        rows = [r for r in runs if r["layout"] == layout]
        samples = [sample for row in rows for sample in row["samples"]]
        batches = [batch for row in rows for batch in row["rounds"]]
        summary[layout] = dict(requests=len(samples), throughput=len(samples)/sum(b["seconds"] for b in batches),
                               http_p95_ms=percentile([s["http_ms"] for s in samples]),
                               round_throughput=[b["requests_per_second"] for b in batches])
    fig, axes = plt.subplots(1,2,figsize=(9,4))
    colors = ["#3767a6", "#c46e27"]
    names = ["One catalog node", "Two catalog nodes"]
    for ax, key, ylabel in [(axes[0],"throughput","Searches per second"),
                             (axes[1],"http_p95_ms","HTTP p95 latency (ms)")]:
        values = [summary[layout][key] for layout in ("single","split")]
        bars=ax.bar(names,values,color=colors,width=.6)
        ax.bar_label(bars,fmt="%.2f",padding=4)
        ax.set_ylabel(ylabel)
        ax.set_ylim(0,max(values)*1.23)
        ax.spines[["top","right"]].set_visible(False)
    fig.suptitle("Catalog scale comparison: 350,784 flights",fontsize=13)
    fig.text(.5,-.03,"Same laptop · four clients · warm caches · twice the aggregate catalog resources on two nodes",ha="center",fontsize=8)
    save(fig,output,"catalog-comparison")
    return summary


def flightcontrol(p2, p3, output):
    first, second = load(p2/"run.json"), load(p3/"run.json")
    if first["seed"] != second["seed"] or first["metadata"]["grader_sha256"] != second["metadata"]["grader_sha256"]:
        raise ValueError("paired Flight Control runs have different seed or grader")
    if first["metadata"].get("client") != second["metadata"].get("client"):
        raise ValueError("paired Flight Control runs have different client environments")
    results = [[load(root/f"test-{n}.json") for n in (2,3,4,5)] for root in (p2,p3)]
    fig, ax = plt.subplots(figsize=(8,4))
    positions = list(range(4))
    for offset, series, label, color in [(-.18,results[0],"Project 2","#3767a6"),(.18,results[1],"Project 3","#c46e27")]:
        bars=ax.bar([x+offset for x in positions],[r["score"] for r in series],.36,label=label,color=color)
        ax.bar_label(bars,fmt="%.2f",padding=3)
    ax.set_xticks(positions,["2: Rush","3: Last seat","4: Restart","5: Audit"])
    ax.set_ylabel("Flight Control score")
    ax.set_ylim(0,1.18)
    ax.legend(loc="upper center",ncol=2)
    ax.set_title(f"Project 2 vs. Project 3: same grader, seed {first['seed']}")
    ax.spines[["top","right"]].set_visible(False)
    save(fig,output,"flightcontrol-scores")
    if not all("steps" in series[0] for series in results):
        return dict(seed=first["seed"], p2_scores=[r["score"] for r in results[0]],
                p3_scores=[r["score"] for r in results[1]],
                rush_steps="not available: test 2 stopped at the 15-minute limit")
    fig, axes = plt.subplots(1,2,figsize=(10,4))
    for series,label,color in [(results[0][0],"Project 2","#3767a6"),(results[1][0],"Project 3","#c46e27")]:
        steps=series["steps"]
        rates=[step["rate"] for step in steps]
        axes[0].plot(rates,[100*step["correct"] for step in steps],"o-",label=label,color=color)
        axes[1].plot(rates,[step["p95_server_ms"] for step in steps],"o-",label=label,color=color)
    axes[0].axhline(95,color="gray",linestyle="--",linewidth=1,label="95% threshold")
    axes[0].set_ylabel("Correct travelers (%)")
    axes[0].set_ylim(0,105)
    axes[1].axhline(500,color="gray",linestyle="--",linewidth=1,label="500 ms threshold")
    axes[1].set_ylabel("p95 cumulative server time (ms)")
    for ax in axes:
        ax.set_xlabel("Offered travelers per second")
        ax.legend(fontsize=8)
        ax.spines[["top","right"]].set_visible(False)
    fig.suptitle("Rush load test: correctness and latency")
    fig.text(.5,-.03,"Latency includes correct travelers only; timeouts are reflected in correctness. Deployment resources differ.",ha="center",fontsize=8)
    save(fig,output,"flightcontrol-load")
    return dict(seed=first["seed"], p2_scores=[r["score"] for r in results[0]],p3_scores=[r["score"] for r in results[1]])


def recovery(path, output):
    inputs=sorted(path.glob("trial-*/recovery.json"))
    if not inputs:
        raise ValueError("no recovery trials found")
    rows=[load(p) for p in inputs]
    if any(not row["passed"] or row["recovery_seconds"] is None for row in rows):
        raise ValueError("recovery evidence contains failed trials; review them before producing a success chart")
    fig,ax=plt.subplots(figsize=(7,4))
    bars=ax.bar([f"Trial {i+1}" for i in range(len(rows))],[r["recovery_seconds"] for r in rows],color="#3767a6")
    ax.bar_label(bars,fmt="%.2f s",padding=4)
    ax.set_ylabel("Recovery time (seconds)")
    ax.set_ylim(0,max(r["recovery_seconds"] for r in rows)*1.3)
    ax.set_title("Synchronous booking database: primary failure recovery")
    ax.spines[["top","right"]].set_visible(False)
    fig.text(.5,-.02,"SIGKILL command start → first new acknowledged booking through the promoted standby",ha="center",fontsize=8)
    save(fig,output,"booking-recovery")
    return [dict(project=r["project"],recovery_seconds=r["recovery_seconds"],
                 acknowledged=r["reconciliation"]["acknowledged_unique"],
                 lost=len(r["reconciliation"]["lost_confirmed"])) for r in rows]


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog",type=Path)
    parser.add_argument("--p2",type=Path)
    parser.add_argument("--p3",type=Path)
    parser.add_argument("--recovery",type=Path)
    parser.add_argument("--output",type=Path,default=Path("docs/figures"))
    args=parser.parse_args()
    if bool(args.p2)!=bool(args.p3):
        parser.error("provide both --p2 and --p3")
    args.output.mkdir(parents=True,exist_ok=True)
    matplotlib.rcParams["svg.fonttype"]="none"
    summary={}
    if args.catalog: summary["catalog"]=catalog(args.catalog,args.output)
    if args.p2: summary["flightcontrol"]=flightcontrol(args.p2,args.p3,args.output)
    if args.recovery: summary["recovery"]=recovery(args.recovery,args.output)
    (args.output/"metrics.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps(summary,indent=2))
