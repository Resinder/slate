"use strict";
// Deleting models: one, or many at once to free space. I.rows says what goes with each and what it needs (backend/room.py, with the same rule).
// Uses the helpers of app.js, presets.js (closed), script.js (and) and models.js (I, Z, card, gb, monthOf, paintMine).
let roomy=new Set(), roomNext=null;  // the rows chosen in the dialog; roomNext: what it opens with

const rowOf=id=>I?.rows?.find(r=>r.id===id), itemOf=r=>I.items.find(i=>i.path===r.id), setOf=r=>r.id.startsWith("set:")&&I.sets.find(s=>"set:"+s.id===r.id);
const rowName=r=>{const i=itemOf(r); return setOf(r)?.name||(rowGroup(r)==="other"?r.id:i?.name||i?.file||r.id);};
const sizeOf=files=>[...files.values()].reduce((a,n)=>a+n,0);
// what goes with these rows: their files, without those that a row outside of the choice needs
function weigh(ids){const kept=new Set(I.rows.filter(r=>!ids.has(r.id)).flatMap(r=>r.needs)); return new Map(I.rows.filter(r=>ids.has(r.id)).flatMap(r=>Object.entries(r.files)).filter(([p])=>!kept.has(p)));}
const holders=(path,ids=new Set())=>I.rows.filter(r=>!ids.has(r.id)&&r.needs.includes(path)).sort((a,b)=>!!setOf(b)-!!setOf(a)).map(rowName);
const fewOf=names=>and(names.length>3?[...names.slice(0,2),`${names.length-2} more`]:names);
const rowGroup=r=>{if(setOf(r)) return "set"; const i=itemOf(r); return i?.damaged?"idle":!i||i.mine||i.kind==="part"?"other":i.works?"own":"idle";};
const roomGroups={idle:["Slate Studio cannot use them","Another program may."],other:["Other files","Text encoders, VAEs and the like, which models work with. Your own ComfyUI workflows may use them too."],own:["Models you added",""],set:["Slate Studio’s own models","You can download them again at any time."]};
const roomRows=k=>I.rows.filter(r=>rowGroup(r)===k).map(r=>[r,sizeOf(new Map(Object.entries(r.files)))]).sort((a,b)=>b[1]-a[1]);
const usedBy=r=>rowGroup(r)==="other"?holders(r.id,new Set([...roomy,r.id])):[];  // such a file goes only when nobody needs it
const pickable=k=>roomRows(k).map(([r])=>r).filter(r=>!usedBy(r).length);

