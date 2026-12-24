"use strict";
// What goes with a video when it is put online: title, text and tags from the writer (POST /film/{fid}/post), a picture taken out of the video for its cover, and a poster from one of its scenes (POST /film/{fid}/poster).
// shortcut: this browser keeps the texts of the last 50 films; they belong in the film once people open it from another one.
let POSTS={};                        // film id -> {title, words, tags}, with what the user changed
try{POSTS=JSON.parse(localStorage.getItem("slate.posts"))||{};}catch{}
const postKeep=()=>{for(const k of Object.keys(POSTS).slice(0,-50)) delete POSTS[k]; try{localStorage.setItem("slate.posts",JSON.stringify(POSTS));}catch{}};  // a browser may refuse to store
let postOf="", coverOf="";           // the film whose text is ready; what the video in the dialog is called

const postPart=()=>`<h3>For the post</h3><p class="dust">What people read and see before they press play.</p>
    <div class="btnrow"><button type="button" data-act="${POSTS[F.fid]?"showpost":"writepost"}" data-id="${F.fid}">${icon("text")}Title, text and tags</button><button type="button" data-act="cover">${icon("picture")}Cover picture</button>${F.scenes.some(onBill)?`<button type="button" data-act="filmposter">${icon("poster")}Poster</button>`:""}</div>`;
const onBill=s=>current(s)?.thumb||s.image;   // the picture of a scene that can go on a poster
async function writePost(){
  if(thinking) return toast("The writer is still at work.");
  const {fid,title}=F; let got; if($("#dialog").open) await closed(); thinking={fid,text:"The writer is writing the text for the post…"}; paint();
  try{await settle(); got=(await jobDone(await api(`/film/${fid}/post`,{}))).post;}catch(e){oops(e);}
  thinking=null; if(page==="film") paint(); if(!got) return; delete POSTS[fid]; POSTS[fid]=got; postKeep(); postOf=fid;
  if(page==="film"&&F.fid===fid&&!$("#dialog").open) postDialog(); else toast(`The text for “${title}” is written.`,"showpost","Show");
}
function postDialog(){
  const d=$("#dialog"), p=POSTS[postOf], here=page==="film"&&F.fid===postOf;
  const row=(k,name,ctl)=>`<div class="copied">${field(name,ctl)}<button type="button" class="quiet" data-act="copypost" data-v="${k}" aria-label="Copy: ${name}">${icon("copy")}Copy</button></div>`;
  d.className="export post"; d.onclose=()=>{d.innerHTML=""; d.oninput=null;}; d.oninput=e=>{p[e.target.name]=e.target.value; postKeep();};
  d.innerHTML=`<div class="shead"><h2>For the post</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>
    <p class="dust">Written from your script. Change what you like and copy it to the place where you upload the film.</p>
    ${row("title","Title",`<input type="text" name="title" maxlength="100" value="${esc(p.title)}">`)}${row("words","Text",`<textarea name="words" rows="6" maxlength="2000">${esc(p.words)}</textarea>`)}${row("tags","Tags",`<input type="text" name="tags" maxlength="300" value="${esc(p.tags)}">`)}
    <p class="note small">YouTube, TikTok and Instagram want to know when a video that looks real was made with AI. There is a switch for it where you upload.</p>
    <div class="end">${here?`<button type="button" class="quiet" data-act="writepost">Write it again</button>`:""}<button type="button" class="primary" data-act="copypost" data-v="">${icon("copy")}Copy all</button></div>`;
  d.showModal();
}
function coverDialog(src,title){
  const d=$("#dialog"); coverOf=title; d.className="export cover"; d.onclose=()=>{d.innerHTML="";};
  d.innerHTML=`<div class="shead"><h2>A picture from the video</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>
    <p class="dust">Stop the video where it looks best.</p><video src="${url(src)}" controls muted playsinline preload="auto" aria-label="${esc(title)}"></video>
    <div class="btnrow"><button type="button" class="primary" data-act="coversave">${icon("download")}Save this picture</button><button type="button" data-act="coveruse">${icon("poster")}Use it here, for example with words on it</button></div>`;
  d.showModal();
}
function billDialog(){
  const d=$("#dialog"); d.className="export offilm"; d.onclose=()=>{d.innerHTML="";};
  d.innerHTML=`<div class="shead"><h2 id="billscenes">Which scene goes on the poster?</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>
    <p class="dust">The words come from your script, ${F.mode==="ad"?"the logo, lettering and brand":"the title, logo and lettering"} from this film. You can change everything on the poster afterwards.</p>
    ${can("references")?check(`name="anew"`,true,"Draw the scene again for the poster","Sharp enough for print, with room for the words. Faces and details can differ a little. Off: the picture as it is in the film."):needs("Drawing the scene again for the poster","FLUX.2 klein")}
    <div class="pagepics scenes" role="group" aria-labelledby="billscenes">${F.scenes.map((s,i)=>onBill(s)?`<button type="button" data-act="posterof" data-id="${s.id}" aria-label="Scene ${i+1}"><img src="${url(onBill(s))}" alt=""></button>`:"").join("")}</div>`;
  d.showModal();
}
async function filmPoster(b){
  const d=$("#dialog"), {fid,title}=F, anew=!!$("#dialog [name=anew]")?.checked; d.querySelectorAll("[data-act=posterof]").forEach(x=>x.disabled=true);
  try{await settle(); const {job_id:id}=await api(`/film/${fid}/poster`,{scene:b.dataset.id,anew}); going.push({id,kind:"poster",title}); watch(); if(d.open) await closed(); go("#/make/poster");}
  catch(e){oops(e); d.querySelectorAll("[data-act=posterof]").forEach(x=>x.disabled=false);}
}
const coverTake=()=>new Promise((ok,no)=>{
  const v=$("#dialog video"), c=document.createElement("canvas"); if(v.readyState<2) return no(new Error("The video is still loading. Try again in a moment."));
  v.pause(); c.width=v.videoWidth; c.height=v.videoHeight; c.getContext("2d").drawImage(v,0,0); c.toBlob(b=>ok(new File([b],saveAs({title:coverOf,file:".jpg"}),{type:"image/jpeg"})),"image/jpeg",.93);
});
const postActs={
  filmposter:async()=>{await closed(); billDialog();}, posterof:filmPoster,
  writepost:writePost, showpost:async b=>{if(b.dataset.id) postOf=b.dataset.id; if($("#dialog").open) await closed(); postDialog();},
  copypost:b=>{const p=POSTS[postOf]; return acts.copytext({dataset:{v:p[b.dataset.v]??[p.title,p.words,p.tags].filter(x=>x.trim()).join("\n\n")}});},
  cover:async b=>{const x=b.dataset.id?library.find(x=>x.id===b.dataset.id):F; if($("#dialog").open) await closed(); coverDialog(x.file,x.title);},
  coversave:async()=>{try{saveFile(await coverTake());}catch(e){oops(e);}}, coveruse:async()=>{try{const f=await coverTake(); await closed(); offer([f]);}catch(e){oops(e);}},
};
