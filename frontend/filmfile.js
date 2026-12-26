"use strict";
// ================= a whole film: a copy beside it, or one .slate file to keep or to take to another computer =================
const isFilm=f=>/\.slate$/i.test(f.name);
const lasting=msg=>{toast(msg); clearTimeout(toastTimer);};  // stays until something else is said
async function copyDialog(){
  try{await settle();}catch(e){return oops(e);}  // the file is made from what is saved
  const d=$("#dialog"), off=busy(), name=(F.title.replace(/[^\p{L}\p{N} -]+/gu,"").trim()||"Film")+".slate"; d.className="export"; d.onclose=()=>{d.innerHTML="";};
  d.innerHTML=`<div class="shead"><h2>Copy or save</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>
    ${off?`<p class="note warn">This works when the film is not rendering.</p>`:""}
    <h3>Make a copy</h3><p class="dust">A second film with the same scenes, takes, voices and music. Change its format or its story: this one stays as it is.</p>
    <div class="field"><label for="copylang">Language</label><select id="copylang"${off?" disabled":""}><option value="">As in this film (${esc(tongue(F.settings.lang))})</option>${Object.keys(O.langs).filter(k=>k!==F.settings.lang).map(k=>opt(k,tongue(k),"")).join("")}</select></div>
    <p class="dust small">In another language, the writer translates what is said and what is written on the picture. You can read it before anything is spoken.</p>
    <button type="button" data-act="copyfilm"${off?" disabled":""}>${icon("copy")}Make a copy</button>
    <h3>Save as a file</h3><p class="dust">One file with everything in this film, as a backup or for another computer. To open it, drop it on any page or choose “Start from a file”.</p>
    ${off?`<button type="button" disabled>${icon("download")}Save the file</button>`:`<a class="btn" href="/film/${F.fid}/file" download="${esc(name)}">${icon("download")}Save the file</a>`}`;
  d.showModal();
}
async function openFilm(file){
  lasting(`Opening “${file.name}”…`); const fd=new FormData(); fd.set("file",file);
  try{const v=await api("/film/open",fd); toast(`“${v.title}” is open.`); go("#/film/"+v.fid);}catch(e){oops(e);}
}
let copied="";  // the last copy, for the button in the message
const fileActs={
  opencopy:()=>go("#/film/"+copied),
  copydialog:copyDialog,
  clearfilm:async()=>{ // the takes that the film does not show; they go for good, or nothing would be freed
    $("#toast").hidden=true; let x; const f=F;
    try{await settle(); x=await api(`/film/${f.fid}/unused`);}catch(e){return oops(e);} if(page!=="film"||F.fid!==f.fid) return;
    if(!x.size) return toast("There is nothing to delete here: the film needs all of its files.");
    const takes=x.takes?`${x.takes===1?"One take":`${x.takes} takes`} that the film does not show, and larger copies of clips that it does not need`:"Larger copies of clips that the film does not need";
    if(!await ask("Free up space?",`${takes} will be deleted for good${x.own?`, with ${x.own===1?"a video":`${x.own} videos`} you uploaded`:""}. That frees ${gb(x.size)}. The film stays as it is, but what you changed until now cannot be undone after this, and scenes you took out cannot come back.`,`Delete, ${gb(x.size)}`)) return;
    lasting("Deleting…");
    try{letGoOf(f.fid); const v=await api(`/film/${f.fid}/unused`,undefined,"DELETE"); toast(`${gb(v.freed)} freed.${v.freed<x.size?" Some files are open in another program and are still there.":""}`);}catch(e){oops(e);}
    if(page==="film"&&F.fid===f.fid) route();},
  copyfilm:async b=>{
    const lang=$("#copylang").value, d=$("#dialog"); b.disabled=true; lasting(lang?"Translating the film. You can go on meanwhile…":"Copying the film…");
    try{let v=await api(`/film/${F.fid}/copy`,{lang}); if(lang) v=await jobDone(v); copied=v.fid;
      const said=lang?`The ${tongue(lang)} copy is ready. Read its lines, then update the film.${v.recordings?" Your own recordings are still in the old language.":""}`:"This is the copy.";
      if(lang&&!b.isConnected) return toast(said,"opencopy","Open");  // the dialog was closed meanwhile: whoever works on something else stays there
      if(d.open) await closed(); toast(said); go("#/film/"+v.fid);
    }catch(e){b.disabled=false; oops(e);}},
};
