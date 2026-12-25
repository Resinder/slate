"use strict";
// Presets: the settings of a film under a name. The dialog is the same for a new film and for the open one.
let presets=[];
const lookOf=style=>Object.keys(O.looks).find(k=>O.looks[k]===style)||"";
const presetLine=({settings:s,style,voice})=>[s.fmt==="Custom"?`${s.cw}×${s.ch}`:s.fmt.replace(/ \(.*/,""),lookOf(style)&&nameOf("look",lookOf(style)),voice&&"with a voice"].filter(Boolean).join(", ");
const closed=()=>new Promise(r=>{const d=$("#dialog"); d.addEventListener("close",r,{once:true}); d.close();});

async function presetDialog(){
  try{presets=(await api("/presets")).items;}catch(e){return oops(e);}
  const d=$("#dialog"), first=page==="films", now=first&&DRAFT.preset; d.className="choices presets"; d.onclose=()=>d.innerHTML="";
  const tile=(id,name,line,look)=>`<div class="tile"><button type="button" class="open" data-act="usepreset" data-id="${esc(id)}"${first?` aria-pressed="${id===now}"`:""}><span class="pic">${look?example("look",look,true):icon("spark")}</span><h3>${esc(name)}</h3><p class="dust small">${esc(line)}</p></button>${id?`<div class="tools"><button type="button" data-act="namepreset" data-id="${esc(id)}" aria-label="Rename ${esc(name)}">Rename</button><button type="button" data-act="droppreset" data-id="${esc(id)}" aria-label="Delete ${esc(name)}">Delete</button></div>`:""}</div>`;
  d.innerHTML=`<div class="shead"><h2>${first?"Start with which preset?":"Use which preset in this film?"}</h2>${siftBox("presets",presets.length,"your presets",".grid>.tile")}<form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>`
    +(presets.length?`<div class="grid">${now?tile("","No preset","The usual settings",""):""}${presets.map(p=>tile(p.id,p.name,presetLine(p),lookOf(p.style))).join("")}</div>`
      :`<div class="empty">${icon("spark")}<h2>No presets yet</h2><p>Set up one film the way you like it. Then choose “Save as preset” under Look, and start others from it.</p></div>`);
  sift("presets"); if(!d.open) d.showModal(); d.querySelector("[aria-pressed=true]")?.focus();
}
// the brief shows most of a preset; without one everything goes back to the usual
function brief(p){const {lang,dialogue}=DRAFT.settings; Object.assign(DRAFT,{preset:p?.id||"",style:p?.style||"",settings:{lang,dialogue:!!dialogue,...p?.settings,voice:p?.voice||""}});}
function usePreset(id){
  const p=presets.find(p=>p.id===id); if($("#dialog").open) $("#dialog").close();
  if(page==="films"){brief(p); paintBrief(); return $("[data-act=presets]").focus();}
  if(p&&page==="film"&&!busy()) wear(p);
}
// An edit like one by hand, so undo takes all of it back. Only the voice is a file, which the server has to copy.
async function wear(p){
  const f=F; change(()=>{f.style=p.style||f.style; Object.assign(f.settings,p.settings);});
  if(p.voice) try{await settle(); const v=await api(`/film/${f.fid}/bring`,{entry:p.voice.slice(4),voice:true}); f.settings.voice=""; f.rev=v.rev; f.narrator=v.narrator; f.narrator_file=v.narrator_file; if(F===f) dirty();}catch(e){return oops(e);}
  if(F===f) toast(`This film uses “${p.name}” now.`,"undo","Undo");
}
const presetActs={
  presets:presetDialog, usepreset:b=>usePreset(b.dataset.id),
  savepreset:async()=>{const {fid}=F, name=await askText("Save as preset","It keeps the look, format, voice, music style, text style and quality settings, but no scenes, cast, lyrics, song or logo. A name you already use replaces that preset.","Save",false,""); if(!name) return;
    try{await settle(); await api("/presets",{fid,name}); await loadKept(); toast(`“${name}” is saved. Choose it when you start a film.`);}catch(e){oops(e);}},
  namepreset:async b=>{const {id}=b.dataset, p=presets.find(p=>p.id===id); await closed(); const name=await askText("Rename the preset","","Rename",false,p.name); if(name) try{await api("/presets",{id,name});}catch(e){return oops(e);} await presetDialog(); if(page==="films") paintBrief();},
  droppreset:async b=>{const {id}=b.dataset, p=presets.find(p=>p.id===id); try{await dropKept("presets",id,p.name); if(DRAFT.preset===id) brief();}catch(e){return oops(e);} await presetDialog(); $("#dialog button").focus(); if(page==="films") paintBrief();},
};
