"use strict";
// The rooms that make one thing without a film: a video, a picture, a logo, a poster, a 3D model, music, a voice. The form is on the left, the result on the right, the earlier ones below it.
const Q={kind:"video",topic:""}, LEFT={};     // the open form; what was typed in the other rooms
const QUICK={video:["What do you want to see?","A red fox crossing a frozen lake at dawn, low sun"],image:["What do you want to see?","A ceramic coffee cup on wet stone, morning light"],
  logo:["What should the mark show?","A lighthouse, seen from the side. Leave empty for a logo of letters only."],
  poster:["What is it for?","The opening of a small coffee house in Kadıköy on Saturday. First cup free."],
  object:["What is the object?","A fern in a clay pot"],
  music:["What should it sound like?","Slow lo-fi beat with rain on a window"],voice:["What should be said?","Welcome back. Tonight we walk along the old harbour."]};
let onShow="";                                // the result on show; without one it is the newest
function roomPage(room,id=""){
  const same=page==="quick"&&Q.kind===room.kind; onShow=id;
  if(!same){
    page="quick"; document.title=room.name+" · Slate Studio";
    app.innerHTML=`<div class="page quick"><form id="quick"></form><div class="out"><div id="orders" aria-live="polite"></div><div id="result"></div><div id="edit"></div><div id="library"></div></div></div>`; openRoom(room.kind);
  }
  paintOrders(); paintLibrary().then(()=>{if(!id) return; innerWidth<=900?$("#result")?.scrollIntoView():$("main").scrollTo(0,0);}); unpack();
}
// ---- the form: each room keeps what was typed while another one is open; files cannot be kept ----
function pickShape(form,v){
  const all=[...form.querySelectorAll("[data-act=fmt]")]; if(!all.some(b=>b.dataset.v===v)) return;  // a size that has no tile
  form.elements.fmt.value=v; all.forEach(b=>b.setAttribute("aria-pressed",b.dataset.v===v));
}
const PICTURES=[["1024x1024","Square"],["896x1120","Post 4:5"],["832x1216","Portrait 2:3"],["1216x832","Photo 3:2"],["1280x720","Wide 16:9"],["720x1280","Tall 9:16"],["1536x640","Banner 21:9"]];
const picks=o=>Object.fromEntries(Object.keys(CHOICES).filter(k=>o[k]).map(k=>[k,o[k]]));
const typedIn=()=>({...Object.fromEntries([...new FormData($("#quick"))].filter(([,v])=>typeof v==="string")),...picks(Q)});
function openRoom(kind,v=LEFT[kind]||{}){for(const k in CHOICES) delete Q[k]; Object.assign(Q,{kind,topic:v.topic||"",...picks(v)}); paintQuick(); fillForm(v);}
function fillForm(v){
  const form=$("#quick"), usual=el=>el.type==="checkbox"?el.defaultChecked:el.tagName==="SELECT"?([...el.options].find(o=>o.defaultSelected)||el.options[0])?.value:el.defaultValue;
  for(const el of form.elements){
    if(!(el.name in v)||el.type==="file") continue; const x=String(v[el.name]); if(el.name==="fmt"){pickShape(form,x); continue;}
    if(el.type==="checkbox") el.checked=!!v[el.name]; else if(el.tagName!=="SELECT"||[...el.options].some(o=>o.value===x)) el.value=x;
    if(el.type==="range") el.previousElementSibling.textContent=x+el.dataset.unit;
  }
  formManners(form); paintBrushes();
  form.querySelectorAll("details").forEach(d=>{d.open=[...d.querySelectorAll("[name]")].some(el=>el.type!=="file"&&(el.type==="checkbox"?el.checked:el.value)!==usual(el));});
}
function refreshForm(){ // the models are known now, and some choices need one
  const form=$("#quick"), a=document.activeElement, name=form.contains(a)&&a.name, at=a.selectionStart; if([...form.querySelectorAll("[type=file]")].some(f=>f.files.length)) return;
  const v=typedIn(); paintQuick(); fillForm(v); if(name){const el=form.elements[name]; el?.focus(); if(el?.tagName==="TEXTAREA") el.setSelectionRange(at,at);}
}
const drop=(name,said,accept,more="",text=noMouse?said.replace(/: drop or paste .*/,""):said)=>`<div class="dropzone">${icon("upload")}<span>${text}</span><input type="file" name="${name}" aria-label="${text}" accept="${accept}"${more}><button type="button" class="quiet icon" data-act="nofile" title="Remove" aria-label="Remove the file">${icon("x")}</button></div>`;
async function fitShape(form){ // what is made takes the shape of the picture or video it starts from; else its edges would be cut away
  const own=form.elements.file, file=own?.files[0], to=form.elements.fmt||form.elements.size; if(!file||!to) return;
  const r=await proportion(file); if(!r||own.files[0]!==file) return;
  const still=!isVideo(file), sizes=to.name==="size"?PICTURES.map(([v,n])=>{const [w,h]=v.split("x"); return {name:v,said:n.match(/\S+$/)[0],w,h};}):O.formats.filter(f=>!/ HD /.test(f.name)||!still&&!form.elements.restyle?.checked);  // drawing takes much longer in HD, keeping a video does not
  const f=nearest(sizes,r); if(to.value===f.name) return;
  if(to.name==="size") to.value=f.name; else pickShape(form,f.name); form.dataset.fits=f.name; toast(`Format ${f.said||f.name.match(/\d+:\d+/)[0]}, like your ${still?"picture":"video"}.`);
}
function showFile(el){ // what a drop zone holds
  const box=el.closest(".dropzone"), files=[...el.files]; box.classList.toggle("full",!!files.length);
  box.querySelector("span").textContent=files.map(f=>f.name).join(", ")||el.getAttribute("aria-label");
  box.firstElementChild.outerHTML=files[0]&&kindOf(files[0])==="image"?`<img src="${URL.createObjectURL(files[0])}" alt="">`:icon(files.length?"check":"upload");
  if(el.name==="file"&&el.form.id==="quick") fitShape(el.form);
}
const songFields=d=>`<div class="pair">${field("Tempo (BPM)",`<input type="number" name="tempo" data-auto="1" min="40" max="220" placeholder="Automatic">`)}${field("Time",`<select name="beat">${beats("4")}</select>`)}</div>${field("Key: major sounds bright, minor sad",`<select name="key">${keys("")}</select>`)}`
  +field("Lyrics",`<textarea name="lyrics" placeholder="Leave empty for music without singing."></textarea>`)+field("They sing in",`<select name="lyrics_lang">${langs(d.lang)}</select>`);
