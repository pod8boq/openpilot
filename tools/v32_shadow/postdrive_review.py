"""Post-drive report runner for copied local RLOGs, outside vehicle runtime.

Uses the existing V3.2 replay report. Does not install firmware, start services,
subscribe to live messages, request routes or send vehicle commands.
"""
import argparse
import json
import os
import re
import tempfile
from pathlib import Path

REVISION = "8fcdc2393505409c1a1f58f7b221f63058e1b1d5"
SEGMENT = re.compile(r"(?P<route>[0-9a-f]+--[0-9a-f]+)--(?P<index>[0-9]+)")

def discover(root):
    groups = {}
    for folder in root.iterdir():
        match = SEGMENT.fullmatch(folder.name)
        if not match or not folder.is_dir() or folder.is_symlink():
            continue
        route = match["route"]
        group = groups.setdefault(route, {"segments": [], "incomplete": False})
        log = folder / "rlog.zst"
        if any(folder.glob("*.lock")) or not log.is_file() or log.is_symlink():
            group["incomplete"] = True
            continue
        group["segments"].append((int(match["index"]), log.stat().st_mtime_ns, log.stat().st_size))
    return groups

def choose(groups, requested=None):
    eligible = {}
    for route, group in groups.items():
        segs = sorted(group["segments"])
        if group["incomplete"] or not segs or any(s[2] <= 0 for s in segs):
            continue
        if [s[0] for s in segs] != list(range(len(segs))):
            continue
        eligible[route] = max(s[1] for s in segs)
    if requested is not None:
        if requested not in eligible:
            raise ValueError("Requested route has missing, locked or non-contiguous local segments")
        return requested
    if not eligible:
        raise ValueError("No eligible copied route")
    return max(eligible, key=lambda route: (eligible[route], route))

def run(root, outdir, requested=None, annotations=None):
    from replay_report import replay
    root = root.resolve(strict=True)
    outdir = outdir.resolve(strict=True)
    for protected in (Path("/data/openpilot"), Path("/data/media/0/realdata")):
        if root == protected or protected in root.parents or outdir == protected or protected in outdir.parents:
            raise ValueError("Use copied logs and a separate report directory")
    groups = discover(root)
    route = choose(groups, requested)
    out = outdir / ("V32_POSTDRIVE_" + route + ".json")
    if out.exists():
        raise FileExistsError(out)
    result = replay(root, route, annotations)
    if discover(root).get(route) != groups[route]:
        raise RuntimeError("Input files changed during review")
    result["review_source_revision"] = REVISION
    result["report_status"] = ("PARTIAL" if result["segment_errors"] or result["segment_gaps"] or
                               result["segments_attempted"] != len(groups[route]["segments"])
                               else "LOCAL_REPLAY_COMPLETE")
    result["scope"] = "COPIED_LOG_RESEARCH_ONLY"
    result["route_completeness"] = "AVAILABLE_LOCAL_SEGMENTS_ONLY"
    fd, temp = tempfile.mkstemp(prefix=".v32-report-", dir=outdir)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(result,f,indent=2,allow_nan=False)
            f.write("\n")
        os.link(temp,out)
    finally:
        os.unlink(temp)
    return out,result["report_status"]

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",required=True,type=Path,help="Directory of copied RLOG segment folders")
    p.add_argument("--output-dir",required=True,type=Path)
    p.add_argument("--route",help="Optional exact copied route prefix")
    p.add_argument("--annotations",type=Path)
    a = p.parse_args()
    out,status = run(a.root,a.output_dir,a.route,a.annotations)
    print("REPORT:",out)
    print("STATUS:",status)

if __name__ == "__main__":
    main()
