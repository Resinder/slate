"use strict";
// Slate Studio UI. Pages: #/ (films), #/film/<id> (workspace), #/quick, #/models (in models.js). The server holds the film; this file shows it,
// saves edits as you type and never keeps anything that a reload would lose.
const $=s=>document.querySelector(s), app=$("#app");
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>"&#"+c.charCodeAt(0)+";");
const url=f=>"/outputs/"+encodeURIComponent(f);
const clock=s=>{s=Math.round(s);return Math.floor(s/60)+":"+String(s%60).padStart(2,"0");};
const about=s=>s<60?"under a minute":s<3600?`about ${Math.round(s/60)} min`:`about ${(s/3600).toFixed(1)} h`;
const cap=s=>s?s[0].toUpperCase()+s.slice(1):"";

let O=null;                          // options: formats, languages, cameras, defaults
let M={image_models:[],loras:[],voices:[]};   // what the engines offer; filled in when they answer
let F=null, sel=null;                // the open film, and the selected scene id (null = the whole film)
let page="", pollTimer=0;

// ================= server =================
async function api(path,body,method){
  let r; const json=body!==undefined&&!(body instanceof FormData);
  try{r=await fetch(path,{method:method||(body===undefined?"GET":"POST"),body:json?JSON.stringify(body):body,headers:json?{"Content-Type":"application/json"}:{}});}
  catch{health();throw new Error("Slate is not running. Start Slate Studio from your desktop, then try again.");}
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
  const t=$("#toast"); t.innerHTML=`<span>${esc(msg)}</span>`+(act?`<button data-act="${act}">${label}</button>`:""); t.hidden=false;
  clearTimeout(toastTimer); toastTimer=setTimeout(()=>t.hidden=true,act?9000:6000);
}
const oops=e=>toast(e.message);
function ask(title,text,yes){
  return new Promise(ok=>{const d=$("#dialog"); d.className="";
    d.innerHTML=`<h2>${esc(title)}</h2><p>${esc(text)}</p><form method="dialog" class="end"><button value="">Cancel</button><button class="stop" value="yes">${esc(yes)}</button></form>`;
    d.returnValue=""; d.onclose=()=>ok(d.returnValue==="yes"); d.showModal();});
}

