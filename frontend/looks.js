"use strict";
// The looks of a person in the library: other clothes, other hair, ill, heavier, older. They stand above the form of the entry (library.js) and are kept at once, without its Save button.
const MARKS={same:["ok","check","Same face"],agreed:["ok","check","You said this is them"],close:["warn","look","Close. Have a look yourself"],other:["bad","look","Looks like somebody else"],still:["warn","look","Hardly changed"],old:["warn","redo","Drawn from an earlier picture"],none:["","picture","No picture"]};
const MARKED={close:"The face is a little different. Is this them?",other:"Slate Studio drew this up to three times and kept the likest. No scene takes it by itself until you say that this is them.",still:"The picture is almost the same as before. Draw it again, or say more exactly what is different.",old:"Their picture has changed since. Draw this look again, so that it fits."};
const lookMark=l=>{const m=MARKS[l.mark]; return m?`<span class="lookmark ${m[0]}">${icon(m[1])}${m[2]}</span>`:"";};
const lookPic=(l,big)=>`<span class="pic">${l.file?`<img src="${esc(url(big?l.file:l.small))}" alt="" loading="lazy">`:icon("person")}</span>`;
function lookPart(){  // what stands above the form; E.open: the open look, "new", or ""
  if(!E.id||E.kind!=="person"||!E.image) return "";
  const off=E.working?" disabled":"", l=E.looks.find(l=>l.id===E.open), busy=E.working==="look", tile=(id,pic,name,more="")=>`<button type="button" class="open" data-act="look" data-id="${id}" data-k="look${id}" aria-expanded="${E.open===id}"${off}>${pic}<b>${name}</b>${more}</button>`;
  const ideas=E.ideas||[], again=can("references");
  const panel=l?`<div class="lookopen" role="group" aria-label="${esc(l.name)}"><div class="lookpair"><div>${lookPic({file:E.image},true)}<p class="dust small">Usual</p></div><div>${lookPic(l,true)}<p class="small">${esc(l.name)}</p></div></div>${lookMark(l)}${MARKED[l.mark]?`<p class="dust small">${MARKED[l.mark]}</p>`:""}
      ${field("Name",`<input type="text" data-look="name" maxlength="60" value="${esc(l.name)}">`)}${field("How the voice changes",`<input type="text" data-look="how" maxlength="120" value="${esc(l.how)}" placeholder="Not at all">`)}
      <div class="tools"><button type="button" class="quiet" data-act="lookdrop"${off}>${icon("trash")}Delete</button><button type="button" data-act="lookphoto"${off}>${icon("upload")}Use a photo</button>${again?`<button type="button" data-act="lookredraw" data-k="lookredraw"${off}>${icon("spark")}${busy?"Drawing…":"Draw again"}</button>`:""}${["close","other","still"].includes(l.mark)?`<button type="button" data-act="lookagreed"${off}>${icon("check")}This is them</button>`:""}</div><input type="file" name="lookfile" accept="${ACCEPT.image}" aria-label="A photo of this look" hidden></div>`
    :E.open==="new"?`<div class="lookopen" role="group" aria-label="Another look"><p class="dust small">Choose one or more, or say it in your own words. They are drawn together, from the usual picture.</p><div class="chips">${O.look_ideas.map(k=>`<button type="button" class="chip" data-act="lookidea" data-v="${k}" data-k="idea${k}" aria-pressed="${ideas.includes(k)}"${off}>${k}</button>`).join("")}</div>
      ${field("In your own words",`<textarea data-look="words" maxlength="500" placeholder="A cut above the left eye, a torn sleeve">${esc(E.lookWords||"")}</textarea>`)}<p class="dust small">A child needs an entry of its own: face, height and voice are different.</p>
      <div class="tools"><button type="button" class="primary" data-act="lookdraw" data-k="lookdraw"${off}>${icon("spark")}${busy?"Drawing, then checking the face…":"Draw it"}</button></div></div>`:"";
  return `<section class="looks" aria-label="Looks"><h3>Looks</h3><p class="dust small">Clothes, hair, health, weight, years. The face and the voice stay.</p>${again?"":needs("Drawing another look","FLUX.2 klein")}
    <div class="lookgrid"><div class="open">${lookPic({file:E.image,small:E.small})}<b>Usual</b></div>${E.looks.map(l=>tile(l.id,lookPic(l),esc(l.name),lookMark(l))).join("")}${again?tile("new",`<span class="pic">${icon("plus")}</span>`,"Another look"):""}</div>${panel}</section>`;
}
const looked=(mine,e)=>{Object.assign(mine,{looks:e.looks}); kept=kept.map(k=>k.id===e.id?{...k,looks:e.looks}:k); if(page==="library") paintKept();};
const drawLook=(asked,after=()=>{})=>working("look",async mine=>{const had=new Set(mine.looks.map(l=>l.id)), e=await jobDone(await api(`/library/${mine.id}/looks`,asked)); looked(mine,e); after(mine,e.looks.find(l=>!had.has(l.id)));});
async function changeLook(change,mine=E,id=E.open){try{looked(mine,await api(`/library/${mine.id}/looks/${id}`,change));}catch(e){oops(e);}}
document.addEventListener("input",e=>{if(E&&e.target.dataset?.look==="words") E.lookWords=e.target.value;});
document.addEventListener("change",async e=>{
  const el=e.target, k=el.dataset?.look; if(!E||!el.closest("#dialog")) return;
  if(k==="name"&&!el.value.trim()) return paintEntry(); if(k==="name"||k==="how") return changeLook({[k]:el.value.trim()});
  if(el.name==="lookfile"&&el.files[0]){const f=new FormData(), id=E.open; f.append("file",el.files[0]); working("photo",async mine=>looked(mine,await api(`/library/${mine.id}/looks/${id}/photo`,f)));}
});
const lookActs={
  filmlooks:async b=>{const fid=F.fid, id=b.dataset.id; try{await settle(); const v=await api(`/film/${fid}/looks`,{member:id}); if(F?.fid!==fid) return; const n=v.cast.find(c=>c.id===id)?.looks?.length; took(v,n?`${n} look${n===1?"":"s"} to choose from in each scene.`:"There are no looks in the library yet.");}catch(e){oops(e);}},
  look:b=>{const id=b.dataset.id; E.open=E.open===id?"":id; paintEntry(); $("#dialog .lookopen")?.scrollIntoView({block:"nearest"});}, lookphoto:()=>$("#dialog [name=lookfile]").click(),
  lookidea:b=>{const v=b.dataset.v, had=E.ideas||[]; E.ideas=had.includes(v)?had.filter(x=>x!==v):[...had,v]; paintEntry();},
  lookdraw:()=>{const ideas=E.ideas||[], words=(E.lookWords||"").trim(); if(!ideas.length&&!words) return toast("Say first what is different."); drawLook({ideas,words},(mine,l)=>Object.assign(mine,{open:l?.id||"",ideas:[],lookWords:""}));},
  lookredraw:()=>drawLook({look:E.open}), lookagreed:async()=>{await changeLook({agreed:true}); if(E) paintEntry();},
  lookdrop:()=>working("drop",async mine=>{const id=mine.open, e=await api(`/library/${mine.id}/looks/${id}`,undefined,"DELETE"); mine.open=""; looked(mine,e);}),
};
