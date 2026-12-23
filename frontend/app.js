"use strict";
// Slate Studio UI. Pages: #/ (films), #/film/<id> (workspace; its settings are in panels.js, its choosers in craft.js, the writer in writer.js), #/quick (quick.js),
// #/library (library.js), #/models (models.js), #/setup (setup.js). The server holds the film; this file shows it, saves edits as you type and never keeps anything that a reload would lose.
const $=s=>document.querySelector(s), app=$("#app");
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>"&#"+c.charCodeAt(0)+";");
const url=f=>/^(\/|blob:)/.test(f)?f:"/outputs/"+encodeURIComponent(f);  // library files and new recordings bring their own address
const clock=s=>{s=Math.round(s);return Math.floor(s/60)+":"+String(s%60).padStart(2,"0");};
const about=s=>s<60?"under a minute":s<3600?`about ${Math.round(s/60)} min`:`about ${(s/3600).toFixed(1)} h`;
const cap=s=>s?s[0].toUpperCase()+s.slice(1):"";

let O=null;                          // options: formats, languages, cameras, defaults
let M={image_models:[],loras:[],voices:[],can:{}};   // what the engines offer; filled in when they answer
let F=null, sel=null;                // the open film, and the selected scene id (null = the whole film)
let page="", pollTimer=0;

// ================= server =================
async function api(path,body,method){
  let r; const json=body!==undefined&&!(body instanceof FormData);
  try{r=await fetch(path,{method:method||(body===undefined?"GET":"POST"),body:json?JSON.stringify(body):body,headers:json?{"Content-Type":"application/json"}:{}});}
  catch{health();throw new Error("Slate Studio is not running. Start Slate Studio from your desktop, then try again.");}
  const d=await r.json().catch(()=>({}));
  if(!r.ok) throw Object.assign(new Error(typeof d.detail==="string"?d.detail:d.error||`The request failed (${r.status}).`),{status:r.status});
  return d;
}
// Replace an element's content only when it changed: a playing video, scrolling and keyboard focus survive a refresh.
function put(el,html){
  if(!el||el._html===html) return;
  const a=document.activeElement, k=el.contains(a)&&a.dataset.k;
  el.innerHTML=el._html=html;
  if(k) el.querySelector(`[data-k="${k}"]`)?.focus();
}
let toastTimer=0;
function toast(msg,act,label){
  const t=$("#toast"); t.innerHTML=`<span>${esc(msg)}</span>`+(act?`<button data-act="${act}">${label}</button>`:""); t.hidden=false; t.hidePopover(); t.showPopover();  // above an open dialog
  clearTimeout(toastTimer); toastTimer=setTimeout(()=>t.hidden=true,act?9000:6000);
}
const oops=e=>toast(e.message);
function ask(title,text,yes){
  return new Promise(ok=>{const d=$("#dialog"); d.className="";
    d.innerHTML=`<h2>${esc(title)}</h2><p>${esc(text)}</p><form method="dialog" class="end"><button value="">Cancel</button><button class="stop" value="yes">${esc(yes)}</button></form>`;
    d.returnValue=""; d.onclose=()=>ok(d.returnValue==="yes"); d.showModal();});
}
function askText(title,text,yes,free=false){ // -> what was typed, or null when cancelled; free: it may be nothing
  return new Promise(ok=>{const d=$("#dialog"); d.className="";
    d.innerHTML=`<h2>${esc(title)}</h2><form method="dialog"><p id="hint">${esc(text)}</p><textarea${free?"":" required"} aria-label="${esc(title)}" aria-describedby="hint"></textarea><div class="end"><button value="" formnovalidate>Cancel</button><button class="primary" value="yes">${esc(yes)}</button></div></form>`;
    d.returnValue=""; d.onclose=()=>ok(d.returnValue==="yes"?d.querySelector("textarea").value.trim():null); d.showModal(); d.querySelector("textarea").focus();});
}

// ================= engines =================
let H, met=false, seen="", again=false, healthTimer=0;  // H is null when Slate does not answer; met: it has answered once; again: it said that it starts again
// what the server says about an engine: {name, state, error}. A stopped one is started by the first job that needs it.
const light=e=>`<i class="lamp ${{ready:"on",starting:"wait",stopped:"",resting:"rest"}[e?.state]??"off"}"></i>`;
async function health(){
  clearTimeout(healthTimer);
  let h=null; try{h=await (await fetch("/health",{signal:AbortSignal.timeout(12000)})).json();}catch{}
  if(h&&!met){met=true; if(h.needs.length&&!location.hash) location.hash="#/setup";}  // the first thing a new user needs
  H=h; if(h) again=h.restarting;
  const lamp=(e,name)=>`<span>${light(e)}${name}</span>`, now=h&&!h.restarting?`${h.engine.state} ${h.voice.state==="missing"}`:"";
  put($("#lights"),lamp(h?.engine,"Picture")+lamp(h?.voice,"Voice")+lamp(h?.writer,"Writer")); if(enginesOpen()) paintEngines();
  const msg=banner();
  if(h&&(now!==seen||!O)) reconnect();
  seen=now;
  healthTimer=setTimeout(health,again?1500:msg||enginesOpen()?5000:20000);
}
function banner(){
  if(H===undefined) return ""; const h=H, set=`<a class="btn" href="#/setup">Open the setup</a>`, here=page==="setup";
  const trouble=(k,name,wait)=>{const {state,error}=h[k]; if(state==="missing") return here?"":`<b>The ${name} is missing.</b> ${esc(error)} ${set}`; return state!=="starting"&&state!=="failed"?"":state==="starting"?wait&&`<b>The ${name} is starting.</b> ${wait}`
    :`<b>The ${name} does not start.</b> <button class="quiet" data-act="settings">Show details</button>`;};
  const msg=again?"<b>Slate Studio starts again</b> to use what is new. If a render is running, it finishes first."
    :!h?"<b>Slate Studio has stopped.</b> Start Slate Studio from your desktop. This page reconnects by itself and then saves what you typed."
    :h.needs.length?here?"":`<b>Slate Studio is not ready to make films yet.</b> Something it needs is missing. ${set}`
    :trouble("engine","picture engine","You can write and edit in the meantime.")||trouble("voice","voice engine","")
    ||(here?"":h.writer.state!=="ready"?"<b>The writer (Ollama) is not running.</b> You can still start with a blank storyboard; pictures will not be checked.":h.writer.error?`<b>The writer has no model yet.</b> ${esc(h.writer.error)} ${set}`:"");
  put($("#banner"),msg); $("#banner").hidden=!msg; return msg;
}
async function reconnect(){
  try{
    if(!O){O=await api("/options"); route();}
    else if(page==="film"&&pending) flush().catch(oops);
    if(page==="setup") loadSetup(true);
    M=await api("/models");  // slow while the engines start, so nothing waits for it
  }catch{return;}
  if(page==="film"&&!$("#fields").contains(document.activeElement)) paintFields(); if(page==="quick"&&!Q.topic) paintQuick();  // some choices need a model
  for(const [name,list] of [["voice",voices],["imgmodel",models],["lora",loras]])
    app.querySelectorAll(`[name=${name}],[data-s=${name}],[data-d=${name}]`).forEach(e=>{if(e!==document.activeElement) e.innerHTML=list(e.value);});
}

