"use strict";
// Choosing by example: what a shot, a light or a camera move looks like, and what a voice sounds like.
// The files in examples/ are made with Slate itself, from the words the models get (config.py).
const CHOICES={ // field of a scene -> its list in /options, name, question, what an empty value means
  shot:{list:"shots",icon:"frame",name:"Shot size",ask:"How much do we see?",none:"Automatic"},
  angle:{list:"angles",icon:"camera",name:"Camera angle",ask:"Where does the camera stand?",none:"Automatic"},
  lens:{list:"lenses",icon:"lens",name:"Lens",ask:"Which lens?",none:"Automatic"},
  light:{list:"lights",icon:"sun",name:"Light",ask:"What light is it in?",none:"Automatic"},
  motion:{list:"cameras",icon:"motion",name:"Camera move",ask:"How does the camera move?",clip:true},
  enter:{list:"transitions",icon:"cut",name:"Starts with",ask:"How should it begin?",none:"A cut",clip:true},
  look:{list:"looks",icon:"look",name:"Look",ask:"What should it look like?",none:"Automatic"},
};
const WHY={
  shot:{"extreme wide":"The place is the story; people are tiny","wide":"The person and where they are","full":"Head to feet: posture and clothes","medium":"From the waist up: the usual shot for talking","close-up":"The face: what someone feels",
    "extreme close-up":"One detail fills the picture","over the shoulder":"Two people talking, seen past one of them","two shot":"Both people in one picture","point of view":"What the character sees","insert":"A thing that matters: a key, a letter, your product"},
  angle:{"eye level":"Neutral, as if you stood there","low":"Looking up: strong, heroic","high":"Looking down: small, vulnerable","overhead":"Straight down, like a map","ground":"From the floor: fast and close","dutch":"Tilted: something is wrong",
    "profile":"From the side","from behind":"We follow them","three-quarter":"Half turned: natural for portraits"},
  lens:{"ultra wide":"Everything in, edges stretched","wide 24mm":"Landscapes and rooms","natural 35mm":"Close to what the eye sees","portrait 85mm":"Flattering faces, soft background","telephoto 200mm":"The background comes close",
    "macro":"Tiny things, very large","fisheye":"Round and playful","anamorphic":"Wide cinema with light streaks","tilt-shift":"The world as a miniature"},
  motion:{"static":"The camera stands; the scene moves","dolly in":"Moves closer: more tension","dolly out":"Moves back: shows where we are","slow zoom":"Closer, hardly noticed","zoom out":"The view opens up","crash zoom":"Sudden and funny, or a shock",
    "pan left":"Turns to the left","pan right":"Turns to the right","whip pan":"Very fast turn, blurred","tilt up":"Looks up","tilt down":"Looks down","truck left":"Slides to the left","truck right":"Slides to the right",
    "crane up":"Rises above the scene","crane down":"Comes down to the scene","orbit":"Circles around the subject","tracking":"Goes along with the subject","leading":"Goes ahead of the subject",
    "aerial":"Seen from high above","handheld":"Slightly shaky, like a documentary"},
};
const NAMES={static:"Still camera",dutch:"Tilted","from behind":"From behind"};
const nameOf=(k,v)=>v?NAMES[v]||cap(v):CHOICES[k].none||"";
const byName=new Intl.Collator(undefined,{numeric:true,sensitivity:"base"}).compare;  // one for all: localeCompare makes its own for every pair, which takes 25 times as long
const folded=s=>s.normalize("NFD").replace(/\p{M}/gu,"").toLowerCase().replace(/ı/g,"i");  // for searching: "İstanbul" is found with "istanbul", "Müzik" with "muzik"
const hasWords=(text,asked)=>{const t=folded(text); return folded(asked).split(/\s+/).every(w=>t.includes(w));};
const slug=s=>s.toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,"");
const calm=matchMedia("(prefers-reduced-motion:reduce)");
const example=(k,v,play)=>{const f=`/static/examples/${CHOICES[k].list}/${slug(v)}`;
  return CHOICES[k].clip?`<video src="${f}.mp4#t=0.1" muted loop playsinline ${play&&!calm.matches?"autoplay":`preload="metadata"`}></video>`:`<img src="${f}.webp" alt="" loading="lazy">`;};
