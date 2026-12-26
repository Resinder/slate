"use strict";
// The library: people, places, things and voices for every film. Its page, the dialog that adds or changes an entry (with a photo,
// and a voice that is uploaded or recorded here), and the chooser that brings an entry into the open film.
const SORTS={person:["People","person"],place:["Places","place"],object:["Things","object"],voice:["Voices","voice"]}; // kind -> name, icon
// about twelve seconds of reading: enough to copy a voice from
const READ={en:"I like this hour best, when the shops open and the street smells of bread. Did you hear that? Somebody is laughing upstairs. Come in, sit down, and tell me everything.",
  tr:"En çok bu saati severim; dükkânlar açılır, sokak ekmek kokar. Duydun mu? Yukarıda biri gülüyor. Gel, otur şöyle, bana her şeyi baştan anlat.",
  de:"Diese Stunde mag ich am liebsten, wenn die Läden öffnen und die Straße nach Brot riecht. Hast du das gehört? Oben lacht jemand. Komm rein, setz dich und erzähl mir alles.",
  fr:"C'est l'heure que je préfère, quand les magasins ouvrent et que la rue sent le pain. Tu as entendu ? Quelqu'un rit là-haut. Entre, assieds-toi et raconte-moi tout.",
  es:"Esta es la hora que más me gusta, cuando abren las tiendas y la calle huele a pan. ¿Has oído eso? Alguien se ríe arriba. Pasa, siéntate y cuéntamelo todo."};
const TAKE_MAX=29; // seconds: the engine does not listen to more than 30
let kept=[], sortBy="", keptSeek="", keptTag="", keptShown=60, E=null, taking=null; // the entries; the open filter (a kind, or * for favourites); the words looked for; the tag; how many are on the page; the entry in the dialog; the recording that is running
const speaksUp=e=>!!e.sample&&!e.sample.air, likely=e=>e.kind==="person"||e.kind==="voice";
const keptWords=e=>[e.name,e.look,e.about,...e.tags,...e.looks.flatMap(l=>[l.name,l.words])].join(" ");
const keptPic=e=>`<span class="pic">${e.image?`<img src="${esc(url(e.small))}" alt="" loading="lazy">`:icon(SORTS[e.kind][1])}</span>`;
const keptLine=e=>[e.kind==="object"?"Thing":cap(e.kind),e.looks.length&&`${e.looks.length+1} ${e.kind==="person"?"looks":"views"}`,e.sample?.air&&"with its sound",e.kind==="person"&&(speaksUp(e)?"with a voice":"no voice yet")].filter(Boolean).join(", ");

