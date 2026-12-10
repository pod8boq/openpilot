"""Extract recorded motion and vision-model evidence from LOCAL RLOG files.
Research only; no live subscriptions, warnings, routing requests or actuation.
Run on an offline workstation with the matching openpilot LogReader runtime.
"""
import argparse
import json
import math
from pathlib import Path

def finite(value):
    value = float(value)
    return value if math.isfinite(value) else None

def series(data):
    return {key: [finite(x) for x in getattr(data, key)] for key in ("t", "x", "y", "z")}

def export(paths, output):
    from openpilot.tools.lib.logreader import LogReader
    paths = list(paths)
    if not paths or any(p.name != "rlog.zst" or not p.is_file() for p in paths):
        raise ValueError("Expected existing local rlog.zst files")
    count = 0
    with output.open("x", encoding="utf-8") as out:
        for path in paths:
            segment = path.parent.name
            route_id = segment.rsplit("--", 1)[0]
            previous = None
            for msg in LogReader.from_bytes(path.read_bytes()):
                kind = msg.which()
                if kind not in ("carState", "modelV2"):
                    continue
                row = dict(mode="OFFLINE_REVIEW", run_id=route_id,
                           segment=segment, mono_s=msg.logMonoTime / 1e9,
                           source=kind, valid=bool(msg.valid))
                if kind == "carState":
                    c = msg.carState
                    valid = bool(msg.valid and c.canValid and not c.canTimeout)
                    speed, accel = finite(c.vEgo), finite(c.aEgo)
                    valid = valid and speed is not None and accel is not None and speed >= 0
                    jerk = None
                    if valid and previous is not None:
                        dt = row["mono_s"] - previous[0]
                        if 0 < dt <= 0.5:
                            jerk = finite((accel - previous[1]) / dt)
                    previous = (row["mono_s"], accel) if valid else None
                    row.update(valid=valid, speed_mps=speed if valid else None,
                               speed_kph=speed * 3.6 if valid else None,
                               accel_mps2=accel if valid else None,
                               raw_jerk_mps3=jerk, cruise_enabled=bool(c.cruiseState.enabled),
                               brake_pressed=bool(c.brakePressed), gas_pressed=bool(c.gasPressed))
                elif msg.valid:
                    m = msg.modelV2
                    # Preserve raw model predictions, not a claim that a curve was detected.
                    row.update(frame_id=int(m.frameId),
                               model_position=series(m.position),
                               model_orientation=series(m.orientation),
                               model_orientation_rate=series(m.orientationRate))
                out.write(json.dumps(row, allow_nan=False) + "\n")
                count += 1
    return count

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("rlogs", nargs="+", type=Path)
    args = parser.parse_args()
    print("Exported records:", export(args.rlogs, args.output))

if __name__ == "__main__":
    main()
