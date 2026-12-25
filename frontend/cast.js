"use strict";
// Who and what a new film is about: people, places and things from the library, and a product that is read from its web page.
const CAST_MAX=8;                    // as many as one scene can show
// The web pages in the dialog: {urls, at: which of them, reading, got: what POST /page answered, pick: which picture, name, about, next: the answer for the one that comes, taken: names, bad: [{url,why}]}
let PG=null;
const stars=()=>DRAFT.mode==="edit"?[]:DRAFT.cast.map(id=>kept.find(e=>e.id===id)).filter(Boolean);
const products=()=>stars().filter(e=>e.kind==="object"), manyAds=()=>DRAFT.mode==="ad"&&!pics.length&&!scriptOn()&&products().length>1, eachAd=()=>DRAFT.each&&manyAds();
const knownEnough=()=>!scriptOn()&&(eachAd()?products().every(e=>e.about):stars().some(e=>e.about));  // the library says enough about them, so the brief may be empty
const starRow=()=>stars().length?`<ul class="stars" aria-label="What it is about">${stars().map(e=>`<li>${keptPic(e)}<span>${esc(e.name)}</span><button type="button" class="quiet icon" data-act="uncast" data-id="${e.id}" title="Remove" aria-label="Remove ${esc(e.name)}"${writing?" disabled":""}>${icon("x")}</button></li>`).join("")}</ul>${manyAds()?`<div class="eachad">${check(`data-act="eachad"${writing?" disabled":""}`,DRAFT.each,"One ad for each product",`${products().length} ads with the same words from you, the same look and voice${stars().length>products().length?`, and with ${new Intl.ListFormat("en").format(stars().filter(e=>e.kind!=="object").map(e=>esc(e.name)))} in all of them`:""}`)}</div>`:""}`:"";
const starButtons=()=>`<button type="button" class="quiet" data-act="castpick" aria-haspopup="dialog"${writing?" disabled":""}>${icon("person")}<span>From your library</span></button>`
  +(DRAFT.mode==="ad"?`<button type="button" class="quiet" data-act="frompage" aria-haspopup="dialog"${writing?" disabled":""}>${icon("globe")}<span>From a web page</span></button>`:"");