const choice=(k,cur,more="")=>`<button type="button" class="choice" data-act="choose" data-k="c${k}" data-v="${k}" data-now="${esc(cur)}"${more}><span class="ex">${cur?example(k,cur):icon(CHOICES[k].icon)}</span><span class="txt"><small>${CHOICES[k].name}</small>${esc(nameOf(k,cur))}</span></button>`;
let chosen=null;
function chooser(k,cur,done){
  const c=CHOICES[k], list=Array.isArray(O[c.list])?O[c.list]:Object.keys(O[c.list]), d=$("#dialog"); chosen=done; d.className="choices"; d.onclose=()=>d.innerHTML="";
  const tile=v=>`<div class="tile"><button class="open" data-act="chosen" data-v="${esc(v)}" aria-pressed="${v===cur}"><span class="pic">${v?example(k,v,true):icon(CHOICES[k].icon)}</span><h3>${esc(nameOf(k,v))}</h3>${v?WHY[k]?.[v]?`<p class="dust small">${WHY[k][v]}</p>`:"":k==="enter"?"":`<p class="dust small">The AI decides from your words</p>`}</button></div>`;
  d.innerHTML=`<div class="shead"><h2>${c.ask}</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div><div class="grid">${(c.none?["",...list]:list).map(tile).join("")}</div>`;
  d.showModal(); d.querySelector("[aria-pressed=true]")?.focus();
}

// ---- listening: one sound at a time ----
const player=new Audio(); let playing="";
const listen=(file,label="Listen")=>`<button type="button" class="quiet icon hear" data-act="hear" data-f="${esc(file)}" title="${label}" aria-label="${label}" aria-pressed="${file===playing}">${icon("play")}${icon("pause")}</button>`;
function hear(file){
  if(rolling) still(); playing=file===playing?"":file; if(playing){player.src=url(playing); player.play().catch(()=>hear(playing));} else player.pause();
  document.querySelectorAll("[data-act=hear]").forEach(b=>b.setAttribute("aria-pressed",b.dataset.f===playing));
}
player.onended=()=>playing&&hear(playing);

// ---- finding a voice for the narrator or a character: describe it, listen, use it ----
const LINES={en:"Every evening, just before the lamps are lit, somebody comes down to the quay and waits.",tr:"Her akşam, lambalar yanmadan hemen önce, biri rıhtıma iner ve bekler.",de:"Jeden Abend, kurz bevor die Lampen angehen, kommt jemand zum Kai und wartet.",
  fr:"Chaque soir, juste avant qu'on allume les lampes, quelqu'un descend sur le quai et attend.",es:"Cada tarde, justo antes de que se enciendan las lámparas, alguien baja al muelle y espera."};
