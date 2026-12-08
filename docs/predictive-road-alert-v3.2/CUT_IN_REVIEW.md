# P0: Low-speed cut-in and stop-and-go review
Offline engineering requirements only. No vehicle commands, live alerts, radar configuration changes, or brake/ACC tuning. Do not install this branch as firmware. If stock or assisted driving does not respond to cut-ins reliably, take manual control and have the system inspected. Do not provoke cut-ins for testing.

## Upstream references
- CarrotPilot carrot-wip: https://github.com/ajouatom/openpilot/blob/carrot-wip/docs/user/en/radar.md documents separate front lead and cut-in candidate handling and radar/vision data validity. Corner-radar cut-in support is primarily Hyundai-family; Honda Accord Hybrid compatibility is not established. No radar modes or sensitivity settings are ported.
- FrogPilot v0.9.7, 2026-07-04: https://frogpilot.com/blog/july-4th-2026-update/ describes model-predicted lead behavior and updated Traffic Mode. Author-reported improvement, not Honda-specific independent validation.
- Honda 2019 Accord Hybrid owner manual: https://www.carmanualsonline.info/honda-accord-hybrid-2019-owners-manual/53 describes sudden crossing in front as an ACC detection limitation (market-specific manual; verify local configuration).

## Requirements and test scenarios
P0 ahead of standstill-gap preference or acceleration comfort. Keep Honda stock ACC and CMBS/AEB unchanged. No assumption that blind-spot status provides side-object tracks or that forward vision sees objects beside the bumper.
Use naturally recorded logs and independently annotated video, privately, on a separate computer. No raw logs or identifiers in GitHub.
| ID | Scenario | Offline review |
|---|---|---|
| CI01 | Left-side vehicle merges while creeping | Compare first visible lateral intrusion, first valid lead indication, stock response and driver intervention |
| CI02 | Right-side vehicle merges while creeping | Same review, separate direction |
| CI03 | Cut-in stops suddenly | Review observed minimum gap, closing speed and response timing |
| CI04 | Motorcycle enters gap | Assess visibility, missing data and lead identity; do not assume detector capability |
| CI05 | Adjacent vehicle stays outside path | Negative control; review false positives |
| CI06 | Original lead leaves while another enters | Review lead identity changes and timing |
| CI07 | Lead moves away while side vehicle intrudes | Review premature acceleration and recovery timing, not a resume command |
| CI08 | Occluded vehicle / unavailable or invalid data | Label unknown/unobservable, not clear or safe |
| CI09 | Standstill and subsequent cut-in | Review actual stopped gap, lead movement and driver response separately |
| CI10 | Parking/turning vehicle near front corner | Review field of view limitations, avoid assuming coverage |

## Data and metrics
Check matching schema and actual availability of radarState, modelV2, carState, carControl, carParams and relevant video. Use available valid measurements only; record their reference point and uncertainty. Stock Honda radar tracks/side radar may not be exposed. A model range is an estimate, not independently measured bumper clearance.
Annotate event start, intrusion direction, visible/occluded status, lead acquisition/change if observable, ego/lead speed, measured or estimated range, acceleration, driver brake/gas, ACC state, and recovery. Where synchronized evidence exists, calculate observed detection delay, response delay, minimum gap, missed/false detections, and recovery/jerk; report denominator and missing data. Cannot infer crash avoidance or cause from these metrics alone.
Separate manual vs stock ACC periods. Do not claim AEB is available solely because no AEB event was logged. A driver's desired stopped gap is a research preference, not a safe setpoint; no automatic movement or gap reduction.
Current status: requirements and test plan only. No cut-in detector implementation, replay results, hardware validation, or on-road deployment. Independent safety review and controlled validation required before considering any live functionality.
