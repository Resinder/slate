"use strict";
// The Setup page: what this computer still needs to make films, one button that gets it, and where programs and models are.
// Uses the helpers of app.js and, for models and downloads, of models.js (I, loads, got, coming, gb, tags).
let S=null, setupTimer=0;
let wanted=null;                     // ids of the model sets to download; null until the page knows what suits this computer
let adding=false, sought=false;      // adding: the button was pressed; sought: Slate was started again once because something was installed

function setupPage(){
  page="setup"; document.title="Setup · Slate";
  app.innerHTML=`<div class="page"><div class="mhead"><h1>Setup</h1></div><p id="pc" class="dust">Looking at what this computer has…</p><div id="loads" aria-live="polite"></div><div id="sheet"></div><div id="where"></div></div>`;
  loadSetup(true); watchLoads();
}
async function loadSetup(all){
  clearTimeout(setupTimer);
  try{const [s,i]=await Promise.all([api("/setup"),all||!I?api("/models/installed"):I]); S=s; I=i;}catch{if(page==="setup") setupTimer=setTimeout(loadSetup,3000,all); return;}
  if(page!=="setup") return;
  wanted??=new Set(I.sets.filter(s=>s.fit!=="large"&&s.ads!==false).map(s=>s.id));
  paintSetup(); if(all&&!$("#where").contains(document.activeElement)) paintPlaces();
  if(S.found&&!sought){sought=true; toast("Slate found a program that you installed, and starts again to use it."); H=await api("/setup/restart",{}).catch(()=>H); health();}
  setupTimer=setTimeout(loadSetup,5000);  // the user installs Ollama or VoiceStudio in the meantime
}
const lacks=s=>s.missing||s.id==="effects"&&!S.nodes;
const onWay=how=>loads.some(d=>d.how===how&&(d.status==="waiting"||d.status==="running"));
// what the button gets: [what to ask the server for, bytes]
function toGet(){
  const w=S.writer, sets=I.sets.filter(s=>wanted.has(s.id)&&lacks(s)), files=new Map(sets.flatMap(s=>s.files).filter(f=>!f.here).map(f=>[f.path,f.size])), list=[];
  if(!S.comfyui&&S.windows&&!onWay("comfyui")) list.push(["/setup/get",{what:"comfyui"},2.1e9]);
  for(const s of sets) if(s.missing&&!coming(s)) list.push(["/models/download",{site:"set",id:s.id,file:""},s.files.reduce((a,f)=>{const n=files.get(f.path)||0; files.delete(f.path); return a+n;},0)]);  // sets share files
  if(w.running&&!w.has&&w.ollama&&!onWay("writer")) list.push(["/setup/get",{what:"writer"},w.model==="gemma4:12b"?8e9:0]);
  if(wanted.has("effects")&&!S.nodes&&!onWay("nodes")) list.push(["/setup/get",{what:"nodes"},0]);
  return list;
}
function paintSetup(){
  if(!S||!I||!wanted) return; const h=I.hardware, w=S.writer, list=toGet(), sum=list.reduce((a,x)=>a+x[2],0), here=list.reduce((a,x)=>a+(x[1].what==="writer"?0:x[2]),0);
  const link=(to,name)=>`<a class="btn" href="${to}" target="_blank" rel="noopener noreferrer">${name}</a>`, way="On its way";
  const row=(n,done,name,what,text,state,more="")=>`<li${done?` class="done"`:""}><span class="num">${done?icon("check"):n}</span><div><h2>${name}</h2><p class="dust">${what}</p>${text?`<p class="small path">${text}</p>`:""}</div><div class="state small">${done?"Ready":state}</div>${more}</li>`;
  const base=s=>s.id==="picture"||s.id==="video", need=I.sets.filter(s=>base(s)&&s.missing), sets=[...I.sets].sort((a,b)=>base(b)-base(a));
  put($("#pc"),`${h.vram?`${esc(h.gpu)} with ${Math.round(h.vram/2**30)} GB, ${Math.round(h.ram/2**30)} GB of system memory. `:""}Everything runs on this computer. Slate downloads what is ticked, one after the other, and goes on after a restart.`);
  put($("#sheet"),`<ol class="sheet">`
    +row(1,!!S.comfyui,"Picture engine","ComfyUI runs the models for pictures, video, music and effects.",S.comfyui?esc(S.comfyui):S.windows?"Slate installs it in its own folder.":"Install it as its site describes, then enter its folder below.",onWay("comfyui")?way:S.windows?"Needed":link("https://docs.comfy.org/installation/manual_install","How to install"))
    +row(2,!need.length,"Models","No film is made without the first two. The others add what they say.","",need.length?"Needed":"",`<div class="sets">${sets.map(s=>{
      const text=`<span>${esc(s.job)}<small>${esc(s.name)}</small></span>${tags(s,s.fit==="fits"?"":s.fit)}<span class="size small">${gb(s.missing||s.size)}</span>`;
      return !lacks(s)?`<div class="row"><span class="got">${icon("check")}</span>${text}</div>`:coming(s)||s.id==="effects"&&onWay("nodes")?`<div class="row"><span class="got">${icon("download")}</span>${text}</div>`
        :`<label class="check"><input type="checkbox" data-act="want" data-id="${s.id}" data-k="want${s.id}"${wanted.has(s.id)?" checked":""}>${text}</label>`;}).join("")}</div>`)
    +row(3,w.has,"Writer","Ollama writes storyboards and compares the pictures with your script.",w.has?esc(w.model):w.running?w.ollama?`Ollama is running. Its model ${esc(w.model)} is missing.`:`The service you chose does not offer the model ${esc(w.model)}.`:"Install it and leave this page open: Slate notices. If it is installed, open it from the Start menu.",
      w.running?onWay("writer")?way:"Recommended":link("https://ollama.com/download","Get Ollama"))
    +row(4,!!S.voicestudio,"Voice","VoiceStudio speaks the narration and the dialogue, also with a copy of your own voice. Its voices are not for ads.",S.voicestudio?esc(S.voicestudio):S.windows?"Install it and leave this page open: Slate notices. Without it, films have no narration, or your own recordings.":"It is only made for Windows. You can record the narration yourself.",
      S.windows?link("https://github.com/debpalash/VoiceStudio/releases/latest","Get VoiceStudio"):"")
    +`</ol><div class="total">${list.length?`<div><b>${gb(sum)} to download</b><p class="dust small">Models go to ${esc(S.models)}, where ${gb(S.free)} are free.</p>${here+5e9>S.free?`<p class="err small">That is not enough space. Untick something, or choose another folder below.</p>`:""}</div><button class="primary" data-act="getall" data-k="getall"${adding||here+5e9>S.free?" disabled":""}>${icon("download")}${adding?"Adding to the list…":"Download"}</button>`
      :`<div><b>${active()?"Everything else is on its way":H?.needs.length?"Something is still missing":"You can make films"}</b><p class="dust small">${active()?"You can write a storyboard in the meantime.":H?.needs.length?"See the steps above.":"Whatever you left out can be added here at any time."}</p></div><a class="btn${H?.needs.length?"":" primary"}" href="#/">Go to your films</a>`}</div>`);
}
function paintPlaces(){
  const place=(k,name,at)=>field(name,`<input type="text" name="${k}" spellcheck="false" value="${esc(S.own[k])}" placeholder="${esc(at||"Not found")}">`);
  $("#where").innerHTML=`<details><summary>Folders</summary><p class="dust small" style="max-width:70ch;margin-bottom:14px">Leave a field empty and Slate finds the folder itself. A new model folder starts empty: files are not moved, but you can move them yourself. Slate starts again when you save.</p>
    <form id="places">${place("models","Models",S.models)}<div class="drives" role="group" aria-label="Put the models on another disk">${S.disks.map(d=>`<button type="button" data-act="drive" data-v="${esc(d.path+(S.windows?"Slate models":d.path.endsWith("/")?"slate-models":"/slate-models"))}">${esc(d.path)} ${gb(d.free)} free</button>`).join("")}</div>
    <div class="pair">${place("comfyui","ComfyUI",S.comfyui)}${S.windows?place("voicestudio","VoiceStudio",S.voicestudio):""}</div><button>Save folders</button></form></details>`;
}
async function savePlaces(form){
  const all=Object.fromEntries(new FormData(form)), changed=Object.fromEntries(Object.entries(all).filter(([k,v])=>v.trim()!==S.own[k])); if(!Object.keys(changed).length) return toast("No folder has changed.");
  try{H=await api("/setup/folders",changed); I=null; toast("Saved. Slate starts again."); document.activeElement.blur(); health();}catch(e){oops(e);}
}
Object.assign(acts,together(acts,{
  want:b=>{b.checked?wanted.add(b.dataset.id):wanted.delete(b.dataset.id); paintSetup();},
  getall:async()=>{const list=toGet(); adding=true; paintSetup();
    for(const [to,body] of list) try{got(await api(to,body));}catch(e){oops(e);}
    adding=false; paintSetup();},
  drive:b=>{$("#places [name=models]").value=b.dataset.v;},
}));
