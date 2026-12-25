"use strict";
// ================= notes: the film goes out as one page for whoever has to approve it, and their answer comes back to the scenes it is about =================
const todo=s=>F.review.notes.filter(n=>!n.done&&(!s||n.scene===s.id));
// where a note is in the film as it is now; its scene may have moved. null: it is about the whole film
const noteAt=n=>{const i=F.scenes.findIndex(s=>s.id===n.scene); return i<0?n.at:starts()[i]+Math.min(n.into,span(F.scenes[i],i));};
const reviewLink=(x,main)=>`<a class="btn${main?" primary":""}" href="${url(x.file)}" download="${esc(F.title)} (for review, version ${F.review.sent.at(-1).no}).html">${icon("download")}Download the page</a>`;
function noteRow(n,inScene){
  const at=noteAt(n), i=F.scenes.findIndex(s=>s.id===n.scene), about=esc(n.text.slice(0,60)), b=(act,pic,name,more="")=>`<button type="button" class="quiet icon" data-act="${act}" data-id="${n.id}" data-k="${act}${n.id}" title="${name}" aria-label="${name}: ${about}"${more}>${icon(pic)}</button>`;
  return `<li${n.done?` class="did"`:""}><p>${esc(n.text)}</p><div>${at==null||inScene?"":`<button type="button" class="quiet when" data-act="noteshow" data-id="${n.id}" data-k="noteshow${n.id}" title="Show this moment">${clock(at)}</button>`}<span class="dust small">${[at==null?"Whole film":i<0?"No scene":inScene?"":clipName(i),esc(n.by)].filter(Boolean).join(" · ")}</span><span class="grow"></span>${F.mode!=="edit"&&i>=0&&!n.done?b("notewrite","spark","Let the writer change the scene",busy()?" disabled":""):""}${b("notedone","check",n.done?"Not done yet":"Done",` aria-pressed="${n.done}"`)}${b("notedrop","trash","Delete")}</div></li>`;
}
function notesPanel(){
  const {notes,answer:a}=F.review, made=F.exports.find(x=>x.to==="review"), order=[...notes].sort((x,y)=>x.done-y.done||(noteAt(x)??-1)-(noteAt(y)??-1)), left=todo().length;
  const own=`<div class="btnrow"><button type="button" data-act="notemine">${icon("pen")}Write a note</button><button type="button" data-act="notepaste">${icon("notes")}Paste an answer</button></div>`;
  return (a?`<p class="note${a.ok?"":" warn"}"><b>${a.ok?"Approved":"Changes wanted"}</b>${a.by?` by ${esc(a.by)}`:""}, ${new Date(a.on+"T12:00").toLocaleDateString("en",{day:"numeric",month:"long"})}.${a.film===F.file&&F.built?"":" The film has changed since then."}</p>`:"")
    +(notes.length?`<p class="dust small">${left?`${left} of ${notes.length} still to do.`:"Everything is done."}</p><ul class="notes">${order.map(n=>noteRow(n)).join("")}</ul>${own}`:"")
    +`<h3>Send it for review</h3><p class="dust small">One file with the film in it. Whoever gets it opens it in a browser, writes notes at the right second, approves the film or asks for changes, and sends you the answer as text. Nothing goes online, and nobody needs an account.</p>
    <div class="btnrow">${made?reviewLink(made,true):F.built?`<button type="button" data-act="export" data-v="review"${busy()?" disabled":""}>${icon("play")}Make the page</button>`:`<p class="note small">${F.file?"Update the film first: it does not have your last changes yet.":"The film has to be finished first."}</p>`}</div>${notes.length?"":`<h3>What should be different</h3><p class="dust small">Their notes, or your own. Each one stays on its scene until it is done.</p>${own}`}`;
}
async function sendNote(path,body,method){const {fid}=F, r=await api(`/film/${fid}/notes${path}`,body,method); if(page==="film"&&F.fid===fid){F.review=r.review; paint(); if(!sel) paintFields();} return r;}
const noteOf=b=>F.review.notes.find(n=>n.id===b.dataset.id);
const reviewActs={
  notemine:async()=>{const at=T, text=await askText(`A note at ${clock(at)}`,"For another moment, move the play head first.","Add it"); if(text) try{await settle(); await sendNote("",{text,at});}catch(e){oops(e);}},
  notepaste:async()=>{const text=await askText("Paste the answer","The text from the review page, or any message with times in it, such as “0:12 the logo comes too late”.","Add the notes"); if(!text) return;
    try{await settle(); const {new:n,review}=await sendNote("",{text}); toast(n?`${n} new note${n===1?"":"s"}.`:review.answer?.ok?"Approved. There are no new notes.":"You have these notes already.");}catch(e){oops(e);}},
  noteshow:b=>seek(noteAt(noteOf(b))+.05),
  notedone:async b=>{try{await sendNote("/"+b.dataset.id,{done:!noteOf(b).done});}catch(e){oops(e);}},
  notedrop:async b=>{if(await ask("Delete this note?",noteOf(b).text,"Delete")) try{await sendNote("/"+b.dataset.id,undefined,"DELETE");}catch(e){oops(e);}},
  notewrite:b=>{const n=noteOf(b); if(sel!==n.scene) pick(n.scene); askWriter(`The writer is changing scene ${F.scenes.findIndex(s=>s.id===n.scene)+1}…`,n.text,n.scene);},
};
