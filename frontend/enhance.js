"use strict";
// Breaths, long pauses, filler words and words said twice in a video of the user's own: what enhance.py found, to choose from, and the cut.
const FOUND={breath:["Breaths","breath","breaths"],pause:["Long pauses","pause","pauses"],filler:["Filler words","filler word","filler words"],repeat:["Said twice","word said twice","words said twice"],false_start:["Begun again","broken start","broken starts"]};
const SURE=.7; let tidying=null;                            // {id, got, on: the ids that go} while the choice is open
const tidyAble=s=>F.mode==="edit"&&!s.photo&&!!current(s)?.source&&!!current(s).sound&&!s.mute;
const lostOf=list=>list.reduce((a,x)=>a+x.to-x.from,0);
async function tidy(){
  const s=scene(); if(!s||busy()||atWork()) return; const {fid}=F; let got; thinking={fid,text:"Listening for breaths and pauses…",live:"Listening"}; paint(); paintFields();
  try{await settle(); got=await jobDone(await api(`/film/${fid}/enhance`,{scene:s.id}),j=>{if(thinking&&j.step&&j.step!==thinking.text){thinking.text=j.step; if(page==="film") paint();}});}catch(e){oops(e);}
  thinking=null; if(page==="film"){paint(); paintFields();} if(!got) return;
  if(page!=="film"||F.fid!==fid||!F.scenes.some(x=>x.id===s.id)) return toast("Slate Studio has listened, but the clip is not open any more. Nothing was changed.");
  if(busy()) return toast("The film is being made now, so nothing was changed. Try again when it is done.");
  if(!got.findings.length) return toast(got.words?"Nothing to take out: no breaths, long pauses or filler words were found.":"Nothing to take out: no breaths or long pauses were found.");
  tidying={id:s.id,got,on:new Set(got.findings.filter(x=>x.sure>=SURE).map(x=>x.id))}; tidyOpen();
}
function tidyOpen(){
  const d=$("#dialog"), {got}=tidying, long=t=>`${Math.floor(t/60)}:${(t%60).toFixed(1).padStart(4,"0")}`, begin=ends(current(F.scenes.find(s=>s.id===tidying.id)))[0]; d.className="tidy"; d._html=null;
  d.innerHTML=`<h2>What should go?</h2><p id="tidysum" role="status"></p><form method="dialog">${Object.entries(FOUND).map(([k,[name]])=>{const list=got.findings.filter(x=>x.kind===k); if(!list.length) return "";
    return `<section class="kind"><div class="row"><label><input type="checkbox" data-tidy="${k}"><b>${name}</b><span class="dust small" data-count="${k}"></span></label><button type="button" class="quiet" data-act="tidymore" aria-expanded="false" aria-label="Show each: ${name}">Show</button></div><ul hidden>${list.map(x=>`<li><label><input type="checkbox" data-found="${x.id}"><span><b>${x.words?`“${esc(x.words)}”`:`${(x.to-x.from).toFixed(1)} s`}</b> <span class="dust small">at ${long(x.from-begin)}${x.sure<SURE?", perhaps":""}. ${esc(x.why)}</span></span></label><button type="button" class="quiet icon" data-act="tidyhear" data-id="${x.id}" title="Listen to this place" aria-label="Listen at ${long(x.from-begin)}">${icon("play")}</button></li>`).join("")}</ul></section>`;}).join("")}
    ${check(`id="tidyzoom"`,true,"Hide the jumps in the picture","Every second piece is a little larger, as if there were two cameras.")}
    ${got.words?"":needs("Hearing filler words and repeats","Dubbing")}
    <div class="end"><button value="">Cancel</button><button class="primary" value="yes" id="tidygo"></button></div></form>`;
  tidySum(); d.returnValue=""; d.onclose=()=>{d.className=""; tidyEar.pause(); const {id,got,on}=tidying; tidying=null; if(d.returnValue==="yes") tidyCut(id,got.findings.filter(x=>on.has(x.id)),$("#tidyzoom").checked);}; d.showModal();
}
function tidySum(){ // the boxes and the words after a change
  const {got,on}=tidying, all=got.findings.filter(x=>on.has(x.id)), sec=lostOf(all);
  for(const b of $("#dialog").querySelectorAll("[data-found]")) b.checked=on.has(b.dataset.found);
  for(const b of $("#dialog").querySelectorAll("[data-tidy]")){const list=got.findings.filter(x=>x.kind===b.dataset.tidy), n=list.filter(x=>on.has(x.id)); b.checked=n.length===list.length; b.indeterminate=!!n.length&&n.length<list.length; $(`#dialog [data-count=${b.dataset.tidy}]`).textContent=`${n.length} of ${list.length}, ${lostOf(n).toFixed(1)} s`;}
  $("#tidysum").textContent=all.length?`The clip gets ${sec.toFixed(1)} seconds shorter. No word is cut, and one undo brings everything back.`:"Choose what should go."; const go=$("#tidygo"); go.disabled=!all.length; go.textContent=all.length===1?"Cut 1 place":`Cut ${all.length} places`;
}
const tidyEar=new Audio(); let tidySkip=null;
tidyEar.addEventListener("timeupdate",()=>{const x=tidySkip; if(!x) return; if(x.cut&&!x.over&&tidyEar.currentTime>=x.from-.05){x.over=true; tidyEar.currentTime=x.to;} else if(tidyEar.currentTime>x.to+1.2) tidyEar.pause();});
function tidyHear(id){ // a little before it and after it: without it when it is chosen, else as it is
  const x=tidying?.got.findings.find(x=>x.id===id); if(!x) return; const src=url(tidying.got.sound); if(tidyEar.getAttribute("src")!==src) tidyEar.src=src;
  tidySkip={...x,cut:tidying.on.has(id),over:false}; tidyEar.currentTime=Math.max(0,x.from-1.2); tidyEar.play().catch(oops);
}
async function tidyCut(id,list,zoom){
  if(busy()||!list.length) return; const {fid}=F; let v; if(rolling) roll(false);
  try{await settle(); v=await api(`/film/${fid}/enhance/cut`,{scene:id,cuts:list.map(x=>[x.from,x.to]),zoom,follow:follows});}catch(e){return oops(e);}
  if(page!=="film"||F.fid!==fid) return; const {cut}=v; delete v.cut; F=v; turned(v); ahead=true; drawn++; sel=id; tone=null; also.clear(); $("#tracks")._html=null; paint(); paintFields(); if(onFilm()) show();
  toast(`${cut.seconds.toFixed(1)} s are gone, in ${cut.cuts} ${cut.cuts===1?"place":"places"}.${cut.left?` ${cut.left} stayed: the words between are too short to stand alone.`:""}`,"undo","Undo");
}
document.addEventListener("change",e=>{
  const {tidy:kind,found}=e.target.dataset||{}; if(!tidying||!(kind||found)) return;
  for(const x of tidying.got.findings) if(kind?x.kind===kind:x.id===found) e.target.checked?tidying.on.add(x.id):tidying.on.delete(x.id); tidySum();
});
const tidyActs={tidy,tidyhear:b=>tidyHear(b.dataset.id), tidymore:b=>{const ul=b.closest(".kind").querySelector("ul"); ul.hidden=!ul.hidden; b.setAttribute("aria-expanded",!ul.hidden); b.textContent=ul.hidden?"Show":"Hide";}};
