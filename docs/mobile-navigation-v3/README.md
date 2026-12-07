# Mobile Navigation V3 — bench prototype

Base: thai-accord-hybrid-2019. This is a documentation-only browser prototype, not an installable firmware feature. Do not deploy it as a driving system.

## Test
Open index.html in a local browser while parked or on a separate test machine. Paste a full HTTPS Google Maps URL containing an explicit destination, query or place path. Confirm the displayed candidate manually. Short links are intentionally not resolved; a map viewport alone is not a destination. The candidate is not a validated location or a calculated route.

Select the sharp curve, straight or unavailable fixture to view an advisory message. The fixture is manually selected, not detected from real road geometry. No vehicle speed target, GPS, routing service, network relay, automatic braking or vehicle control is included.

## Future acceptance gates
- Validate actual Android/iOS destination sharing, destination identity, short-link handling and authenticated device handoff while parked.
- Verify navigation data provider and terms; route, current position, reroute and data freshness remain unimplemented.
- Keep navigation UI independent of vehicle controls and protect existing safety alerts.
- Evaluate warning quality using offline recorded data, including missing/stale data, curves, junctions and false alerts.
- Confirm existing longitudinal-control capability from actual vehicle logs and official vehicle compatibility; do not enable alpha control or disable factory safety features for this demo.
- Any automatic speed-control change requires independent automotive safety engineering, closed-loop and hardware validation, and appropriate controlled testing before any road use.

No changes to CAN, camera calibration, steering, longitudinal control, Panda safety or driver monitoring are part of this prototype.
