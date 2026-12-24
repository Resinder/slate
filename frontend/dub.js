"use strict";
// The dubbing room: #/make/dub starts one and lists them all; #/make/dub/<id> is one of them: its video, its lines to correct, and the new video.
let dub=null, dubNew={lines:{},names:{}}, dubSaving=Promise.resolve(), dubSoon=0, dubEnd=0;  // dubNew: typed, but not saved yet
const dubVoice=new Audio(), tongue=k=>O.langs[k]||k, tongues=(cur,none)=>opt("",none,cur)+langs(cur);
const headcount=n=>`<input type="number" name="people" data-auto="1" min="1" max="20" placeholder="Find out"${n?` value="${n}"`:""}>`;

// ---- all of them ----
const SHOWN=["en","tr","es","ja"];  // the languages of frontend/examples/dub; the first is the original
const dubShown=()=>`<section id="dubshown"><div class="shelf"><h2>Hear an example</h2></div><video controls playsinline preload="none" poster="/static/examples/dub/news.webp" src="/static/examples/dub/en.mp4" aria-label="A cat reads the news"></video>
    <div class="seg" role="group" aria-label="Language of the example">${SHOWN.map((k,i)=>`<button type="button" data-act="dubtry" data-v="${k}" aria-pressed="${!i}">${esc(tongue(k))}</button>`).join("")}</div>
    <p class="note small">Slate Studio made the whole sketch in English, also the voices: they belong to nobody. Then it dubbed it. Listen how both voices stay the same, and the music too.</p></section>`;
function dubsPage(){
  page="dubs"; document.title="Dubbing · Slate Studio";
  app.innerHTML=`<div class="page quick"><form id="dubform"><h1>Dub a video</h1>${can("dub")?"":needs("Listening to a video","the Dubbing models")}${can("speech")?"":needs("Speaking","VoxCPM2")}
    <div class="field"><span class="lab">Your video</span>${drop("file","A video with speech: drop it here or click","video/*,.mkv"," required")}</div>
    ${field("New language",`<select name="to" required>${tongues("","Choose a language")}</select>`)}
    <div class="pair">${field("Spoken now",`<select name="lang">${tongues("","Find out")}</select>`)}${field("How many people speak",headcount(0))}</div>
    ${check(`name="sure" value="true" required`,false,"I may use the voices in this video","They are copied to say the new words. Ask the people who speak.")}
    <button class="primary submit">Listen and translate</button>
    <p class="note small">You correct the words before anybody says them. Music and noises stay, but singing counts as a voice and is lost under the new lines.</p></form><div><div id="dublist"></div>${dubShown()}</div></div>`;
  paintDubs(); unpack();
}
const dubHow=d=>d.step!==null?`<span class="live">${esc(d.step)}</span>`:d.error?`<span class="err">Stopped with an error</span>`:d.ready?`In ${esc(tongue(d.to))}`:d.lines?`${d.lines===1?"One line":d.lines+" lines"} to check`:"Not listened to yet";
async function paintDubs(){
  clearTimeout(pollTimer); let all; try{all=(await api("/dubs")).items;}catch(e){return oops(e);} if(page!=="dubs") return;
  put($("#dublist"),all.length?`<div class="shelf"><h2>Your dubs</h2><span class="dust small">${all.length}</span></div><div class="grid">${all.map(d=>workTile(dubWork(d))).join("")}</div>`
    :`<div class="empty">${icon("voice")}<h2>The same people, another language</h2><p>Slate Studio writes down who says what, translates it, and says it again in their own voices. The sounds behind them stay as they are.</p></div>`);
  if(all.some(d=>d.step!==null)) pollTimer=setTimeout(paintDubs,2000);
}
async function dubGo(form){
  const fd=new FormData(form), b=form.querySelector(".submit"), name=b.textContent; if(!fd.get("people")) fd.delete("people");
  b.disabled=true; b.textContent="Sending the video…";  // a large file takes a while to arrive
  try{location.hash="#/make/dub/"+(await api("/dub",fd)).id;}catch(e){oops(e); b.disabled=false; b.textContent=name;}
}

