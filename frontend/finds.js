"use strict";
// What Civitai and Hugging Face have for this computer: models that fit the card, and newer versions of those that are here.
// Uses the helpers of app.js and models.js (I, Z, loads, tile, shelf, gb, queue, same).
let finds=null, findsBusy=false, findsError="", findsTurn=0;  // finds: what /models/found says {at, items, newer, part}

async function loadFound(again){
  const n=++findsTurn; findsBusy=again||!finds; findsError=""; paintFinds();
  try{const r=await api("/models/found"+(again?"?again=true":"")); if(n!==findsTurn) return; finds=r;}catch(e){if(n!==findsTurn) return; findsError=e.message;}
  findsBusy=false; paintFinds(); return !findsError;
}
function paintFinds(){
  if(page==="setup") return paintAccounts(); if(page!=="models"||!I) return;
  if(Z.tab==="mine") paintMine(); else {paintRig(); if(!Z.on) paintFound();}
  if(card?.own) paintModel();
}

// ---- what fits the card, before anything is searched for ----
const FITS={picture:["Picture models","They draw the pictures, and the start of every scene"],video:["Video models","They set the pictures in motion"],lora:["Style add-ons","They give the models you have another look"]};
function fitsHtml(){
  if(!finds) return findsError?`<div class="fail" role="alert">${esc(findsError)}</div><button type="button" data-act="lookagain" data-k="lookagain">Try again</button>`:`<p class="dust" style="margin-top:22px">Asking Civitai and Hugging Face what fits your card…</p>`;
  const size=c=>{const f=c.versions?.[0].files[0]; return f?gb(f.size+(f.mate?.size||0)):"";};
  return `<div class="fitshead"><p class="dust">Popular this month, not on this computer yet, and ${I?.hardware.vram?`at home in the ${Math.round(I.hardware.vram/2**30)} GB of your card`:"ready to use"}. Search above for anything else.</p><button type="button" class="quiet" data-act="lookagain" data-k="lookagain"${findsBusy?" disabled":""}>${icon("redo")}${findsBusy?"Looking…":"Look again"}</button></div>`
    +(findsError?`<div class="fail" role="alert">${esc(findsError)}</div>`:finds.part?`<p class="note small">One of the sites did not answer everything, so there may be more. Look again later.</p>`:"")
    +(Object.entries(FITS).map(([k,[title,note]])=>{const r=finds.items.map((c,n)=>[c,n]).filter(([c])=>c.kind===k); return r.length?shelf(title,note,r.map(([c,n])=>tile(c,"fit",n,[c.base,size(c)].filter(Boolean).map(esc).join(", "))).join("")):"";}).join("")||`<p class="dust">Nothing new at the moment. Search above, or look again another day.</p>`);
}

// ---- newer versions ----
const newerOf=i=>(i.halves||[i]).map(x=>finds?.newer[x.path]).find(Boolean);
const newerWords=n=>`${n.name?`“${esc(n.name)}”`:"A newer file"}${n.at?` from ${new Date(n.at).toLocaleDateString("en",{dateStyle:"medium"})}`:""}`;
function newerButton(i,n){
  const on=loads.some(l=>same(l.file,n.file)&&(l.status==="waiting"||l.status==="running"));
  return `<button type="button" data-act="freshen" data-path="${esc(i.path)}"${on?" disabled":""}>${on?"Downloading…":"Get it, "+gb(n.size)}</button>`;
}
// [model, its number, the newer one]: only what Slate Studio can use and this card can run; the dialog of the others tells it too
const fresher=()=>I.items.map((i,n)=>[i,n,newerOf(i)]).filter(([i,,v])=>v&&!v.here&&v.fit!=="large"&&i.works&&!i.mine&&!i.damaged);
function newerShelf(){
  const r=fresher(); if(!r.length) return "";
  return shelf("Newer than yours","Some are variants, so read what they are called. Yours stays until you delete it",r.map(([i,n,v])=>tile({...i,fit:v.fit},"mine",n,newerWords(v),`<div class="btnrow">${newerButton(i,v)}</div>`)).join(""));
}
const newerHere=i=>newerOf(i)?.here?`<p class="note small">Its newer version is here too. If you do not need this one, open it and delete it.</p>`:"";
function newerNote(i){
  const n=newerOf(i); if(!n) return ""; if(n.here) return `<p class="note small">Its newer version is here too: ${newerWords(n)}.</p>`;
  return `<div class="note"><b>Newer than yours: ${newerWords(n)}</b>${n.about?`<p class="small" style="margin:6px 0 0">${esc(n.about)}</p>`:""}${FITNOTE[n.fit]?`<p class="small" style="margin:6px 0 0">${FITNOTE[n.fit]}</p>`:""}<div class="btnrow" style="margin-top:12px">${newerButton(i,n)}</div></div>`;
}

Object.assign(acts,together(acts,{
  lookagain:()=>loadFound(true),
  checknewer:async()=>{if(!await loadFound(true)) return toast(findsError); const n=fresher().length; toast(n?`${n===1?"One model has":n+" models have"} a newer version.`:finds.part?"A site did not answer everything. Try again later.":"Your models are up to date.");},
  freshen:b=>{const n=newerOf(I.items.find(i=>i.path===b.dataset.path)); b.disabled=true; queue({site:n.site,id:n.site==="civitai"?n.version:n.model,file:n.file});},
  showfits:()=>{Z.tab="find"; Z.on=false; page==="models"?paintTab():location.hash="#/models";},
}));
