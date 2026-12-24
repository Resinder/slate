"use strict";
// ================= your work: everything that was made, how it is sorted out, and doing one thing with many =================
// Uses home.js (work, workTile, kitOf, tiled) and trash.js (gone, repaint, letGoOf). What is chosen is marked in place, without a repaint, so that no video starts anew.
let showing="", seeking="", wearing="", inOrder="new";  // the open filter ("*": the favourites), the words looked for, the brand, the order
let listed=[], pickedLast="";            // the works on the page, as they stand there; where a range begins
const handful=new Set();
const ORDERS={new:["Newest first",(a,b)=>b.at-a.at],old:["Oldest first",(a,b)=>a.at-b.at],name:["By name",(a,b)=>a.title.localeCompare(b.title,undefined,{numeric:true,sensitivity:"base"})]};
const things=n=>n===1?"1 thing":n+" things";

function workPage(){
  page="work"; document.title="Your work · Slate Studio"; handful.clear();
  app.innerHTML=`<div class="page"><div class="mhead"><h1>Your work</h1><div class="btnrow"><button type="button" class="quiet" data-act="trash" data-k="trash">${icon("trash")}Recently deleted</button><input type="search" id="seek" aria-label="Search your work" placeholder="Search" value="${esc(seeking)}"></div></div><div id="all"></div><div id="picked" role="region" aria-label="What you chose"></div></div>`;
  $("#seek").oninput=e=>{seeking=e.target.value; paintAll();}; $("#all").onchange=e=>{if(e.target.id==="ofbrand") wearing=e.target.value; else inOrder=e.target.value; paintAll();}; paintWork();
}
function paintAll(){
  const worn=brandList().filter(b=>work.some(x=>x.brand===b.id)); if(!worn.some(b=>b.id===wearing)) wearing="";
  const words=seeking.toLowerCase().split(/\s+/).filter(Boolean), found=work.filter(x=>(!wearing||x.brand===wearing)&&words.every(w=>`${x.title} ${x.asked?.topic||""}`.toLowerCase().includes(w)));
  const fits=(x,id)=>!id||(id==="*"?x.starred:x.room===id), n=id=>found.filter(x=>fits(x,id)).length, shown=found.filter(x=>fits(x,showing)).sort(ORDERS[inOrder][1]);
  listed=shown; handful.forEach(id=>{if(!shown.some(x=>x.id===id)) handful.delete(id);});  // nothing is deleted that nobody sees
  put($("#all"),!work.length?`<div class="empty">${icon("work")}<h2>Nothing made yet</h2><p>Films, clips, pictures, music and voices are kept here.</p><a class="btn primary" href="#/">Make the first one</a></div>`
    :`<div class="chips" role="group" aria-label="Show">${[{id:"",name:"All"},{id:"*",name:"Favourites"},...ROOMS].filter(r=>!r.id||r.id===showing||work.some(x=>fits(x,r.id))).map(r=>`<button type="button" class="chip" data-act="show" data-k="s${r.id}" data-v="${r.id}" aria-pressed="${r.id===showing}">${r.id==="*"?icon("star"):""}${r.name} <span class="dust">${n(r.id)}</span></button>`).join("")}
      <span class="selects">${worn.length?`<select id="ofbrand" data-k="ofbrand" aria-label="Brand">${opt("","All brands",wearing)}${worn.map(b=>opt(b.id,b.name,wearing)).join("")}</select>`:""}<select data-k="inorder" aria-label="Order">${Object.entries(ORDERS).map(([k,[name]])=>opt(k,name,inOrder)).join("")}</select></span></div>`
    +(shown.length?`<h2 class="sr">What you made</h2><div class="grid">${shown.map(x=>workTile(x)).join("")}</div>`:showing==="*"?`<p class="dust">No favourites yet. The three dots on a tile add one.</p>`:`<p class="dust">Nothing matches.</p>`));
  paintPicked();
}

