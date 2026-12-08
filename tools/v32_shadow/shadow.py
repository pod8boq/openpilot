"""V3.2 research sidecar: offline replay only, no vehicle IPC or controls."""
import argparse
import json
import math
import struct
import wave
from pathlib import Path

BASE = "71c2e073101f2d6b172cb0f905bf42894df0ff51"

class Observer:
    def __init__(self):
        self.reset()

    def reset(self):
        self.last = None
        self.start = None
        self.set_speed = None
        self.ready = False
        self.stopped = False
        self.hard = False

    def step(self, t, speed, accel, acc, target, valid=True, pedal=False):
        if not valid or not all(math.isfinite(v) for v in (t, speed, accel, target)) or speed < -0.5:
            self.reset()
            return ["DATA_INVALID"]
        events = []
        if self.last is not None and (t <= self.last or t - self.last > 0.5):
            self.reset()
            events.append("HISTORY_RESET_GAP")
        self.last = t
        if not acc or pedal or not 0 < target <= 200:
            if self.start is not None:
                events.append("HISTORY_RESET")
            self.start = self.set_speed = None
            self.ready = self.stopped = self.hard = False
            return events
        if self.start is None or abs(target - self.set_speed) > 0.5:
            if self.start is not None:
                events.append("SET_SPEED_CHANGED")
            self.start, self.set_speed = t, target
            self.ready = False
        if not self.ready and t - self.start >= 120:
            self.ready = True
            events.append("MEMORY_READY")
        if accel <= -2.0 and not self.hard:
            events.append("DECEL_REVIEW")
            self.hard = True
        elif accel > -1.5:
            self.hard = False
        if speed <= 0.2:
            self.stopped = True
        elif speed >= 1.0 and self.stopped:
            self.stopped = False
            events.append("LAUNCH_REVIEW")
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
    assert o.step(0, 0, 0, True, 100) == []
    for i in range(1, 1200):
        assert "MEMORY_READY" not in o.step(i/10, 0, 0, True, 100)
    assert "MEMORY_READY" in o.step(120, 0, 0, True, 100)
    assert o.ready
    assert "LAUNCH_REVIEW" in o.step(120.1, 1.1, 1.0, True, 100)
    assert "DECEL_REVIEW" in o.step(120.2, 1.1, -2.1, True, 100)
    assert "DECEL_REVIEW" not in o.step(120.3, 1, -2.2, True, 100)
    assert "SET_SPEED_CHANGED" in o.step(120.4, 1, 0, True, 80)
    assert not o.ready
    assert "HISTORY_RESET_GAP" in o.step(121.5, 1, 0, True, 80)
    assert not o.ready
    assert "HISTORY_RESET" in o.step(121.6, 1, 0, True, 80, pedal=True)
    assert o.start is None
    assert o.step(121.7, 1, 0, True, 80, valid=False) == ["DATA_INVALID"]
    assert o.last is None
    print("PASS: memory threshold, launch, decel, duplicate suppression, target change, gap, pedal, invalid data")

def replay(paths, output):
    from openpilot.tools.lib.logreader import LogReader
    o = Observer()
    last_route = None
    count = 0
    with output.open("x", encoding="utf-8") as out:
        for p in paths:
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
                           "set_kph": target, "memory_ready": o.ready}
                    # Invalid values are not exported as JSON NaN.
                    row = {k: (None if isinstance(v, float) and not math.isfinite(v) else v) for k,v in row.items()}
                    out.write(json.dumps(row, allow_nan=False)+"\n")
                    count += 1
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
