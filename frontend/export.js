"use strict";
// ================= export: the finished film as it is, for a platform, or for a video editor =================
const EX={to:[],look:"fill",cuts:["6","15"],subs:[],open:""};  // the last choice; to: the platforms, in the order they are made; cuts: the lengths of shorter versions; subs: languages for more subtitles; open: the line that is open
const fullLength=()=>planned()+(F.settings.card?+F.settings.card_sec:0), cutLengths=()=>F.scenes.length>1?["6","15","30","60"].filter(n=>n<fullLength()*.85):[];
const alike=p=>Math.abs(p.w/p.h*F.size[1]/F.size[0]-1)<.03;  // the film has this shape already
const newSubs=()=>EX.subs.filter(k=>!F.subtitles.includes(k));  // chosen, and not there yet
// Most people want the film or a version for a platform. The rest is a line each, and one of them is open at a time.
const fold=(k,name,about,html)=>`<details name="export" data-fold="${k}"${EX.open===k?" open":""}><summary><h3>${name}</h3><span class="dust small">${about}</span></summary>${html}</details>`;
document.addEventListener("toggle",e=>{const k=e.target.dataset?.fold; if(k) EX.open=e.target.open?k:EX.open===k?"":EX.open;},true);
function exportDialog(b){
  if(!b.closest("#toast")) EX.open=b.dataset.v||"";  // "Your files are ready": the line they were ordered from is still open
  if(!EX.to.length) EX.to=[Object.keys(O.platforms).find(k=>alike(O.platforms[k]))||"tiktok"];
  const d=$("#dialog"); d.className="export"; d.onclose=()=>{d.innerHTML="";}; paintExport(); d.showModal();
}
function paintExport(){
  const picked=EX.to.map(k=>O.platforms[k]), sec=fullLength(), over=new Set(picked.flatMap(p=>p.limits.filter(([most])=>sec>most).slice(-1).map(x=>x[1]))), old=!F.built, off=old||busy()?" disabled":"", cuts=cutLengths(), n=cuts.filter(x=>EX.cuts.includes(x)).length, subs=newSubs();
  const get=(file,name,label,main)=>`<a class="btn${main?" primary":""}" href="${url(file)}" download="${esc(name)}" aria-label="${label}: ${esc(name)}">${icon("download")}${label}</a>`;
  const pressed=(k,v)=>`data-act="exporting" data-f="${k}" data-v="${v}" aria-pressed="${EX[k].includes(v)}"`;
  $("#dialog").innerHTML=`<div class="shead"><h2>Export</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>
    <section><div><h3>The film</h3><p class="dust">One video file, as you see it here.</p></div>${get(F.file,F.title+".mp4","Download",!F.exports.length)}</section>`
    +F.exports.map(x=>{const p=O.platforms[x.to]; return x.to==="review"?`<section class="made"><div><h3>For review, version ${F.review.sent.at(-1).no}</h3><p class="dust">One page with the film. The answer goes under Notes.</p></div>${reviewLink(x,true)}</section>`:p?`<section class="made"><div><h3>${esc(p.name)}</h3><p class="dust">${p.w}×${p.h}${alike(p)?"":x.look==="fit"?", whole picture":", frame filled"}</p></div>${get(x.file,`${F.title} (${p.name}).mp4`,"Download",true)}</section>`
      :`<section class="made"><div><h3>For a video editor</h3><p class="dust">Clips, sound tracks and a timeline</p></div>${get(x.file,F.title+" (editor).zip","Download zip",true)}</section>`;}).join("")
    +(old?`<p class="note warn">The film does not have your last changes yet. Update it to make a new export.</p>`:"")
    +`<h3>For platforms</h3><p class="dust">Choose one or several.</p><div class="shapes" role="group" aria-label="Platforms">${Object.entries(O.platforms).map(([k,{name,w,h}])=>{const u=20/Math.max(w,h); return `<button type="button" ${pressed("to",k)} title="${w}×${h}"><i style="width:${w*u}px;height:${h*u}px"></i>${esc(name)}</button>`;}).join("")}</div>`
    +(picked.every(alike)?"":`<div class="seg" role="group" aria-label="How the picture fits">${[["fill","Fill the frame"],["fit","Whole picture"]].map(([v,n])=>`<button type="button" ${pressed("look",v)}>${n}</button>`).join("")}</div>
      <p class="dust small">${EX.look==="fit"?"The picture keeps its shape, on a blurred copy of itself.":can("faces")?"What does not fit is cut off. Faces stay in view.":`What does not fit is cut off, the middle stays. To keep faces in view, get face recognition on the <a href="#/models">Models page</a>.`}</p>`)
    +(over.size?`<p class="note warn">This film is ${clock(sec)} long. ${[...over].map(esc).join(" ")}</p>`:"")
    +`<div class="btnrow"><button type="button" data-act="export" data-v="platform"${picked.length?off:" disabled"}>${picked.length>1?`Make ${picked.length} versions`:"Make this version"}</button><span class="dust small">${picked.length===1?`${picked[0].w}×${picked[0].h}. `:""}Captions, title and logo are drawn for each frame.</span></div>
    ${cuts.length?fold("shorter","Shorter versions",`${cuts.join(", ")} seconds`,`<p class="dust">The writer chooses the scenes that matter and shortens the words. You see each version before it is made.</p>
    <div class="shapes" role="group" aria-label="Lengths">${cuts.map(x=>`<button type="button" ${pressed("cuts",x)}><b>${x}</b> seconds</button>`).join("")}</div>
    <div class="btnrow"><button type="button" data-act="shorter"${n?off:" disabled"}>${icon("cut")}${n>1?`Write ${n} versions`:"Write this version"}</button></div>`):""}
    ${F.subtitles.length?fold("subs","Subtitles","Files, other languages",`<p class="dust">One file for each language. On YouTube and in most players people choose theirs.</p>
    <div class="btnrow">${F.subtitles.map(k=>`<a class="btn" href="/film/${F.fid}/subtitles.srt?lang=${k}" download="${esc(F.title)}.${k}.srt" aria-label="Download the subtitles: ${esc(tongue(k))}">${icon("download")}${esc(tongue(k))}</a>`).join("")}</div>
    ${F.subtitles.length<Object.keys(O.langs).length?`<span class="lab" id="moresubs">More languages</span><div class="chips" role="group" aria-labelledby="moresubs">${Object.keys(O.langs).filter(k=>!F.subtitles.includes(k)).map(k=>`<button type="button" class="chip" ${pressed("subs",k)}>${esc(tongue(k))}</button>`).join("")}</div>
    <button type="button" data-act="moresubs"${subs.length?off:" disabled"}>${icon("globe")}${subs.length>1?`Translate into ${subs.length} languages`:subs.length?`Translate into ${esc(tongue(subs[0]))}`:"Choose more languages"}</button>`:""}`):""}
    ${fold("review","For review","Your client's notes and yes",`<p class="dust">One page with the film for whoever has to approve it. They open it in a browser, write notes at the right second, and send you their answer.</p>
    <button type="button" data-act="export" data-v="review"${off}>Make the page</button>`)}
    ${fold("editor","For a video editor","Resolve, Premiere",`<p class="dust">A zip for DaVinci Resolve or Premiere Pro: every scene as its own clip, voice, music and effects on separate tracks, the subtitles, and a timeline with the same cuts and transitions.</p>
    <button type="button" data-act="export" data-v="editor"${off}>Make the zip</button>`)}${postPart()}${parcelPart()}`;
}
async function startExport(what,body){
  try{await settle(); F=await api(`/film/${F.fid}/${what}`,body); stopping=false; goal="export"; $("#dialog").close(); paint(); paintFields(); poll();}catch(e){oops(e);}
}
const exportActs={
  exports:exportDialog, export:b=>startExport("export",{to:b.dataset.v==="platform"?EX.to:[b.dataset.v],look:EX.look}), moresubs:()=>startExport("subtitles",{langs:newSubs()}),
  exporting:b=>{const {f,v}=b.dataset; EX[f]=f==="look"?v:EX[f].includes(v)?EX[f].filter(x=>x!==v):[...EX[f],v]; paintExport(); $(`#dialog [data-f="${f}"][data-v="${v}"]`).focus();},
};