// ---- one of them ----
async function dubPage(id){
  page="dub"; dub=null; dubNew={lines:{},names:{}}; app.innerHTML=`<p class="page dust">Opening…</p>`;
  let d; try{d=await api("/dub/"+id);}catch(e){oops(e); if(e.status===404) location.hash="#/make/dub"; return;}
  if(location.hash!=="#/make/dub/"+id) return;
  dub=d; document.title=`${d.title} · Slate Studio`;
  app.innerHTML=`<div class="page quick"><div class="dubside"><div><a class="btn quiet" href="#/make/dub">${icon("left")}All dubs</a><h1>${esc(d.title)}</h1><p class="dust" id="dubwhat"></p></div>
    <div id="dubnow"></div><div id="dubtabs"></div><video id="dubplay" aria-label="The dubbed video" controls playsinline preload="metadata"></video><fieldset id="dubmore"></fieldset></div><fieldset id="dublines"></fieldset></div>`;
  const v=$("#dubplay"); v.ontimeupdate=()=>{if(dubEnd&&v.currentTime>=dubEnd) v.pause();}; v.onpause=()=>{dubEnd=0;};
  dubShow(!!d.file); paintDub(); if(d.step!==null) pollTimer=setTimeout(dubPoll,1500);
}
function dubShow(made){ // the new video or the original, at the same moment
  const v=$("#dubplay"), src=made?`${url(dub.file)}?v=${dub.at}`:url(dub.src), at=v.currentTime; if(v.getAttribute("src")!==src){v.src=src; v.currentTime=at;}
  put($("#dubtabs"),dub.file?`<div class="seg" role="group" aria-label="Which video">${[["","Original"],["1","Dubbed"]].map(([k,n])=>`<button type="button" data-act="dubshow" data-v="${k}" data-k="show${k}" aria-pressed="${!!k===made}">${n}</button>`).join("")}</div>`:"");
}
const dubSays=l=>!l.said?"":!l.wav?"Not spoken yet":!l.fresh?"Changed, will be spoken again":esc(l.note);
function dubRow(l,i){
  const k=x=>`data-k="${x}${l.id}"`, words=(f,label,hint)=>`<textarea data-dub="${f}" ${k(f)} maxlength="1000" aria-label="${esc(label)}, line ${i+1}" placeholder="${hint}">${esc(l[f])}</textarea>`;
  const does=(act,ic,label,v="")=>`<button type="button" class="quiet" data-act="${act}" data-v="${v}" ${k(act+v)} aria-label="${label}, line ${i+1}">${icon(ic)}${label}</button>`;
  const time=(f,label)=>`<label>${label}<input type="number" data-dub="${f}" ${k(f)} min="0" max="${dub.seconds}" step=".01" value="${l[f]}" aria-label="${label==="to"?"Ends":"Begins"} at second, line ${i+1}"></label>`;
  return `<li data-id="${l.id}"><div class="dubhead"><select data-dub="who" ${k("who")} aria-label="Who says line ${i+1}">${dub.speakers.map(s=>opt(s.id,s.name,l.who)).join("")}</select>${time("start","from")}${time("end","to")}<span class="dust">s</span><span class="small says">${dubSays(l)}</span></div>
    <div class="pair"><div>${words("text",tongue(dub.lang),"")}${does("dubhear","play","Original")}${does("dubmake","redo","Translate again","translate")}</div>
    <div>${words("said",tongue(dub.to),"Empty: the original voice stays here.")}${l.wav?does("dubsaid","play","New voice"):""}${l.said?does("dubmake","voice",l.wav?"Say it again":"Say it","say"):""}</div></div></li>`;
}
function paintDub(){
  const d=dub, busy=d.step!==null, ls=d.lines;
  $("#dubwhat").textContent=`${d.lang?`${tongue(d.lang)} to `:"To "}${tongue(d.to)}, ${clock(d.seconds)}`; paintDubNow();
  put($("#dubmore"),!ls.length?"":`<h2>Who speaks</h2>${d.speakers.map(s=>`<input type="text" data-dub="name" data-who="${s.id}" data-k="${s.id}" maxlength="60" aria-label="Name of ${esc(s.name)}" value="${esc(s.name)}">`).join("")}
    <details><summary>Another language</summary>${field("New language",`<select name="to">${langs(d.to)}</select>`)}<button type="button" data-act="dubturn">Translate all lines again</button></details>
    <details><summary>Heard wrong?</summary><div class="pair">${field("Spoken now",`<select name="lang">${tongues(d.lang,"Find out")}</select>`)}${field("How many people speak",headcount(d.people))}</div><button type="button" data-act="dublisten">Listen again from the beginning</button></details>`);
  put($("#dublines"),ls.length?`<ol>${ls.map(dubRow).join("")}</ol>`:busy?`<div class="empty">${icon("voice")}<h2>Slate Studio is listening</h2><p>The lines appear here. You can close this page meanwhile.</p></div>`:"");
  $("#dubmore").disabled=$("#dublines").disabled=busy;
}
function paintDubNow(){
  const d=dub, ls=d.lines, todo=ls.filter(l=>l.said&&!l.fresh).length, big=(what,name)=>`<button class="primary" data-act="dubmake" data-v="${what}">${name}</button>`;
  put($("#dubnow"),d.step!==null?`<div class="now"><span class="live">Working</span><span>${esc(d.step)}</span><span class="grow"></span><button class="stop" data-act="dubhalt">Stop</button></div>`
    :(d.error?`<div class="fail" role="alert">${esc(d.error)}</div>`:"")+(!ls.length?big("listen","Listen to the video"):!ls.some(l=>l.said)?big("translate","Translate the lines")
    :d.ready?`<a class="btn primary" href="${url(d.file)}" download="${esc(`${d.title} (${tongue(d.to)}).mp4`)}">${icon("download")}Download the video</a>`
    :big("all",d.file?"Make the video again":"Make the video")+`<p class="dust small">${todo?`Read the lines first. ${todo===1?"One is":todo+" are"} still to be spoken.`:"All lines are spoken."}</p>`));
}
async function dubPoll(){
  clearTimeout(pollTimer); const id=dub.id, had=dub.at; let d=null; try{d=await api("/dub/"+id);}catch(e){if(e.status===404) location.hash="#/make/dub";}
  if(page!=="dub"||dub?.id!==id) return;
  if(d){dub=d; paintDub(); if(d.step===null){if(d.file&&d.at!==had) dubShow(true); if(!d.error) toast("Ready.");}}
  if(dub.step!==null) pollTimer=setTimeout(dubPoll,1500);
}
async function dubStart(body){
  try{await dubSave(); const d=await api(`/dub/${dub.id}/make`,body); if(page!=="dub"||dub.id!==d.id) return; dub=d; paintDub(); clearTimeout(pollTimer); pollTimer=setTimeout(dubPoll,700);}catch(e){oops(e);}
}

