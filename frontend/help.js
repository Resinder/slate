"use strict";
// The help: a short guide that points at the parts of the open page, and "Ask Slate". Both come from docs/help.md.
// It lies beside the work and blocks nothing: the page can be used while it is open, and Esc closes it.
const guide={parts:null,key:"",at:"",open:false,mine:false,off:false,seen:[],asking:false,reply:null}; let guideTimer=0;  // at: the element of the step that is shown; mine: the user opened it; reply: what the server said
try{guide.off=localStorage.getItem("slate.guide.off")==="1"; const l=JSON.parse(localStorage.getItem("slate.guide.seen")); if(Array.isArray(l)) guide.seen=l;}catch{}
const guideKeep=()=>{try{localStorage.setItem("slate.guide.off",guide.off?"1":""); localStorage.setItem("slate.guide.seen",JSON.stringify(guide.seen));}catch{}};  // a browser may refuse to store
const guideKey=()=>page==="film"?F?.mode==="edit"?"timeline":"storyboard":page==="dub"?"lines":page==="flow"?"form":["films","quick","dubs","flows"].includes(page)?location.hash.split("/")[2]:page;
const guidePart=(id=guide.key)=>guide.parts?.find(p=>p.id===id);
const guideSpot=at=>{const el=[...document.querySelectorAll(at)].find(e=>e.offsetWidth&&e.offsetHeight); return el?.closest(".field,label")||el;};
const guideSteps=()=>(guidePart()?.steps||[]).filter(s=>guideSpot(s.at));  // what is not on the page now is left out
const guideLoad=async()=>{guide.parts||=(await api("/help")).parts;};

