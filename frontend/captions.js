"use strict";
// Captions for videos of the user's own: have it written down what is said (captions.py), correct the words by hand, and see where the apps put their buttons over an upright film.
// Parts of the picture that each app covers: top, right, bottom, left. The apps publish no such sizes for ordinary videos: these are what guides measured on 1080 x 1920, and the larger number where they differ. SAFE in titles.py keeps the captions out of all of them.
const ZONES={TikTok:[.056,.111,.167,.056],Reels:[.115,.078,.219,.033],Shorts:[.15,.089,.156,.045]};
let zone=""; try{zone=localStorage.getItem("slate.zone")||""; if(!ZONES[zone]) zone="";}catch{}
const tall=()=>F.size[1]>1.6*F.size[0];
const zoneChips=()=>tall()?`<span class="lab">Buttons of the apps</span>`+chips("zone","Show the buttons of an app",[["","Hide"],...Object.keys(ZONES).map(k=>[k,k,`What ${k} covers`])],zone)+`<p class="note small">Shows over the picture about where the app has its buttons and texts. Captions stay out of all three. This is never drawn into the film.</p>`:"";
function seeZone(){zoneOver($("#screen>:is(video,img,.rough)"),$("#view"),onFilm()); const i=$("[data-sample=caption]"); if(i) zoneOver(i,i.parentElement,!i.hidden);}
function zoneOver(pic,host,on){ // over a picture as it is on the page, which may be smaller than the room it has
  let box=host?.querySelector(":scope>.zone"); const z=ZONES[zone]; if(!z||!pic||!tall()||!on) return box?.remove();
  if(!box){box=document.createElement("div"); box.className="zone"; box.setAttribute("role","img"); host.append(box); zoneSize.observe(host);}
  if(box._pic!==pic){if(box._pic) zoneSize.unobserve(box._pic); box._pic=pic; zoneSize.observe(pic);}
  const a=host.getBoundingClientRect(), b=pic.getBoundingClientRect(), k=Math.min(b.width/F.size[0],b.height/F.size[1]), w=F.size[0]*k, h=F.size[1]*k;
  box.style.cssText=`left:${b.left-a.left+(b.width-w)/2}px;top:${b.top-a.top+(b.height-h)/2}px;width:${w}px;height:${h}px;--t:${z[0]*100}%;--r:${z[1]*100}%;--b:${z[2]*100}%;--l:${z[3]*100}%`;
  box.setAttribute("aria-label",`What ${zone} covers of the picture`); put(box,`<i></i><i></i><i></i><i></i><b>${zone}</b>`);
}
const zoneSize=new ResizeObserver(()=>{if(page==="film"&&F) seeZone();});

