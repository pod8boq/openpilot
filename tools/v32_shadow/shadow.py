"""V3.2 research sidecar: offline replay only, no vehicle IPC or controls."""
import argparse
import json
import math
import struct
import wave
from pathlib import Path
from collections import deque

BASE = "71c2e073101f2d6b172cb0f905bf42894df0ff51"
MEMORY_SECONDS = 60
MIN_SPEED_KPH = 30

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
        self.history = deque()
        self.snapshot = None

    def snapshot_history(self):
        # Export at roughly 1 Hz for review, plus the last observed sample.
        selected = []
        for sample in self.history:
            if not selected or sample[0] - selected[-1][0] >= 1:
                selected.append(sample)
        if self.history and selected[-1] != self.history[-1]:
            selected.append(self.history[-1])
        return [{"mono_s": t, "speed_kph": v, "set_kph": target}
                for t, v, target in selected]

    def step(self, t, speed, accel, acc, target, valid=True, pedal=False):
        if not valid or not all(math.isfinite(v) for v in (t, speed, accel, target)) or speed < -0.5:
            self.reset()
            return ["DATA_INVALID"]
        events = []
        self.snapshot = None
        if self.last is not None and (t <= self.last or t - self.last > 0.5):
            self.reset()
            events.append("HISTORY_RESET_GAP")
        self.last = t
        if not acc or pedal or not 0 < target <= 200:
            if self.start is not None:
                events.append("HISTORY_RESET")
            self.start = self.set_speed = None
            self.ready = self.stopped = self.hard = False
            self.history.clear()
            return events
        if self.start is None or abs(target - self.set_speed) > 0.5:
            if self.start is not None:
                events.append("SET_SPEED_CHANGED")
            self.start, self.set_speed = t, target
            self.ready = False
            self.history.clear()
        if speed > MIN_SPEED_KPH / 3.6:
            self.history.append((t, speed * 3.6, target))
            # Keep one boundary sample for continuity across the 60s window.
            while len(self.history) > 1 and self.history[1][0] <= t - MEMORY_SECONDS:
                self.history.popleft()
            if not self.ready and t - self.history[0][0] >= MEMORY_SECONDS:
                self.ready = True
                self.snapshot = self.snapshot_history()
                events.append("MEMORY_READY")
        else:
            if self.ready:
                self.snapshot = self.snapshot_history()
                events.append("MEMORY_PAUSED_LOW_SPEED")
            self.history.clear()
            self.ready = False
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
    # Exactly 30 and below must not accumulate memory.
    for i in range(601):
        assert "MEMORY_READY" not in o.step(i/10, 30/3.6, 0, True, 100)
    assert not o.history and not o.ready
    # 60 continuous seconds strictly above 30 km/h.
    for i in range(600):
        assert "MEMORY_READY" not in o.step(60.1+i/10, 31/3.6, 0, True, 100)
    assert "MEMORY_READY" in o.step(120.100001, 31/3.6, 0, True, 100)
    assert o.ready and len(o.snapshot) >= 60
    assert "MEMORY_READY" not in o.step(120.2, 31/3.6, 0, True, 100)
    assert "MEMORY_PAUSED_LOW_SPEED" in o.step(120.3, 30/3.6, 0, True, 100)
    assert not o.ready and not o.history and o.snapshot
    assert "MEMORY_READY" not in o.step(120.4, 40/3.6, 0, True, 100)
    assert "SET_SPEED_CHANGED" in o.step(120.5, 40/3.6, 0, True, 80)
    assert not o.ready and len(o.history) == 1
    assert "HISTORY_RESET_GAP" in o.step(121.5, 40/3.6, 0, True, 80)
    assert not o.ready and len(o.history) == 1
    assert "HISTORY_RESET" in o.step(121.6, 40/3.6, 0, True, 80, pedal=True)
    assert not o.history and o.start is None
    assert o.step(121.7, 1, 0, True, 80, valid=False) == ["DATA_INVALID"]
    assert o.last is None and not o.history
    o.step(0, 0, 0, True, 100)
    assert "LAUNCH_REVIEW" in o.step(.1, 1.1, 1, True, 100)
    assert "DECEL_REVIEW" in o.step(.2, 1.1, -2.1, True, 100)
    assert "DECEL_REVIEW" not in o.step(.3, 1, -2.2, True, 100)
    print("PASS: 60s memory, strict >30 km/h, low-speed pause, snapshot, target change, gap, pedal, invalid data, launch, decel")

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
                           "set_kph": target, "memory_ready": o.ready}
                    if e in ("MEMORY_READY", "MEMORY_PAUSED_LOW_SPEED"):
                        row["history_seconds"] = MEMORY_SECONDS
                        row["history_min_speed_kph"] = MIN_SPEED_KPH
                        row["history"] = o.snapshot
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
