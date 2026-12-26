"use strict";
// ================= tells the user that a long job has ended while they look at something else =================
let toldOf=null, marked=false, tellTo="";    // the ended jobs this page knows; the title has a mark for them; where "Show" leads
const canTell=()=>"Notification" in window&&isSecureContext;
const tells=()=>canTell()&&Notification.permission==="granted"&&localStorage.getItem("slate.tell")!=="off";
const tellButton=()=>canTell()&&Notification.permission==="default"?`<button type="button" class="quiet" data-act="tellme" data-k="tellme" title="Tell me when it is done">${icon("bell")}<span>Tell me</span></button>`:"";
const tellMatter=matter=>!canTell()?"":Notification.permission==="denied"?matter("When a long job is done","Your browser does not let this page tell you. Allow notifications beside the address of the page.")
  :matter("When a long job is done",`${tells()?"You get a notification when you are looking at something else.":"Slate Studio can tell you, also when you are in another program."} A page of Slate Studio must stay open.`,`<button type="button" data-act="tellme" data-k="tellme" data-v="${tells()?"off":"on"}">${icon("bell")}${tells()?"Do not tell me":"Tell me when it is done"}</button>`);
const away=()=>document.hidden||!document.hasFocus();
function endedJobs(list=[]){ // from health(): the long jobs that ended lately
  const key=j=>j.id+j.at, news=toldOf?list.filter(j=>!toldOf.has(key(j))):[]; toldOf=new Set(list.map(key));
  for(const j of news){
    const room=j.kind==="film"?madeIn(j.mode):roomOf(j.kind), bad=j.status==="error"; if(!room) continue;
    const to=j.kind==="film"?"#/film/"+j.id:`#/make/${room.id}${bad&&j.kind!=="dub"?"":"/"+j.id}`, name=j.title||room.name;
    const what=bad?"It stopped with an error. Open it to see why.":j.kind==="film"&&j.what!=="film"?DONE[j.what]||"This step is done.":"It is ready.";
    if(away()){
      marked=true; if(!document.title.startsWith("● ")) document.title="● "+document.title;
      if(tells()) try{const n=new Notification(name,{body:what,tag:key(j),icon:"/static/mark.svg"}); n.onclick=()=>{window.focus(); go(to); n.close();};}catch{}  // some phones have the word but not the thing
    }
    else if((j.kind==="film"||j.kind==="dub")&&location.hash!==to){tellTo=to; toast(`${name}: ${what}`,"goto","Show");}  // quick.js tells of the others
  }
}
const unmark=()=>{if(!marked||away()) return; marked=false; if(!(page==="film"&&busy())) document.title=document.title.replace(/^● /,"");};  // a running film has the same mark
window.addEventListener("focus",unmark); document.addEventListener("visibilitychange",unmark);
// ---- what is being made, and what waits for its turn: in the menu of every page (jobs in /health) ----
const jobsOpen=()=>$("#dialog").open&&$("#dialog").className==="jobs";
const jobRoom=j=>j.kind==="film"?madeIn(j.mode):roomOf(j.kind), jobName=j=>j.title||jobRoom(j)?.name||"A short task";
const jobPlace=j=>j.kind==="film"?"#/film/"+j.id:`#/make/${jobRoom(j).id}${j.kind==="dub"?"/"+j.id:""}`;
function paintJobs(){
  const all=H?.jobs||[], some=all.filter(j=>!(page==="film"&&F?.fid===j.id)), first=some[0], more=some.length-1;  // an open film shows its own work itself
  document.querySelectorAll(".atjobs").forEach(b=>{b.hidden=!first; if(!first) return;
    const say=[first.active?more?"":first.step:"Waiting",more?`${more} more ${more>1?"wait":"waits"}`:""].filter(Boolean).join(", "); b.title=`${jobName(first)}: ${first.step}`;
    b.setAttribute("aria-label",`${some.length} being made: ${jobName(first)}. ${say}`); put(b,`<i${first.active?` class="run"`:""}></i><span><b>${esc(jobName(first))}</b><small>${esc(say)}</small></span><em>${some.length}</em>`);});
  if(!jobsOpen()) return;
  const row=j=>{const room=jobRoom(j), name=esc(jobName(j)), ends=j.step==="Stopping", say=ends?"Stopping":j.active?j.step+(j.left>30?`, ${about(j.left)} left`:""):"Waits for its turn";
    return `<li${j.active?` class="run"`:""}>${icon(room?.pic||"spark")}<div>${room?`<a href="${jobPlace(j)}" data-act="tojob" data-k="to${j.id}">${name}</a>`:`<b>${name}</b>`}<small class="dust">${esc(say)}${j.from?`<br>Ordered on ${esc(j.from)}`:""}</small></div>${room||j.title?`<button type="button" class="stop" data-act="dropjob" data-id="${j.id}" data-k="stop${j.id}" aria-label="Stop ${name}"${ends?" disabled":""}>Stop</button>`:""}</li>`;};
  put($("#dialog"),`<div class="shead"><h2>Being made</h2><form method="dialog"><button class="icon quiet" data-k="close" aria-label="Close" autofocus>${icon("x")}</button></form></div>
    ${all.length?`<p class="dust">One thing at a time, because there is one graphics card. You can go on working, or close this page: Slate Studio itself must keep running.</p><ul>${all.map(row).join("")}</ul>${tellButton()}`
    :`<p>Nothing is being made right now. What is ready is in <a href="#/work" data-act="tojob">Your work</a>.</p>`}`);
}
// ---- files of Slate's own that are damaged (broken in /health) ----
const BROKEN=[[/\.job\.json$/,"A film"],[/_dub\.json$/,"A dubbed video"],[/_post\.\S*$/,"The post texts and review notes of a film"],[/[\\/]entry\.json$/,"Something in your library"],[/[\\/]brand\.json$/,"A brand"],[/[\\/]flows[\\/]/,"A workflow"],
  [/[\\/]settings\./,"Your settings: folders, phones and API keys"],[/[\\/]favourites\./,"Your favourites"],[/[\\/]projects\./,"Your projects: what belongs to which"],[/[\\/]presets\./,"Your presets"],[/[\\/]names\./,"How names are said"],
  [/[\\/]keys\./,"Your Civitai and Hugging Face keys"],[/[\\/]models\./,"What is known about your models"],[/[\\/]downloads\./,"Which downloads were not finished"],[/[0-9a-f]{12}\.json$/,"What you asked for in something you made"]];