// waits for a job of the server -> its result. look: sees the job every time
async function jobDone({job_id},look=()=>{}){
  let j; do{await new Promise(r=>setTimeout(r,500)); j=await api("/status/"+job_id); look(j);}while(j.status==="running");
  if(j.status!=="done") throw new Error(j.error||(j.status==="cancelled"?"Stopped.":"The engine did not answer.")); return j.result;
}
const took=(v,msg)=>{F=v; turned(v); paint(); paintFields(); toast(msg);};  // the server changed the film
const VOX={way:"design",voice:"",gender:"",age:"",pitch:"",accent:"",style:"",own:""}; let tries=[], tried=0, trying=0, voxFor="", voxText="";  // trying: how many are still to come
const traits=v=>["gender","age","pitch","accent","style"].map(k=>v[k]).filter(Boolean), instruct=v=>[...traits(v),v.own?.trim()].filter(Boolean).join(", ");
const plain=w=>cap(w.replace(/ (pitch|accent)$/,"").replace(/^(american|british|australian|canadian|indian|chinese|japanese|korean|portuguese|russian)$/,cap));
function voiceDialog(member){ // member: a cast member's id, or "" for the narrator
  const c=F.cast.find(c=>c.id===member), line=F.scenes.flatMap(linesOf).find(x=>x.speaker===member)?.narration;
  if(voxFor!==F.fid+member){voxFor=F.fid+member; tries=[]; tried=0; voxText=line||LINES[F.settings.lang]||""; VOX.voice="";}
  const d=$("#dialog"); d.className="vox"; d.dataset.member=member; d.onclose=()=>{d.innerHTML=""; if(playing) hear(playing);}; paintVoice(); d.showModal();
}
function paintVoice(){
  const d=$("#dialog"), c=F.cast.find(c=>c.id===d.dataset.member), v=VOX;
  const chips=(k,name,list)=>`<div class="field"><span class="lab">${name}</span><div class="chips" role="group" aria-label="${name}">${["",...list].map(w=>`<button type="button" class="chip" data-act="vox" data-f="${k}" data-v="${w}" aria-pressed="${v[k]===w}">${w?plain(w):"Any"}</button>`).join("")}</div></div>`, vd=O.voice_design;
  d.innerHTML=`<div class="shead"><h2>${c?`A voice for ${esc(c.name||"this person")}`:"The narrator's voice"}</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>
    <div class="seg" role="group" aria-label="Where the voice comes from">${[["design","Describe a voice"],["saved","Saved voices"]].map(([w,n])=>`<button type="button" data-act="vox" data-f="way" data-v="${w}" aria-pressed="${v.way===w}">${n}</button>`).join("")}</div>`
    +(v.way==="design"?chips("gender","Gender",vd.gender)+chips("age","Age",vd.age)+chips("pitch","Tone",vd.pitch)+(F.settings.lang==="en"?chips("accent","Accent",vd.accent):"")+chips("style","Manner",vd.style).replace(">Any<",">Normal<")
        +field("Or in your own words",`<input type="text" data-v="own" maxlength="200" value="${esc(v.own)}" placeholder="An old sailor, tired and hoarse">`)
      :M.voices.length?`<div class="field"><span class="lab">From your library</span><div class="chips">${M.voices.map(x=>`<button type="button" class="chip" data-act="vox" data-f="voice" data-v="${esc(x.id)}" aria-pressed="${v.voice===x.id}">${esc(x.name)}</button>`).join("")}</div></div>`:`<p class="note">There are no saved voices yet. Describe one, or record yours in the <a href="#/library">library</a>.</p>`)
    +field("What it says, to try it",`<textarea data-v="say">${esc(voxText)}</textarea>`)
    +(can("speech")?"":needs("Speech","VoxCPM2"))+`<div class="heard"></div>`;
  paintTries();
}
function paintTries(){ // apart from the fields above it: somebody may be typing there when a voice arrives
  const v=VOX, el=$("#dialog .heard"); if(!el) return;
  el.innerHTML=`<div class="btnrow"><button type="button" class="primary" data-act="try"${!can("speech")||trying||v.way==="saved"&&!v.voice?" disabled":""}>${icon("play")}${trying?trying>1?`Speaking, ${trying} to go…`:"Speaking…":v.way==="saved"?"Listen":tries.length?"Three more":"Hear three voices"}</button>${v.way==="saved"&&v.voice?`<button type="button" data-act="usevoice">Use this voice</button>`:""}</div>`
    +(tries.length?`<ul class="tries" aria-label="Voices you tried">${tries.map((t,n)=>`<li>${listen(t.file)}<span><b>${esc(t.title)}</b> ${esc(t.name)}</span>${t.voice?"":`<button type="button" data-act="usevoice" data-n="${n}">Use this voice</button>`}</li>`).join("")}</ul>`:v.way==="design"?`<p class="dust small">The same words give a different voice every time. Ask for more until you hear the right one; it then stays the same in the whole film.</p>`:"");
}
async function tryVoice(){
  if(trying||!voxText.trim()) return; const saved=VOX.way==="saved", words=saved?"":instruct(VOX), about=[...traits(VOX).map(plain),VOX.own.trim()].filter(Boolean).join(", "), voice=saved?VOX.voice:"", from=voxFor, d=$("#dialog").dataset.member, text=voxText, all=saved?1:3; trying=all; paintTries();
  const here=()=>from===voxFor&&page==="film"&&$("#dialog").open&&$("#dialog").className==="vox";
  try{
    for(let n=0;n<all&&(!n||here());n++){
      const file=await jobDone(await api("/voice/try",{text,voice,instruct:words,steady:!!d||F.settings.reader==="steady"})); trying--;
      if(from!==voxFor||page!=="film") break;
      tries.splice(n,0,{file,voice,...(saved?{title:M.voices.find(v=>v.id===voice)?.name||"Saved voice",name:""}:{title:"Voice "+ ++tried,name:about})}); tries=tries.slice(0,9);  // the server keeps the last ten
      if(!n&&here()){playing=""; hear(file);} paintTries();
    }
  }catch(e){oops(e);}
  trying=0; paintTries();
}
async function useVoice(n){
  const d=$("#dialog"), member=d.dataset.member, c=F.cast.find(c=>c.id===member), t=tries[n];
  if(!t){d.close(); return bring(VOX.voice.slice(4),member,true);}
  try{await settle(); const v=await api(`/film/${F.fid}/voice`,{file:t.file,member}); d.close(); took(v,c?`${c.name||"This person"} has a new voice.`:"The narrator has a new voice.");}catch(e){oops(e);}
}
const craftActs={
  choose:b=>{const k=b.dataset.v, again=()=>document.querySelector(`[data-k="c${k}"]`)?.focus(); chooser(k,b.dataset.now,v=>{
    if(page==="quick"){Q[k]=v; b.outerHTML=choice(k,v);} else if(page==="films"){DRAFT.style=O.looks[v]||""; paintBrief();}
    else if(k==="look"){if(v) change(()=>F.style=O.looks[v]);} else change(()=>scene()[k]=v); again();});},
  chosen:b=>{$("#dialog").close(); chosen(b.dataset.v);},
  hear:b=>hear(b.dataset.f), voice:b=>voiceDialog(b.dataset.id||""), vox:b=>{VOX[b.dataset.f]=b.dataset.v; paintVoice(); document.querySelector(`#dialog [data-f="${b.dataset.f}"][data-v="${b.dataset.v}"]`)?.focus();},
  try:tryVoice, usevoice:b=>useVoice(b.dataset.n),
};
