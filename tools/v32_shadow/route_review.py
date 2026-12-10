"""Offline route event audit only. No live GPS, network, IPC, alerts or controls."""
import argparse
import json
import math
from pathlib import Path


def review(event):
    """Audit a recorded trigger; never authorize navigation or vehicle action."""
    trigger = event.get("trigger")
    result = {"mode": "OFFLINE_REVIEW", "trigger": trigger,
              "route_revision": event.get("route_revision"),
              "status": "SKIPPED", "reason": "NO_TRIGGER"}
    if trigger not in ("route_control", "rerouting"):
        return result
    def finish(reason, status="SKIPPED"):
        return dict(result, status=status, reason=reason)
    # Recorded network state only; no network requests from this offline tool.
    if event.get("internet_state") == "disconnected":
        return finish("INTERNET_DISCONNECTED")
    if event.get("fetch_status") == "timeout":
        return finish("MAP_API_TIMEOUT")
    if event.get("fetch_status") != "ok":
        return finish("MAP_UNAVAILABLE_OR_DELAYED")
    if not isinstance(event.get("route_revision"), str) or not event["route_revision"].strip():
        return finish("MISSING_ROUTE_REVISION")
    if event.get("location_route_revision") != event["route_revision"]:
        return finish("REVISION_MISMATCH")
    def coordinate(value):
        if not isinstance(value, list) or len(value) != 2:
            return False
        return all(type(x) in (int, float) and math.isfinite(x) for x in value) and abs(value[0]) <= 90 and abs(value[1]) <= 180
    if not coordinate(event.get("location")):
        return finish("LOCATION_UNAVAILABLE")
    if event.get("location_fresh") is not True or event.get("route_fresh") is not True:
        return finish("STALE_OR_UNKNOWN_DATA")
    if event.get("provider_match") != "matched":
        return finish("MATCH_NOT_ESTABLISHED")
    # Provider-reported match is a recorded claim, not verified road identity.
    return finish("RECORDED_PROVIDER_MATCH_ONLY", "REVIEW_MATCH_REPORTED")


def selftest():
    base = dict(trigger="route_control", route_revision="r1",
                location_route_revision="r1", fetch_status="ok", location=[13.7, 100.6],
                location_fresh=True, route_fresh=True, provider_match="matched")
    cases = [({}, "REVIEW_MATCH_REPORTED", "RECORDED_PROVIDER_MATCH_ONLY"),
             ({"trigger": "rerouting"}, "REVIEW_MATCH_REPORTED", "RECORDED_PROVIDER_MATCH_ONLY"),
             ({"trigger": "other"}, "SKIPPED", "NO_TRIGGER"),
             ({"fetch_status": "timeout"}, "SKIPPED", "MAP_API_TIMEOUT"),
             ({"internet_state": "disconnected"}, "SKIPPED", "INTERNET_DISCONNECTED"),
             ({"internet_state": "connected"}, "REVIEW_MATCH_REPORTED", "RECORDED_PROVIDER_MATCH_ONLY"),
             ({"internet_state": "unknown", "fetch_status": "timeout"}, "SKIPPED", "MAP_API_TIMEOUT"),
             ({"fetch_status": "error"}, "SKIPPED", "MAP_UNAVAILABLE_OR_DELAYED"),
             ({"route_revision": None}, "SKIPPED", "MISSING_ROUTE_REVISION"),
             ({"route_revision": "r2"}, "SKIPPED", "REVISION_MISMATCH"),
             ({"location": None}, "SKIPPED", "LOCATION_UNAVAILABLE"),
             ({"location": [91, 0]}, "SKIPPED", "LOCATION_UNAVAILABLE"),
             ({"location": [True, 0]}, "SKIPPED", "LOCATION_UNAVAILABLE"),
             ({"location_fresh": False}, "SKIPPED", "STALE_OR_UNKNOWN_DATA"),
             ({"route_fresh": None}, "SKIPPED", "STALE_OR_UNKNOWN_DATA"),
             ({"provider_match": "ambiguous"}, "SKIPPED", "MATCH_NOT_ESTABLISHED"),
             ({"provider_match": "off_route"}, "SKIPPED", "MATCH_NOT_ESTABLISHED"),
             ({"provider_match": None}, "SKIPPED", "MATCH_NOT_ESTABLISHED")]
    for changes, status, reason in cases:
        event = dict(base, **changes)
        actual = review(event)
        if (actual["status"], actual["reason"]) != (status, reason):
            raise AssertionError((changes, actual))
    print(f"PASS: {len(cases)}/{len(cases)} offline route-event audit cases")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--selftest", action="store_true")
    p.add_argument("--input", type=Path, help="Recorded or synthetic JSONL file")
    a = p.parse_args()
    if a.selftest and a.input is None:
        selftest()
    elif a.input and not a.selftest:
        with a.input.open(encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    event = json.loads(line)
                    if not isinstance(event, dict):
                        raise ValueError("expected object")
                    row = review(event)
                    print(json.dumps(row, allow_nan=False))
                except (ValueError, TypeError, OverflowError):
                    print(json.dumps({"mode": "OFFLINE_REVIEW", "status": "SKIPPED", "reason": "INVALID_RECORD"}))
    else:
        p.error("select --selftest or --input")


if __name__ == "__main__":
    main()
