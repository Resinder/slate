"use strict";
// Series (series.py): a project whose episodes have the same cast. Its part of "Your work", and a new episode on the page where films begin.
let serials=[], SER=null, serAll=false, serTyped={}, serTelling="";   // the names of all; the one that is open, as GET /series/one says it; are all its people shown?; words about an episode that are not saved yet; how far the writer is
const isSerial=name=>serials.includes(name), keptOf=id=>kept.find(e=>e.id===id);
const serCast=()=>SER.cast.map(c=>({...c,e:keptOf(c.id)})).filter(c=>c.e);
const looksOf=(e,cur)=>opt("","The usual look",cur)+e.looks.filter(l=>l.file).map(l=>opt(l.id,l.name||l.words,cur)).join("");
async function loadSerials(){serials=(await api("/series")).names;}
async function openSerial(){ // what the open project is as a series; painted when it is here
  const name=inProject; if(!isSerial(name)){SER=null; return;} if(SER?.name!==name){SER=null; serAll=false; serTyped={};}
  try{const [s,p]=await Promise.all([api("/series/one?name="+encodeURIComponent(name)),api("/presets"),loadKept()]); if(page==="work"&&inProject===name){SER=s; presets=p.items; paintAll();}}catch(e){oops(e);}
}
function serialPart(){
  if(!isSerial(inProject)) return ""; if(SER?.name!==inProject) return `<p class="dust" role="status">Opening the series…</p>`;
  const all=serCast(), people=all.filter(c=>c.e.kind==="person"), rest=all.filter(c=>c.e.kind!=="person"), some=l=>serAll?l:l.slice(0,12), hidden=all.length-some(people).length-some(rest).length;
  const row=({e,look})=>{const l=e.looks.find(l=>l.id===look), name=esc(e.name); return `<li>${keptPic(l?.small?{...e,image:l.file,small:l.small}:e)}<button type="button" class="quiet who" data-act="entry" data-id="${e.id}" data-k="who${e.id}"><b>${name}</b><span class="dust small">${keptLine(e)}</span></button>${e.sample?listen(e.sample.wav,"Hear "+name):""}
    ${e.kind==="person"&&e.looks.some(l=>l.file)?`<select data-now="${e.id}" data-k="now${e.id}" aria-label="How ${name} looks now">${looksOf(e,look)}</select>`:""}<button type="button" class="quiet icon" data-act="serout" data-id="${e.id}" data-k="out${e.id}" title="Take out of the series" aria-label="Take ${name} out of the series">${icon("x")}</button></li>`;};
  const t=SER.theme, extra=(pic,name,line,tools)=>`<li><span class="pic">${icon(pic)}</span><span class="who"><b>${name}</b><span class="dust small">${line}</span></span>${tools}</li>`;
  return `${SER.newer.length?`<p class="note warn"><b>Newer in the library than in episode ${SER.told.findIndex(x=>x.fid===SER.episodes.at(-1))+1}:</b> ${esc(SER.newer.join(", "))}. <a href="#/film/${SER.episodes.at(-1)}">Open the episode</a> and choose under Cast. The next one begins with what the library has.</p>`:""}<div class="serial"><section><h3>Who is in it</h3><p class="dust small">How each one looks now. The next episode begins with it.</p>${people.length?`<ul class="castrows">${some(people).map(row).join("")}</ul>`:`<p class="dust">Nobody yet. Whoever is in an episode comes here by itself.</p>`}
      <button type="button" data-act="seradd" data-k="seradd" aria-haspopup="dialog">${icon("plus")}Add from the library</button></section>
    <section><h3>What stays the same</h3><p class="dust small">Every new episode begins with it.</p><ul class="castrows">${some(rest).map(row).join("")}
      ${extra("music",t?esc(t.name):"No theme music",t?`Theme music, ${clock(t.sec)}`:"Then each episode gets music of its own",(t?listen("/series/theme/"+t.wav,"Hear the theme"):"")+`<button type="button" class="quiet" data-act="sertheme" data-k="sertheme">${t?"Change":"Choose a file"}</button>`+(t?`<button type="button" class="quiet icon" data-act="sernotheme" title="No theme music" aria-label="No theme music">${icon("x")}</button>`:""))}
      ${extra("look","Preset","Look, format, narrator, music style",`<select data-serpreset data-k="serpreset" aria-label="Preset of the series">${opt("","None",SER.preset)}${presets.map(p=>opt(p.id,p.name,SER.preset)).join("")}</select>`)}</ul></section></div>
    ${hidden>0?`<button type="button" class="quiet" data-act="serall" data-k="serall">Show all ${all.length}</button>`:""}${storyPart()}<h3 class="serworks">Episodes and everything else in it</h3>`;
}
function storyPart(){
  const all=SER.told, from=serAll?0:Math.max(0,all.length-4), late=all.some(x=>!x.fresh); if(!all.length) return "";
  return `<section class="sofar"><h3>What has happened so far</h3><p class="dust small">The writer reads this before each new episode. Change what you like: your words are never written over.</p>
    ${from?`<button type="button" class="quiet" data-act="serall" data-k="serearlier">Show the first ${from} too</button>`:""}
    <div class="tellings">${all.slice(from).map((x,i)=>`<div class="field"><label for="told${x.fid}">Episode ${from+i+1}${x.title?`, ${esc(x.title)}`:""}</label><textarea id="told${x.fid}" data-told="${x.fid}" data-k="told${x.fid}" maxlength="1500" placeholder="Nobody has told it yet">${esc(serTyped[x.fid]??x.text)}</textarea><p class="dust small">${x.by==="user"?"Your words. Empty it, and the writer tells it again.":!x.fresh?x.text?"The episode has changed since. The writer tells it again before the next one.":"The writer tells it before the next episode.":x.text?"Told by the writer.":"There is nothing in this episode yet."}${x.here?"":" The film is not here any more."}</p></div>`).join("")}</div>
    ${late||serTelling?`<button type="button" data-act="sertell" data-k="sertell"${serTelling?" disabled":""}>${icon("spark")}${serTelling?esc(serTelling):"Let the writer tell it now"}</button>`:""}</section>`;
}
const serialHead=()=>isSerial(inProject)?`<button type="button" class="primary" data-act="newepisode" data-k="newepisode"${SER?.name===inProject?"":" disabled"}>${icon("plus")}Episode ${(SER?.name===inProject?SER.told.length:0)+1}</button>`
  :`<button type="button" data-act="toseries" data-k="toseries" title="Every new film in it begins with the same people, places, voices and settings">${icon("copy")}Make this a series</button>`;
