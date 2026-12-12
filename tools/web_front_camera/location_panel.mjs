// Mount beneath the front camera panel. getLocation must call the authenticated
// application backend; never use browser geolocation as the vehicle location.
export function mountLocationPanel(root, {getLocation}) {
  const doc=root.ownerDocument;
  const panel=doc.createElement("section");
  panel.setAttribute("aria-label","Last known vehicle location");
  panel.style.cssText="background:#20252e;color:#f4f6fa;padding:16px;border-radius:14px;display:grid;gap:10px;font:inherit";
  panel.innerHTML='<header style="display:flex;align-items:center;justify-content:space-between;gap:8px"><strong>Last Known Location</strong><button type="button" data-refresh>Refresh</button></header><div data-status role="status" aria-live="polite">Not connected</div><div style="display:grid;grid-template-columns:1fr 1fr;gap:12px"><div>Latitude<br><strong data-lat>—</strong></div><div>Longitude<br><strong data-lon>—</strong></div></div><small data-time>Last update: —</small><small data-accuracy></small><div style="display:flex;gap:8px;flex-wrap:wrap"><a data-map target="_blank" rel="noopener noreferrer" hidden>Open Google Maps</a><a data-street target="_blank" rel="noopener noreferrer" hidden>Street View</a></div>';
  root.append(panel);
  const q=(s)=>panel.querySelector(s);
  let active;
  const clear=()=>{q("[data-lat]").textContent="—";q("[data-lon]").textContent="—";q("[data-time]").textContent="Last update: —";q("[data-accuracy]").textContent="";for(const s of ["[data-map]","[data-street]"]){q(s).hidden=true;q(s).removeAttribute("href")}};
  const refresh=async()=>{
    active?.abort();const controller=new AbortController();active=controller;
    clear();q("[data-status]").textContent="Getting vehicle location…";
    try{
      const data=await getLocation({signal:controller.signal});
      if(controller.signal.aborted)return;
      const l=data?.location;
      if(!l || !["RECENT","LAST_KNOWN"].includes(data.status) || !Number.isFinite(l.latitude)||!Number.isFinite(l.longitude)||Math.abs(l.latitude)>90||Math.abs(l.longitude)>180||!Number.isFinite(l.timestampMs)||l.timestampMs<=0||l.timestampMs>Date.now()+5000){q("[data-status]").textContent="Vehicle location unavailable";return;}
      q("[data-lat]").textContent=l.latitude.toFixed(6);q("[data-lon]").textContent=l.longitude.toFixed(6);
      q("[data-status]").textContent=data.status==="RECENT"?"Recent GPS fix":"Last known GPS fix (not live)";
      q("[data-time]").textContent="Last update: "+new Date(l.timestampMs).toLocaleString("th-TH",{timeZone:"Asia/Bangkok"})+" (ICT)";
      if(Number.isFinite(l.accuracyM)&&l.accuracyM>=0)q("[data-accuracy]").textContent="GPS accuracy: ±"+l.accuracyM.toFixed(0)+" m";
      const query=encodeURIComponent(l.latitude+","+l.longitude);
      q("[data-map]").href="https://www.google.com/maps/search/?api=1&query="+query;
      q("[data-street]").href="https://www.google.com/maps/@?api=1&map_action=pano&viewpoint="+query;
      q("[data-map]").hidden=false;q("[data-street]").hidden=false;
    }catch(e){if(!controller.signal.aborted)q("[data-status]").textContent="Location unavailable — check connection";}
  };
  q("[data-refresh]").addEventListener("click",refresh);
  return {refresh,destroy(){active?.abort();panel.remove();}};
}
