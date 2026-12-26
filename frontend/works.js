"use strict";
// ================= your work: everything that was made, how it is sorted out, and doing one thing with many (also in the library) =================
// Uses home.js (work, workTile, kitOf, tiled) and trash.js (gone, repaint, letGoOf). What is chosen is marked in place, without a repaint, so that no video starts anew.
let showing="", seeking="", wearing="", inProject="";  // the open filter ("*": the favourites), the words looked for, the brand, the project
let listed=[], pickedLast="";            // the works, or the entries of the library, on the page, as they stand there; where a range begins
const handful=new Set();
const ORDERS={new:["Newest first",(a,b)=>b.at-a.at],old:["Oldest first",(a,b)=>a.at-b.at],name:["By name",(a,b)=>byName(a.title??a.name,b.title??b.name)]};
// how the lists stand, also those of the library and the models; this browser remembers it
const LISTED={work:"new",kept:"new",models:"name",fits:"popular",found:"popular",brands:"new",flows:"name",hide:false,works:true}; try{Object.assign(LISTED,JSON.parse(localStorage.getItem("slate.lists")));}catch{}
const relist=(list,v)=>{LISTED[list]=v; try{localStorage.setItem("slate.lists",JSON.stringify(LISTED));}catch{}};
const inTurn=(all,orders,list)=>{const by=(orders[LISTED[list]]||Object.values(orders)[0])[1]; return by?[...all].sort(by):all;};
const orderPick=(list,orders,more="")=>`<select data-k="order-${list}" data-list="${list}" aria-label="Order"${more}>${Object.entries(orders).map(([k,[name]])=>opt(k,name,orders[LISTED[list]]?LISTED[list]:Object.keys(orders)[0])).join("")}</select>`;
// A field above a shorter list: it hides what does not match, without a repaint. items: a selector in the same page or dialog. Short lists have none.
const noMouse=matchMedia("(pointer:coarse)").matches; // a phone or a tablet: nothing to drop, paste or click with
// Safari on iPhone and iPad zooms into every field with small letters and stays there. This stops only that: two fingers still zoom
if(/iPhone|iPad/.test(navigator.platform)||(/Mac/.test(navigator.platform)&&navigator.maxTouchPoints>1)) document.querySelector("[name=viewport]").content+=",maximum-scale=1";
const sifts={}, touchy=noMouse?" autofocus":"";  // touchy: on a button beside the field, so that no keyboard covers the list when a dialog opens
const siftBox=(list,n,what,items)=>n>8||sifts[list]?`<input type="search" data-sift="${list}" data-items="${items}" data-k="sift${list}" aria-label="Search ${what}" placeholder="Search" value="${esc(sifts[list]||"")}">`:"";
function sift(list){
  const i=document.querySelector(`[data-sift=${list}]`); if(!i) return; sifts[list]=i.value;
  const root=i.closest("dialog,.page"), all=[...root.querySelectorAll(i.dataset.items)]; let left=0;
  for(const x of all) if(!(x.hidden=!hasWords([...x.querySelectorAll("h2,h3,b,.dust")].map(y=>y.textContent).join(" "),i.value))) left++;
  let none=root.querySelector(".sifted"); if(!none&&all.length) all[0].parentElement.after(none=Object.assign(document.createElement("p"),{className:"dust sifted",role:"status"})); if(none) none.textContent=left?"":"Nothing matches.";
}
document.addEventListener("input",e=>{if(e.target.dataset.sift) sift(e.target.dataset.sift);});
const things=n=>n===1?"1 thing":n+" things";

