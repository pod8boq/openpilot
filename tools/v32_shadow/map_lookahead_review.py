"""Offline map look-ahead evidence, not a driving feature.

The caller supplies a previously matched route polyline and annotated curve
point. No live GPS, network, camera control, alerts, or vehicle IPC. The marker
is for retrospective review only; it never enables or disables detection.
"""
import argparse
import json
import math
from pathlib import Path

def point(p):
    return (isinstance(p, (list, tuple)) and len(p) == 2
            and all(type(v) in (int, float) and math.isfinite(v) for v in p)
            and abs(p[0]) <= 90 and abs(p[1]) <= 180)

def distance(a, b):
    lat1, lat2 = map(math.radians, (a[0], b[0]))
    dl = math.radians(b[1] - a[1])
    dp = lat2 - lat1
    h = math.sin(dp / 2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin(dl / 2)**2
    return 6371008.8 * 2 * math.asin(math.sqrt(max(0, min(1, h))))

def review(row):
    result = {"mode": "OFFLINE_REVIEW", "status": "SKIPPED",
              "map_marker": False, "camera_review": "INDEPENDENT",
              "distance_m": None, "eta_s_constant_speed": None}
    def skip(reason):
        return dict(result, reason=reason)
    if row.get("internet_state") == "disconnected":
        return skip("INTERNET_DISCONNECTED")
    if row.get("fetch_status") != "ok":
        return skip("MAP_UNAVAILABLE_OR_TIMEOUT")
    if row.get("route_match_reported") is not True or row.get("fresh") is not True:
        return skip("ROUTE_NOT_ESTABLISHED")
    route = row.get("route")
    start, end = row.get("matched_point_index"), row.get("curve_point_index")
    if not isinstance(route, list) or not 2 <= len(route) <= 100000:
        return skip("INVALID_ROUTE")
    if type(start) is not int or type(end) is not int or not 0 <= start < end < len(route):
        return skip("CURVE_NOT_AHEAD_OR_UNKNOWN")
    points = route[start:end+1]
    if not all(point(p) for p in points):
        return skip("INVALID_COORDINATES")
    # Distance along the supplied polyline, not straight-line distance.
    # The start point is an externally annotated match, not a GPS fix.
    d = sum(distance(a,b) for a,b in zip(points, points[1:]))
    if d <= 0:
        return skip("INVALID_DISTANCE")
    v = row.get("observed_speed_mps")
    eta = d / v if type(v) in (int,float) and math.isfinite(v) and v >= 0.1 else None
    return dict(result, status="MAP_EVIDENCE_RECORDED",
                reason="ANNOTATED_CURVE_AHEAD", map_marker=True,
                distance_m=round(d, 1),
                eta_s_constant_speed=round(eta, 1) if eta is not None and math.isfinite(eta) else None)

def selftest():
    row = dict(internet_state="connected", fetch_status="ok", route_match_reported=True,
               fresh=True, route=[[13.7,100.6],[13.701,100.6],[13.701,100.601]],
               matched_point_index=0, curve_point_index=2, observed_speed_mps=10)
    r = review(row)
    assert r["map_marker"] and 200 < r["distance_m"] < 230
    assert 20 < r["eta_s_constant_speed"] < 23
    for patch in ({"internet_state":"disconnected"},{"fetch_status":"timeout"},
                  {"route_match_reported":False},{"fresh":False},{"curve_point_index":0},
                  {"route":[[0,0],[91,0],[0,1]]}):
        s = review(dict(row, **patch))
        assert not s["map_marker"] and s["camera_review"] == "INDEPENDENT"
    assert review(dict(row, observed_speed_mps=0))["eta_s_constant_speed"] is None
    print("PASS: offline map evidence checks")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--selftest",action="store_true")
    p.add_argument("--input",type=Path)
    a=p.parse_args()
    if a.selftest and a.input is None:
        selftest()
    elif a.input and not a.selftest:
        with a.input.open(encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    row=json.loads(line)
                    if not isinstance(row,dict):
                        raise ValueError("Expected JSON object")
                    print(json.dumps(review(row),allow_nan=False))
    else:
        p.error("select --selftest or --input")

if __name__ == "__main__":
    main()
