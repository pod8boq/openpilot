"""Manual Google Routes API check on a separate computer.
No vehicle access, no saved API key, no route data persistence.
"""
import argparse
import getpass
import json
import math
import os
import subprocess
import time

URL = "https://routes.googleapis.com/directions/v2:computeRoutes"
MASK = "routes.distanceMeters,routes.duration,routes.polyline.encodedPolyline,routes.legs.steps.navigationInstruction.maneuver"

def waypoint(pair):
    lat, lon = pair
    if not all(math.isfinite(x) for x in pair) or not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Invalid coordinates")
    return {"location": {"latLng": {"latitude": lat, "longitude": lon}}}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--origin", nargs=2, type=float)
    p.add_argument("--destination", nargs=2, type=float)
    p.add_argument("--offline", action="store_true")
    a = p.parse_args()
    if a.offline:
        print('{"status":"SKIPPED","reason":"OFFLINE"}')
        return
    if a.origin is None or a.destination is None:
        p.error("provide origin and destination LAT LON")
    try:
        body = json.dumps({"origin":waypoint(a.origin),"destination":waypoint(a.destination),
                           "travelMode":"DRIVE","polylineQuality":"HIGH_QUALITY"})
    except ValueError:
        p.error("invalid coordinates")
    key = os.environ.get("GOOGLE_MAPS_API_KEY") or getpass.getpass("Google Maps API key: ")
    if not key or not all(c.isascii() and (c.isalnum() or c in "_-") for c in key):
        p.error("invalid key format")
    config = 'header = "X-Goog-Api-Key: ' + key + '"\nheader = "X-Goog-FieldMask: ' + MASK + '"\nheader = "Content-Type: application/json"\n'
    start = time.monotonic()
    try:
        r = subprocess.run(["curl","-q","--config","-","--silent","--fail","--proto","=https",
                            "--connect-timeout","1","--max-time","3","--max-filesize","2000000",
                            "--request","POST","--data-binary",body,"--write-out","\n%{http_code}",URL],
                           input=config,text=True,capture_output=True,timeout=4)
        payload, _, http = r.stdout.rpartition("\n")
        if r.returncode == 28:
            result = {"status":"SKIPPED","reason":"API_TIMEOUT"}
        elif r.returncode:
            result = {"status":"SKIPPED","reason":"API_OR_NETWORK_ERROR","http_status":http if http.isdigit() else None}
        else:
            route = json.loads(payload)["routes"][0]
            result = {"status":"OK","distance_m":route["distanceMeters"],"duration":route["duration"],
                      "encoded_polyline_chars":len(route["polyline"]["encodedPolyline"]),
                      "step_count":sum(len(leg.get("steps",[])) for leg in route.get("legs",[]))}
    except subprocess.TimeoutExpired:
        result = {"status":"SKIPPED","reason":"API_TIMEOUT"}
    except (OSError,ValueError,KeyError,IndexError,TypeError):
        result = {"status":"SKIPPED","reason":"RESPONSE_OR_RUNTIME_ERROR"}
    result["elapsed_ms"] = round((time.monotonic()-start)*1000)
    print(json.dumps(result,allow_nan=False))

if __name__ == "__main__":
    main()
