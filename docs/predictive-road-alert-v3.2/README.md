# V3.2 Predictive Road Alert & Recovery Analysis — offline prototype
Do not install as driving firmware. Run on a separate computer, never on a driving device. No CAN, ACC, brake, throttle, steering, resume or live alert interfaces. Keep factory Honda ACC/CMBS unchanged. All outputs are research review candidates, not driving recommendations.

## References (concepts only, no imported upstream code)
- sunnypilot SCC-M / SCC-V: https://github.com/sunnypilot/user-docs/tree/master/docs/features/cruise — map and vision corroboration; no ICBM.
- FrogPilot: https://github.com/FrogAi/FrogPilot — observe acceleration, deceleration and comfort.
- mapd: https://github.com/pfeiferj/mapd — map geometry and data quality concepts; no daemon integration.
- Nav2Pilot: https://cristianku.com/2026/11/23/nav2pilot-beta/ — destination-sharing concept; not a Google Maps route feed.

## Run self-tests (Node.js 18+)
From repo root:
```sh
node --input-type=module -e 'import {selfTest} from "./docs/predictive-road-alert-v3.2/bench.mjs"; const t=selfTest(); console.table(t); if(t.some(x=>!x.pass))process.exitCode=1'
```
19 synthetic assertions executed in a JS sandbox before commit; not hardware or Node integration validation.

## Review an existing local OSRM response
```sh
node --input-type=module -e 'import fs from "node:fs"; import {parseRoute} from "./docs/predictive-road-alert-v3.2/bench.mjs"; console.log(JSON.stringify(parseRoute(JSON.parse(fs.readFileSync(process.argv[1],"utf8"))),null,2))' /local/private/route.json
```
No API calls. Geometry uses approximate local distances and absolute segment heading changes. CURVE_REVIEW is a coarse step-level research flag (>=30 degrees accumulated, >=2 heading changes), not curve classification or hazard. Flags for non-left driving side and >100m geometry gaps are conservative exploratory choices, not validated thresholds. The route-wide flag blocks candidate review; does not repair data. Offset is step start, not confirmed hazard location. Navigation maneuvers are not ground truth for junctions. Map/vision agreement is represented by manual offline annotations, not an actual detector.

## Route revisions
newSession -> beginReroute -> acceptRoute with matching revision. Starting a reroute discards old route; late responses are ignored. reviewEvent accepts matching event ID and revision plus manual corroboration, never emits an alert. destinationPreview checks a narrow allowlist of shared Google Maps URL strings, does not follow or open them, resolve destinations or synchronize Google Maps live. GPS map matching, off-route detection, actual reroute provider, expiry/clock checks, and concurrent integration remain unimplemented.

## Recovery
recoveryMetrics(samples, clearanceS) consumes ordered local measured samples {t_s, speed_mps, accel_mps2}, with manually annotated event-clearance time in same monotonic clock. Reports first observed acceleration >0.2 m/s², peak observed acceleration, finite-difference absolute jerk and observed speed change. Threshold and gap cutoff (1s) are exploratory measurement settings, not controller tuning. No target speed, recommendation to accelerate, or command. No recovery completion time until independent annotations and reference speed context exist. No automatic interpretation of green lights as clearance.

## Event catalog / next stages
Implemented coarse candidates: curve review, turn, U-turn, end-of-road junction, roundabout, ramp/merge/fork. Pending: verified mild/sharp/hairpin/S curve classes, signal location and red-light state, intersection/T-junction, speed bump and pedestrian crossing; independent lane/direction and vision context. Need validated GPS/route matching, manual ground truth, event replay with timestamps and a private event-log export, false-positive and missed-event measurements. Separate stop-and-go from curve recovery; observe lead vehicle and driver pedal context rather than assuming why the vehicle accelerated.

Use the user's 46-segment baseline privately after decoding with matching openpilot schema and confirming valid GPS/time and annotation. No raw logs, GPS, tokens, or personal route identifiers in this public repository. Actual baseline replay and on-device testing are not done. Independent ADAS review and controlled validation are required before considering road-use alerts. 
