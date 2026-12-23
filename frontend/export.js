"use strict";
// ================= export: the finished film as it is, for a platform, or for a video editor =================
const EX={to:"",look:"fill"};  // the last choice
const alike=p=>Math.abs(p.w/p.h*F.size[1]/F.size[0]-1)<.03;  // the film has this shape already
function exportDialog(){
  EX.to||=Object.keys(O.platforms).find(k=>alike(O.platforms[k]))||"tiktok";
  const d=$("#dialog"); d.className="export"; d.onclose=()=>{d.innerHTML="";}; paintExport(); d.showModal();
}
function paintExport(){
  const p=O.platforms[EX.to], x=F.export, sec=planned()+(F.settings.card?+F.settings.card_sec:0), over=p.limits.filter(([most])=>sec>most).pop(), old=F.status!=="done", off=old||busy()?" disabled":"";
  const get=(file,name,label,main)=>`<a class="btn${main?" primary":""}" href="${url(file)}" download="${esc(name)}" aria-label="${label}: ${esc(name)}">${icon("download")}${label}</a>`;
  const pressed=(k,v)=>`data-act="exporting" data-f="${k}" data-v="${v}" aria-pressed="${EX[k]===v}"`;
  $("#dialog").innerHTML=`<div class="shead"><h2>Export</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>
    <section><div><h3>The film</h3><p class="dust">One video file, as you see it here.</p></div>${get(F.file,F.title+".mp4","Download",!x)}</section>`
    +(x?`<section class="made"><div><h3>${x.to==="editor"?"For a video editor":esc(O.platforms[x.to]?.name||"Your export")}</h3><p class="dust">Your last export is ready.</p></div>${x.to==="editor"?get(x.file,F.title+" (editor).zip","Download zip",true):get(x.file,`${F.title} (${O.platforms[x.to]?.name||x.to}).mp4`,"Download",true)}</section>`:"")
    +(old?`<p class="note warn">The film does not have your last changes yet. Update it to make a new export.</p>`:"")
    +`<h3>For a platform</h3><div class="shapes" role="group" aria-label="Platform">${Object.entries(O.platforms).map(([k,{name,w,h}])=>{const u=20/Math.max(w,h); return `<button type="button" ${pressed("to",k)} title="${w}×${h}"><i style="width:${w*u}px;height:${h*u}px"></i>${esc(name)}</button>`;}).join("")}</div>`
    +(alike(p)?"":`<div class="seg" role="group" aria-label="How the picture fits">${[["fill","Fill the frame"],["fit","Whole picture"]].map(([v,n])=>`<button type="button" ${pressed("look",v)}>${n}</button>`).join("")}</div>
      <p class="dust small">${EX.look==="fit"?"The picture keeps its shape, on a blurred copy of itself.":can("faces")?"What does not fit is cut off. Faces stay in view.":`What does not fit is cut off, the middle stays. To keep faces in view, get face recognition on the <a href="#/models">Models page</a>.`}</p>`)
    +(over?`<p class="note warn">This film is ${clock(sec)} long. ${esc(over[1])}</p>`:"")
    +`<div class="btnrow"><button type="button" data-act="export" data-v="platform"${off}>Make this version</button><span class="dust small">${p.w}×${p.h}. Captions, title and logo are drawn for this frame.</span></div>
    <h3>For a video editor</h3><p class="dust">A zip for DaVinci Resolve or Premiere Pro: every scene as its own clip, voice, music and effects on separate tracks, the subtitles, and a timeline with the same cuts and transitions.</p>
    <button type="button" data-act="export" data-v="editor"${off}>Make the zip</button>`;
}
async function startExport(to){
  try{await settle(); F=await api(`/film/${F.fid}/export`,{to,look:EX.look}); forget(); stopping=false; goal="export"; $("#dialog").close(); paint(); paintFields(); poll();}catch(e){oops(e);}
}
const exportActs={
  exports:exportDialog, export:b=>startExport(b.dataset.v==="editor"?"editor":EX.to),
  exporting:b=>{const {f,v}=b.dataset; EX[f]=v; paintExport(); $(`#dialog [data-f="${f}"][data-v="${v}"]`).focus();},
};