async function loadKept(){
  kept=(await api("/library")).items;
  M.voices=kept.filter(speaksUp).map(e=>({id:"lib:"+e.id,name:e.name}));
}
async function libraryPage(){
  page="library"; document.title="Library · Slate Studio"; handful.clear();
  app.innerHTML=`<div class="page"><div class="mhead"><h1>Library</h1><div class="btnrow">${binButton()}<input type="search" id="seek" aria-label="Search the library" placeholder="Search" value="${esc(keptSeek)}"><button type="button" class="primary" data-act="entry">${icon("plus")}Add</button></div></div>
    <p class="dust lead">Faces, places, products and voices you use again. Put them in any film, and they look and sound the same.</p><div id="kept"></div>${pickBar}</div>`;
  $("#seek").oninput=e=>{keptSeek=e.target.value; keptShown=60; paintKept();}; $("#kept").onchange=e=>{if(e.target.dataset.k==="tag") keptTag=e.target.value; else if(e.target.dataset.list) relist("kept",e.target.value); keptShown=60; paintKept();};
  try{await loadKept();}catch(e){return page==="library"&&failed($("#kept"),e);}
  if(page==="library") paintKept();
}
function paintKept(){
  const tags=[...new Set(kept.flatMap(e=>e.tags))].sort(byName); if(!tags.includes(keptTag)) keptTag="";
  const found=kept.filter(e=>(!keptTag||e.tags.includes(keptTag))&&hasWords(keptWords(e),keptSeek)), of=k=>found.filter(e=>!k||(k==="*"?e.liked:e.kind===k)), n=k=>of(k).length; if(sortBy&&!n(sortBy)) sortBy="";
  const all=inTurn(of(sortBy),ORDERS,"kept"), shown=all.slice(0,keptShown);
  put($("#kept"),!kept.length?`<div class="empty">${icon("person")}<h2>Nobody here yet</h2><p>Add yourself with a photo and a short recording, and star in your own film. You can also save anyone from a film’s cast.</p><button type="button" class="primary" data-act="entry">${icon("plus")}Add the first one</button></div>`
    :`<div class="chips" role="group" aria-label="Show">${[["","All",found.length],["*","Favourites",n("*")],...Object.entries(SORTS).map(([k,[name]])=>[k,name,n(k)])].filter(x=>x[2]).map(([k,name,c])=>`<button type="button" class="chip" data-act="sort" data-k="s${k}" data-v="${k}" aria-pressed="${k===sortBy}">${name} <span class="dust">${c}</span></button>`).join("")}<span class="selects">${tags.length?`<select data-k="tag" aria-label="Tag"><option value="">Any tag</option>${tags.map(t=>opt(t,t,keptTag)).join("")}</select>`:""}${orderPick("kept",ORDERS)}</span></div>
      <div class="grid kept">${shown.map(e=>`<article class="tile"><button type="button" class="open" data-act="entry" data-id="${e.id}" data-k="e${e.id}">${keptPic(e).replace("</span>",e.liked?`<span class="badge fave" title="Favourite">${icon("star")}</span></span>`:"</span>")}<h2>${esc(e.name)}</h2><p class="dust small">${keptLine(e)}</p></button>${e.sample?`<span class="onpic">${listen(e.sample.wav,"Hear "+esc(e.name))}</span>`:""}${pickButton(e)}${keptDots("library",e)}</article>`).join("")}</div>${all.length>shown.length?`<div class="btnrow keptmore"><button type="button" data-act="morekept" data-k="morekept">Show ${Math.min(60,all.length-shown.length)} more of ${all.length-shown.length}</button></div>`:""}${found.length?"":`<p class="dust">Nothing matches.</p>`}`);
  offerPicks(shown);
}

