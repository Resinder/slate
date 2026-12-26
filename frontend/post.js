"use strict";
// What goes with a video when it is put online: title, text and tags from the writer (POST /film/{fid}/post, kept with the film), a picture taken out of the video for its cover (POST /film/{fid}/cover), and a poster from one of its scenes (POST /film/{fid}/poster).
let post=null, postOf="", postTimer=0;  // {title, words, tags} of the text dialog, or the one that is ready; its film; a change waits to be saved
let coverOf={};                         // the video in the cover dialog: {title, fid: the film it is}
const postSave=()=>{clearTimeout(postTimer); postTimer=0; api(`/film/${postOf}/post`,{post}).catch(oops);};
// The browser once kept the texts itself. They go to their films.
addEventListener("DOMContentLoaded",async()=>{
  try{
    const old=JSON.parse(localStorage.getItem("slate.posts")); if(!old) return;
    for(const [fid,post] of Object.entries(old)) try{if((await api("/film/"+fid)).post===null) await api(`/film/${fid}/post`,{post});}catch(e){if(e.status!==404) throw e;}  // 404: the film is deleted
    localStorage.removeItem("slate.posts");
  }catch{}  // no server or no storage: next time
});

const postPart=()=>fold("post","For the post","Text, cover, poster",`<p class="dust">What people read and see before they press play.</p>
    <div class="btnrow"><button type="button" data-act="${F.post?"showpost":"writepost"}" data-id="${F.fid}">${icon("text")}Title, text and tags</button><button type="button" data-act="cover">${icon("picture")}Cover picture</button>${F.scenes.some(onBill)?`<button type="button" data-act="filmposter">${icon("poster")}Poster</button>`:""}</div>`);