const speechFields=d=>`${can("speech")?"":needs("Speech","VoxCPM2")}${field("Voice from your library",`<select name="voice">${voices("")}</select>`)}<div class="tools"><button type="button" data-act="ownvoice">${icon("voice")}Use your own voice</button></div>
  <div class="designed"><div class="pair">${["gender","age","pitch","accent"].map(k=>field({gender:"Gender",age:"Age",pitch:"Tone",accent:"Accent, for English"}[k],`<select name="v_${k}">${opt("","Any","")}${O.voice_design[k].map(w=>opt(w,plain(w),"")).join("")}</select>`)).join("")}</div>
  ${field("Or describe the voice in your own words",`<input type="text" name="v_own" maxlength="200" placeholder="An old sailor, tired and hoarse">`)}</div>
  ${field("How it is said",`<input type="text" name="how" maxlength="120" placeholder="Normally, or: tired but relieved">`)}<div class="manners"></div>
  <div class="pair">${field("Sound of the recording",`<select name="effect">${opt("","Clean","")}${O.voice_effects.map(e=>opt(e,cap(e),"")).join("")}</select>`)}${slide(`name="speed"`,"Pace",1,.5,1.5,.05,"×")}</div><div class="tools">${namesButton()}</div>`;
const voiceArrived=e=>{const el=$("#quick [name=voice]"); if(el&&e.sample) el.innerHTML=voices("lib:"+e.id);};  // kept while a room is open: the room uses it
function paintQuick(){
  const k=Q.kind, d=O.defaults, [ask,hint]=QUICK[k], r=roomOf(k);
  const crafts=list=>`<div class="choices4">${list.map(c=>choice(c,Q[c]||(c==="motion"?"static":""))).join("")}</div>`, change=field("How much AI may change it",`<select name="change">${REMIX.slice(1).map(([v,n])=>opt(v,n,.5)).join("")}</select>`);
  const pictures=`<div class="choices4">${brush("imgmodel",`name="imgmodel"`,"auto")}${brush("lora",`name="lora"`,"")}</div>`;
  $("#quick").innerHTML=`<h1>${r.name}</h1>`
    +(k==="logo"?field("Name",`<input type="text" name="name" maxlength="60" placeholder="As it is written">`)+field("Second line (optional)",`<input type="text" name="tagline" maxlength="90" placeholder="What you do, or since when">`):"")
    +field(ask,`<textarea name="topic"${["logo","image","poster","object"].includes(k)?"":" required"} data-q="topic" placeholder="${hint}">${esc(Q.topic)}</textarea>`)
    +({
      video:()=>crafts(["look","shot","angle","light","lens","motion"])
        +`<div class="field"><span class="lab">Start from your own (optional)</span>${drop("file","A picture or video: drop or paste it, or click",ACCEPT.picture)}</div><p class="note small">A picture is animated. A video stays as it is and gets the voice, music and effects you choose below.</p>`
        +`<details><summary>Change my video</summary>${can("change")?check(`name="restyle"`,false,"Change it as I described above","For example: “make it night”, or “replace the man with the woman from image 1”. The movement stays.")+`<div class="field"><span class="lab">Put these in the video (optional, up to 4)</span>${drop("refs","People, products, places: drop or paste them, or click",ACCEPT.image," multiple")}</div>`:needs("Changing a video","Bernini-R")}</details>`
        +`<div class="pair">${field("Seconds",`<input type="number" name="seconds" min="1" max="60" value="5">`)}${field("Pictures per second",`<select name="fps">${O.fps.map(f=>opt(f.fps,f.fps+(f.fps===d.fps?", cinema":""),d.fps)).join("")}</select>`)}</div>`
        +`<div class="field"><span class="lab">Format</span><input type="hidden" name="fmt" value="${esc(d.fmt)}">${shapes(d.fmt)}</div>${field("Enlarge to",`<select name="upscale">${O.upscales.map(u=>opt(u,u==="None"?"Original size":u,"")).join("")}</select>`)}<div id="fine">${fineDetail(`name="detail"`,false)}</div>`+pictures+animator(`name="vidmodel"`,"auto")
        +`<details><summary>Voice</summary>${field("What is said",`<textarea name="voicetext" placeholder="The video gets longer when the words need it."></textarea>`)}${can("lips")?check(`name="lips"`,false,"The person in my picture says it","The lips move with the words. Start from a picture with a clear face."):needs("A talking picture","LTX-2")}${speechFields(d)}</details>
        <details><summary>Music and effects</summary>${can("effects")?check(`name="sfx"`,false,"Sound effects"):needs("Sound effects","Stable Audio 3")}${check(`name="music"`,false,"Music")}${field("What it should sound like",`<input type="text" name="musicstyle" placeholder="From the description">`)}${songFields(d)}</details>`,
      image:()=>crafts(["look","shot","angle","light","lens"])
        +(can("references")?`<div class="field"><span class="lab">Put these in the picture (optional, up to 4)</span>${drop("refs","People, products, places: drop or paste them, or click",ACCEPT.image," multiple")}</div><p class="note small">Say in your words who is who: “the woman from image 1 holds the bottle from image 2”.</p>`:needs("Putting your own people and products in a picture","FLUX.2 klein"))
        +`<div class="field"><span class="lab">Or redraw a picture (optional)</span>${drop("file","A picture: drop or paste it, or click",ACCEPT.image)}</div><div class="ifown tools">${paintButton("paintmine","","Paint over a part of it")}</div>`+change
        +(can("cutout")?check(`name="cutout"`,false,"Transparent background","Only the subject stays, for a sticker, a shop page or a layout. With a picture above and no words, that picture is kept and just its background goes."):needs("A transparent background","the Cut-out model"))
        +field("Size",`<select name="size">${PICTURES.map(([v,n])=>opt(v,n+" "+v.replace("x","×"),"")).join("")}</select>`)+pictures,
      logo:()=>`<div class="pair">${field("Kind of mark",`<select name="mark">${O.marks.map(m=>opt(m,m,"Symbol")).join("")}</select>`)}${field("Colours",`<select name="colours">${[1,2,3,4].map(n=>opt(n,n===1?"One":n,2)).join("")}</select>`)}</div>`
        +field("Which colours, in words",`<input type="text" name="hues" maxlength="100" placeholder="For example: green and cream">`)
        +`<div class="field"><span class="lab">Start from your own (optional)</span>${drop("file","A sketch or a logo you have: drop or paste it, or click",ACCEPT.image)}</div>`
        +`<div class="ifown">`+field("What to do with it",`<select name="keep">${can("references")?opt("false","Draw it again as a clean mark",""):""}${opt("true","Keep it as it is, as sharp shapes","")}</select>`)+(can("references")?"":needs("Drawing your sketch again","FLUX.2 klein"))+`</div>`
        +`<p class="note small">You choose lettering, layout and exact colours when you see it.</p>`,
      poster:()=>`<p class="note small">The writer makes the words of it, in your language. You can change everything when you see it.</p>
        ${field("Pictures in the post",`<select name="pages">${Array.from({length:10},(_,i)=>opt(i+1,i?`${i+1}, to swipe through`:"One",1)).join("")}</select><p class="dust small">With more than one, the first is the cover and the writer spreads what you say over the others.</p>`)}
        <details><summary>Write the words yourself</summary>${BILLWORDS.map(([w,n,most])=>field(n,`<input type="text" name="${w}" maxlength="${most}">`)).join("")}</details>
        <div class="field"><span class="lab">Your picture (optional)</span>${drop("file","A product, a person, a place: drop or paste it, or click",ACCEPT.image)}</div>`
        +`<div class="ifown">`+field("What to do with it",`<select name="keep">${opt("true","Use it as it is","")}${can("references")?opt("false","Put what it shows into a new picture",""):""}</select>`)+(can("references")?"":needs("Putting it into a new picture","FLUX.2 klein"))+`</div>`
        +field("What the picture shows",`<input type="text" name="picture" maxlength="300" placeholder="Automatic">`)
        +(brandList().length?field("Brand",`<select name="brand">${brandOptions("")}</select>`):"")
        +`<div class="pair">${field("Layout",`<select name="style">${Object.entries(O.poster_styles).filter(([s])=>s!=="cut"||can("cutout")).map(([s,n])=>opt(s,n,"photo")).join("")}</select>`)}${field("Lettering",`<select name="font">${opts(O.lettering,"Heavy")}</select>`)}</div>`
        +`<div class="field"><span class="lab">Your logo (optional)</span>${drop("logo","A logo: drop or paste it, or click",ACCEPT.image)}<button type="button" class="quiet" data-act="ourlogo" data-to="form">${icon("logo")}Take one you made here</button></div>`,
      object:()=>(can("solid")?"":needs("A 3D model","TRELLIS.2"))
        +`<div class="field"><span class="lab">Start from a picture (optional)</span>${drop("file","A photo of the object: drop or paste it, or click",ACCEPT.image)}</div>`
        +`<div class="ifown">`+field("What to do with it",`<select name="keep">${opt("true","Use it as it is","")}${can("references")?opt("false","Draw it again first, as I say above",""):""}</select>`)+(can("references")?"":needs("Drawing it again first","FLUX.2 klein"))+`</div>`
        +(can("references")?check(`name="label"`,false,"It has a label or print","For bottles, boxes and cans: the sides that the picture does not show come out clean, without garbled letters. This also takes off wear and grain."):"")
        +`<p class="note small">Best is one object, seen as a whole and a little from the side. That side looks as in the picture, print and all; the others are made up. A flat drawing stays flat.</p>`,
      music:()=>genres(Q.topic)+field("Seconds",`<input type="number" name="musicseconds" min="5" max="240" value="30">`)+songFields(d)
        +`<div class="field"><span class="lab">Start from a song (optional)</span>${drop("file","A song: drop or paste it, or click",ACCEPT.music)}</div>`+change,
      voice:()=>speechFields(d),
    })[k]()+`<div class="send"><label class="pill" title="How many">${icon("copy")}<select name="count" aria-label="How many">${[1,2,3,4].map(n=>opt(n,n+"×",1)).join("")}</select></label><button class="primary">Make ${{image:"the picture",voice:"the voice",music:"the music",logo:"the logo",poster:"the poster",object:"the 3D model"}[k]||"the video"}</button></div>`;
}
async function order(fd){
  const kind=fd.get("kind"), {job_id:id}=await api({logo:"/logo",poster:"/poster",object:"/object"}[kind]||"/generate",fd); going.push({id,kind,title:(fd.get("name")||fd.get("head")||fd.get("topic")||fd.get("file")?.name||"").slice(0,80)}); watch(); gather(id);
}
async function quickGo(form){
  const fd=new FormData(form), size=fd.get("size"), count=+fd.get("count")||1, kind=Q.kind; fd.delete("count"); fd.set("kind",kind); for(const k of ["file","logo"]) if(!fd.get(k)?.size) fd.delete(k);
  if(kind==="logo"&&!fd.get("file")&&!(fd.get("name")+fd.get("topic")).trim()) return toast("Give a name, or say what the mark should show.");
  if(kind==="object"&&!fd.get("topic").trim()&&!(fd.get("file")&&fd.get("keep")==="true")) return toast("Say what the object is, or choose a picture of it.");
  if(kind==="poster"&&!BILLWORDS.some(([k])=>fd.get(k).trim())&&!fd.get("topic").trim()) return toast("Say what the poster is for, or write its words yourself.");
  if(kind==="image"&&!fd.get("topic").trim()&&!(fd.get("cutout")&&fd.get("file"))) return toast(fd.get("cutout")?"Say what you want to see, or choose the picture that should lose its background.":"Say what you want to see.");
  const refs=fd.getAll("refs").filter(f=>f.size); fd.delete("refs"); if(refs.length>4) return toast("Choose up to four pictures."); refs.forEach(f=>fd.append("refs",f));
  if(size){const [w,h]=size.split("x"); fd.set("fmt","Custom"); fd.set("cw",w); fd.set("ch",h);}
  if(kind==="video"||kind==="image") for(const k in CHOICES) if(Q[k]&&k!=="enter") fd.set(k,Q[k]);
  fd.set("instruct",instruct(Object.fromEntries(["gender","age","pitch","accent","own"].map(k=>[k,fd.get("v_"+k)||""])))); if(!fd.get("tempo")) fd.delete("tempo");
  if(fd.get("lips")&&!(fd.get("file")&&fd.get("voicetext").trim())) return toast("A talking picture needs a picture and something to say.");
  if(fd.get("restyle")&&!fd.get("file")) return toast("Choose the video that should be changed.");
  const b=form.querySelector(".send .primary"); b.disabled=true;  // a large file takes a while to arrive
  try{for(let i=0;i<count;i++){if(count>1) fd.set("take",i+1); await order(fd);}}catch(e){oops(e);} b.disabled=false;
  if(page!=="quick"||Q.kind!==kind) return;
  if(onShow) location.hash="#/make/"+roomOf(kind).id;  // the new one is shown when it is ready
  if(innerWidth<=900) $("#orders").scrollIntoView({block:"center"});
}