// ================= engines =================
let H=null, wasDown=false, healthTimer=0;
async function health(){
  clearTimeout(healthTimer);
  let h=null; try{h=await (await fetch("/health",{signal:AbortSignal.timeout(12000)})).json();}catch{}
  H=h;
  const lamp=(on,name)=>`<span><i class="lamp ${on?"on":"off"}"></i>${name}</span>`;
  put($("#lights"),lamp(h?.engine,"Picture")+lamp(h?.voice,"Voice")+lamp(h?.writer,"Writer"));
  const msg=!h?"<b>Slate has stopped.</b> Start Slate Studio from your desktop. This page reconnects by itself and then saves what you typed."
    :!h.engine?"<b>The picture engine is not ready.</b> It takes a minute or two to start. You can write and edit in the meantime."
    :!h.voice?"<b>The voice engine is not ready.</b> Films with narration have to wait for it."
    :!h.writer?"<b>The writer (Ollama) is not running.</b> You can still start with a blank storyboard; pictures will not be checked.":"";
  put($("#banner"),msg); $("#banner").hidden=!msg;
  if(h&&(wasDown||!O)) reconnect();
  wasDown=!h||!h.engine||!h.voice;
  healthTimer=setTimeout(health,msg?5000:20000);
}
async function reconnect(){
  try{
    if(!O){O=await api("/options"); route();}
    else if(page==="film"&&pending) flush().catch(oops);
    M=await api("/models");  // slow while the engines start, so nothing waits for it
  }catch{return;}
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
const voices=cur=>opt("",page==="film"&&F?.narrator?"My voice sample":"Default voice",cur)+M.voices.map(v=>opt(v.id,v.name,cur)).join("")+(cur&&!M.voices.some(v=>v.id===cur)?opt(cur,"Saved voice",cur):"");
const formats=cur=>opts([...O.formats.map(f=>f.name),"Custom"],cur);
// The formats, drawn in their real proportions. "YouTube HD 16:9 (1280×720) — heavy" reads as "16:9 HD".
const shapes=(cur,custom)=>`<div class="shapes" role="group" aria-label="Format">${O.formats.map(f=>{const k=20/Math.max(f.w,f.h), [,ratio]=f.name.match(/(\d+:\d+)/)||[,f.name];
  return `<button type="button" data-act="fmt" data-v="${esc(f.name)}" data-k="${esc(f.name)}" aria-pressed="${f.name===cur}" title="${esc(f.name)}"><i style="width:${f.w*k}px;height:${f.h*k}px"></i>${ratio}${/ HD /.test(f.name)?" HD":""}</button>`;}).join("")}${custom?`<button type="button" data-act="fmt" data-v="Custom" data-k="Custom" aria-pressed="${cur==="Custom"}">Custom</button>`:""}</div>`;
let uid=0;
const field=(label,ctl)=>{const id="f"+(++uid);return `<div class="field"><label for="${id}">${label}</label>${ctl.replace(/^<(\w+)/,`<$1 id="${id}"`)}</div>`;};
const check=(attrs,on,label,hint="")=>`<label class="check"><input type="checkbox" ${attrs}${on?" checked":""}><span>${label}${hint?`<small>${hint}</small>`:""}</span></label>`;

// ================= films page =================
const DRAFT={mode:"film",synopsis:"",cta:"",scenes:4,settings:{}};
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
  box.innerHTML=`<div class="seg" role="group" aria-label="Kind"><button type="button" data-act="mode" data-v="film" aria-pressed="${!ad}">Film</button><button type="button" data-act="mode" data-v="ad" aria-pressed="${ad}">Ad</button></div>
    <h1>${ad?"What are you advertising?":"What is your film about?"}</h1>
    <div class="composer"><textarea id="synopsis" aria-label="${ad?"Product or brief":"Synopsis"}" data-d="synopsis" placeholder="${ad?"The product, who it is for, and the feeling it should leave.":"A few sentences are enough. Slate writes the scenes, and you change what you like before anything is rendered."}">${esc(DRAFT.synopsis)}</textarea>
      ${ad?`<input type="text" aria-label="Call to action" data-d="cta" placeholder="Call to action, for example: Order yours today" value="${esc(DRAFT.cta)}">`:""}
      ${shapes(s.fmt)}
      <div class="bar">${pill("Scenes","scenes",`<input type="number" min="1" max="${O.max_scenes}" value="${DRAFT.scenes}" data-d="scenes">`)}${pill("Language","globe",`<select data-d="lang">${langs(s.lang)}</select>`)}${pill("Voice","voice",`<select data-d="voice">${voices(s.voice)}</select>`)}
        <span class="gap"></span><button type="button" class="quiet" data-act="blank"${off}>Start blank</button><button class="primary"${off}>${icon("spark")}${writing?"Writing the storyboard…":"Write storyboard"}</button></div></div>
    ${writing?`<p class="examples dust small">The writer loads first, so this can take a minute.</p>`:DRAFT.synopsis?"":`<div class="examples">${EXAMPLES[DRAFT.mode].map(e=>`<button type="button" data-act="example">${icon("spark")}<span>${esc(e)}</span></button>`).join("")}</div>`}`;
}
async function newFilm(blank){
  if(writing) return; if(!blank&&!DRAFT.synopsis.trim()){$("#synopsis").focus();return toast("Describe your film first.");}
  writing=true; paintBrief();
  try{const v=await api("/film",{...DRAFT,scenes:+DRAFT.scenes||4,blank}); DRAFT.synopsis=DRAFT.cta=""; writing=false;
    if(page==="films") location.hash="#/film/"+v.fid; else toast(`The storyboard for “${v.title}” is ready.`);}
  catch(e){writing=false; oops(e); if(page==="films") paintBrief();}
}
const STATUS={draft:"Storyboard",partial:"Partly rendered",changed:"Changed since the last render",done:"Finished"};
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
  sel=null; board=busy(); panel="look"; past=[]; pending=false; document.body.classList.add("infilm");
  $("#slot").innerHTML=`<a class="btn quiet icon" href="#/" title="Back to films" aria-label="Back to films">${icon("left")}</a><input type="text" id="title" aria-label="Title" data-g="title" value="${esc(F.title)}" maxlength="120"><span id="state" class="dust small"></span><div id="acts"></div>`;
  app.innerHTML=`<div class="film"><div id="prog" aria-live="polite"></div><section id="view" aria-label="Viewer"><div id="vtabs"></div><div class="screen" id="screen"></div><div id="cap"></div></section><div id="strip" role="group" aria-label="Timeline"></div>
    <aside id="side" aria-label="Settings"><div id="info"></div><fieldset id="fields"></fieldset></aside></div>`;
  paint(); paintFields(); poll();
}
function paint(){ // everything that comes from the server; the form fields are painted apart so that typing is never disturbed
  if(page!=="film") return;
  const n=F.scenes.length, ok=F.scenes.filter(s=>s.state==="ok").length, j=F.job, run=busy();
  document.title=(run?"● ":"")+F.title+" · Slate"; $("#title").disabled=run;
  put($("#state"),run?"":F.status==="partial"?`${ok} of ${n} scenes rendered`:STATUS[F.status]);
  const label={draft:"Render film",partial:ok===n?"Finish film":"Continue",changed:"Update film",done:"Render again"}[F.status];
  const need=F.scenes.some(s=>s.state==="new"&&!s.image&&!s.continues);
  put($("#acts"),uploading?"":run?`<button class="stop" data-act="stop" data-k="stop"${stopping?" disabled":""}>${stopping?"Stopping…":"Stop"}</button>`:
    (need&&F.status!=="done"?`<button data-act="stills" data-k="stills" title="Draw the first picture of every scene. Quick, and you can swap them before rendering.">${icon("picture")}Preview pictures</button>`:"")
    +(F.status==="done"?"":`<button class="primary" data-act="film" data-k="film">${label}${F.estimate?`<span class="small">${about(F.estimate)}</span>`:""}</button>`)
    +(F.file?`<a class="btn ${F.status==="done"?"primary":""}" href="${url(F.file)}" download="${esc(F.title)}.mp4">${icon("download")}Download</a>`:""));
  const at=j&&F.scenes.findIndex(s=>s.id===j.scene)+1;
  put($("#prog"),uploading?`<div class="now"><span>Adding your file…</span></div>`:run?`<div class="now"><span class="live">Rendering</span><span>${at?`Scene ${at} of ${n}: `:""}${esc(j.step)}</span><span class="dust small">${j.eta?about(j.eta)+" left":""}</span><span class="grow"></span>${j.what==="film"?stages(j.step):""}</div>`
    :F.error?`<div class="fail" role="alert"><b>The render stopped with an error.</b> Finished scenes are kept. ${esc(F.error)}</div>`:"");
  paintView(); paintStrip(); paintInfo();
}
// The way through a whole render. A step's name says where it is; a stage that this film does not have passes its steps to the one after it.
const STAGES=[["Narration","voice",/narration/i,s=>s.narrate],["Pictures","picture",/image|picture before/i],["Motion","motion",/animating|your video/i],["Check","check",/against the script/i,s=>s.qc_check],
  ["Effects","sound",/joining|effects/i,s=>s.sfx],["Music","music",/music/i,s=>s.music],["Mix","mix",/mixing|upscaling/i]];
function stages(step){
  const have=STAGES.filter(([,,,on])=>!on||on(F.settings)), now=STAGES.findIndex(([,,re])=>re.test(step)), at=now<0?-1:have.findIndex(x=>STAGES.indexOf(x)>=now);
  return `<ol class="stages">${have.map(([name,pic],i)=>`<li${i===at?` class="at" aria-current="step"`:i<at?` class="past"`:""}>${icon(i<at?"check":pic)}${name}</li>`).join("")}</ol>`;
}
const thumb=s=>next(s)||current(s)?.thumb||s.image;
const planned=()=>F.scenes.reduce((a,s)=>a+((s.state!=="new"&&current(s)?.sec)||+s.seconds||0),0);
// what a small picture of a scene says about it
function flag(s){
  const m=current(s)?.qc?.match;
  return busy()&&F.job?.scene===s.id?`<span class="live">Now</span>`:s.state==="stale"?`<span class="flag">Edited</span>`:s.state==="new"?(thumb(s)?`<span class="dust">Preview</span>`:""):m==null?"":`<span class="${m>=70?"":m>=F.settings.qc_threshold?"flag":"bad"}">${m}%</span>`;
}
const says=s=>F.settings.narrate?s.recording||s.narration:"";
const boardHtml=()=>`<div class="board">${F.scenes.map((s,i)=>{const p=thumb(s), t=current(s), words=says(s);
  return `<button class="card${busy()&&F.job?.scene===s.id?" busy":""}" data-act="pick" data-id="${s.id}" data-k="b${s.id}"><span class="frame">${p?`<img src="${url(p)}" alt="">`:icon("picture")}<span class="no">${i+1}</span><span class="meta"><span>${clock(s.state!=="new"&&t?t.sec:s.seconds)}</span>${flag(s)}</span></span>
    <span class="words">${esc(s.visual)||"Empty scene. Click to describe it."}${words?`<span class="says">${s.recording?"Your recording: "+esc(words):"“"+esc(words)+"”"}</span>`:""}</span></button>`;}).join("")}</div>`;
