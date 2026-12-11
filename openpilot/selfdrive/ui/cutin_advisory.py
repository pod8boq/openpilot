"""Experimental vision cut-in advisory. Not a safety-qualified detector."""
from bisect import bisect_right
import math

def lane_at(line, x):
    xs, ys = list(line.x), list(line.y)
    if len(xs) != len(ys) or len(xs) < 2 or len(xs) > 256:
        return None
    if not all(math.isfinite(v) for v in xs + ys) or any(b <= a for a, b in zip(xs, xs[1:])):
        return None
    if not xs[0] <= x <= xs[-1]:
        return None
    i = min(bisect_right(xs, x) - 1, len(xs) - 2)
    return ys[i] + (ys[i+1]-ys[i]) * (x-xs[i])/(xs[i+1]-xs[i])

def candidate(model):
    """A predicted lane crossing, not a verified tracked adjacent vehicle."""
    if str(model.meta.laneChangeState) != 'off':
        return None
    if len(model.laneLines) != 4 or len(model.laneLineProbs) != 4:
        return None
    if not all(math.isfinite(p) and .8 <= p <= 1 for p in model.laneLineProbs[1:3]):
        return None
    left, right = model.laneLines[1], model.laneLines[2]
    sides = set()
    for lead in model.leadsV3:
        if not math.isfinite(lead.prob) or not .85 <= lead.prob <= 1:
            continue
        ts, xs, ys, us = map(list, (lead.t, lead.x, lead.y, lead.yStd))
        if not (2 <= len(ts) <= 64 and len(ts)==len(xs)==len(ys)==len(us)):
            continue
        if not all(math.isfinite(v) for v in ts+xs+ys+us):
            continue
        if not 0 <= ts[0] <= .1 or any(b <= a for a,b in zip(ts,ts[1:])):
            continue
        if not 5 <= xs[0] <= 60 or not 0 <= us[0] <= .5:
            continue
        a, b = lane_at(left,xs[0]), lane_at(right,xs[0])
        if a is None or b is None or not 2.5 <= b-a <= 4.5:
            continue
        if ys[0]+us[0] < a-.2:
            side = 'left'
        elif ys[0]-us[0] > b+.2:
            side = 'right'
        else:
            continue
        for t,x,y,u in zip(ts[1:],xs[1:],ys[1:],us[1:]):
            if not .2 <= t <= 2.5 or not 5 <= x <= 60 or not 0 <= u <= .5:
                continue
            a,b=lane_at(left,x),lane_at(right,x)
            if a is None or b is None or not 2.5 <= b-a <= 4.5:
                continue
            if a+.2 < y-u and y+u < b-.2:
                sides.add(side)
                break
    return next(iter(sides)) if len(sides)==1 else None

class Gate:
    """Debounce model frames; no repeated advisory tone for a latched event."""
    def __init__(self):
        self.last_fire = -math.inf
        self.reset()
    def reset(self):
        self.side = None
        self.count = 0
        self.frame = None
        self.last_time = None
        self.latched = False
        self.clear_since = None
    def update(self, now, frame, side, permitted):
        if not permitted or not math.isfinite(now):
            self.reset()
            return None
        if self.last_time is not None and (now < self.last_time or now-self.last_time > .3):
            self.reset()
        if frame == self.frame:
            return None
        self.frame, self.last_time = frame, now
        if side not in ('left','right'):
            self.side, self.count = None, 0
            if self.clear_since is None:
                self.clear_since = now
            if now-self.clear_since >= 1:
                self.latched = False
            return None
        self.clear_since = None
        self.count = self.count+1 if self.side == side else 1
        self.side = side
        if self.count >= 3 and not self.latched and now-self.last_fire >= 4:
            self.latched = True
            self.last_fire = now
            return side
        return None
