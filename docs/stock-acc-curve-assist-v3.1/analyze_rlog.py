"""Read-only offline baseline summary. Run from the matching openpilot checkout."""
import argparse
import json
import math
from statistics import median
from pathlib import Path
from collections import Counter

def stats(values):
  values = sorted(v for v in values if math.isfinite(v))
  if not values:
    return {"n": 0}
  return {"n": len(values), "min": values[0], "median": median(values),
          "p95": values[math.ceil(.95*len(values))-1], "max": values[-1]}

def summarize(events):
  counts = Counter()
  speeds, accel, curvature, set_speeds = [], [], [], []
  configs = set()
  covered = moving = distance = 0.0
  previous = None
  pedal_previous = None
  for e in events:
    kind = e.which()
    if not e.valid:
      counts["invalid_" + kind] += 1
      if kind == "carState":
        previous = pedal_previous = None
      continue
    if kind == "carParams":
      p = e.carParams
      configs.add((str(p.carFingerprint), bool(p.openpilotLongitudinalControl), bool(p.pcmCruise), bool(p.passive)))
    elif kind == "carState":
      s = e.carState
      t = e.logMonoTime / 1e9
      v, a = float(s.vEgo), float(s.aEgo)
      if not s.canValid or s.canTimeout or not math.isfinite(v) or v < 0:
        counts["rejected_carState"] += 1
        previous = pedal_previous = None
        continue
      counts["carState"] += 1
      speeds.append(v * 3.6)
      if math.isfinite(a):
        accel.append(a)
      if s.cruiseState.enabled:
        counts["acc_enabled_samples"] += 1
        q = float(s.cruiseState.speed)
        if math.isfinite(q) and q >= 0:
          set_speeds.append(q * 3.6)
      for name in ("stockAeb", "stockFcw", "accFaulted", "steeringPressed"):
        if getattr(s, name):
          counts[name + "_samples"] += 1
      pedal = bool(s.brakePressed)
      if previous is not None:
        pt, pv = previous
        dt = t - pt
        if 0 < dt <= .25:
          covered += dt
          moving += dt if (v + pv) / 2 > .5 else 0
          distance += (v + pv) / 2 * dt / 1000
          if pedal and pedal_previous is False:
            counts["brake_rising_edges"] += 1
        else:
          counts["time_gaps_or_reorder"] += 1
      previous, pedal_previous = (t, v), pedal
    elif kind == "controlsState":
      c = float(e.controlsState.curvature)
      if math.isfinite(c):
        curvature.append(abs(c))
    elif kind == "selfdriveState":
      counts["selfdrive_samples"] += 1
      if e.selfdriveState.active:
        counts["selfdrive_active_samples"] += 1
  return {"counts": dict(counts), "configs": sorted(configs),
          "covered_seconds": covered, "moving_seconds": moving,
          "estimated_distance_km": distance, "speed_kmh": stats(speeds),
          "accel_m_s2": stats(accel), "acc_set_speed_kmh": stats(set_speeds),
          "abs_estimated_curvature_per_m": stats(curvature)}

def main():
  p = argparse.ArgumentParser(description=__doc__)
  p.add_argument("logs", nargs="+", type=Path)
  args = p.parse_args()
  files = [x.resolve(strict=True) for x in args.logs]
  if len(set(files)) != len(files):
    p.error("Duplicate paths")
  if any(not x.is_file() or not x.name.endswith(("rlog", "rlog.zst", "rlog.bz2")) for x in files):
    p.error("Use existing local rlog files only")
  from openpilot.tools.lib.logreader import LogReader
  results = []
  for i, path in enumerate(files, 1):
    try:
      results.append({"segment_index": i, **summarize(LogReader(str(path)))})
    except Exception as exc:
      results.append({"segment_index": i, "error_type": type(exc).__name__})
  print(json.dumps({"mode": "offline_observation_only", "segments": results}, indent=2, allow_nan=False))
  return int(any("error_type" in s for s in results))

if __name__ == "__main__":
  raise SystemExit(main())