const onBill=s=>{const t=current(s); return t?!t.source&&!t.photo&&t.image||t.thumb:s.image;};   // the picture of a scene for a poster or on paper: the one its clip was made from is larger than the clip
async function writePost(){
  if(thinking) return toast("The writer is still at work.");
  const {fid,title}=F; let got; if($("#dialog").open) await closed(); thinking={fid,text:"The writer is writing the text for the post…"}; paint();
  try{await settle(); got=(await jobDone(await api(`/film/${fid}/post`,{}))).post;}catch(e){oops(e);}
  thinking=null; if(page==="film") paint(); if(!got) return; if(F?.fid===fid) F.post=got;
  if(page==="film"&&F.fid===fid&&!$("#dialog").open){post={...got}; postOf=fid; postDialog();} else toast(`The text for “${title}” is written. You find it under Export.`,...(page==="film"&&F.fid===fid?["showpost","Show"]:[]));
}
function postDialog(){
  const d=$("#dialog"), p=post;
  const row=(k,name,ctl)=>`<div class="copied">${field(name,ctl)}<button type="button" class="quiet" data-act="copypost" data-v="${k}" aria-label="Copy: ${name}">${icon("copy")}Copy</button></div>`;
  d.className="export post"; d.onclose=()=>{d.innerHTML=""; d.oninput=null; if(postTimer) postSave();};
  d.oninput=e=>{p[e.target.name]=e.target.value; if(F?.fid===postOf) F.post=Object.values(p).some(x=>x.trim())?{...p}:null; clearTimeout(postTimer); postTimer=setTimeout(postSave,600);};
  d.innerHTML=`<div class="shead"><h2>For the post</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>
    <p class="dust">Written from your script. Change what you like and copy it to the place where you upload the film.</p>
    ${row("title","Title",`<input type="text" name="title" maxlength="100" value="${esc(p.title)}">`)}${row("words","Text",`<textarea name="words" rows="6" maxlength="2000">${esc(p.words)}</textarea>`)}${row("tags","Tags",`<input type="text" name="tags" maxlength="300" value="${esc(p.tags)}">`)}
    <p class="note small">YouTube, TikTok and Instagram want to know when a video that looks real was made with AI. There is a switch for it where you upload.</p>
    <div class="end"><button type="button" class="quiet" data-act="writepost">Write it again</button><button type="button" class="primary" data-act="copypost" data-v="">${icon("copy")}Copy all</button></div>`;
  d.showModal();
}
const coverNow=()=>coverOf.fid&&F.cover?`<img src="${url(F.cover)}" alt="The cover now"><span class="dust small">The cover now. A new one takes its place.</span>`:"";
function coverDialog(src,title,fid){
  const d=$("#dialog"); coverOf={title,fid}; d.className="export cover"; d.onclose=()=>{d.innerHTML="";};
  d.innerHTML=`<div class="shead"><h2>A picture from the video</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>
    <p class="dust">Stop the video where it looks best.${fid?" The picture you save is kept with the film as its cover.":""}</p><video src="${url(src)}" controls muted playsinline preload="auto" aria-label="${esc(title)}"></video>
    <div class="btnrow"><button type="button" class="primary" data-act="coversave">${icon("download")}Save this picture</button><button type="button" data-act="coveruse">${icon("poster")}Use it here, for example with words on it</button></div><div class="covernow" id="covernow">${coverNow()}</div>`;
  d.showModal();
}
function billDialog(){
  const d=$("#dialog"); d.className="export offilm"; d.onclose=()=>{d.innerHTML="";};
  d.innerHTML=`<div class="shead"><h2 id="billscenes">Which scene goes on the poster?</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>
    <p class="dust">The words come from your script, ${F.mode==="ad"?"the logo, lettering and brand":"the title, logo and lettering"} from this film. You can change everything on the poster afterwards.</p>
    ${can("references")?check(`name="anew"`,true,"Draw the scene again for the poster","Sharp enough for print, with room for the words. Faces and details can differ a little. Off: the picture the scene was made from."):needs("Drawing the scene again for the poster","FLUX.2 klein")}
    <div class="pagepics scenes" role="group" aria-labelledby="billscenes">${F.scenes.map((s,i)=>onBill(s)?`<button type="button" data-act="posterof" data-id="${s.id}" aria-label="Scene ${i+1}"><img src="${url(onBill(s))}" alt=""></button>`:"").join("")}</div>`;
  d.showModal();
}
async function filmPoster(b){
  const d=$("#dialog"), {fid,title}=F, anew=!!$("#dialog [name=anew]")?.checked; d.querySelectorAll("[data-act=posterof]").forEach(x=>x.disabled=true);
  try{await settle(); const {job_id:id}=await api(`/film/${fid}/poster`,{scene:b.dataset.id,anew}); going.push({id,kind:"poster",title}); watch(); gather(id); if(d.open) await closed(); go("#/make/poster");}
  catch(e){oops(e); d.querySelectorAll("[data-act=posterof]").forEach(x=>x.disabled=false);}
}
const coverTake=()=>new Promise((ok,no)=>{
  const v=$("#dialog video"), c=document.createElement("canvas"); if(v.readyState<2) return no(new Error("The video is still loading. Try again in a moment."));
  v.pause(); c.width=v.videoWidth; c.height=v.videoHeight; c.getContext("2d").drawImage(v,0,0); c.toBlob(b=>ok(new File([b],saveAs({title:coverOf.title,file:".jpg"}),{type:"image/jpeg"})),"image/jpeg",.93);
});
const postActs={
  filmposter:async()=>{await closed(); billDialog();}, posterof:filmPoster,
  writepost:writePost, showpost:async()=>{post={...F.post}; postOf=F.fid; if($("#dialog").open) await closed(); postDialog();},
  copypost:b=>{const p=post; return acts.copytext({dataset:{v:p[b.dataset.v]??[p.title,p.words,p.tags].filter(x=>x.trim()).join("\n\n")}});},
  cover:async b=>{const x=b.dataset.id?library.find(x=>x.id===b.dataset.id):F; if($("#dialog").open) await closed(); coverDialog(x.file,x.title,x.fid);},
  coversave:async()=>{
    try{
      const f=await coverTake(), {fid}=coverOf; saveFile(f); if(!fid) return;
      const fd=new FormData(); fd.set("file",f); const {cover}=await api(`/film/${fid}/cover`,fd); if(F?.fid!==fid) return;
      F.cover=cover; if($("#covernow")) $("#covernow").innerHTML=coverNow(); toast("Saved. It is the cover of this film now.");
    }catch(e){oops(e);}},
  coveruse:async()=>{try{const f=await coverTake(); await closed(); offer([f]);}catch(e){oops(e);}},
};