function paintView(){
  const s=scene(), t=s&&current(s), film=F.file&&!board; let media, note="";
  const blank=html=>`<div class="blank">${html}</div>`;
  if(!s) media=film?`<video src="${url(F.file)}" controls playsinline></video>`:boardHtml();
  else if(next(s)&&!old) media=`<img src="${url(s.image)}" alt="Picture for the next take">`;
  else if(t&&s.state!=="new") media=`<video src="${url(t.clip)}" poster="${url(t.thumb)}" controls autoplay muted loop playsinline></video>`;
  else if(s.image) media=`<img src="${url(s.image)}" alt="First picture of this scene">`;
  else media=blank(`<p>${esc(s.visual)||"Describe this scene on the right."}</p>`+(s.continues&&F.scenes[0]!==s?`<p class="small">Starts where the previous scene ends.</p>`:busy()?"":`<p class="small">Drop your own picture or video here to start from it.</p>`));
  if(s&&says(s)) note=`<p class="cap">${s.recording?"Your recording: "+esc(s.recording):"“"+esc(s.narration)+"”"}</p>`;
  const view=$("#view"), y=$(".board")?.scrollTop; view.style.setProperty("--ar",F.size[0]/F.size[1]); glow(view,s?thumb(s):F.scenes.map(thumb).find(Boolean));
  put($("#vtabs"),!s&&F.file?`<div class="seg" role="group" aria-label="View"><button data-act="board" data-v="" data-k="film" aria-pressed="${film}">Film</button><button data-act="board" data-v="1" data-k="board" aria-pressed="${!film}">Storyboard</button></div>`:"");
  put($("#screen"),media); put($("#cap"),note); if(y) $(".board")?.scrollTo(0,y);
}
const LINK=on=>`<svg width="22" height="14" viewBox="0 0 22 14" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="1" y="2" width="9" height="10" rx="5"/><rect x="12" y="2" width="9" height="10" rx="5"/>${on?`<path d="M7 7h8"/>`:""}</svg>`;
function paintStrip(){
  const run=busy(), st=F.settings;
  put($("#strip"),`<button class="shot whole" data-act="pick" data-id="" data-k="whole" aria-current="${!sel}">${icon("scenes")}<b>Film</b><span class="dust small">${clock(planned())}</span></button>
  <div class="tracks" style="max-width:${Math.round(Math.max(240,planned()*48))}px"><div class="lane">`+F.scenes.map((s,i)=>{
    const t=current(s), p=t?.thumb||s.image, now=run&&F.job?.scene===s.id, words=says(s), sec=(s.state!=="new"&&t?.sec)||s.seconds;
    const link=i?`<button class="link${s.broken?" broken":""}" data-act="link" data-id="${s.id}" data-k="l${s.id}" aria-pressed="${s.continues}"${run?" disabled":""}
      title="${s.broken?"Scene "+i+" has changed since: this scene no longer starts where it ends. Make a new take to repair it.":s.continues?"One continuous shot with the previous scene. Click to cut instead.":"A cut. Click to continue the previous shot without a cut."}" aria-label="Scene ${i+1} continues scene ${i}">${LINK(s.continues)}</button>`:"";
    return `<div class="col" style="flex:${sec} 0 ${Math.max(128,Math.min(280,sec*28))}px">${link}<button class="shot ${s.state}${now?" busy":""}" data-act="pick" data-id="${s.id}" data-k="${s.id}" draggable="${!run}" aria-current="${s.id===sel}" aria-label="Scene ${i+1}: ${esc(s.visual.slice(0,80))}">
      ${p?`<img src="${url(p)}" alt="">`:`<span class="txt">${esc(s.visual)||"Empty scene"}</span>`}<span class="no">${i+1}</span><span class="meta"><span>${clock(s.state!=="new"&&t?t.sec:s.seconds)}</span>${flag(s)}</span></button>${st.narrate?`<span class="say${words?" on":""}" title="${esc(words)}">${esc(words)}</span>`:""}</div>`;
  }).join("")+`</div><button class="score${st.music?"":" off"}" data-act="panel" data-v="sound" data-k="score">${icon("music")}${st.music?esc(F.song||st.musicstyle||"Music from the scenes' moods"):"No music"}</button></div>`
  +(run?"":`<button class="add" data-act="add" data-k="add">${icon("plus")}Scene</button>`));
}
const score=q=>q?`<span class="${q.match>=70?"good":q.match>=F.settings.qc_threshold?"mid":"low"}">${q.match}%</span>`:`<span class="dust" title="The picture was not checked">–</span>`;
function paintInfo(){ // the selected scene's takes and actions
  const s=scene(), run=busy()?" disabled":""; if(!s) return put($("#info"),`<div class="shead"><h2>Film</h2></div><div class="seg" role="group" aria-label="Film settings">${[["look","Look"],["sound","Sound"],["checks","Checks"],["story","Story"]].map(([v,n])=>`<button data-act="panel" data-v="${v}" data-k="p${v}" aria-pressed="${panel===v}">${n}</button>`).join("")}</div>`);
  const tool=(act,pic,name,hint,more="")=>`<button class="tool" data-act="${act}" data-k="${act}"${run} title="${hint}"${more}>${icon(pic)}${name}</button>`;
  const i=F.scenes.indexOf(s), t=current(s), chained=i&&s.continues, q=t?.qc, done=s.state!=="new", pic=next(s), seen=pic&&!old;
  let h=`<div class="shead"><h2>Scene ${i+1}</h2>
    <button class="quiet icon" data-act="left" data-k="left" title="Move earlier" aria-label="Move earlier"${i&&!run?"":" disabled"}>${icon("left")}</button><button class="quiet icon" data-act="right" data-k="right" title="Move later" aria-label="Move later"${i<F.scenes.length-1&&!run?"":" disabled"}>${icon("right")}</button>
    <button class="quiet icon" data-act="copy" data-k="copy" title="Duplicate" aria-label="Duplicate"${run}>${icon("copy")}</button><button class="quiet icon" data-act="drop" data-k="drop" title="Delete scene" aria-label="Delete scene"${run||(F.scenes.length<2?" disabled":"")}>${icon("trash")}</button></div>`;
  if(s.takes.length) h+=`<div class="takes" role="group" aria-label="Takes">`+s.takes.map((x,n)=>`<button class="take" data-act="take" data-n="${n}" data-k="t${n}" aria-pressed="${n===s.take&&!seen}"${run} title="${x.size+""===F.size+""?"Use this take in the film":"Rendered in another format"}"><img src="${url(x.thumb)}" alt=""><span>${x.source?"Yours":`Take ${n+1} ${score(x.qc)}`}</span></button>`).join("")
    +(pic?`<button class="take" data-act="next" data-k="next" aria-pressed="${seen}" title="The picture for the next take"><img src="${url(pic)}" alt=""><span>Next</span></button>`:"")+`</div>`;
  if(s.state==="stale") h+=`<div class="note warn">You changed this scene after take ${s.take+1}. Updating the film renders it again.<br><button data-act="keep" data-k="keep"${run}>Keep this take</button></div>`;
  if(s.broken) h+=`<div class="note bad">Scene ${i} has changed, so there is a jump where this scene starts.<br><button data-act="rest" data-k="rest"${run}>${F.scenes[i+1]?.continues?"Redo from here to the end of the shot":"Redo this scene"}</button></div>`;
  if(done&&q&&(q.match<70||(q.issues&&!/^none\b/i.test(q.issues)))) h+=`<div class="note ${q.match<F.settings.qc_threshold?"bad":""}"><b>${q.match}% match.</b> ${esc(/^none\b/i.test(q.issues)?q.depicts:q.issues||q.depicts)}</div>`;
  const main=(act,name,on,hint="")=>`<button class="wide${on?" primary":""}" data-act="${act}" data-k="${act}"${run} title="${hint}">${icon(done&&!pic?"redo":"motion")}${name}</button>`;
  h+=`<div class="do">`+(pic?main("animate","Render with this picture",true):done?main("retake",t.source?"Make an AI version":"New take",s.state==="stale"||(q&&q.match<F.settings.qc_threshold),chained?"New movement from the last frame of the previous scene":s.own?"New movement from your picture":"A new picture and new movement")
    :main("animate",t?.source?"Make an AI version":"Render this scene"))
    +(!pic&&done&&!chained&&!s.own&&!t.source?tool("animate","motion","New motion","Keep the first picture, only the movement changes"):"")
    +tool("image","picture",s.image||done?"New picture":"Draw picture","Only draw a new first picture; quick")+tool("upload","upload","Use my file","Start from your own picture, or use your own video",` data-use="picture"`)
    +(s.own&&!(t?.source&&s.image===t.image)?tool("disown","x","Remove mine","Remove your picture from this scene"):"")+`</div>`;
  if(t?.source) h+=t.sound?check(`data-f="mute" data-k="mute"${run}`,s.mute,"Mute the video's own sound"):"";
  if(chained) h+=`<p class="note small">One shot with scene ${i}: it starts from that scene's last frame. A picture of its own turns it into a cut.</p>`;
  put($("#info"),h);
}
const REMIX=[[0,"Not at all"],[.3,"A little"],[.5,"Clearly"],[.7,"A lot"]];
const STRENGTH=[[.4,"Light"],[.6,"Soft"],[.8,"Normal"],[1,"Strong"],[1.2,"Very strong"]];
// one of the user's sounds: its name and Remove, or the button that adds it
const mine=(use,name,label)=>name?`<div class="mine">${icon(use==="music"?"music":"voice")}<span title="${esc(name)}">${esc(name)}</span><button type="button" class="quiet" data-act="unuse" data-use="${use}">Remove</button></div>`:`<button type="button" class="mine" data-act="upload" data-use="${use}">${icon("upload")}${label}</button>`;
function paintFields(){
  if(page!=="film") return;
  const s=scene(), st=F.settings, el=$("#fields"); el.disabled=busy();
  if(s) el.innerHTML=field("What we see",`<textarea data-f="visual" placeholder="Subject, place, light, framing. English works best.">${esc(s.visual)}</textarea>`)
    +field("Narration",`<textarea data-f="narration" placeholder="What the narrator says. Leave empty for none."${st.narrate&&!s.recording?"":" disabled"}>${esc(s.narration)}</textarea>`)
    +(st.narrate?mine("recording",s.recording,"Use my own recording"):"")
    +`<div class="pair">${field("Camera",`<select data-f="motion">${O.cameras.map(c=>opt(c,cap(c),s.motion)).join("")}</select>`)}${field("Seconds",`<input type="number" data-f="seconds" min="2" max="30" value="${s.seconds}">`)}</div>`
    +(F.scenes[0]===s?"":check(`data-f="continues"`,s.continues,"Continue the previous shot","No cut: this scene starts from the last frame of the one before."))
    +field("Music mood",`<input type="text" data-f="music_mood" value="${esc(s.music_mood)}" placeholder="for example: hopeful piano">`);
  else el.innerHTML={look:()=>field("Look, used in every scene",`<textarea data-g="style" placeholder="Medium, light, colours. Describe people in the scenes that show them. English works best.">${esc(F.style)}</textarea>`)
    +`<span class="lab">Format</span>${shapes(st.fmt,true)}<div class="field"></div>`
    +(st.fmt==="Custom"?`<div class="pair">${field("Width",`<input type="number" data-s="cw" min="256" max="1920" step="16" value="${st.cw}">`)}${field("Height",`<input type="number" data-s="ch" min="256" max="1920" step="16" value="${st.ch}">`)}</div>`:"")
    +(F.scenes.some(s=>s.takes.length)?`<p class="note small">Another format or look means rendering the scenes again. Your takes are kept if you switch back.</p>`:"")
    +`<div class="pair">${field("Picture model",`<select data-s="imgmodel">${models(st.imgmodel)}</select>`)}${field("Enlarge to",`<select data-s="upscale">${O.upscales.map(u=>opt(u,u==="None"?"Original size":u,st.upscale)).join("")}</select>`)}</div>
    <div class="pair">${field("Style add-on (LoRA)",`<select data-s="lora">${loras(st.lora||"")}</select>`)}${st.lora?field("Its strength",`<select data-s="lora_weight">${STRENGTH.map(([v,n])=>opt(v,n,st.lora_weight??.8)).join("")}</select>`):`<p class="dust small hint">Gives every picture a style. <a href="#/models">Find add-ons</a></p>`}</div>`
    +(st.lora&&F.scenes.some(s=>s.image)?`<p class="note small">Used for pictures drawn from now on.</p>`:"")+`<h3>Your own material</h3><button type="button" class="mine" data-act="upload" data-use="picture">${icon("upload")}Add pictures or videos as scenes</button>`,
  sound:()=>check(`data-s="narrate"`,st.narrate,"Narration","A scene gets longer when its narration needs it.")
    +(st.narrate?`<div class="pair">${field("Language",`<select data-s="lang">${langs(st.lang)}</select>`)}${field("Voice",`<select data-s="voice">${voices(st.voice)}</select>`)}</div>`+mine("voice",F.narrator,"Narrate with my voice"):"")
    +check(`data-s="music"`,st.music,"Music")+(st.music?mine("music",F.song,"Use my own music")+(F.song?field("AI may change it",`<select data-s="remix">${REMIX.map(([v,n])=>`<option value="${v}"${v===(st.remix||0)?" selected":""}>${n}</option>`).join("")}</select>`):"")
      +(!F.song||st.remix?field("Music style",`<input type="text" data-s="musicstyle" value="${esc(st.musicstyle)}" placeholder="From the scenes' moods">`):""):"")
    +check(`data-s="sfx"`,st.sfx,"Sound effects","Made to match each scene's picture."),
  checks:()=>check(`data-s="qc_check"`,st.qc_check,"Check every scene","Compares the picture with your description and scores it.")
    +(st.qc_check?check(`data-s="autofix"`,st.autofix,"Redo weak scenes by itself","A weak picture is redrawn before it is animated, a weak take is rendered again. The best one is kept."):"")
    +(st.qc_check&&st.autofix?`<div class="pair">${field("Redo below (0-100)",`<input type="number" data-s="qc_threshold" min="0" max="100" value="${st.qc_threshold}">`)}${field("Tries per scene",`<input type="number" data-s="qc_retries" min="1" max="3" value="${st.qc_retries}">`)}</div>`:""),
  story:()=>field(F.mode==="ad"?"Brief":"Synopsis",`<textarea data-g="synopsis">${esc(F.synopsis)}</textarea>`)}[panel]();
}
function pick(id){sel=id||null; old=false; paint(); paintFields(); $("#side").scrollTop=0; document.querySelector(`#strip [data-k="${sel||"whole"}"]`)?.scrollIntoView({block:"nearest",inline:"nearest"});}

