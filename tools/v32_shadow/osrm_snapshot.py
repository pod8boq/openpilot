"""Manual route snapshot acquisition for offline research on a separate workstation.
No live vehicle data, IPC, notifications, automatic retries or driving control.
Requires an explicitly configured HTTPS OSRM service and user-entered coordinates.
"""
import argparse
import json
import math
import subprocess
from urllib.parse import urlsplit

def coordinate(p):
    return (isinstance(p, (tuple, list)) and len(p) == 2
            and all(type(x) in (float, int) and math.isfinite(x) for x in p)
            and abs(p[0]) <= 90 and abs(p[1]) <= 180)

def parse_route(payload):
    obj = json.loads(payload)
    if obj.get("code") != "Ok":
        raise ValueError("OSRM route not available")
    geometry = obj["routes"][0]["geometry"]
    if geometry["type"] != "LineString":
        raise ValueError("Unsupported geometry")
    raw = geometry["coordinates"]
    if not 2 <= len(raw) <= 100000:
        raise ValueError("Invalid route length")
    points = [[p[1], p[0]] for p in raw if isinstance(p, list) and len(p) == 2]
    if len(points) != len(raw) or not all(coordinate(p) for p in points):
        raise ValueError("Invalid route coordinates")
    return points

def collect(endpoint, origin, destination, internet_state):
    result = {"mode": "OFF_VEHICLE_RESEARCH", "source": "OSRM",
              "internet_state": internet_state, "fetch_status": "skipped",
              "route_match_reported": False, "route": None}
    if internet_state == "disconnected":
        return dict(result, reason="INTERNET_DISCONNECTED")
    u = urlsplit(endpoint)
    if (u.scheme != "https" or not u.hostname or u.username or u.password
            or u.query or u.fragment or not coordinate(origin) or not coordinate(destination)):
        return dict(result, reason="INVALID_REQUEST")
    coords = ";".join(f"{p[1]:.7f},{p[0]:.7f}" for p in (origin, destination))
    url = endpoint.rstrip("/") + "/route/v1/driving/" + coords
    url += "?overview=full&geometries=geojson&steps=false&alternatives=false"
    try:
        p = subprocess.run(["curl", "--silent", "--show-error", "--fail",
                            "--proto", "=https", "--connect-timeout", "1",
                            "--max-time", "3", "--max-filesize", "4000000", url],
                           capture_output=True, timeout=4, check=False)
        if p.returncode == 28:
            return dict(result, fetch_status="timeout", reason="API_TIMEOUT")
        if p.returncode != 0:
            return dict(result, fetch_status="error", reason="API_UNAVAILABLE")
        route = parse_route(p.stdout)
    except subprocess.TimeoutExpired:
        return dict(result, fetch_status="timeout", reason="API_TIMEOUT")
    except (OSError, ValueError, TypeError, AttributeError, KeyError, IndexError):
        return dict(result, fetch_status="error", reason="ROUTE_UNAVAILABLE")
    # Newly calculated route is NOT evidence that a vehicle is on this route.
    return dict(result, fetch_status="ok", reason="MANUAL_SNAPSHOT",
                route=route)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--endpoint", required=True)
    p.add_argument("--origin", nargs=2, type=float, required=True, metavar=("LAT", "LON"))
    p.add_argument("--destination", nargs=2, type=float, required=True, metavar=("LAT", "LON"))
    p.add_argument("--internet-state", choices=("connected","disconnected","unknown"), default="unknown")
    a = p.parse_args()
    print(json.dumps(collect(a.endpoint, a.origin, a.destination, a.internet_state), allow_nan=False))

if __name__ == "__main__":
    main()