// ---- orders that are not finished: {id,kind,title,step,error}; they outlive a reload ----
let going=[], qTimer=0, latest=null; try{const l=JSON.parse(localStorage.getItem("slate.quick")); if(Array.isArray(l)) going=l;}catch{}
async function watch(){
  localStorage.setItem("slate.quick",JSON.stringify(going)); paintOrders();
  for(const g of going.filter(g=>!g.error)){
    let j; try{j=await api("/status/"+g.id);}catch{continue;}
    if(j.status==="running") g.step=j.step; else if(j.status==="error") g.error=j.error||"The engine stopped.";
    else if(j.status==="unknown"){ // Slate was started again since then
      let all; try{all=(await api("/gallery")).items;}catch{continue;}
      if(!all.some(x=>x.id===g.id)) g.error="Slate Studio was started again before this was made. Order it again."; else if(going.includes(g)){going=going.filter(x=>x!==g); arrived(g);}
    }
    else if(going.includes(g)){going=going.filter(x=>x!==g); if(j.status==="done") arrived(g);}
  }
  localStorage.setItem("slate.quick",JSON.stringify(going)); paintOrders();
  clearTimeout(qTimer); if(going.some(g=>!g.error)) qTimer=setTimeout(watch,1500);
}
function arrived(g){
  const r=roomOf(g.kind); latest=g; if(page==="quick"||page==="flow") paintLibrary(); else if(page==="home"||page==="work") paintWork();
  if(page==="quick"&&Q.kind===g.kind&&!onShow||page==="flow"&&flow?.id===g.flow&&!flowShown) aloud("Ready."); else toast(`${r.name} is ready.`,"showlatest","Show");
}
const paintOrders=()=>put($("#orders"),going.map((g,i)=>g.error?`<div class="fail" role="alert"><span><b>${esc(g.title)}</b> ${esc(g.error)}</span><button type="button" class="quiet icon" data-act="qdrop" data-id="${g.id}" aria-label="Close">${icon("x")}</button></div>`
  :`<div class="now"><span class="live">${roomOf(g.kind).name}</span><span class="what">${esc(g.title)}</span><span class="dust small">${esc(g.step||"Waiting for its turn")}</span>${i?"":tellButton()}<button type="button" class="stop" data-act="qstop" data-id="${g.id}" data-k="q${g.id}">Stop</button></div>`).join(""));