// ---- saving: one request at a time; what the server derives is merged back, what you type is not touched ----
let pending=false, saving=null, saveTimer=0;
function dirty(){pending=true; clearTimeout(saveTimer); saveTimer=setTimeout(()=>settle().catch(oops),600);}
async function settle(){while(saving||pending) await (saving||flush());}
function flush(){
  const f=F; pending=false; clearTimeout(saveTimer);
  const sent={title:f.title,style:f.style,synopsis:f.synopsis,settings:f.settings,scenes:f.scenes.map(s=>({id:s.id,visual:s.visual,motion:s.motion,seconds:+s.seconds||5,
    narration:s.narration,music_mood:s.music_mood,continues:s.continues,take:s.take,keep:s.keep,own:s.drop?false:undefined,recording:s.recording===false?false:undefined,mute:s.mute}))};
  for(const k of ["song","narrator"]) if(f[k]===false) sent[k]=false;  // said only when removed: a tab left open must not remove a newer one
  f.scenes.forEach(s=>{delete s.keep; delete s.drop;});
  return saving=api("/film/"+f.fid,sent).then(v=>{
    for(const k of ["file","status","size","estimate","error","job","song","narrator"]) f[k]=v[k];
    v.scenes.forEach((n,i)=>{const s=f.scenes.find(x=>x.id===n.id); if(!s) return;
      if(s.take===sent.scenes[i].take) s.take=n.take;
      for(const k of ["takes","stale","state","broken","image","own","recording"]) s[k]=n[k];});
    if(F===f) paint();
  },e=>{if(!e.status) pending=true; throw e;}).finally(()=>saving=null);  // no answer: keep it and send it again on reconnect
}
// ---- undo: a removed scene stays on the server with its takes, so sending an older list brings it back ----
let past=[];
const snap=()=>{past.push(JSON.stringify({scenes:F.scenes,settings:F.settings})); past=past.slice(-40);};
function undo(){
  if(busy()||!past.length) return; Object.assign(F,JSON.parse(past.pop()));
  if(!scene()) sel=null; $("#toast").hidden=true; paint(); paintFields(); dirty();
}
function change(fn){snap(); fn(); paint(); paintFields(); dirty();}

