"use strict";
// The accounts on Civitai and Hugging Face, on the Setup page: how to make a key, whether it works, and taking it away.
// Uses the helpers of app.js, models.js (I, got) and finds.js (finds, loadFound).
// name, page of the keys, two steps, and what else the files that wait for a key need
const SITE={civitai:["Civitai","https://civitai.com/user/account","sign in, or make a free account","Under “API Keys” add a key and copy it.",""],huggingface:["Hugging Face","https://huggingface.co/settings/tokens","sign in, or make a free account","Create a token of the kind “Read” and copy it."," Open the page of each model below and accept its terms."]};
const GIVES={civitai:"Most of its models and add-ons need an account",huggingface:"Only some models need one. These also ask you to accept their terms once, on their own page"};
let links=null, toKeys=false;        // links: {site: "", works, refused or saved}; toKeys: somebody asked for this part of the page

async function loadLinks(){try{links=await api("/models/keys");}catch{return;} paintAccounts();}
function paintAccounts(){  // every few seconds: no field() here, its new id each time would paint the box again and wipe the message about a refused key
  const box=$("#accounts"); if(!box||!I) return;
  const typed=[...box.querySelectorAll("input")].map(i=>[i.name,i.value]), said={works:["ok","Connected"],refused:["bad","The site does not accept this key any more"],saved:["","Saved. The site did not answer just now"],asking:["","Checking the key…"],"":["","Not connected"]};
  put(box,`<h2>Accounts</h2><p class="dust">Slate Studio works without them. A free account opens the models that these sites give only to their members.</p><form id="keys">${Object.entries(SITE).map(([s,[name,where,first,then]])=>{
    const is=links?links[s]:I.keys[s]?"asking":"", [look,text]=said[is], has=is&&is!=="refused";
    const way=`<ol><li><a href="${where}" target="_blank" rel="noopener noreferrer">Open your ${name} account</a>: ${first}.</li><li>${then}</li><li>Paste it here.</li></ol><div class="field"><label for="key-${s}">${name} key</label><input type="password" id="key-${s}" name="${s}" data-k="key-${s}" autocomplete="off"></div><button class="${has?"":"primary"}">Connect</button>`;
    return `<section class="account"><h3>${name}</h3><p class="linked ${look}">${is==="works"?icon("check"):""}${text}</p><p class="dust small">${GIVES[s]}.</p>${has?`<details><summary>Use another key</summary>${way}</details>`:way}${is?` <button type="button" class="quiet" data-act="nokey" data-v="${s}">Remove the key</button>`:""}</section>`;}).join("")}
    <p class="err" role="alert"></p></form><p class="dust small">A key stays on this computer and is sent only to its own site.</p>${links&&Object.values(links).includes("works")&&(findsBusy||finds)?`<p class="note">${findsBusy?"Looking for models that fit your card…":finds.items.length?`There are more models that fit your card. <button type="button" data-act="showfits">See them</button>`:"There is nothing new for your card at the moment."}</p>`:""}`);
  for(const [n,v] of typed){const i=box.querySelector(`[name="${n}"]`); if(i&&v&&!i.value) i.value=v;}
  if(toKeys){toKeys=false; const i=box.querySelector(".account>.field input")||box.querySelector("summary"); i.scrollIntoView({block:"center"}); i.focus({preventScroll:true});}
}
async function sendKeys(keys,said,form){
  const all=[...form?.querySelectorAll("button:not([type=button])")||[]], at=form?.querySelector("[role=alert]"); all.forEach(b=>b.disabled=true); if(at) at.textContent="";
  try{
    const k=await api("/models/keys",keys); if(I) I.keys=k; form?.reset(); toast(said); got(await api("/models/downloads"));
    await loadLinks(); if(Object.values(keys).some(Boolean)){loadFound(true); if(page==="models"&&Z.on) find();}  // with an account a site may show more
  }catch(e){at?at.textContent=e.message:oops(e);}
  all.forEach(b=>b.disabled=false);
}
function saveKeys(form){
  const keys=Object.fromEntries([...new FormData(form)].filter(([,v])=>v.trim())); if(Object.keys(keys).length) sendKeys(keys,form.id==="unlock"?"The key is saved. The downloads have started.":"The key works and is saved.",form); else toast("Paste a key first.");
}
Object.assign(acts,together(acts,{
  addkey:()=>{toKeys=true; page==="setup"?paintAccounts():location.hash="#/setup";},
  nokey:b=>sendKeys({[b.dataset.v]:""},`The key for ${SITE[b.dataset.v][0]} is removed.`),
}));