// ---------------- what is said in a video of the user's own ----------------
const anyHeard=()=>F.scenes.some(s=>s.written), silentClips=()=>F.scenes.filter(s=>tidyAble(s)&&!s.written).length;
const captionButton=(s,run)=>tidyAble(s)?`<button class="wide" data-act="captions" data-k="captions"${run} title="${s.written?"Read and correct what was heard":"Slate Studio writes down what is said, word by word"}">${icon("text")}${s.written?"Correct the captions":"Captions"}</button>`:"";
const captionAll=()=>{const n=silentClips(); return n?`<button type="button" class="full" data-act="captionsall" data-k="captionsall">${icon("text")}${n===1?"Captions for your video":`Captions for your ${n} videos`}</button>`:"";};
const listenIn=label=>field(label,`<select data-heardin>${opt("","Find out","")}${langs("")}</select>`);
function captionsAsk(id,back){ // id: a clip, "" for every video that nobody listened to yet; back: it was heard before, and this opens its lines again as they were typed
  if(busy()) return; const d=$("#dialog"), ok=can("dub"); d.className="tidy"; d._html=null;
  d.innerHTML=`<h2>${back?"Listen again?":id?"Captions for this clip":"Captions for your videos"}</h2><p class="dust">${back?"All that is said in this video is written down anew. Your corrections are lost, also those you have not saved.":"Slate Studio listens and writes down what is said. Each word lights up when it is spoken, and you can correct every line afterwards."}</p>
    <form method="dialog">${ok?listenIn("They speak"):needs("Writing down what is said","Dubbing")}<div class="end"><button value="">Cancel</button>${ok?`<button class="primary" value="yes">${back?"Listen again":"Write captions"}</button>`:""}</div></form>`;
  d.returnValue=""; d.onclose=()=>{d.className=""; if(d.returnValue==="yes") render("hear",id,$("[data-heardin]").value); else back?.();}; d.showModal();
}
let hearing=null;                                           // {id, got} while the words of a clip are open
async function captions(typed){ // typed: the lines as they were left for “Listen again”
  const s=scene(); if(!s||busy()) return; if(!s.written) return captionsAsk(s.id); const {fid}=F; let got;
  try{await settle(); got=await api(`/film/${fid}/heard/${s.id}`);}catch(e){return oops(e);}
  if(page!=="film"||F.fid!==fid||sel!==s.id||$("#dialog").open) return;
  hearing={id:s.id,got}; const d=$("#dialog"), begin=ends(current(s))[0], speed=current(s).speed||1; d.className="tidy heard"; d._html=null;
  d.innerHTML=`<h2>What is said</h2><p class="dust">Correct what was misheard. The times stay with the words. An empty line is not shown.</p><form method="dialog">
    ${got.lines.length?`<ul>${got.lines.map((l,n)=>{const at=clock(Math.max(0,l.start/speed-begin)); return `<li><button type="button" class="quiet icon" data-act="heardplay" data-n="${n}" title="Listen" aria-label="Listen at ${at}">${icon("play")}</button><textarea rows="${Math.min(4,Math.ceil(l.text.length/42))}" maxlength="2000" lang="${esc(got.language)}" dir="auto" data-heard="${n}" aria-label="Said at ${at}">${esc(typed?.[n]??l.text)}</textarea></li>`;}).join("")}</ul>`:`<p class="note small">Nothing is said in this part of the video.</p>`}
    <div class="end"><button value="again" class="quiet">Listen again</button><button value="">Cancel</button><button class="primary" value="yes">Save</button></div></form>`;
  d.returnValue=""; d.onclose=()=>{d.className=""; tidyEar.pause(); const {id,got}=hearing, all=[...d.querySelectorAll("[data-heard]")]; hearing=null;
    if(d.returnValue==="again"){const typed=all.map(x=>x.value); return captionsAsk(id,()=>captions(typed));}
    const lines=got.lines.flatMap((l,n)=>all[n].value.trim()===l.text?[]:[{from:l.from,to:l.to,was:l.text,text:all[n].value.trim()}]); if(d.returnValue==="yes"&&lines.length) captionsSave(id,lines);}; d.showModal();
}
async function captionsSave(id,lines){
  if(busy()) return; const {fid}=F; let v; try{await settle(); v=await api(`/film/${fid}/heard/${id}`,{lines});}catch(e){return oops(e);}
  if(page!=="film"||F.fid!==fid) return; ahead=true; drawn++; took(v,"The captions are corrected.");
}
function heardPlay(n){const l=hearing?.got.lines[n], src=l&&url(hearing.got.sound); if(!l) return; if(tidyEar.getAttribute("src")!==src) tidyEar.src=src; tidySkip={from:l.start,to:l.end-1,cut:false}; tidyEar.currentTime=Math.max(0,l.start-.15); tidyEar.play().catch(oops);}
const captionActs={captions:()=>captions(),captionsall:()=>captionsAsk(""),heardplay:b=>heardPlay(+b.dataset.n),zone:b=>{zone=b.dataset.v; try{localStorage.setItem("slate.zone",zone);}catch{} paintFields(); seeZone();}};