// ---- rendering ----
let stopping=false, goal="";
async function render(what,id=""){
  try{await settle(); const v=await api(`/film/${F.fid}/render`,{what,scene:id}); past=[]; stopping=false; goal=what; old=false; F=v; if(what==="film"||what==="stills"){sel=null; board=true;} paint(); paintFields(); poll();}
  catch(e){oops(e);}
}
function poll(){
  clearTimeout(pollTimer); if(page!=="film"||!busy()) return;
  const id=F.fid;
  pollTimer=setTimeout(async()=>{
    try{const v=await api("/film/"+id); if(page!=="film"||F.fid!==id) return;
      const was=F.job; F=v; paint();
      if(!busy()){
        goal||=was?.what||""; stopping||=was?.step==="Stopping";  // started or stopped in another window, or before a reload
        if(goal==="film"&&!v.error&&!stopping){board=false; paint();}
        paintFields(); $("#info [aria-pressed=true]")?.scrollIntoView({block:"nearest",inline:"nearest"});
        const jump=F.scenes.findIndex(s=>s.broken)+1, done=goal==="image"||goal==="stills"?"The pictures are ready.":goal==="film"||!goal?"Your film is ready.":F.file?"The new take is in the film.":"The new take is ready.";
        if(!v.error) stopping?toast("Stopped. Everything finished so far is kept."):jump?toast(`${done} Scene ${jump} no longer starts where scene ${jump-1} ends.`,"repair","Redo it"):toast(done);
        stopping=false; goal="";
      }
    }catch(e){if(e.status===404) return route();}
    poll();
  },1500);
}