// ---- the result, large, and the earlier ones ----
let library=[];                               // everything made outside a film, of every kind
const IDEAS={video:["A red fox crossing a frozen lake at dawn, low sun, breath in the cold air","Steam rising from a street kitchen at night, neon in the puddles","A paper boat drifts down a flooded alley, seen from very low"],
  image:["A ceramic coffee cup on wet stone, morning light, product photo","A cinema poster for a story about a lighthouse, without text","A fisherman's hands mending a blue net, close"],
  logo:["A lighthouse, seen from the side, its beam a simple wedge","A fox curled up into a circle","A coffee bean that is also a sunrise"],
  poster:["The opening of a small coffee house on Saturday. The first cup is free.","A summer concert in the park: jazz, free entry, bring a blanket","Winter sale of a bicycle shop, up to 40% off until Sunday"],
  object:["A fern in a clay pot","A small robot toy made of wood, with round eyes","A brown leather handbag with a brass buckle"],
  music:["Slow lo-fi beat, rain on a window","Epic orchestra, slow build, one deep drum","Upbeat funk with a clean guitar, thirty seconds for an ad"],
  voice:["Welcome back. Tonight we walk along the old harbour.","Fresh bread, every morning from five. Come in while it is warm.","Nobody had opened that door for forty years. Until today."]};
