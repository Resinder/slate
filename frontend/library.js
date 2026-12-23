"use strict";
// The library: people, places, things and voices for every film. Its page, the dialog that adds or changes an entry (with a photo,
// and a voice that is uploaded or recorded here), and the chooser that brings an entry into the open film.
const SORTS={person:["People","person"],place:["Places","place"],object:["Things","object"],voice:["Voices","voice"]}; // kind -> name, icon
// about twelve seconds of reading: enough to copy a voice from, short enough for the voice engine to use the words too
const READ={en:"I like this hour best, when the shops open and the street smells of bread. Did you hear that? Somebody is laughing upstairs. Come in, sit down, and tell me everything.",
  tr:"En çok bu saati severim; dükkânlar açılır, sokak ekmek kokar. Duydun mu? Yukarıda biri gülüyor. Gel, otur şöyle, bana her şeyi baştan anlat.",
  de:"Diese Stunde mag ich am liebsten, wenn die Läden öffnen und die Straße nach Brot riecht. Hast du das gehört? Oben lacht jemand. Komm rein, setz dich und erzähl mir alles.",
  fr:"C'est l'heure que je préfère, quand les magasins ouvrent et que la rue sent le pain. Tu as entendu ? Quelqu'un rit là-haut. Entre, assieds-toi et raconte-moi tout.",
  es:"Esta es la hora que más me gusta, cuando abren las tiendas y la calle huele a pan. ¿Has oído eso? Alguien se ríe arriba. Pasa, siéntate y cuéntamelo todo."};
const TAKE_MAX=14.5; // seconds: the engine ignores the words of a sample longer than 15
let kept=[], sortBy="", E=null, taking=null; // the entries; the open filter; the entry in the dialog; the recording that is running
const speaksUp=e=>!!(e.sample||e.voice), likely=e=>e.kind==="person"||e.kind==="voice";
const keptPic=e=>`<span class="pic">${e.image?`<img src="${esc(url(e.image))}" alt="" loading="lazy">`:icon(SORTS[e.kind][1])}</span>`;
const keptLine=e=>[e.kind==="object"?"Thing":cap(e.kind),e.kind==="person"&&(speaksUp(e)?"with a voice":"no voice yet")].filter(Boolean).join(", ");

async function loadKept(){
  kept=(await api("/library")).items;
  M.voices=[...kept.filter(speaksUp).map(e=>({id:"lib:"+e.id,name:e.name})),...M.voices.filter(v=>!v.id.startsWith("lib:"))];
}
async function libraryPage(){
  page="library"; document.title="Library · Slate";
  app.innerHTML=`<div class="page"><div class="mhead"><h1>Library</h1><button type="button" class="primary" data-act="entry">${icon("plus")}Add</button></div>
    <p class="dust lead">Faces, places, products and voices you use again. Put them in any film, and they look and sound the same.</p><div id="kept"></div></div>`;
  try{await loadKept();}catch(e){return oops(e);}
  if(page==="library") paintKept();
}
function paintKept(){
  const n=k=>kept.filter(e=>e.kind===k).length; if(sortBy&&!n(sortBy)) sortBy="";
  put($("#kept"),!kept.length?`<div class="empty">${icon("person")}<h2>Nobody here yet</h2><p>Add yourself with a photo and a short recording, and star in your own film. You can also save anyone from a film’s cast.</p><button type="button" class="primary" data-act="entry">${icon("plus")}Add the first one</button></div>`
    :`<div class="chips" role="group" aria-label="Show">${[["","All",kept.length],...Object.entries(SORTS).map(([k,[name]])=>[k,name,n(k)])].filter(x=>x[2]).map(([k,name,c])=>`<button type="button" class="chip" data-act="sort" data-k="s${k}" data-v="${k}" aria-pressed="${k===sortBy}">${name} <span class="dust">${c}</span></button>`).join("")}</div>
      <div class="grid kept">${kept.filter(e=>!sortBy||e.kind===sortBy).map(e=>`<article class="tile"><button type="button" class="open" data-act="entry" data-id="${e.id}" data-k="e${e.id}">${keptPic(e)}<h3>${esc(e.name)}</h3><p class="dust small">${keptLine(e)}</p></button>${e.sample?listen(e.sample.wav,"Hear "+esc(e.name)):""}</article>`).join("")}</div>`);
}