// ---- one entry ----
function openEntry(id){
  const e=kept.find(e=>e.id===id), d=$("#dialog"), lang=navigator.language.slice(0,2);
  E={id:"",kind:SORTS[sortBy]?sortBy:"person",name:"",look:"",about:"",speed:1,image:null,sample:null,face:null,liked:false,...e,facts:{...e?.facts},tagged:(e?.tags||[]).join(", "),wrote:null,lang:O.langs[lang]?lang:"en",photo:null,recording:null,without:[],agreed:false,touched:false,working:"",heard:""};
  E.read=READ[E.lang]||""; E.say=LINES[E.lang]||LINES.en;
  d.className="vox entry"; d.oncancel=leaving; d.onclose=()=>{stopTaking(true); if(playing) hear(playing); for(const f of [E.photo,E.recording]) if(f) URL.revokeObjectURL(f.url); E=null; d.oncancel=null; d.innerHTML="";};
  paintEntry(); d.showModal(); d.querySelector("[data-l=name]").focus();
}
const leaving=e=>{if(E.touched){e.preventDefault(); E.leaves=true; paintEntry(); $("[data-act=staying]").focus(); $("#entry .end").scrollIntoView({block:"nearest"});}};  // the question takes the place of the buttons, with everything typed still there
function paintEntry(){
  const d=$("#dialog"), person=E.kind==="person", photo=E.photo?.url||E.image, sound=E.recording?.url||E.sample?.wav, a=document.activeElement, focus=d.contains(a)&&a.dataset.k, at=d.scrollTop, off=E.working?" disabled":"";
  const picture=E.kind==="voice"?"":`<div class="entrypic"><span class="pic">${photo?`<img src="${esc(url(photo))}" alt="${esc(E.name)}">`:icon(SORTS[E.kind][1])}</span><div>${drop("photo",photo?"Another photo":person?"Add a photo":"Add a picture",ACCEPT.image)}`
    +(person?E.face===false&&!E.photo?`<p class="note warn small">Slate Studio cannot find a face in this photo. Take one where the face is large and turned to the camera.</p>`:`<p class="dust small">One face, large, turned to the camera, in soft light. Slate Studio draws this person from it in every scene.</p>`:"")
    +(photo?`<div class="tools picks">${paintButton("paintentry")}<button type="button" class="quiet" data-act="unphoto">Remove the photo</button></div>`:"")+`</div></div>`;
  const recorder=taking?`<div class="taking"><p class="read">${esc(E.read)}</p><div class="btnrow"><button type="button" class="stop" data-act="stoprec" data-k="rec">Stop</button><meter id="level" min="0" max="1" aria-label="Loudness"></meter><output id="taken">0:00</output></div></div>`
    :`<div class="tools"><button type="button" data-act="startrec" data-k="rec">${icon("voice")}${sound?"Record again":"Record now"}</button><button type="button" data-act="pickvoice">${icon("upload")}Use a recording</button><input type="file" name="recording" accept="${ACCEPT.voice}" aria-label="A recording" hidden></div>
      ${E.recording||E.sample?"":`<div class="field"><label for="reading">You will read this aloud. Change it if you like</label><textarea id="reading" data-l="read" placeholder="Two or three sentences in your own language">${esc(E.read)}</textarea></div>${field("Language",`<select data-l="lang">${langs(E.lang)}</select>`)}`}`;
  const voice=!likely(E)?"":`<h3>Voice</h3>`+(sound?`<div class="mine">${listen(sound)}<span>${esc((E.recording||E.sample).name)}</span><button type="button" class="quiet" data-act="unsound">Remove</button></div>`:"")+recorder;
  const asks=likely(E)&&[E.recording,person&&E.photo].some(f=>f&&!f.invented);  // nobody has to agree to a face or a voice that Slate Studio made up
  d.innerHTML=`<div class="shead"><h2>${E.id?esc(E.name):"Add to the library"}</h2><button type="button" class="icon quiet" data-act="leave" aria-label="Close">${icon("x")}</button></div>${lookPart()}<form id="entry">`
    +(E.id?"":`<div class="seg" role="group" aria-label="What it is">${Object.entries({person:"Person",place:"Place",object:"Thing",voice:"Only a voice"}).map(([k,n])=>`<button type="button" data-act="entrykind" data-k="k${k}" data-v="${k}" aria-pressed="${k===E.kind}">${n}</button>`).join("")}</div>`)
    +picture+field("Name",`<input type="text" data-l="name" required maxlength="60" value="${esc(E.name)}" placeholder="${{person:"Ada",place:"The lighthouse",object:"The brass key",voice:"My voice"}[E.kind]}">`)
    +(E.kind==="voice"?"":inFields()?factFields():field(person?"How they look":"What it looks like",`<textarea data-l="look" placeholder="${{person:"Age, hair, face, clothes",place:"Building, colours, light, weather",object:"Material, colour, shape, size"}[E.kind]}">${esc(E.look)}</textarea>`)+`<div class="tools">${photo?`<button type="button" data-act="describe"${off}>${icon("spark")}${E.working==="describe"?"Looking at it…":"Describe it from the photo"}</button>`:""}<button type="button" data-act="sortout" data-k="sortout"${off}>${icon("notes")}${E.working==="sortout"?"Sorting…":"Sort this into fields"}</button></div>`)
    +(E.kind==="voice"?"":field("What the writer should know",`<textarea data-l="about" maxlength="2000" placeholder="${{person:"Character, work, how they talk",place:"What happens here, and to whom it belongs",object:"What it does, who it is for, what it costs"}[E.kind]}">${esc(E.about)}</textarea>`))
    +field("Tags, with commas between them",`<input type="text" data-l="tagged" maxlength="300" value="${esc(E.tagged)}" placeholder="harbour, episode 1">`)
    +voice+(asks?`<label class="check"><input type="checkbox" required data-l="agreed"${E.agreed?" checked":""}><span>This is me, or this person agreed to it<small>Copying a face or a voice without permission can be against the law.</small></span></label>`:"")
    +(E.leaves?`<p class="note warn" role="alert">You changed something that is not saved yet.</p>`:"")+`<div class="end">${E.leaves?`<button type="button" data-act="staying">Keep editing</button><button type="button" class="stop" data-act="leavenow">Close without saving</button>`:E.id?`<button type="button" class="quiet" data-act="unkeep">${icon("trash")}Delete</button>`:""}<button class="primary"${off||(taking?" disabled":"")}>${E.working==="save"?"Saving…":E.id?"Save":"Add to the library"}</button></div></form>`
    +(E.id&&likely(E)&&E.sample&&!E.recording&&!taking?`<h3>Hear this voice say something</h3>${field("Any words",`<textarea data-l="say">${esc(E.say)}</textarea>`)}${can("speech")?"":needs("Speech","VoxCPM2")}<div class="btnrow"><button type="button" data-act="say"${off||(can("speech")?"":" disabled")}>${icon("play")}${E.working==="say"?"Speaking…":"Speak"}</button>${E.heard?listen(E.heard):""}</div>`:"");
  d.scrollTop=at; if(focus) d.querySelector(`[data-k="${focus}"]`)?.focus();
}
const working=async(what,fn)=>{ // one thing at a time; the dialog may be closed, or show another entry, when it is done
  if(E.working) return; const mine=E; E.working=what; E.leaves=false; paintEntry();
  try{return await fn(mine);}catch(e){oops(e);}finally{mine.working=""; if(E===mine) paintEntry();}
};
// The look in fields: only what is said in one changes, the rest stays. They become the one text that films read (library.said).
const FACTS={rest:"Anything else"}, inFields=()=>E.wrote!==null||Object.values(E.facts).some(v=>v.trim());
const factFields=()=>`<h3>${E.kind==="person"?"How they look":"What it looks like"}</h3>${E.wrote?`<p class="note"><b>You wrote:</b> ${esc(E.wrote)}<br>Look through the fields: nothing should be missing. They are kept when you save.</p>`:""}`
  +`<div class="factlist">${O.facts[E.kind].map(k=>field(FACTS[k]||cap(k),`<input type="text" data-fact="${k}" maxlength="200" value="${esc(E.facts[k]||"")}">`)).join("")}</div>${E.wrote===null?"":`<div class="tools"><button type="button" data-act="onetext" data-k="onetext"${E.working?" disabled":""}>${icon("undo")}Back to one text</button></div>`}`;