async function paintLibrary(){clearTimeout(pollTimer); try{library=(await api("/gallery")).items;}catch{if(page==="quick"||page==="flow") pollTimer=setTimeout(paintLibrary,4000); return;} if(page==="quick") paintResult(); else if(page==="flow") flowResult();}
const penButton=(x,name="")=>`<button type="button" class="quiet${name?"":" icon"}" data-act="rename" data-id="${x.id}" data-title="${esc(x.title)}" title="Rename" aria-label="Rename ${esc(x.title.slice(0,60))}">${icon("pen")}${name}</button>`;
const moreActs=x=>`${usesOf([x.kind]).length?`<button type="button" popovertarget="deeds" data-act="usemenu" data-id="${x.id}" data-k="usemenu" aria-haspopup="menu">${icon("spark")}Go on with it</button>`:""}${x.asked?`<button type="button" class="quiet" data-act="reuse" data-id="${x.id}" title="Put its words and settings back into the form">${icon("undo")}Reuse settings</button>`:""}
      ${x.kind==="logo"||x.kind==="poster"?penButton(x,"Rename"):""}<button type="button" class="quiet" data-act="remove" data-id="${x.id}" data-title="${esc(x.title.slice(0,60))}">${icon("trash")}Delete</button>`;
const madeFigure=x=>{const u=url(x.file); return `<figure class="made">${x.type==="video"?`<video src="${u}" controls loop playsinline aria-label="${esc(x.title)}"></video>`:x.type==="image"?`<img${x.clear} src="${u}" alt="${esc(x.title)}">`:x.type==="model"?solidHtml(x):`<div class="sounding">${x.media}</div><audio src="${u}" controls aria-label="${esc(x.title)}"></audio>`}
      <figcaption><div class="flowname"><h2>${esc(x.title)}</h2>${penButton(x)}</div>${x.asked?.topic&&!x.title.startsWith(x.asked.topic.trim())?`<p class="dust small asked">${esc(x.asked.topic)}</p>`:""}<div class="btnrow"><a class="btn primary" href="${u}" download="${esc(saveAs(x))}">${icon("download")}Download</a>${x.type==="model"?`<button type="button" data-act="solidsave" data-id="${x.id}" title="A PNG without a background, from the side you see">${icon("picture")}Save this view</button><button type="button" data-act="solidturn" data-id="${x.id}" aria-haspopup="dialog">${icon("motion")}Turntable video</button>`:""}${x.kind==="image"&&!x.clear?paintButton("paintmade",`data-id="${x.id}"`):""}${moreActs(x)}</div></figcaption></figure>`;};
