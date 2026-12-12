// Standalone web backend policy; no changes to vehicle firmware or control services.
// Source contract: openpilot/system/athena/athenad.py getMessage(service),
// openpilot/cereal/log.capnp DeviceState.started, carState.vEgo (m/s), gearShifter.
// The authenticated server MUST normalize observations, verify freshness/validity
// and set observedAtMs from trusted source timing, not browser/client input.
// Never substitute cached carState or stamp old messages as fresh.
// Offroad carState can be unavailable; fail closed until a trustworthy parking
// signal is available. This is intentionally stricter than stock comma streaming.
// Recheck before startStream and continuously while active; stop on denial or timeout.
// Do not expose the device's local webrtcd port or incoming control bridges.
// No tokens, personal data, or cloud endpoint assumptions in this module.
export function validateVehicleStatus(snapshot, nowMs, options = {}) {
  const {maxDeviceAgeMs=3000,maxCarAgeMs=3000} = options;
  const fresh = (x, limit) => x && x.valid === true && Number.isFinite(x.observedAtMs) && Number.isFinite(nowMs) && nowMs >= x.observedAtMs && nowMs-x.observedAtMs <= limit;
  const d=snapshot?.device, c=snapshot?.car;
  const deviceFresh=fresh(d,maxDeviceAgeMs) && typeof d.started==="boolean";
  const carFresh=fresh(c,maxCarAgeMs) && Number.isFinite(c.vEgo) && c.vEgo>=0;
  const speedKph=carFresh?c.vEgo*3.6:null;
  const motion=carFresh?(c.vEgo>0?"MOVING":"STATIONARY"):"UNKNOWN";
  const result=(status,reason,canStream=false)=>({status,reason,canStream,motion,speedKph,deviceFresh:!!deviceFresh,carFresh:!!carFresh});
  if(snapshot?.authorized!==true) return result("UNAVAILABLE","AUTH_REQUIRED");
  if(snapshot?.online!==true) return result("OFFLINE","DEVICE_OFFLINE");
  if(!deviceFresh) return result("UNKNOWN","DEVICE_STATUS_STALE_OR_INVALID");
  if(motion==="MOVING") return result("MOVING","VEHICLE_SPEED_POSITIVE");
  if(d.started) return result(motion==="STATIONARY"?"STOPPED_ONROAD":"ONROAD","DRIVING_MODE_ACTIVE");
  if(!carFresh) return result("OFFROAD_UNVERIFIED","NO_FRESH_MOTION_DATA");
  if(c.gearShifter!=="park") return result("OFFROAD_UNVERIFIED","PARK_GEAR_NOT_CONFIRMED");
  return result("PARKED","OFFROAD_STATIONARY_PARK",true);
}
