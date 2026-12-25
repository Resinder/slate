"use strict";
// "On your phone" on the Setup page: the switch, the code to scan, and the devices that are connected. phones.py makes the code.
// Uses the helpers of app.js.
let linked=null, linkTimer=0, network="";    // linked: what /setup/phones says; network: the address whose code is shown

async function loadPhones(){
  if($("#phones").firstChild) return;  // as loadConnect(): what is open stays
  try{linked=await api("/setup/phones");}catch{return;} if(page!=="setup"||$("#phones").firstChild) return;
  $("#phones").innerHTML=`<details><summary>On your phone</summary><div id="link"></div></details>`; paintPhones();
  $("#phones details").addEventListener("toggle",lookPhones);
}
// While the code is on show: it changes after ten minutes, and the page says when a phone has come in.
async function lookPhones(){
  clearTimeout(linkTimer); if(page!=="setup"||!$("#phones details[open]")) return;
  if(linked.on&&!document.hidden) try{
    const now=await api("/setup/phones"), old=new Set(linked.phones.map(p=>p.id)); if(page!=="setup") return;
    now.phones.filter(p=>!old.has(p.id)).forEach(p=>toast(`${p.name} is connected.`)); linked=now; paintPhones();
  }catch{}  // it starts again
  clearTimeout(linkTimer); linkTimer=setTimeout(lookPhones,3000);
}
function paintPhones(){
  const {on,ready,phones,codes}=linked, c=codes.find(c=>c.address===network)||codes[0], n=c?.drawn[0];
  const scan=!on?"":!ready?`<p class="dust" role="status">Slate Studio starts again. Then the code is here.</p>`:!c?`<p class="dust">This computer is in no network at the moment.</p>`
    :`<div class="scan"><svg viewBox="0 0 ${n} ${n}" role="img" aria-label="QR code that connects a phone" shape-rendering="crispEdges"><path fill="#fff" d="M0 0h${n}v${n}H0z"/><path d="${esc(c.drawn[1])}"/></svg>
      <div><ol><li>Connect the phone to the same Wi-Fi as this computer.</li><li>Point its camera at the code and open the address it shows.</li></ol>
      <p class="small"><button class="quiet" data-act="copytext" data-k="copylink" data-v="${esc(c.link)}">${icon("copy")}Copy the link</button> <span class="dust">for a device without a camera</span></p>
      ${codes.length>1?`<label class="small">Network <select data-k="network" id="network">${codes.map(x=>opt(x.address,`${x.name}, ${x.address.slice(7)}`,c.address)).join("")}</select></label>`:`<p class="dust small path">${esc(c.address)}</p>`}
      <p class="dust small">Each code connects one device; then the next one appears. If the address does not open, Windows may be blocking it: allow “python” in private networks when Windows asks.</p></div></div>`;
  put($("#link"),check(`data-act="phonesopen" data-k="phonesopen"`,on,"Open Slate Studio on other devices","Phones, tablets and computers that you connect here see these pages and can work with everything you made. Folders, keys and updates stay on this computer. Use it only in a network you trust: nothing is encrypted on the way.")
    +scan+(phones.length?`<ul class="devices" aria-label="Connected devices">${phones.map(p=>`<li>${icon("check")}<span>${esc(p.name)} <small class="dust">since ${new Date(p.at*1000).toLocaleString("en",{dateStyle:"medium",timeStyle:"short"})}</small></span><button class="quiet" data-act="dropphone" data-id="${esc(p.id)}" aria-label="Disconnect ${esc(p.name)}">${icon("trash")}Disconnect</button></li>`).join("")}</ul>`:""));
}
document.addEventListener("change",e=>{if(e.target.id==="network"){network=e.target.value; paintPhones();}});
// The Setup page of a device that is not the computer itself.
const farSetup=()=>{app.innerHTML=`<div class="page"><div class="mhead"><h1>Setup</h1></div><p style="max-width:60ch;margin:0 0 14px">Folders, keys, updates and connected devices are set up on the computer that Slate Studio runs on. Open this page there.</p><p class="dust" style="max-width:60ch;margin:0 0 24px">Everything else works here too: write, order, watch, download, and add files from this device.</p><a class="btn primary" href="#/">Start making something</a></div>`;};
Object.assign(acts,together(acts,{
  phonesopen:async b=>{try{linked=await api("/setup/phones",{on:b.checked}); paintPhones(); lookPhones(); health();}catch(e){b.checked=linked.on; oops(e);}},
  dropphone:async b=>{const {id}=b.dataset, name=linked.phones.find(p=>p.id===id).name; if(!await ask(`Disconnect “${name}”?`,"It can no longer open Slate Studio until it scans a code again. What was made on it stays.","Disconnect")) return;
    try{linked=await api("/setup/phones/"+id,undefined,"DELETE"); paintPhones(); $("[data-k=phonesopen]").focus();}catch(e){oops(e);}},
}));