// The room takes its light from the picture on show.
const glow=(el,file)=>el?.style.setProperty("--amb",file?`url("${url(file)}")`:"none");

// ================= form pieces =================
const opt=(v,name,cur)=>`<option value="${esc(v)}"${v===cur?" selected":""}>${esc(name)}</option>`;
const opts=(list,cur)=>(cur&&!list.includes(cur)?[cur,...list]:list).map(v=>opt(v,v,cur)).join("");
const langs=cur=>Object.entries(O.langs).map(([k,v])=>opt(k,v,cur)).join("");
const models=cur=>opt("auto","Auto",cur)+opts(M.image_models,cur==="auto"?"":cur);
const loras=cur=>opt("","None",cur)+(cur&&!M.loras.some(l=>l.id===cur)?opt(cur,cur,cur):"")+M.loras.map(l=>opt(l.id,l.name,cur)).join("");
const voices=cur=>opt("",page==="quick"?"As described below":"Automatic voice",cur)+M.voices.map(v=>opt(v.id,v.name,cur)).join("")+(cur&&!M.voices.some(v=>v.id===cur)?opt(cur,"Saved voice",cur):"");
const formats=cur=>opts([...O.formats.map(f=>f.name),"Custom"],cur);
// The formats, drawn in their real proportions. "YouTube HD 16:9 (1280×720) — heavy" reads as "16:9 HD".
const shapes=(cur,custom)=>`<div class="shapes" role="group" aria-label="Format">${O.formats.map(f=>{const k=20/Math.max(f.w,f.h), [,ratio]=f.name.match(/(\d+:\d+)/)||[,f.name];
  return `<button type="button" data-act="fmt" data-v="${esc(f.name)}" data-k="${esc(f.name)}" aria-pressed="${f.name===cur}" title="${esc(f.name)}"><i style="width:${f.w*k}px;height:${f.h*k}px"></i>${ratio}${/ HD /.test(f.name)?" HD":""}</button>`;}).join("")}${custom?`<button type="button" data-act="fmt" data-v="Custom" data-k="Custom" aria-pressed="${cur==="Custom"}">Custom</button>`:""}</div>`;
let uid=0;
const field=(label,ctl)=>{const id="f"+(++uid);return `<div class="field"><label for="${id}">${label}</label>${ctl.replace(/^<(\w+)/,`<$1 id="${id}"`)}</div>`;};
const check=(attrs,on,label,hint="")=>`<label class="check"><input type="checkbox" ${attrs}${on?" checked":""}><span>${label}${hint?`<small>${hint}</small>`:""}</span></label>`;

// ================= films page =================
const DRAFT={mode:"film",synopsis:"",cta:"",scenes:4,preset:"",style:"",settings:{lang:""}};
const EXAMPLES={film:["A small robot in an abandoned city finds a flower and protects it through the winter.","A lighthouse keeper discovers that the light is keeping something asleep.","Two rival street musicians have to share one umbrella."],
  ad:["EcoBrew, a reusable cup that keeps coffee hot for six hours. For commuters.","A neighbourhood bakery that opens at 5 a.m. Warm, honest, a little funny.","Trail shoes made from recycled fishing nets."]};
let writing=false;
async function filmsPage(){
  page="films"; document.title="Slate Studio";
  app.innerHTML=`<div class="page"><div class="glow"></div><form class="hero" id="brief"></form><div id="shelf"></div></div>`; paintBrief(); paintShelf();
}
const pill=(name,pic,ctl)=>`<label class="pill" title="${name}">${icon(pic)}${ctl.replace(/^<(\w+)/,`<$1 aria-label="${name}"`)}</label>`;
function paintBrief(){
  const s={...O.defaults,...DRAFT.settings}, ad=DRAFT.mode==="ad", box=$("#brief"), off=writing?" disabled":""; if(!box) return;
  box.innerHTML=`<div class="kind"><div class="seg" role="group" aria-label="Kind"><button type="button" data-act="mode" data-v="film" aria-pressed="${!ad}">Film</button><button type="button" data-act="mode" data-v="ad" aria-pressed="${ad}">Ad</button></div><button type="button" class="quiet" data-act="presets">${icon("copy")}<span>${DRAFT.preset?"Preset: "+esc(presets.find(p=>p.id===DRAFT.preset)?.name):"Use a preset"}</span></button><button type="button" class="quiet" data-act="addpics"${writing||pics.length>=O.max_pictures?" disabled":""}>${icon("picture")}<span>${pics.length?"Add more files":"Start from pictures or videos"}</span></button></div>
    <h1>${ad?"What are you advertising?":"What is your film about?"}</h1>
    <div class="composer"><textarea id="synopsis" aria-label="${ad?"Product or brief":"Synopsis"}" data-d="synopsis" placeholder="${pics.length?"What should they tell together? You can leave this empty: Slate Studio looks at them and writes one scene for each. A video stays as it is.":ad?"The product, who it is for, and the feeling it should leave.":"A few sentences are enough. Slate Studio writes the scenes, and you change what you like before anything is rendered."}">${esc(DRAFT.synopsis)}</textarea>${picRow()}
      ${ad?`<input type="text" aria-label="Call to action" data-d="cta" placeholder="Call to action, for example: Order yours today" value="${esc(DRAFT.cta)}">`:""}
      <div class="setup">${choice("look",lookOf(DRAFT.style)).replace("Automatic",DRAFT.style?"From your preset":"Automatic")}${shapes(s.fmt)}</div>
      <div class="bar">${pill("Scenes","scenes",`<input type="number" min="1" max="${O.max_scenes}" ${pics.length?`value="${pics.length}" disabled title="One scene for each file"`:`value="${DRAFT.scenes}" data-d="scenes"`}>`)}${pill("Language","globe",`<select data-d="lang">${opt("","As you write",s.lang)}${langs(s.lang)}</select>`)}${pill("Voice","voice",`<select data-d="voice">${voices(s.voice)}</select>`)}${pill("Pictures per second","motion",`<select data-d="fps">${O.fps.map(f=>opt(f.fps,f.fps+" fps",s.fps)).join("")}</select>`)}<label class="pill toggle" title="The writer gives lines to the people in the film"><input type="checkbox" data-d="dialogue"${s.dialogue?" checked":""}>${icon("lips")}People talk</label>
        <span class="gap"></span>${pics.length?"":`<button type="button" class="quiet" data-act="blank"${off}>Start blank</button>`}<button class="primary"${off}>${icon("spark")}${writing?"Writing the storyboard…":"Write storyboard"}</button></div></div>
    ${writing?`<p class="examples dust small">${pics.length?"Slate Studio looks at every file first, then it writes. If something is rendering, it waits for that.":"The writer loads first, so this can take a minute."}</p>`:DRAFT.synopsis||pics.length?"":`<div class="examples">${EXAMPLES[DRAFT.mode].map(e=>`<button type="button" data-act="example">${icon("spark")}<span>${esc(e)}</span></button>`).join("")}</div>`}`;
}
async function newFilm(blank){
  if(writing) return; if(!blank&&!pics.length&&!DRAFT.synopsis.trim()){$("#synopsis").focus();return toast("Describe your film first.");}
  writing=true; paintBrief();
  try{const v=pics.length?await filmFromPics():await api("/film",{...DRAFT,scenes:+DRAFT.scenes||4,blank}); DRAFT.synopsis=DRAFT.cta=""; writing=false;
    if(page==="films") location.hash="#/film/"+v.fid; else toast(`The storyboard for “${v.title}” is ready.`);}
  catch(e){writing=false; oops(e); if(page==="films") paintBrief();}
}
const STATUS={draft:"Storyboard",partial:"Partly rendered",changed:"Needs an update",done:"Finished"};
async function paintShelf(){
  let items; try{items=(await api("/films")).items;}catch{return;}
  if(page!=="films") return;
  glow($(".glow"),items.find(f=>f.thumb)?.thumb);
  put($("#shelf"),items.length?`<div class="shelf"><h2>Your films</h2><span class="dust small">${items.length}</span></div><div class="grid">`+items.map(f=>`
    <article class="tile"><a href="#/film/${f.fid}"><div class="pic">${f.file?`<video src="${url(f.file)}" poster="${f.thumb?url(f.thumb):""}" preload="none" muted loop playsinline></video>`:f.thumb?`<img src="${url(f.thumb)}" alt="" loading="lazy">`:icon("scenes")}<span class="badge">${clock(f.seconds)}</span></div>
      <h3>${esc(f.title)}</h3><p class="dust small">${f.status==="running"?`<span class="live">Rendering</span>`:STATUS[f.status]}, ${f.scenes} scene${f.scenes===1?"":"s"}</p></a>
      <button class="icon" data-act="remove" data-id="${f.fid}" data-title="${esc(f.title)}" title="Delete" aria-label="Delete ${esc(f.title)}">${icon("trash")}</button></article>`).join("")+`</div>`:"");
  clearTimeout(pollTimer); if(items.some(f=>f.status==="running")) pollTimer=setTimeout(paintShelf,4000);
}

