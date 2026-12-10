"""Read-only V3.2 runtime observer for an isolated off-vehicle bench.
Never publishes messages, plays audio, requests routes or starts vehicle services.
Map is optional and disabled here; no driving advice or actuation is produced.
"""
import argparse
import json
import math
import time
from pathlib import Path
from vision_evidence import path_evidence

SERVICES = ('deviceState', 'carState', 'modelV2', 'gpsLocation', 'gpsLocationExternal')

def finite(value):
    value = float(value)
    return value if math.isfinite(value) else None

def capture(output, seconds):
    from openpilot.cereal import messaging
    from shadow import Observer
    sm = messaging.SubMaster(list(SERVICES), frequency=10)
    observer = Observer()
    begin = time.monotonic()
    last_car_time = None
    rows = 0
    reason = 'TIME_LIMIT'
    def fresh(name, age):
        return bool(sm.seen[name] and sm.valid[name] and 0 <= time.monotonic() - sm.recv_time[name] <= age)
    with output.open('x', encoding='utf-8') as out:
        out.write(json.dumps({'mode':'ISOLATED_BENCH_READ_ONLY','map_status':'SKIPPED_OPTIONAL','vehicle_commands':0})+'\n')
        while time.monotonic() - begin < seconds:
            tick = time.monotonic()
            sm.update(50)
            if not fresh('deviceState', 1.5):
                observer.reset()
                last_car_time = None
                if time.monotonic() - begin >= 3:
                    reason = 'DEVICE_STATE_UNAVAILABLE'
                    break
            elif sm['deviceState'].started:
                reason = 'ONROAD_STOP'
                break
            else:
                row = {'mono_s':tick,'network_type':str(sm['deviceState'].networkType),
                       'map_status':'SKIPPED_OPTIONAL','car':None,'vision':None,'gps':None,'events':[]}
                if fresh('carState', .3):
                    c = sm['carState']
                    t = sm.logMonoTime['carState'] / 1e9
                    speed, accel, target = map(finite, (c.vEgo,c.aEgo,c.cruiseState.speed))
                    if c.canValid and not c.canTimeout and all(v is not None for v in (speed,accel,target)) and speed >= 0:
                        row['car'] = {'mono_s':t,'speed_kph':speed*3.6,'accel_mps2':accel,'acc_set_kph':target*3.6,'acc_enabled':bool(c.cruiseState.enabled)}
                        if t != last_car_time:
                            row['events'] = observer.step(t,speed,accel,bool(c.cruiseState.enabled),target*3.6,True,bool(c.brakePressed or c.gasPressed))
                            last_car_time = t
                            if 'DECEL_ONSET_REVIEW' in row['events']:
                                row['acc_snapshot'] = observer.snapshot
                    else:
                        observer.reset()
                        last_car_time = None
                else:
                    observer.reset()
                    last_car_time = None
                if fresh('modelV2', .5):
                    m = sm['modelV2']
                    x,y = list(m.position.x),list(m.position.y)
                    row['vision'] = {'mono_s':sm.logMonoTime['modelV2']/1e9,'frame_id':int(m.frameId),
                                     'path_available':len(x)==len(y) and len(x)>=3 and all(math.isfinite(v) for v in x+y),
                                     'geometry_evidence':path_evidence(x,y)}
                for name in ('gpsLocationExternal','gpsLocation'):
                    if fresh(name,2) and sm[name].hasFix:
                        row['gps'] = {'source':name,'accuracy_m':finite(sm[name].horizontalAccuracy)}
                        break
                out.write(json.dumps(row,allow_nan=False)+'\n')
                rows += 1
            time.sleep(max(0,.1-(time.monotonic()-tick)))
        out.write(json.dumps({'status':'STOPPED','reason':reason,'samples':rows})+'\n')
    print('STOP:',reason,'samples:',rows,'output:',output)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--seconds',type=int,default=15)
    a = p.parse_args()
    if not 1 <= a.seconds <= 30:
        p.error('seconds must be 1 to 30')
    capture(a.output,a.seconds)

if __name__ == '__main__':
    main()
