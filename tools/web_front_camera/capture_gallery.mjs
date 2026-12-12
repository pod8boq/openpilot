// Front camera MVP: one gallery item per successful capture, local session only.
// capturePhoto({signal}) is the authenticated web adapter to captureFrontCamera.
// It returns {jpeg: Uint8Array, capturedAtMs: number, source: "live"|"recorded"}.
// No automatic upload or persistence. A new capture never replaces an older one.
export function appendCapture(items, frame, id) {
  if (!(frame?.jpeg instanceof Uint8Array) || frame.jpeg.length < 4 ||
      frame.jpeg[0] !== 255 || frame.jpeg[1] !== 216 ||
      frame.jpeg.at(-2) !== 255 || frame.jpeg.at(-1) !== 217 ||
      !Number.isFinite(frame.capturedAtMs) || frame.capturedAtMs <= 0 ||
      !["live","recorded"].includes(frame.source)) throw Error("INVALID_CAPTURE");
  if (items.some(p=>p.id===id)) throw Error("DUPLICATE_ID");
  return [{id, jpeg:frame.jpeg.slice(), capturedAtMs:frame.capturedAtMs, source:frame.source}, ...items];
}
export function photoFilename(photo) {
  return "comma-front-"+new Date(photo.capturedAtMs).toISOString().replace(/[:.]/g,"-")+"-"+photo.id+".jpg";
}
export function mountCaptureGallery(root,{capturePhoto}) {
  const doc=root.ownerDocument, section=doc.createElement("section");
  section.style.cssText="display:grid;gap:12px;color:inherit;font:inherit";
  section.innerHTML='<button type="button" data-capture style="padding:14px;border:0;border-radius:12px;background:#2878d9;color:white;font-weight:bold">Capture Image</button><div role="status" aria-live="polite" data-status></div><div style="display:flex;justify-content:space-between;align-items:center"><strong>Captured Photos</strong><div style="display:flex;gap:10px;align-items:center"><span data-count>0 photos</span><button type="button" data-clear disabled>Clear</button></div></div><div data-list style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr));gap:12px"></div>';
  root.append(section);
  const q=s=>section.querySelector(s), capture=q("[data-capture]"), status=q("[data-status]"), list=q("[data-list]"), clear=q("[data-clear]");
  let items=[], seq=0, controller=null, disposed=false;
  const urls=new Set();
  function addCard(photo) {
    const url=URL.createObjectURL(new Blob([photo.jpeg],{type:"image/jpeg"}));urls.add(url);
    const card=doc.createElement("article");
    card.style.cssText="display:grid;gap:8px;padding:10px;background:#20252e;color:#f4f6fa;border-radius:12px";
    const image=doc.createElement("img");image.src=url;image.alt="Front camera capture "+photo.id;image.style.cssText="width:100%;aspect-ratio:16/9;object-fit:contain;background:#111;border-radius:8px";
    const info=doc.createElement("small");info.textContent=new Date(photo.capturedAtMs).toLocaleString("th-TH",{timeZone:"Asia/Bangkok"})+" ICT · "+(photo.source==="live"?"Live frame":"Recorded frame");
    const save=doc.createElement("a");save.href=url;save.download=photoFilename(photo);save.textContent="↓ Save Photo";save.style.cssText="display:block;text-align:center;border:1px solid #8290a5;border-radius:8px;padding:10px;color:inherit;text-decoration:none";
    card.append(image,info,save);list.prepend(card);
  }
  async function requestCapture() {
    if (disposed || controller) return;
    const c=new AbortController();controller=c;capture.disabled=true;clear.disabled=true;status.textContent="Capturing…";
    try {
      const frame=await capturePhoto({signal:c.signal});
      if (disposed||c.signal.aborted) return;
      const next=appendCapture(items,frame,String(++seq));
      addCard(next[0]);items=next;
      q("[data-count]").textContent=items.length+" photos";status.textContent="Photo captured";
    } catch(e) { if(!disposed&&!c.signal.aborted)status.textContent="Capture failed — please retry"; }
    finally {controller=null;if(!disposed){capture.disabled=false;clear.disabled=items.length===0;}}
  }
  function clearPhotos() {
    if(disposed||controller||!items.length)return false;
    for(const u of urls)URL.revokeObjectURL(u);
    urls.clear();items=[];list.replaceChildren();q("[data-count]").textContent="0 photos";clear.disabled=true;status.textContent="Gallery cleared";return true;
  }
  clear.addEventListener("click",clearPhotos);
  capture.addEventListener("click",requestCapture);
  return {capture:requestCapture,clear:clearPhotos,count:()=>items.length,destroy(){disposed=true;controller?.abort();for(const u of urls)URL.revokeObjectURL(u);urls.clear();items=[];section.remove();}};
}