document.addEventListener("input",e=>{const k=e.target.dataset?.fact; if(E&&k){E.facts[k]=e.target.value; E.touched=true;}});
async function sendEntry(mine){
  const f=new FormData(), {id,kind,name,look,about,speed,without}=mine, photo=kind!=="voice"&&mine.photo, recording=likely(mine)&&mine.recording;  // a file chosen before the kind was changed is not sent
  for(const [k,v] of Object.entries({id,kind,name,look,about,speed})) f.append(k,v);
  f.append("more",JSON.stringify({facts:mine.facts,liked:!!mine.liked,tags:(mine.tagged??mine.tags.join(",")).split(",")}));
  if(photo) f.append("photo",photo.file,photo.name); if(recording) f.append("recording",recording.file,recording.name); without.forEach(w=>f.append("without",w));
  const e=await api("/library",f); for(const x of [mine.photo,mine.recording]) if(x) URL.revokeObjectURL(x.url);
  if(playing.startsWith("blob:")) hear(playing);
  Object.assign(mine,e,{photo:null,recording:null,without:[],touched:false,agreed:false,wrote:null,tagged:e.tags.join(", ")}); await loadKept(); if(page==="library") paintKept(); else if(page==="quick") voiceArrived(e); return e;
}
const saveEntry=()=>working("save",async mine=>{const fresh=!mine.id, heard=mine.recording&&likely(mine); await sendEntry(mine); if(mine===E&&!heard) $("#dialog").close(); toast(fresh?`${mine.name} is in your library.`:"Saved.");});  // a new voice stays open: the next thing is to hear it