// ---- one entry ----
function openEntry(id){
  const e=kept.find(e=>e.id===id), d=$("#dialog"), lang=navigator.language.slice(0,2);
  E={id:"",kind:sortBy||"person",name:"",look:"",speed:1,image:null,sample:null,voice:"",face:null,...e,lang:O.langs[lang]?lang:"en",photo:null,recording:null,without:[],agreed:false,touched:false,working:"",heard:""};
  E.said=E.read=READ[E.lang]||""; E.say=LINES[E.lang]||LINES.en;
  d.className="vox entry"; d.oncancel=leaving; d.onclose=()=>{stopTaking(true); if(playing) hear(playing); for(const f of [E.photo,E.recording]) if(f) URL.revokeObjectURL(f.url); E=null; d.oncancel=null; d.innerHTML="";};
  paintEntry(); d.showModal(); d.querySelector("[data-l=name]").focus();
}
const leaving=e=>{if(E.touched&&!confirm("Close without saving?")) e.preventDefault();};
function paintEntry(){
  const d=$("#dialog"), person=E.kind==="person", photo=E.photo?.url||E.image, sound=E.recording?.url||E.sample?.wav, a=document.activeElement, focus=d.contains(a)&&a.dataset.k, at=d.scrollTop, off=E.working?" disabled":"";
  const picture=E.kind==="voice"?"":`<div class="entrypic"><span class="pic">${photo?`<img src="${esc(url(photo))}" alt="${esc(E.name)}">`:icon(SORTS[E.kind][1])}</span><div>${drop("photo",photo?"Another photo":person?"Add a photo":"Add a picture","image/*")}`
    +(person?E.face===false&&!E.photo?`<p class="note warn small">Slate cannot find a face in this photo. Take one where the face is large and turned to the camera.</p>`:`<p class="dust small">One face, large, turned to the camera, in soft light. Slate draws this person from it in every scene.</p>`:"")
    +(photo?`<button type="button" class="quiet" data-act="unphoto">Remove the photo</button>`:"")+`</div></div>`;
  const recorder=taking?`<div class="taking"><p class="read">${esc(E.read)}</p><div class="btnrow"><button type="button" class="stop" data-act="stoprec" data-k="rec">Stop</button><meter id="level" min="0" max="1" aria-label="Loudness"></meter><output id="taken">0:00</output></div></div>`
    :`<div class="tools"><button type="button" data-act="startrec" data-k="rec">${icon("voice")}${sound?"Record again":"Record now"}</button><button type="button" data-act="pickvoice">${icon("upload")}Use a recording</button><input type="file" name="recording" accept="${ACCEPT.voice}" aria-label="A recording" hidden></div>
      ${E.recording?.own===false?field("What is said in it (optional, makes the copy better)",`<textarea data-l="said">${esc(E.said)}</textarea>`)
        :E.recording||E.sample?"":`<div class="field"><label for="reading">You will read this aloud. Change it if you like</label><textarea id="reading" data-l="read" placeholder="Two or three sentences in your own language">${esc(E.read)}</textarea></div>${field("Language",`<select data-l="lang">${langs(E.lang)}</select>`)}`}`;
  const voice=!likely(E)?"":`<h3>Voice</h3>`+(sound||E.voice?`<div class="mine">${sound?listen(sound):icon("voice")}<span>${E.recording?esc(E.recording.name):E.sample?esc(E.sample.name):"A voice from VoiceStudio"}</span><button type="button" class="quiet" data-act="unsound">Remove</button></div>`:"")+recorder;
  const asks=likely(E)&&(E.recording||E.photo&&person);
  d.innerHTML=`<div class="shead"><h2>${E.id?esc(E.name):"Add to the library"}</h2><button type="button" class="icon quiet" data-act="leave" aria-label="Close">${icon("x")}</button></div><form id="entry">`
    +(E.id?"":`<div class="seg" role="group" aria-label="What it is">${Object.entries({person:"Person",place:"Place",object:"Thing",voice:"Only a voice"}).map(([k,n])=>`<button type="button" data-act="entrykind" data-k="k${k}" data-v="${k}" aria-pressed="${k===E.kind}">${n}</button>`).join("")}</div>`)
    +picture+field("Name",`<input type="text" data-l="name" required maxlength="60" value="${esc(E.name)}" placeholder="${{person:"Ada",place:"The lighthouse",object:"The brass key",voice:"My voice"}[E.kind]}">`)
    +(E.kind==="voice"?"":field(person?"How they look":"What it looks like",`<textarea data-l="look" placeholder="${{person:"Age, hair, face, clothes",place:"Building, colours, light, weather",object:"Material, colour, shape, size"}[E.kind]}">${esc(E.look)}</textarea>`)+(photo?`<div class="tools"><button type="button" data-act="describe"${off}>${icon("spark")}${E.working==="describe"?"Looking at it…":"Describe it from the photo"}</button></div>`:""))
    +voice+(asks?`<label class="check"><input type="checkbox" required data-l="agreed"${E.agreed?" checked":""}><span>This is me, or this person agreed to it<small>Copying a face or a voice without permission can be against the law.</small></span></label>`:"")
    +`<div class="end">${E.id?`<button type="button" class="quiet" data-act="unkeep">${icon("trash")}Delete</button>`:""}<button class="primary"${off||(taking?" disabled":"")}>${E.working==="save"?"Saving…":E.id?"Save":"Add to the library"}</button></div></form>`
    +(E.id&&E.sample&&!E.recording&&!taking?`<h3>Hear this voice say something</h3>${field("Any words",`<textarea data-l="say">${esc(E.say)}</textarea>`)}${field("Language",`<select data-l="lang">${langs(E.lang)}</select>`)}<div class="btnrow"><button type="button" data-act="say"${off}>${icon("play")}${E.working==="say"?"Speaking…":"Speak"}</button>${E.heard?listen(E.heard):""}</div>`:"");
  d.scrollTop=at; if(focus) d.querySelector(`[data-k="${focus}"]`)?.focus();
}
const working=async(what,fn)=>{ // one thing at a time; the dialog may be closed, or show another entry, when it is done
  if(E.working) return; const mine=E; E.working=what; paintEntry();
  try{return await fn(mine);}catch(e){oops(e);}finally{mine.working=""; if(E===mine) paintEntry();}
};
async function sendEntry(mine){
  const f=new FormData(), {id,kind,name,look,speed,without}=mine, photo=kind!=="voice"&&mine.photo, recording=likely(mine)&&mine.recording;  // a file chosen before the kind was changed is not sent
  for(const [k,v] of Object.entries({id,kind,name,look,speed})) f.append(k,v);
  if(photo) f.append("photo",photo.file,photo.name); if(recording){f.append("recording",recording.file,recording.name); f.append("said",mine.said);} without.forEach(w=>f.append("without",w));
  const e=await api("/library",f); for(const x of [mine.photo,mine.recording]) if(x) URL.revokeObjectURL(x.url);
  if(playing.startsWith("blob:")) hear(playing);
  Object.assign(mine,e,{photo:null,recording:null,without:[],touched:false,agreed:false}); await loadKept(); if(page==="library") paintKept(); return e;
}
const saveEntry=()=>working("save",async mine=>{const fresh=!mine.id, heard=mine.recording&&likely(mine); await sendEntry(mine); if(mine===E&&!heard) $("#dialog").close(); toast(fresh?`${mine.name} is in your library.`:"Saved.");});  // a new voice stays open: the next thing is to hear it

