"use strict";
// Quick create: one clip, picture, song or spoken text without a film, and what was made before.
const Q={kind:"video",topic:""}; let qJob=null, qTimer=0;
const QUICK={video:["What do you want to see?","A red fox crossing a frozen lake at dawn, low sun"],image:["What do you want to see?","A ceramic coffee cup on wet stone, morning light"],
  music:["What should it sound like?","Slow lo-fi beat with rain on a window"],voice:["What should be said?","Welcome back. Tonight we walk along the old harbour."]};
function quickPage(){
  page="quick"; document.title="Quick create · Slate Studio";
  app.innerHTML=`<div class="page quick"><form id="quick"></form><div><div id="qjob"></div><div id="library"></div></div></div>`;
  paintQuick(); paintLibrary(); const id=localStorage.getItem("slate.quick"); if(id&&!qJob) follow(id); else paintJob();
}
const drop=(name,text,accept,more="")=>`<div class="dropzone">${icon("upload")}<span>${text}</span><input type="file" name="${name}" aria-label="${text}" accept="${accept}"${more}></div>`;
const songFields=d=>`<div class="pair">${field("Tempo (BPM)",`<input type="number" name="tempo" data-auto="1" min="40" max="220" placeholder="Automatic">`)}${field("Time",`<select name="beat">${beats("4")}</select>`)}</div>${field("Key: major sounds bright, minor sad",`<select name="key">${keys("")}</select>`)}`
  +field("Lyrics",`<textarea name="lyrics" placeholder="Leave empty for music without singing."></textarea>`)+field("They sing in",`<select name="lyrics_lang">${langs(d.lang)}</select>`);
const speechFields=d=>`${can("speech")?"":needs("Speech","VoxCPM2")}${field("Voice from your library",`<select name="voice">${voices("")}</select>`)}
  <div class="pair">${["gender","age","pitch","style"].map(k=>field({gender:"Voice",age:"Age",pitch:"Tone",style:"Manner"}[k],`<select name="v_${k}">${opt("",k==="style"?"Normal":"Any","")}${O.voice_design[k].map(w=>opt(w,plain(w),"")).join("")}</select>`)).join("")}</div>
  ${field("Or describe the voice in your own words",`<input type="text" name="v_own" maxlength="200" placeholder="a tired old sailor, hoarse, close to the microphone">`)}
  ${field("How it is said",`<input type="text" name="how" maxlength="120" placeholder="Normally. For example: whispering, afraid">`)}
  ${field("Accent, for English",`<select name="v_accent">${opt("","Any","")}${O.voice_design.accent.map(w=>opt(w,plain(w),"")).join("")}</select>`)}
  <div class="pair">${field("Sound of the recording",`<select name="effect">${opt("","Clean","")}${O.voice_effects.map(e=>opt(e,cap(e),"")).join("")}</select>`)}${slide(`name="speed"`,"Pace",1,.5,1.5,.05,"×")}</div>`;