// ---- recording a voice ----
async function take(){
  if(taking||E.working) return; if(E.sample||E.recording){E.read=E.read||READ[E.lang]||"";}
  if(!navigator.mediaDevices) return toast("This browser records only on the computer that Slate Studio runs on. Record it with another app, and add the file here.");  // plain http
  let stream; try{stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:false,noiseSuppression:false}});}catch(e){return toast(e.name==="NotFoundError"?"No microphone was found.":"Slate Studio may not use the microphone. Allow it in the address bar of your browser.");}
  if(!E||taking) return stream.getTracks().forEach(t=>t.stop());  // closed while the browser asked
  if(playing) hear(playing);
  const mine=E, parts=[], rec=new MediaRecorder(stream), ctx=new AudioContext(), ear=ctx.createAnalyser(), wave=new Float32Array(ear.fftSize), t0=performance.now(); ctx.createMediaStreamSource(stream).connect(ear);
  taking={rec,drop:false}; rec.ondataavailable=e=>parts.push(e.data);
  rec.onstop=()=>{const {drop}=taking; taking=null; stream.getTracks().forEach(t=>t.stop()); ctx.close(); if(E!==mine) return; if(drop) return paintEntry();
    const file=new Blob(parts,{type:rec.mimeType});
    setSound({file,name:"Recorded here",url:URL.createObjectURL(file)});};
  rec.start(); paintEntry();
  const tick=()=>{if(taking?.rec!==rec) return; const sec=(performance.now()-t0)/1000; ear.getFloatTimeDomainData(wave); const m=$("#level");
    if(m){m.value=Math.min(1,Math.max(...wave.map(Math.abs))*1.4); $("#taken").textContent=clock(Math.floor(sec));} if(sec>=TAKE_MAX) return stopTaking(); requestAnimationFrame(tick);}; tick();
}
function stopTaking(drop=false){if(taking&&taking.rec.state!=="inactive"){taking.drop=drop; taking.rec.stop();}}
function setSound(r){if(E.recording) URL.revokeObjectURL(E.recording.url); Object.assign(E,{recording:r,touched:true,heard:""}); paintEntry();}
document.addEventListener("change",e=>{
  const el=e.target, file=el.files?.[0]; if(!E||!el.closest("#dialog")) return;
  if(el.name==="photo"&&file){if(E.photo) URL.revokeObjectURL(E.photo.url); Object.assign(E,{photo:{file,name:file.name,url:URL.createObjectURL(file)},touched:true}); paintEntry();}
  if(el.name==="recording"&&file) setSound({file,name:file.name,url:URL.createObjectURL(file)});
  if(el.dataset.l==="lang"){if(!E.read||Object.values(READ).includes(E.read)) E.read=READ[E.lang]||""; E.say=LINES[E.lang]||E.say; paintEntry();}
});
function typedEntry(k,v){E[k]=v; if(k!=="say"&&k!=="lang") E.touched=true;}

