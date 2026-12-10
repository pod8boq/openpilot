"""Bounded read-only runtime diagnostic for an isolated comma bench.
Never start vehicle services or use this while driving. No publishers,
network requests, audio playback, configuration writes or control commands.
Stops on onroad state, missing device state or elapsed limit.
"""
import argparse
import json
import math
import time
from pathlib import Path

SERVICES = ["deviceState", "carState", "modelV2", "gpsLocation", "gpsLocationExternal"]
def finite(x):
    x = float(x)
    return x if math.isfinite(x) else None

def capture(output, seconds):
    from openpilot.cereal import messaging
    sm = messaging.SubMaster(SERVICES, frequency=2)
    def fresh(s):
        return bool(sm.seen[s] and sm.valid[s] and 0 <= time.monotonic()-sm.recv_time[s] <= 2)
    begin = time.monotonic()
    samples = 0
    reason = "TIME_LIMIT"
    with output.open("x", encoding="utf-8") as f:
        while time.monotonic()-begin < seconds:
            sm.update(100)
            if not fresh("deviceState"):
                if time.monotonic()-begin >= 3:
                    reason = "DEVICE_STATE_UNAVAILABLE"
                    break
                time.sleep(.1)
                continue
            d = sm["deviceState"]
            if d.started:
                reason = "ONROAD_STOP"
                break
            row = {"mode":"ISOLATED_BENCH_READ_ONLY",
                   "mono_s":time.monotonic(),
                   "network_type":str(d.networkType),
                   "network_reachability":"NOT_TESTED",
                   "sources":{s:fresh(s) for s in SERVICES},
                   "car":None, "vision":None, "gps":None}
            if fresh("carState"):
                c=sm["carState"]
                if c.canValid and not c.canTimeout:
                    row["car"]={"speed_mps":finite(c.vEgo),"accel_mps2":finite(c.aEgo),
                                "stock_acc_set_mps":finite(c.cruiseState.speed),
                                "acc_enabled":bool(c.cruiseState.enabled)}
            if fresh("modelV2"):
                m=sm["modelV2"]
                row["vision"]={"frame_id":int(m.frameId),
                               "predicted_x_m":[finite(x) for x in m.position.x],
                               "predicted_y_m":[finite(y) for y in m.position.y]}
            for name in ("gpsLocationExternal","gpsLocation"):
                if fresh(name):
                    g=sm[name]
                    if g.hasFix:
                        # Do not record private coordinates in a connectivity diagnostic.
                        row["gps"]={"source":name,"has_fix":True,"accuracy_m":finite(g.horizontalAccuracy)}
                        break
            f.write(json.dumps(row,allow_nan=False)+"\n")
            f.flush()
            samples+=1
            time.sleep(.5)
        f.write(json.dumps({"mode":"ISOLATED_BENCH_READ_ONLY","status":"STOPPED","reason":reason,"samples":samples})+"\n")
    print("STOP:",reason,"samples:",samples,"output:",output)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",required=True,type=Path)
    p.add_argument("--seconds",type=int,default=15)
    a=p.parse_args()
    if not 1<=a.seconds<=30:
        p.error("seconds must be 1 to 30")
    capture(a.output,a.seconds)

if __name__=="__main__":
    main()
