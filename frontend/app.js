"use strict";
// Slate Studio UI. Pages: #/ (the way in) and #/work (home.js), #/make/<room>/<result> (film and ad here, dubbing in dub.js, the others in quick.js),
// #/film/<id> (workspace; its settings are in panels.js, its choosers in craft.js, the writer in writer.js), #/library (library.js), #/models (models.js), #/setup (setup.js). The server holds the film; this file shows it, saves edits as you type and never keeps anything that a reload would lose.
const $=s=>document.querySelector(s), app=$("#app");
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>"&#"+c.charCodeAt(0)+";");
const url=f=>/^(\/|blob:)/.test(f)?f:"/outputs/"+encodeURIComponent(f);  // library files and new recordings bring their own address
const clock=s=>{s=Math.round(s);return Math.floor(s/60)+":"+String(s%60).padStart(2,"0");};
const about=s=>s<60?"under a minute":s<3600?`about ${Math.round(s/60)} min`:`about ${(s/3600).toFixed(1)} h`;
const cap=s=>s?s[0].toUpperCase()+s.slice(1):"";

let O=null;                          // options: formats, languages, cameras, defaults
let M={image_models:[],video_models:[],loras:[],voices:[],can:{}};   // what the engines offer; filled in when they answer
let F=null, sel=null;                // the open film, and the selected scene id (null = the whole film)
let pollTimer=0;

// ================= server =================
const FAR=!["127.0.0.1","localhost"].includes(location.hostname);  // a phone or another computer (phones.py): programs, folders and keys are not its business
async function api(path,body,method){
  if(body instanceof FormData) body=await withoutSvg(body);
  let r; const json=body!==undefined&&!(body instanceof FormData);
  // a cut emoji is half a character, which no file can hold
  try{r=await fetch(path,{method:method||(body===undefined?"GET":"POST"),body:json?JSON.stringify(body,(k,v)=>typeof v==="string"&&v.toWellFormed?v.toWellFormed():v):body,headers:json?{"Content-Type":"application/json"}:{}});}
  catch{health();throw new Error("Slate Studio is not running. Start Slate Studio from your desktop, then try again.");}
  const d=await r.json().catch(()=>({}));
  if(!r.ok) throw Object.assign(new Error(typeof d.detail==="string"?d.detail:d.error||`The request failed (${r.status}).`),{status:r.status});
  if(body!==undefined&&(d.job_id||d.job)) setTimeout(health,200);  // something was ordered: the menu shows it at once
  return d;
}
// A page of many videos loads the first picture of a video only when it comes near the window.
const near=new IntersectionObserver(all=>all.forEach(e=>{if(e.isIntersecting){e.target.preload="metadata"; near.unobserve(e.target);}}),{rootMargin:"300px",scrollMargin:"300px"});  // the window scrolls, or a part of the page
// Replace an element's content only when it changed: a playing video, scrolling and keyboard focus survive a refresh.
function put(el,html){
  if(!el||el._html===html) return;
  const a=document.activeElement, k=el.contains(a)&&a.dataset.k;
  el.innerHTML=el._html=html;
  el.querySelectorAll("video[data-near]").forEach(v=>near.observe(v)); el.querySelectorAll("[data-act=showmore]").forEach(b=>farther.observe(b));
  if(k) el.querySelector(`[data-k="${k}"]`)?.focus();
}
// What could not be read says so in its place, and how to go on. back: [address, name] of the page it belongs to. reconnect() tries again by itself.
const failed=(el,e,back)=>put(el,`<div class="empty failed" role="alert">${icon("redo")}<h2>This cannot be shown now</h2><p>${esc(e.message)}</p><button type="button" class="primary" data-act="tryagain">Try again</button>${back?`<a href="${back[0]}">${back[1]}</a>`:""}</div>`);
// A screen reader says what a dialog is about when it opens: its heading. When it closes, the browser gives the focus back,
// unless a refresh has replaced the button that opened it: then the new one gets it.
let opener=null;
document.addEventListener("focusin",e=>{if(!$("#dialog").contains(e.target)) opener=e.target;});
new MutationObserver(()=>{const d=$("#dialog"), k=opener?.dataset.k, a=document.activeElement;
  if(d.open) d.setAttribute("aria-label",d.querySelector("h2")?.textContent||"");
  else if(k&&!opener.isConnected&&(a===document.body||d.contains(a))) document.querySelector(`[data-k="${CSS.escape(k)}"]`)?.focus();
}).observe($("#dialog"),{attributes:true,attributeFilter:["open"]});
let toastTimer=0;
function toast(msg,act,label){
  const t=$("#toast"); t.className=""; t.innerHTML=`<span>${esc(msg)}</span>`+(act?`<button data-act="${act}">${label}</button>`:""); t.hidden=false; t.hidePopover(); t.showPopover();  // above an open dialog
  clearTimeout(toastTimer); toastTimer=setTimeout(()=>t.hidden=true,act?9000:6000);
}
const aloud=msg=>{toast(msg); $("#toast").className="sr";};  // for what everybody else sees on the page already: a toast would only cover its buttons
const oops=e=>toast(e.message,e.act,e.label);
function ask(title,text,yes,no="Cancel",look="stop"){
  return new Promise(ok=>{const d=$("#dialog"); d.className="";
    d.innerHTML=`<h2>${esc(title)}</h2><p>${esc(text)}</p><form method="dialog" class="end"><button value="">${no}</button><button class="${look}" value="yes">${esc(yes)}</button></form>`;
    d.returnValue=""; d.onclose=()=>ok(d.returnValue==="yes"); d.showModal();});
}
async function stopJob(id){ // false: another device ordered it, and it goes on
  const {from}=await api("/cancel/"+id,{}); if(!from) return true;
  if($("#dialog").open) await closed();
  if(!await ask("Stop it?",`This was ordered on ${from}. Whoever waits for it has to order it again. What is finished is kept.`,"Stop it","Let it go on")) return false;
  await api("/cancel/"+id,{sure:true}); return true;
}
function askText(title,text,yes,free=false,was){ // -> what was typed, or null when cancelled; free: it may be nothing; was: a name to change ("" for a new one), in one line
  return new Promise(ok=>{const d=$("#dialog"); d.className="";
    d.innerHTML=`<h2>${esc(title)}</h2><form method="dialog"><p id="hint"${text?"":" hidden"}>${esc(text)}</p>${was===undefined?`<textarea${free?"":" required"}`:`<input type="text" maxlength="120" required value="${esc(was)}"`} aria-label="${esc(title)}" aria-describedby="hint">${was===undefined?"</textarea>":""}<div class="end"><button type="button" onclick="this.closest('dialog').close()">Cancel</button><button class="primary" value="yes">${esc(yes)}</button></div></form>`;
    d.returnValue=""; d.onclose=()=>ok(d.returnValue==="yes"?d.querySelector("textarea,input").value.trim():null); d.showModal(); d.querySelector("textarea,input").focus(); if(was) d.querySelector("input").select();});
}

// ================= engines =================
let H, met=false, seen="", again=false, runs="", healthTimer=0;  // H is null when Slate does not answer; met: it has answered once; again: it said that it starts again; runs: another version than the one this page came with
// what the server says about an engine: {name, state, error}. A stopped one is started by the first job that needs it.
const light=e=>`<i class="lamp ${{ready:"on",starting:"wait",stopped:"",resting:"rest"}[e?.state]??"off"}"></i>`;
async function health(){
  clearTimeout(healthTimer);
  let h=null; try{const r=await fetch("/health",{signal:AbortSignal.timeout(12000)}); if(r.status===403) return location.reload(); h=await r.json();}catch{}  // 403: this phone was disconnected
  if(h&&!met){met=true; if(h.needs.length&&!location.hash&&!FAR) location.hash="#/setup";}  // the first thing a new user needs
  if(h&&H?.runs&&h.runs!==H.runs) runs=h.runs; H=h; if(h){again=h.restarting; endedJobs(h.ended);}
  if(runs&&h&&!again&&page==="setup") return location.reload();  // elsewhere the banner asks: there may be typed words
  const lamp=(e,name)=>`<span>${light(e)}${name}</span>`, now=h&&!h.restarting?`${h.engine.state} ${h.voice.state==="missing"}`:"";
  document.querySelectorAll(".lights").forEach(l=>put(l,lamp(h?.engine,"Picture")+lamp(h?.voice,"Voice")+lamp(h?.writer,"Writer"))); if(enginesOpen()) paintEngines(); paintJobs();
  const msg=banner(); paintPenless();
  if(h&&(now!==seen||!O)) reconnect();
  seen=now;
  healthTimer=setTimeout(health,again?1500:jobsOpen()?2000:h?.jobs.length||msg||enginesOpen()?5000:20000);
}
function banner(){
  if(H===undefined) return ""; const h=H, set=`<a class="btn" href="#/setup">Open the setup</a>`, here=page==="setup", more=FAR?"":` <a href="#/setup">Set up</a>`;
  const trouble=(k,name,wait)=>{const {state,error}=h[k]; if(state==="missing") return here?"":`<b>The ${name} is missing.</b> ${esc(error)} ${set}`; return state!=="starting"&&state!=="failed"?"":state==="starting"?wait&&`<b>The ${name} is starting.</b> ${wait}`
    :`<b>The ${name} does not start.</b> <button class="quiet" data-act="settings">Show details</button>`;};
  const msg=again?"<b>Slate Studio starts again</b> to use what is new. If a render is running, it finishes first."
    :!h?"<b>Slate Studio has stopped.</b> Start Slate Studio from your desktop. This page reconnects by itself and then saves what you typed."
    :runs?`<b>Slate Studio was updated.</b> This page still belongs to the version before. <button class="quiet" data-act="reload">Load the new one</button>`
    :h.outdated&&!FAR?`<b>Slate Studio was updated.</b> It has to start again to use what is new. <button class="quiet" data-act="anew">Start again</button>`
    :h.away?here?"":`<b>The disk with your films is not connected.</b> They are in ${esc(h.away)}. Connect it, and Slate Studio goes on by itself. ${FAR?"":`<button class="quiet" data-act="seefilmsat">Use another folder</button>`}`
    :h.needs.length?here?"":`<b>Slate Studio is not ready to make films yet.</b> Something it needs is missing. ${set}`
    :trouble("engine","picture engine","You can write and edit in the meantime.")||trouble("voice","voice engine","")
    ||(h.free<3e9?`<b>The disk with your films is almost full.</b> ${gb(h.free)} are free. <button class="quiet" data-act="settings">Make room</button>`:"")
    ||(brokenNew().length?`<b>Slate Studio cannot read ${brokenNew().length===1?"one of its files":`${brokenNew().length} of its files`}.</b> The rest works. <button class="quiet" data-act="broken">What is missing?</button>`:"")
    ||(here||page==="films"&&DRAFT.mode!=="edit"?"":h.writer.state!=="ready"?`<b>The writer (Ollama) is not running.</b>${more}`:h.writer.error?`<b>The writer has no model yet.</b>${more}`:"");  // one line: the pages that cannot do without it say the rest themselves
  put($("#banner"),msg); $("#banner").hidden=!msg; return msg;
}
async function reconnect(){
  if(kit) brandSave(); if(billLeft) savePoster(billLeft); if(lLeft) saveLogo(lLeft);  // what was changed while Slate was away
  try{
    if(!O){O=await api("/options"); route();}
    else if(page==="film"&&pending) flush().catch(oops);
    // a page that was opened while Slate did not answer is still empty
    else if(app.querySelector(".failed")) route(); else if((page==="home"||page==="work")&&!work.length) paintWork(); else if(page==="models"&&!I) loadMine();
    if(page==="setup") loadSetup(true);
    M=await api("/models");  // slow while the engines start, so nothing waits for it
  }catch{return;}
  if(page==="film"&&$("#fields")?.contains(document.activeElement)===false) paintFields(); if(page==="quick") refreshForm(); if(page==="work"&&work.length) paintAll();  // some choices need a model, or the brands
  for(const [name,list] of [["voice",voices],["imgmodel",models],["vidmodel",animators],["lora",loras]])
    app.querySelectorAll(`[name=${name}],[data-s=${name}],[data-d=${name}]`).forEach(e=>{if(e!==document.activeElement) e.innerHTML=list(e.value);});
  paintBrushes();
}

