"use strict";
// Better sound and picture for a video of the user's own: what improve.py measured, to choose from, and the way back to the user's own file.
const FAULTS={noise:"Background noise",hum:"Hum",echo:"Echo",quiet:"Voice too quiet",loud:"Too loud",uneven:"Uneven voice",clipping:"Cut-off loud moments",sharp:"Sharp S",
  dark:"Too dark",flat:"Pale and flat",cast:"Wrong colour",shaky:"Shaky camera",grainy:"Grain",detail:"Few details",upright:"Wide picture in an upright film"};
const FORCE=[[.4,"Lightly"],[.7,"Clearly"],[1,"Strongly"]];
let bettering=null;                                        // {id, got, on: the kinds to mend, by} while the choice is open
const betterAble=s=>F.mode==="edit"&&!s.photo&&!!current(s)?.source&&current(s).source!==current(s).clip;
const betterPanel=(s,run)=>{if(!betterAble(s)) return ""; const b=current(s).better;
  return (b?`<div class="mine better">${icon("check")}<span>Improved: ${esc(b.kinds.map(k=>(FAULTS[k]||k).toLowerCase()).join(", "))}</span><button type="button" class="quiet" data-act="unbetter" data-k="unbetter"${run}>Take back</button></div>`:"")
    +`<button class="wide" data-act="better" data-k="better"${run||(thinking?" disabled":"")} title="Slate Studio measures the clip and shows what could be better; nothing changes before you say so">${icon("spark")}${b?"Improve it differently":"Improve sound and picture"}</button>`;};
async function better(){
  const s=scene(); if(!s||busy()||atWork()) return; const {fid}=F; let got; thinking={fid,text:"Listening and looking at the clip…",live:"Measuring"}; paint(); paintFields();
  try{await settle(); got=await jobDone(await api(`/film/${fid}/improve`,{scene:s.id}));}catch(e){oops(e);}
  thinking=null; if(page==="film"){paint(); paintFields();} if(!got) return;
  if(page!=="film"||F.fid!==fid||!F.scenes.some(x=>x.id===s.id)) return toast("The clip was measured, but it is not open any more. Nothing was changed.");
  if(busy()) return toast("The film is being made now, so nothing was changed. Try again when it is done.");
  if(!got.findings.length) return toast("This clip is fine: nothing in its sound or picture needs mending.");
  const can=got.findings.filter(x=>x.settings.can!==false); bettering={id:s.id,got,by:got.strength,on:new Set(can.filter(x=>got.on.length?got.on.includes(x.kind):x.sure>=SURE).map(x=>x.kind))}; betterOpen();
}
function betterOpen(){
  const d=$("#dialog"), {got,by}=bettering; d.className="tidy"; d._html=null;
  const row=x=>{const can=x.settings.can!==false; return `<li><label${can?"":` class="cannot"`}><input type="checkbox" data-fault="${x.kind}"${can?"":" disabled"}><span><b>${FAULTS[x.kind]||esc(x.kind)}</b> <span class="dust small">${esc(x.why)}${x.kind==="detail"?can?`. Drawing it takes long: about ${Math.max(1,Math.round(x.settings.minutes))} min`:`. <a href="#/models">Get it on the Models page</a>`:""}</span></span></label></li>`;};
  d.innerHTML=`<h2>What should be better?</h2><p id="bettersum" role="status"></p><form method="dialog">${[["sound","Sound"],["picture","Picture"]].map(([k,name])=>{const list=got.findings.filter(x=>x.part===k); return `<section class="goes"><h3>${name}</h3>${list.length?`<ul>${list.map(row).join("")}</ul>`:`<p class="dust small">Nothing to mend here.</p>`}</section>`;}).join("")}
    <fieldset class="force"><legend>How much</legend>${FORCE.map(([v,name])=>`<label><input type="radio" name="force" value="${v}"${Math.abs(v-by)<.16?" checked":""}>${name}</label>`).join("")}</fieldset>
    <div class="end"><button value="">Cancel</button><button class="primary" value="yes" id="bettergo"></button></div></form>`;
  betterSum(); d.returnValue=""; d.onclose=()=>{d.className=""; const {id,on}=bettering, by=+(d.querySelector("[name=force]:checked")?.value||.7); bettering=null; if(d.returnValue==="yes") betterDo(id,[...on],by);}; d.showModal();
}
function betterSum(){
  const {on}=bettering, n=on.size; for(const b of $("#dialog").querySelectorAll("[data-fault]")) b.checked=on.has(b.dataset.fault);
  $("#bettersum").textContent=n?"Your own file stays as it is. You can go back to it at any time.":"Choose what should be better."; const go=$("#bettergo"); go.disabled=!n; go.textContent=n===1?"Improve 1 thing":`Improve ${n} things`;
}
async function betterDo(id,kinds,strength=.7){
  if(busy()) return; if(rolling) roll(false);
  try{await settle(); const v=await api(`/film/${F.fid}/improve/apply`,{scene:id,kinds,strength}); turned(v); stopping=false; goal=kinds.length?"improve":"unbetter"; old=false; F=v; ahead=true; paint(); paintFields(); poll();}catch(e){oops(e);}
}
document.addEventListener("change",e=>{const k=e.target.dataset?.fault; if(!bettering||!k) return; e.target.checked?bettering.on.add(k):bettering.on.delete(k); betterSum();});
const betterActs={better,unbetter:()=>betterDo(sel,[])};