// ================= film workspace =================
const scene=()=>F.scenes.find(s=>s.id===sel);
const current=s=>s.take===null?null:s.takes[s.take];
const busy=()=>F.status==="running"||uploading;
let uploading=false;                 // a file is on its way: nothing may change until it is in the film
let board=false;                     // show the storyboard although there is a finished film
let panel="look";                    // which settings of the film are open
let old=false;                       // look at the take although a picture for the next one is waiting
const next=s=>s.state==="stale"&&s.image&&s.image!==current(s).image?s.image:null;
async function filmPage(id){
  page="film"; clearTimeout(pollTimer); app.innerHTML=`<p class="page dust">Opening…</p>`;
  try{F=await api("/film/"+id);}catch(e){page="lost"; app.innerHTML=`<div class="page"><p>${esc(e.message)}</p><p style="margin-top:14px"><a class="btn" href="#/">Back to films</a></p></div>`;return;}
  if(location.hash!=="#/film/"+id) return;
  sel=null; board=busy(); panel="look"; side="picture"; member=null; past=[]; rewritten.clear(); pending=false; document.body.classList.add("infilm");
  $("#slot").innerHTML=`<a class="btn quiet icon" href="#/" title="Back to films" aria-label="Back to films">${icon("left")}</a><input type="text" id="title" aria-label="Title" data-g="title" value="${esc(F.title)}" maxlength="120"><span id="state" class="dust small"></span><div id="acts"></div>`;
  app.innerHTML=`<div class="film"><div id="prog" aria-live="polite"></div><section id="view" aria-label="Viewer"><div id="vtabs"></div><div class="screen" id="screen"></div><div id="trim"></div><div id="cap"></div></section><div id="strip" role="group" aria-label="Timeline"></div>
    <aside id="side" aria-label="Settings"><div id="info"></div><fieldset id="fields"></fieldset></aside></div>`;
  paint(); paintFields(); poll();
}
function paint(){ // everything that comes from the server; the form fields are painted apart so that typing is never disturbed
  if(page!=="film") return;
  const n=F.scenes.length, ok=F.scenes.filter(s=>s.state==="ok").length, j=F.job, run=busy();
  document.title=(run?"● ":"")+F.title+" · Slate Studio"; $("#title").disabled=run;
  put($("#state"),run?"":F.status==="partial"?`${ok} of ${n} scenes rendered`:STATUS[F.status]);
  const label={draft:"Render film",partial:ok===n?"Finish film":"Continue",changed:"Update film",done:"Render again"}[F.status];
  const need=F.scenes.some(s=>s.state==="new"&&!s.image&&!s.continues);
  put($("#acts"),uploading?"":run?`<button class="stop" data-act="stop" data-k="stop"${stopping?" disabled":""}>${stopping?"Stopping…":"Stop"}</button>`:
    (need&&F.status!=="done"?`<button data-act="stills" data-k="stills" title="Draw the first picture of every scene. Quick, and you can swap them before rendering.">${icon("picture")}Preview pictures</button>`:"")
    +(F.status==="done"?"":`<button class="primary" data-act="film" data-k="film">${label}${F.estimate?`<span class="small">${about(F.estimate)}</span>`:""}</button>`)
    +(F.file?`<button${F.status==="done"?' class="primary"':""} data-act="exports" data-k="exports" aria-haspopup="dialog">${icon("download")}Export</button>`:""));
  const at=j&&F.scenes.findIndex(s=>s.id===j.scene)+1;
  put($("#prog"),uploading?`<div class="now"><span>Adding your file…</span></div>`:run?`<div class="now"><span class="live">${j.what==="export"?"Exporting":"Rendering"}</span><span>${at?`Scene ${at} of ${n}: `:""}${esc(j.step)}</span><span class="dust small">${j.eta?about(j.eta)+" left":""}</span><span class="grow"></span>${j.what==="film"?stages(j.step):""}</div>`
    :thinking?.fid===F.fid?`<div class="now"><span class="live">Writing</span><span>${esc(thinking.text)}</span><span class="dust small">You can go on meanwhile.</span></div>`
    :F.error?`<div class="fail" role="alert"><b>The render stopped with an error.</b> Finished scenes are kept. ${esc(F.error)}</div>`:"");
  paintView(); paintStrip(); paintInfo();
}
// The way through a whole render. A step's name says where it is; a stage that this film does not have passes its steps to the one after it.
const STAGES=[["Narration","voice",/narration/i,s=>s.narrate],["Pictures","picture",/image|picture before|drawing/i],["Motion","motion",/animating|your video/i],["Check","check",/against the script/i,s=>s.qc_check],
  ["Detail","spark",/fine detail/i,s=>s.detail&&s.upscale!=="None"],["Effects","sound",/joining|effects|translating/i,s=>s.sfx],["Music","music",/music/i,s=>s.music],["Mix","mix",/mixing|upscaling|the text/i]];