// The room takes its light from the picture on show.
const glow=(el,file)=>el?.style.setProperty("--amb",file?`url("${url(file)}")`:"none");

// ================= form pieces =================
const opt=(v,name,cur)=>`<option value="${esc(v)}"${v===cur?" selected":""}>${esc(name)}</option>`;
const opts=(list,cur,names={})=>(cur&&!list.includes(cur)?[cur,...list]:list).map(v=>opt(v,names[v]||v,cur)).join("");
const langs=cur=>Object.entries(O.langs).map(([k,v])=>opt(k,v,cur)).join("");
const flowsAs=as=>(M.flows||[]).filter(x=>x.as===as);  // the user's workflows that worked as a picture or video model
const either=(list,titles,as,cur)=>opt("auto","Auto",cur)+opts([...(list||[]),...flowsAs(as).map(x=>x.id)],cur==="auto"?"":cur,{...titles,...Object.fromEntries(flowsAs(as).map(x=>[x.id,x.name]))});
const models=cur=>either(M.image_models,M.image_titles,"picture",cur);
const animators=cur=>either(M.video_models,M.video_titles,"video",cur);
const animator=(attrs,cur)=>M.video_models?.length||flowsAs("video").length||cur!=="auto"?brush("vidmodel",attrs,cur):"";  // only a question when there is more than one
const loras=cur=>opt("","None",cur)+(cur&&!M.loras.some(l=>l.id===cur)?opt(cur,cur,cur):"")+M.loras.map(l=>opt(l.id,l.name,cur)).join("");
const voices=cur=>opt("",page==="quick"?"As described below":page==="films"&&brandList().find(b=>b.id===DRAFT.brand)?.voice?"Voice of the brand":"Automatic voice",cur)+M.voices.map(v=>opt(v.id,v.name,cur)).join("")+(cur&&!M.voices.some(v=>v.id===cur)?opt(cur,"Saved voice",cur):"");
const formats=cur=>opts([...O.formats.map(f=>f.name),"Custom"],cur);
// The formats, drawn in their real proportions. "YouTube HD 16:9 (1280×720) — heavy" reads as "16:9 HD".
const shapes=(cur,custom,list=O.formats,more="")=>`<div class="shapes" role="group" aria-label="Format">${list.map(f=>{const k=20/Math.max(f.w,f.h), [,ratio]=f.name.match(/(\d+:\d+)/)||[,f.name];
  return `<button type="button" data-act="fmt" data-v="${esc(f.name)}" data-k="${esc(f.name)}" aria-pressed="${f.name===cur}" title="${esc(f.name.replace(" — heavy",", takes longer"))}"><i style="width:${f.w*k}px;height:${f.h*k}px"></i>${ratio}${/ HD /.test(f.name)?" HD":""}</button>`;}).join("")}${custom?`<button type="button" data-act="fmt" data-v="Custom" data-k="Custom" aria-pressed="${cur==="Custom"}">Custom</button>`:""}${more}</div>`;
let uid=0;
const field=(label,ctl)=>{const id="f"+(++uid);return `<div class="field"><label for="${id}">${label}</label>${ctl.replace(/^<(\w+)/,`<$1 id="${id}"`)}</div>`;};
const check=(attrs,on,label,hint="")=>`<label class="check"><input type="checkbox" ${attrs}${on?" checked":""}><span>${label}${hint?`<small>${hint}</small>`:""}</span></label>`;

// ================= films page =================
const DRAFT={mode:"film",synopsis:"",exact:false,cta:"",brand:"",cast:[],each:false,scenes:4,preset:"",style:"",settings:{lang:""},series:"",episode:0,looks:{}};
const EXAMPLES={film:["A small robot in an abandoned city finds a flower and protects it through the winter.","A lighthouse keeper discovers that the light is keeping something asleep.","Two rival street musicians have to share one umbrella."],
  ad:["EcoBrew, a reusable cup that keeps coffee hot for six hours. For commuters.","A neighbourhood bakery that opens at 5 a.m. Warm, honest, a little funny.","Trail shoes made from recycled fishing nets."]};
let writing=false;  // true, or what the button says meanwhile
let pen="", penStep="";  // the job that writes a new storyboard, and how far it is
async function penned(job){ // -> the film, when it is written
  pen=job.job_id; penStep=""; if(page==="films") paintBrief();
  try{return await api("/film/"+await jobDone(job,j=>{penStep=j.step; const p=$("#penstep"); if(p&&p.textContent!==penStep) p.textContent=penStep;}));}finally{pen="";}
}
function filmsPage(mode){
  page="films"; document.title=madeIn(mode).name+" · Slate Studio"; if(DRAFT.mode!==mode) Object.assign(DRAFT,{mode,scenes:mode==="ad"?3:4}); if(mode==="edit") delete DRAFT.settings.fmt; if(mode!=="film") noSerial();
  app.innerHTML=`<div class="page"><div class="glow"></div><form class="hero" id="brief"></form><div id="shelf"></div></div>`; paintBrief(); paintShelf(); unpack();
}
const pill=(name,pic,ctl)=>`<label class="pill">${icon(pic)}<b>${name}</b><span>${ctl.replace(/^<(\w+)/,`<$1 aria-label="${name}"`)}</span></label>`;
// The three shapes that most films have stand in front, and the chosen one; the others are under More.
const FRONT=["16:9","9:16","1:1"]; let briefMore=false;
const frontShapes=cur=>{const front=FRONT.map(r=>O.formats.find(f=>f.name.includes(` ${r} `)&&!f.name.includes(" HD "))).filter(Boolean), now=O.formats.find(f=>f.name===cur); return now&&!front.includes(now)?[...front,now]:front;};
// How long the film gets: the writer is asked for 5 seconds a scene, 3 in an ad (planner.py). Videos keep their own length.
const roughly=()=>{if(pics.some(p=>isVideo(p.file))) return ""; const s=(pics.length||Math.max(1,Math.min(O.max_scenes,+DRAFT.scenes||4)))*(DRAFT.mode==="ad"?3:5); return `about ${s<60?s+" s":clock(s)+" min"}`;};
function paintBrief(){
  const s={...O.defaults,...DRAFT.settings}, ad=DRAFT.mode==="ad", box=$("#brief"), off=writing?" disabled":"", exact=scriptOn(), front=frontShapes(s.fmt); if(!box) return; if(DRAFT.mode==="edit") return box.innerHTML=editStart();
  box.innerHTML=`<div class="kind"><button type="button" class="quiet" data-act="presets">${icon("copy")}<span>${DRAFT.preset?"Preset: "+esc(presets.find(p=>p.id===DRAFT.preset)?.name):"Use a preset"}</span></button><button type="button" class="quiet" data-act="addpics" title="Pictures and videos, one scene for each"${writing||pics.length>=O.max_pictures?" disabled":""}>${icon("picture")}<span>${pics.length?"Add more files":"From your files"}</span></button>${starButtons()}${pics.length?"":`<button type="button" class="quiet" data-act="exact" aria-pressed="${exact}" title="You have the words already: they stay exactly as they are"${off}>${icon("text")}<span>Finished script</span></button>`}</div>
    <h1>${exact?"Paste your script":ad?"What are you advertising?":DRAFT.series?"What happens in this episode?":"What is your film about?"}</h1>
    ${serialBrief()}    <div class="composer${exact?" long":""}"><div id="penless" role="status"></div><textarea id="synopsis" aria-label="${exact?"Script":ad?"Product or brief":"Synopsis"}" data-d="synopsis"${exact?' aria-describedby="cuts"':""} placeholder="${exact?SCRIPT_HINT:pics.length?"What should they tell together? You can leave this empty: Slate Studio looks at them and writes one scene for each. A video stays as it is.":knownEnough()?"What should it say about them? You can leave this empty: the writer knows what your library says.":ad?"The product, who it is for, and the feeling it should leave.":"A few sentences are enough. Slate Studio writes the scenes, and you change what you like before anything is rendered."}">${esc(DRAFT.synopsis)}</textarea>${exact?`<div id="cuts" role="status">${SC.text===DRAFT.synopsis?scriptCuts():""}</div>`:""}${starRow()}${picRow()}
      ${ad?`<input type="text" aria-label="Call to action" data-d="cta" placeholder="Call to action: Order yours today" value="${esc(DRAFT.cta)}">`:""}
      <div class="setup">${choice("look",lookOf(DRAFT.style)).replace("Automatic",DRAFT.style?"From your preset":"Automatic")}${shapes(s.fmt,false,front,`<button type="button" data-act="briefmore" data-k="briefmore" aria-expanded="${briefMore}" aria-controls="extras" title="Other shapes, and pictures per second">${icon("more")}More</button>`)}</div>
      <div id="extras"${briefMore?"":" hidden"}>${shapes(s.fmt,false,O.formats.filter(f=>!front.includes(f)))}${pill("Pictures per second","motion",`<select data-d="fps">${O.fps.map(f=>opt(f.fps,f.fps+" fps",s.fps)).join("")}</select>`)}</div>
      <div class="bar">${exact?"":pill("Scenes","scenes",`<input type="number" min="1" max="${O.max_scenes}" ${pics.length?`value="${pics.length}" disabled title="One scene for each file"`:`value="${DRAFT.scenes}" data-d="scenes"`} aria-describedby="roughly"><small id="roughly">${roughly()}</small>`)}${pill("Language","globe",`<select data-d="lang">${opt("","As you write",s.lang)}${langs(s.lang)}</select>`)}${pill("Voice","voice",`<select data-d="voice">${voices(s.voice)}</select>`)}${brandList().length?pill("Brand","look",`<select data-d="brand">${brandOptions(DRAFT.brand)}</select>`):""}${exact?"":`<label class="pill toggle" title="The writer gives lines to the people in the film"><input type="checkbox" data-d="dialogue"${s.dialogue?" checked":""}>${icon("lips")}People talk</label>`}</div>
      <div class="go">${exact?`<button type="button" class="quiet" data-act="openscript"${off}>Open a file</button>`:pics.length?"":`<button type="button" class="quiet" data-act="blank"${off}>Start blank</button>`}<button class="primary"${off}>${icon("spark")}${writing===true?"Writing the storyboard…":writing||(eachAd()?`Write ${products().length} ads`:"Write storyboard")}</button>${pen?`<button type="button" class="stop" data-act="penstop">Stop</button>`:""}</div></div>
    ${writing?`<p class="examples dust small">${pen?`<span id="penstep">${esc(penStep)}</span><br>`:""}${pics.length?"Slate Studio looks at every file first, then it writes. If something is rendering, it waits for that.":"The writer loads first, so this can take a minute, and longer without a fast graphics card. You can go on elsewhere meanwhile."}</p>`:exact||DRAFT.synopsis||pics.length||DRAFT.series?"":`<div class="examples">${longNext()}${EXAMPLES[DRAFT.mode].map(e=>`<button type="button" data-act="example">${icon("spark")}<span>${esc(e)}</span></button>`).join("")}</div>`}`;
  paintPenless(); scriptRead();
}
// above the words, where a phone shows it too: words need the writer. The banner leaves it to this line on these pages
function paintPenless(){
  const w=H?.writer, blank=!scriptOn()&&!pics.length; if(!w) return;
  put($("#penless"),writing||w.state==="ready"&&!w.error?"":`<p><b>${w.state==="ready"?"The writer has no model yet.":"The writer (Ollama) is not running."}</b> It turns your words into a storyboard.${blank?" Without it you can start blank.":""}</p><div class="btnrow">${FAR?"":`<a class="btn" href="#/setup">Set up</a>`}${blank?`<button type="button" data-act="blank" data-k="penblank">Start blank</button>`:""}</div>`);
}
async function newFilm(blank){
  if(writing) return; if(!blank&&!pics.length&&!DRAFT.synopsis.trim()&&!knownEnough()){$("#synopsis").focus();return toast(scriptOn()?"Paste your script first.":"Describe your film first.");}
  if(!blank&&eachAd()) return writeAds();
  if(!blank&&scriptOn()&&SC.text===DRAFT.synopsis&&SC.got?.parts){toast("Choose a part first: each one becomes a film."); return $("#cuts .divided button")?.focus();}
  const sent=JSON.stringify(DRAFT), script=!blank&&scriptOn()&&DRAFT.synopsis; writing=true; paintBrief();
  try{const v=pics.length?await filmFromPics():blank?await api("/film",{...DRAFT,cast:stars().map(e=>e.id),scenes:+DRAFT.scenes||4,blank}):await penned(await api("/film",{...DRAFT,cast:stars().map(e=>e.id),scenes:+DRAFT.scenes||4,later:true})); if(blank) untouched=v; if(!DRAFT.series) gather(v.fid); unseen(v); writing=false; if(script) longDone(script);
    const same=JSON.stringify(DRAFT)===sent; if(same) {Object.assign(DRAFT,{synopsis:"",cta:"",cast:[],exact:false}); noSerial();}  // else another film is being described meanwhile
    if(page==="films"&&same) location.hash="#/film/"+v.fid; else{copied=v.fid; toast(`The storyboard for “${v.title}” is ready.`,"opencopy","Open"); if(page==="films") paintBrief();}}
  catch(e){writing=false; oops(e); if(page==="films") paintBrief();}
}
const STATUS={draft:"Storyboard",partial:"Partly rendered",changed:"Needs an update",done:"Finished"};
async function paintShelf(){
  clearTimeout(pollTimer); let items; try{items=(await api("/films")).items;}catch{if(page==="films") pollTimer=setTimeout(paintShelf,4000); return;}
  if(page!=="films") return; items=items.map(filmWork).filter(x=>x.room===DRAFT.mode);
  glow($(".glow"),items.find(x=>x.thumb)?.thumb);
  put($("#shelf"),items.length?`<div class="shelf"><h2>Your ${DRAFT.mode+"s"}</h2><span class="dust small">${items.length}</span></div>${tilesOf(items)}`:"");
  clearTimeout(pollTimer); if(items.some(x=>x.running)) pollTimer=setTimeout(paintShelf,4000);
}