// ---- typing: saved after a moment, and before anything else happens ----
const dubOpen=()=>Object.keys(dubNew.lines).length+Object.keys(dubNew.names).length>0;
const dubLine=el=>dub.lines.find(l=>l.id===el.closest("li").dataset.id);
function dubTyped(el){
  const k=el.dataset.dub, time=k==="start"||k==="end", v=time?+el.value:el.value;
  if(k==="name"){if(!v.trim()) return; const id=el.dataset.who; dub.speakers.find(s=>s.id===id).name=dubNew.names[id]=v; document.querySelectorAll(`#dublines option[value="${id}"]`).forEach(o=>o.textContent=v);}
  else{const l=dubLine(el), t={...l,[k]:v}; if(time&&(!el.value||!el.checkValidity()||t.start>=t.end)) return; l[k]=v; (dubNew.lines[l.id]??={})[k]=v;}
  clearTimeout(dubSoon); dubSoon=setTimeout(()=>dubSave().catch(oops),600);
}
function dubLeft(el){ // what cannot be goes back to what it was
  const k=el.dataset.dub;
  if(k==="name") el.value=dub.speakers.find(s=>s.id===el.dataset.who).name;
  else if((k==="start"||k==="end")&&(!el.value||+el.value!==dubLine(el)[k])){el.value=dubLine(el)[k]; toast("A line has to end after it begins, and inside the video.");}
}
const dubSave=()=>dubSaving=dubSaving.catch(()=>{}).then(async()=>{
  clearTimeout(dubSoon); if(!dubOpen()) return; const sent=dubNew, id=dub.id; dubNew={lines:{},names:{}}; let d;
  try{d=await api("/dub/"+id,{lines:Object.entries(sent.lines).map(([id,l])=>({id,...l})),names:sent.names});}
  catch(e){if(e.status!==404){for(const i in dubNew.lines) sent.lines[i]={...sent.lines[i],...dubNew.lines[i]}; Object.assign(sent.names,dubNew.names); dubNew=sent;} throw e;}  // nothing typed is lost: it goes with the next try
  if(page!=="dub"||dub?.id!==id||dubOpen()) return;
  const moved=d.lines.some((l,i)=>l.id!==dub.lines[i].id), many=d.lines.some((l,i)=>!l.said!==!$(`#dublines li[data-id="${l.id}"] [data-v=say]`)); dub=d; paintDubNow();
  if(moved||many&&!$("#dublines").contains(document.activeElement)) return paintDub();
  d.lines.forEach(l=>{$(`#dublines li[data-id="${l.id}"] .says`).innerHTML=dubSays(l);}); $("#dublines")._html=null;  // only this: somebody types here
});
window.addEventListener("beforeunload",e=>{if(dubOpen()){dubSave().catch(()=>{}); e.preventDefault();}});