function unseen(v){ // the writer can leave somebody out: say so while it is easy to change
  const out=v.cast.filter(c=>stars().some(e=>e.id===c.saved)&&!v.scenes.some(s=>s.cast.includes(c.id))).map(c=>c.name);
  if(out.length&&!v.scenes.every(bare)) toast(`Not in any scene yet: ${out.join(", ")}. Choose a scene to add them.`);
}
async function castDialog(){
  try{await loadKept();}catch(e){return oops(e);}
  const list=inTurn(kept.filter(e=>e.kind!=="voice"),ORDERS,"kept"), d=$("#dialog"); sifts.cast=""; d.className="choices"; d.onclose=()=>{d.innerHTML=""; if(page==="films"){paintBrief(); $("[data-act=castpick]")?.focus();}};
  d.innerHTML=`<div class="shead"><h2>Who and what is it about?</h2>${siftBox("cast",list.length,"your library",".grid>.tile")}<form method="dialog"><button${touchy} class="${list.length?"primary":"icon quiet"}"${list.length?">Done":` aria-label="Close">${icon("x")}`}</button></form></div>`
    +(list.length?`<div class="grid kept">${list.map(e=>`<div class="tile"><button type="button" class="open" data-act="casttoggle" data-id="${e.id}" aria-pressed="${DRAFT.cast.includes(e.id)}">${keptPic(e)}<h3>${esc(e.name)}</h3><p class="dust small">${keptLine(e)}</p></button></div>`).join("")}</div>`
      :`<div class="empty">${icon("person")}<h2>Your library is empty</h2><p>Add people, places and products once, then use them in every film.</p><a class="btn" href="#/library">Open the library</a></div>`);
  d.showModal();
}
// Several addresses are read one after the other; while the user looks at one page, the next one is already being read.
function pageDialog(){
  const d=$("#dialog"); PG={urls:[],at:0,reading:false,got:null,taken:[],bad:[]}; d.className="frompage"; d._html=""; d.onclose=()=>{PG=null; d._html=""; d.innerHTML=""; $("[data-act=frompage]")?.focus();}; paintPage(); d.showModal(); $("#pageurl").focus();
}
function paintPage(){
  const {urls,at,reading,got,pick,bad,name,about}=PG, n=urls.length, last=at===n-1;
  put($("#dialog"),`<div class="shead"><h2>From a web page</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div><form id="pageform">`
    +(reading||got?`<p class="dust small pagenow" role="status">${n>1?`Page ${at+1} of ${n}: `:""}${reading?"reading ":""}${esc(urls[at])}${reading?"…":""}</p>`:"")
    +(got?`${got.pictures.length?`<h3 id="pagepics">Which picture shows it best?</h3><div class="pagepics" role="group" aria-labelledby="pagepics">${got.pictures.map((p,i)=>`<button type="button" data-act="pagepic" data-i="${i}" data-k="p${i}" aria-pressed="${i===pick}" aria-label="Picture ${i+1}"><img src="${esc(p)}" alt=""></button>`).join("")}</div>`:`<p class="note">There is no picture on this page that can be used. You can add a photo in your library later.</p>`}
      ${field("Short name",`<input type="text" name="called" maxlength="60" value="${esc(name)}" required>`)}${field("What the writer should know",`<textarea name="about" rows="5" maxlength="2000">${esc(about)}</textarea>`)}
      <div class="end"><button type="button" class="quiet" data-act="pageskip">${n>1?"Leave it out":"Another address"}</button><button class="primary" data-k="use">${last?"Use it":"Use it and go on"}</button></div>`
    :reading?"":`${bad.length?`<div class="note warn" role="alert">${bad.map(b=>`<p>${bad.length>1?esc(b.url)+": ":""}${esc(b.why)}</p>`).join("")}</div>`:""}
      <div class="field"><label for="pageurl">Address of the product’s page</label><textarea id="pageurl" rows="3" inputmode="url" autocomplete="off" spellcheck="false" placeholder="https://" required>${esc(bad.map(b=>b.url).join("\n"))}</textarea><p class="dust small">For several products, write one address in each line.</p></div>
      <div class="end"><button class="primary">Read the page</button></div>
      <p class="dust small">Slate Studio takes the name, the description and the pictures. The product goes into your library with them. Use only pages and pictures that you may advertise with.</p>`)+`</form>`);
}
const pageAhead=(p,i)=>{p.next=p.urls[i]&&api("/page",{url:p.urls[i]}).then(got=>({got}),e=>({why:e.message}));};
function readPages(){
  const urls=[...new Set($("#pageurl").value.split("\n").map(u=>u.trim()).filter(Boolean))], room=CAST_MAX-stars().length; if(!urls.length) return $("#pageurl").focus();
  if(urls.length>room) return toast(room?`There is room for ${room} more. An ad can be about ${CAST_MAX} people and things at most.`:`You have chosen ${CAST_MAX} already. Remove one first.`);
  Object.assign(PG,{urls,at:0,bad:[]}); pageAhead(PG,0); showPage(PG);
}
async function showPage(mine){
  Object.assign(mine,{got:null,reading:true}); paintPage(); const {got,why}=await mine.next; if(PG!==mine) return;
  pageAhead(mine,mine.at+1); mine.reading=false; if(why){mine.bad.push({url:mine.urls[mine.at],why}); return turnPage(mine);}
  Object.assign(mine,{got,pick:got.pictures.length?0:-1,name:got.name,about:[got.brand&&!got.name.toLowerCase().includes(got.brand.toLowerCase())&&"By "+got.brand,got.about,got.price&&`Price: ${got.price}`].filter(Boolean).join("\n").slice(0,2000)});
  paintPage(); ($("[data-act=pagepic]")||$("#pageform [name=called]")).focus();
}
function turnPage(mine){ // to the next page; after the last one, what could not be read stays there to be corrected
  if(++mine.at<mine.urls.length) return showPage(mine);
  mine.got=null; if(!mine.bad.length) return $("#dialog").close(); paintPage(); $("#pageurl").focus();
}
async function usePage(){
  const mine=PG; if(!mine.got) return readPages();
  const {got,pick,taken}=mine, {called,about}=$("#pageform").elements, name=called.value.trim(), key=name.toLowerCase(), b=$("#pageform .end .primary"); if(!name) return called.focus();
  if(taken.includes(key)){called.focus(); return toast(`There is a “${name}” already. Give this one another name, so that the writer can tell them apart.`);}
  b.disabled=true;
  try{
    const fd=new FormData(); fd.append("kind","object"); fd.append("name",name); fd.append("about",about.value.trim()); if(pick>=0) fd.append("photo",await(await fetch(got.pictures[pick])).blob(),"product.jpg");
    const e=await api("/library",fd); DRAFT.cast=[...stars().filter(x=>x.name.trim().toLowerCase()!==key).map(x=>x.id),e.id].slice(-CAST_MAX); taken.push(key); if(taken.length>1) DRAFT.each=true;  // several at once are for several ads
    await loadKept(); if(page==="films") paintBrief(); if(PG===mine) turnPage(mine);
  }catch(e){b.disabled=false; oops(e);}
}
// One ad for each product, written one after the other. What could not be written stays in the brief.
async function writeAds(){
  const goods=products(), sent=structuredClone(DRAFT), rest=stars().filter(e=>e.kind!=="object").map(e=>e.id), made=[]; let error;
  for(const e of goods){
    writing=`Writing ad ${made.length+1} of ${goods.length}…`; if(page==="films") paintBrief();
    try{made.push(await penned(await api("/film",{...sent,scenes:+sent.scenes||4,cast:[e.id,...rest],later:true}))); gather(made.at(-1).fid);}catch(x){error=x; break;}
    DRAFT.cast=DRAFT.cast.filter(id=>id!==e.id);
  }
  writing=false; if(error){if(page==="films") paintBrief(); return toast((made.length?`Written: ${made.length} of ${goods.length} ads. They are in Your work, the others are still in the brief. `:"")+error.message);}
  if(["synopsis","cta"].every(k=>DRAFT[k]===sent[k])) Object.assign(DRAFT,{synopsis:"",cta:"",cast:[],each:false}); if(page!=="films") return toast(`${made.length} ads are written. You find them in Your work.`);
  paintBrief(); const all=await ask(`${made.length} ads are written`,"Make them all now, one after the other? Or look at each storyboard first, and change what you like.","Make them all","Look first","primary");
  try{if(all) for(const v of made) await api(`/film/${v.fid}/render`,{what:"film"});}catch(e){oops(e);}
  location.hash="#/work";
}
const castActs={
  castpick:castDialog, frompage:pageDialog, pageskip:()=>PG.urls.length>1?turnPage(PG):(PG.bad=[{url:PG.urls[0],why:""}],PG.got=null,paintPage(),PG.bad=[],$("#pageurl").select()), eachad:b=>{DRAFT.each=b.checked; paintBrief(); $("[data-act=eachad]").focus();},
  casttoggle:b=>{const {id}=b.dataset, on=DRAFT.cast.includes(id); if(!on&&stars().length>=CAST_MAX) return toast(`Choose at most ${CAST_MAX}. You can add more to the film later.`);
    DRAFT.cast=on?DRAFT.cast.filter(x=>x!==id):[...stars().map(e=>e.id),id]; b.setAttribute("aria-pressed",!on);},
  uncast:b=>{DRAFT.cast=DRAFT.cast.filter(x=>x!==b.dataset.id); paintBrief(); ($("[data-act=uncast]")||$("[data-act=castpick]")).focus();},
  pagepic:b=>{const i=+b.dataset.i, {called,about}=$("#pageform").elements; Object.assign(PG,{pick:PG.pick===i?-1:i,name:called.value,about:about.value}); paintPage();},
};
