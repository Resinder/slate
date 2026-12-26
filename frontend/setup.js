"use strict";
// The Setup page: what this computer still needs to make films, one button that gets it, and where programs and models are.
// Uses the helpers of app.js and, for models and downloads, of models.js (I, loads, got, coming, gb, tags).
let S=null, setupTimer=0;
let wanted=null;                     // ids of the model sets to download; null until the page knows what a first film takes here
let lacked=false;                    // Windows lacked something when the page last looked
let adding=false, sought=false;      // adding: the button was pressed; sought: Slate was started again once because something was installed

function setupPage(){
  page="setup"; document.title="Setup · Slate Studio"; if(FAR) return farSetup();
  app.innerHTML=`<div class="page"><div class="mhead"><h1>Setup</h1></div><p id="pc" class="dust">Looking at what this computer has…</p><div id="lacks"></div><div id="locked"></div><div id="version"></div><div id="loads" aria-live="polite"></div><div id="start"></div><div id="sheet"></div><div id="accounts"></div><div id="filmsat"></div><div id="where"></div><div id="backup"></div><div id="phones"></div><div id="connect"></div><div id="ondesk"></div></div>`;
  links=null; loadSetup(true); watchLoads(); loadVersion(); loadLinks();
}
async function loadSetup(all){
  clearTimeout(setupTimer); if(FAR) return;
  try{const [s,i]=await Promise.all([api("/setup"),all||!I?api("/models/installed"):I]); S=s; I=i;}catch{if(page==="setup") setupTimer=setTimeout(loadSetup,3000,all); return;}
  if(page!=="setup") return;
  if(lacked&&!S.lacks.length) api("/engines/start",{}).then(health).catch(()=>{});  // they may have given up without it
  lacked=S.lacks.length>0;
  wanted??=new Set(packOf("first").map(s=>s.id));
  paintSetup(); paintAccounts(); if(all&&!$("#where").contains(document.activeElement)&&!$("#where details[open]")) paintPlaces(); if(all){loadFilmsAt(); loadBackup(); loadPhones(); loadConnect();}
  if(S.found&&!sought){sought=true; toast("Slate Studio found a program that you installed, and starts again to use it."); H=await api("/setup/restart",{}).catch(()=>H); health();}
  setupTimer=setTimeout(loadSetup,5000);  // the user installs Ollama in the meantime
}
async function loadVersion(){ // asks GitHub, only when this page is opened
  let v; try{v=await api("/setup/version");}catch(e){v={note:e.message,new:[]};} if(page!=="setup") return;
  const made=v.date&&new Date(v.date).toLocaleDateString("en",{day:"numeric",month:"long",year:"numeric"}), n=v.new.length;
  put($("#version"),n&&!v.note?`<section class="newer"><div><h2>A new version of Slate Studio is here</h2><p class="dust">Yours is from ${made}. Your films, files and settings stay as they are.</p></div><button type="button" class="primary" data-act="renew">${icon("download")}Update Slate Studio</button>
      <details><summary>${n===1?"One change":n+" changes"}</summary><ul>${v.new.map(t=>`<li>${esc(t)}</li>`).join("")}</ul></details></section>`
    :`<p class="dust small">${n?"A new version is on GitHub. "+esc(v.note):v.note?esc(v.note):`Slate Studio is up to date. This version is from ${made}.`}${v.note&&v.source?` <a href="${esc(v.source)}" target="_blank" rel="noopener noreferrer">Open GitHub</a>`:""}</p>`);
}
const LACKS={runtime:["Windows needs one more part from Microsoft","The engines for pictures and speech do not start without Microsoft’s C++ runtime. Open the file that you get and press Install; Slate Studio notices it by itself.","Get it from Microsoft"],
  driver:["The driver of your graphics card is too old","The picture engine needs a newer one. Install it from NVIDIA, then start the computer again.","Get the driver"]};