function workPage(){
  page="work"; document.title="Your work · Slate Studio"; handful.clear();
  app.innerHTML=`<div class="page"><div class="mhead"><h1>Your work</h1><div class="btnrow"><button type="button" class="quiet" data-act="trash" data-k="trash">${icon("trash")}Recently deleted</button><input type="search" id="seek" aria-label="Search your work" placeholder="Search" value="${esc(seeking)}"></div></div><div id="all"></div>${pickBar}</div>`;
  $("#seek").oninput=e=>{seeking=e.target.value; tilesUpTo=STRETCH; paintAll();}; $("#all").onchange=e=>{tilesUpTo=STRETCH; if(e.target.id==="ofbrand") wearing=e.target.value; else if(e.target.id==="ofproject") inProject=e.target.value; else relist("work",e.target.value); paintAll(); if(e.target.id==="ofproject") openSerial();}; if(work.length) paintAll(); paintWork().then(()=>{if(page==="work"&&inProject) openSerial();});
}
function paintAll(){
  const worn=brandList().filter(b=>work.some(x=>x.brand===b.id)); if(!worn.some(b=>b.id===wearing)) wearing="";
  const projects=projectNames(); if(!projects.includes(inProject)) inProject="";
  const here=work.filter(x=>(!wearing||x.brand===wearing)&&(!inProject||x.project===inProject)), found=here.filter(x=>hasWords(`${x.title} ${x.project||""} ${x.asked?.topic||""} ${x.about||""}`,seeking));
  const fits=(x,id)=>!id||(id==="*"?x.starred:x.room===id), n=id=>found.filter(x=>fits(x,id)).length, shown=inTurn(found.filter(x=>fits(x,showing)),ORDERS,"work");
  put($("#all"),!work.length&&!serials.length?`<div class="empty">${icon("work")}<h2>Nothing made yet</h2><p>Films, clips, pictures, music and voices are kept here.</p><a class="btn primary" href="#/">Make the first one</a></div>`
    :`<div class="chips" role="group" aria-label="Show">${[{id:"",name:"All"},{id:"*",name:"Favourites"},...ROOMS].filter(r=>!r.id||r.id===showing||here.some(x=>fits(x,r.id))).map(r=>`<button type="button" class="chip" data-act="show" data-k="s${r.id}" data-v="${r.id}" aria-pressed="${r.id===showing}">${r.id==="*"?icon("star"):""}${r.name} <span class="dust">${n(r.id)}</span></button>`).join("")}
      <span class="selects">${projects.length?`<select id="ofproject" data-k="ofproject" aria-label="Project">${opt("","All projects",inProject)}${projects.map(p=>opt(p,p,inProject)).join("")}</select>`:""}${worn.length?`<select id="ofbrand" data-k="ofbrand" aria-label="Brand">${opt("","All brands",wearing)}${worn.map(b=>opt(b.id,b.name,wearing)).join("")}</select>`:""}${orderPick("work",ORDERS)}</span></div>`
    +(inProject?projectHead()+serialPart():"")+(shown.length?`${inProject?"":`<h2 class="sr">What you made</h2>`}${tilesOf(shown)}`:showing==="*"?`<p class="dust">No favourites yet. The three dots on a tile add one.</p>`:inProject&&!here.length?`<p class="dust">No episode yet.</p>`:`<p class="dust">Nothing matches.</p>`));
  offerPicks(shown);
}