// ================= film workspace =================
const scene=()=>F.scenes.find(s=>s.id===sel);
const current=s=>s.take===null?null:s.takes[s.take];
const sending=new Map();             // film: what is said while files are on their way to it. Nothing in it may change until they are there
const loading=()=>sending.get(F.fid);
const busy=()=>F.status==="running"||!!loading();
let panel="look";                    // which settings of the film are open
let old=false;                       // look at the take although a picture for the next one is waiting
const next=s=>s.state==="stale"&&s.image&&s.image!==current(s).image?s.image:null;
let untouched=null;                          // the blank film that was just started
// Nobody did anything with it: it does not stay behind as one more "Untitled".
async function leaveBlank(){
  const {fid,rev}=untouched; untouched=null;
  try{const v=await api("/film/"+fid); if(v.rev!==rev||v.status!=="draft"||v.tunes.length||v.review?.notes.length) return; await api("/item/"+fid,undefined,"DELETE"); await api("/deleted/"+fid,undefined,"DELETE");}catch{}
}
async function filmPage(id){
  page="film"; clearTimeout(pollTimer); app.innerHTML=`<p class="page dust">Opening…</p>`;
  let v; try{v=await api("/film/"+id);}catch(e){if(location.hash!=="#/film/"+id) return; page="lost"; app.innerHTML=`<div class="page"></div>`; return failed(app.firstChild,e,["#/work","Your work"]);}
  if(location.hash!=="#/film/"+id) return;
  F=v; stopping=false; goal=""; sel=tone=block=null; muted.clear(); solo.clear(); also.clear(); board=F.mode!=="edit"&&(busy()||!F.file); T=0; boardTop=0; cardAt=null; watching=ahead=false; zoom=0; panel="look"; side="picture"; member=null; forget(); rewritten.clear(); pending=false; document.body.classList.add("infilm");
  $("#slot").innerHTML=`<a class="btn quiet icon" href="#/make/${madeIn(F.mode).id}" title="Back" aria-label="Back">${icon("left")}</a><input type="text" id="title" aria-label="Title" data-g="title" value="${esc(F.title)}" maxlength="120"><span id="state" class="dust small"></span><button type="button" class="quiet icon" popovertarget="deeds" data-act="filmmenu" title="Copy, save, project, delete" aria-label="More for this film" aria-haspopup="menu">${icon("more")}</button><div id="acts"></div>`;
  app.innerHTML=`<div class="film"><h1 class="sr">${madeIn(F.mode).name}</h1><div id="prog" aria-live="polite"></div><section id="view" aria-label="Viewer"><div id="vtabs"></div><div class="screen" id="screen"></div><div id="trim"></div><div id="cap"></div></section><div id="strip" role="group" aria-label="Timeline">${TIMELINE}</div>
    <aside id="side" aria-label="Settings"><div id="whylocked"></div><div id="shown"></div><div id="info"></div><fieldset id="first" aria-describedby="whylocked"></fieldset><div id="more"></div><fieldset id="fields" aria-describedby="whylocked"></fieldset></aside></div>`;
  paint(); paintFields(); poll(); if(untouched?.fid===id&&F.mode!=="edit"){pick(F.scenes[0].id); if(matchMedia("(pointer:fine)").matches) $("#side textarea").focus();}
  if(waiting?.fid===id){const {files}=waiting; waiting=null; addClips(files,0).then(()=>{if(page==="film"&&F.fid===id) seek(0);});}
}
function paint(){ // everything that comes from the server; the form fields are painted apart so that typing is never disturbed
  if(page!=="film") return;
  const edit=F.mode==="edit", n=F.scenes.length, ok=F.scenes.filter(s=>s.state==="ok").length, j=F.job, run=busy();
  document.title=(run||marked?"● ":"")+F.title+" · Slate Studio"; $("#title").disabled=run;
  put($("#state"),run?"":edit&&/draft|partial/.test(F.status)?"Not finished yet":F.status==="partial"?`${ok} of ${n} scenes rendered`:STATUS[F.status]);
  const label={draft:edit?"Finish film":"Render film",partial:edit||ok===n?"Finish film":"Continue",changed:"Update film",done:"Render again"}[F.status];
  const need=F.scenes.some(s=>s.state==="new"&&!s.image&&!s.continues);
  put($("#acts"),loading()?"":run?`<button class="stop" data-act="stop" data-k="stop"${stopping?" disabled":""}>${stopping?"Stopping…":"Stop"}</button>`:
    (need&&!edit&&F.status!=="done"?`<button data-act="stills" data-k="stills" title="Draw the first picture of every scene. Quick, and you can swap them before rendering.">${icon("picture")}Preview pictures</button>`:"")
    +(F.status==="done"||F.scenes.every(bare)?"":`<button class="primary" data-act="film" data-k="film">${label}${F.estimate?`<span class="small">${about(F.estimate)}</span>`:""}</button>`)
    +(F.file?`<button${F.status==="done"?' class="primary"':""} data-act="exports" data-k="exports" aria-haspopup="dialog">${icon("download")}Export</button>`:""));
  const at=j&&F.scenes.findIndex(s=>s.id===j.scene)+1;
  put($("#prog"),loading()?`<div class="now"><span>${loading()}</span></div>`:run?`<div class="now"><span class="live">${j.step.startsWith("Waiting")?"In the queue":j.what==="export"?"Exporting":"Rendering"}</span><span>${at?`${edit?"Clip":"Scene"} ${at} of ${n}: `:""}${j.part?esc(j.part)+": ":""}${esc(j.step)}</span><span class="dust small">${j.eta?about(j.eta)+" left":""}</span><span class="grow"></span>${j.what==="film"?stages(j.step):""}${tellButton()}</div>`
    :thinking?.fid===F.fid?`<div class="now"><span class="live">${thinking.live||"Writing"}</span><span>${esc(thinking.text)}</span><span class="dust small">You can go on meanwhile.</span></div>`
    :F.error?`<div class="fail" role="alert"><span>${wentWrong()} ${esc(F.error)}</span><button type="button" class="quiet icon" data-act="hush" data-k="hush" title="Close" aria-label="Close">${icon("x")}</button></div>`
    :F.interrupted?`<div class="fail" role="alert"><span>${brokenOff()}</span><button type="button" data-act="goon" data-k="goon">Go on</button><button type="button" class="quiet icon" data-act="hush" data-k="hush" title="Close" aria-label="Close">${icon("x")}</button></div>`:"");
  put($("#whylocked"),!run?"":`<p class="note small"><span>${loading()?`${loading()} You can change this again when it has arrived.`:`${j.step.startsWith("Waiting")?"The film waits in the queue":j.what==="export"?"The film is being exported":"Slate Studio is working on this film"}. You can change this again when it is finished.`}</span>${loading()?"":`<button type="button" class="stop" data-act="stop" data-k="stophere"${stopping?" disabled":""}>${stopping?"Stopping…":"Stop"}</button>`}</p>`);
  put($("#aged"),agedWords(scene())); put($("#filmedby"),filmedBy(scene())); put($("#saysit"),scene()?saysIt(scene()):"");
  paintView(); paintStrip(); paintInfo();
}
function wentWrong(){ // what stopped, and what is left of it
  const {what,scene:id}=F.failed||{}, n=id?F.scenes.findIndex(s=>s.id===id)+1:0;
  return `<b>${what==="export"?"The export":n?`The work on ${F.mode==="edit"?"clip":"scene"} ${n}`:"The render"} stopped with an error.</b>${what==="export"?" The film itself is fine, and so are the versions that were finished.":F.status==="done"?" Your finished film is unchanged.":/ kept\.$/.test(F.error)?"":" What was finished is kept."}`;
}
function brokenOff(){ // a crash or a power cut
  const {what,scene:id}=F.interrupted, n=F.scenes.findIndex(s=>s.id===id)+1;
  return `<b>${what==="export"?"The export was interrupted.":n?`The render was interrupted at ${F.mode==="edit"?"clip":"scene"} ${n} of ${F.scenes.length}.`:what==="film"?"The render was interrupted while the film was put together.":"The work on this film was interrupted."}</b> Slate Studio or the computer stopped in the middle of it. What was finished is kept.`;
}
// The way through a whole render. A step's name says where it is; a stage that this film does not have passes its steps to the one after it.
const STAGES=[["Narration","voice",/narration/i,s=>s.narrate],["Pictures","picture",/image|picture before|drawing/i],["Motion","motion",/animating|your video/i],["Check","check",/against the script|looks the same/i,s=>s.qc_check],
  ["Detail","spark",/fine detail/i,s=>s.detail&&s.upscale!=="None"],["Effects","sound",/joining|effects|translating/i,s=>s.sfx],["Music","music",/music/i,s=>s.music],["Mix","mix",/mixing|upscaling|the text/i]];