const dubActs={
  dubtry:b=>{const v=$("#dubshown video"), at=v.ended?0:v.currentTime, src=`/static/examples/dub/${b.dataset.v}.mp4`;  // the same moment, in another language
    for(const x of b.parentElement.children) x.setAttribute("aria-pressed",x===b); if(v.getAttribute("src")!==src){v.src=src; v.currentTime=at;} v.play().catch(()=>{});},
  dubshow:b=>dubShow(!!b.dataset.v), dubhalt:b=>{b.disabled=true; api("/cancel/"+dub.id,{}).catch(oops);},
  dubhear:b=>{const l=dubLine(b), v=$("#dubplay"); dubVoice.pause(); v.pause(); dubShow(false); v.currentTime=l.start; v.play().then(()=>{dubEnd=l.end;}).catch(()=>toast("Your browser cannot play this video."));},
  dubsaid:b=>{$("#dubplay").pause(); dubVoice.src=url(dubLine(b).wav); dubVoice.play().catch(oops);},
  dubmake:b=>dubStart({what:b.dataset.v,line:b.closest("li")?.dataset.id||"",...(b.dataset.v==="listen"?{lang:dub.lang,people:dub.people}:{})}),
  dubturn:async()=>{const to=$("#dubmore [name=to]").value; if(await ask("Translate all lines again?","The new translations replace the ones you see, also those you corrected.","Translate")) dubStart({what:"translate",to});},
  dublisten:async()=>{const lang=$("#dubmore [name=lang]").value, people=+$("#dubmore [name=people]").value||0;
    if(await ask("Listen again?","All lines are written down and translated anew. Your corrections are lost.","Listen again")) dubStart({what:"listen",lang,people});},
};
