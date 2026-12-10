"""V3.2 research sidecar: offline replay only, no vehicle IPC or controls."""
import argparse
import json
import math
import struct
import wave
from pathlib import Path

BASE = "71c2e073101f2d6b172cb0f905bf42894df0ff51"

class Observer:
    """Observe deceleration episodes in recorded data, never command a vehicle."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.last = None
        self.previous_target = None
        self.snapshot = None
        self.decelerating = False
        self.stopped = False

    def step(self, t, speed, accel, acc, target, valid=True, pedal=False):
        if not valid or not all(math.isfinite(v) for v in (t, speed, accel, target)) or speed < -0.5:
            self.reset()
            return ["DATA_INVALID"]
        events = []
        if self.last is not None and (t <= self.last or t - self.last > 0.5):
            self.reset()
            events.append("DATA_GAP")
        self.last = t
        current_target = target if acc and not pedal and 0 < target <= 200 else None
        if accel <= -0.5 and not self.decelerating:
            self.decelerating = True
            # Latest observed ACC set speed immediately before onset; no 60s history.
            # If not available, preserve the missing value rather than invent a target.
            self.snapshot = {
                "onset_mono_s": t,
                "onset_actual_speed_kph": max(0.0, speed * 3.6),
                "pre_onset_acc_set_kph": self.previous_target,
                "current_acc_set_kph": current_target,
                "pedal_at_onset": bool(pedal),
            }
            events.append("DECEL_ONSET_REVIEW")
        elif self.decelerating and accel > -0.2:
            self.decelerating = False
            events.append("DECEL_END_REVIEW")
        if speed <= 0.2:
            self.stopped = True
        elif speed >= 1.0 and self.stopped:
            self.stopped = False
            events.append("LAUNCH_REVIEW")
        self.previous_target = current_target
        return events

def tone(path):
    # Distinct research notification, not a native collision warning.
    rate, duration = 16000, 0.18
    with wave.open(str(path), "wb") as w:
        w.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        data = bytearray()
        for i in range(int(rate * duration)):
            t = i / rate
            envelope = min(1.0, t / 0.015, (duration - t) / 0.015)
            data.extend(struct.pack("<h", int(2200 * envelope * math.sin(2 * math.pi * 660 * t))))
        w.writeframes(data)

def selftest():
    o = Observer()
    assert o.step(0, 20, 0, True, 100) == []
    assert "DECEL_ONSET_REVIEW" in o.step(.1, 19.8, -.6, True, 100)
    assert o.snapshot["pre_onset_acc_set_kph"] == 100
    assert abs(o.snapshot["onset_actual_speed_kph"] - 71.28) < 1e-6
    assert "DECEL_ONSET_REVIEW" not in o.step(.2, 19, -1, True, 80)
    assert o.snapshot["pre_onset_acc_set_kph"] == 100
    assert "DECEL_END_REVIEW" in o.step(.3, 19, 0, True, 80)
    assert "DECEL_ONSET_REVIEW" in o.step(.4, 18, -.8, False, 0, pedal=True)
    assert o.snapshot["pre_onset_acc_set_kph"] == 80
    assert "DATA_GAP" in o.step(2, 15, -.8, True, 90)
    assert o.snapshot["pre_onset_acc_set_kph"] is None
    assert o.step(2.1, 1, 0, True, 80, valid=False) == ["DATA_INVALID"]
    assert o.snapshot is None
    o.step(0, 0, 0, True, 100)
    assert "LAUNCH_REVIEW" in o.step(.1, 1.1, 1, True, 100)
    print("PASS: observed ACC onset snapshot and event checks")

def replay(paths, output):
    from openpilot.tools.lib.logreader import LogReader
    o = Observer()
    last_route = None
    count = 0
    with output.open("x", encoding="utf-8") as out:
        for index, p in enumerate(paths, 1):
            print(f"Replay segment {index}/{len(paths)}", flush=True)
            # Only local existing RLOG files; no remote route lookup.
            if p.name != "rlog.zst" or not p.is_file():
                raise ValueError("Expected local rlog.zst")
            route = p.parent.name.rsplit("--", 1)[0]
            if last_route != route:
                o.reset()
            last_route = route
            for msg in LogReader.from_bytes(p.read_bytes()):
                if msg.which() != "carState":
                    continue
                c = msg.carState
                t = msg.logMonoTime / 1e9
                target = float(c.cruiseState.speed) * 3.6
                valid = bool(msg.valid and c.canValid and not c.canTimeout)
                events = o.step(t, float(c.vEgo), float(c.aEgo),
                                bool(c.cruiseState.enabled), target,
                                valid, bool(c.brakePressed or c.gasPressed))
                for e in events:
                    row = {"mode": "OFFLINE_REVIEW", "event": e,
                           "mono_s": t, "speed_kph": float(c.vEgo)*3.6,
                           "accel_mps2": float(c.aEgo), "acc": bool(c.cruiseState.enabled),
                           "set_kph": target}
                    if e in ("DECEL_ONSET_REVIEW", "DECEL_END_REVIEW"):
                        row["onset_snapshot"] = o.snapshot
                    # Invalid values are not exported as JSON NaN.
                    row = {k: (None if isinstance(v, float) and not math.isfinite(v) else v) for k,v in row.items()}
                    out.write(json.dumps(row, allow_nan=False)+"\n")
                    count += 1
            out.flush()
    print("Review events:", count, "output:", output)

def main():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest="mode", required=True)
    s.add_parser("selftest")
    a = s.add_parser("bench-tone")
    a.add_argument("output", type=Path)
    r = s.add_parser("replay")
    r.add_argument("--output", type=Path, required=True)
    r.add_argument("rlogs", type=Path, nargs="+")
    args = p.parse_args()
    if args.mode == "selftest":
        selftest()
    elif args.mode == "bench-tone":
        if args.output.exists():
            raise FileExistsError(args.output)
        tone(args.output)
    else:
        replay(args.rlogs, args.output)

if __name__ == "__main__":
    main()
