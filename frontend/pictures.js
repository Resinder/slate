"use strict";
// A new film from the user's own pictures and videos: they stand in the brief in the order of the scenes.
let pics=[];                         // {file,url}
const picRow=()=>{const off=writing?" disabled":""; return pics.length?`<ol class="pics" aria-label="Your pictures and videos, one scene for each">${pics.map((p,i)=>`<li><div class="pic">${isVideo(p.file)?`<video src="${p.url}#t=0.1" preload="metadata" muted playsinline aria-label="${esc(p.file.name)}"></video>`:`<img src="${p.url}" alt="${esc(p.file.name)}">`}<span class="badge">${i+1}</span></div>
  <button type="button" class="quiet icon" data-act="earlier" data-i="${i}" title="Move earlier" aria-label="Move file ${i+1} earlier"${i?off:" disabled"}>${icon("left")}</button><button type="button" class="quiet icon" data-act="later" data-i="${i}" title="Move later" aria-label="Move file ${i+1} later"${i<pics.length-1?off:" disabled"}>${icon("right")}</button><button type="button" class="quiet icon" data-act="nopic" data-i="${i}" title="Remove" aria-label="Remove file ${i+1}"${off}>${icon("x")}</button></li>`).join("")}</ol>`:"";};
function addPics(files){
  const room=O.max_pictures-pics.length; if(files.length>room) toast(`Slate Studio uses at most ${O.max_pictures} files.`);
  pics.push(...files.slice(0,room).map(file=>({file,url:URL.createObjectURL(file)}))); if(page==="films"){paintBrief(); $("[data-act=addpics]").focus();}
}
function clearPics(){pics.forEach(p=>URL.revokeObjectURL(p.url)); pics=[];}
async function filmFromPics(){
  const fd=new FormData(); for(const p of pics) fd.append("refs",p.file);
  for(const k of ["mode","synopsis","cta","style","brand","series"]) fd.set(k,DRAFT[k]); fd.set("looks",JSON.stringify(DRAFT.looks)); for(const e of stars()) fd.append("cast",e.id); fd.set("settings",JSON.stringify(DRAFT.settings));
  const v=await penned(await api("/film/pictures",fd)); clearPics(); return v;
}
function movePic(b,by){const i=+b.dataset.i; pics.splice(i+by,0,...pics.splice(i,1)); paintBrief(); (document.querySelector(`[data-act=${b.dataset.act}][data-i="${i+by}"]:enabled`)||$(`[data-act=nopic][data-i="${i+by}"]`)).focus();}
const pictureActs={
  addpics:()=>{const f=document.createElement("input"); Object.assign(f,{type:"file",accept:ACCEPT.picture,multiple:true,onchange:()=>addPics([...f.files])}); f.click();},
  earlier:b=>movePic(b,-1), later:b=>movePic(b,1),
  nopic:b=>{const [p]=pics.splice(+b.dataset.i,1); URL.revokeObjectURL(p.url); paintBrief(); ($(`[data-act=nopic][data-i="${Math.min(+b.dataset.i,pics.length-1)}"]`)||$("[data-act=addpics]")).focus();},
};