const putMade=(list,x)=>put($("#library"),list.length>1?`<div class="shelf"><h2>Made here</h2><span class="dust small">${list.length}</span></div>${tilesOf(list,y=>workTile(y,"",y.id===x.id))}`:"");
function paintResult(){
  const r=roomOf(Q.kind), list=library.filter(x=>x.kind===Q.kind).map(clipWork), x=list.find(x=>x.id===onShow)||list[0], own=x&&(x.kind==="logo"||x.kind==="poster");  // these stay open for changes: logo.js, poster.js
  put($("#result"),!x?`<div class="empty">${icon(r.pic)}<h2>${r.line}</h2><p>Describe it on the left, or begin with one of these.</p><div class="examples">${IDEAS[Q.kind].map(e=>`<button type="button" data-act="idea">${icon("spark")}<span>${esc(e)}</span></button>`).join("")}</div></div>`:own?""
    :madeFigure(x)); showLogo(x?.kind==="logo"?x:null); showPoster(x?.kind==="poster"?x:null);
  putMade(list,x);
}
// the drawn sound shows where it is, and a click on it goes there; the player below it does the same for the keyboard
document.addEventListener("timeupdate",e=>{const w=e.target.previousElementSibling; if(w?.matches(".sounding")) w.style.setProperty("--at",e.target.currentTime/(e.target.duration||1));},true);
document.addEventListener("click",e=>{const w=e.target.closest(".sounding"), a=w?.nextElementSibling; if(!a?.duration) return; const box=w.getBoundingClientRect(); a.currentTime=a.duration*(e.clientX-box.x)/box.width; a.play();});
const quickActs={
  ownvoice:()=>{openEntry(); E.kind="voice"; paintEntry(); $("#dialog [data-l=name]").focus();},
  idea:b=>{Q.topic=$("#quick [name=topic]").value=b.textContent.trim(); $("#quick [name=topic]").focus();},
  nofile:b=>{const el=b.previousElementSibling; el.value=""; showFile(el); el.focus();},
  qstop:b=>stopJob(b.dataset.id).catch(oops), qdrop:b=>{going=going.filter(g=>g.id!==b.dataset.id); watch();},
  showlatest:()=>go(`#/make/${roomOf(latest.kind).id}/${latest.id}`),
  reuse:b=>{const x=library.find(x=>x.id===b.dataset.id), a=x.asked||{topic:x.title};
    if(a.flow){if(page!=="flow") return go("#/make/flow/"+x.id); flowFill(a.values); $("#flowform").scrollIntoView({block:"start"}); return toast(a.files?"The form is filled in. Choose your own files again.":"The form is filled in. Change what you like.");}
    openRoom(x.kind,{...a,v_own:a.instruct||"",...(a.cw&&{size:`${a.cw}x${a.ch}`})});
    $("#quick").scrollIntoView({block:"start"}); $("#quick [name=topic]").focus({preventScroll:true}); toast(a.files?"The form is filled in. Choose your own files again.":"The form is filled in. Change what you like.");},
};
