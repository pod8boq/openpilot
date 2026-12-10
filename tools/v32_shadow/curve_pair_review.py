"""Offline comparison of recorded map and camera curve observations.

Input: JSONL, one observation per record. IDs are assigned during offline
review, not inferred here. No vehicle IPC, live feeds, alerts, or controls.
Camera agreement is not ground truth. Missing observations are not negatives.
"""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path


def audit(records):
    groups = defaultdict(list)
    invalid = 0
    for row in records:
        if not isinstance(row, dict):
            invalid += 1
            continue
        keys = [row.get(k) for k in ("run_id", "route_revision", "curve_id")]
        t = row.get("mono_s")
        if (not all(isinstance(k, str) and k.strip() for k in keys)
                or row.get("source") not in ("map", "camera")
                or type(t) not in (int, float)
                or not math.isfinite(t) or t < 0
                or row.get("direction") not in ("left", "right", "unknown")):
            invalid += 1
            continue
        groups[tuple(keys)].append(row)
    outcomes = Counter()
    details = []
    for (run, revision, curve), rows in sorted(groups.items()):
        m = [r for r in rows if r["source"] == "map"]
        c = [r for r in rows if r["source"] == "camera"]
        item = dict(run_id=run, route_revision=revision, curve_id=curve,
                    map_count=len(m), camera_count=len(c))
        if len(m) > 1 or len(c) > 1:
            status = "DUPLICATE_REVIEW_REQUIRED"
        elif not m or not c:
            status = "MAP_ONLY" if m else "CAMERA_ONLY"
        elif m[0].get("route_match_reported") is not True:
            status = "MAP_ROUTE_UNCONFIRMED"
        elif m[0].get("fresh") is not True or c[0].get("fresh") is not True:
            status = "DATA_UNCONFIRMED"
        else:
            item["map_mono_s"] = m[0]["mono_s"]
            item["camera_mono_s"] = c[0]["mono_s"]
            item["map_lead_seconds"] = c[0]["mono_s"] - m[0]["mono_s"]
            item["map_direction"] = m[0]["direction"]
            item["camera_direction"] = c[0]["direction"]
            if "unknown" in (m[0]["direction"], c[0]["direction"]):
                status = "DIRECTION_UNKNOWN"
            elif m[0]["direction"] == c[0]["direction"]:
                status = "DIRECTION_AGREEMENT"
            else:
                status = "DIRECTION_DISAGREEMENT"
        item["status"] = status
        outcomes[status] += 1
        details.append(item)
    n = outcomes["DIRECTION_AGREEMENT"] + outcomes["DIRECTION_DISAGREEMENT"]
    return dict(mode="OFFLINE_REVIEW", invalid_records=invalid,
                counts=dict(outcomes), comparable_pairs=n,
                direction_agreement_fraction=(outcomes["DIRECTION_AGREEMENT"] / n if n else None),
                pairs=details)


def selftest():
    m = dict(run_id="r", route_revision="v1", curve_id="c", source="map",
             mono_s=10, direction="left", route_match_reported=True, fresh=True)
    c = dict(m, source="camera", mono_s=15)
    cases = [
        ([m, c], "DIRECTION_AGREEMENT"),
        ([m, dict(c, direction="right")], "DIRECTION_DISAGREEMENT"),
        ([m], "MAP_ONLY"),
        ([c], "CAMERA_ONLY"),
        ([m, m, c], "DUPLICATE_REVIEW_REQUIRED"),
        ([dict(m, route_match_reported=False), c], "MAP_ROUTE_UNCONFIRMED"),
        ([dict(m, fresh=False), c], "DATA_UNCONFIRMED"),
        ([m, dict(c, direction="unknown")], "DIRECTION_UNKNOWN"),
    ]
    for rows, status in cases:
        assert audit(rows)["counts"] == {status: 1}
    assert audit([m, c])["pairs"][0]["map_lead_seconds"] == 5
    assert audit([m, dict(c, mono_s=9)])["pairs"][0]["map_lead_seconds"] == -1
    assert audit([m, dict(c, route_revision="v2")])["comparable_pairs"] == 0
    assert audit([dict(m, mono_s=float("nan"))])["invalid_records"] == 1
    print("PASS: 12 offline comparison checks")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--selftest", action="store_true")
    p.add_argument("--input", type=Path)
    a = p.parse_args()
    if a.selftest and a.input is None:
        selftest()
    elif a.input and not a.selftest:
        with a.input.open(encoding="utf-8") as f:
            rows = [json.loads(line) for line in f if line.strip()]
        print(json.dumps(audit(rows), indent=2, allow_nan=False))
    else:
        p.error("select --selftest or --input")


if __name__ == "__main__":
    main()
