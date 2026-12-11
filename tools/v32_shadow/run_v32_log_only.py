"""V3.2 Log Only release runner. Use only on a physically isolated bench.
Processes native recorded RLOGs; no live IPC, vehicle controls or audio.
"""
import argparse
import json
import re
import shutil
from collections import Counter
from datetime import datetime
from pathlib import Path

def summarize(path):
    counts = Counter()
    mode = Counter()
    end = None
    for line in path.open(encoding="utf-8"):
        row = json.loads(line)
        event = row["event"]
        counts[event] += 1
        if event == "SUMMARY":
            end = row
        if event == "DECEL_ONSET_REVIEW":
            car = row.get("car") or {}
            mode["ACC_ENABLED" if car.get("acc_enabled") is True else
                 "ACC_DISABLED" if car.get("acc_enabled") is False else "UNKNOWN"] += 1
    if end is None:
        raise ValueError("Missing terminal summary")
    return dict(scope="RECORDED_LOG_ONLY", segments=end["segments"],
                segment_errors=end["errors"], event_counts=dict(counts),
                decel_onset_by_acc_state=dict(mode),
                decel_ends=counts["DECEL_END_REVIEW"],
                saved_speed_reached_observed=counts["OBSERVED_SAVED_SPEED_REACHED"],
                map_status=end["map_status"],
                limitations=["Saved speed reached does not establish automatic recovery.",
                             "Lead change is not confirmed cut-in.",
                             "No live detection or firmware installation."])

def latest_route(root):
    groups = {}
    for p in root.glob("*/rlog.zst"):
        m = re.fullmatch(r"([0-9a-f]+--[0-9a-f]+)--([0-9]+)",p.parent.name)
        if m:
            groups.setdefault(m[1],[]).append(p)
    if not groups:
        raise ValueError("No local RLOG")
    route = max(groups,key=lambda k:max(p.stat().st_mtime_ns for p in groups[k]))
    paths = groups[route]
    if any(list(p.parent.glob("*.lock")) for p in paths):
        raise ValueError("Latest route still locked; close recording before review")
    return route

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--timeline",type=Path,help="Summarize an existing timeline")
    p.add_argument("--root",type=Path,default=Path("/data/media/0/realdata"))
    p.add_argument("--output-dir",type=Path,default=Path("/data/media/0"))
    p.add_argument("--bench",action="store_true",help="Confirm device physically isolated from vehicle")
    a=p.parse_args()
    if a.timeline:
        print(json.dumps(summarize(a.timeline),indent=2))
        return
    if not a.bench:
        p.error("Run on an isolated bench only; requires --bench")
    if shutil.disk_usage(a.output_dir).free < 500_000_000:
        p.error("Insufficient free storage for report")
    from timeline_review import run
    route=latest_route(a.root)
    stamp=datetime.now().strftime("%Y%m%d_%H%M%S")
    out=a.output_dir / ("V32_TIMELINE_"+route+"_"+stamp+".jsonl")
    run(a.root,route,out)
    result=summarize(out)
    summary=out.with_suffix(".summary.json")
    with summary.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps(result,indent=2))
    print("TIMELINE:",out,"SUMMARY:",summary)

if __name__=="__main__":
    main()
