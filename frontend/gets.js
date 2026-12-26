"use strict";
// What the models get: the words for the picture and for the movement of a scene, in the parts the server puts them together from (film.tells),
// each with the way to where it comes from. A part can be said differently, or left out, for this scene alone: scene.reworded.
const GETS={open:false,key:"",out:null,error:"",edit:"",asked:0};
const FREE=["style","shot","angle","light","lens"];  // left on Automatic, they are not mentioned
const PARTED={style:["Look of the film"],shot:["Shot size","picture","[data-k=cshot]"],angle:["Camera angle","picture","[data-k=cangle]"],light:["Light","picture","[data-k=clight]"],lens:["Lens","picture","[data-k=clens]"],
  visual:["What we see","picture","[data-f=visual]"],where:["Position and pose","picture","#fields [data-act=stage],[data-f=blocking]"],camera:["Camera move","move","[data-k=cmotion]"],action:["What moves","move","[data-f=action]"],
  moves:["Position and pose at the end","move","#fields [data-act=stage]"],ending:["How it ends","move","[data-f=ending]"],spoken:["Who speaks, and what","sound","[data-f=narration]"]};
const NOTHING={video:"Nothing: this is your own video.",own:"Nothing: this is your own picture.",before:"Nothing: the scene goes on from the last picture of the one before.",photo:"Nothing: the photo is moved without a model."};
const getsPart=s=>joint(s)?"":`<details id="gets"${GETS.open?" open":""}><summary>What the model gets${Object.keys(s.reworded||{}).length?` <span class="dust small">partly in your words</span>`:""}</summary><div class="gets"></div></details>`;
const partName=k=>PARTED[k]?.[0]||`How ${esc(nameless(F.cast.find(c=>"look_"+c.id===k)||{kind:"person"}))} looks`;
function partRow(x){
  const k=x.part, name=partName(k), b=(act,ic,label)=>`<button type="button" class="quiet icon" data-act="${act}" data-v="${k}" data-k="${act}${k}" title="${label}" aria-label="${label}: ${name}"${busy()?" disabled":""}>${icon(ic)}</button>`;
  if(!x.slate) return "";
  if(GETS.edit===k) return `<li class="open"><form id="getsform" data-gets="${k}"><label for="getsword">${name}</label><textarea id="getsword" maxlength="2000">${esc(x.text||x.slate)}</textarea><div class="btnrow"><button class="primary">Use my words</button><button type="button" data-act="getsshut">Cancel</button></div></form></li>`;
  return `<li${x.mine?` class="own"`:""}><button type="button" class="from" data-act="getsfrom" data-v="${k}">${name}</button><span class="tools">${b("getsedit","pen","Say it differently")}${x.mine?b("getsback","undo","Take it back"):b("getsout","x","Leave it out")}</span>
    <p>${x.text?esc(x.text):`<span class="dust">Left out</span>`}</p>${x.mine?`<p class="dust small"><b>${x.text?"Your words":"Left out by you"}.</b> ${x.moved?"What Slate Studio would say has changed since: ":"Slate Studio would say: "}${esc(x.slate)}</p>`:x.text!==x.slate?`<p class="dust small">In English, from: ${esc(x.slate)}</p>`:""}</li>`;
}
function paintGets(){
  const box=$("#gets .gets"), s=scene(); if(!box||!s) return; const v=GETS.out?.[sideOf(s)==="move"?"movement":"picture"];
  if($("#getsword")&&GETS.of===s.id&&GETS.edit===$("#getsword").form.dataset.gets) return;  // somebody is typing
  if(GETS.error||!v||GETS.of!==s.id) return void(box.innerHTML=GETS.error?`<p class="err">${esc(GETS.error)}</p>`:`<p class="dust small">Reading…</p>`);
  const free=(v.parts||[]).filter(x=>!x.slate&&FREE.includes(x.part)), added=t=>t?`<li><b class="from">Slate Studio adds</b><p>${esc(t)}</p></li>`:"";
  const later=v.later?`<p class="dust small">What is not in English yet, the writer puts into English when the picture is drawn: picture models follow it better.</p>`:"";
  box.innerHTML=v.none?`<p class="dust small">${NOTHING[v.none]}</p>`:`<p class="dust small">In this order, for this scene. Click a name to go to where it comes from.</p>${later}<ul>${added(v.before)}${v.parts.map(partRow).join("")}${added(v.after)}${free.length?`<li><b class="from">Not said, the model decides</b><p>${free.map(x=>`<button type="button" class="from" data-act="getsfrom" data-v="${x.part}">${partName(x.part)}</button>`).join(", ")}</p></li>`:""}</ul>`;
}
async function readGets(){ // the newest answer wins. What was typed is saved first: the server puts the words together
  const s=scene(); if(!GETS.open||!s||page!=="film"||!$("#gets")) return; const n=++GETS.asked, fid=F.fid; paintGets(); let out=null, error="";
  try{await settle(); out=await api(`/film/${fid}/told/${s.id}`);}catch(e){error=e.message||"This did not arrive.";}
  if(n!==GETS.asked||F?.fid!==fid) return; if(GETS.of!==s.id) GETS.edit=""; Object.assign(GETS,{out,error,of:s.id}); paintGets();
}
function showGets(){paintGets(); if(!pending) readGets();}  // else the save that is due reads it
const partNow=k=>Object.values(GETS.out||{}).flatMap(v=>v.parts||[]).find(x=>x.part===k);
function reword(k,text){ // text: null takes it back
  const x=partNow(k); GETS.edit=""; if(!x) return paintGets();
  change(()=>{const s=scene(); s.reworded={...s.reworded}; if(text===null||text.trim()===x.slate||!x.mine&&text.trim()===x.text) delete s.reworded[k]; else s.reworded[k]={text,of:x.slate};}); $("#gets summary")?.focus();
}
document.addEventListener("toggle",e=>{if(e.target.id==="gets"&&GETS.open!==e.target.open){GETS.open=e.target.open; readGets();}},true);
const getsActs={
  getsedit:b=>{GETS.edit=b.dataset.v; $("#getsword")?.form.remove(); paintGets(); $("#getsword").focus();}, getsshut:()=>{const k=GETS.edit; GETS.edit=""; paintGets(); $(`[data-k="getsedit${k}"]`)?.focus();},
  getsout:b=>reword(b.dataset.v,""), getsback:b=>reword(b.dataset.v,null),
  getsfrom:b=>{const k=b.dataset.v, to=PARTED[k]; if(k==="style"||!to){panel=to?"look":"cast"; if(!to) member=k.slice(5); return pick(null);}
    side=to[1]; paintInfo(); paintFields(); const at=document.querySelector(to[2]); at?.scrollIntoView({block:"center"}); at?.focus();},
};
