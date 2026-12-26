"use strict";
// "Backup" on the Setup page: what is kept for every film as one .slatebackup file, and bringing it back, also by dropping the file on any page.
const isBackup=f=>/\.slatebackup$/i.test(f.name);
const HELD={library:["entry of the library","entries of the library"],brands:["brand","brands"],presets:["preset","presets"],names:["spoken name","spoken names"],flows:["workflow","workflows"],series:["series","series"]};
const holds=n=>Object.keys(HELD).filter(k=>n[k]).map(k=>`${n[k]} ${HELD[k][n[k]===1?0:1]}`).join(", ");

async function loadBackup(){
  let n,wrong=""; try{n=await api("/backup");}catch(e){wrong=e.message;} if(page!=="setup") return;
  if(!$("#backup").firstChild) $("#backup").innerHTML=`<details><summary>Backup</summary><div></div></details>`;
  const what=n&&holds(n);
  put($("#backup div"),`<p class="dust small" style="max-width:70ch;margin-bottom:14px">Your library, brands, presets, series, names and workflows as one file, in case the disk breaks, or for another computer. A film has a file of its own: open it and choose “Copy or save”. Models, folders and keys are not in the backup.</p>
    ${wrong?`<p class="note warn">${esc(wrong)}</p>`:`<p style="margin-bottom:14px">${what?`Now here: ${esc(what)}.`:"There is nothing to save yet."}</p>`}
    <div class="btnrow">${what?`<a class="btn" href="/backup/file" download data-k="savebackup">${icon("download")}Save a backup</a>`:""}<button type="button" data-act="bringback" data-k="bringback">${icon("upload")}Bring one back</button><span class="dust small">This only adds what is missing here.</span></div>`);
}
async function bringBack(file){
  lasting(`Bringing back “${file.name}”…`); const fd=new FormData(); fd.set("file",file);
  try{
    const n=await api("/backup",fd), sum=i=>Object.values(n).reduce((a,x)=>a+x[i],0), came=holds(Object.fromEntries(Object.entries(n).map(([k,x])=>[k,x[0]])));
    toast(came?`Back again: ${came}.${sum(1)?` ${sum(1)===1?"One was":sum(1)+" were"} here already.`:""}`:sum(1)?"Everything in this backup is here already.":"This backup is empty.");
    if(!came) return; M=await api("/models"); await loadKept();
    if(page==="setup") loadBackup(); else if(page==="library"||page==="flows"||page==="brands"&&!kit) route();
  }catch(e){oops(e);}
}
Object.assign(acts,together(acts,{
  bringback:()=>{const f=document.createElement("input"); Object.assign(f,{type:"file",accept:".slatebackup",onchange:()=>bringBack(f.files[0])}); f.click();},
}));