// ---- recording a voice ----
async function take(){
  if(taking||E.working) return; if(E.sample||E.recording){E.read=E.read||READ[E.lang]||"";}
  let stream; try{stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:false,noiseSuppression:false}});}catch(e){return toast(e.name==="NotFoundError"?"No microphone was found.":"Slate may not use the microphone. Allow it in the address bar of your browser.");}
  if(!E||taking) return stream.getTracks().forEach(t=>t.stop());  // closed while the browser asked
  if(playing) hear(playing);
  const mine=E, parts=[], rec=new MediaRecorder(stream), ctx=new AudioContext(), ear=ctx.createAnalyser(), wave=new Float32Array(ear.fftSize), t0=performance.now(); ctx.createMediaStreamSource(stream).connect(ear);
  taking={rec,drop:false}; rec.ondataavailable=e=>parts.push(e.data);
  rec.onstop=()=>{const {drop}=taking; taking=null; stream.getTracks().forEach(t=>t.stop()); ctx.close(); if(drop||E!==mine) return;
    const file=new Blob(parts,{type:rec.mimeType}), sec=(performance.now()-t0)/1000, whole=sec<TAKE_MAX&&mine.read.length/sec<22;  // nobody reads faster: they stopped early, and wrong words spoil the copy
    setSound({file,name:"Recorded here",url:URL.createObjectURL(file),own:true},whole?mine.read:"");};
  rec.start(); paintEntry();
  const tick=()=>{if(taking?.rec!==rec) return; const sec=(performance.now()-t0)/1000; ear.getFloatTimeDomainData(wave); const m=$("#level");
    if(m){m.value=Math.min(1,Math.max(...wave.map(Math.abs))*1.4); $("#taken").textContent=clock(Math.floor(sec));} if(sec>=TAKE_MAX) return stopTaking(); requestAnimationFrame(tick);}; tick();
}
function stopTaking(drop=false){if(taking&&taking.rec.state!=="inactive"){taking.drop=drop; taking.rec.stop();}}
function setSound(r,said){if(E.recording) URL.revokeObjectURL(E.recording.url); Object.assign(E,{recording:r,said,touched:true,heard:""}); paintEntry();}
document.addEventListener("change",e=>{
  const el=e.target, file=el.files?.[0]; if(!E||!el.closest("#dialog")) return;
  if(el.name==="photo"&&file){if(E.photo) URL.revokeObjectURL(E.photo.url); Object.assign(E,{photo:{file,name:file.name,url:URL.createObjectURL(file)},touched:true}); paintEntry();}
  if(el.name==="recording"&&file) setSound({file,name:file.name,url:URL.createObjectURL(file),own:false},"");
  if(el.dataset.l==="lang"){if(!E.read||Object.values(READ).includes(E.read)) E.read=READ[E.lang]||""; E.say=LINES[E.lang]||E.say; paintEntry();}
});
function typedEntry(k,v){E[k]=v; if(k!=="say"&&k!=="lang") E.touched=true;}

