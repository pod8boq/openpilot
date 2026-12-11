# V4.0 — Conditional Release Candidate

Target: comma 4, Honda Accord Hybrid 2019 Thailand.
Base: 71c2e073101f2d6b172cb0f905bf42894df0ff51 (openpilot 0.11.2).
Feature revision: 6bc35fa41d2272c2b47b385ff0ab512218e4237d.
Status: conditional engineering candidate; NOT a certified or independently validated production release.

## Scope
Vision-based left/right lane-crossing advisory, distinct 440/660 Hz two-note sounds. No custom log writer. No changes to ACC, AEB, steering, or Panda safety code. The feature flag is enabled in the source; that does not establish successful runtime initialization or detection.

## Evidence
Owner reports audio checks and real-vehicle testing passed. Exact tested revision, scenario coverage, measured audio priority and detection accuracy have not been independently established. Earlier isolated checkout and Python compilation were reported for db69bfb4 (before enabling). No successful GitHub Actions build was found for the enabled revision.

## Release conditions
- Restricted to controlled engineering validation; no public-road production approval implied.
- Confirm exact enabled revision, ARM64 dependencies and clean boot on target hardware.
- Verify native warning audio preemption, callback concurrency, repeated initialization, failure recovery, stale inputs and disengagement warning behavior.
- Confirm detection limitations, lane coordinate sign, false alarms and missed events across representative scenarios.
- Preserve the unmodified base firmware and native safety systems; revert to the base if any regression occurs.
- Independent qualified review and acceptance required before production deployment.

## Known limitations
The existing vision lead outputs are not a comprehensive adjacent-vehicle tracker. The sound integration shares mutable playback state with the native audio callback; concurrency and repeated initialization require review. Native logging remains unchanged. No full firmware binary, signed image, flash operation or completed hardware-in-the-loop certification is claimed by this source branch.