function stages(step){
  const have=STAGES.filter(([,,,on])=>!on||on(F.settings)), now=STAGES.findIndex(([,,re])=>re.test(step)), at=now<0?-1:have.findIndex(x=>STAGES.indexOf(x)>=now);
  return `<ol class="stages">${have.map(([name,pic],i)=>`<li${i===at?` class="at" aria-current="step"`:i<at?` class="past"`:""}>${icon(i<at?"check":pic)}${name}</li>`).join("")}</ol>`;
}
const thumb=s=>next(s)||current(s)?.thumb||s.image;
// who or what looks different in this scene than in the others, as the last comparison found
const differs=s=>(F.same?.things||[]).flatMap(x=>{const q=x.scenes.find(q=>q.id===s.id&&q.state==="other"); return q?[{name:x.name,clash:q.clash}]:[];});
// what a small picture of a scene says about it
function flag(s,notes=true){
  const m=current(s)?.qc?.match;
  return busy()&&F.job?.scene===s.id?`<span class="live">Now</span>`:rewritten.has(s.id)?`<span class="flag">Rewritten</span>`:s.state==="stale"?`<span class="flag">Edited</span>`:s.state==="new"?(thumb(s)&&!s.photo?`<span class="dust">Preview</span>`:""):notes&&todo(s).length?`<span class="flag">${todo(s).length>1?todo(s).length+" notes":"Note"}</span>`:differs(s).length?`<span class="flag">Looks different</span>`:m==null?"":`<span class="${m>=70?"":m>=F.settings.qc_threshold?"flag":"bad"}">${m}%</span>`;
}
const linesOf=s=>[s,...s.replies||[]].filter(x=>x.narration.trim());  // what is said in a scene, one after the other
const says=s=>F.settings.narrate?s.recording||linesOf(s).map(x=>x.narration).join(" "):"";
const speaker=s=>{const c=F.cast.find(c=>c.id===s.speaker); return c?`<b>${esc(nameless(c))}</b> `:"";};
const quote=s=>s.recording?speaker(s)+"Your recording: "+esc(s.recording):linesOf(s).map(x=>speaker(x)+"“"+esc(x.narration)+"”").join(" ");
function paintView(){
  const s=scene(), t=s&&current(s), film=onFilm(), cards=onBoard(), quick=film&&rough(), edit=F.mode==="edit"; let media, note="", one="";
  const blank=html=>`<div class="blank">${html}</div>`;
  if(film) media=!quick?`<video src="${url(F.file)}" controls playsinline aria-label="The whole film"></video>`:edit&&F.scenes.every(bare)?blank(`${noMouse?"<p>Your videos, photos and music</p>":`<p>Drop your videos, photos and music here.</p><p class="small">Or straight on the timeline, where they should go.</p>`}${busy()?"":`<button data-act="addfiles" data-k="firstfiles">${icon("upload")}Choose files</button>`}`):ROUGH;
  else if(!s) media=BOARD;
  else if(next(s)&&!old) media=`<img src="${url(s.image)}" alt="Picture for the next take">`;
  else if(t&&s.state!=="new") media=`<video src="${url(t.clip)}" poster="${url(t.thumb)}" controls autoplay muted loop playsinline aria-label="This clip"></video>`;
  else if(s.image) media=`<img src="${url(s.image)}" alt="First picture of this scene">`;
  else media=blank(`<p>${esc(s.visual)||"This scene has no description yet."}</p>`+(s.continues&&F.scenes[0]!==s?`<p class="small">Starts where the previous scene ends.</p>`:busy()||noMouse?"":`<p class="small">Drop your own picture or video here to start from it.</p>`));
  if(cards){if(s&&!onSheet()&&/^<(img|video)/.test(media)) one=media; media=BOARD;}  // the board stays, and the scene is in the panel
  else if(s&&!film&&says(s)) note=`<p class="cap">${quote(s)}</p>`;
  else if(quick&&media===ROUGH) note=`<p class="dust small">A quick preview. Titles and captions are drawn when the film is ${edit?"finished":"rendered"}.</p>`;
  const view=$("#view"), was=$(".board"); if(was) boardTop=was.scrollTop; $(".film").classList.toggle("boarded",cards); view.style.setProperty("--ar",F.size[0]/F.size[1]); glow(view,s?thumb(s):F.scenes.map(thumb).find(Boolean)); if(rolling&&(!film||viewer!==media)) still(); viewer=media;
  put($("#vtabs"),edit?"":boardBar());
  wearLook(view,!film||quick); put($("#screen"),media); put($("#cap"),note); paintTrim(s,s&&!film&&!cards&&s.state!=="new"&&!(next(s)&&!old)&&t);
  if(quick) show(); else if(film&&!rolling){const v=finished(); if(v&&!v.seeking&&Math.abs(v.currentTime-T)>.05) v.currentTime=T;}
  put($("#shown"),one); if(cards){paintBoard(); if(!was&&boardTop) $(".board").scrollTop=boardTop;}
  seeZone();
}
const LINK=on=>`<svg width="22" height="14" viewBox="0 0 22 14" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="1" y="2" width="9" height="10" rx="5"/><rect x="12" y="2" width="9" height="10" rx="5"/>${on?`<path d="M7 7h8"/>`:""}</svg>`;
const heard=s=>brings(s)?"Its own sound":s.sound||s.visual;
const score=q=>q?`<span class="${q.match>=70?"good":q.match>=F.settings.qc_threshold?"mid":"low"}">${q.match}%</span>`:`<span class="dust" title="The picture was not checked">–</span>`;
// On a phone the selected scene opens in a sheet over the lower part of the page: its picture, what we see, the button that makes it, and the rest under More.
const slim=matchMedia("(max-width:700px)"), onSheet=()=>slim.matches&&!!scene()&&!heldTone();
let sheetMore=false;                 // the rest of the sheet is open
slim.addEventListener("change",()=>{if(page==="film"&&F){paint(); paintFields();}});
function paintInfo(){ // the selected scene's takes and actions
  const s=scene(), run=busy()?" disabled":"", x=heldTone(), sheet=onSheet(); $("#side").classList.toggle("ofscene",sheet); if(!sheet) put($("#more"),""); if(x) return put($("#info"),toneInfo(x)); const b=heldBlock(); if(b) return put($("#info"),blockInfo(b)); if(!s) return put($("#info"),`<div class="shead"><h2>${F.mode==="edit"?"Project":"Film"}</h2></div><div class="rail" role="group" aria-label="Film settings">${PANELS.filter(([v])=>v!=="story"||F.mode!=="edit").map(([v,pic,n])=>`<button data-act="panel" data-v="${v}" data-k="p${v}" aria-pressed="${panel===v}">${icon(pic)}${n}</button>`).join("")}</div>`);
  const tool=(act,pic,name,hint,more="")=>`<button class="tool" data-act="${act}" data-k="${act}"${run} title="${hint}"${more}>${icon(pic)}${name}</button>`;
  const edit=F.mode==="edit", i=F.scenes.indexOf(s), t=current(s), chained=i&&s.continues, q=t?.qc, done=s.state!=="new", pic=next(s), seen=pic&&!old, after=F.scenes[i+1]?.continues&&F.scenes[i+1].take!==null&&F.scenes[i+1];
  let h=sheet?"":`<div class="shead"><h2>${clipName(i)}</h2>
    <button class="quiet icon" data-act="left" data-k="left" title="Move earlier" aria-label="Move earlier"${i&&!run?"":" disabled"}>${icon("left")}</button><button class="quiet icon" data-act="right" data-k="right" title="Move later" aria-label="Move later"${i<F.scenes.length-1&&!run?"":" disabled"}>${icon("right")}</button>
    <button class="quiet icon" data-act="moveto" data-k="moveto" title="Move to…" aria-label="Move to…"${F.scenes.length>1&&!run?"":" disabled"}>${icon("join")}</button>
    <button class="quiet icon" data-act="copy" data-k="copy" title="Duplicate" aria-label="Duplicate"${run}>${icon("copy")}</button><button class="quiet icon" data-act="drop" data-k="drop" title="Delete" aria-label="Delete"${run}>${icon("trash")}</button>${onBoard()?`<button class="quiet icon" data-act="pick" data-id="" data-k="unpick" title="Settings of the whole film (Esc)" aria-label="Settings of the whole film">${icon("x")}</button>`:""}</div>`;
  if(s.takes.length>(edit?1:0)) h+=`<div class="takes" role="group" aria-label="Takes">`+s.takes.map((x,n)=>`<button class="take" data-act="take" data-n="${n}" data-k="t${n}" aria-pressed="${n===s.take&&!seen}"${run} title="${x.size+""===F.size+""?esc(x.changed||"Use this take in the film"):"Rendered in another format"}"><img src="${url(x.thumb)}" alt=""><span>${x.changed?"Changed":x.better?"Improved":x.source?"Yours":`Take ${n+1} ${score(x.qc)}`}</span></button>`).join("")
    +(pic?`<button class="take" data-act="next" data-k="next" aria-pressed="${seen}" title="The picture for the next take"><img src="${url(pic)}" alt=""><span>Next</span></button>`:"")+`</div>`;
  if(s.state==="stale"&&!s.photo) h+=`<div class="note warn">You changed this scene after take ${s.take+1}. Updating the film renders it again.<br><button data-act="keep" data-k="keep"${run}>Keep this take</button></div>`;
  if(done&&t?.small&&!pic) h+=`<div class="note warn">The lips do not move in this take: the speaker is too small in the picture. For moving lips choose a closer shot, such as Medium or Close-up.</div>`;
  if(s.broken) h+=`<div class="note bad">${ends(t)[0]?`The start of this take is left out, so it does not go on from scene ${i}`:`Scene ${i} has changed`}, so there is a jump where this scene starts.<br><button data-act="rest" data-k="rest"${run}>${F.scenes[i+1]?.continues?"Redo from here to the end of the shot":"Redo this scene"}</button>${F.scenes[i-1].meets?`<button data-act="meet" data-k="meet"${run} title="A new take of scene ${i} that ends on the first picture of this one, which stays">Redo scene ${i} to end here</button>`:""}</div>`;
  if(done&&q&&(q.match<70||(q.issues&&!/^none\b/i.test(q.issues)))) h+=`<div class="note ${q.match<F.settings.qc_threshold?"bad":""}"><b>${q.match}% match.</b> ${esc(/^none\b/i.test(q.issues)?q.depicts:q.issues||q.depicts)}</div>`;
  if(s.strangers?.length) h+=`<div class="note">${esc(s.strangers.join(" and "))} may look like somebody else in this picture. A new picture often helps, or a photo with the face large and in even light.</div>`;
  if(done&&!pic) for(const x of differs(s)) h+=`<div class="note warn"><b>${esc(cap(x.name))} looks different here</b> than in the other scenes: ${esc(x.clash)}.<br><button data-act="fine" data-k="fine"${run}>It is fine like this</button><button data-act="looks" data-k="looks">Compare the scenes</button></div>`;
  if(todo(s).length) h+=`<ul class="notes">${todo(s).map(n=>noteRow(n,true)).join("")}</ul>`;
  const main=(act,name,on,hint="")=>`<button class="wide${on?" primary":""}" data-act="${act}" data-k="${act}"${run} title="${hint}">${icon(done&&!pic?"redo":"motion")}${name}</button>`;
  const ai=edit&&(s.photo||t?.source); const told=(h.match(/class="note/g)||[]).length; h+=captionButton(s,run)+betterPanel(s,run); if(tidyAble(s)) h+=`<button class="wide" data-act="tidy" data-k="tidy"${run||(thinking?" disabled":"")} title="Slate Studio listens and shows what it found; nothing is cut before you say so">${icon("cut")}Take out breaths and pauses</button>`;
  if(ai) h+=`<button class="wide fold" data-act="aitools" data-k="aitools" aria-expanded="${aiOpen}">${icon("spark")}Change it with AI</button>`;
  const make=ai&&!aiOpen||s.photo?"":pic?main("animate","Render with this picture",true):done?main("retake",t.source&&!t.changed?"Make an AI version":"New take",s.state==="stale"||(q&&q.match<F.settings.qc_threshold),chained?s.meets?"New movement between the scene before and the scene after":"New movement from the last frame of the previous scene":s.own?"New movement from your picture":"A new picture and new movement")
    :main("animate",t?.source?"Make an AI version":"Render this scene");
  if(sheet) h+=`<div class="do">${tool("left","left","Move earlier","",i?"":" disabled")}${tool("right","right","Move later","",i<F.scenes.length-1?"":" disabled")}${tool("moveto","join","Move to…","",F.scenes.length>1?"":" disabled")}${tool("copy","copy","Duplicate","")}${tool("drop","trash","Delete","")}</div>`;
  if(!ai||aiOpen) h+=`<div class="do">`+(sheet?"":make)
    +(!pic&&done&&!chained&&!s.own&&!s.photo&&!t.source?tool("animate","motion","New motion","Keep the first picture, only the movement changes"):"")
    +tool("image","picture",s.image||done?"New picture":"Draw picture","Only draw a new first picture; quick")+tool("upload","upload","Use my file","Start from your own picture, or use your own video",` data-use="picture"`)
    +(s.own&&!(t?.source&&s.image===t.image)?tool("disown","x","Remove mine","Remove your picture from this scene"):"")
    +(thumb(s)&&!chained&&!t?.source&&can("references")?tool("retouch","pen","Change picture","Say what should be different; the rest stays"):"")
    +(s.image&&!chained&&!t?.source&&can("references")?tool("paintscene","brush","Paint over a part","Only what you paint over is drawn anew"):"")
    +(done&&!pic&&!s.photo?tool("change","look","Change video","Another look, light or person; the movement stays"):"")
    +(done&&!pic&&after&&!s.broken?tool("rest","join","Redo the shot from here","This scene and those that go on from it, one after the other"):"")
    +tool("rewrite","spark","Ask the writer","Say what should be different in this scene; the writer changes the words")+tool("between","plus","Add scene after","The writer adds a scene that fits between this one and the next")+`</div>`;
  const ending=!after||!done?"":s.meets?`Scene ${i+2} goes on from this one: a new take ends on its first picture, so that the two still fit.`:after.state!=="ok"||s.photo||t.source?"":`Scene ${i+2} goes on from this one. A new take ${s.talks?"in which the lips move cannot end on its first picture":s.follow?"that follows your video cannot end on its first picture":"ends the way you chose"}, so scene ${i+2} has to be made again after it.`;
  if(chained||ending) h+=`<p class="note small">${[chained?`One shot with scene ${i}: it starts from that scene's last frame. A picture of its own turns it into a cut.`:"",ending].filter(Boolean).join("<br>")}</p>`;
  h+=`<div class="seg" role="group" aria-label="Scene settings">${sidesOf(s).map(([v,n])=>`<button data-act="side" data-v="${v}" data-k="s${v}" aria-pressed="${sideOf(s)===v}">${n}</button>`).join("")}</div>`;
  if(!sheet) return put($("#info"),h); const small=thumb(s), says=flag(s);
  put($("#info"),`<div class="shead">${small?`<img src="${url(small)}" alt="">`:`<span class="nopic">${icon("picture")}</span>`}<h2>${clipName(i)}${says?`<small>${says}</small>`:""}</h2><button class="quiet icon" data-act="pick" data-id="" data-k="sheetshut" title="Close" aria-label="Close">${icon("x")}</button></div>`);
  put($("#more"),`<div class="do">${make}<button class="wide quiet" data-act="scenemore" data-k="scenemore" aria-expanded="${sheetMore}">${icon("more")}${sheetMore?"Less":`More${told?`, ${told} note${told>1?"s":""}`:""}`}</button></div>${sheetMore?h:""}`);
}
let aiOpen=false;                    // the AI tools for a clip of the user's own
function pick(id){ // in the Edit room the viewer stays on the film
  const was=sel, back=!id&&was&&slim.matches&&$("#side").contains(document.activeElement); if(!id) sheetMore=false;
  sel=id||null; tone=block=null; old=false; also.clear(); watching=F.mode==="edit"; if(sel&&!watching) T=starts()[F.scenes.indexOf(scene())]; paint(); paintFields(); $("#side").scrollTop=0; document.querySelector(`#strip [data-k="${sel||"whole"}"]`)?.scrollIntoView({block:"nearest",inline:"nearest"}); if(sel&&onBoard()) showCard(sel);
  if(back) (onBoard()?cardOf(was):$(`#strip [data-k="${was}"]`))?.focus({preventScroll:true});}  // the sheet is closed

// ---- saving: one request at a time; what the server derives is merged back, what you type is not touched ----
let pending=false, saving=null, saveTimer=0;
const ONCE=["tune","back","unown","unsaid","keep","fine","fits","drop","unend","unlead","noise","spoken"];  // said once, with the change itself. back: the names of files that undo wants again
function dirty(){pending=true; clearTimeout(saveTimer); saveTimer=setTimeout(()=>settle().catch(oops),600);}
async function settle(){while(saving||pending) await (saving||flush());}
function flush(){
  const f=F; pending=false; clearTimeout(saveTimer);
  // files are named only when removed: a tab left open must not remove a newer one
  const sent={rev:f.rev,title:f.title,style:f.style,synopsis:f.synopsis,settings:f.settings,tune:f.tune,
    cast:f.cast.map(c=>({id:c.id,kind:c.kind,name:c.name,look:c.look,manner:c.manner,voice:c.voice,speed:c.speed,own:c.unown?false:c.back?.own,sample:c.unsaid?false:c.back?.sample})),
    scenes:f.scenes.map(s=>({...words(s),id:s.id,like:s.like,seconds:+s.seconds||5,continues:s.continues,take:s.take,keep:s.keep,fine:s.fine,fits:s.fits,own:s.drop?false:s.back?.own,end_own:s.unend?false:s.back?.end_own,follow:s.unlead?false:s.back?.follow,recording:s.recording===false?false:s.back?.recording,mute:s.mute,speech:s.speech,closer:s.closer||0,trims:trims(s),noise:s.noise,spoken:s.spoken})),
    sounds:f.sounds.map(({id,like,at,from,len,vol,talk,fade,fade_in,fade_out})=>({id,like,at,from,len,vol,talk,fade,fade_in:fade_in??null,fade_out:fade_out??null}))};
  for(const k of ["song","narrator","logo"]) if(f[k]===false) sent[k]=false; else if(f.back?.[k]) sent[k]=f.back[k];
  if(f.again) sent.narrator=f.again;  // undone
  const once=[f,...f.cast,...f.scenes].map(o=>{const was={}; for(const k of ONCE) if(k in o){was[k]=o[k]; delete o[k];} return [o,was];});
  return saving=api("/film/"+f.fid,sent).then(v=>{
    if(f.again===sent.narrator) delete f.again;
    for(const k of ["rev","file","built","status","size","change_time","estimate","error","failed","job","song","narrator","narrator_file","teller","logo","subtitles","tunes","references","exports","music","post","cover","review","same"]) if(f[k]!==false||sent[k]===false||!["song","narrator","logo"].includes(k)) f[k]=v[k];  // taken out since then: that is still to be sent
    v.cast.forEach(n=>{const c=f.cast.find(x=>x.id===n.id); if(c) for(const k of ["image","own","sample","base"]) c[k]=n[k];});
    v.scenes.forEach((n,i)=>{const s=f.scenes.find(x=>x.id===n.id); if(!s) return; delete s.like;
      if(s.take===sent.scenes[i].take) s.take=n.take;
      const cut=trims(s), moved=cut+""!==sent.scenes[i].trims+"";  // trimmed again since then
      for(const k of ["takes","stale","state","broken","meets","lost","image","own","end","end_own","follow","line","effect","air","talks","still","recording","whole","acted","films","written"]) if(k!=="recording"||s[k]!==false||sent.scenes[i][k]===false) s[k]=n[k];
      if(moved) setTrims(s,cut);});
    if(!pending&&!grab?.on) f.sounds=v.sounds;
    drawn++; if(F===f){if(!pending) ahead=false; paint(); samples(); showGets();}
  },async e=>{
    if(!e.status||e.status===409) for(const [o,was] of once) Object.assign(o,{...was,...o});
    if(!e.status) pending=true;  // no answer: keep it and send it again on reconnect
    else if(e.status===409&&F===f&&await catchUp(true).catch(()=>false)&&!busy()) Object.assign(e,{act:"undo",label:"Use mine instead"});
    throw e;}).finally(()=>saving=null);
}
// The same film is open in another window or on a phone, and was changed there: show the newest. What was here is one step of undo.
async function catchUp(mine=false){
  const f=F, here=()=>page==="film"&&F===f&&location.hash==="#/film/"+f.fid&&(mine||!pending&&!saving&&!leaping&&!busy()&&!$("#dialog").open); if(!f||!here()) return false;
  const v=await api("/film/"+f.fid); if(!here()||!mine&&v.rev===f.rev&&v.status===f.status&&v.file===f.file) return false;
  if(v.rev!==f.rev){snap(); if(!mine) toast("This film was changed in another window or on another device. Here is the newest version.");}
  pending=false; clearTimeout(saveTimer); F=v; $("#title").value=v.title; if(!scene()) sel=null; also.clear(); rewritten.clear(); old=ahead=false; drawn++; paint(); paintFields(); poll(); return true;
}
// back at this window: something may have been made, changed or deleted in another one
let lookedAt=0;
for(const [on,when] of [[window,"focus"],[document,"visibilitychange"]]) on.addEventListener(when,()=>{
  if(document.hidden||!O||Date.now()-lookedAt<1000) return; lookedAt=Date.now();  // both events come together
  if(page==="film") catchUp().catch(()=>{}); else if(!$("#dialog").open) repaint();
});
// ---- undo: a removed scene stays on the server with its takes, so sending an older list brings it back ----
let past=[], future=[];
const asnow=()=>JSON.stringify({title:F.title,synopsis:F.synopsis,scenes:F.scenes,sounds:F.sounds,settings:F.settings,cast:F.cast,style:F.style,narrator:F.narrator,narrator_file:F.narrator_file,song:F.song,logo:F.logo,tunes:F.tunes});
const stepped=was=>{past.push(was); past=past.slice(-60); future=[]; if($("#toast [data-act=undo]")) $("#toast").hidden=true;}, snap=()=>stepped(asnow()), forget=()=>{past=[]; future=[];};
const turned=v=>{if(v.was) stepped(JSON.stringify({at:v.was}));};  // the server changed the film here (a file, a brand, a new take) and knows how it was
const undo=()=>step(past,future), redo=()=>step(future,past);
let leaping=false;
async function leap(from,to){
  const f=F, at=from.pop(); let same=false; leaping=true;
  try{await settle(); const now=asnow(), v=await api(`/film/${f.fid}/back`,{to:JSON.parse(at).at}); if(page!=="film"||F!==f) return;
    to.push(JSON.stringify({at:v.was})); F=v; same=asnow()===now; if(!scene()) sel=null; also.clear(); rewritten.clear(); $("#toast").hidden=true; old=ahead=false; drawn++; paint(); paintFields();
  }catch(e){if(F===f) e.status===410?from.length=0:from.push(at); oops(e);}finally{leaping=false; if(page==="film") paintTools();}
  if(same) step(from,to);  // a render that only added something is no step: what it made stays
}
// Files of the user's own that are in a film, a person or a scene: [what the server calls it, its name now, how to say that it is taken out]
const FILES={film:[["song",f=>f.song,f=>{f.song=false;}],["logo",f=>f.logo?.image,f=>{f.logo=false;}]],
  cast:[["own",c=>c.own&&!c.unown&&c.image,c=>{c.unown=true;}],["sample",c=>c.sample?.wav,c=>{c.unsaid=true;}]],
  scenes:[["own",s=>s.own&&!s.drop&&s.image,s=>{s.drop=true;}],["end_own",s=>s.end_own&&s.end,s=>{s.unend=true;}],["follow",s=>s.follow?.clip,s=>{s.unlead=true;}],["recording",s=>s.recording&&s.line?.wav,s=>{s.recording=false;}]]};
function fetchBack(kind,now,was){now.back={}; for(const [k,name,out] of FILES[kind]){const f=name(now); if(f) now.back[k]=f; else if(was&&name(was)) out(now);}}  // undo and redo: files have to come and go as well
let typedLast="", typedTime=0;
function typedStep(d){ // words typed without a long pause, or one drag of a slider, are one step to undo; to be called before F changes
  const at=JSON.stringify([sel,member,tone,d]); if(at!==typedLast||Date.now()-typedTime>1500||!past.length){snap(); paintTools();} typedLast=at; typedTime=Date.now();
}
function step(from,to){
  typedLast=""; const now=asnow(); while(from.at(-1)===now) from.pop();  // a field that got its old value back is no step
  if(busy()||leaping||!from.length) return paintTools(); if(JSON.parse(from.at(-1)).at) return leap(from,to); to.push(now); ahead=true; const had={...F}, spoke=F.narrator_file, tune=f=>f.tunes.find(t=>t.used)?.wav; delete F.again; Object.assign(F,JSON.parse(from.pop()));
  fetchBack("film",F,had); for(const kind of ["cast","scenes"]) for(const x of F[kind]) fetchBack(kind,x,had[kind].find(y=>y.id===x.id));
  if(tune(F)!==tune(had)) F.tune=tune(F); rechoose(had);
  if(spoke!==F.narrator_file){if(F.narrator_file) F.again=F.narrator_file; else F.narrator=false;}
  $("#title").value=F.title; if(!scene()) sel=null; also.clear(); rewritten.clear(); $("#toast").hidden=true; paint(); paintFields(); dirty();
}
function change(fn){snap(); const was=anchors(); fn(); carryTones(was); ahead=true; paint(); paintFields(); dirty();}

// ---- rendering ----
let stopping=false, goal="";
const DONE={write:"The storyboard is ready.",image:"The picture is ready.",stills:"The pictures are ready.",cast:"The pictures of the cast are ready.",end:"The last picture is ready.",retouch:"The picture is changed.",change:"The video is changed. The take from before is still there.",voice:"This is how it sounds.",sound:"This is how it sounds.",score:"The new music is ready. Listen to it under Versions.",unbetter:"Your own clip is back.",hear:"The captions are written. Correct a word with “Correct the captions” on a clip; they are drawn when the film is finished.",improve:"The clip is ready. Play it to see and hear the difference; Undo brings back what was.",speed:"The clip has its new speed.",fit:"The clip sits differently in the frame now.",export:"Your files are ready.",alike:"The scenes that look different are marked. Update the film to make them again."};
const odd=()=>F.scenes.map((s,i)=>differs(s).length?i+1:0).filter(Boolean);  // the numbers of the scenes in which something looks different
const compared=()=>odd().length?`Something looks different in ${inScenes(odd())}.`:F.same?.things.length?"Everyone and everything looks the same.":"Nobody and nothing is seen clearly in two scenes.";
async function render(what,id="",text="",who=[]){
  const recut=what==="speed"||what==="fit";
  try{await settle(); const v=await api(`/film/${F.fid}/render`,{what,scene:id,text,who}); turned(v); rewritten.clear(); stopping=false; goal=what; old=false; F=v; if(what==="film"||what==="stills"){still(); sel=null; also.clear(); board=F.mode!=="edit"; watching=!board;} else if(sel&&!recut) watching=false; ahead||=recut; paint(); paintFields(); poll();}
  catch(e){if(e.status===507) Object.assign(e,{act:"clearfilm",label:"Free up space"}); oops(e);}
}
function poll(){
  clearTimeout(pollTimer); if(page!=="film"||F.status!=="running") return;
  const id=F.fid;
  pollTimer=setTimeout(async()=>{
    try{const v=await api("/film/"+id); if(page!=="film"||F.fid!==id) return;
      const was=F.job, about=was?.scene; F=v; paint();
      if(F.status!=="running"){
        goal||=was?.what||""; stopping||=was?.step==="Stopping";  // started or stopped in another window, or before a reload
        if(goal==="film"&&!v.error&&!stopping&&!(onBoard()&&sel)){board=false; if(!sel) T=0; paint();}
        paintFields(); if(!DONE[goal]) $(":is(#info,#more) [aria-pressed=true]")?.scrollIntoView({block:"nearest",inline:"nearest"});  // the new take
        const jump=F.scenes.findIndex(s=>s.broken)+1, done=goal==="same"?compared():DONE[goal]?DONE[goal]:goal==="film"||!goal?"Your film is ready.":F.file?"The new take is in the film.":"The new take is ready.";
        if(!v.error) stopping?toast("Stopped. Everything finished so far is kept."):goal==="export"?toast(done,"exports","Open"):jump?toast(`${done} Scene ${jump} no longer starts where scene ${jump-1} ends.`,"repair","Redo it"):odd().length&&!DONE[goal]?toast(goal==="same"?done:`${done} ${compared()}`,"looks","Compare"):toast(done);
        const made={voice:"line",sound:"effect"}[goal], wav=made&&!v.error&&!stopping&&(heldBlock()?.scenes.includes(about)&&heldBlock().wav||F.scenes.find(s=>s.id===about)?.[made]?.wav); if(wav&&playing!==wav) hear(wav);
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
  const SAY={ready:"Ready",starting:"Starting",stopped:"Stopped",resting:"Ready, starts when needed",missing:"Not found",failed:"Does not start"}, up=e=>e&&["ready","starting"].includes(e.state);
  const row=(e,name,what)=>`<li>${light(e)}<div><b>${esc(e?.name||name)}</b> <span class="dust">${what}</span>${e?.error?`<pre class="err small">${esc(e.error)}</pre>`:""}</div><span class="small">${SAY[e?.state]||"Unknown"}</span></li>`;
  const matter=(title,text,button="")=>`<section><h3>${title}</h3><p class="dust">${text}</p>${button}</section>`;
  put($("#dialog"),`<div class="shead"><h2>Engines</h2><form method="dialog"><button class="icon quiet" data-k="close" aria-label="Close" autofocus>${icon("x")}</button></form></div><p class="dust">The programs that do the work. Slate Studio starts them itself, the voice only while somebody speaks. Stop them when you need the memory for something else; the next render starts what it needs.</p>
    <ul>${row(H?.engine,"ComfyUI","pictures, video, music and effects")}${row(H?.voice,"Speech","narration and dialogue")}${row(H?.writer,"Ollama","storyboards and picture checks")}</ul>
    ${H&&H.writer.state!=="ready"?`<p class="note small">Slate Studio does not start Ollama. Open it, or install it from <a href="https://ollama.com/download" target="_blank" rel="noopener noreferrer">ollama.com</a>.</p>`:""}
    <div class="btnrow">${up(H?.engine)||up(H?.voice)?`<button type="button" data-act="engines" data-v="stop" data-k="engines">Stop engines</button>`:`<button type="button" data-act="engines" data-v="start" data-k="engines"${H?"":" disabled"}>Start engines</button>`}${FAR?"":`<button type="button" data-act="update" data-k="update"${H?"":" disabled"}>Update ComfyUI</button><a class="btn quiet" href="#/setup" data-k="setup">Setup and folders</a>`}</div>
    <div class="matters">${disk?matter("On your disk",`${disk.count?`${disk.count===1?"Your film takes":`Your ${disk.count} films take`} <b>${gb(disk.films)}</b>, everything else you made`:"What you made takes"} <b>${gb(disk.other)}</b>. ${gb(disk.free)} are free.${disk.deleted?` What you deleted takes <b>${gb(disk.deleted)}</b> until it is gone for good.`:""}`,`<div class="btnrow">${disk.deleted?`<button type="button" data-act="trash" data-k="trash">${icon("trash")}Recently deleted</button>`:""}<button type="button" data-act="freeup" data-k="freeup">Free up space</button>${FAR?"":`<button type="button" data-act="seefilmsat" data-k="seefilmsat">Put them on another disk</button>`}</div>`):""}${tellMatter(matter)}${H?matter("Something does not work?","A report says what Slate Studio knows about it, for you or for somebody who helps you.",`<button type="button" data-act="report" data-k="report">${icon("help")}Make a report</button>`)
      +(FAR?"":matter("Done for now?","This ends Slate Studio and its engines, and closes the window they run in. Downloads go on the next time.",`<button type="button" data-act="quit" data-k="quit">Shut down Slate Studio</button>`)):""}</div>`);
}

// ================= events =================
const together=(...parts)=>parts.reduce((all,p)=>{for(const k in p){if(k in all) throw new Error(`Two buttons are called ${k}`); all[k]=p[k];} return all;},{});
const acts=together(finishActs,craftActs,brushActs,panelActs,mentionActs,getsActs,homeActs,worksActs,keptActs,quickActs,logoActs,posterActs,brandActs,solidActs,dubActs,flowActs,libraryActs,lookActs,trimActs,toneActs,channelActs,timelineActs,boardActs,insertActs,stretchActs,tidyActs,betterActs,captionActs,writerActs,presetActs,namesActs,pictureActs,castActs,scriptActs,exportActs,reviewActs,postActs,fileActs,parcelActs,stageActs,tellActs,trashActs,paintActs,{
  skip:intoPage, tryagain:()=>route(), example:b=>{DRAFT.synopsis=b.textContent.trim(); paintBrief(); $("#synopsis").focus();}, 
  penstop:b=>{b.disabled=true; if(pen) api("/cancel/"+pen,{}).catch(oops);},
  blank:()=>DRAFT.mode==="edit"?startEdit([]):newFilm(true),
  pick:b=>pick(b.dataset.id), film:()=>render("film"), stills:()=>render("stills"),
  rest:()=>render("rest",sel), meet:()=>{const s=F.scenes[F.scenes.indexOf(scene())-1]; pick(s.id); render("animate",s.id);}, repair:()=>{const s=F.scenes.find(s=>s.broken); if(s){pick(s.id); render("rest",s.id);}},
  retake:()=>render("take",sel), animate:()=>render("animate",sel), image:()=>render("image",sel), upload:b=>choose(b.dataset.use,b.dataset.id),
  unuse:b=>{const u=b.dataset.use; change(()=>{if(u==="recording") scene().recording=false; else F[{music:"song",logo:"logo"}[u]]=false;});},
  briefmore:()=>{briefMore=!briefMore; $("#extras").hidden=!briefMore; $("[data-act=briefmore]").setAttribute("aria-expanded",briefMore);},
  stop:async()=>{stopping=true; paint(); try{if(!await stopJob(F.fid)){stopping=false; paint();}}catch(e){stopping=false; paint(); oops(e);}},
  link:b=>{const find=()=>F.scenes.find(s=>s.id===b.dataset.id), s=find(); if(joint(s)) chooser("enter",s.enter,v=>change(()=>{find().enter=v;})); else change(()=>{s.continues=!s.continues;});},
  take:b=>{const n=+b.dataset.n; old=true; watching=false; n===scene().take?paint():change(()=>{scene().take=n;});}, next:()=>{old=watching=false; paint();}, keep:()=>change(()=>{scene().keep=true;}), fine:()=>change(()=>{scene().fine=true;}), looks:()=>{board=false; panel="cast"; pick(null); $("#looks")?.scrollIntoView({block:"start"});}, disown:()=>change(()=>{scene().drop=true;}),
  hush:async()=>{try{await api("/film/"+F.fid,{error:null}); F.error=F.interrupted=null; paint();}catch(e){oops(e);}},
  goon:()=>{const [at,b]=F.interrupted.again; return at==="render"?render(b.what,b.scene,b.text,b.who):at==="improve/apply"?betterDo(b.scene,b.kinds,b.strength):startExport(at,b);},
  undo:()=>undo(), aitools:()=>{aiOpen=!aiOpen; paintInfo();}, scenemore:()=>{sheetMore=!sheetMore; paintInfo(); $("#fields").hidden=!sheetMore;},
  add:()=>{change(()=>{const c=blankScene({}); F.scenes.push(c); sel=c.id; also.clear(); watching=false;}); if(onBoard()) showCard(sel); $("#side textarea").focus();},
  printboard:printBoard, panel:b=>{panel=b.dataset.v; sel||block?pick(null):(paintInfo(),paintFields());},
  fmt:b=>{const v=b.dataset.v; if(page==="quick") return pickShape(b.form,v); if(page==="films"){DRAFT.settings.fmt=v; paintBrief();} else{F.settings.fmt=v; dirty(); paintFields();} $(`.shapes [data-k="${v}"]`).focus();},
  words:b=>{side="sound"; sheetMore=true; pick(b.dataset.id); if(onSheet()) $("#fields").scrollIntoView();}, hears:b=>{side="sound"; sheetMore=true; pick(b.dataset.id); $("#fields [data-f=sound]")?.focus();},
  settings,
  shut:()=>$("#dialog").close(),
  reload:async()=>{try{if(F) await settle();}catch(e){return oops(e);} location.reload();},
  anew:async()=>{try{H=await api("/setup/restart",{});}catch(e){oops(e);} health();},
  quit:async b=>{b.disabled=true; try{if(page==="film") await settle(); await api("/quit",{}); $("#dialog").close(); setTimeout(health,2500);}catch(e){oops(e); b.disabled=false;}},
  engines:async b=>{b.disabled=true; try{H=await api("/engines/"+b.dataset.v,{});}catch(e){oops(e);} health();},
  update:async()=>{if(!await ask("Update ComfyUI?","It stops, is updated and starts again. You cannot render for a few minutes.","Update")) return;
    try{const j=await api("/update",{}); toast("The update has started."); await jobDone(j); toast("ComfyUI is up to date and starts again.");}catch(e){oops(e);} health();},
});
const newId=()=>[...crypto.getRandomValues(new Uint8Array(3))].map(b=>b.toString(16).padStart(2,"0")).join("");
// everything the user says about a scene; its files and takes are the server's
const WORDS={wears:{},reworded:{},off:[],visual:"",action:"",motion:"static",narration:"",how:"",replies:[],music_mood:"",sound:"",shot:"",angle:"",lens:"",light:"",enter:"",enter_sec:.6,blocking:"",ending:"",speaker:"",lips:false,photo:false,cast:[],stage:[],stage_end:[],vol:100,fit:"",text:"",text_at:"bottom",text_size:"medium",imgmodel:"",vidmodel:""};
const words=s=>Object.fromEntries(Object.keys(WORDS).map(k=>[k,structuredClone(s[k])]));
const blankScene=f=>({...words(WORDS),seconds:5,continues:false,...f,id:newId(),takes:[],take:null,stale:false,state:"new",broken:false,meets:false,image:null,own:false,end:null,end_own:false,follow:null,line:null,effect:null});

document.addEventListener("click",e=>{const b=e.target.closest("[data-act]"); if(b&&!b.disabled) acts[b.dataset.act](b,e);});
document.addEventListener("submit",e=>{if(e.target.method==="dialog") return; e.preventDefault(); ({getsform:()=>reword($("#getsform").dataset.gets,$("#getsword").value),brief:()=>newFilm(false),quick:quickGo,dubform:dubGo,flowadd:flowAdd,flowform:flowGo,find:()=>find(),keys:saveKeys,unlock:saveKeys,places:savePlaces,filmsto:moveFilms,entry:saveEntry,pageform:usePage,siteform:useSite,helpform:askSlate,namesform:keepNames})[e.target.id](e.target);});
document.addEventListener("input",e=>{
  if(e.target.dataset.trim) return trimmed(+e.target.dataset.trim,+e.target.value);
  const el=e.target, d=el.dataset, v=el.type==="checkbox"?el.checked:el.type==="number"||el.type==="range"||el.type==="radio"||d.d==="fps"?+el.value:el.value;
  if(d.dub) return dubTyped(el);
  if(el.name==="how") return formManners(el.form);
  if(d.f||d.c) document.querySelectorAll(`[data-with="${d.f||d.c}"]`).forEach(b=>b.disabled=!String(v).trim());  // buttons that need these words
  if(el.type==="range") el.previousElementSibling.textContent=v+d.unit;
  if(d.g||d.c||d.a||d.f||d.s||d.y) typedStep(d);
  if(d.d){if(d.d in DRAFT){DRAFT[d.d]=v; scriptRead(); if(d.d==="scenes") $("#roughly").textContent=roughly(); if(d.d==="brand"){const s=$("[data-d=voice]"); s.innerHTML=voices(s.value);}} else DRAFT.settings[d.d]=v;}
  else if(d.q) Q[d.q]=v;
  else if(d.g){F[d.g]=v; dirty();}
  else if(d.l) typedEntry(d.l,v);
  else if(d.o) logoTyped(d.o,v,el);
  else if(d.b) posterTyped(d.b,v,el);
  else if(d.r) brandTyped(d.r,v,el);
  else if(d.y) toneTyped(d.y,v,el);
  else if(d.t) stageTyped(d.t,v);
  else if(d.v==="say") voxText=v; else if(d.v==="own") VOX.own=v;
  else if(d.c){const c=F.cast.find(c=>c.id===member); if(d.c==="name") readNames(); c[d.c]=v; dirty(); if(d.c==="name"){$(".member.open .row b").textContent=nameless(c); paintStrip();}}
  else if(d.a){const s=scene(); s.replies[+d.n][d.a]=v; if(d.a==="speaker"&&v&&!s.cast.includes(v)) s.cast.push(v); hearable(s); paintStrip(); paintView(); dirty();}
  else if(d.w) change(()=>{const s=scene(); s.wears={...s.wears,[d.w]:v}; if(!v) delete s.wears[d.w];});
  else if(d.f){const s=scene(); if(NAMED_IN.includes(d.f)) readNames(); s[d.f]=v; if(d.f==="narration"){hearable(s); put($("#saysit"),saysIt(s));} if(d.f==="photo"){paced(s,+s.seconds||5); ahead=true; paintInfo();} else if(d.f==="seconds"&&v){paced(s,v); ahead=true;} else if(d.f==="text"||d.f==="vol"||d.f==="enter_sec"||d.f==="closer") ahead=true; paintStrip(); paintView(); dirty(); if(d.f==="continues"||d.f==="mute"||d.f==="photo"){paintFields(); $(`[data-f=${d.f}]`).focus();}}
  else if(d.s==="remix"||d.s==="lora_weight"){F.settings[d.s]=+v; dirty(); paintFields(); $(`[data-s=${d.s}]`).focus();}
  else if(d.s){if(el.type==="number"&&(!el.value&&!d.auto||!el.checkValidity())) return; F.settings[d.s]=v; dirty(); if(el.type==="checkbox"||d.s==="lora"||d.s==="told_by"||d.s==="upscale"){paintFields(); $(`[data-s="${d.s}"]`).focus();}}
});
document.addEventListener("change",e=>{ // a number outside its limits goes to the nearest limit
  const el=e.target; if(el.type==="file"&&el.dataset.b) return el.files.length&&posterTook(el.dataset.b,el.files[0]); if(el.type==="file"&&el.dataset.r) return el.files.length&&brandTook(el.files[0]); if(el.id==="posephoto") return el.files.length&&poseTook(el); if(el.closest(".dropzone")) return showFile(el);
  if(el.name==="restyle"&&el.form.dataset.fits===el.form.elements.fmt.value) return fitShape(el.form);  // still the size that was found for the video
  if(el.dataset.dub) return dubLeft(el);
  if(el.type!=="number"||el.checkValidity()&&(el.value||el.dataset.auto)) return;
  el.value=el.value?Math.max(+el.min,Math.min(+el.max,el.step==="any"?+(+el.value).toFixed(2):Math.round(+el.value))):el.defaultValue; if(!el.checkValidity()) el.value=el.defaultValue;
  el.dispatchEvent(new Event("input",{bubbles:true}));
});
document.addEventListener("keydown",e=>{ // Ctrl+Enter presses the button that a form is about; the first one of a dialog would be Cancel or the cross. The keys of the film are in timeline.js
  const f=e.target.form; if(!(e.ctrlKey||e.metaKey)||e.key!=="Enter"||!f) return; e.preventDefault();
  const b=f.querySelector('button[value="yes"]')||f.querySelector("button.primary:not([type=button])")||f.method!=="dialog"&&[...f.querySelectorAll("button:not([type=button])")].at(-1)||f.querySelector("button.primary");
  if(b) b.click(); else f.requestSubmit?.();
});
// a video tile plays while the pointer is on it
for(const [name,on] of [["pointerover",true],["pointerout",false]]) document.addEventListener(name,e=>{
  const tile=e.target.closest?.(".tile"), v=tile?.querySelector(".pic video"); if(!v||tile.contains(e.relatedTarget)) return;
  if(on) v.play().catch(()=>{}); else{v.pause(); if(v.poster) v.load(); else v.currentTime=.5;}
});
// ---- the user's own files: from a file dialog, or dropped on the viewer or the timeline ----
const PHOTO=filesOf("image"), FILM=filesOf("video"), HEARD=filesOf("sound")+","+FILM;
const ACCEPT={image:PHOTO,end:PHOTO,follow:FILM,cast:PHOTO,picture:PHOTO+","+FILM,clips:PHOTO+","+HEARD,recording:HEARD,sound:HEARD,logo:PHOTO,music:HEARD,voice:HEARD};
document.addEventListener("error",e=>{if(e.target.matches?.('img[src^="blob:"],dialog.offer :is(video,audio),.pic video')) e.target.outerHTML=icon({VIDEO:"motion",AUDIO:"sound"}[e.target.tagName]||"picture");},true);  // a chosen file that only the server can open, as HEIC in most browsers
let use="", whose="";                // what the chosen file is for, and the cast member it belongs to
function choose(u,id=""){use=u; whose=id; const f=$("#file"); f.accept=ACCEPT[u]; f.multiple=u==="clips"||u==="sound"||u==="picture"&&!sel; f.click();}
async function upload(files,use,id="",at=-1){ // files: or {of, frame, name}, a picture of a scene that is there. at: a place in the film; there every file becomes a scene of its own. A sound: the second where it begins, the next one behind it
  if(!files.length||busy()) return;
  if(use==="voice"&&!await ask("Is this your voice?","Slate Studio copies the voice in this recording. Use your own voice, or one whose speaker agreed to it.","Yes, use it")) return;
  const fid=F.fid, to=use==="cast"||use==="voice"?id:at<0&&sel&&["picture","recording","end","follow"].includes(use)?sel:"", had=new Set(F.scenes.filter(s=>s.image).map(s=>s.id)), stood=anchors(), there=new Set(F.scenes.map(s=>s.id)); let v=null, n=0, was="";
  try{
    await settle(); sending.set(fid,files[0].of?"Freezing the picture…":"Adding your file…"); if(F.fid===fid){still(); paint(); paintFields();}
    for(const f of files){if(files.length>1){sending.set(fid,`Adding file ${n+1} of ${files.length}…`); paint();}
      const fd=new FormData(); if(f.of){fd.set("of",f.of); fd.set("frame",f.frame);} else fd.set("file",f); fd.set("use",use); if(to) fd.set("scene",to); if(at>=0) fd.set("at",use==="sound"?at:at+n); v=await api(`/film/${fid}/upload`,fd); was||=v.was; n++; if(use==="sound") at+=v.sounds.at(-1).sec;}
  }catch(e){oops(e);}
  sending.delete(fid); if(page!=="film"||F.fid!==fid) return;
  if(v){
    F=v; turned({was}); old=false; drawn++; const cut=cutIn(there); if(carryTones(stood)||cut) dirty();  // all the files together are one step
    const first=F.scenes.findIndex(s=>s.image&&!had.has(s.id));  // new, or empty before
    if(use==="sound") ahead=true; else if(at>=0){T=starts()[first<0?0:first]; if(F.mode==="edit"&&first>=0){sel=F.scenes[first].id; also.clear();}}
    if(F.mode==="edit"&&F.title==="Untitled"){F.title=files[0].name.replace(/\.\w+$/,"").slice(0,60); $("#title").value=F.title; dirty();}
  }
  paint(); paintFields(); poll(); if(at>=0) follow(true);
}
function dropped(files,e){ // a sound becomes the scene's narration or the film's music; pictures and videos go to the scene, or make scenes
  if(F.mode==="edit") return addClips(files); if(e&&onBoard()) pick(e.target.closest?.(".card")?.dataset.id);  // on the board the scene is the card under them, not the one that was chosen before
  if(isSound(files[0])) return upload([files[0]],sel?"recording":"music");
  upload(sel?[files[0]]:files.filter(f=>!isSound(f)),"picture");
}
$("#file").onchange=e=>{const files=[...e.target.files]; e.target.value=""; use==="clips"?addClips(files):use==="sound"?layTones(files):upload(files,use,whose);};
const undrop=()=>{document.querySelectorAll(".drop").forEach(x=>x.classList.remove("drop")); if(page==="film") mark(-1);};
document.addEventListener("dragover",e=>{
  if(e.target.matches?.("input[type=file]")||!e.dataTransfer.types.includes("Files")) return;  // the field takes the file itself
  e.preventDefault(); undrop();  // a file dropped beside the viewer must not replace the page
  if(page==="film"&&e.target.closest?.("#strip")){const to=e.target.closest(".score,.tones"); if(busy()) return; if(!to) mark(slot(e.clientX)); else{to.classList.add("drop"); const t=place2(e); if(t>=0) mark(0,t);}} else e.target.closest?.(".card,#screen,.droparea")?.classList.add("drop");
});
document.addEventListener("dragleave",e=>{if(!e.relatedTarget) undrop();});
function arrive(files,e){ // files that were dropped, or pasted: then without e
  const saved=files.find(isFilm), backup=files.find(isBackup); if(saved) return openFilm(saved); if(backup) return bringBack(backup);
  if(page==="film"){if(e?.target.closest?.("#strip")) addClips(files,slot(e.clientX),place2(e)); else if(!e||e.target.closest?.("#screen")) dropped(files,e);}
  else if(page==="films"){if(writing) return; DRAFT.mode==="edit"?startEdit(files):isScript(files[0])?scriptTake(files[0]):addPics(files.filter(f=>!isSound(f)));} else if(page==="flows") flowTake(files[0]); else if(["home","work","quick","library"].includes(page)) offer(files);
}
document.addEventListener("drop",e=>{
  undrop(); if(e.target.matches?.("input[type=file]")||!e.dataTransfer.files.length) return; e.preventDefault(); arrive([...e.dataTransfer.files],e);
});
document.addEventListener("paste",e=>{
  const c=e.clipboardData; if(!c?.files.length||c.types.includes("text/plain")) return;  // words from an office program bring a picture of themselves along
  const files=[...c.files].map(f=>f.name==="image.png"?new File([f],"Pasted picture.png",{type:f.type}):f), d=$("#dialog"), fits=el=>files.every(f=>el.accept.split(",").some(a=>a.endsWith("/*")?f.type.startsWith(a.slice(0,-1)):f.name.toLowerCase().endsWith(a)));
  const free=[...(d.open?d:app).querySelectorAll(".dropzone input")].filter(el=>el.checkVisibility()&&fits(el)&&(el.multiple||!el.files.length&&files.length===1)), to=free.includes(e.target)?e.target:free.length===1&&free[0];
  e.preventDefault(); if(!to) return d.open||arrive(files);
  const t=new DataTransfer(); for(const f of [...(to.multiple?to.files:[]),...files]) t.items.add(f); to.files=t.files; to.dispatchEvent(new Event("change",{bubbles:true}));
});
window.addEventListener("beforeunload",e=>{if(pending||saving){settle().catch(()=>{}); e.preventDefault();}});

// A page starts at its top; Back returns to where one was. On a phone the whole window scrolls, otherwise <main>.
const scrolledTo=y=>{const all=[app,document.scrollingElement]; if(y!==undefined) all.forEach(el=>{el.scrollTop=y;}); return Math.max(...all.map(el=>el.scrollTop));};
let scrollTimer=0; document.addEventListener("scroll",e=>{if(e.target===app||e.target===document){clearTimeout(scrollTimer); scrollTimer=setTimeout(()=>history.replaceState({y:scrolledTo()},""),150);}},true);
async function scrollBack(y){  // a list can arrive after its page, and not all of it stands there at first
  const at=location.hash, hand=new AbortController(); for(const k of ["wheel","touchstart","pointerdown","keydown"]) window.addEventListener(k,()=>hand.abort(),{capture:true,passive:true,signal:hand.signal});
  for(let n=0;n<100&&!hand.signal.aborted&&location.hash===at&&scrolledTo(y)<y;){const b=$("[data-act=showmore]"); if(b) grow(b); else{n++; await new Promise(r=>setTimeout(r,50));}}
  hand.abort();
}
async function route(){
  const y=history.state?.y||0; clearTimeout(scrollTimer);
  if(page==="film"&&(pending||saving)) try{await settle();}catch(e){oops(e); if(pending){location.hash="#/film/"+F.fid; return;}}  // stay: leaving would lose the edit
  if(untouched&&page==="film"&&!location.hash.endsWith(untouched.fid)) await leaveBlank();
  if(page==="dub"&&dubOpen()) try{await dubSave();}catch(e){oops(e); location.hash="#/make/dub/"+dub.id; return;}
  if(page==="quick") LEFT[Q.kind]=typedIn(); if(page==="flow") flowLeave();
  if(page==="brands"&&kit&&!await brandLeave()) return;
  clearTimeout(pollTimer); still(); document.body.classList.remove("infilm"); $("#slot").innerHTML=""; paintMenu();
  if(!O){page=""; app.innerHTML=`<p class="page dust">Starting…</p>`; return;}  // health() calls again when Slate answers
  const h=location.hash, m=h.match(/^#\/film\/([0-9a-f]{12})$/), [,make,id]=h.match(/^#\/make\/(\w+)(?:\/([0-9a-f]{12}))?$/)||[], room=ROOMS.find(r=>r.id===make);
  if(h==="#/quick") return location.replace("#/make/video");  // its old address
  scrolledTo(0); tilesUpTo=STRETCH;
  if(m) await filmPage(m[1]); else if(room) room.page?await room.page(id):room.mode?filmsPage(room.mode):roomPage(room,id); else if(h==="#/work") workPage(); else if(h==="#/library") libraryPage(); else if(h.startsWith("#/brands")) await brandsPage(h.slice(9)); else if(h==="#/models") modelsPage(); else if(h==="#/setup") setupPage(); else homePage();
  banner(); paintGather(); guideArrive(); if(y) scrollBack(y);
}
// With the keyboard, a new page starts at its own top and not behind the whole menu; a page that has put the focus somewhere keeps it. Its name is read out.
function intoPage(){app.setAttribute("aria-label",document.title.replace(" · Slate Studio","")); app.blur(); app.focus({preventScroll:true});}
window.addEventListener("hashchange",async()=>{$("#dialog").close(); await route(); const a=document.activeElement; if(a===document.body||a===app||a.closest(".menu,.top")) intoPage();});  // Back leaves the page, so its dialog goes too
window.addEventListener("load",()=>{route(); reconnect(); health(); watch();});  // models.js is there by then