function guideArrive(){ // route() calls it: a page is open
  const key=guideKey(); clearTimeout(guideTimer); if(key===guide.key&&guide.open) return paintGuide();
  Object.assign(guide,{key,at:""}); if(guide.open) guide.mine?paintGuide(true):guideClose(); guideTimer=setTimeout(guideOffer,900,key,12);
}
async function guideOffer(key,tries){ // by itself once on every page, but never over a dialog and never while somebody types
  if(guide.off||guide.open||guide.seen.includes(key)||guideKey()!==key||page==="quick"&&/[0-9a-f]{12}$/.test(location.hash)) return;  // nor over a finished result that was opened
  try{await guideLoad();}catch{return;}
  if(!guidePart(key)) return;
  if(!guideSteps().length||$("#dialog").open||document.activeElement?.matches("input,textarea,select")){if(tries) guideTimer=setTimeout(guideOffer,1500,key,tries-1); return;}
  if(!guide.open&&guideKey()===key) guideOpen(false);
}
function guideOpen(mine){
  Object.assign(guide,{open:true,mine,at:""}); $("#guide").hidden=false; $("#helpme").setAttribute("aria-expanded","true"); paintGuide(true); guideFollow(); if(mine) $("#guide").focus();
}
function guideClose(){
  const back=$("#guide").contains(document.activeElement); guide.open=false; $("#guide").hidden=$("#spot").hidden=true; const b=$("#helpme"); b.setAttribute("aria-expanded","false"); if(back) b.focus();
}
function paintGuide(show=false){ // show: another step, so its place comes into view
  const steps=guideSteps(), n=Math.max(0,steps.findIndex(s=>s.at===guide.at)), s=steps[n], g=$("#guide"); guide.at=s?.at||"";
  $("#guidename").textContent=guidePart()?.title||"Help"; $("#guideauto").checked=!guide.off;
  if(s&&!guide.seen.includes(guide.key)){guide.seen.push(guide.key); guideKeep();}
  put($("#guidestep"),!s?"":`<div class="ticks" aria-hidden="true">${steps.map((_,i)=>`<i${i<=n?` class="on"`:""}></i>`).join("")}</div><h3>${esc(s.title)}</h3>${s.text?`<p>${esc(s.text)}</p>`:""}
    <div class="btnrow">${n?`<button type="button" class="quiet" data-act="helpstep" data-v="-1" data-k="guideback">Back</button>`:""}<span class="dust small">${n+1} of ${steps.length}</span><button type="button" data-act="helpstep" data-v="1" data-k="guidenext">${n<steps.length-1?"Next":"Done"}</button></div>`);
  if(!s||!show) return;
  const el=guideSpot(s.at), phone=innerWidth<=700, r=el.getBoundingClientRect(); $("#spot").innerHTML="<i></i>";  // a new one plays its movement again
  if(r.top<0||r.top>innerHeight*(phone?.35:.8)) el.scrollIntoView({block:phone?"start":"center",behavior:calm.matches?"auto":"smooth"});
  const w=g.offsetWidth+28; g.classList.toggle("left",!phone&&r.right>innerWidth-w&&r.top<g.offsetHeight+60&&r.left>w+parseFloat(getComputedStyle(document.body).paddingLeft));  // not over what it points at
}
function guideFollow(){ // the frame stays on its place while the page scrolls, grows or is painted again
  if(!guide.open) return; if(!guide.at&&guideSteps().length) paintGuide(true);  // the page was still loading
  const el=guide.at&&guideSpot(guide.at), box=$("#spot"); requestAnimationFrame(guideFollow); box.hidden=!el||$("#dialog").open; if(box.hidden) return;
  const r=el.getBoundingClientRect(), x=Math.max(4,r.left-8), y=Math.max(4,r.top-8), w=Math.min(innerWidth-4,r.right+8)-x, h=Math.min(innerHeight-4,r.bottom+8)-y; if(w<16||h<16){box.hidden=true; return;}
  Object.assign(box.style,{left:x+"px",top:y+"px",width:w+"px",height:h+"px"});
}
// ---- Ask Slate ----
const guideLink=p=>p?.to&&p.to!==location.hash?`<a class="btn" href="${esc(p.to)}">${icon("right")}Go to ${esc(guide.parts.find(x=>x.to===p.to).title)}</a>`:"";
function paintReply(){
  const r=guide.reply, b=$("#helpform button"); b.disabled=guide.asking;
  if(guide.asking) return put($("#guidereply"),`<p><span class="live">Reading the help</span></p><p class="dust small">The writer loads first, so this can take a minute.</p>`);
  if(!r) return put($("#guidereply"),"");
  if(r.answer) return put($("#guidereply"),`${r.known?"":`<p class="flag">The help does not cover this.</p>`}<p class="told">${esc(r.answer)}</p>${r.known?guideLink(guidePart(r.id)):""}<p class="dust small">Written by the local language model from the help. It can be wrong.</p>`);
  const fits=r.parts.map(id=>guidePart(id)).filter(Boolean), list=fits.length?fits:[guidePart()].filter(Boolean);
  put($("#guidereply"),r.why==="found"?"":`<p>${r.why==="busy"?"Slate Studio is working now, so the writer cannot answer.":"The writer did not answer."} ${fits.length?"These parts of the help fit your question:":list.length?"Nothing in the help fits these words. This is about the page you are on:":"Nothing in the help fits these words. Try other words, in English."}</p>`
    +list.map((p,i)=>`<details${i?"":" open"}><summary>${esc(p.title)}</summary><p class="told">${esc(p.text)}</p>${guideLink(p)}</details>`).join(""));
}
async function askSlate(form){
  const question=form.elements.question.value.trim(); if(guide.asking) return; if(!question) return form.elements.question.focus();
  guide.asking=true; paintReply();
  try{await guideLoad(); const r=await api("/help/ask",{question,page:guideKey()||""}); guide.reply=r.job_id?await jobDone(r):r;}catch(e){guide.reply=null; oops(e);}
  guide.asking=false; paintReply();
}
// ---- the report of a problem: what the server knows, and what went wrong in this page ----
const trips=[], tripped=e=>{trips.push(`${location.hash||"#/"} ${e?.stack||e}`.slice(0,600)); if(trips.length>5) trips.shift();};
addEventListener("error",e=>tripped(e.error||e.message)); addEventListener("unhandledrejection",e=>tripped(e.reason));
Object.assign(acts,together(acts,{
  report:async()=>{
    let text; try{text=(await api("/report")).text;}catch(e){return oops(e);}
    text+=`\n\n--- the page\n${[navigator.userAgent,...trips].join("\n")}`;
    const d=$("#dialog"); if(d.open) await closed(); d.className="report"; d.onclose=()=>{d.className="";};
    d.innerHTML=`<div class="shead"><h2>Problem report</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div><p class="dust">Slate Studio sends this nowhere. Your keys and your user name are left out, but words from your films can stand in it: read it before you give it to somebody.</p>
      <textarea readonly aria-label="Report">${esc(text)}</textarea><div class="end"><a class="btn quiet" href="https://github.com/Resinder/slate-studio/issues/new?template=bug.yml" target="_blank" rel="noopener noreferrer">Write to the makers on GitHub</a><button type="button" class="primary" data-act="copytext" data-v="${esc(text)}">${icon("copy")}Copy</button></div>`;
    d.showModal();},
  helpme:async()=>{if(guide.open) return guideClose(); try{await guideLoad();}catch(e){return oops(e);} guide.key=guideKey(); guideOpen(true);},
  helpstep:b=>{const steps=guideSteps(), s=steps[steps.findIndex(s=>s.at===guide.at)+ +b.dataset.v]; if(!s) return guideClose(); guide.at=s.at; paintGuide(true); if(!$("#guide").contains(document.activeElement)) $("[data-k=guidenext]").focus();},
  helpauto:b=>{guide.off=!b.checked; guideKeep();},
}));
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&guide.open&&!e.defaultPrevented&&!$("#dialog").open&&!$(":is(#menu,#deeds):popover-open")) guideClose();});