// ================= quick create =================
const Q={kind:"video",topic:""}; let qJob=null, qTimer=0;
function quickPage(){
  page="quick"; document.title="Quick create · Slate";
  app.innerHTML=`<div class="page quick"><form id="quick"></form><div><div id="qjob"></div><div id="library"></div></div></div>`;
  paintQuick(); paintLibrary(); const id=localStorage.getItem("slate.quick"); if(id&&!qJob) follow(id); else paintJob();
}
function paintQuick(){
  const k=Q.kind, d=O.defaults, seg=v=>`<button type="button" data-act="kind" data-v="${v}" aria-pressed="${k===v}">${cap(v)}</button>`;
  $("#quick").innerHTML=`<h1>Quick create</h1><div class="seg" role="group" aria-label="Kind">${["video","image","music"].map(seg).join("")}</div>`
    +field(k==="music"?"What should it sound like?":"What do you want to see?",`<textarea name="topic" required data-q="topic" placeholder="${k==="music"?"Slow lo-fi beat, rain on a window, 80 BPM":"A red fox crossing a frozen lake at dawn, low sun"}">${esc(Q.topic)}</textarea>`)
    +`<div class="field"><span class="lab">Start from your own (optional)</span><div class="dropzone">${icon("upload")}<span>${{music:"A song",image:"A picture",video:"A picture or video"}[k]}: drop it here or click</span><input type="file" name="file" aria-label="Your own file" accept="${ACCEPT[k==="music"?"music":k==="image"?"image":"picture"]}"></div></div>`
    +(k==="video"?`<p class="note small">A picture is animated. A video stays as it is and gets the voiceover, music and effects you choose under Sound.</p>`
      :field("How much AI may change it",`<select name="change">${REMIX.slice(1).map(([v,n])=>opt(v,n,.5)).join("")}</select>`))
    +(k==="music"?field("Seconds",`<input type="number" name="musicseconds" min="5" max="240" value="30">`)
    :k==="image"?`<div class="pair">${field("Size",`<select name="size">${opt("1024x1024","Square 1024²","")}${opt("1280x720","Wide 1280×720","")}${opt("720x1280","Tall 720×1280","")}</select>`)}${field("Model",`<select name="imgmodel">${models("auto")}</select>`)}</div>`+field("Style add-on (LoRA)",`<select name="lora">${loras("")}</select>`)
    :`<div class="pair">${field("Camera",`<select name="motion">${opts(O.motions,"")}</select>`)}${field("Seconds",`<input type="number" name="seconds" min="1" max="60" value="5">`)}</div>`
      +field("Format",`<select name="fmt">${opts(O.formats.map(f=>f.name),d.fmt)}</select>`)
      +`<div class="pair">${field("Picture model",`<select name="imgmodel">${models("auto")}</select>`)}${field("Enlarge to",`<select name="upscale">${O.upscales.map(u=>opt(u,u==="None"?"Original size":u,"")).join("")}</select>`)}</div>
      ${field("Style add-on (LoRA)",`<select name="lora">${loras("")}</select>`)}
      <details><summary>Sound</summary>${check(`name="sfx"`,false,"Sound effects")}${check(`name="music"`,false,"Music")}${field("Music style",`<input type="text" name="musicstyle" placeholder="From the description">`)}
      ${field("Voiceover",`<textarea name="voicetext" placeholder="The video gets longer when the text needs it."></textarea>`)}<div class="pair">${field("Language",`<select name="lang">${langs("en")}</select>`)}${field("Voice",`<select name="voice">${voices("")}</select>`)}</div></details>`)
    +`<button class="primary submit">Create ${k}</button>`;
}
async function quickGo(form){
  const fd=new FormData(form), size=fd.get("size"); fd.set("kind",Q.kind); if(!fd.get("file")?.size) fd.delete("file");
  if(size){const [w,h]=size.split("x"); fd.set("fmt","Custom"); fd.set("cw",w); fd.set("ch",h);}
  const b=form.querySelector(".submit"); b.disabled=true;  // a large file takes a while to arrive
  try{follow((await api("/generate",fd)).job_id);}catch(e){oops(e);} b.disabled=false;
}
async function follow(id){ // shows the latest job; earlier ones still finish and land in the library
  localStorage.setItem("slate.quick",id); clearTimeout(qTimer);
  let j=null; try{j=await api("/status/"+id);}catch{}
  if(localStorage.getItem("slate.quick")!==id) return;
  if(j) qJob={id,...j}; paintJob();
  if(!j||j.status==="running") qTimer=setTimeout(()=>follow(id),1500);
  else{localStorage.removeItem("slate.quick"); if(page==="quick") paintLibrary(); if(j.status==="done") toast("Ready."); if(j.status!=="error") qJob=null; paintJob();}
}
function paintJob(){
  put($("#qjob"),!qJob?"":qJob.status==="error"?`<div class="fail" role="alert">${esc(qJob.error)}</div>`
    :`<div class="now"><span class="live">Working</span><span>${esc(qJob.step)}</span><span class="grow"></span><button class="stop" data-act="qstop">Stop</button></div>`);
}
let library=[];
const IDEAS=[["video","A red fox crossing a frozen lake at dawn, low sun, breath in the cold air"],["image","A ceramic coffee cup on wet stone, morning light, product photo"],["music","Slow lo-fi beat, rain on a window, 80 BPM"]];
async function paintLibrary(){
  try{library=(await api("/gallery")).items;}catch{return;}
  put($("#library"),library.length?`<div class="shelf"><h2>Your library</h2><span class="dust small">${library.length}</span></div><div class="grid">`+library.map((x,i)=>`<article class="tile"><button class="open" data-act="open" data-n="${i}"><div class="pic">${x.type==="video"?`<video src="${url(x.file)}#t=0.5" preload="metadata" muted loop playsinline></video>`:x.type==="image"?`<img src="${url(x.file)}" alt="" loading="lazy">`:icon("music")}</div>
    <h3>${esc(x.title||"Untitled "+(x.type==="audio"?"music":x.type))}</h3></button><button class="icon" data-act="remove" data-id="${x.id}" data-title="${esc((x.title||"this "+x.type).slice(0,60))}" title="Delete" aria-label="Delete">${icon("trash")}</button></article>`).join("")+`</div>`
    :`<div class="empty">${icon("spark")}<h2>One clip, one picture, one song</h2><p>For when you do not need a whole film. What you make is kept here.</p><div class="examples">${IDEAS.map(([k,e])=>`<button type="button" data-act="idea" data-v="${k}" data-t="${esc(e)}">${icon({video:"motion",image:"picture",music:"music"}[k])}<span>${esc(e)}</span></button>`).join("")}</div></div>`);
}

