"""Model-path geometry evidence for offline review, not driving guidance."""
import math

def path_evidence(x, y):
    """Report heading change in model coordinates; sign is not validated."""
    if len(x) != len(y) or len(x) < 3 or len(x) > 1024:
        return None
    if not all(math.isfinite(v) for v in list(x) + list(y)):
        return None
    headings = []
    length = 0.0
    for ax, ay, bx, by in zip(x, y, x[1:], y[1:]):
        dx, dy = bx-ax, by-ay
        d = math.hypot(dx,dy)
        if d < .1:
            continue
        if dx < 0:
            return None
        length += d
        headings.append(math.atan2(dy,dx))
    if len(headings) < 2:
        return None
    changes = [math.atan2(math.sin(b-a),math.cos(b-a)) for a,b in zip(headings,headings[1:])]
    return {"path_length_m":round(length,3),
            "net_heading_change_deg":round(math.degrees(sum(changes)),3),
            "absolute_heading_change_deg":round(math.degrees(sum(map(abs,changes))),3),
            "coordinate_frame":"MODEL_LOCAL_UNVERIFIED_SIGN"}

def selftest():
    assert path_evidence([0,10,20],[0,0,0])["net_heading_change_deg"] == 0
    assert path_evidence([0,10,20],[0,0,10])["net_heading_change_deg"] == 45
    assert path_evidence([0,10,20],[0,0,-10])["net_heading_change_deg"] == -45
    assert path_evidence([0,10,20,30],[0,0,10,10])["absolute_heading_change_deg"] == 90
    assert path_evidence([0,0,0],[0,0,0]) is None
    assert path_evidence([0,10,5],[0,0,0]) is None
    assert path_evidence([0,10,20],[0,float("nan"),0]) is None
    assert path_evidence([0,10],[0,0]) is None
    print("PASS: 8 offline path geometry checks")

if __name__ == "__main__":
    selftest()
