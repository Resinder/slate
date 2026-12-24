"use strict";
// Who and what a new film is about: people, places and things from the library, and a product that is read from its web page.
const CAST_MAX=8;                    // as many as one scene can show
let PG=null;                         // the web page in the dialog: {url, reading, got: what POST /page answered, pick: which picture, name, about}
const stars=()=>DRAFT.mode==="edit"?[]:DRAFT.cast.map(id=>kept.find(e=>e.id===id)).filter(Boolean);
const starRow=()=>stars().length?`<ul class="stars" aria-label="What it is about">${stars().map(e=>`<li>${keptPic(e)}<span>${esc(e.name)}</span><button type="button" class="quiet icon" data-act="uncast" data-id="${e.id}" title="Remove" aria-label="Remove ${esc(e.name)}"${writing?" disabled":""}>${icon("x")}</button></li>`).join("")}</ul>`:"";
const starButtons=()=>`<button type="button" class="quiet" data-act="castpick" aria-haspopup="dialog"${writing?" disabled":""}>${icon("person")}<span>From your library</span></button>`
  +(DRAFT.mode==="ad"?`<button type="button" class="quiet" data-act="frompage" aria-haspopup="dialog"${writing?" disabled":""}>${icon("globe")}<span>From a web page</span></button>`:"");