// ================= settings dialog =================
function settings(){
  const d=$("#dialog"), row=(on,name,what)=>`<li><i class="lamp ${on?"on":"off"}" style="display:inline-block;margin-right:8px"></i><b>${name}</b> <span class="dust">${what}, ${on?"ready":"not running"}</span></li>`;
  d.className=""; d.onclose=null;
  d.innerHTML=`<h2>Engines and models</h2><ul>${row(H?.engine,"SwarmUI","pictures, video, music and effects")}${row(H?.voice,"VoiceStudio","narration")}${row(H?.writer,"Ollama","storyboards and picture checks")}</ul>
    <p>${M.image_models.length} picture model${M.image_models.length===1?"":"s"}, ${M.voices.length} saved voice${M.voices.length===1?"":"s"}.</p>
    <form method="dialog" class="end"><a class="btn" href="#/models" data-act="shut">Models</a><button type="button" data-act="update">Update engines</button><button class="primary">Close</button></form>`;
  d.showModal();
}

// ================= events =================
const acts={
  mode:b=>{DRAFT.mode=b.dataset.v; DRAFT.scenes=DRAFT.mode==="ad"?3:4; paintBrief();}, example:b=>{DRAFT.synopsis=b.textContent.trim(); paintBrief(); $("#synopsis").focus();}, blank:()=>newFilm(true),
  pick:b=>pick(b.dataset.id), film:()=>render("film"), stills:()=>render("stills"),
  rest:()=>render("rest",sel), repair:()=>{const s=F.scenes.find(s=>s.broken); if(s){pick(s.id); render("rest",s.id);}},
  retake:()=>render("take",sel), animate:()=>render("animate",sel), image:()=>render("image",sel), upload:b=>choose(b.dataset.use),
  unuse:b=>{const u=b.dataset.use; change(()=>{if(u==="recording") scene().recording=false; else F[u==="music"?"song":"narrator"]=false;}); past.pop();},
  stop:async()=>{stopping=true; paint(); try{await api("/cancel/"+F.fid,{});}catch(e){oops(e);}},
  link:b=>change(()=>{const s=F.scenes.find(s=>s.id===b.dataset.id); s.continues=!s.continues;}),
  take:b=>{const n=+b.dataset.n; old=true; n===scene().take?paint():change(()=>{scene().take=n;});}, next:()=>{old=false; paint();}, keep:()=>change(()=>{scene().keep=true;}), disown:()=>change(()=>{scene().drop=true;}),
  left:()=>move(sel,-1), right:()=>move(sel,1), undo,
  copy:()=>change(()=>{const s=scene(), c=blankScene({visual:s.visual,motion:s.motion,seconds:s.seconds,narration:s.narration,music_mood:s.music_mood}); F.scenes.splice(F.scenes.indexOf(s)+1,0,c); sel=c.id;}),
  drop:()=>{const i=F.scenes.indexOf(scene()); change(()=>{F.scenes.splice(i,1); sel=F.scenes[Math.min(i,F.scenes.length-1)].id;}); toast(`Scene ${i+1} is deleted.`,"undo","Undo");},
  add:()=>{change(()=>{const c=blankScene({}); F.scenes.push(c); sel=c.id;}); $("#fields textarea").focus();},
  idea:b=>{Q.kind=b.dataset.v; Q.topic=b.dataset.t; paintQuick(); $("#quick textarea").focus();},
  board:b=>{board=!!b.dataset.v; paint();}, panel:b=>{panel=b.dataset.v; sel?pick(null):(paintInfo(),paintFields());},
  fmt:b=>{const v=b.dataset.v; if(page==="films"){DRAFT.settings.fmt=v; paintBrief();} else{F.settings.fmt=v; dirty(); paintFields();} $(`.shapes [data-k="${v}"]`).focus();},
  kind:b=>{Q.kind=b.dataset.v; paintQuick();}, qstop:()=>api("/cancel/"+qJob.id,{}).catch(oops),
  open:b=>{const x=library[b.dataset.n], u=url(x.file), d=$("#dialog"); d.className="media"; d.onclose=()=>d.innerHTML="";
    d.innerHTML=(x.type==="video"?`<video src="${u}" controls autoplay loop></video>`:x.type==="image"?`<img src="${u}" alt="">`:`<audio src="${u}" controls autoplay></audio>`)+`<p>${esc(x.title)}</p><form method="dialog" class="end"><a class="btn primary" href="${u}" download>Download</a><button>Close</button></form>`; d.showModal();},
  remove:async b=>{const {id,title}=b.dataset; if(!await ask("Delete for good?",`“${title}” and all its files will be deleted from your disk.`,"Delete")) return;
    try{const r=await api("/item/"+id,undefined,"DELETE"); if(!r.ok) toast("Some files are open in another program and could not be deleted.");}catch(e){oops(e);} page==="films"?paintShelf():paintLibrary();},
  settings,
  shut:()=>$("#dialog").close(),
  update:async()=>{if(!await ask("Update the engines?","SwarmUI and ComfyUI are updated and restarted. Rendering is not possible for a few minutes.","Update")) return; try{await api("/update",{}); toast("The update has started. The lights at the top show when the engines are back.");}catch(e){oops(e);}},
};
const blankScene=f=>({visual:"",motion:"static",seconds:5,narration:"",music_mood:"",continues:false,...f,
  id:[...crypto.getRandomValues(new Uint8Array(3))].map(b=>b.toString(16).padStart(2,"0")).join(""),takes:[],take:null,stale:false,state:"new",broken:false,image:null,own:false});
