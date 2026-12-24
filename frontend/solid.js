"use strict";
// The 3D room's result: an object to turn around. Google's model-viewer shows it (viewer/); it is loaded with the first object, not with the page.
const viewOf=x=>url(x.id+".view.png");        // the object on a clear ground, as the server saw it
const standing=x=>`<img class="stood" src="${viewOf(x)}" alt="" loading="lazy">`;
function solidHtml(x){
  if(!customElements.get("model-viewer")&&!$("#solidjs")){
    const s=Object.assign(document.createElement("script"),{id:"solidjs",src:"/static/viewer/model-viewer-umd.min.js",onerror:()=>s.remove()}); document.head.append(s);  // until it is there, the picture is
  }
  return `<model-viewer data-id="${x.id}" src="${url(x.file)}" alt="${esc(x.title)}" camera-controls touch-action="pan-y" interaction-prompt="none" camera-orbit="${x.yaw??25}deg 75deg auto" shadow-intensity=".7"><img slot="poster" src="${viewOf(x)}" alt=""></model-viewer>
    <p class="note small">Drag to turn it, scroll or pinch to come closer. What you do with it next starts from the side you see.</p>`;
}
async function solidSeen(x){ // a picture of it: as it stands on the screen, or else as it was first seen
  const v=$("model-viewer"); if(v?.dataset.id===x.id&&v.loaded) return v.toBlob({mimeType:"image/png"});
  const r=await fetch(viewOf(x)); if(!r.ok) throw new Error("This file is not there any more."); return r.blob();
}
function turnDialog(x){ // it begins with the side on the screen
  const d=$("#dialog"), v=$("model-viewer"), yaw=v?.dataset.id===x.id&&v.loaded?v.getCameraOrbit().theta*180/Math.PI%360:x.yaw??25;
  d.className="turning"; d.returnValue="";
  d.innerHTML=`<div class="shead"><h2>Turntable video</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>
    <p>It turns round once and ends where it began, so the video can run in a loop. It begins with the side you see now.</p>
    <form method="dialog"><div class="pair">${field("Shape",`<select name="shape">${opts(["16:9","9:16","1:1","4:5"],"16:9",{"16:9":"Wide 16:9","9:16":"Tall 9:16","1:1":"Square 1:1","4:5":"Feed 4:5"})}</select>`)}${field("Seconds",`<select name="seconds">${opts([4,6,10,15],6)}</select>`)}</div>
      ${field("Colour behind it",`<input type="color" name="ground" value="#e8e4dc">`)}
      <div class="field"><span class="lab">Or your own picture behind it (optional)</span>${drop("file","A picture: drop it here or click",ACCEPT.image)}</div>
      <div class="end"><button value="">Cancel</button><button class="primary" value="yes">Make the video</button></div></form>`;
  d.onclose=async()=>{
    if(d.returnValue!=="yes") return; const fd=new FormData(d.querySelector(":scope>form")); if(!fd.get("file").size) fd.delete("file"); fd.set("yaw",yaw.toFixed(1));
    try{const {job_id:id}=await api(`/object/${x.id}/turn`,fd); going.push({id,kind:"video",title:x.title}); watch(); go("#/make/video");}catch(e){oops(e);}
  };
  d.showModal();
}
const solidActs={
  solidturn:b=>turnDialog(library.find(x=>x.id===b.dataset.id)),
  solidsave:async b=>{const x=library.find(x=>x.id===b.dataset.id); try{const f=await fetched(x), a=Object.assign(document.createElement("a"),{href:URL.createObjectURL(f),download:f.name}); a.click(); setTimeout(()=>URL.revokeObjectURL(a.href),9000);}catch(e){oops(e);}},
};