const brokenNew=()=>{let told=[]; try{told=JSON.parse(localStorage.getItem("slate.broken"))||[];}catch{} return (H.broken||[]).filter(p=>!told.includes(p));};
const tellActs={
  tobackup:()=>{$("#dialog").close(); acts.bringback();},
  broken:async()=>{const d=$("#dialog"), all=brokenNew(), what=p=>(BROKEN.find(([r])=>r.test(p))||[0,"A file"])[1]; if(d.open) await closed(); d.className="trash"; d._html=null;
    d.onclose=()=>{d.className=""; if(d.returnValue==="ok"){try{localStorage.setItem("slate.broken",JSON.stringify(H.broken));}catch{} banner();} d.returnValue="";};
    d.innerHTML=`<div class="shead"><h2>Damaged files</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>
      <p class="dust">This happens when the power fails while something is saved, or when a disk wears out. What cannot be read is still where it was, or beside it under a new name. Nothing was written over it.</p>
      <ul>${all.map(p=>`<li><div><b>${what(p)}</b><span class="dust small path">${esc(p)}</span></div></li>`).join("")}</ul>
      <p>A backup brings back your library, brands, presets, names and workflows. A film comes back from the file you saved of it, or from a copy of your disk.</p>
      <form method="dialog" class="btnrow" style="margin-top:14px">${FAR?"":`<button type="button" data-act="tobackup">Bring back a backup</button>`}<button class="${FAR?"":"quiet"}" value="ok">Do not tell me again</button></form>`; d.showModal();},
  jobs:async()=>{const d=$("#dialog"); if(d.open) await closed(); d.className="jobs"; d.onclose=()=>{d.className="";}; d.innerHTML=""; d._html=null; d.showModal(); paintJobs(); d.querySelector("[data-k=close]").focus(); health();},
  tojob:(b,e)=>{e.preventDefault(); $("#dialog").close(); go(b.getAttribute("href"));},
  dropjob:async b=>{b.disabled=true; const {id}=b.dataset; try{const stops=await stopJob(id); if(stops&&F?.fid===id) stopping=true; if(!jobsOpen()) acts.jobs(); else health();}catch(e){b.disabled=false; oops(e);}},
  tellme:async b=>{
    if(b.dataset.v==="off") localStorage.setItem("slate.tell","off");
    else{localStorage.removeItem("slate.tell"); toast(await Notification.requestPermission()==="granted"?"Slate Studio tells you when a long job is done.":"Your browser did not allow it.");}
    if(enginesOpen()) paintEngines(); paintJobs(); if(page==="film") paint(); paintOrders();},
  goto:()=>{$("#toast").hidden=true; go(tellTo);},
};
