"use strict";
// How names are said: one list for every film, voice and dub. Subtitles keep the name as it is written.
let SPOKEN=[];
const namesButton=()=>`<button type="button" data-act="names">${icon("voice")}How names are said</button>`;
const nameAt=el=>[...el.closest("ul").querySelectorAll("li:not(.lab)")].indexOf(el.closest("li"));
function paintNames(focus){
  const cell=(n,k,name,max)=>`<input type="text" name="${k}" maxlength="${max}" aria-label="${name}" autocomplete="off" spellcheck="false" value="${esc(n[k])}">`;
  $("#namesform ul").innerHTML=`<li class="lab" aria-hidden="true"><span>As written</span><span>As it sounds</span></li>`+SPOKEN.map(n=>`<li>${cell(n,"write","Name as written",60)}${cell(n,"say","As it sounds",120)}<select name="lang" aria-label="In which language">${opt("","Any language",n.lang)}${langs(n.lang)}</select>
    <button type="button" class="icon quiet" data-act="hearname" aria-label="Hear ${esc(n.write)||"it"}" title="Hear it"${can("speech")?"":" disabled"}>${icon("play")}</button><button type="button" class="icon quiet" data-act="dropname" aria-label="Remove ${esc(n.write)||"this row"}" title="Remove">${icon("trash")}</button></li>`).join("");
  if(focus>=0) $("#namesform ul").querySelectorAll("[name=write]")[focus]?.focus();
}
async function namesDialog(){
  try{SPOKEN=(await api("/names")).items.map(n=>({...n}));}catch(e){return oops(e);}
  if(!SPOKEN.length) SPOKEN.push({write:"",say:"",lang:""});
  const d=$("#dialog"); d.className="names"; d.onclose=()=>{d.oninput=null; d.innerHTML="";};
  d.oninput=e=>{SPOKEN[nameAt(e.target)][e.target.name]=e.target.value;};
  d.innerHTML=`<div class="shead"><h2>How names are said</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>
    <p class="dust small">Is a brand or a person read wrongly? Write the name the way it sounds in the language that is spoken: for a Turkish voice, Slate is “Sleyt”. This counts for all your films, voices and dubs. Subtitles stay as written.</p>
    <form id="namesform"><ul></ul><button type="button" class="quiet" data-act="addname">${icon("plus")}Add a name</button><div class="end"><button class="primary">Save</button></div></form>`;
  paintNames(); d.showModal(); d.querySelector("[name=write]").focus();
}
async function keepNames(form){
  const b=form.querySelector(".primary"); b.disabled=true;
  try{await api("/names",{items:SPOKEN});}catch(e){b.disabled=false; return oops(e);}
  $("#dialog").close(); toast("Saved. Lines with a name that sounds different now are spoken again when you make the film or dub.");
  try{ // the open film or dub shows which lines these are
    if(page==="film"&&!busy()){await settle(); const v=await api("/film/"+F.fid); if(page==="film"&&F.fid===v.fid&&!busy()&&!pending){F=v; paint(); paintFields();}}
    else if(page==="dub"&&dub?.step===null){await dubSave(); const v=await api("/dub/"+dub.id); if(page==="dub"&&dub?.id===v.id){dub=v; paintDub();}}
  }catch(e){oops(e);}
}
const namesActs={
  names:namesDialog, addname:()=>{SPOKEN.push({write:"",say:"",lang:""}); paintNames(SPOKEN.length-1);},
  dropname:b=>{const i=nameAt(b); SPOKEN.splice(i,1); paintNames(Math.min(i,SPOKEN.length-1)); if(!SPOKEN.length) $("[data-act=addname]").focus();},
  hearname:async b=>{const n=SPOKEN[nameAt(b)], text=n.say.trim()||n.write.trim(), voice=$("#quick [name=voice]")?.value||(page==="film"&&F.settings.voice)||""; if(!text) return b.closest("li").querySelector("input").focus();
    b.disabled=true; try{const f=await jobDone(await api("/voice/try",{text,voice:voice.startsWith("lib:")?voice:""})); if($("#dialog").open&&playing!==f) hear(f);}catch(e){oops(e);} b.disabled=false;},
};