function unseen(v){ // the writer can leave somebody out: say so while it is easy to change
  const out=v.cast.filter(c=>stars().some(e=>e.id===c.saved)&&!v.scenes.some(s=>s.cast.includes(c.id))).map(c=>c.name);
  if(out.length&&!v.scenes.every(bare)) toast(`Not in any scene yet: ${out.join(", ")}. Choose a scene to add them.`);
}
async function castDialog(){
  try{await loadKept();}catch(e){return oops(e);}
  const list=kept.filter(e=>e.kind!=="voice"), d=$("#dialog"); d.className="choices"; d.onclose=()=>{d.innerHTML=""; if(page==="films"){paintBrief(); $("[data-act=castpick]")?.focus();}};
  d.innerHTML=`<div class="shead"><h2>Who and what is it about?</h2><form method="dialog"><button class="${list.length?"primary":"icon quiet"}"${list.length?">Done":` aria-label="Close">${icon("x")}`}</button></form></div>`
    +(list.length?`<div class="grid kept">${list.map(e=>`<div class="tile"><button type="button" class="open" data-act="casttoggle" data-id="${e.id}" aria-pressed="${DRAFT.cast.includes(e.id)}">${keptPic(e)}<h3>${esc(e.name)}</h3><p class="dust small">${keptLine(e)}</p></button></div>`).join("")}</div>`
      :`<div class="empty">${icon("person")}<h2>Your library is empty</h2><p>Add people, places and products once, then use them in every film.</p><a class="btn" href="#/library">Open the library</a></div>`);
  d.showModal();
}
function pageDialog(){
  const d=$("#dialog"); PG={url:"",reading:false,got:null,pick:0,name:"",about:""}; d.className="frompage"; d._html=""; d.onclose=()=>{PG=null; d._html=""; d.innerHTML=""; $("[data-act=frompage]")?.focus();}; paintPage(); d.showModal(); $("#pageurl").focus();
}
function paintPage(){
  const {url,reading,got,pick}=PG;
  put($("#dialog"),`<div class="shead"><h2>From a web page</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div><form id="pageform">
    <div class="field"><label for="pageurl">Address of the product’s page</label><div class="pageurl"><input id="pageurl" type="text" inputmode="url" autocomplete="off" spellcheck="false" placeholder="https://" data-k="url" value="${esc(url)}" required${reading?" disabled":""}><button${got?"":' class="primary"'} data-k="read" type="${got?"button":"submit"}" data-act="readpage"${reading?" disabled":""}>${reading?"Reading…":got?"Read again":"Read the page"}</button></div></div>
    ${got?`${got.pictures.length?`<h3 id="pagepics">Which picture shows it best?</h3><div class="pagepics" role="group" aria-labelledby="pagepics">${got.pictures.map((p,i)=>`<button type="button" data-act="pagepic" data-i="${i}" data-k="p${i}" aria-pressed="${i===pick}" aria-label="Picture ${i+1}"><img src="${esc(p)}" alt=""></button>`).join("")}</div>`:`<p class="note">There is no picture on this page that can be used. You can add a photo to your library later.</p>`}
      ${field("Short name",`<input type="text" name="called" maxlength="60" value="${esc(PG.name)}"${pick<0?"":" required"}>`)}${field("For the brief",`<textarea name="about" rows="5">${esc(PG.about)}</textarea>`)}
      <div class="end"><button class="primary" data-k="use">${pick<0?"Use the words":"Use it"}</button></div>`
      :`<p class="dust small">Slate Studio takes the name, the description and the pictures. The product goes into your library, and its words into the brief. Use only pages and pictures that you may advertise with.</p>`}</form>`);
}
async function readPage(){
  const mine=PG; if(!mine||mine.reading) return; mine.url=$("#pageurl").value.trim(); if(!mine.url) return $("#pageurl").focus();
  Object.assign(mine,{reading:true,got:null}); paintPage();
  try{const got=await api("/page",{url:mine.url}); Object.assign(mine,{got,url:got.url,pick:got.pictures.length?0:-1,name:got.name,about:[got.name+(got.brand&&!got.name.toLowerCase().includes(got.brand.toLowerCase())?` by ${got.brand}`:""),got.about,got.price&&`Price: ${got.price}`].filter(Boolean).join("\n")});}
  catch(e){oops(e);}
  mine.reading=false; if(PG===mine){paintPage(); (mine.got?$("[data-act=pagepic]")||$("#pageform [name=called]"):$("#pageurl")).focus();}
}
async function usePage(){
  const mine=PG; if(!mine.got||document.activeElement.id==="pageurl") return readPage();  // Enter in the address reads it again
  const {got,pick}=mine, {called,about:words}=$("#pageform").elements, name=called.value.trim(), about=words.value.trim(), b=$("#pageform .end button"); b.disabled=true;
  try{
    if(pick>=0){const fd=new FormData(); fd.append("kind","object"); fd.append("name",name); fd.append("photo",await(await fetch(got.pictures[pick])).blob(),"product.jpg");
      const e=await api("/library",fd), same=x=>x.name.trim().toLowerCase()===name.toLowerCase(); DRAFT.cast=[...stars().filter(x=>!same(x)).map(x=>x.id),e.id].slice(-CAST_MAX); await loadKept();}
    DRAFT.synopsis=[DRAFT.synopsis.trim(),about].filter(Boolean).join("\n\n"); if(page==="films") paintBrief(); if(PG===mine) $("#dialog").close();
  }catch(e){b.disabled=false; oops(e);}
}
const castActs={
  castpick:castDialog, frompage:pageDialog, readpage:readPage,
  casttoggle:b=>{const {id}=b.dataset, on=DRAFT.cast.includes(id); if(!on&&stars().length>=CAST_MAX) return toast(`Choose at most ${CAST_MAX}. You can add more to the film later.`);
    DRAFT.cast=on?DRAFT.cast.filter(x=>x!==id):[...stars().map(e=>e.id),id]; b.setAttribute("aria-pressed",!on);},
  uncast:b=>{DRAFT.cast=DRAFT.cast.filter(x=>x!==b.dataset.id); paintBrief(); ($("[data-act=uncast]")||$("[data-act=castpick]")).focus();},
  pagepic:b=>{const i=+b.dataset.i, {called,about}=$("#pageform").elements; Object.assign(PG,{pick:PG.pick===i?-1:i,name:called.value,about:about.value}); paintPage();},
};