function stages(step){
  const have=STAGES.filter(([,,,on])=>!on||on(F.settings)), now=STAGES.findIndex(([,,re])=>re.test(step)), at=now<0?-1:have.findIndex(x=>STAGES.indexOf(x)>=now);
  return `<ol class="stages">${have.map(([name,pic],i)=>`<li${i===at?` class="at" aria-current="step"`:i<at?` class="past"`:""}>${icon(i<at?"check":pic)}${name}</li>`).join("")}</ol>`;
}
const thumb=s=>next(s)||current(s)?.thumb||s.image;
const planned=()=>F.scenes.reduce((a,s)=>a+((s.state!=="new"&&lasts(current(s)))||+s.seconds||0),0);
// what a small picture of a scene says about it
function flag(s){
  const m=current(s)?.qc?.match;
  return busy()&&F.job?.scene===s.id?`<span class="live">Now</span>`:rewritten.has(s.id)?`<span class="flag">Rewritten</span>`:s.state==="stale"?`<span class="flag">Edited</span>`:s.state==="new"?(thumb(s)?`<span class="dust">Preview</span>`:""):m==null?"":`<span class="${m>=70?"":m>=F.settings.qc_threshold?"flag":"bad"}">${m}%</span>`;
}
const says=s=>F.settings.narrate?s.recording||s.narration:"";
const speaker=s=>{const c=F.cast.find(c=>c.id===s.speaker); return c?`<b>${esc(nameless(c))}</b> `:"";};
const quote=s=>speaker(s)+(s.recording?"Your recording: "+esc(s.recording):"“"+esc(s.narration)+"”");
const boardHtml=()=>`<div class="board">${F.scenes.map((s,i)=>{const p=thumb(s), t=current(s), words=says(s);
  return `<button class="card${busy()&&F.job?.scene===s.id?" busy":""}" data-act="pick" data-id="${s.id}" data-k="b${s.id}"><span class="frame">${p?`<img src="${url(p)}" alt="">`:icon("picture")}<span class="no">${i+1}</span><span class="meta"><span>${clock(s.state!=="new"&&t?lasts(t):s.seconds)}</span>${flag(s)}</span></span>
    <span class="words">${esc(s.visual)||"Empty scene. Click to describe it."}${words?`<span class="says">${quote(s)}</span>`:""}</span></button>`;}).join("")}</div>`;
