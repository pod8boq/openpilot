// Web prototype only. Providers must authenticate device ownership on the server.
// Reuses Athena getMessage with GPS services, or a trusted per-device last-fix store.
// No public location endpoint, no client-supplied device identity or coordinates.
export function normalizeLocation(event, nowMs = Date.now()) {
  if (event?.valid !== true) return null;
  const g = event.gpsLocationExternal ?? event.gpsLocation;
  if (!g || g.hasFix !== true) return null;
  const {latitude, longitude, unixTimestampMillis: timestampMs, horizontalAccuracy: accuracyM} = g;
  if (![latitude, longitude, timestampMs].every(Number.isFinite) ||
      Math.abs(latitude)>90 || Math.abs(longitude)>180 ||
      timestampMs<=0 || timestampMs>nowMs+5000) return null;
  const query = encodeURIComponent(latitude + "," + longitude);
  return {latitude, longitude, timestampMs, accuracyM: Number.isFinite(accuracyM)&&accuracyM>=0 ? accuracyM : null,
    ageMs: Math.max(0,nowMs-timestampMs), googleMapsUrl: "https://www.google.com/maps/search/?api=1&query="+query,
    streetViewUrl: "https://www.google.com/maps/@?api=1&map_action=pano&viewpoint="+query};
}
export async function getLatestVehicleLocation({deviceId, provider, nowMs=Date.now(), signal}) {
  if (typeof deviceId!=="string" || !deviceId.trim() || !await provider.authorizeDevice(deviceId,{signal})) throw Error("AUTH_REQUIRED");
  const results = await Promise.allSettled([
    provider.getMessage(deviceId,"gpsLocationExternal",{signal}),
    provider.getMessage(deviceId,"gpsLocation",{signal}),
    provider.lastKnownGpsEvent(deviceId,{signal})
  ]);
  if (signal?.aborted) throw Error("LOCATION_CANCELLED");
  const fixes=results.filter(r=>r.status==="fulfilled").map(r=>normalizeLocation(r.value,nowMs)).filter(Boolean).sort((a,b)=>b.timestampMs-a.timestampMs);
  if (!fixes.length) return {status:"UNAVAILABLE",location:null};
  const location=fixes[0];
  return {status:location.ageMs<=60000?"RECENT":"LAST_KNOWN",location};
}
