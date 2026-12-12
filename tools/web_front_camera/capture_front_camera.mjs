// Web-only snapshot orchestration. No firmware changes.
// Existing openpilot Athena startStream / WebRTC is the native live source.
// The real provider must authenticate the user/device, obey native streaming
// restrictions and close temporary live sessions on success, error or abort.
// Never enable a device stream by modifying vehicle parameters or process rules.
// The recorded provider may read an authorized, already-recorded video frame
// regardless of the current driving state. It must report the frame timestamp.

export async function captureFrontCamera({deviceId, mode = "auto", provider, signal}) {
  if (typeof deviceId !== "string" || !deviceId.trim()) throw new Error("DEVICE_REQUIRED");
  if (!["auto", "live", "recorded"].includes(mode)) throw new Error("INVALID_MODE");
  if (!await provider.authorizeDevice(deviceId, {signal})) throw new Error("AUTH_REQUIRED");
  const options = {deviceId, camera: "wideRoad", signal};
  const normalize = (frame, source) => {
    if (!frame || !(frame.jpeg instanceof Uint8Array) || frame.jpeg.length < 4 ||
        frame.jpeg[0] !== 255 || frame.jpeg[1] !== 216 ||
        frame.jpeg[frame.jpeg.length-2] !== 255 || frame.jpeg[frame.jpeg.length-1] !== 217 ||
        !Number.isFinite(frame.capturedAtMs) || frame.capturedAtMs <= 0) {
      throw new Error("INVALID_FRAME");
    }
    return {jpeg: frame.jpeg, capturedAtMs: frame.capturedAtMs, source, mimeType: "image/jpeg"};
  };
  // No UI vehicle-status gate. Native live eligibility remains mandatory,
  // confirmed by the trusted adapter; unknown eligibility is not permission.
  if (mode !== "recorded") {
    const available = await provider.nativeLiveAvailable(options);
    if (available === true) {
      try {
        return normalize(await provider.captureNativeLiveFrame(options), "live");
      } catch (error) {
        if (mode === "live" || !["LIVE_UNAVAILABLE", "LIVE_TIMEOUT"].includes(error?.code)) throw error;
      }
    } else if (mode === "live") {
      throw new Error("LIVE_UNAVAILABLE");
    }
  }
  if (signal?.aborted) throw new Error("CAPTURE_CANCELLED");
  const frame = await provider.latestRecordedFrame(options);
  if (!frame) throw new Error("NO_RECORDED_FRAME");
  return normalize(frame, "recorded");
}