function paintView(){
  const s=scene(), t=s&&current(s), film=F.file&&!board; let media, note="";
  const blank=html=>`<div class="blank">${html}</div>`;
  if(!s) media=film?`<video src="${url(F.file)}" controls playsinline></video>`:boardHtml();
  else if(next(s)&&!old) media=`<img src="${url(s.image)}" alt="Picture for the next take">`;
  else if(t&&s.state!=="new") media=`<video src="${url(t.clip)}" poster="${url(t.thumb)}" controls autoplay muted loop playsinline></video>`;
  else if(s.image) media=`<img src="${url(s.image)}" alt="First picture of this scene">`;
  else media=blank(`<p>${esc(s.visual)||"Describe this scene on the right."}</p>`+(s.continues&&F.scenes[0]!==s?`<p class="small">Starts where the previous scene ends.</p>`:busy()?"":`<p class="small">Drop your own picture or video here to start from it.</p>`));
  if(s&&says(s)) note=`<p class="cap">${quote(s)}</p>`;
  const view=$("#view"), y=$(".board")?.scrollTop; view.style.setProperty("--ar",F.size[0]/F.size[1]); glow(view,s?thumb(s):F.scenes.map(thumb).find(Boolean));
  put($("#vtabs"),!s&&F.file?`<div class="seg" role="group" aria-label="View"><button data-act="board" data-v="" data-k="film" aria-pressed="${film}">Film</button><button data-act="board" data-v="1" data-k="board" aria-pressed="${!film}">Storyboard</button></div>`:"");
  put($("#screen"),media); put($("#cap"),note); paintTrim(s,s&&s.state!=="new"&&!(next(s)&&!old)&&t); if(y) $(".board")?.scrollTo(0,y);
}
const LINK=on=>`<svg width="22" height="14" viewBox="0 0 22 14" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="1" y="2" width="9" height="10" rx="5"/><rect x="12" y="2" width="9" height="10" rx="5"/>${on?`<path d="M7 7h8"/>`:""}</svg>`;
const heard=s=>brings(s)?"Its own sound":s.sound||s.visual;
function paintStrip(){
  const run=busy(), st=F.settings;
  put($("#strip"),`<button class="shot whole" data-act="pick" data-id="" data-k="whole" aria-current="${!sel}">${icon("scenes")}<b>Film</b><span class="dust small">${clock(planned())}</span></button>
  <div class="tracks" style="max-width:${Math.round(Math.max(240,planned()*48))}px"><div class="lane">`+F.scenes.map((s,i)=>{
    const t=current(s), p=t?.thumb||s.image, now=run&&F.job?.scene===s.id, words=says(s), sec=(s.state!=="new"&&lasts(t))||s.seconds;
    const fx=s.enter&&!s.continues, link=i?`<button class="link${s.broken?" broken":""}${fx?" fx":""}" data-act="link" data-id="${s.id}" data-k="l${s.id}" aria-pressed="${s.continues}"${run?" disabled":""}
      title="${s.broken?"Scene "+i+" has changed since: this scene no longer starts where it ends. Make a new take to repair it.":s.continues?"One continuous shot with the previous scene. Click to cut instead.":s.enter?`Starts with: ${s.enter}. Click to continue the previous shot without a cut.`:"A cut. Click to continue the previous shot without a cut."}" aria-label="Scene ${i+1} continues scene ${i}">${fx?icon("cut"):LINK(s.continues)}</button>`:"";
    return `<div class="col" style="flex:${sec} 0 ${Math.max(128,Math.min(280,sec*28))}px">${link}<button class="shot ${s.state}${now?" busy":""}" data-act="pick" data-id="${s.id}" data-k="${s.id}" draggable="${!run}" aria-current="${s.id===sel}" aria-label="Scene ${i+1}: ${esc(s.visual.slice(0,80))}">
      ${p?`<img src="${url(p)}" alt="">`:`<span class="txt">${esc(s.visual)||"Empty scene"}</span>`}<span class="no">${i+1}</span><span class="meta"><span>${clock(sec)}</span>${flag(s)}</span></button>${st.narrate?`<button class="say${words?" on":""}" data-act="words" data-id="${s.id}" data-k="w${s.id}" title="${esc(words)||"Add words to this scene"}" aria-label="Words of scene ${i+1}">${words?speaker(s)+esc(words):""}</button>`:""}${st.sfx?`<button class="say fx" data-act="hears" data-id="${s.id}" data-k="h${s.id}" title="${esc(heard(s))}" aria-label="Sound effects of scene ${i+1}">${esc(heard(s))}</button>`:""}</div>`;
  }).join("")+`</div><button class="score${st.music?"":" off"}" data-act="panel" data-v="music" data-k="score">${icon("music")}${st.music?esc(F.song||st.musicstyle||"Music from the scenes' moods"):"No music"}</button></div>`
  +(run?"":`<button class="add" data-act="add" data-k="add">${icon("plus")}Scene</button>`));
}
const score=q=>q?`<span class="${q.match>=70?"good":q.match>=F.settings.qc_threshold?"mid":"low"}">${q.match}%</span>`:`<span class="dust" title="The picture was not checked">–</span>`;
function paintInfo(){ // the selected scene's takes and actions
  const s=scene(), run=busy()?" disabled":""; if(!s) return put($("#info"),`<div class="shead"><h2>Film</h2></div><div class="rail" role="group" aria-label="Film settings">${PANELS.map(([v,pic,n])=>`<button data-act="panel" data-v="${v}" data-k="p${v}" aria-pressed="${panel===v}">${icon(pic)}${n}</button>`).join("")}</div>`);
  const tool=(act,pic,name,hint,more="")=>`<button class="tool" data-act="${act}" data-k="${act}"${run} title="${hint}"${more}>${icon(pic)}${name}</button>`;
  const i=F.scenes.indexOf(s), t=current(s), chained=i&&s.continues, q=t?.qc, done=s.state!=="new", pic=next(s), seen=pic&&!old;
  let h=`<div class="shead"><h2>Scene ${i+1}</h2>
    <button class="quiet icon" data-act="left" data-k="left" title="Move earlier" aria-label="Move earlier"${i&&!run?"":" disabled"}>${icon("left")}</button><button class="quiet icon" data-act="right" data-k="right" title="Move later" aria-label="Move later"${i<F.scenes.length-1&&!run?"":" disabled"}>${icon("right")}</button>
    <button class="quiet icon" data-act="copy" data-k="copy" title="Duplicate" aria-label="Duplicate"${run}>${icon("copy")}</button><button class="quiet icon" data-act="drop" data-k="drop" title="Delete scene" aria-label="Delete scene"${run||(F.scenes.length<2?" disabled":"")}>${icon("trash")}</button></div>`;
  if(s.takes.length) h+=`<div class="takes" role="group" aria-label="Takes">`+s.takes.map((x,n)=>`<button class="take" data-act="take" data-n="${n}" data-k="t${n}" aria-pressed="${n===s.take&&!seen}"${run} title="${x.size+""===F.size+""?esc(x.changed||"Use this take in the film"):"Rendered in another format"}"><img src="${url(x.thumb)}" alt=""><span>${x.changed?"Changed":x.source?"Yours":`Take ${n+1} ${score(x.qc)}`}</span></button>`).join("")
    +(pic?`<button class="take" data-act="next" data-k="next" aria-pressed="${seen}" title="The picture for the next take"><img src="${url(pic)}" alt=""><span>Next</span></button>`:"")+`</div>`;
  if(s.state==="stale") h+=`<div class="note warn">You changed this scene after take ${s.take+1}. Updating the film renders it again.<br><button data-act="keep" data-k="keep"${run}>Keep this take</button></div>`;
  if(done&&t?.small&&!pic) h+=`<div class="note warn">The lips do not move in this take: the speaker is too small in the picture. For moving lips choose a closer shot, such as Medium or Close-up.</div>`;
  if(s.broken) h+=`<div class="note bad">${ends(t)[0]?`The start of this take is left out, so it does not go on from scene ${i}`:`Scene ${i} has changed`}, so there is a jump where this scene starts.<br><button data-act="rest" data-k="rest"${run}>${F.scenes[i+1]?.continues?"Redo from here to the end of the shot":"Redo this scene"}</button></div>`;
  if(done&&q&&(q.match<70||(q.issues&&!/^none\b/i.test(q.issues)))) h+=`<div class="note ${q.match<F.settings.qc_threshold?"bad":""}"><b>${q.match}% match.</b> ${esc(/^none\b/i.test(q.issues)?q.depicts:q.issues||q.depicts)}</div>`;
  if(s.strangers?.length) h+=`<div class="note">${esc(s.strangers.join(" and "))} may look like somebody else in this picture. A new picture often helps, or a photo with the face large and in even light.</div>`;
  const main=(act,name,on,hint="")=>`<button class="wide${on?" primary":""}" data-act="${act}" data-k="${act}"${run} title="${hint}">${icon(done&&!pic?"redo":"motion")}${name}</button>`;
  h+=`<div class="do">`+(pic?main("animate","Render with this picture",true):done?main("retake",t.source&&!t.changed?"Make an AI version":"New take",s.state==="stale"||(q&&q.match<F.settings.qc_threshold),chained?"New movement from the last frame of the previous scene":s.own?"New movement from your picture":"A new picture and new movement")
    :main("animate",t?.source?"Make an AI version":"Render this scene"))
    +(!pic&&done&&!chained&&!s.own&&!t.source?tool("animate","motion","New motion","Keep the first picture, only the movement changes"):"")
    +tool("image","picture",s.image||done?"New picture":"Draw picture","Only draw a new first picture; quick")+tool("upload","upload","Use my file","Start from your own picture, or use your own video",` data-use="picture"`)
    +(s.own&&!(t?.source&&s.image===t.image)?tool("disown","x","Remove mine","Remove your picture from this scene"):"")
    +(thumb(s)&&!chained&&!t?.source&&can("references")?tool("retouch","pen","Change picture","Say what should be different; the rest stays"):"")
    +(done&&!pic?tool("change","look","Change video","Another look, light or person; the movement stays"):"")
    +tool("rewrite","spark","Ask the writer","Say what should be different in this scene; the writer changes the words")+tool("between","plus","Add scene after","The writer adds a scene that fits between this one and the next")+`</div>`;
  if(chained) h+=`<p class="note small">One shot with scene ${i}: it starts from that scene's last frame. A picture of its own turns it into a cut.</p>`;
  put($("#info"),h+`<div class="seg" role="group" aria-label="Scene settings">${SIDES.map(([v,n])=>`<button data-act="side" data-v="${v}" data-k="s${v}" aria-pressed="${side===v}">${n}</button>`).join("")}</div>`);
}
function pick(id){sel=id||null; old=false; paint(); paintFields(); $("#side").scrollTop=0; document.querySelector(`#strip [data-k="${sel||"whole"}"]`)?.scrollIntoView({block:"nearest",inline:"nearest"});}

