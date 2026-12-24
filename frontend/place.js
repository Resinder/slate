"use strict";
// The part of the Setup page about the folder of the films: another disk for them, how far the move is, and the old copy.
let filmsAt=null, filmsTimer=0;  // the answer of /setup/films

async function loadFilmsAt(){
  clearTimeout(filmsTimer); let v; try{v=await api("/setup/films");}catch{return;} if(page!=="setup") return;  // loadSetup asks again
  filmsAt=v; paintFilmsAt(); if(v.job) followFilms(v.job);
}
function paintFilmsAt(j){
  const v=filmsAt, el=$("#filmsat"), total=v.old.reduce((a,o)=>a+o.size,0), names=v.old.map(o=>`<b class="path">${esc(o.path)}</b>`).join(" and ");
  if(!el.firstChild) el.innerHTML=`<div id="filmsnow"></div><details><summary>Your films</summary><div id="filmsform"></div></details>`;
  const left=j?.share>.02&&(Date.now()-followFilms.since)*(1-j.share)/(j.share-followFilms.from)/1000;
  put($("#filmsnow"),v.job?`<div class="load"><div><b>Your films are being copied</b><div class="small dust">${esc(j?.step||"Looking at your films")}${left>0&&left<1e6?", "+about(left)+" left":""}. Then Slate Studio starts again.</div></div><div><button type="button" data-act="stopmove" data-k="stopmove">Stop</button></div><progress max="1"${j?.share===undefined?"":` value="${j.share}"`} aria-label="Copying your films"></progress></div>`
    :(v.away?`<section class="newer"><div><h2>The disk with your films is not connected</h2><p class="dust">They are in <b class="path">${esc(v.at)}</b>. Connect the disk, and Slate Studio goes on by itself. Until then nothing can be made or changed.${v.elsewhere.length?" The same folder is on another disk:":""}</p></div>${v.elsewhere.map(p=>`<button type="button" class="primary" data-act="usethis" data-v="${esc(p)}">Use ${esc(p)}</button>`).join("")}</section>`:"")
    +(v.failed?`<p class="note warn">Your films were not moved: ${esc(v.failed)} They are where they were.</p>`:"")
    +(v.old.length&&!v.away?`<p class="note">Your films are in <b class="path">${esc(v.at)}</b> now. The old copy in ${names} still takes ${gb(total)}.<br><button type="button" data-act="dropold" data-k="dropold">Delete the old copy</button></p>`:""));
  const form=$("#filmsform"); form.parentElement.hidden=!!v.job; if(form.contains(document.activeElement)) return;
  const to=d=>d.path+(S.windows?"Slate films":d.path.endsWith("/")?"slate-films":"/slate-films");
  put(form,`<p class="dust small" style="max-width:70ch;margin-bottom:14px">${v.away?"If that disk is gone for good, choose another folder. Slate Studio starts there with what the folder has."
      :`Films, pictures, music and everything else you made are in <span class="path">${esc(v.at)}</span>${v.size?` and take ${gb(v.size)}`:""}. If that disk gets full, move them to another one: Slate Studio copies them, checks for changes and starts again. The old copy stays until you delete it.`}</p>
    <form id="filmsto">${field(v.away?"Another folder":"Move them to",`<input type="text" name="folder" required maxlength="240" spellcheck="false" autocomplete="off" placeholder="${esc(to(S.disks.find(d=>d.free>v.size+1e9)||S.disks[0]||{path:"D:\\"}))}">`)}
    <div class="drives" role="group" aria-label="Choose a disk">${S.disks.map(d=>`<button type="button" data-act="filmsdisk" data-v="${esc(to(d))}"${d.free<v.size+1e9?` disabled title="Not enough space for ${gb(v.size)}"`:""}>${esc(d.path)} ${gb(d.free)} free</button>`).join("")}${v.own?"":`<button type="button" data-act="filmsdisk" data-v="${esc(v.base)}">The folder of Slate Studio</button>`}</div>
    <button>${v.away?"Use this folder":"Move my films"}</button></form>`);
}
async function followFilms(id){
  followFilms.since=Date.now(); followFilms.from=0; let first=true;
  const look=async()=>{
    if(page!=="setup"||filmsAt?.job!==id) return; let j; try{j=await api("/status/"+id);}catch{filmsTimer=setTimeout(look,3000); return;}
    if(page!=="setup") return;
    if(j.status==="running"){if(first&&j.share!==undefined){first=false; followFilms.since=Date.now(); followFilms.from=j.share;} paintFilmsAt(j); filmsTimer=setTimeout(look,700); return;}
    if(j.status==="error") toast(j.error); else if(j.status==="cancelled") toast("Stopped. Your films are where they were."); else health();
    loadFilmsAt();
  };
  look();
}
async function moveFilms(form){
  const folder=form.folder.value.trim(), away=filmsAt.away;
  if(!await ask(away?"Use another folder?":"Move your films?",away?`Slate Studio starts again and uses ${folder}. What is on the missing disk stays there and is not shown until you go back to it.`
    :`Slate Studio copies ${gb(filmsAt.size)} to ${folder} and then starts again. Until then you can look at everything, but not render. The old copy stays until you delete it.`,away?"Use it":"Move them","Cancel","primary")) return;
  toFilms(folder);
}
async function toFilms(folder){
  try{const j=await api("/setup/films",{folder}); document.activeElement.blur(); if(!j.job_id){toast("Slate Studio starts again."); return health();}
    await loadFilmsAt(); $("#filmsnow").scrollIntoView({block:"center",behavior:calm.matches?"auto":"smooth"});}catch(e){oops(e);}
}
Object.assign(acts,together(acts,{
  filmsdisk:b=>{const i=$("#filmsto [name=folder]"); i.value=b.dataset.v; i.focus();},
  usethis:b=>toFilms(b.dataset.v),
  stopmove:async b=>{b.disabled=true; try{await api("/cancel/"+filmsAt.job,{});}catch(e){oops(e);}},
  dropold:async()=>{const v=filmsAt; if(!await ask("Delete the old copy?",`This frees ${gb(v.old.reduce((a,o)=>a+o.size,0))} in ${v.old.map(o=>o.path).join(" and ")} for good. Your films in ${v.at} stay.`,"Delete the old copy")) return;
    try{filmsAt=await api("/setup/films",undefined,"DELETE"); toast("The old copy is deleted.");}catch(e){oops(e); return loadFilmsAt();} paintFilmsAt();},
  seefilmsat:()=>toSpot("#/setup","#filmsat")(),
}));
