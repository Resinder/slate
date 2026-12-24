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
const tellActs={
  tellme:async b=>{
    if(b.dataset.v==="off") localStorage.setItem("slate.tell","off");
    else{localStorage.removeItem("slate.tell"); toast(await Notification.requestPermission()==="granted"?"Slate Studio tells you when a long job is done.":"Your browser did not allow it.");}
    if(enginesOpen()) paintEngines(); if(page==="film") paint(); paintOrders();},
  goto:()=>{$("#toast").hidden=true; go(tellTo);},
};