// ---- saving: one request at a time; what the server derives is merged back, what you type is not touched ----
let pending=false, saving=null, saveTimer=0;
function dirty(){pending=true; clearTimeout(saveTimer); saveTimer=setTimeout(()=>settle().catch(oops),600);}
async function settle(){while(saving||pending) await (saving||flush());}
function flush(){
  const f=F; pending=false; clearTimeout(saveTimer);
  // files are named only when removed: a tab left open must not remove a newer one
  const sent={title:f.title,style:f.style,synopsis:f.synopsis,settings:f.settings,tune:f.tune,
    cast:f.cast.map(c=>({id:c.id,kind:c.kind,name:c.name,look:c.look,voice:c.voice,speed:c.speed,own:c.unown?false:undefined,sample:c.unsaid?false:undefined})),
    scenes:f.scenes.map(s=>({...words(s),id:s.id,seconds:+s.seconds||5,continues:s.continues,take:s.take,keep:s.keep,own:s.drop?false:undefined,end_own:s.unend?false:undefined,recording:s.recording===false?false:undefined,mute:s.mute,speech:s.speech,trims:trims(s)}))};
  for(const k of ["song","narrator","logo"]) if(f[k]===false) sent[k]=false;
  if(f.again) sent.narrator=f.again;  // undone
  delete f.tune; f.cast.forEach(c=>{delete c.unown; delete c.unsaid;}); f.scenes.forEach(s=>{delete s.keep; delete s.drop; delete s.unend;});
  return saving=api("/film/"+f.fid,sent).then(v=>{
    if(f.again===sent.narrator) delete f.again;
    for(const k of ["file","status","size","change_time","estimate","error","job","song","narrator","narrator_file","logo","subtitles","tunes","references","export"]) f[k]=v[k];
    v.cast.forEach(n=>{const c=f.cast.find(x=>x.id===n.id); if(c) for(const k of ["image","own","sample"]) c[k]=n[k];});
    v.scenes.forEach((n,i)=>{const s=f.scenes.find(x=>x.id===n.id); if(!s) return;
      if(s.take===sent.scenes[i].take) s.take=n.take;
      const cut=trims(s), moved=cut+""!==sent.scenes[i].trims+"";  // trimmed again since then
      for(const k of ["takes","stale","state","broken","lost","image","own","end","end_own","line","talks","still","recording"]) s[k]=n[k];
      if(moved) setTrims(s,cut);});
    drawn++; if(F===f){paint(); samples();}
  },e=>{if(!e.status) pending=true; throw e;}).finally(()=>saving=null);  // no answer: keep it and send it again on reconnect
}
// ---- undo: a removed scene stays on the server with its takes, so sending an older list brings it back ----
let past=[];
const snap=()=>{past.push(JSON.stringify({scenes:F.scenes,settings:F.settings,cast:F.cast,style:F.style,narrator:F.narrator,narrator_file:F.narrator_file})); past=past.slice(-40);};
function undo(){
  if(busy()||!past.length) return; const spoke=F.narrator_file; delete F.again; Object.assign(F,JSON.parse(past.pop()));
  if(spoke!==F.narrator_file){if(F.narrator_file) F.again=F.narrator_file; else F.narrator=false;}
  if(!scene()) sel=null; rewritten.clear(); $("#toast").hidden=true; paint(); paintFields(); dirty();
}
function change(fn){snap(); fn(); paint(); paintFields(); dirty();}

// ---- rendering ----
let stopping=false, goal="";
const DONE={image:"The picture is ready.",stills:"The pictures are ready.",cast:"The pictures of the cast are ready.",end:"The last picture is ready.",retouch:"The picture is changed.",change:"The video is changed. The take from before is still there.",voice:"This is how it sounds.",sound:"This is how it sounds.",score:"The new music is ready. Listen to it under Versions.",export:"Your export is ready."};
async function render(what,id="",text="",who=[]){
  try{await settle(); const v=await api(`/film/${F.fid}/render`,{what,scene:id,text,who}); past=[]; rewritten.clear(); stopping=false; goal=what; old=false; F=v; if(what==="film"||what==="stills"){sel=null; board=true;} paint(); paintFields(); poll();}
  catch(e){oops(e);}
}
function poll(){
  clearTimeout(pollTimer); if(page!=="film"||!busy()) return;
  const id=F.fid;
  pollTimer=setTimeout(async()=>{
    try{const v=await api("/film/"+id); if(page!=="film"||F.fid!==id) return;
      const was=F.job, about=was?.scene; F=v; paint();
      if(!busy()){
        goal||=was?.what||""; stopping||=was?.step==="Stopping";  // started or stopped in another window, or before a reload
        if(goal==="film"&&!v.error&&!stopping){board=false; paint();}
        paintFields(); if(!DONE[goal]) $("#info [aria-pressed=true]")?.scrollIntoView({block:"nearest",inline:"nearest"});  // the new take
        const jump=F.scenes.findIndex(s=>s.broken)+1, done=DONE[goal]?DONE[goal]:goal==="film"||!goal?"Your film is ready.":F.file?"The new take is in the film.":"The new take is ready.";
        if(!v.error) stopping?toast("Stopped. Everything finished so far is kept."):goal==="export"?toast(done,"exports","Open"):jump?toast(`${done} Scene ${jump} no longer starts where scene ${jump-1} ends.`,"repair","Redo it"):toast(done);
        const made={voice:"line",sound:"effect"}[goal], wav=made&&!v.error&&!stopping&&F.scenes.find(s=>s.id===about)?.[made]?.wav; if(wav&&playing!==wav) hear(wav);
        stopping=false; goal="";
      }
    }catch(e){if(e.status===404) return route();}
    poll();
  },1500);
}

// ================= settings dialog =================
const enginesOpen=()=>$("#dialog").open&&$("#dialog").className==="engines";
let disk;  // what /disk said when the dialog was opened
function settings(){const d=$("#dialog"); disk=null; api("/disk").then(x=>{disk=x; if(enginesOpen()) paintEngines();}).catch(()=>{}); d.className="engines"; d.onclose=()=>{d.className="";}; d.innerHTML=""; d._html=null; paintEngines(); d.showModal(); health();}
function paintEngines(){
  const SAY={ready:"Ready",starting:"Starting",stopped:"Stopped",resting:"Rests until it is needed",missing:"Not found",failed:"Does not start"}, up=e=>e&&["ready","starting"].includes(e.state);
  const row=(e,name,what)=>`<li>${light(e)}<div><b>${esc(e?.name||name)}</b> <span class="dust">${what}</span>${e?.error?`<pre class="err small">${esc(e.error)}</pre>`:""}</div><span class="small">${SAY[e?.state]||"Unknown"}</span></li>`;
  put($("#dialog"),`<h2>Engines</h2><p class="dust">The programs that do the work. Slate Studio starts them itself, the voice only while somebody speaks. Stop them when you need the memory for something else; the next render starts what it needs.</p>
    <ul>${row(H?.engine,"ComfyUI","pictures, video, music and effects")}${row(H?.voice,"Speech","narration and dialogue")}${row(H?.writer,"Ollama","storyboards and picture checks")}</ul>
    ${H&&H.writer.state!=="ready"?`<p class="note small">Slate Studio does not start Ollama. Open it from your Start menu, or install it from <a href="https://ollama.com/download" target="_blank" rel="noopener noreferrer">ollama.com</a>.</p>`:""}
    ${disk?`<h3>On your disk</h3><p class="dust">${disk.count?`${disk.count===1?"Your film takes":`Your ${disk.count} films take`} <b>${gb(disk.films)}</b>, everything else you made`:"What you made takes"} <b>${gb(disk.other)}</b>. ${gb(disk.free)} are free. Files that are only needed during a render are removed when it ends.</p>`:""}
    <form method="dialog" class="end"><a class="btn quiet" href="#/setup">Setup and folders</a><button type="button" data-act="update"${H?"":" disabled"}>Update ComfyUI</button>${up(H?.engine)||up(H?.voice)?`<button type="button" data-act="engines" data-v="stop">Stop engines</button>`:`<button type="button" data-act="engines" data-v="start"${H?"":" disabled"}>Start engines</button>`}<button class="primary">Close</button></form>`);
}

