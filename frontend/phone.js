"use strict";
// "On other devices" on the Setup page: the switch, the code to scan or to type, and the devices that are connected. phones.py makes the code.
// Uses the helpers of app.js.
let linked=null, linkTimer=0, network="";    // linked: what /setup/phones says; network: the address whose code is shown

async function loadPhones(){
  if($("#phones").firstChild) return;  // as loadConnect(): what is open stays
  try{linked=await api("/setup/phones");}catch{return;} if(page!=="setup"||$("#phones").firstChild) return;
  $("#phones").innerHTML=`<details><summary>On other devices</summary><div id="link"></div></details>`; paintPhones();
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
  const {on,ready,phones,codes,fixed}=linked, c=codes.find(c=>c.address===network)||codes[0], n=c?.drawn[0], kinds={virtual:"for a virtual machine",vpn:"a VPN"};
  const scan=!on?"":!ready?`<p class="dust" role="status">Slate Studio starts again. Then the code is here.</p>`:!c?`<p class="dust">This computer is in no network at the moment.</p>`
    :`<h3>Connect a device</h3>${check(`data-act="phoneown" data-k="phoneown"`,linked.own,"The next one is my own device","It may delete films, library entries and models too. Others cannot, until you allow it below.")}
      <div class="scan"><svg viewBox="0 0 ${n} ${n}" role="img" aria-label="QR code that connects a device" shape-rendering="crispEdges"><path fill="#fff" d="M0 0h${n}v${n}H0z"/><path d="${esc(c.drawn[1])}"/></svg>
      <div><p><b>Phone or tablet:</b> scan the code with its camera.</p>
      <p><b>Computer:</b> open this address in its browser and type the code.</p>
      <dl class="wayin"><dt>Address</dt><dd>${esc(c.address)}</dd><dt>Code</dt><dd>${esc(linked.typed)}</dd></dl>
      ${linked.guessed?`<p class="note warn" role="status">Somebody typed five wrong codes, so this is a new one.</p>`:""}
      ${codes.length>1?`<label class="small">Network <select data-k="network" id="network">${codes.map(x=>opt(x.address,`${x.name}, ${x.address.slice(7)}${x.kind?`, ${kinds[x.kind]}`:""}`,c.address)).join("")}</select></label>`:""}
      ${linked.local?`<p class="dust small">Most devices also find it as <span class="path">${esc(linked.local)}</span>, which stays when the address changes. Connect with the one you will use.</p>`:""}
      <p class="small"><button class="quiet" data-act="copytext" data-k="copylink" data-v="${esc(c.link)}">${icon("copy")}Copy a link that connects</button></p>
      <p class="dust small">The device must be in the same network. Each code connects one device; then the next one appears.</p>
      ${linked.firewall?`<details class="small"><summary>The address does not open?</summary><p>Windows may be blocking it. In the settings of Windows, this network must be a private one. Then open PowerShell as administrator, and run this line. It lets devices in private networks reach Slate Studio.</p><p><button class="quiet" data-act="copytext" data-k="copywall" data-v="${esc(linked.firewall)}">${icon("copy")}Copy the line</button></p><pre class="wall" tabindex="0" aria-label="Line for PowerShell">${esc(linked.firewall)}</pre></details>`:""}</div></div>`;
  put($("#link"),check(`data-act="phonesopen" data-k="phonesopen"${fixed?" disabled":""}`,on,"Open Slate Studio on other devices",fixed?"SLATE_HOST keeps this on. Its log says a code, too.":"Phones, tablets and other computers in your network. Only those that you connect here get in.")
    +scan+(phones.length?`<h3>Connected</h3><ul class="devices">${phones.map(p=>`<li><span><b>${esc(p.name)}</b> <small class="dust">since ${new Date(p.at*1000).toLocaleString("en",{dateStyle:"medium",timeStyle:"short"})}</small></span>
      <label class="small"><input type="checkbox" data-act="phonemay" data-k="may${esc(p.id)}" data-id="${esc(p.id)}"${p.own?" checked":""} aria-label="${esc(p.name)} may delete"> May delete</label><button class="quiet" data-act="phonename" data-k="name${esc(p.id)}" data-id="${esc(p.id)}" aria-label="Rename ${esc(p.name)}">Rename</button><button class="quiet" data-act="dropphone" data-id="${esc(p.id)}" aria-label="Disconnect ${esc(p.name)}">Disconnect</button></li>`).join("")}</ul>`:"")
    +(on?`<p class="dust small">Nothing is encrypted on the way, so use this only in a network you trust, and never open it to the internet. From elsewhere, connect to your home with a VPN, such as WireGuard or Tailscale.</p>`:""));
}
document.addEventListener("change",e=>{if(e.target.id==="network"){network=e.target.value; paintPhones();}});
// The Setup page of a device that is not the computer itself.
const farSetup=()=>{app.innerHTML=`<div class="page"><div class="mhead"><h1>${tr("Setup")}</h1>${langPick()}</div><p style="max-width:60ch;margin:0 0 14px">${tr("Folders, keys, updates and connected devices are set up on the computer that Slate Studio runs on. Open this page there.")}</p><p class="dust" style="max-width:60ch;margin:0 0 24px">${tr("Everything else works here too: write, order, watch, download, and add files from this device.")}</p><a class="btn primary" href="#/">${tr("Start making something")}</a></div>`;};
Object.assign(acts,together(acts,{
  phonesopen:async b=>{
    if(b.checked&&!linked.phones.length&&!await ask("Open Slate Studio on other devices?","A device that you connect sees your films and your library, changes them, orders new ones, and stops what is being made. Only your own devices can delete. One film is made at a time, for all together. Folders, keys and updates stay on this computer.","Open it","Cancel","primary")){b.checked=false; return;}
    try{linked=await api("/setup/phones",{on:b.checked}); paintPhones(); lookPhones(); health();}catch(e){b.checked=linked.on; oops(e);}},
  phoneown:async b=>{try{linked=await api("/setup/phones/code",{own:b.checked}); paintPhones();}catch(e){b.checked=linked.own; oops(e);}},
  phonemay:async b=>{try{linked=await api("/setup/phones/"+b.dataset.id,{own:b.checked}); paintPhones();}catch(e){b.checked=!b.checked; oops(e);}},
  phonename:async b=>{const {id}=b.dataset, was=linked.phones.find(p=>p.id===id).name, name=await askText("Name of this device","","Rename",false,was); if(!name||name===was) return; try{linked=await api("/setup/phones/"+id,{name}); paintPhones();}catch(e){oops(e);}},
  dropphone:async b=>{const {id}=b.dataset, name=linked.phones.find(p=>p.id===id).name; if(!await ask(`Disconnect “${name}”?`,"It can no longer open Slate Studio until it is connected again. What was made on it stays.","Disconnect")) return;
    try{linked=await api("/setup/phones/"+id,undefined,"DELETE"); paintPhones(); $("[data-k=phonesopen]").focus();}catch(e){oops(e);}},
}));
// A device that may not delete does not see the buttons that do; api.py refuses it in any case.
if(FAR) api("/device").then(d=>document.body.classList.toggle("guest",!d.own)).catch(()=>{});