// the files without which no film is made, when they have to be put into the ComfyUI of another computer
const farNeeds=()=>S.afar.includes("comfy")&&H?.needs.length?[...new Set(I.sets.filter(s=>s.needed&&H.needs.includes(s.id==="video"?"video":"picture")).flatMap(s=>s.files).filter(f=>!f.here).map(f=>f.path))]:[];
const onWay=how=>loads.some(d=>d.how===how&&(d.status==="waiting"||d.status==="running"));
// what the button gets: [what to ask the server for, bytes]
function toGet(ids=wanted){
  const w=S.writer, sets=I.sets.filter(s=>ids.has(s.id)&&lacks(s)), files=new Map(sets.flatMap(s=>s.files).filter(f=>!f.here).map(f=>[f.path,f.size])), list=[];
  if(!S.comfyui&&!S.cannot&&!onWay("comfyui")) list.push(["/setup/get",{what:"comfyui"},S.windows?2.1e9:3e9]);
  for(const s of sets) if(!coming(s)) list.push(["/models/download",{site:"set",id:s.id,file:""},s.files.reduce((a,f)=>{const n=files.get(f.path)||0; files.delete(f.path); return a+n;},0)]);  // sets share files
  if(w.running&&!w.has&&w.ollama&&!penComing(w.model)) list.push(["/setup/get",{what:"writer"},w.choices.find(c=>c.used)?.size||0]);
  return list;
}
// the two choices at the top: what a first film takes, and all that suits the card
const packOf=k=>I.sets.filter(s=>k==="first"?s.first:s.advised), sumOf=list=>list.reduce((a,x)=>a+x[2],0);
const loadTime=n=>{const h=n*8/1e8/3600, half=Math.round(h*2)/2; return h<.9?Math.ceil(h*12)*5+" minutes":half===1?"1 hour":half+" hours";};  // at 100 Mbit/s
function packsHtml(){
  const open=I.sets.filter(s=>wanted.has(s.id)&&lacks(s)).map(s=>s.id), packs=["first","all"].map(k=>[k,packOf(k),packOf(k).filter(lacks)]); if(!packs[1][2].length) return "";
  const on=packs.find(([,,left])=>left.length===open.length&&left.every(s=>wanted.has(s.id)))?.[0];
  const says={first:["For my first film",`Picture, video${packs[0][1].some(s=>s.id==="music")?", voice and music":" and voice"}. You can add the rest at any time.`],all:["Everything","Every model set that suits your graphics card."]};
  return `<div class="packs" role="radiogroup" aria-label="What to download">${packs.map(([k,all,left])=>{const n=sumOf(toGet(new Set(all.map(s=>s.id))));
    return `<label><input type="radio" name="pack" value="${k}" data-act="pack" data-k="pack${k}"${on===k?" checked":""}><span><b>${says[k][0]}</b><small>${says[k][1]}</small></span><span class="size">${n?gb(n):left.length?"On its way":k==="first"&&farNeeds().length?"See step 2":"Ready"}</span></label>`;}).join("")}</div>`;
}
// the models that can write: which one does, what fits, and what can go
const penComing=name=>loads.some(d=>d.how==="writer"&&d.file===name&&(d.status==="waiting"||d.status==="running"));
let penTry="";  // the model that is being tried
function pensHtml(w){
  const row=(c,i)=>`<div class="row pen"><input type="radio" name="pen" id="pen${i}" value="${esc(c.name)}" data-act="setpen" data-k="pen${i}"${(penTry||w.model)===c.name?" checked":""}${penTry?" disabled":""}><label for="pen${i}">${esc(c.name)}<small>${penTry===c.name?"Trying it. This can take a minute.":[c.advised&&"Recommended for this computer",penComing(c.name)&&"On its way"].filter(Boolean).join(". ")}</small></label>${tags(c,c.fit,c.here)}<span class="size small">${c.size?gb(c.size):""}</span>${c.here&&!c.used?`<button type="button" class="icon quiet" data-act="droppen" data-v="${esc(c.name)}" aria-label="Delete ${esc(c.name)}" title="Delete">${icon("trash")}</button>`:"<span></span>"}</div>`;
  return w.choices.length?`<div class="sets"><details${$("[data-k=pens]")?.parentElement.open?" open":""}><summary data-k="pens">Choose the model</summary><p class="dust small">A larger model usually writes better and takes longer. What you added to Ollama yourself is listed too, if it can also see pictures.</p><div role="radiogroup" aria-label="The writer’s model">${w.choices.map(row).join("")}</div></details></div>`:"";
}
function paintSetup(){
  if(!S||!I||!wanted) return; const h=I.hardware, w=S.writer, list=toGet(), sum=sumOf(list), here=list.reduce((a,x)=>a+(x[1].what==="writer"?0:x[2]),0);
  const link=(to,name)=>`<a class="btn" href="${to}" target="_blank" rel="noopener noreferrer">${name}</a>`, way="On its way";
  const row=(n,done,name,what,text,state,more="")=>`<li${done?` class="done"`:""}><span class="num">${done?icon("check"):n}</span><div><h2>${name}</h2><p class="dust">${what}</p>${text?`<p class="small path">${text}</p>`:""}</div><div class="state small">${done?"Ready":state}</div>${more}</li>`;
  const base=s=>s.needed, need=I.sets.filter(s=>base(s)&&s.missing&&H?.needs.includes(s.id==="video"?"video":"picture")), sets=[...I.sets].sort((a,b)=>base(b)-base(a)), got=sets.filter(s=>!lacks(s)), first=sets.filter(s=>base(s)&&lacks(s)).length;
  const far=farNeeds();
  const set=s=>{const text=`<span>${esc(s.job)}<small>${esc(s.name)}${s.why&&lacks(s)?". "+esc(s.why):""}</small></span>${tags(s,s.fit==="fits"?"":s.fit)}<span class="size small">${gb(s.missing||s.size)}</span>`;
    return !lacks(s)?`<div class="row"><span class="got">${icon("check")}</span>${text}</div>`:coming(s)?`<div class="row"><span class="got">${icon("download")}</span>${text}</div>`
      :`<label class="check"><input type="checkbox" data-act="want" data-id="${s.id}" data-k="want${s.id}"${wanted.has(s.id)?" checked":""}>${text}</label>`;};
  put($("#pc"),`${h.vram?`${esc(h.gpu)} with ${Math.round(h.vram/2**30)} GB, ${Math.round(h.ram/2**30)} GB of system memory. `:""}${S.afar.length?"Some of the engines run on another computer.":"Everything runs on this computer."}${list.length||active()?" Slate Studio downloads what you choose, one after the other, and goes on after a restart.":""}`);
  put($("#lacks"),S.lacks.map(({what,get})=>`<section class="newer"><div><h2>${LACKS[what][0]}</h2><p class="dust">${LACKS[what][1]}</p></div><a class="btn primary" href="${esc(get)}" target="_blank" rel="noopener noreferrer">${icon("download")}${LACKS[what][2]}</a></section>`).join(""));
  put($("#sheet"),`<ol class="sheet">`
    +row(1,!!S.comfyui,"Picture engine","ComfyUI runs the models for pictures, video, music and effects.",S.comfyui?esc(S.comfyui):S.cannot?`${esc(S.cannot)} If you have ComfyUI already, enter its folder below.`:"Slate Studio installs it in its own folder.",onWay("comfyui")?way:!S.cannot?"Needed":link("https://docs.comfy.org/installation/manual_install","How to install"))
    +row(2,!need.length,"Models",far.length?"The ComfyUI on the other computer does not have all that a film needs. Slate Studio cannot put files there, but it notices when they are there.":got.length<sets.length?"Your choice at the top says which."+(first?` No film is made without the first ${first===1?"one":first}; the others add what they say.`:""):"All the model sets that Slate Studio recommends for its work are here.",far.length?`Put these files into the folder models of that ComfyUI: ${far.map(esc).join(", ")}`:"",need.length?"Needed":"",`<div class="sets">${got.length<sets.length?`<details${$("[data-k=picks]")?.parentElement.open?" open":""}><summary data-k="picks">Choose single sets</summary>${sets.filter(lacks).map(set).join("")}</details>`:""}${got.length?`<details><summary data-k="gotsets">${got.length===1?"1 set is":got.length+" sets are"} installed</summary>${got.map(set).join("")}</details>`:""}</div>`)
    +row(3,w.has,"Writer","Ollama turns your sentences into a film: it writes the storyboard. It also compares the pictures with your script. Without it you start with a blank storyboard.",w.has?esc(w.model):w.running?w.ollama?`Ollama is running. Its model ${esc(w.model)} is missing.`:`The service you chose does not offer the model ${esc(w.model)}.`:"Install it and leave this page open: Slate Studio notices. If it is installed, open it.",
      w.running?penComing(w.model)?way:"Needed":link("https://ollama.com/download","Get Ollama"),pensHtml(w))
    +`</ol>`);
  put($("#start"),`${packsHtml()}<div class="total">${list.length?`<div><b>${gb(sum)} to download</b><p class="dust small">About ${loadTime(sum)} at 100 Mbit/s. Models go to ${esc(S.models)}, where ${gb(S.free)} are free.</p>${here+5e9>S.free?`<p class="err small">That is not enough space. Choose less, or another folder below.</p>`:""}</div><button class="primary" data-act="getall" data-k="getall"${adding||here+5e9>S.free?" disabled":""}>${icon("download")}${adding?"Adding to the list…":"Download"}</button>`
      :`<div><b>${active()?"Everything else is on its way":H?.needs.length?"Something is still missing":"You can make films"}</b><p class="dust small">${active()?"You can write a storyboard in the meantime.":H?.needs.length?"See the steps below.":!w.has?"Only the writer is missing, step 3. Without it you start with a blank storyboard.":got.length<sets.length?"Whatever you left out can be added here at any time.":"Nothing is missing."}</p></div><a class="btn${H?.needs.length?"":" primary"}" href="#/">Start making something</a>`}</div>`);
}
function paintPlaces(){
  const place=(k,name,at)=>field(name,`<input type="text" name="${k}" spellcheck="false" value="${esc(S.own[k])}" placeholder="${esc(at||"Not found")}">`);
  $("#where").innerHTML=`<details><summary>Folders</summary><p class="dust small" style="max-width:70ch;margin-bottom:14px">Leave a field empty and Slate Studio finds the folder itself. A new model folder starts empty: files are not moved, but you can move them yourself. Slate Studio starts again when you save.</p>
    <form id="places">${place("models","Models",S.models)}<div class="drives" role="group" aria-label="Put the models on another disk">${S.disks.map(d=>`<button type="button" data-act="drive" data-v="${esc(d.path+(S.windows?"Slate models":d.path.endsWith("/")?"slate-models":"/slate-models"))}">${esc(d.path)} ${gb(d.free)} free</button>`).join("")}</div>
    ${place("comfyui","ComfyUI",S.comfyui)}<button>Save folders</button></form></details>`;
  $("#ondesk").innerHTML=S.windows?`<div class="btnrow"><button type="button" data-act="shortcut">Put Slate Studio on the desktop</button><span class="dust small">and in the Start menu. This also renews an old icon.</span></div>`:"";
}
async function savePlaces(form){
  const all=Object.fromEntries(new FormData(form)), changed=Object.fromEntries(Object.entries(all).filter(([k,v])=>v.trim()!==S.own[k])); if(!Object.keys(changed).length) return toast("No folder has changed.");
  try{H=await api("/setup/folders",changed); I=null; toast("Saved. Slate Studio starts again."); form.closest("details").open=false; document.activeElement.blur(); health();}catch(e){oops(e);}
}
Object.assign(acts,together(acts,{
  want:b=>{b.checked?wanted.add(b.dataset.id):wanted.delete(b.dataset.id); paintSetup();},
  pack:b=>{wanted=new Set(packOf(b.value).map(s=>s.id)); paintSetup();},
  getall:async()=>{const list=toGet(); adding=true; paintSetup();
    for(const [to,body] of list) try{got(await api(to,body));}catch(e){oops(e);}
    adding=false; paintSetup(); $("#loads")?.scrollIntoView({block:"center"});},
  renew:async b=>{if(!await ask("Update Slate Studio?","It gets the new version and starts again. You cannot render for a few minutes.","Update")) return; b.disabled=true;
    try{const j=await api("/setup/version",{}); toast("The update has started."); await jobDone(j);}catch(e){oops(e); b.disabled=false;} health();},
  shortcut:async b=>{b.disabled=true; try{await api("/setup/shortcut",{}); toast("Slate Studio is on your desktop and in the Start menu.");}catch(e){oops(e);} b.disabled=false;},
  setpen:async b=>{const name=b.value; if(name===S.writer.model) return; penTry=name; paintSetup();
    try{S=await api("/setup/writer",{model:name}); toast(S.writer.has?`${name} writes from now on.`:`${name} is chosen. Press Download to get it.`);}catch(e){oops(e);} penTry=""; paintSetup(); $("[name=pen]:checked")?.focus(); health();},
  droppen:async b=>{const name=b.dataset.v, c=S.writer.choices.find(c=>c.name===name);
    if(!await ask(`Delete ${name}?`,`That frees up to ${gb(c.size)}. Other programs that use Ollama lose this model too, and only a new download brings it back.`,"Delete")) return;
    try{S=await api("/setup/writer?model="+encodeURIComponent(name),undefined,"DELETE"); toast(`${name} is deleted.`);}catch(e){oops(e);} paintSetup();},
  drive:b=>{$("#places [name=models]").value=b.dataset.v;},
}));
