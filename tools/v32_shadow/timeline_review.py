"""V3.2 chronological shadow log from recorded native RLOG data.
No live vehicle IPC, actuation, audio, navigation calls or firmware changes.
Observations are not validated hazards or counterfactual control decisions.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
from shadow import Observer
from vision_evidence import path_evidence

TOPICS = ("carState","modelV2","radarState","gpsLocationExternal","gpsLocation")
def num(x):
    x=float(x)
    return x if math.isfinite(x) else None

class Timeline:
    def __init__(self):
        self.observer=Observer()
        self.reset()
    def reset(self):
        self.observer.reset()
        self.sources={}
        self.last={}
        self.episode=None
        self.last_tick=None
    def fresh(self,k,t,age):
        v=self.sources.get(k)
        return dict(v[1],age_s=round(t-v[0],3)) if v and 0<=t-v[0]<=age else None
    def context(self,t):
        return dict(car=self.fresh("car",t,.2),vision=self.fresh("vision",t,.3),
                    lead=self.fresh("lead",t,.3),gps=self.fresh("gps",t,2),
                    map_status="SKIPPED_OPTIONAL",audio_played=False,vehicle_commands=0)
    def row(self,t,event,**data):
        return dict(mode="RECORDED_SHADOW_LOG",mono_s=t,event=event,**self.context(t),**data)
    def put(self,t,kind,data):
        if kind not in self.last or t>self.last[kind]:
            self.last[kind]=t
        else:
            return []
        rows=[]
        previous=self.sources.get(kind)
        if data is None:
            self.sources.pop(kind,None)
            if kind=="car":
                if self.episode:
                    rows.append(self.row(t,"EPISODE_INCOMPLETE",episode=self.episode,reason="INVALID_CAR"))
                self.observer.reset()
                self.episode=None
            return rows
        self.sources[kind]=(t,data)
        if kind=="car":
            if self.observer.last is not None and t-self.observer.last>.5:
                if self.episode:
                    rows.append(self.row(t,"EPISODE_INCOMPLETE",episode=self.episode,reason="CAR_DATA_GAP"))
                self.episode=None
            events=self.observer.step(t,data["speed_kph"]/3.6,data["accel_mps2"],data["acc_enabled"],
                                     data["acc_set_kph"],True,data["brake_pressed"] or data["gas_pressed"])
            if self.episode and "DECEL_ONSET_REVIEW" not in events:
                self.episode["min_speed_kph"]=min(self.episode["min_speed_kph"],data["speed_kph"])
                self.episode["min_accel_mps2"]=min(self.episode["min_accel_mps2"],data["accel_mps2"])
            for e in events:
                if e=="DECEL_ONSET_REVIEW":
                    if self.episode:
                        rows.append(self.row(t,"EPISODE_INCOMPLETE",episode=self.episode,reason="NEXT_DECEL"))
                    self.episode=dict(self.observer.snapshot,min_speed_kph=data["speed_kph"],
                                      min_accel_mps2=data["accel_mps2"],decel_end_s=None)
                    rows.append(self.row(t,e,acc_snapshot=dict(self.observer.snapshot)))
                elif e=="DECEL_END_REVIEW" and self.episode:
                    self.episode["decel_end_s"]=t
                    rows.append(self.row(t,e,episode=dict(self.episode)))
                else:
                    rows.append(self.row(t,e))
            if self.episode:
                ep=self.episode
                ep["min_speed_kph"]=min(ep["min_speed_kph"],data["speed_kph"])
                ep["min_accel_mps2"]=min(ep["min_accel_mps2"],data["accel_mps2"])
                saved=ep["pre_onset_acc_set_kph"]
                if ep["decel_end_s"] is not None and saved is not None and data["speed_kph"]>=saved:
                    rows.append(self.row(t,"OBSERVED_SAVED_SPEED_REACHED",episode=dict(ep),
                                         seconds_after_onset=t-ep["onset_mono_s"]))
                    self.episode=None
            if self.last_tick is None or t-self.last_tick>=1:
                rows.append(self.row(t,"MOTION_SAMPLE"))
                self.last_tick=t
        elif kind=="lead":
            old=previous[1] if previous and 0<t-previous[0]<=.3 else None
            if old is not None and old["present"]!=data["present"]:
                rows.append(self.row(t,"LEAD_PRESENCE_CHANGED"))
            elif old and old["present"] and data["present"] and old["track_id"]>=0 and data["track_id"]>=0 and old["track_id"]!=data["track_id"]:
                rows.append(self.row(t,"LEAD_TRACK_CHANGED"))
        return rows

def decode(msg):
    name=msg.which()
    c=getattr(msg,name)
    if name=="carState":
        if not (msg.valid and c.canValid and not c.canTimeout):
            return "car",None
        v,a,target=map(num,(c.vEgo,c.aEgo,c.cruiseState.speed))
        if None in (v,a,target) or v<0:
            return "car",None
        return "car",dict(speed_kph=v*3.6,accel_mps2=a,acc_set_kph=target*3.6,
                          acc_enabled=bool(c.cruiseState.enabled),brake_pressed=bool(c.brakePressed),gas_pressed=bool(c.gasPressed))
    if name=="modelV2":
        if not msg.valid:return "vision",None
        return "vision",dict(frame_id=int(c.frameId),confidence=str(c.confidence),
                            geometry=path_evidence(list(c.position.x),list(c.position.y)),
                            native_hard_brake_prediction=bool(c.meta.hardBrakePredicted),
                            ego_lane_change_state=str(c.meta.laneChangeState),
                            ego_lane_change_direction=str(c.meta.laneChangeDirection))
    if name=="radarState":
        if not msg.valid:return "lead",None
        l=c.leadOne
        return "lead",dict(present=bool(l.present),track_id=int(l.radarTrackId) if l.present else -1,
                          radar_matched=bool(l.radar) if l.present else None,
                          distance_m=num(l.dRel) if l.present else None,
                          lateral_offset_m=num(l.yRel) if l.present else None,
                          relative_speed_mps=num(l.vRel) if l.present else None,
                          model_probability=num(l.modelProb) if l.present else None)
    return "gps",dict(source=name,accuracy_m=num(c.horizontalAccuracy)) if msg.valid and c.hasFix else None

def run(root,route,out):
    from openpilot.tools.lib.logreader import LogReader
    paths=sorted((int(p.parent.name.rsplit("--",1)[-1]),p) for p in root.glob(route+"--*/rlog.zst")
                 if p.parent.name.rsplit("--",1)[-1].isdigit() and p.is_file() and not list(p.parent.glob("*.lock")))
    if not paths:raise ValueError("No completed local RLOG segments")
    engine=Timeline()
    counts=Counter()
    prev=None
    errors=[]
    with out.open("x",encoding="utf-8") as f:
        def write(row):
            f.write(json.dumps(row,allow_nan=False)+"\n")
            counts[row["event"]]+=1
        for i,p in paths:
            if prev is not None and i!=prev+1:
                write(dict(event="SEGMENT_GAP",previous=prev,next_segment=i,episode=engine.episode))
                engine.reset()
            prev=i
            print("Review segment",i,flush=True)
            try:
                msgs=sorted((m for m in LogReader.from_bytes(p.read_bytes()) if m.which() in TOPICS),key=lambda m:m.logMonoTime)
                for m in msgs:
                    k,d=decode(m)
                    for row in engine.put(m.logMonoTime/1e9,k,d):
                        write(dict(row,segment=i))
            except Exception as e:
                errors.append(i)
                write(dict(event="SEGMENT_ERROR",segment=i,error_type=type(e).__name__,episode=engine.episode))
                engine.reset()
            f.flush()
        if engine.episode:write(dict(event="EPISODE_INCOMPLETE",reason="END_OF_RECORDING",episode=engine.episode))
        write(dict(event="SUMMARY",segments=len(paths),errors=errors,counts=dict(counts),
                   map_status="SKIPPED_OPTIONAL",scope="RECORDED_REPLAY_NOT_LIVE",vehicle_commands=0))
    print("REPORT:",out,"ERROR SEGMENTS:",errors)

def selftest():
    e=Timeline()
    d=dict(speed_kph=80,accel_mps2=0,acc_set_kph=100,acc_enabled=True,brake_pressed=False,gas_pressed=False)
    e.put(1,"car",d)
    r=e.put(1.1,"car",dict(d,speed_kph=79,accel_mps2=-1))
    assert r[0]["acc_snapshot"]["pre_onset_acc_set_kph"]==100
    assert r[0]["car"]["speed_kph"]==79
    e.put(1.2,"car",dict(d,speed_kph=78,accel_mps2=0))
    assert e.episode["decel_end_s"]==1.2
    r=e.put(1.3,"car",dict(d,speed_kph=100))
    assert any(x["event"]=="OBSERVED_SAVED_SPEED_REACHED" for x in r)
    assert e.episode is None
    assert e.fresh("car",2,.2) is None
    assert all(x["vehicle_commands"]==0 for x in r)
    print("PASS: timeline core checks")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path)
    p.add_argument("--route")
    p.add_argument("--output",type=Path)
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    if a.selftest: selftest();return
    if not(a.root and a.route and a.output) or any(c not in "0123456789abcdef-" for c in a.route):p.error("provide local root, route and output")
    run(a.root,a.route,a.output)

if __name__=="__main__":main()