// ---- projects: what belongs together, by a name (projects.py) ----
const projectNames=()=>[...new Set([...work.map(x=>x.project).filter(Boolean),...serials])].sort(byName);
function projectHead(){
  const ready=work.filter(x=>x.project===inProject&&kitOf(x));
  return `<div class="shelf ofproject"><h2>${esc(inProject)}</h2><div class="btnrow">${serialHead()}<button type="button" class="quiet" data-act="nameproject" data-k="nameproject">${icon("pen")}Rename</button>${gathering===inProject?"":`<button type="button" data-act="gatherin" data-k="gatherin">${icon("plus")}Make something for it</button>`}${ready.length?`<a class="btn" href="/works.zip?ids=${ready.map(x=>x.id)}" download>${icon("download")}Download the project</a>`:""}<button type="button" class="quiet" data-act="dropproject" data-k="dropproject">${icon("x")}Remove the project</button></div></div>`;
}
function openProject(name){inProject=name; showing=seeking=wearing=""; go("#/work");}
// Making something for a project: until the user stops it, everything new goes in. It holds for this tab.
let gathering=""; try{gathering=sessionStorage.getItem("slate.project")||"";}catch{}
function gatherFor(name){gathering=name; try{sessionStorage.setItem("slate.project",name);}catch{} paintGather();}
function paintGather(){const html=gathering&&page!=="film"?`<span>Everything new goes into “${esc(gathering)}”.</span><button type="button" class="quiet" data-act="gatherend">Stop</button>`:""; put($("#gather"),html); $("#gather").hidden=!html;}
const gather=id=>{if(gathering) api("/projects",{ids:[id],name:gathering}).catch(oops);};  // id: what was just ordered; it need not be ready yet
let disbanded=null;                        // the project that was removed last, for Undo: {ids, name}
let filing=[], filedIn="";               // what is on its way into a project, and the one that got something last
async function projectDialog(ids){
  try{await loadWork();}catch(e){return oops(e);}
  const now=new Set(work.filter(x=>ids.includes(x.id)).map(x=>x.project||"")), names=projectNames(), d=$("#dialog"); filing=ids; d.className="offer"; d.onclose=()=>{d.innerHTML="";};
  d.innerHTML=`<div class="shead"><h2>${names.length?"Put in which project?":"Put in a project"}</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>
    ${names.length?`<div class="uses">${names.map(p=>`<button type="button" data-act="fileinto" data-v="${esc(p)}"${now.size===1&&now.has(p)?" disabled":""}>${icon("work")}<span>${esc(p)}</span><small class="dust">${now.size===1&&now.has(p)?"It is in here":things(work.filter(x=>x.project===p).length)}</small></button>`).join("")}</div>`:`<p class="dust">A project keeps together what belongs together: the film, the poster and the music of one client or campaign.</p>`}
    <form method="dialog" id="newproject">${field(names.length?"Or a new one":"Its name",`<input type="text" name="project" required maxlength="60" autocomplete="off" placeholder="Spring campaign">`)}
    <div class="end">${[...now].some(Boolean)?`<button type="button" class="quiet" data-act="fileinto" data-v="">Take out of ${now.size===1?"the project":"their projects"}</button>`:""}<button${names.length?"":' class="primary"'}>Make the project</button></div></form>`;
  $("#newproject").onsubmit=e=>{const name=e.target.elements.project.value.trim(); if(name) fileInto(name); else e.preventDefault();}; d.showModal(); (d.querySelector(".uses button:enabled")||$("#newproject input")).focus();
}
async function fileInto(name){
  const ids=filing; try{filedIn=(await api("/projects",{ids,name})).name; const what=ids.length===1?"It is":things(ids.length)+" are"; filedIn?toast(`${what} in “${filedIn}” now.`,"seeproject","Show"):toast(`${what} in no project any more.`); await repaint();}catch(e){oops(e);}
}

// ---- choosing several ----
const picksHere=()=>page==="library"?$("#kept"):page==="work"?$("#all"):null;
const pickBar=`<div id="picked" role="region" aria-label="What you chose"></div>`;
function offerPicks(shown){listed=shown; handful.forEach(id=>{if(!shown.some(x=>x.id===id)) handful.delete(id);}); paintPicked();}  // nothing is deleted that nobody sees
const pickButton=x=>`<button type="button" class="icon pickit" role="checkbox" aria-checked="false" data-act="pickit" data-id="${x.id}" data-k="p${x.id}" title="Choose" aria-label="Choose ${esc((x.title??x.name).slice(0,60))}">${icon("check")}</button>`;
function paintPicked(){
  const all=picksHere(), made=page==="work", n=handful.size, chosen=listed.filter(x=>handful.has(x.id)), starred=n&&chosen.every(x=>x.starred), files=chosen.filter(kitOf); if(!all) return;
  all.classList.toggle("picking",!!n);
  all.querySelectorAll(".pickit").forEach(b=>{const on=handful.has(b.dataset.id); b.setAttribute("aria-checked",on); b.closest(".tile").classList.toggle("on",on);});
  put($("#picked"),n?`<b role="status">${n} chosen</b>${n<listed.length?`<button type="button" class="quiet" data-act="pickall" data-k="pickall">Choose all ${listed.length}</button>`:""}<span class="gap"></span>
    ${made?`<button type="button" data-act="starall" data-k="starall" data-v="${starred?"":1}">${icon("star")}${starred?"Remove from favourites":"Add to favourites"}</button>
    <button type="button" data-act="fileall" data-k="fileall" aria-haspopup="dialog">${icon("work")}Project</button>`:""}
    ${made&&files.length?`<a class="btn" href="${files.length===1?esc(kitOf(files[0])):`/works.zip?ids=${files.map(x=>x.id)}`}" download="${files.length===1&&!kitOf(files[0]).endsWith(".zip")?esc(saveAs(files[0])):""}"${files.length<n?` title="${things(n-files.length)} without a finished file stay${n-files.length===1?"s":""} out"`:""}>${icon("download")}Download</a>`:""}
    <button type="button" data-act="removeall" data-k="removeall">${icon("trash")}Delete</button>
    <button type="button" class="quiet icon" data-act="pickno" data-k="pickno" title="Choose nothing" aria-label="Choose nothing">${icon("x")}</button>`:"");
}
function pickAt(id,range){
  const at=i=>listed.findIndex(x=>x.id===i), from=at(pickedLast), to=at(id), on=!handful.has(id);
  for(const x of range&&from>=0?listed.slice(Math.min(from,to),Math.max(from,to)+1):[listed[to]]) if(x) on?handful.add(x.id):handful.delete(x.id);
  pickedLast=id; paintPicked();
}
// once something is chosen, a click on another tile chooses it too instead of opening it
document.addEventListener("click",e=>{const a=handful.size&&picksHere()?.contains(e.target)&&e.target.closest(".tile>:is(a,.open)"); if(!a||e.ctrlKey||e.metaKey) return; e.preventDefault(); e.stopImmediatePropagation(); pickAt(a.closest(".tile").querySelector(".pickit").dataset.id,e.shiftKey);});
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&handful.size&&picksHere()&&!$("#dialog").open&&!$("#deeds:popover-open")) worksActs.pickno();});