function paintQuick(){
  const k=Q.kind, d=O.defaults, [ask,hint]=QUICK[k], seg=v=>`<button type="button" data-act="kind" data-v="${v}" aria-pressed="${k===v}">${cap(v)}</button>`;
  const crafts=list=>`<div class="choices4">${list.map(c=>choice(c,Q[c]||(c==="motion"?"static":""))).join("")}</div>`, change=field("How much AI may change it",`<select name="change">${REMIX.slice(1).map(([v,n])=>opt(v,n,.5)).join("")}</select>`);
  const pictures=`<div class="pair">${field("Picture model",`<select name="imgmodel">${models("auto")}</select>`)}${field("Style add-on (LoRA)",`<select name="lora">${loras("")}</select>`)}</div>`;
  $("#quick").innerHTML=`<h1>Quick create</h1><div class="seg" role="group" aria-label="Kind">${["video","image","music","voice"].map(seg).join("")}</div>`
    +field(ask,`<textarea name="topic" required data-q="topic" placeholder="${hint}">${esc(Q.topic)}</textarea>`)
    +({
      video:()=>crafts(["look","shot","angle","light","lens","motion"])
        +`<div class="field"><span class="lab">Start from your own (optional)</span>${drop("file","A picture or video: drop it here or click",ACCEPT.picture)}</div><p class="note small">A picture is animated. A video stays as it is and gets the voice, music and effects you choose below.</p>`
        +`<details><summary>Change my video</summary>${can("change")?check(`name="restyle"`,false,"Change it as I described above","For example: “make it night”, or “replace the man with the woman from image 1”. The movement stays.")+`<div class="field"><span class="lab">Put these in the video (optional, up to 4)</span>${drop("refs","People, products, places: drop them here or click",ACCEPT.image," multiple")}</div>`:needs("Changing a video","Bernini-R")}</details>`
        +`<div class="pair">${field("Seconds",`<input type="number" name="seconds" min="1" max="60" value="5">`)}${field("Pictures per second",`<select name="fps">${O.fps.map(f=>opt(f.fps,f.fps+(f.fps===d.fps?", cinema":""),d.fps)).join("")}</select>`)}</div>`
        +`<div class="pair">${field("Format",`<select name="fmt">${opts(O.formats.map(f=>f.name),d.fmt)}</select>`)}${field("Enlarge to",`<select name="upscale">${O.upscales.map(u=>opt(u,u==="None"?"Original size":u,"")).join("")}</select>`)}</div><div id="fine">${fineDetail(`name="detail"`,false)}</div>`+pictures
        +`<details><summary>Voice</summary>${field("What is said",`<textarea name="voicetext" placeholder="The video gets longer when the words need it."></textarea>`)}${can("lips")?check(`name="lips"`,false,"The person in my picture says it","The lips move with the words. Start from a picture with a clear face."):needs("A talking picture","LTX-2")}${speechFields(d)}</details>
        <details><summary>Music and effects</summary>${can("effects")?check(`name="sfx"`,false,"Sound effects"):needs("Sound effects","Stable Audio 3")}${check(`name="music"`,false,"Music")}${field("What it should sound like",`<input type="text" name="musicstyle" placeholder="From the description">`)}${songFields(d)}</details>`,
      image:()=>crafts(["look","shot","angle","light","lens"])
        +(can("references")?`<div class="field"><span class="lab">Put these in the picture (optional, up to 4)</span>${drop("refs","People, products, places: drop them here or click",ACCEPT.image," multiple")}</div><p class="note small">Say in your words who is who: “the woman from image 1 holds the bottle from image 2”.</p>`:needs("Putting your own people and products in a picture","FLUX.2 klein"))
        +`<div class="field"><span class="lab">Or redraw a picture (optional)</span>${drop("file","A picture: drop it here or click",ACCEPT.image)}</div>`+change
        +field("Size",`<select name="size">${opt("1024x1024","Square 1024²","")}${opt("1280x720","Wide 1280×720","")}${opt("720x1280","Tall 720×1280","")}</select>`)+pictures,
      music:()=>genres(Q.topic)+field("Seconds",`<input type="number" name="musicseconds" min="5" max="240" value="30">`)+songFields(d)
        +`<div class="field"><span class="lab">Start from a song (optional)</span>${drop("file","A song: drop it here or click",ACCEPT.music)}</div>`+change,
      voice:()=>speechFields(d),
    })[k]()+`<button class="primary submit">Create ${k}</button>`;
}
async function quickGo(form){
  const fd=new FormData(form), size=fd.get("size"); fd.set("kind",Q.kind); if(!fd.get("file")?.size) fd.delete("file");
  const refs=fd.getAll("refs").filter(f=>f.size); fd.delete("refs"); if(refs.length>4) return toast("Choose up to four pictures."); refs.forEach(f=>fd.append("refs",f));
  if(size){const [w,h]=size.split("x"); fd.set("fmt","Custom"); fd.set("cw",w); fd.set("ch",h);}
  if(Q.kind==="video"||Q.kind==="image") for(const k in CHOICES) if(Q[k]&&k!=="enter") fd.set(k,Q[k]);
  fd.set("instruct",instruct(Object.fromEntries(["gender","age","pitch","accent","style","own"].map(k=>[k,fd.get("v_"+k)||""])))); if(!fd.get("tempo")) fd.delete("tempo");
  if(fd.get("lips")&&!(fd.get("file")&&fd.get("voicetext").trim())) return toast("A talking picture needs a picture and something to say.");
  if(fd.get("restyle")&&!fd.get("file")) return toast("Choose the video that should be changed.");
  const b=form.querySelector(".submit"); b.disabled=true;  // a large file takes a while to arrive
  try{follow((await api("/generate",fd)).job_id);}catch(e){oops(e);} b.disabled=false;
}
async function follow(id){ // shows the latest job; earlier ones still finish and land in the list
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
const IDEAS=[["video","motion","A red fox crossing a frozen lake at dawn, low sun, breath in the cold air"],["image","picture","A ceramic coffee cup on wet stone, morning light, product photo"],["music","music","Slow lo-fi beat, rain on a window"],["voice","voice","Welcome back. Tonight we walk along the old harbour."]];
async function paintLibrary(){
  try{library=(await api("/gallery")).items;}catch{return;}
  put($("#library"),library.length?`<div class="shelf"><h2>What you made</h2><span class="dust small">${library.length}</span></div><div class="grid">`+library.map((x,i)=>`<article class="tile"><button class="open" data-act="open" data-n="${i}"><div class="pic">${x.type==="video"?`<video src="${url(x.file)}#t=0.5" preload="metadata" muted loop playsinline></video>`:x.type==="image"?`<img src="${url(x.file)}" alt="" loading="lazy">`:icon("sound")}</div>
    <h3>${esc(x.title||"Untitled "+x.type)}</h3></button><button class="icon" data-act="remove" data-id="${x.id}" data-title="${esc((x.title||"this "+x.type).slice(0,60))}" title="Delete" aria-label="Delete">${icon("trash")}</button></article>`).join("")+`</div>`
    :`<div class="empty">${icon("spark")}<h2>One clip, one picture, one song</h2><p>For when you do not need a whole film. What you make is kept here.</p><div class="examples">${IDEAS.map(([k,pic,e])=>`<button type="button" data-act="idea" data-v="${k}" data-t="${esc(e)}">${icon(pic)}<span>${esc(e)}</span></button>`).join("")}</div></div>`);
}
const quickActs={
  idea:b=>{Q.kind=b.dataset.v; Q.topic=b.dataset.t; paintQuick(); $("#quick textarea").focus();}, kind:b=>{Q.kind=b.dataset.v; paintQuick();}, qstop:()=>api("/cancel/"+qJob.id,{}).catch(oops),
  open:b=>{const x=library[b.dataset.n], u=url(x.file), d=$("#dialog"); d.className="media"; d.onclose=()=>d.innerHTML="";
    d.innerHTML=(x.type==="video"?`<video src="${u}" controls autoplay loop></video>`:x.type==="image"?`<img src="${u}" alt="">`:`<audio src="${u}" controls autoplay></audio>`)+`<p>${esc(x.title)}</p><form method="dialog" class="end"><a class="btn primary" href="${u}" download>Download</a><button>Close</button></form>`; d.showModal();},
};
