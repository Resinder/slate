"use strict";
// "Connect other tools" on the Setup page: the address of the API, an example, other computers and their keys.
// Uses the helpers of app.js.
let gate=null, freshKey="";          // gate: what /setup/api says; freshKey: a new key, which the server tells only once

async function loadConnect(){
  if($("#connect").firstChild) return;  // a finished download loads the page again: what is open here, and a new key, stay
  try{gate=await api("/setup/api");}catch{return;} if(page!=="setup") return; freshKey="";
  $("#connect").innerHTML=`<details><summary>Connect other tools</summary><div id="ways" class="engines"></div></details>`; paintConnect();
}
function paintConnect(){
  const root=location.origin+"/api/v1", copy=(text,what,k)=>`<button class="quiet" data-act="copytext" data-k="${k}" data-v="${esc(text)}" aria-label="Copy ${what}">${icon("copy")}Copy</button>`;
  const curl=`curl ${root}/jobs -H "Content-Type: application/json" -d "{\\"kind\\":\\"image\\",\\"prompt\\":\\"a red cup on a wooden table\\"}"`, claude=`claude mcp add --transport http slate-studio ${root}/mcp`;
  const others=gate.addresses.map(a=>`http://${a}:${location.port}/api/v1`);
  put($("#ways"),`<p class="dust small" style="max-width:70ch">n8n, Make, scripts and other apps can order films, videos, pictures, music and speech from Slate Studio. On this computer they need no key. <a href="/api/v1/docs" target="_blank" rel="noopener">All calls, to read and to try</a></p>
    <ul><li><span>Address</span><span class="path">${esc(root)}</span>${copy(root,"the address","copyroot")}</li>
    <li><span>Example</span><pre>${esc(curl)}</pre>${copy(curl,"the example","copycurl")}</li></ul>
    <h3 style="margin:22px 0 4px">AI assistants</h3>
    <p class="dust small" style="max-width:70ch">Claude, Cursor and other assistants that speak MCP can make all of this for you while you talk with them. Give the assistant this address, or run the command for Claude Code.</p>
    <ul><li><span>Address</span><span class="path">${esc(root)}/mcp</span>${copy(root+"/mcp","the address for assistants","copymcp")}</li>
    <li><span>Claude Code</span><pre>${esc(claude)}</pre>${copy(claude,"the command for Claude Code","copyclaude")}</li></ul>
    <h3 style="margin:22px 0 4px">Other computers</h3>
    ${check(`data-act="apiopen" data-k="apiopen"`,gate.on,"Other computers may use the API","They reach only the API, never these pages, and only with a key. Slate Studio starts again when you change this. Use it in a network you trust: the key is sent without encryption.")}
    ${gate.on?`<p class="dust small">${others.length?"From other computers, and from Docker on this one: "+others.map(esc).join(" or "):"This computer is in no network at the moment."}</p>`:""}
    ${freshKey?`<div role="status" style="margin-top:18px"><p><b>Copy this key now.</b> <span class="dust">Slate Studio does not show it again.</span></p><ul><li><span>Key</span><pre>${esc(freshKey)}</pre>${copy(freshKey,"the key","copykey")}</li></ul></div>`:""}
    ${gate.keys.length?`<ul aria-label="Keys">${gate.keys.map(k=>`<li><span>${icon("check")}</span><span class="path">${esc(k.name)} <small class="dust">since ${new Date(k.at*1000).toLocaleDateString("en",{dateStyle:"medium"})}</small></span><button class="quiet" data-act="dropkey" data-id="${esc(k.id)}" aria-label="Remove the key ${esc(k.name)}">${icon("trash")}Remove</button></li>`).join("")}</ul>`:""}
    <button data-act="newkey" data-k="newkey">${icon("plus")}Create a key</button>`);
}
Object.assign(acts,together(acts,{
  copytext:async b=>{try{await navigator.clipboard.writeText(b.dataset.v); toast("Copied.");}catch{toast("The browser did not allow copying. Select the text and copy it yourself.");}},
  apiopen:async b=>{try{gate=await api("/setup/api",{on:b.checked}); paintConnect(); toast("Saved. Slate Studio starts again."); health();}catch(e){b.checked=gate.on; oops(e);}},
  newkey:async()=>{const name=await askText("Create a key","Which tool or computer is it for? One key for each lets you remove them one by one.","Create",false,""); if(!name) return;
    try{const {key,...now}=await api("/setup/api/keys",{name}); gate=now; freshKey=key; paintConnect(); $("[data-k=copykey]").focus();}catch(e){oops(e);}},
  dropkey:async b=>{const {id}=b.dataset, name=gate.keys.find(k=>k.id===id).name; if(!await ask(`Remove the key “${name}”?`,"Whatever uses it can no longer reach Slate Studio.","Remove")) return;
    try{gate=await api("/setup/api/keys/"+id,undefined,"DELETE"); freshKey=""; paintConnect(); $("[data-k=newkey]").focus();}catch(e){oops(e);}},
}));
