"use strict";
// The 3D room's result: an object to turn around. Google's model-viewer shows it (viewer/); it is loaded with the first object, not with the page.
const viewOf=x=>url(x.id+".view.png");        // the object on a clear ground, as the server saw it
const standing=x=>`<img class="stood" src="${viewOf(x)}" alt="" loading="lazy">`;
function solidHtml(x){
  if(!customElements.get("model-viewer")&&!$("#solidjs")){
    const s=Object.assign(document.createElement("script"),{id:"solidjs",src:"/static/viewer/model-viewer-umd.min.js",onerror:()=>s.remove()}); document.head.append(s);  // until it is there, the picture is
  }
  return `<model-viewer data-id="${x.id}" src="${url(x.file)}" alt="${esc(x.title)}" camera-controls touch-action="pan-y" interaction-prompt="none" camera-orbit="25deg 75deg auto" shadow-intensity=".7"><img slot="poster" src="${viewOf(x)}" alt=""></model-viewer>
    <p class="note small">Drag to turn it, scroll or pinch to come closer. What you do with it next starts from the side you see.</p>`;
}
async function solidSeen(x){ // a picture of it: as it stands on the screen, or else as it was first seen
  const v=$("model-viewer"); if(v?.dataset.id===x.id&&v.loaded) return v.toBlob({mimeType:"image/png"});
  const r=await fetch(viewOf(x)); if(!r.ok) throw new Error("This file is not there any more."); return r.blob();
}
const solidActs={
  solidsave:async b=>{const x=library.find(x=>x.id===b.dataset.id); try{const f=await fetched(x), a=Object.assign(document.createElement("a"),{href:URL.createObjectURL(f),download:f.name}); a.click(); setTimeout(()=>URL.revokeObjectURL(a.href),9000);}catch(e){oops(e);}},
};
