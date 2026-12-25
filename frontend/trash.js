"use strict";
// ================= deleting, and what was deleted in the last 30 days =================
let gone=[], binned=[];                      // what was deleted last, for Undo; what the list shows
const repaint=()=>page==="films"?paintShelf():page==="quick"||page==="flow"?paintLibrary():page==="dubs"?paintDubs():page==="home"||page==="work"?paintWork():page==="brands"?kit?loadWork().then(brandMade,oops):refetch().then(()=>page==="brands"&&!kit&&paintBrands(),oops):page==="library"?loadKept().then(()=>page==="library"&&paintKept(),oops):page==="flows"?paintFlows():0;
const KEEPS={library:"Library",brand:"Brand",preset:"Preset",workflow:"Workflow"};
const binKind=x=>KEEPS[x.kind]||(x.kind==="film"?madeIn(x.mode):roomOf(x.kind))?.name;
const binDays=x=>{const d=Math.max(1,Math.ceil(30-(Date.now()/1000-x.at)/86400)); return d===1?"1 day left":d+" days left";};
const binName=x=>esc(x.title||binKind(x)||"Without a name");
function paintTrash(){
  const line=x=>[binKind(x),gb(x.size),binDays(x)].filter(Boolean).join(", ");
  put($("#dialog"),`<div class="shead"><h2>Recently deleted</h2><form method="dialog"><button class="icon quiet" data-k="close" aria-label="Close">${icon("x")}</button></form></div>`+(binned.length?`<p class="dust">After 30 days it is gone for good.</p>${siftBox("trash",binned.length,"what you deleted","li")}
    <ul>${binned.map(x=>`<li><div><b>${binName(x)}</b><span class="dust small">${line(x)}</span></div><button type="button" data-act="restore" data-id="${x.id}" data-k="r${x.id}" aria-label="Restore ${binName(x)}">${icon("undo")}Restore</button><button type="button" class="quiet icon" data-act="forgood" data-id="${x.id}" data-k="g${x.id}" title="Delete for good" aria-label="Delete ${binName(x)} for good">${icon("trash")}</button></li>`).join("")}</ul>
    <div class="btnrow"><button type="button" data-act="empty" data-k="empty">${icon("trash")}Delete all for good</button><span class="dust small">This frees ${gb(binned.reduce((n,x)=>n+x.size,0))}.</span></div>`:`<p class="dust">Nothing here. What you delete stays here for 30 days.</p>`)); sift("trash");
}
async function restoreItem(id){await api(`/deleted/${id}/restore`,{}); gone=gone.filter(x=>x!==id);}
const comeBack=async()=>{await refetch().catch(oops); await repaint(); if(page==="films") paintBrief(); if($("#dialog").open&&$("#dialog").classList.contains("presets")) presetDialog();};
function letGoOf(id){  // a player holds its file, and an open file cannot be deleted
  document.querySelectorAll("video,audio").forEach(m=>{if(m.src.includes(id)){m.pause(); m.removeAttribute("src"); m.load();}});
  if(playing.includes(id)) hear(playing); if(player.src.includes(id)){player.removeAttribute("src"); player.load();}
}
const trashActs={
  remove:async b=>{const {id,title}=b.dataset, open=page==="film"; b.disabled=true;
    try{if(open) await settle(); letGoOf(id); await api("/item/"+id,undefined,"DELETE"); gone=[id]; toast(`“${title.slice(0,60)}” is deleted.`,"undelete","Undo"); open?go("#/work"):repaint();}catch(e){oops(e); route();}},
  undelete:async()=>{$("#toast").hidden=true; const n=gone.length; if(n) try{for(const id of [...gone]) await restoreItem(id); toast(n===1?"It is back.":`All ${n} are back.`);}catch(e){oops(e);} await comeBack();},
  trash:async()=>{
    try{binned=(await api("/deleted")).items;}catch(e){return oops(e);}
    const d=$("#dialog"); if(d.open) await closed(); d.className="trash"; d.onclose=()=>{d.className="";}; d.innerHTML=""; d._html=null; sifts.trash=""; paintTrash(); d.showModal();},
  restore:async b=>{b.disabled=true; try{await restoreItem(b.dataset.id); comeBack(); binned=binned.filter(x=>x.id!==b.dataset.id); paintTrash(); $("#dialog button").focus();}catch(e){oops(e); b.disabled=false;}},
  forgood:async b=>{const x=binned.find(x=>x.id===b.dataset.id); await closed();
    if(await ask("Delete for good?",`“${x.title||binKind(x)||"This"}” cannot be brought back. This frees ${gb(x.size)}.`,"Delete")) try{await api("/deleted/"+x.id,undefined,"DELETE"); gone=gone.filter(id=>id!==x.id); toast("Deleted for good.");}catch(e){oops(e);}
    trashActs.trash();},
  empty:async()=>{const n=binned.length; await closed(); if(await ask("Delete for good?",n===1?"It cannot be brought back.":`These ${n} things cannot be brought back.`,"Delete")) try{const r=await api("/deleted",undefined,"DELETE"); gone=[]; toast(r.ok?"Deleted for good.":"Some files are open in another program and are still there.");}catch(e){oops(e);}},
};