async function serSay(more){const name=SER.name; try{const s=await api("/series/change",{name,...more}); if(SER?.name===name) SER=s;}catch(e){oops(e);} if(page==="work") paintAll();}
async function serTold(fid,text){const name=SER.name; try{const s=await api("/series/story",{name,fid,text}); if(serTyped[fid]===text) delete serTyped[fid]; if(SER?.name===name) SER=s;}catch(e){oops(e);} if(page==="work") paintAll();}
document.addEventListener("input",e=>{if(e.target.dataset.told) serTyped[e.target.dataset.told]=e.target.value;});
document.addEventListener("change",e=>{const d=e.target.dataset; if(d.told) return serTold(d.told,e.target.value); if(d.now) serSay({looks:{[d.now]:e.target.value}}); else if("serpreset" in d) serSay({preset:e.target.value}); else if(d.starts){DRAFT.looks={...DRAFT.looks,[d.starts]:e.target.value};}});
async function serTheme(file){
  const fd=new FormData(); fd.set("name",SER.name); if(file) fd.set("file",file); if(file) lasting(`Reading “${file.name}”…`);
  try{SER=await api("/series/theme",fd); toast(file?"Every new episode begins with this music.":"No theme music any more. The episodes that have it keep it.");}catch(e){oops(e);} if(page==="work") paintAll();
}