function move(id,by){change(()=>{const i=F.scenes.findIndex(s=>s.id===id); F.scenes.splice(i+by,0,...F.scenes.splice(i,1));});}

document.addEventListener("click",e=>{const b=e.target.closest("[data-act]"); if(b&&!b.disabled) acts[b.dataset.act](b);});
document.addEventListener("submit",e=>{if(e.target.method==="dialog") return; e.preventDefault(); ({brief:()=>newFilm(false),quick:quickGo,find:()=>find(),keys:saveKeys})[e.target.id](e.target);});
document.addEventListener("input",e=>{
  const el=e.target, d=el.dataset, v=el.type==="checkbox"?el.checked:el.type==="number"?+el.value:el.value;
  if(d.d){if(d.d in DRAFT) DRAFT[d.d]=v; else DRAFT.settings[d.d]=v;}
  else if(d.q) Q[d.q]=v;
  else if(d.g){F[d.g]=v; dirty();}
  else if(d.f){scene()[d.f]=v; paintStrip(); paintView(); dirty();}
  else if(d.s==="remix"||d.s==="lora_weight"){F.settings[d.s]=+v; dirty(); paintFields(); $(`[data-s=${d.s}]`).focus();}
  else if(d.s){if(el.type==="number"&&(!el.value||!el.checkValidity())) return; F.settings[d.s]=v; dirty(); if(el.type==="checkbox"||d.s==="lora"){paintFields(); $(`[data-s="${d.s}"]`).focus();}}
});
document.addEventListener("change",e=>{ // a number outside its limits goes to the nearest limit
  const el=e.target; if(el.closest(".dropzone")&&el.files[0]) el.previousElementSibling.textContent=el.files[0].name;
  if(el.type!=="number"||el.checkValidity()&&el.value) return;
  el.value=el.value?Math.max(+el.min,Math.min(+el.max,Math.round(+el.value))):el.defaultValue; if(!el.checkValidity()) el.value=el.defaultValue;
  el.dispatchEvent(new Event("input",{bubbles:true}));
});
document.addEventListener("keydown",e=>{
  const typing=e.target.matches?.("input,textarea,select,video,audio");
  if((e.ctrlKey||e.metaKey)&&e.key==="Enter"&&e.target.form) return e.target.form.requestSubmit?.();
  if(page!=="film"||$("#dialog").open||typing) return;
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="z"){e.preventDefault(); undo();}
  const v=$("#screen video"); if(e.key===" "&&v&&(!e.target.closest("button,a,summary")||e.target.matches(".shot[aria-current=true]"))){e.preventDefault(); v.paused?v.play():v.pause();}
  if(e.key==="ArrowLeft"||e.key==="ArrowRight"){const ids=[null,...F.scenes.map(s=>s.id)], n=ids.indexOf(sel)+(e.key==="ArrowLeft"?-1:1); if(n>=0&&n<ids.length) pick(ids[n]);}
});
// the timeline shows where the video is; these events do not bubble, so they are caught on the way down
document.addEventListener("timeupdate",e=>{
  if(!e.target.matches("#screen video")) return; let at=e.target.currentTime, i=0;
  if(sel) i=F.scenes.indexOf(scene()); else while(i<F.scenes.length-1&&at>=(current(F.scenes[i])?.sec||0)) at-=current(F.scenes[i++])?.sec||0;
  document.querySelectorAll("#strip .col").forEach((c,n)=>{c.classList.toggle("on",n===i); c.style.setProperty("--at",Math.min(1,at/(current(F.scenes[i])?.sec||1)));});
},true);
// a video tile plays while the pointer is on it
for(const [name,on] of [["pointerover",true],["pointerout",false]]) document.addEventListener(name,e=>{
  const tile=e.target.closest?.(".tile"), v=tile?.querySelector(".pic video"); if(!v||tile.contains(e.relatedTarget)) return;
  if(on) v.play().catch(()=>{}); else{v.pause(); if(v.poster) v.load(); else v.currentTime=.5;}
});
// ---- the user's own files: from a file dialog, or dropped on the viewer; scenes are dragged to reorder ----
const ACCEPT={image:"image/*",picture:"image/*,video/*",recording:"audio/*,video/*",music:"audio/*,video/*",voice:"audio/*,video/*"};
const isSound=f=>/^audio\//.test(f.type)||/\.(mp3|wav|m4a|aac|flac|ogg|opus|wma)$/i.test(f.name);
let use="";
function choose(u){use=u; const f=$("#file"); f.accept=ACCEPT[u]; f.multiple=u==="picture"&&!sel; f.click();}
async function upload(files,use){
  if(!files.length||busy()) return;
  if(use==="voice"&&!await ask("Is this your voice?","Slate copies the voice in this recording for the narration. Use your own voice, or one whose speaker agreed to it.","Yes, use it")) return;
  const id=F.fid; let v=null;
  try{
    await settle(); uploading=true; paint(); paintFields();
    for(const f of files){const fd=new FormData(); fd.set("file",f); fd.set("use",use); if(sel&&(use==="picture"||use==="recording")) fd.set("scene",sel); v=await api(`/film/${id}/upload`,fd);}
  }catch(e){oops(e);}
  uploading=false; if(page!=="film") return;
  if(v&&F.fid===id){F=v; past=[]; old=false;}
  paint(); paintFields();
}
function dropped(files){ // a sound becomes the scene's narration or the film's music; pictures and videos go to the scene, or make scenes
  if(isSound(files[0])) return upload([files[0]],sel?"recording":"music");
  upload(sel?[files[0]]:files.filter(f=>!isSound(f)),"picture");
}
$("#file").onchange=e=>{const files=[...e.target.files]; e.target.value=""; upload(files,use);};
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
  if(e.dataTransfer.files.length){e.preventDefault(); if(e.target.closest?.("#screen")) dropped([...e.dataTransfer.files]); return;}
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
  document.querySelectorAll("nav a").forEach(a=>a.dataset.nav===({"#/quick":"quick","#/models":"models"}[h]||"films")?a.setAttribute("aria-current","page"):a.removeAttribute("aria-current"));
  if(m) await filmPage(m[1]); else if(h==="#/quick") quickPage(); else if(h==="#/models") modelsPage(); else filmsPage();
}
window.addEventListener("hashchange",route);
window.addEventListener("load",()=>{route(); reconnect(); health();});  // models.js is there by then