function paintRoom(){
  const goes=sizeOf(weigh(roomy)), all=sizeOf(weigh(new Set(I.rows.map(r=>r.id)))), {free,disk}=I.hardware, rest=Math.max(0,disk-free-all), n=roomy.size, y=$("#dialog").scrollTop;
  const more=r=>{const s=setOf(r), i=itemOf(r), used=usedBy(r); if(used.length) return `Needed by ${esc(fewOf(used))}`;
    const stays=Object.entries(r.files).filter(([p])=>holders(p,new Set([...roomy,r.id])).length), who=fewOf([...new Set(stays.flatMap(([p])=>holders(p,new Set([...roomy,r.id]))))]);
    return [s?esc(s.job)+(s.needed?`. <span class="err">Films need it</span>`:""):[i?.damaged&&"Damaged",i?.base&&esc(i.base),i?.at&&`added ${monthOf(i.at*1000)}`].filter(Boolean).join(", "),stays.length&&`${gb(sizeOf(new Map(stays)))} of it stays for ${esc(who)}`].filter(Boolean).join(". ");};
  const group=k=>{const rows=roomRows(k), [title,note]=roomGroups[k], can=pickable(k), whole=can.length&&can.every(r=>roomy.has(r.id)); if(!rows.length) return "";
    return `<section><div class="roomhead"><h3>${title} <span class="dust">${gb(rows.reduce((a,[,n])=>a+n,0))}</span></h3>${k!=="set"&&can.length>1?`<button type="button" class="quiet" data-act="chooseall" data-v="${k}" data-k="all-${k}">${whole?"Choose none":"Choose all"}</button>`:""}</div>${note?`<p class="dust small">${note}</p>`:""}
      ${rows.map(([r,size])=>`<label class="roomrow"><input type="checkbox" data-act="delpick" data-id="${esc(r.id)}" data-k="pick-${I.rows.indexOf(r)}"${roomy.has(r.id)?" checked":""}${usedBy(r).length?" disabled":""}><span><b>${esc(rowName(r))}</b><span class="small dust">${more(r)}</span></span><span class="num">${gb(size)}</span></label>`).join("")}</section>`;};
  const part=(c,size,name)=>size>0?`<li class="${c}"><b>${gb(size)}</b> ${name}</li>`:"";
  put($("#dialog"),`<div class="shead"><h2>Free up space</h2><form method="dialog"><button class="icon quiet" data-k="close" aria-label="Close">${icon("x")}</button></form></div>
    <div class="gauge" aria-hidden="true">${[["rest",rest],["kept",all-goes],["going",goes],["free",free]].map(([c,size])=>`<i class="${c}" style="flex-grow:${disk?size/disk:0}"></i>`).join("")}</div>
    <ul class="gaugekey">${part("rest",rest,"other things")}${part("kept",all-goes,"models")}${part("going",goes,"chosen")}${part("free",free,"free")}</ul>
    ${I.rows.length?Object.keys(roomGroups).map(group).join(""):`<p class="dust">There are no models on this computer yet.</p>`}
    ${I.rows.length?`<div class="end"><p role="status">${n?`${n} chosen, ${goes?`frees <b>${gb(goes)}</b>`:"but another model needs all of it"}`:`<span class="dust">Choose what you do not need.</span>`}</p><button type="button" class="primary" data-act="clearout" data-k="clearout"${goes?"":" disabled"}>${icon("trash")}Delete</button></div>`:""}`);
  $("#dialog").scrollTop=y;
}
// asks, deletes and paints what is behind; true when it is done
async function dropRows(ids){
  const rows=I.rows.filter(r=>ids.has(r.id)), files=weigh(ids), size=gb(sizeOf(files)), one=rows.length===1&&rows[0], sets=rows.map(setOf).filter(Boolean), needed=sets.filter(s=>s.needed), lost=rows.filter(r=>["own","idle"].includes(rowGroup(r))&&!itemOf(r).site);
  const stay=one?Object.keys(one.files).filter(p=>!files.has(p)):[], idle=()=>new Set(I.rows.filter(r=>rowGroup(r)==="other"&&!holders(r.id,new Set([r.id])).length).map(r=>r.id)), before=idle(), name=one?rowName(one):`${rows.length} models and files`;
  const say=[one?`“${name}” will be deleted from your disk${itemOf(one)?.halves?.length>1?", both halves":""}. That frees ${size}.`:`${name} will be deleted from your disk. That frees ${size}.`,
    stay.length&&`${gb(sizeOf(new Map(stay.map(p=>[p,one.files[p]]))))} of it stays: ${fewOf([...new Set(stay.flatMap(p=>holders(p,ids)))])} also work${new Set(stay.flatMap(p=>holders(p,ids))).size===1?"s":""} with it.`,
    needed.length&&`Slate Studio cannot make films without ${and(needed.map(s=>s.name))}.`,
    sets.length===rows.length?`You can download ${one?"it":"them"} again at any time.`:lost.length?(one?"Nobody knows where this file came from, so Slate Studio cannot download it again.":`Slate Studio does not know where ${lost.length===1?`“${rowName(lost[0])}”`:`${lost.length} of them`} came from and cannot download ${lost.length===1?"it":"them"} again.`):""].filter(Boolean).join(" ");
  if(!await ask(one?"Delete this model?":"Delete these?",say,`Delete, ${size}`)) return false;
  lasting("Deleting…");
  try{I=await api("/models/delete",{what:[...ids]});}
  catch(e){oops(e); try{I=await api("/models/installed");}catch{} modelsGone(); return false;}
  roomNext=new Set([...idle()].filter(id=>!before.has(id)));  // files that only these needed
  const left=roomNext.size&&sizeOf(weigh(roomNext)); left?toast(`${name} deleted, ${size} freed. Nothing uses another ${gb(left)} any more.`,"freeup","Show"):toast(`${name} deleted. ${size} freed.`);
  modelsGone(); return true;
}
function modelsGone(){
  if(page==="models"){if(Z.tab==="mine") paintMine(); else{paintRig(); paintFound();}} if(page==="setup") loadSetup(true);
  api("/models").then(m=>M=m,()=>{});
}
async function showRoom(){
  const d=$("#dialog"); try{I=await api("/models/installed");}catch(e){return oops(e);}
  roomy=new Set([...roomy].filter(rowOf)); if(d.open) await closed(); d.className="roomy"; d.onclose=()=>{d.className="";}; d.innerHTML=""; d._html=null; paintRoom(); d.showModal(); d.scrollTop=0; d.querySelector(".roomrow:has(:checked)")?.scrollIntoView({block:"center"});
}
Object.assign(acts,together(acts,{
  freeup:()=>{$("#toast").hidden=true; roomy=roomNext||new Set(); roomNext=null; return showRoom();},
  delpick:b=>{const id=b.dataset.id; roomy.has(id)?roomy.delete(id):roomy.add(id); for(const x of [...roomy]) if(usedBy(rowOf(x)).length) roomy.delete(x); paintRoom();},  // a file that is needed again is not chosen any more
  chooseall:b=>{const can=pickable(b.dataset.v), all=can.every(r=>roomy.has(r.id)); for(const r of can) all?roomy.delete(r.id):roomy.add(r.id); for(const x of [...roomy]) if(usedBy(rowOf(x)).length) roomy.delete(x); paintRoom();},
  clearout:async()=>{const ids=new Set(roomy); await closed(); if(!await dropRows(ids)) await showRoom();},
  delmodel:async b=>{const r=rowOf(b.dataset.id); if(!r) return loadMine(); const ids=new Set([r.id]);
    if(!sizeOf(weigh(ids))){const who=I.rows.filter(x=>x!==r&&Object.keys(r.files).some(p=>x.needs.includes(p))); roomNext=new Set([r.id,...who.map(x=>x.id)]); return toast(`${fewOf(who.map(rowName))} work${who.length===1?"s":""} with the same files. They go when ${who.length===1?"both":"all"} go.`,"freeup",who.length===1?"Choose both":"Choose all");}
    if($("#dialog").open) await closed(); await dropRows(ids);},
}));