// ---- between the library and the open film ----
function bringDialog(id,voice){ // id: the cast member it replaces, or "" for a new one; voice: only the voice (id "" is the narrator)
  const c=F.cast.find(c=>c.id===id), list=kept.filter(e=>voice?speaksUp(e):e.kind!=="voice"&&(!c||e.kind===c.kind)), d=$("#dialog"); d.className="choices"; d.onclose=()=>d.innerHTML=""; d.dataset.member=id; d.dataset.voice=voice?1:"";
  d.innerHTML=`<div class="shead"><h2>${voice?"Whose voice?":c?`Who or what is ${esc(nameless(c))}?`:"Add from your library"}</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>`
    +(list.length?`<div class="grid kept">${list.map(e=>`<div class="tile"><button type="button" class="open" data-act="bringit" data-id="${e.id}">${keptPic(e)}<h3>${esc(e.name)}</h3><p class="dust small">${keptLine(e)}</p></button>${e.sample?listen(e.sample.wav,"Hear "+esc(e.name)):""}</div>`).join("")}</div>`
      :`<div class="empty">${icon("person")}<h2>Nothing fits yet</h2><p>Add people, places, things and voices once, then use them in every film.</p><a class="btn" href="#/library">Open the library</a></div>`);
  d.showModal();
}
async function bring(entry,id,voice){
  const e=kept.find(e=>e.id===entry), had=new Set(F.cast.map(c=>c.id)), fid=F.fid;
  try{await settle(); const v=await api(`/film/${fid}/bring`,{entry,member:id,voice}); if($("#dialog").open) $("#dialog").close(); if(F?.fid!==fid) return;
    if(!voice) member=id||v.cast.find(c=>!had.has(c.id))?.id||member; took(v,voice?`${id?nameless(v.cast.find(c=>c.id===id)):"The narrator"} speaks like ${e?.name||"that"} now.`:`${e?.name||"It"} is in the film.`);}catch(e){oops(e);}
}
async function keep(id){
  const c=F.cast.find(c=>c.id===id), name=c?"":await askText("Save the narrator’s voice","What should it be called? You can then use it in every film.","Save"); if(!c&&!name) return; const fid=F.fid;
  try{await settle(); const v=await api(`/film/${fid}/keep`,{member:id,name}); await loadKept(); if(F?.fid===fid) took(v,`${c?nameless(c):name} is in your library.`);}catch(e){oops(e);}
}
const libraryActs={
  sort:b=>{sortBy=b.dataset.v; paintKept();}, entry:b=>openEntry(b.dataset.id), leave:()=>{const d=$("#dialog"); if(!E.touched||confirm("Close without saving?")) d.close();},
  entrykind:b=>{stopTaking(true); E.kind=b.dataset.v; paintEntry();}, unphoto:()=>{if(E.photo){URL.revokeObjectURL(E.photo.url); E.photo=null;} else{E.image=null; E.face=null; E.without.push("photo");} E.touched=true; paintEntry();},
  unsound:()=>{if(playing) hear(playing); if(E.recording){URL.revokeObjectURL(E.recording.url); E.recording=null;} else{E.sample=null; E.voice=""; E.without.push("voice");} E.touched=true; paintEntry();},
  startrec:take, stoprec:()=>stopTaking(), pickvoice:()=>$("#entry [name=recording]").click(),
  describe:()=>{if($("#entry").reportValidity()) working("describe",async mine=>{if(mine.touched) await sendEntry(mine); mine.look=await jobDone(await api("/describe",{file:mine.image,kind:mine.kind})); mine.touched=true;});},
  say:()=>{if(E.say.trim()) working("say",async mine=>{mine.heard=await jobDone(await api("/voice/try",{text:mine.say,lang:mine.lang,voice:"lib:"+mine.id})); if(E===mine&&playing!==mine.heard) hear(mine.heard);});},
  unkeep:async()=>{const {id,name}=E, d=$("#dialog"); await new Promise(r=>{d.addEventListener("close",r,{once:true}); d.close();}); if(!await ask(`Delete ${name}?`,"It leaves the library. Films that use it keep their own copy.","Delete")) return; try{await api("/library/"+id,undefined,"DELETE"); await loadKept(); paintKept();}catch(e){oops(e);}},
  bring:async b=>{try{await loadKept();}catch(e){return oops(e);} bringDialog(b.dataset.id||"",!!b.dataset.voice);}, bringit:b=>{const d=$("#dialog").dataset; bring(b.dataset.id,d.member,!!d.voice);}, tolibrary:b=>keep(b.dataset.id||""),
  fromphoto:async b=>{const c=someone(b), {fid}=F; toast("Looking at the photo…"); try{await settle(); const look=await jobDone(await api("/describe",{file:c.image,kind:c.kind})); if(F?.fid===fid) change(()=>F.cast.find(x=>x.id===c.id).look=look); toast("Described. Change the words if something is off.");}catch(e){oops(e);}},
};
