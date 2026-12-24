"use strict";
// ================= a whole film: a copy beside it, or one .slate file to keep or to take to another computer =================
const isFilm=f=>/\.slate$/i.test(f.name);
const lasting=msg=>{toast(msg); clearTimeout(toastTimer);};  // stays until something else is said
async function copyDialog(){
  try{await settle();}catch(e){return oops(e);}  // the file is made from what is saved
  const d=$("#dialog"), off=busy(), name=(F.title.replace(/[^\p{L}\p{N} -]+/gu,"").trim()||"Film")+".slate"; d.className="export"; d.onclose=()=>{d.innerHTML="";};
  d.innerHTML=`<div class="shead"><h2>Copy or save</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>
    ${off?`<p class="note warn">This works when the film is not rendering.</p>`:""}
    <h3>Make a copy</h3><p class="dust">A second film with the same scenes, takes, voices and music. Change its format, its language or its story: this one stays as it is.</p>
    <button type="button" data-act="copyfilm"${off?" disabled":""}>${icon("copy")}Make a copy</button>
    <h3>Save as a file</h3><p class="dust">One file with everything in this film, as a backup or for another computer. To open it, drop it on any page or choose “Start from a file”.</p>
    ${off?`<button type="button" disabled>${icon("download")}Save the file</button>`:`<a class="btn" href="/film/${F.fid}/file" download="${esc(name)}">${icon("download")}Save the file</a>`}`;
  d.showModal();
}
async function openFilm(file){
  lasting(`Opening “${file.name}”…`); const fd=new FormData(); fd.set("file",file);
  try{const v=await api("/film/open",fd); toast(`“${v.title}” is open.`); go("#/film/"+v.fid);}catch(e){oops(e);}
}
const fileActs={
  copydialog:copyDialog,
  copyfilm:async b=>{b.disabled=true; lasting("Copying the film…"); try{const v=await api(`/film/${F.fid}/copy`,{}); await closed(); toast("This is the copy."); go("#/film/"+v.fid);}catch(e){b.disabled=false; oops(e);}},
};