// ================= events =================
const together=(...parts)=>parts.reduce((all,p)=>{for(const k in p){if(k in all) throw new Error(`Two buttons are called ${k}`); all[k]=p[k];} return all;},{});
const acts=together(craftActs,panelActs,quickActs,libraryActs,trimActs,writerActs,presetActs,pictureActs,exportActs,stageActs,{
  mode:b=>{DRAFT.mode=b.dataset.v; DRAFT.scenes=DRAFT.mode==="ad"?3:4; paintBrief();}, example:b=>{DRAFT.synopsis=b.textContent.trim(); paintBrief(); $("#synopsis").focus();}, blank:()=>newFilm(true),
  pick:b=>pick(b.dataset.id), film:()=>render("film"), stills:()=>render("stills"),
  rest:()=>render("rest",sel), repair:()=>{const s=F.scenes.find(s=>s.broken); if(s){pick(s.id); render("rest",s.id);}},
  retake:()=>render("take",sel), animate:()=>render("animate",sel), image:()=>render("image",sel), upload:b=>choose(b.dataset.use,b.dataset.id),
  unuse:b=>{const u=b.dataset.use; change(()=>{if(u==="recording") scene().recording=false; else F[{music:"song",logo:"logo"}[u]||"narrator"]=false;}); past.pop();},
  stop:async()=>{stopping=true; paint(); try{await api("/cancel/"+F.fid,{});}catch(e){oops(e);}},
  link:b=>change(()=>{const s=F.scenes.find(s=>s.id===b.dataset.id); s.continues=!s.continues;}),
  take:b=>{const n=+b.dataset.n; old=true; n===scene().take?paint():change(()=>{scene().take=n;});}, next:()=>{old=false; paint();}, keep:()=>change(()=>{scene().keep=true;}), disown:()=>change(()=>{scene().drop=true;}),
  left:()=>move(sel,-1), right:()=>move(sel,1), undo,
  copy:()=>change(()=>{const s=scene(), c=blankScene({...words(s),seconds:s.seconds}); F.scenes.splice(F.scenes.indexOf(s)+1,0,c); sel=c.id;}),
  drop:()=>{const i=F.scenes.indexOf(scene()); change(()=>{F.scenes.splice(i,1); sel=F.scenes[Math.min(i,F.scenes.length-1)].id;}); toast(`Scene ${i+1} is deleted.`,"undo","Undo");},
  add:()=>{change(()=>{const c=blankScene({}); F.scenes.push(c); sel=c.id;}); $("#fields textarea").focus();},
  board:b=>{board=!!b.dataset.v; paint();}, panel:b=>{panel=b.dataset.v; sel?pick(null):(paintInfo(),paintFields());},
  fmt:b=>{const v=b.dataset.v; if(page==="films"){DRAFT.settings.fmt=v; paintBrief();} else{F.settings.fmt=v; dirty(); paintFields();} $(`.shapes [data-k="${v}"]`).focus();},
  words:b=>{side="sound"; pick(b.dataset.id);}, hears:b=>{side="sound"; pick(b.dataset.id); $("#fields [data-f=sound]")?.focus();},
  remove:async b=>{const {id,title}=b.dataset; if(!await ask("Delete for good?",`“${title}” and all its files will be deleted from your disk.`,"Delete")) return;
    try{const r=await api("/item/"+id,undefined,"DELETE"); if(!r.ok) toast("Some files are open in another program and could not be deleted.");}catch(e){oops(e);} page==="films"?paintShelf():paintLibrary();},
  settings,
  shut:()=>$("#dialog").close(),
  engines:async b=>{b.disabled=true; try{H=await api("/engines/"+b.dataset.v,{});}catch(e){oops(e);} health();},
  update:async()=>{if(!await ask("Update ComfyUI?","It stops, is updated and starts again. You cannot render for a few minutes.","Update")) return;
    try{const j=await api("/update",{}); toast("The update has started."); await jobDone(j); toast("ComfyUI is up to date and starts again.");}catch(e){oops(e);} health();},
});
const newId=()=>[...crypto.getRandomValues(new Uint8Array(3))].map(b=>b.toString(16).padStart(2,"0")).join("");
// everything the user says about a scene; its files and takes are the server's
const WORDS={visual:"",motion:"static",narration:"",how:"",music_mood:"",sound:"",shot:"",angle:"",lens:"",light:"",enter:"",blocking:"",ending:"",speaker:"",lips:false,cast:[],stage:[],stage_end:[]};
const words=s=>Object.fromEntries(Object.keys(WORDS).map(k=>[k,structuredClone(s[k])]));
const blankScene=f=>({...words(WORDS),seconds:5,continues:false,...f,id:newId(),takes:[],take:null,stale:false,state:"new",broken:false,image:null,own:false,end:null,end_own:false,line:null,effect:null});
function move(id,by){change(()=>{const i=F.scenes.findIndex(s=>s.id===id); F.scenes.splice(i+by,0,...F.scenes.splice(i,1));});}