async function star(ids,on){
  try{await api("/favourites",{ids,on}); toast(on?`${ids.length===1?"It is one of":things(ids.length)+" are"} your favourites now.`:"Not among your favourites any more."); await repaint();}catch(e){oops(e);}
}
const worksActs={
  show:b=>{showing=b.dataset.v; tilesUpTo=STRETCH; paintAll();},
  pickit:(b,e)=>pickAt(b.dataset.id,e.shiftKey),
  pickthis:b=>{if(!handful.has(b.dataset.id)) pickAt(b.dataset.id);},
  pickall:()=>{listed.forEach(x=>handful.add(x.id)); paintPicked();},
  pickno:()=>{const back=pickedLast; handful.clear(); paintPicked(); $(`.pickit[data-k="p${back}"]`)?.focus({preventScroll:true});},
  starone:b=>star([b.dataset.id],!!b.dataset.v),
  starall:b=>star([...handful],!!b.dataset.v),
  fileone:b=>projectDialog([b.dataset.id]),
  fileall:()=>projectDialog([...handful]),
  fileinto:async b=>{const name=b.dataset.v; await closed(); await fileInto(name);},
  seeproject:()=>{$("#toast").hidden=true; openProject(filedIn);},
  gatherin:()=>{gatherFor(inProject); go("#/");},
  gatherend:()=>{gatherFor(""); if(page==="work") paintAll(); intoPage();},
  nameproject:async()=>{
    const was=inProject, name=await askText("Rename the project","","Rename",false,was); if(!name||name===was) return;
    const other=projectNames().find(p=>p!==was&&folded(p)===folded(name)); if(other&&!await ask("Put both projects together?",`There is already a project “${other}”. All that is in “${was}” goes there.`,"Put together","Cancel","primary")) return;
    try{inProject=(await api("/projects/name",{was,name:other||name})).name; if(gathering===was) gatherFor(inProject); await loadWork(); toast("Renamed."); paintAll(); openSerial();}catch(e){inProject=was; oops(e);}
  },
  dropproject:async()=>{
    const name=inProject; try{disbanded={name,...await api("/projects?name="+encodeURIComponent(name),undefined,"DELETE")}; if(gathering===name) gatherFor(""); inProject=""; await loadWork(); paintAll(); intoPage(); toast(`“${name}” is no ${disbanded.was?"series":"project"} any more. Everything in it is still here.`,"backproject","Undo");}catch(e){oops(e);}
  },
  backproject:async()=>{$("#toast").hidden=true; try{await api("/projects",disbanded); toast("It is back."); openProject(disbanded.name);}catch(e){oops(e);}},
  removeall:async b=>{
    const ids=[...handful], done=[], at=page==="library"?"/library/":"/item/"; let error=null; b.disabled=true;
    for(const id of ids){letGoOf(id); try{await api(at+id,undefined,"DELETE"); done.push(id);}catch(e){error=e;}}
    if(done.length) gone=done; handful.clear();
    toast((done.length?`${things(done.length)} ${done.length===1?"is":"are"} deleted. `:"")+(error?`${things(ids.length-done.length)} could not be deleted: ${error.message}`:""),done.length?"undelete":"","Undo"); await repaint(); intoPage();
  },
};