// ---- on the page where a film begins ----
function serialBrief(){ // which series the new film belongs to, and how its people look at the beginning
  if(!DRAFT.series||DRAFT.mode!=="film") return "";
  const who=stars().filter(e=>e.kind==="person"&&e.looks.some(l=>l.file));
  return `<div class="ofserial"><p><b>Episode ${DRAFT.episode} of “${esc(DRAFT.series)}”</b><button type="button" class="quiet" data-act="noserial"${writing?" disabled":""}>Not an episode</button></p>${who.length?`<div class="startas">${who.map(e=>`<label><span>${esc(e.name)} begins as</span><select data-starts="${e.id}"${writing?" disabled":""}>${looksOf(e,DRAFT.looks[e.id]||"")}</select></label>`).join("")}</div>`:""}</div>`;
}
function noSerial(){Object.assign(DRAFT,{series:"",episode:0,looks:{}});}
function newEpisode(){
  const all=serCast(), last=all.filter(c=>SER.last.includes(c.id)), p=presets.find(p=>p.id===SER.preset), cast=[...last,...all.filter(c=>!last.includes(c))].slice(0,CAST_MAX);
  Object.assign(DRAFT,{mode:"film",scenes:4,synopsis:"",cta:"",exact:false,each:false,brand:"",series:SER.name,episode:SER.told.length+1,cast:cast.map(c=>c.id),looks:Object.fromEntries(all.map(c=>[c.id,c.look]))}); brief(p); Object.assign(DRAFT.settings,SER.speaks);
  go("#/make/film"); if(all.length>cast.length) toast(`${cast.length} of ${all.length} are chosen. “From your library” changes who is in it.`);
}
Object.assign(worksActs,{
  toseries:async()=>{const name=inProject; try{lasting("Making it a series…"); SER=await api("/series",{name}); await loadSerials(); toast(`“${name}” is a series now. What its people look and sound like is in your library.`); await openSerial();}catch(e){oops(e);}},
  newer:b=>newerDialog(b.dataset.id), neweryes:b=>newerDo(b.dataset.id,true), newerno:b=>newerDo(b.dataset.id,false),
  newepisode:newEpisode, serall:()=>{serAll=true; paintAll();}, noserial:()=>{noSerial(); paintBrief(); $("#synopsis").focus();},
  serout:async b=>{const {id}=b.dataset, e=keptOf(id); await serSay({out:[id]}); toast(`${e.name} is not in the series any more. The episodes and the library keep them.`,"serback","Undo"); serBack=id;},
  sertell:async()=>{const {name}=SER; serTelling="The writer reads…"; paintAll(); try{await jobDone(await api("/series/tell",{name}),j=>{if(j.step&&j.step!==serTelling){serTelling=j.step; if(page==="work") paintAll();}});}catch(e){oops(e);} serTelling=""; if(page==="work"&&inProject===name) await openSerial(); if(page==="work") paintAll();},
  serback:()=>{$("#toast").hidden=true; if(SER) serSay({add:[serBack]});},
  sertheme:()=>{const f=document.createElement("input"); Object.assign(f,{type:"file",accept:"audio/*,video/*",onchange:()=>serTheme(f.files[0])}); f.click();}, sernotheme:()=>serTheme(null),
  seradd:()=>{
    const here=new Set(SER.cast.map(c=>c.id)), list=inTurn(kept.filter(e=>e.kind!=="voice"&&!here.has(e.id)),ORDERS,"kept"), d=$("#dialog"); sifts.seradd=""; d.className="choices"; d.onclose=()=>{d.innerHTML=""; $("[data-act=seradd]")?.focus();};
    d.innerHTML=`<div class="shead"><h2>Who and what belongs to the series?</h2>${siftBox("seradd",list.length,"your library",".grid>.tile")}<form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>`
      +(list.length?`<div class="grid kept">${list.map(e=>`<div class="tile"><button type="button" class="open" data-act="serin" data-id="${e.id}">${keptPic(e)}<h3>${esc(e.name)}</h3><p class="dust small">${keptLine(e)}</p></button></div>`).join("")}</div>`:`<p class="dust">Everybody and everything in your library is in it already.</p>`); d.showModal();
  },
  serin:async b=>{const {id}=b.dataset; await closed(); await serSay({add:[id]});},
});
let serBack="";

