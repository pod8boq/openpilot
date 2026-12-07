# V3.1 parked bench acceptance tests

This is an offline prototype and a manual destination-file handoff test, not installable driving firmware. Use the current firmware unchanged. Do not enable Alpha Longitudinal or use a phone during driving.

## Baseline data collection
The existing firmware records rlog files. Collect normal driving logs as before and run analyze_rlog.py on a separate development computer with the matching openpilot dependencies. There is no new continuous recording process. The analyzer is per segment, not a curve detector.

## Destination handoff (manual, while parked)
1. Save mobile_bench.html from GitHub as a local HTML file and open it in a browser on a test phone that supports local HTML.
2. In Google Maps, copy a link to a non-sensitive test destination. Paste it into the page and enter the destination name after checking it in Google Maps. Prepare and download destination-v31.json. A short link is intentionally unresolved. Full links are also not verified as a destination or route.
3. With the vehicle parked and offroad, use the already configured authenticated SFTP connection to upload only the JSON test file to /data/media/0/ (not the openpilot source tree, parameter store, or realdata). Do not overwrite a preexisting file. In the existing SSH terminal, run ls -l /data/media/0/destination-v31.json and cat /data/media/0/destination-v31.json to inspect the received file as text; do not execute the content. This is a manual transport check, not a navigation service.
4. Open the same HTML on a separate bench computer, select the transferred JSON under Receive and confirm that the label and link status are displayed. No route calculation, GPS, automatic sharing integration, or comma display integration is included.
5. Remove the temporary JSON from the test storage manually after confirming the test; never remove driving logs for this test.

## Alert bench
Select curve + fresh to see a Thai slowdown advisory. Select straight + fresh, curve + stale, and missing or unknown inputs. Confirm the expected advisory/none/unavailable state. No speed threshold or real curve detection is supplied. No audio or onroad alert delivery is implemented. The page does not publish messages or interact with vehicle controls.

## Next validation gates
- Manual mobile SFTP handoff with a real phone and device; local browser save/import test.
- Offline recorded driving log replay, independent labels for curve and non-curve episodes, coverage and false/missed alert measurement. Do not tune or claim validated thresholds from fixtures.
- Independent review of HMI priority, distraction, latency, failure behavior, and stock safety regressions before any live advisory.
- Routing provider evaluation, location validation, authentication and privacy review before live navigation.
- No automatic speed adjustment without independent vehicle safety engineering and closed-loop/HIL evidence.

Keep private logs, credentials and actual destinations outside GitHub. The existing branch adds documentation tools only.
