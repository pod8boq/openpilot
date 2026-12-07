# Stock ACC Curve Assist V3.1 — baseline observation only

Do not install this branch as a driving firmware. It adds offline analysis to V3, not a new on-device logger or speed controller. Keep the existing validated configuration and factory Honda ACC/CMBS unchanged. Collect already-recorded logs from normal journeys; never provoke a hazard or operate a phone while driving.

## Collection plan (proposed, not a safety standard)
30 days, approximately 1,000–2,000 km if naturally traveled. Each week collect local rlog.zst files from ordinary drives. Cover straight roads, curves, junctions, traffic, and naturally occurring weather conditions. Retain an independent review subset. Note driver observations only when parked. Store raw logs privately: GPS, VIN, identifiers and potentially sensitive data are present. Do not commit raw logs, access tokens or route IDs to GitHub. Check disk usage and existing upload/retention settings; keep only necessary data.

## Analysis
In a matching openpilot development checkout with its dependencies installed, run:
```sh
python docs/stock-acc-curve-assist-v3.1/analyze_rlog.py /local/private/logs/*rlog.zst > /local/private/baseline.json
```
Run on a separate computer, not on the driving device. Output is per segment: vehicle fingerprint/control configuration, valid CAN speed, acceleration, stock ACC set speed, braking pedal rising edges, active-state samples, reported stock AEB/FCW and fault samples, absolute estimated curvature, and approximate covered distance. No coordinates or raw route identifiers are exported by this script. Counts are samples unless explicitly labeled edges; they are not incident counts. Zero AEB samples does not establish AEB availability. Segment ordering and cross-file overlap are not validated: do not double count repeated segments. Missing or invalid carState intervals are excluded; estimated distance is not an odometer reading. Curvature is a logged model estimate, not map geometry or ground truth. No synchronized curve event identification, risk scoring, target speed calculation, route service, live shadow process, or vehicle control is implemented.

## Weekly review
Review input coverage, moving time, missing data, actual and stock set speed distributions, observed pedal interventions and faults. Manually annotate curves with independently verified road context where available, and keep evaluation data separate from development data. Before considering any change to vehicle control, obtain independent ADAS safety review, stock safety regression evidence, and closed-loop/HIL validation. Never interpret a successful offline analysis as road-use clearance.