// ---- newer in the library: the film keeps its copies, and the user decides ----
let NEWER={key:"",items:[]};
const newerKey=()=>F.fid+JSON.stringify(F.cast.map(c=>[c.id,c.saved,c.image,c.sample?.wav,c.looks?.map(l=>l.file)]));
async function lookNewer(){
  const key=newerKey(), f=F.fid; if(NEWER.key===key||!F.cast.some(c=>c.saved)) return; NEWER={key,items:[]};
  try{const {items}=await api(`/film/${f}/newer`); if(F?.fid===f&&NEWER.key===key){NEWER.items=items; if(items.length&&!$("#side").contains(document.activeElement?.closest("input,textarea"))) paintFields();}}catch{NEWER.key="";}
}
const newerSaid=x=>{const w={picture:"another picture",looks:x.looks.length===1?"another picture of one look":"other pictures of its looks",sound:"another sound",voice:"another voice"}; return x.what.map(k=>w[k]).join(" and ");};
function newerNotes(){
  lookNewer(); const here=NEWER.key===newerKey()?NEWER.items:[], done=F.status==="done";
  return here.slice(0,3).map(x=>{const c=F.cast.find(c=>c.id===x.id); return c?`<div class="note warn" role="status"><b>${esc(nameless(c))} is newer in the library:</b> ${newerSaid(x)}. ${done?"This film is finished and stays as it is, unless you take it over.":"This film still has the one from before."}<br><button type="button" data-act="newer" data-id="${x.id}" data-k="newer${x.id}" aria-haspopup="dialog">Compare</button><button type="button" class="quiet" data-act="newerno" data-id="${x.id}">Leave it as it is</button></div>`:"";}).join("")+(here.length>3?`<p class="dust small">And ${here.length-3} more, after these.</p>`:"");
}
function newerDialog(id){
  const x=NEWER.items.find(x=>x.id===id), c=F.cast.find(c=>c.id===id), d=$("#dialog"), name=esc(nameless(c)), n=x.scenes, pair=(was,now,what)=>`<div class="versus"><figure><span class="pic">${was?`<img src="${esc(url(was))}" alt="">`:""}</span><figcaption class="dust small">${what} in this film</figcaption></figure><figure><span class="pic"><img src="${esc(now)}" alt=""></span><figcaption class="small">${what} in the library</figcaption></figure></div>`;
  d.className="overtake"; d.onclose=()=>{d.innerHTML=""; $(`[data-k="newer${id}"]`)?.focus();};
  const say=[n?`${n===1?"One scene is":n+" scenes are"} drawn again${x.sec>60?`, about ${Math.round(x.sec/60)} min for the videos`:""}.`:"",x.lines?`${x.lines===1?"One line is":x.lines+" lines are"} spoken again.`:"",n||x.lines?"That happens when you render the next time. Until then you can undo it.":"No scene has to be made again."].filter(Boolean).join(" ");
  d.innerHTML=`<div class="shead"><h2>Take over the newer ${name}?</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>
    ${x.what.includes("picture")?pair(c.image,x.image,"The picture"):""}${x.looks.map(l=>pair(l.was,l.image,`“${esc(l.name)}”`)).join("")}${x.what.includes("voice")||x.what.includes("sound")?`<p>${x.what.includes("voice")?"The voice":"The sound of this place"} is another one, too. ${listen(c.sample.wav,"Hear the one in this film")} in this film, ${listen(x.sample,"Hear the one in the library")} in the library.</p>`:""}
    <p>${say}</p><div class="end"><button type="button" data-act="newerno" data-id="${id}">Leave it as it is</button><button type="button" class="primary" data-act="neweryes" data-id="${id}">Take it over</button></div>`; d.showModal();
}
async function newerDo(id,take){
  const {fid}=F, name=nameless(F.cast.find(c=>c.id===id)); if($("#dialog").open) await closed();
  try{await settle(); const v=await api(`/film/${fid}/newer`,{member:id,take}); if(F?.fid!==fid) return; NEWER.key=""; if(take){took(v,""); toast(`This film has the newer ${name} now.`,"undo","Undo");}else took(v,`${name} stays as it is here. You hear of it again when the library changes once more.`);}catch(e){oops(e);}
}