// ---- between the library and the open film ----
function bringDialog(id,voice){ // id: the cast member it replaces, or "" for a new one; voice: only the voice (id "" is the narrator)
  const c=F.cast.find(c=>c.id===id), list=inTurn(kept.filter(e=>voice?speaksUp(e):e.kind!=="voice"&&(!c||e.kind===c.kind)),ORDERS,"kept"), d=$("#dialog"); d.className="choices"; d.onclose=()=>d.innerHTML=""; d.dataset.member=id; d.dataset.voice=voice?1:""; sifts.bring="";
  d.innerHTML=`<div class="shead"><h2>${voice?"Whose voice?":c?`Who or what is ${esc(nameless(c))}?`:"Add from your library"}</h2>${siftBox("bring",list.length,"your library",".grid>.tile")}<form method="dialog"><button${touchy} class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>`
    +(list.length?`<div class="grid kept">${list.map(e=>`<div class="tile"><button type="button" class="open" data-act="bringit" data-id="${e.id}">${keptPic(e)}<h3>${esc(e.name)}</h3><p class="dust small">${keptLine(e)}</p></button>${e.sample?listen(e.sample.wav,"Hear "+esc(e.name)):""}</div>`).join("")}</div>`
      :`<div class="empty">${icon("person")}<h2>Nothing fits yet</h2><p>Add people, places, things and voices once, then use them in every film.</p><a class="btn" href="#/library">Open the library</a></div>`);
  d.showModal();
}
async function bring(entry,id,voice){
  const e=kept.find(e=>e.id===entry), had=new Set(F.cast.map(c=>c.id)), fid=F.fid;
  try{await settle(); if(!voice) readNames(); const v=await api(`/film/${fid}/bring`,{entry,member:id,voice}); if($("#dialog").open) $("#dialog").close(); if(F?.fid!==fid) return;
    if(!voice) member=id||v.cast.find(c=>!had.has(c.id))?.id||member; took(v,voice?`${id?nameless(v.cast.find(c=>c.id===id)):"The narrator"} speaks like ${e?.name||"that"} now.`:`${e?.name||"It"} is in the film.`);}catch(e){oops(e);}
}
async function keep(id){
  const c=F.cast.find(c=>c.id===id), name=c?"":await askText("Save the narrator’s voice","What should it be called? You can then use it in every film.","Save",false,""); if(!c&&!name) return; const fid=F.fid;
  try{await settle(); const v=await api(`/film/${fid}/keep`,{member:id,name}); await loadKept(); if(F?.fid===fid) took(v,`${c?nameless(c):name} is in your library.`);}catch(e){oops(e);}
}
const libraryActs={
  sort:b=>{sortBy=b.dataset.v; keptShown=60; paintKept();}, morekept:()=>{const at=keptShown; keptShown+=60; paintKept(); $("#kept").querySelectorAll(".tile>.open")[at]?.focus();},
  sortout:()=>{if(!E.look.trim()){E.wrote=""; E.facts={}; paintEntry(); return $("#dialog [data-fact]").focus();} working("sortout",async mine=>{const from=mine.look, facts=await jobDone(await api("/library/sort",{look:from,kind:mine.kind})); Object.assign(mine,{facts,wrote:from,touched:true});});},
  onetext:()=>{E.facts={}; E.wrote=null; paintEntry(); $("#dialog [data-l=look]").focus();}, entry:b=>openEntry(b.dataset.id), leave:(b,e)=>{leaving(e); if(!E.touched) $("#dialog").close();}, leavenow:()=>$("#dialog").close(), staying:()=>{E.leaves=false; paintEntry(); $("#dialog [data-l=name]").focus();},
  entrykind:b=>{stopTaking(true); Object.assign(E,{kind:b.dataset.v,facts:{},wrote:null}); paintEntry();}, unphoto:()=>{if(E.photo){URL.revokeObjectURL(E.photo.url); E.photo=null;} else{E.image=null; E.face=null; E.without.push("photo");} E.touched=true; paintEntry();},
  unsound:()=>{if(playing) hear(playing); if(E.recording){URL.revokeObjectURL(E.recording.url); E.recording=null;} else{E.sample=null; E.without.push("voice");} E.touched=true; paintEntry();},
  startrec:take, stoprec:()=>stopTaking(), pickvoice:()=>$("#entry [name=recording]").click(),
  describe:()=>{if($("#entry").reportValidity()) working("describe",async mine=>{if(mine.touched) await sendEntry(mine); mine.look=await jobDone(await api("/describe",{file:mine.image,kind:mine.kind})); mine.touched=true;});},
  say:()=>{if(E.say.trim()) working("say",async mine=>{mine.heard=await jobDone(await api("/voice/try",{text:mine.say,voice:"lib:"+mine.id})); if(E===mine&&playing!==mine.heard) hear(mine.heard);});},
  unkeep:async()=>{const {id,name}=E, d=$("#dialog"); await new Promise(r=>{d.addEventListener("close",r,{once:true}); d.close();}); try{await dropKept("library",id,name); await loadKept();}catch(e){oops(e);} if(page==="library") paintKept();},
  bring:async b=>{try{await loadKept();}catch(e){return oops(e);} bringDialog(b.dataset.id||"",!!b.dataset.voice);}, bringit:b=>{const d=$("#dialog").dataset; bring(b.dataset.id,d.member,!!d.voice);}, tolibrary:b=>keep(b.dataset.id||""),
  fromphoto:async b=>{const c=someone(b), {fid}=F; toast("Looking at the photo…"); try{await settle(); const look=await jobDone(await api("/describe",{file:c.image,kind:c.kind})); if(F?.fid===fid) change(()=>F.cast.find(x=>x.id===c.id).look=look); toast("Described. Change the words if something is off.");}catch(e){oops(e);}},
};