document.addEventListener("click",e=>{const b=e.target.closest("[data-act]"); if(b&&!b.disabled) acts[b.dataset.act](b);});
document.addEventListener("submit",e=>{if(e.target.method==="dialog") return; e.preventDefault(); ({brief:()=>newFilm(false),quick:quickGo,find:()=>find(),keys:saveKeys,places:savePlaces,entry:saveEntry})[e.target.id](e.target);});
document.addEventListener("input",e=>{
  if(e.target.dataset.trim) return trimmed(+e.target.dataset.trim,+e.target.value);
  const el=e.target, d=el.dataset, v=el.type==="checkbox"?el.checked:el.type==="number"||el.type==="range"||el.type==="radio"||d.d==="fps"?+el.value:el.value;
  if(d.f||d.c) document.querySelectorAll(`[data-with="${d.f||d.c}"]`).forEach(b=>b.disabled=!String(v).trim());  // buttons that need these words
  if(el.type==="range") el.previousElementSibling.textContent=v+d.unit;
  if(d.d){if(d.d in DRAFT) DRAFT[d.d]=v; else DRAFT.settings[d.d]=v;}
  else if(d.q) Q[d.q]=v;
  else if(d.g){F[d.g]=v; dirty();}
  else if(d.l) typedEntry(d.l,v);
  else if(d.t) stageTyped(d.t,v);
  else if(d.v==="say") voxText=v; else if(d.v==="own") VOX.own=v;
  else if(d.c){const c=F.cast.find(c=>c.id===member); c[d.c]=v; dirty(); if(d.c==="name"){$(".member.open .row b").textContent=nameless(c); paintStrip();}}
  else if(d.f){scene()[d.f]=v; paintStrip(); paintView(); dirty(); if(d.f==="continues"||d.f==="mute"){paintFields(); $(`[data-f=${d.f}]`).focus();}}
  else if(d.s==="remix"||d.s==="lora_weight"){F.settings[d.s]=+v; dirty(); paintFields(); $(`[data-s=${d.s}]`).focus();}
  else if(d.s){if(el.type==="number"&&(!el.value&&!d.auto||!el.checkValidity())) return; F.settings[d.s]=v; dirty(); if(el.type==="checkbox"||d.s==="lora"||d.s==="upscale"){paintFields(); $(`[data-s="${d.s}"]`).focus();}}
});
document.addEventListener("change",e=>{ // a number outside its limits goes to the nearest limit
  const el=e.target; if(el.closest(".dropzone")&&el.files[0]) el.previousElementSibling.textContent=[...el.files].map(f=>f.name).join(", ");
  if(el.type!=="number"||el.checkValidity()&&(el.value||el.dataset.auto)) return;
  el.value=el.value?Math.max(+el.min,Math.min(+el.max,Math.round(+el.value))):el.defaultValue; if(!el.checkValidity()) el.value=el.defaultValue;
  el.dispatchEvent(new Event("input",{bubbles:true}));
});
document.addEventListener("keydown",e=>{
  const typing=e.target.matches?.("input,textarea,select,video,audio");
  if((e.ctrlKey||e.metaKey)&&e.key==="Enter"&&e.target.form) return e.target.form.requestSubmit?.();
  if(page!=="film"||$("#dialog").open||typing&&!(e.target.dataset.trim&&(e.ctrlKey||e.metaKey))) return;
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="z"){e.preventDefault(); undo();}
  const v=$("#screen video"); if(e.key===" "&&v&&(!e.target.closest("button,a,summary")||e.target.matches(".shot[aria-current=true]"))){e.preventDefault(); v.paused?v.play():v.pause();}
  if(e.key==="ArrowLeft"||e.key==="ArrowRight"){const ids=[null,...F.scenes.map(s=>s.id)], n=ids.indexOf(sel)+(e.key==="ArrowLeft"?-1:1); if(n>=0&&n<ids.length) pick(ids[n]);}
});
// the timeline shows where the video is; these events do not bubble, so they are caught on the way down
document.addEventListener("timeupdate",e=>{
  if(!e.target.matches("#screen video")) return; let at=e.target.currentTime, i=0;
  if(sel){i=F.scenes.indexOf(scene()); at=Math.max(0,at-ends(current(scene()))[0]);} else while(i<F.scenes.length-1&&at>=lasts(current(F.scenes[i]))) at-=lasts(current(F.scenes[i++]));
  document.querySelectorAll("#strip .col").forEach((c,n)=>{c.classList.toggle("on",n===i); c.style.setProperty("--at",Math.min(1,at/(lasts(current(F.scenes[i]))||1)));});
},true);
// a video tile plays while the pointer is on it
for(const [name,on] of [["pointerover",true],["pointerout",false]]) document.addEventListener(name,e=>{
  const tile=e.target.closest?.(".tile"), v=tile?.querySelector(".pic video"); if(!v||tile.contains(e.relatedTarget)) return;
  if(on) v.play().catch(()=>{}); else{v.pause(); if(v.poster) v.load(); else v.currentTime=.5;}
});
// ---- the user's own files: from a file dialog, or dropped on the viewer; scenes are dragged to reorder ----
const ACCEPT={image:"image/*",end:"image/*",cast:"image/*",picture:"image/*,video/*",recording:"audio/*,video/*",logo:"image/*",music:"audio/*,video/*",voice:"audio/*,video/*"};
const isSound=f=>/^audio\//.test(f.type)||/\.(mp3|wav|m4a|aac|flac|ogg|opus|wma)$/i.test(f.name);
let use="", whose="";                // what the chosen file is for, and the cast member it belongs to
function choose(u,id=""){use=u; whose=id; const f=$("#file"); f.accept=ACCEPT[u]; f.multiple=u==="picture"&&!sel; f.click();}
async function upload(files,use,id=""){
  if(!files.length||busy()) return;
  if(use==="voice"&&!await ask("Is this your voice?","Slate Studio copies the voice in this recording. Use your own voice, or one whose speaker agreed to it.","Yes, use it")) return;
  const fid=F.fid, to=use==="cast"||use==="voice"?id:sel&&["picture","recording","end"].includes(use)?sel:""; let v=null;
  try{
    await settle(); uploading=true; paint(); paintFields();
    for(const f of files){const fd=new FormData(); fd.set("file",f); fd.set("use",use); if(to) fd.set("scene",to); v=await api(`/film/${fid}/upload`,fd);}
  }catch(e){oops(e);}
  uploading=false; if(page!=="film") return;
  if(v&&F.fid===fid){F=v; past=[]; old=false; drawn++;}
  paint(); paintFields();
}
function dropped(files){ // a sound becomes the scene's narration or the film's music; pictures and videos go to the scene, or make scenes
  if(isSound(files[0])) return upload([files[0]],sel?"recording":"music");
  upload(sel?[files[0]]:files.filter(f=>!isSound(f)),"picture");
}
$("#file").onchange=e=>{const files=[...e.target.files]; e.target.value=""; upload(files,use,whose);};
let dragged=null;
document.addEventListener("dragstart",e=>{dragged=e.target.closest?.(".shot[draggable=true]")?.dataset.id||null; if(dragged) e.dataTransfer.effectAllowed="move";});
document.addEventListener("dragover",e=>{
  const shot=e.target.closest?.("#strip .shot[data-id]:not(.whole)"), screen=e.target.closest?.("#screen");
  if(e.target.matches?.("input[type=file]")) return;  // it takes the file itself
  if(e.dataTransfer.types.includes("Files")) e.preventDefault();  // a file dropped beside the viewer must not replace the page
  document.querySelectorAll(".over,.drop").forEach(x=>x.classList.remove("over","drop"));
  if(dragged&&shot){e.preventDefault(); shot.classList.add("over");} else if(!dragged&&screen) screen.classList.add("drop");
});
document.addEventListener("drop",e=>{
  document.querySelectorAll(".over,.drop").forEach(x=>x.classList.remove("over","drop"));
  if(e.target.matches?.("input[type=file]")) return;
  if(e.dataTransfer.files.length){e.preventDefault(); const files=[...e.dataTransfer.files]; if(e.target.closest?.("#screen")) dropped(files); else if(page==="films"&&!writing) addPics(files.filter(f=>!isSound(f))); return;}
  const shot=e.target.closest?.("#strip .shot[data-id]:not(.whole)"); if(!dragged||!shot||shot.dataset.id===dragged) return; e.preventDefault();
  change(()=>{const at=id=>F.scenes.findIndex(s=>s.id===id), to=at(shot.dataset.id), [s]=F.scenes.splice(at(dragged),1); F.scenes.splice(to,0,s);});  // it takes the place of the scene it is dropped on
});
document.addEventListener("dragend",()=>{dragged=null; document.querySelectorAll(".over").forEach(x=>x.classList.remove("over"));});
window.addEventListener("beforeunload",e=>{if(pending||saving){settle().catch(()=>{}); e.preventDefault();}});

async function route(){
  if(page==="film"&&(pending||saving)) try{await settle();}catch(e){oops(e); if(pending){location.hash="#/film/"+F.fid; return;}}  // stay: leaving would lose the edit
  clearTimeout(pollTimer); document.body.classList.remove("infilm"); $("#slot").innerHTML="";
  if(!O){page=""; app.innerHTML=`<p class="page dust">Starting…</p>`; return;}  // health() calls again when Slate answers
  const h=location.hash, m=h.match(/^#\/film\/([0-9a-f]{12})$/);
  document.querySelectorAll("nav a").forEach(a=>a.dataset.nav===({"#/quick":"quick","#/library":"library","#/models":"models","#/setup":"setup"}[h]||"films")?a.setAttribute("aria-current","page"):a.removeAttribute("aria-current"));
  if(m) await filmPage(m[1]); else if(h==="#/quick") quickPage(); else if(h==="#/library") libraryPage(); else if(h==="#/models") modelsPage(); else if(h==="#/setup") setupPage(); else filmsPage();
  banner();
}
window.addEventListener("hashchange",()=>{$("#dialog").close(); route();});  // Back leaves the page, so its dialog goes too
window.addEventListener("load",()=>{route(); reconnect(); health();});  // models.js is there by then