// ---- choosing several ----
const pickButton=x=>`<button type="button" class="icon pickit" role="checkbox" aria-checked="false" data-act="pickit" data-id="${x.id}" data-k="p${x.id}" title="Choose" aria-label="Choose ${esc(x.title.slice(0,60))}">${icon("check")}</button>`;
function paintPicked(){
  const all=$("#all"), n=handful.size, chosen=listed.filter(x=>handful.has(x.id)), starred=n&&chosen.every(x=>x.starred), files=chosen.filter(kitOf); if(!all) return;
  all.classList.toggle("picking",!!n);
  all.querySelectorAll(".pickit").forEach(b=>{const on=handful.has(b.dataset.id); b.setAttribute("aria-checked",on); b.closest(".tile").classList.toggle("on",on);});
  put($("#picked"),n?`<b role="status">${n} chosen</b>${n<listed.length?`<button type="button" class="quiet" data-act="pickall" data-k="pickall">Choose all ${listed.length}</button>`:""}<span class="gap"></span>
    <button type="button" data-act="starall" data-k="starall" data-v="${starred?"":1}">${icon("star")}${starred?"Remove from favourites":"Add to favourites"}</button>
    ${files.length?`<a class="btn" href="${files.length===1?esc(kitOf(files[0])):`/works.zip?ids=${files.map(x=>x.id)}`}" download="${files.length===1&&!kitOf(files[0]).endsWith(".zip")?esc(saveAs(files[0])):""}"${files.length<n?` title="${things(n-files.length)} without a finished file stay${n-files.length===1?"s":""} out"`:""}>${icon("download")}Download</a>`:""}
    <button type="button" data-act="removeall" data-k="removeall">${icon("trash")}Delete</button>
    <button type="button" class="quiet icon" data-act="pickno" data-k="pickno" title="Choose nothing" aria-label="Choose nothing">${icon("x")}</button>`:"");
}
function pickAt(id,range){
  const at=i=>listed.findIndex(x=>x.id===i), from=at(pickedLast), to=at(id), on=!handful.has(id);
  for(const x of range&&from>=0?listed.slice(Math.min(from,to),Math.max(from,to)+1):[listed[to]]) if(x) on?handful.add(x.id):handful.delete(x.id);
  pickedLast=id; paintPicked();
}
// once something is chosen, a click on another tile chooses it too instead of opening it
document.addEventListener("click",e=>{const a=handful.size&&page==="work"&&e.target.closest("#all .tile>a"); if(!a||e.ctrlKey||e.metaKey) return; e.preventDefault(); pickAt(a.closest(".tile").querySelector(".pickit").dataset.id,e.shiftKey);});
document.addEventListener("keydown",e=>{if(e.key==="Escape"&&handful.size&&page==="work"&&!$("#dialog").open&&!$("#deeds:popover-open")) worksActs.pickno();});

async function star(ids,on){
  try{await api("/favourites",{ids,on}); toast(on?`${ids.length===1?"It is one of":things(ids.length)+" are"} your favourites now.`:"Not among your favourites any more."); await repaint();}catch(e){oops(e);}
}
const worksActs={
  show:b=>{showing=b.dataset.v; paintAll();},
  pickit:(b,e)=>pickAt(b.dataset.id,e.shiftKey),
  pickall:()=>{listed.forEach(x=>handful.add(x.id)); paintPicked();},
  pickno:()=>{const back=pickedLast; handful.clear(); paintPicked(); $(`#all [data-k="p${back}"]`)?.focus({preventScroll:true});},
  starone:b=>star([b.dataset.id],!!b.dataset.v),
  starall:b=>star([...handful],!!b.dataset.v),
  removeall:async b=>{
    const ids=[...handful], done=[]; let error=null; b.disabled=true;
    for(const id of ids){letGoOf(id); try{await api("/item/"+id,undefined,"DELETE"); done.push(id);}catch(e){error=e;}}
    if(done.length) gone=done; handful.clear();
    toast((done.length?`${things(done.length)} ${done.length===1?"is":"are"} deleted. `:"")+(error?`${things(ids.length-done.length)} could not be deleted: ${error.message}`:""),done.length?"undelete":"","Undo"); await repaint(); intoPage();
  },
};
