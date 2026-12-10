"""Unified V3.2 replay report from local completed RLOG segments.
Read-only research; no vehicle IPC, alerts, network requests or control.
Map/camera pairing is optional and requires independently annotated observations.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
from shadow import Observer
from curve_pair_review import audit
from vision_evidence import path_evidence

TOPICS = ("deviceState", "carState", "modelV2", "gpsLocation", "gpsLocationExternal",
          "navRouteDEPRECATED", "navInstructionDEPRECATED")

def valid_number(v):
    return math.isfinite(float(v))

def replay(root, route, annotations=None):
    from openpilot.tools.lib.logreader import LogReader
    paths = []
    for p in root.glob(route + "--*/rlog.zst"):
        suffix = p.parent.name.rsplit("--", 1)[-1]
        if suffix.isdigit() and p.is_file() and not list(p.parent.glob("*.lock")):
            paths.append((int(suffix), p))
    paths.sort()
    if not paths:
        raise SystemExit("NO COMPLETED LOCAL RLOGS")
    counts, valid_counts, events, net = Counter(), Counter(), Counter(), Counter()
    errors, gaps, onset_examples = [], [], []
    observer = Observer()
    prior_segment = None
    camera_path_samples = gps_fixes = 0
    speed_min = speed_max = None
    geometry_count = 0
    geometry_with_speed = 0
    latest_car = None
    geometry_examples = []
    for segment, path in paths:
        if prior_segment is not None and segment != prior_segment + 1:
            gaps.append([prior_segment, segment])
            observer.reset()
        prior_segment = segment
        latest_car = None
        print("Replay", segment, flush=True)
        try:
            for msg in LogReader.from_bytes(path.read_bytes()):
                kind = msg.which()
                if kind not in TOPICS:
                    continue
                counts[kind] += 1
                if not msg.valid:
                    if kind == "carState":
                        observer.reset()
                        latest_car = None
                    continue
                data = getattr(msg, kind)
                if kind == "carState":
                    speed, accel = float(data.vEgo), float(data.aEgo)
                    target = float(data.cruiseState.speed) * 3.6
                    ok = bool(data.canValid and not data.canTimeout and
                              all(valid_number(x) for x in (speed, accel, target)) and speed >= 0)
                    if not ok:
                        observer.reset()
                        latest_car = None
                        continue
                    kph = speed * 3.6
                    latest_car = (msg.logMonoTime / 1e9, kph, accel)
                    speed_min = kph if speed_min is None else min(speed_min, kph)
                    speed_max = kph if speed_max is None else max(speed_max, kph)
                    for event in observer.step(msg.logMonoTime / 1e9, speed, accel,
                                               bool(data.cruiseState.enabled), target, True,
                                               bool(data.brakePressed or data.gasPressed)):
                        events[event] += 1
                        if event == "DECEL_ONSET_REVIEW" and len(onset_examples) < 30:
                            onset_examples.append(dict(segment=segment, **observer.snapshot))
                elif kind == "modelV2":
                    x, y = list(data.position.x), list(data.position.y)
                    if len(x) == len(y) and len(x) >= 3 and all(valid_number(v) for v in x+y):
                        camera_path_samples += 1
                        evidence = path_evidence(x,y)
                        if evidence is not None:
                            geometry_count += 1
                            t = msg.logMonoTime / 1e9
                            car = latest_car if latest_car and 0 <= t-latest_car[0] <= .2 else None
                            if car is not None:
                                geometry_with_speed += 1
                            if len(geometry_examples) < 30:
                                geometry_examples.append(dict(evidence, segment=segment, mono_s=t,
                                    speed_kph=car[1] if car else None, accel_mps2=car[2] if car else None,
                                    motion_age_s=t-car[0] if car else None))
                elif kind in ("gpsLocation", "gpsLocationExternal"):
                    if data.hasFix and valid_number(data.horizontalAccuracy):
                        gps_fixes += 1
                elif kind == "deviceState":
                    net[str(data.networkType)] += 1
                valid_counts[kind] += 1
        except Exception as e:
            errors.append({"segment":segment,"error_type":type(e).__name__})
            observer.reset()
    pair_report = None
    if annotations is not None:
        with annotations.open() as f:
            pair_report = audit(json.loads(line) for line in f if line.strip())
    return {"mode":"OFFLINE_REVIEW","segments_attempted":len(paths),
            "segment_errors":errors,"segment_gaps":gaps,
            "messages":dict(counts),"valid_messages":dict(valid_counts),
            "camera_path_samples":camera_path_samples,"gps_fix_messages":gps_fixes,
            "geometry_samples":geometry_count,"geometry_with_fresh_motion":geometry_with_speed,
            "geometry_examples":geometry_examples,
            "network_types":dict(net),"internet_reachability":"NOT_TESTED",
            "actual_speed_range_kph":[speed_min,speed_max],
            "observer_events":dict(events),"decel_onset_examples":onset_examples,
            "map_pair_status":"ANNOTATIONS_REVIEWED" if pair_report is not None else "SKIPPED_NO_ANNOTATIONS",
            "map_camera_report":pair_report,
            "limitations":["Camera path availability is not curve detection accuracy.",
                           "Observed deceleration is not proof of automatic braking.",
                           "No live routing, no control, no flash validation."]}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--route",required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--annotations",type=Path)
    a=p.parse_args()
    if not a.route or any(c not in "0123456789abcdef-" for c in a.route):
        p.error("expected local route prefix")
    if a.output.exists():
        p.error("output already exists")
    result=replay(a.root,a.route,a.annotations)
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,allow_nan=False)
    print(json.dumps({k:v for k,v in result.items() if k not in ("decel_onset_examples","map_camera_report","geometry_examples")},indent=2))
    print("REPORT:",a.output)

if __name__=="__main__":
    main()
