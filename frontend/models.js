"use strict";
// The Models page: what is installed, what fits this computer, and downloads from Civitai and Hugging Face.
// Uses the helpers of app.js (api, put, esc, field, opt, toast, ask, acts).
const Z={tab:"mine",site:"civitai",q:"",kind:"picture",base:"",on:false,items:null,next:"",loading:false,error:""};  // the search, kept while you look at other pages; on: before a search the page shows what fits the card (finds.js)
let ownSeek="";  // the words looked for among the installed models
let I=null, loads=[], loadTimer=0, scanTimer=0;
let card=null;                       // what the dialog shows: {c, own (installed), set, v (version), files}

const gb=n=>n>=1e12?(n/1e12).toFixed(1)+" TB":n>=1e9?(n/1e9).toFixed(n<1e10?1:0)+" GB":Math.max(1,Math.round(n/1e6))+" MB";
const FIT={fits:["good","Fits your card"],slow:["mid","Runs, but slowly"],large:["low","Needs a larger card"]};
const FITNOTE={slow:"It is larger than your card's memory, so part of it works from the much slower system memory.",large:"It is larger than your card and system memory together can handle. You can download it, but it will probably not run here."};
const tags=(c,fit=c.fit,got)=>`<div class="tags">${got?`<span class="good">On this computer</span>`:""}${FIT[fit]?`<span class="${FIT[fit][0]}">${FIT[fit][1]}</span>`:""}${c.paid?`<span class="mid">${c.paid==="always"?"Paid on Civitai":"Paid until "+freeFrom(c.paid)}</span>`:""}${c.ads===false?`<span class="mid">Not for ads</span>`:""}</div>`;
const TYPES={picture:"Picture model",lora:"Style add-on (LoRA)",video:"Video model",music:"Music model",part:"Part of a model"};
const typeOf=c=>c.kind?TYPES[c.kind]:c.type==="LORA"?TYPES.lora:c.type==="text-to-image"||c.type==="Checkpoint"?/video/i.test(c.base)?TYPES.video:TYPES.picture:c.type==="image-to-video"?TYPES.video:cap((c.type||"").replaceAll("-"," "));
const lacks=s=>s.missing||!s.program, PROGRAMS={speech:"speech fast",steady:"speech fast",acting:"speech fast",natural:"natural"};  // PROGRAMS: what brings the program of a set
const coming=s=>loads.some(d=>(d.status==="waiting"||d.status==="running")&&(d.how&&PROGRAMS[s.id]?.includes(d.how)||s.files.some(f=>f.file===d.file)));  // is something this set lacks on its way?
const active=()=>loads.some(d=>d.status==="waiting"||d.status==="running");
const isHere=c=>!!I?.own?.includes(`${c.site}:${c.id}`);
// what the sites say of a model, in short
const compact=n=>new Intl.NumberFormat("en",{notation:"compact",maximumFractionDigits:1}).format(n), monthOf=at=>new Date(at).toLocaleDateString("en",{month:"short",year:"numeric"});
// the terms of the sites, for somebody who does not know them
const VIDEOGOOD={"Wan 2.2":"closest to your picture","LTX-2":"less than half the time and sharp in HD, strays more from your picture"}, goods=()=>({...O.good,...VIDEOGOOD});  // what each kind of model is good at; the picture models tell it themselves (families.py)
const BASENAME={ZImageTurbo:"Z-Image Turbo",ZImageBase:"Z-Image Base","Wan Video 2.2 I2V-A14B":"Wan 2.2 from a picture","Wan Video 2.2 T2V-A14B":"Wan 2.2 from words","Wan Video 2.2 TI2V-5B":"Wan 2.2 small",LTXV2:"LTX-2","LTXV 2.3":"LTX-2.3"}, baseName=b=>BASENAME[b]||(/, /.test(b)?"":(b||"").split("/").pop());  // on Hugging Face a base is an address, or several
const SMALLER="Compressed, looks almost the same", TINY="Strongly compressed, loses some detail", GRADE={full:"Full quality",fp32:"Full quality, but twice as large as needed",fp8:SMALLER,mxfp8:SMALLER,int8:SMALLER,nvfp4:TINY,int4:TINY};
const freeFrom=p=>new Date(p).toLocaleDateString("en",{day:"numeric",month:"long"});
const liked=c=>[c.downloads&&`${compact(c.downloads)} downloads${c.site==="huggingface"?" a month":""}`,c.likes&&`${compact(c.likes)} like${c.likes===1?"":"s"}`,c.at&&monthOf(c.at)].filter(Boolean).join(", ");
const falling=k=>(a,b)=>k(b)<k(a)?-1:k(b)>k(a)?1:0;
const MODELSORT={name:["By name",(a,b)=>byName(a.name||a.file,b.name||b.file)],size:["Largest first",falling(i=>i.size)],new:["Newest first",falling(i=>i.at)]};
const FOUNDSORT={popular:["Popular this month"],downloads:["Most downloaded"],likes:["Most liked"],new:["Newest"]};  // the site sorts
const foundSort=()=>Object.fromEntries(Object.entries(FOUNDSORT).filter(([k])=>k!==(Z.site==="huggingface"?"downloads":Z.q.trim()?"popular":"")));  // Hugging Face counts one month only; Civitai has no month for a search with words
const foundBy=()=>{const all=foundSort(); return all[LISTED.found]?LISTED.found:Object.keys(all)[0];};
// the line above a list from the sites: what it is, its order, and whether to see what is here already
const listBar=(says,all,list,orders,more="",chips="")=>{const n=all.filter(isHere).length;
  return `<div class="fitshead"><p class="dust">${says}</p><span class="selects"><button type="button" class="chip" data-act="hidemine" data-k="hidemine" aria-pressed="${!!LISTED.hide}">Hide what I have${n?` <span class="dust">${n}</span>`:""}</button>${chips}${orderPick(list,orders)}${more}</span></div>`;};
const notMine=all=>all.map((c,n)=>[c,n]).filter(([c])=>!LISTED.hide||!isHere(c));
// base models of the picture models on this computer: an add-on needs one of its own family
const bases=()=>new Set(I?.bases);

function modelsPage(){
  page="models"; document.title="Models · Slate Studio";
  app.innerHTML=`<div class="page"><div class="mhead"><h1>Models</h1><div class="seg tabs" role="group" aria-label="Models"><button data-act="tab" data-v="mine">Installed</button><button data-act="tab" data-v="find">Find more</button></div></div><div id="rig"></div><div id="locked"></div><div id="loads" aria-live="polite"></div>
    <div id="mbody"></div></div>`;
  paintTab(); loadMine(); watchLoads(); loadFound();
}
async function loadMine(){
  clearTimeout(scanTimer);
  const first=!I; try{I=await api("/models/installed");}catch(e){return oops(e);}
  if(page!=="models") return; if(first&&Z.tab==="find"&&!$("#find").contains(document.activeElement)) paintFind();  // the families are known now
  if(Z.tab==="mine") paintMine(); else{paintRig(); if(Z.items||!Z.on) paintFound();}
  if(I.scanning) scanTimer=setTimeout(loadMine,4000);
}
// what suits this computer, and one button that gets all of it
const bytesOf=sets=>[...new Map(sets.flatMap(s=>s.files).filter(f=>!f.here).map(f=>[f.path,f.size])).values()].reduce((a,x)=>a+x,0);  // sets share files
function paintRig(){
  if(!I||!$("#rig")) return; const h=I.hardware, good=I.sets.filter(s=>s.advised), fast=good.filter(s=>s.fit==="fits").length, slow=good.filter(s=>s.fit==="slow").length, rest=I.sets.length-good.length;
  const get=good.filter(s=>lacks(s)&&!coming(s)), size=bytesOf(get), room=size+5e9<h.free, lack=get.map(s=>s.name+(s.program?"":" (its program)"));
  put($("#rig"),`<section class="rig"><p class="vram">${h.vram?`${Math.round(h.vram/2**30)}<small>GB</small>`:"?"}</p>
    <div><h2>${h.vram?esc(h.gpu):"Unknown graphics card"}</h2><p class="dust">${h.vram?`Of the ${I.sets.length} model sets that Slate Studio recommends for its work, ${fast||"none"} run${fast>1?"":"s"} at full speed on this card${slow?`, ${slow} more slowly`:""}${rest?`, and ${rest} ${rest===1?"is":"are"} not worth the download`:""}.`:"Slate Studio cannot say what fits, and suggests everything."}</p>
      <p class="dust small">${h.vram?`${Math.round(h.vram/2**30)} GB of video memory (VRAM), `:""}${Math.round(h.ram/2**30)} GB of system memory. ${gb(h.free)} free on the disk.${I.rows?.length?` <button class="quiet" data-act="freeup" data-k="freeup">Free up space</button>`:""}</p></div>
    <div class="want">${get.length?`<button class="primary" data-act="getrig" data-k="getrig"${room?"":" disabled"}>${icon("download")}Download what is missing${size?", "+gb(size):""}</button><p class="dust small">${esc(lack.slice(0,3).join(", "))}${lack.length>3?` and ${lack.length-3} more`:""}</p>${room?"":`<p class="err small">There is not enough free space. Delete what you do not need, or choose another folder in <a href="#/setup">Setup</a>.</p>`}`
      :`<p class="have">${icon(active()?"download":"check")}${active()?"The rest is on its way":"You have every set that suits it"}</p>${finds?.items.length&&Z.tab==="mine"?`<button data-act="showfits" data-k="showfits">See more models that fit</button>`:""}`}</div></section>`);
}
function paintTab(){
  document.querySelectorAll(".tabs button").forEach(b=>b.setAttribute("aria-pressed",b.dataset.v===Z.tab));
  $("#mbody")._html=null; if(Z.tab==="mine") return paintMine();
  $("#mbody").innerHTML=`<form id="find" role="search"></form><div id="found"></div>`; paintFind(); paintRig(); if(Z.items||!Z.on) paintFound(); else find();
}
const KIND={picture:"picture",lora:"spark",video:"motion",quick:"motion",music:"music",speech:"voice",steady:"voice",acting:"voice",natural:"voice",effects:"sound",dub:"globe",references:"person",faces:"person",lips:"lips",detail:"spark",change:"look",pose:"person",follow:"motion",cutout:"cut",solid:"object"};
const pic=c=>`<div class="pic">${icon(KIND[c.kind]||(c.type==="LORA"?"spark":"picture"))}${c.images?.length?`<img src="${esc(c.images[0])}" alt="" loading="lazy" referrerpolicy="no-referrer">`:""}</div>`;  // the icon stays behind the picture, in case that does not load
const clipOf=u=>u.includes("/anim=false,")?u.replace("/anim=false,","/transcode=true,"):"";  // the video that a picture from Civitai was taken from
document.addEventListener("error",e=>{if(e.target.matches?.("#mbody .pic img,.shots img,.brush img,.racks img")) e.target.remove();},true);
document.addEventListener("pointerover",e=>{
  const b=e.pointerType==="mouse"&&e.target.closest?.("#mbody .open"), p=b?b.querySelector(".pic"):null, u=clipOf(p?.querySelector("img")?.src||""); if(!u||p.querySelector("video")) return;
  const v=document.createElement("video"); Object.assign(v,{muted:true,loop:true,autoplay:true,playsInline:true,src:u}); p.append(v); b.addEventListener("pointerleave",()=>v.remove(),{once:true});
});
const tile=(c,from,n,line,extra="")=>`<article class="tile"><button class="open" data-act="model" data-from="${from}" data-n="${n}">${pic(c)}<h3>${esc(c.name||c.file)}</h3><p class="dust small">${line}</p>${tags(c,from==="mine"?c.fit:"",from!=="mine"&&isHere(c))}</button>${extra}</article>`;
// what Slate cannot use, in groups: each says why. all: [[card, its number]], the largest group first
const throughFlow=u=>u?.flow?`<div class="btnrow"><button type="button" data-act="throughflow">${icon("flow")}Use it through a workflow</button></div>`:"";
const reasons=(all,draw)=>{const by=new Map(); for(const x of all) by.set(x[0].unused.title,[...by.get(x[0].unused.title)||[],x]);
  return [...by.values()].sort((a,b)=>b.length-a.length).map(r=>`<section class="reason"><h3>${esc(r[0][0].unused.title)}</h3><p class="dust small">${whyNot(r[0][0].unused)}</p>${throughFlow(r[0][0].unused)}<div class="grid">${r.map(draw).join("")}</div></section>`).join("");};
const shelf=(title,note,tiles)=>`<div class="shelf"><h2>${title}</h2><span class="dust small">${note}</span></div><div class="grid">${tiles}</div>`;

// how much of the card's memory a set takes; what does not fit is drawn in another colour
const memory=s=>{const v=I.hardware.vram, n=s.heavy+2*2**30, say=[!lacks(s)&&`${gb(s.size)} on your disk`,s.heavy>5e8&&`${n>v&&v?"wants":"works in"} about ${gb(n)} of video memory`].filter(Boolean); return say.length?`<p class="small dust">${cap(say.join(", "))}</p>`:"";};
const setTile=(s,n)=>`<article class="tile${s.advised||!lacks(s)?"":" off"}"><button class="open" data-act="model" data-from="set" data-n="${n}">${icon(KIND[s.id])}<h3>${esc(s.name)}</h3><p class="dust small">${esc(s.job)}</p>${s.why&&lacks(s)?`<p class="small why">${esc(s.why)}</p>`:""}${tags(s)}${memory(s)}</button>${lacks(s)?`<div class="btnrow"><button${s.advised?` class="primary"`:""} data-act="getset" data-id="${s.id}"${coming(s)?" disabled":""}>${coming(s)?"Downloading…":s.missing?(s.advised?"Download ":"Download anyway, ")+gb(s.missing):"Get its program"}</button></div>`:""}</article>`;
const DAMAGED="Longer or shorter than it should be, so Slate Studio does not use it. If you are still copying it here, wait until that is done";
function paintMine(){
  paintRig(); if(!I) return put($("#mbody"),`<p class="dust" style="margin-top:22px">Looking at your model folder…</p>`);
  const at=new Map(I.items.map((i,n)=>[i,n])), listed=inTurn(I.items,MODELSORT,"models").map(i=>[i,at.get(i)]);
  const rows=k=>listed.filter(([i])=>i.kind===k&&!i.mine&&!i.damaged), works=i=>i.works, own=(k,title,note,only=()=>true)=>{const r=rows(k).filter(([i])=>only(i)&&hasWords(`${i.name} ${i.file} ${i.base}`,ownSeek)); return r.length?shelf(title,note,r.map(([i,n])=>tile(i,"mine",n,[baseName(i.base),gb(i.size)].filter(Boolean).map(esc).join(", "),needs(i)||newerHere(i))).join("")):"";};
  // where a damaged file came from is known: its site, or a download that did not end well
  const again=i=>{const on=loads.some(l=>l.file===i.file&&(l.status==="waiting"||l.status==="running")); return i.site||loads.some(l=>l.file===i.file)?`<div class="btnrow"><button class="primary" data-act="renewmodel" data-path="${esc(i.path)}"${on?" disabled":""}>${on?"Downloading…":"Download again"}</button></div>`:"";};
  const bad=I.items.map((i,n)=>[i,n]).filter(([i])=>i.damaged&&!i.mine);
  const idle=["lora","picture","video","music"].flatMap(rows).filter(([i])=>!i.works);
  const mine=["picture","video","lora"].flatMap(rows).filter(([i])=>i.works), parts=rows("part"), makeRoom=`<div class="btnrow" style="margin:0 0 16px"><button type="button" data-act="freeup">${icon("trash")}Choose what to delete</button></div>`, rank=s=>!lacks(s)?1:s.advised?0:2;  // what to get, what is there, what does not suit this card
  // a video model is two files; how large the other one is, only its site knows
  function needs(i){const f=[...(i.other?[{file:i.other,half:true}]:[]),...i.needs]; if(!f.length) return ""; const on=coming({files:f});
    return `<p class="note small">It cannot ${i.pair?"animate":"draw"} yet: ${f.map(x=>x.half?"its other half":esc(x.file)).join(" and ")} ${f.length>1?"are":"is"} missing.</p><div class="btnrow"><button class="primary" data-act="getparts" data-path="${esc(i.path)}"${on?" disabled":""}>${on?"Downloading…":i.other?"Download it":"Download "+gb(f.reduce((a,x)=>a+x.size,0))}</button></div>`;}
  put($("#mbody"),(I.scanning?`<p class="note small" style="margin:18px 0 0">Asking Civitai and Hugging Face what your models are: ${esc(I.scanning)}</p>`:"")
    +(bad.length?shelf(bad.length===1?"A damaged file":"Damaged files",DAMAGED,bad.map(([i,n])=>tile(i,"mine",n,[i.file,gb(i.size)].map(esc).join(", "),again(i))).join("")):"")
    +newerShelf()
    +`<div class="chain">${I.sets.map((s,n)=>[s,n]).sort(([a],[b])=>rank(a)-rank(b)).map(x=>setTile(...x)).join("")}</div>`
    +(mine.length>1?`<div class="fitshead ownhead"><p class="dust">You added ${mine.length} models yourself, together ${gb(mine.reduce((a,[i])=>a+i.size,0))}.</p><span class="selects">${mine.length>8?`<input type="search" data-z="own" data-k="own" aria-label="Search your models" placeholder="Search" value="${esc(ownSeek)}">`:""}${orderPick("models",MODELSORT)}</span></div>`:"")
    +(ownSeek&&!mine.some(([i])=>hasWords(`${i.name} ${i.file} ${i.base}`,ownSeek))?`<p class="dust">None of your models is called that. <button class="quiet" data-act="findown">Look for it on Civitai</button></p>`:"")+own("picture","Your picture models","Choose one in a film's settings, or let Auto decide",works)+own("video","Your video models","Choose one in a film's settings, under Look",works)+own("lora","Your style add-ons","Choose one in a film's settings",works)
    +[[idle.filter(([i])=>i.fit!=="large"),n=>`${n} more file${n===1?"":"s"} ${I.hardware.vram?`fit${n===1?"s":""} your card, but Slate Studio has no use for ${n===1?"it":"them"} yet`:"that Slate Studio has no use for yet"}`],[idle.filter(([i])=>i.fit==="large"),n=>`${n} more ${n===1?"is":"are"} too large for your card, and Slate Studio has no use for ${n===1?"it":"them"} either`]].map(([r,title])=>r.length?`<details class="odd"><summary>${title(r.length)}, ${gb(r.reduce((a,[i])=>a+i.size,0))}</summary><p class="dust small">Nothing is wrong with these files or with your card. Another program, such as ComfyUI, may use them.</p>${makeRoom}${reasons(r,([i,n])=>tile(i,"mine",n,esc([baseName(i.base)||"Kind unknown",gb(i.size)].join(", ")),newerHere(i)))}</details>`:"").join("")
    +(parts.length?`<details style="margin-top:42px"><summary>${parts.length} other file${parts.length===1?"":"s"}, for example text encoders and VAEs, ${gb(parts.reduce((a,[i])=>a+i.size,0))}</summary>${makeRoom}<table class="parts">${parts.map(([i])=>{const who=holders(i.path); return `<tr><td>${esc(i.path)}${who.length?`<br><span class="dust">Needed by ${esc(fewOf(who))}</span>`:""}</td><td>${gb(i.size)}</td></tr>`;}).join("")}</table></details>`:"")
    +`<p class="dust small" style="margin-top:26px">You can also copy model files into ${esc(I.folder)} yourself. <button class="quiet" data-act="rescan">Look for new files</button></p>
      <p class="dust small">Newer versions of your own models are looked for once a day; the sets get theirs with an update of Slate Studio. <button class="quiet" data-act="checknewer" data-k="checknewer"${findsBusy?" disabled":""}>${findsBusy?"Looking…":"Look for newer versions now"}</button></p>`);
}

// ---- search ----
const VIDEOS=["Wan Video 2.2 I2V-A14B","Wan Video 2.2 T2V-A14B","Wan Video 2.2 TI2V-5B","LTXV 2.3","LTXV2","Hunyuan Video","MiniMax H3"];
function paintFind(){
  const has=bases(), good=goods(), all=Z.kind==="video"?VIDEOS:I?.families||[], mine=all.filter(b=>has.has(b)), list=(title,bs)=>bs.length?`<optgroup label="${title}">${bs.map(b=>opt(b,baseName(b)+(good[b]?`: ${good[b]}`:""),Z.base)).join("")}</optgroup>`:"";
  $("#find").innerHTML=field("Search",`<input type="search" data-z="q" value="${esc(Z.q)}" placeholder="film grain, or a model's web address">`)
    +field("What",`<select data-z="kind">${["picture","lora","video"].map(k=>opt(k,TYPES[k].replace(/ \(|$/,"s$&"),Z.kind)).join("")}</select>`)
    +field("Made for",`<select data-z="base">${opt("","Any base model",Z.base)}${list("You have a model of these",mine)}${list(Z.kind==="video"?"Video models":mine.length?"Others":"Slate Studio works with",all.filter(b=>!has.has(b)))}</select>`)
    +field("From",`<select data-z="site">${opt("civitai","Civitai",Z.site)}${opt("huggingface","Hugging Face",Z.site)}</select>`)+`<button class="primary">Search</button>`;
}
let asked=0;
async function find(more){
  const n=++asked; Z.on=true; Z.loading=true; Z.error=""; if(!more){Z.items=null; Z.next="";} paintFound();
  try{
    const r=await api("/models/search?"+new URLSearchParams({site:Z.site,q:Z.q,kind:Z.kind,base:Z.base,cursor:more?Z.next:"",order:foundBy()}));
    if(n!==asked) return;  // another search has started since
    Z.left=(more?Z.left:0)+(r.left||0); const seen=new Set((more?Z.items:[]).map(c=>c.id)); Z.items=[...(more?Z.items:[]),...r.items.filter(c=>!seen.has(c.id))]; Z.next=r.next;
  }catch(e){if(n!==asked) return; Z.error=e.message;}
  Z.loading=false; paintFound();
}
const accountNote=()=>(!Z.on||Z.site==="civitai")&&I&&!I.keys.civitai?`<div class="note small keyless">Civitai gives most of its files only to people with a free account.<button type="button" data-act="addkey">Connect it in Setup</button></div>`:"";
const RUNS=[["fits","Fits your card",""],["slow","Runs, but slowly","Part of it works from system memory"],["large","Needs a larger card","You can download it, but it will probably not run here"]];
// made for other programs: those stand folded away below what is of use here
const useless=c=>!!c.unused;
function paintFound(){
  const has=bases(), line=c=>{const missing=c.type==="LORA"&&c.base&&I&&!has.has(c.base); return `${esc([baseName(c.base)||"Kind unknown,",(!baseName(c.base)||c.site==="huggingface")&&"by "+c.by].filter(Boolean).join(" "))}${c.size?", "+gb(c.size):""}${missing&&!useless(c)?". You have no picture model for it yet":""}<br>${liked(c)}`;};
  if(!Z.on) return put($("#found"),accountNote()+fitsHtml());
  const all=notMine(Z.items||[]), good=all.filter(([c])=>!useless(c)), odd=all.filter(([c])=>useless(c)), only=LISTED.works&&all.length>1, tiles=r=>r.map(([c,n])=>tile(c,"found",n,line(c))).join("");
  put($("#found"),`<button type="button" class="quiet back" data-act="unfind">${icon("left")}What fits your card</button>`+accountNote()+(Z.kind==="video"?`<p class="note small">Slate Studio animates with Wan 2.2 models that start from a picture (I2V-A14B). Other video models are only for ComfyUI itself.</p>`:"")
    +(Z.items?.length?listBar("What fits your card comes first.",Z.items,"found",foundSort(),"",`<button type="button" class="chip" data-act="onlyworks" data-k="onlyworks" aria-pressed="${!!LISTED.works}">Only what works here</button>`):"")
    +(all.length?[...RUNS,["","Size unknown","Open one to see its files"]].map(([fit,title,note])=>{const r=good.filter(([c])=>(FIT[c.fit]?c.fit:"")===fit);
      return r.length?shelf(title,note,tiles(r)):"";}).join(""):"")
    +(odd.length&&!good.length&&!only&&!Z.loading?`<p class="dust" style="margin-top:22px">Nothing here works with Slate Studio${Z.next?" on this page":""}.</p>`:"")
    +(odd.length&&only&&!Z.loading?`<p class="dust" style="margin-top:22px">${good.length?`${odd.length} more ${odd.length===1?"does":"do"} not work with Slate Studio.`:`Nothing here works with Slate Studio${Z.next?" on this page":""}.`} <button type="button" class="quiet" data-act="onlyworks">Show ${odd.length===1?"it":"them"} and say why</button></p>`:"")
    +(odd.length&&!only?`<details class="odd" open><summary>${odd.length} ${good.length?"more ":""}that Slate Studio cannot use</summary>${reasons(odd,([c,n])=>tile(c,"found",n,line(c)))}</details>`:"")
    +(Z.error?`<div class="fail" role="alert">${esc(Z.error)}</div>`:"")
    +(Z.loading?`<p class="dust" style="margin-top:18px">Searching…</p>`:Z.items?.length&&!all.length?`<p class="dust">You have all of these already.</p>`:!Z.items?.length&&!Z.error?`<p class="dust">Nothing found${Z.next?" on this page":""}. Try another word${Z.base?" or base model":""}.</p><div class="btnrow">${Z.base?`<button data-act="othersite" data-v="${Z.site}">Search every base model</button>`:""}<button data-act="othersite" data-v="${Z.site==="civitai"?"huggingface":"civitai"}">Look on ${Z.site==="civitai"?"Hugging Face":"Civitai"}</button></div>`:"")
    +(Z.left&&!Z.loading&&Z.on?`<p class="dust small" style="margin-top:22px">${Z.left} more result${Z.left===1?" is":"s are"} not shown, because ${Z.left===1?"it has":"they have"} no file that Slate Studio can use, only for example GGUF.</p>`:"")
    +(Z.next&&!Z.loading?`<div class="more"><button data-act="more">Show more</button></div>`:""));
}

// ---- details ----
const whyNot=u=>`${esc(u.text)}${u.url?` <a href="${esc(u.url)}" target="_blank" rel="noopener noreferrer">Read its licence</a>`:""}`;  // the reason that suits.py gives
const same=(a,b)=>a.toLowerCase()===b.replace(/[<>:"\\|?*,]/g,"_").split("/").pop().toLowerCase();
const labelOf=(x,n,c)=>x.name+(x.base&&x.base!==c.base&&!x.name.includes(x.base)?` (${baseName(x.base)})`:"")+(x.paid?x.paid==="always"?", paid":`, free from ${freeFrom(x.paid)}`:n===c.pick?", suggested":"");
// what a model costs and needs, and one file to take. For somebody who does not know the terms: the reason in words, the rest folded away
function offerHtml(c,v,files,state){
  if(card.error) return `<p class="err">${esc(card.error)}</p>`; if(!files) return `<p class="dust">Asking which files there are…</p>`;
  const lora=c.type==="LORA", base=(v||c).base, name=esc(baseName(base)), known=!I||!base||I.families.includes(base), missing=lora&&I&&base&&!bases().has(base), best=!card.many&&files[0]&&!files[0].part?files[0]:null, here=best&&state(best)==="Installed"&&I.items.findIndex(i=>(i.halves||[i]).some(x=>same(x.file,best.name))), paid=here===false||here===null?v?.paid:"", free=paid?c.versions.findIndex(x=>!x.paid):-1;
  const video=c.kind==="video"&&!lora, able=lora?known:video?c.versions?base===VIDEOS[0]&&!!best?.mate:card.works:known, left=((v||card).left||[]).map(x=>x==="CKPT"?".ckpt":x);
  const row=(f,n)=>{const s=state(f); return `<div class="file"><div><b>${esc(f.name)}</b><div class="tags"><span class="dust">${[gb(f.size),f.part?f.part==="LoRA"?"A style add-on, not the model":"Only a part of a model":lora?"":GRADE[f.grade],f.mate&&`Comes with its other half, together ${gb(f.size+f.mate.size)}`].filter(Boolean).join(". ")}</span>${!f.part&&FIT[f.fit]?`<span class="${FIT[f.fit][0]}" title="${FITNOTE[f.fit]||""}">${FIT[f.fit][1]}</span>`:""}</div></div><button data-act="get" data-n="${n}"${s?" disabled":""} aria-label="${s||"Download"} ${esc(f.name)}">${s||"Download"}</button></div>`;};
  const need=best&&able&&!lora&&!best.whole&&I?.parts[base]||0, says=best&&(state(best)||`${able?"Download":"Download anyway,"} ${gb(best.size+(best.mate?.size||0))}`), others=files.map((f,n)=>[f,n]).filter(([f])=>f!==best);
  const warn=!able?`<p class="note warn">${c.unused&&(!v||v.base===c.base)?whyNot(c.unused):`Slate Studio cannot use this one: it is made for ${name||"another kind of program"}. It is of use only with other programs, such as ComfyUI itself.`}</p>${throughFlow((!v||v.base===c.base)&&c.unused)}`
    :!base&&c.site==="huggingface"&&!video?`<p class="note small">Its page does not say which kind of model it is made for, so Slate Studio may not be able to use it.</p>`
    :missing?`<div class="note"><p>This add-on works only together with a ${name} model, and you have none yet.</p><div class="btnrow"><button type="button" data-act="findbase" data-v="${esc(base)}">Find a ${name} model</button></div></div>`:"";
  const sold=paid?`<div class="note"><b>${paid==="always"?`The maker sells ${free<0&&c.versions.length>1?`all ${c.versions.length} versions`:"this version"} on Civitai`:`This version is paid until ${freeFrom(paid)}, then it is free`}</b><p class="small">This has nothing to do with your account or your key. Slate Studio can download it only after you bought it on its page.</p><div class="btnrow">${free>=0?`<button type="button" class="primary" data-act="setversion" data-n="${free}">Show the free version</button>`:`<button type="button" class="primary" data-act="findlike">Find free ones like it</button>`}${best?`<button type="button" class="quiet" data-act="get" data-n="0"${state(best)?" disabled":""}>${state(best)||"I have bought it, download it"}</button>`:""}</div></div>`:"";
  return (c.versions?.length>1?field("Version",`<select data-z="version">${c.versions.map((x,n)=>opt(n,labelOf(x,n,c),card.v)).join("")}</select>${card.v===c.pick&&c.picked?`<p class="dust small">${esc(c.picked)}</p>`:""}`):"")+warn+sold
    +(best&&!paid?`<div class="bestfile"><div><b>${!able?esc(best.name):best.why?esc(best.why):lora?"A small file that changes the style of your picture models.":esc(GRADE[best.grade])}</b><p class="dust small">${able?esc(best.name)+(best.mate?", with its other half":""):GRADE[best.grade]||""}${need?`. It also needs ${gb(need)} of other files, which come with it`:""}</p></div>${here!==false&&tryBtn(here)||`<button type="button"${able&&!state(best)&&best.fit!=="large"?` class="primary"`:""} data-act="get" data-n="0"${state(best)?" disabled":""}>${state(best)?"":icon("download")}${says}</button>`}</div>`:"")
    +(best&&able&&!state(best)&&I&&best.size+(best.mate?.size||0)+need>I.hardware.free?`<p class="note warn">Your disk has only ${gb(I.hardware.free)} free. Make room first: on this page, “Free up space”.</p>`:"")
    +(card.many?`<p class="note small">This page holds several different models. Their names and the page itself say what each one is for.</p>${others.map(([f,n])=>row(f,n)).join("")}`
      :others.length?`<details class="others"${card.more?" open":""}><summary data-act="otherfiles">${others.length} other file${others.length===1?"":"s"}</summary>${others.map(([f,n])=>row(f,n)).join("")}</details>`:"")
    +(!files.length?`<p class="dust">There is no single file here that Slate Studio can use.${left.length?` It comes only as ${and(left)}.`:""}</p>`:left.length?`<p class="dust small">The ${and(left)} files of this model are not listed, because Slate Studio cannot use them.</p>`:"");
}
// from a model to work with it
const tryBtn=n=>{const i=I?.items[n]; return i?.use&&!i.needs.length&&!i.damaged?`<button type="button" class="primary" data-act="trymodel" data-n="${n}">Make a ${i.use[0]==="vidmodel"?"video":"picture"} with it</button>`:"";};
async function tryModel([what,name]){
  const kind=what==="vidmodel"?"video":"image"; LEFT[kind]={...LEFT[kind],...kind==="image"?{imgmodel:"auto",lora:""}:{},[what]:name};
  if($("#dialog").open) await closed(); try{M=await api("/models");}catch(e){return oops(e);} go("#/make/"+roomOf(kind).id);
}
function paintModel(){
  const {c,own,set}=card, d=$("#dialog"), had=d.open&&d.contains(document.activeElement)&&document.activeElement.dataset, got=!own&&!set&&isHere(c), v=c.versions?.[card.v], files=v?v.files:card.files, words=(v||c).words||[], base=(v||c).base, images=set?[]:(v?.images.length?v:c).images||[];  // the pictures of the sets are tables and diagrams
  const state=f=>{const l=loads.find(l=>same(l.file,f.name)&&(l.status==="waiting"||l.status==="running")); return l?"Downloading…":I?.items.some(i=>!i.damaged&&(i.halves||[i]).some(x=>same(x.file,f.name)))?"Installed":"";};
  const facts=[typeOf(set?{...c,kind:c.id==="picture"?"picture":c.id==="video"?"video":c.id==="music"?"music":""}:c)||c.job,baseName(base),c.by&&"by "+c.by,own||set?"":liked(c)].filter(Boolean).map(esc).join(", ");
  d.innerHTML=(images.length?`<div class="shots">${images.map(u=>clipOf(u)?`<video src="${esc(clipOf(u))}" poster="${esc(u)}" preload="none" controls muted loop playsinline></video>`:`<img src="${esc(u)}" alt="" loading="lazy" referrerpolicy="no-referrer">`).join("")}</div>`:"")
    +`<h2 tabindex="-1" autofocus style="overflow-wrap:anywhere">${esc(c.name||c.file)}</h2><p class="dust">${facts}</p>${got?tags({},"",true):""}${own||set?"":offerHtml(c,v,files,state)}${c.about?`<p class="about">${esc(c.about)}</p>`:own&&!c.site?`<p class="about dust">Neither Civitai nor the file itself says what this is.</p>`:""}`
    +(own?newerNote(c):"")
    +(words.length?`<label>Words that switch it on. Slate Studio adds the first one itself.</label><div class="words">${words.slice(0,8).map(w=>`<code>${esc(w)}</code>`).join("")}</div>`:"")
    +(c.site||c.ads===false?`<p class="note ${c.ads===false?"warn":""}">${c.ads?"The maker allows you to use and sell what you make with it.":c.ads===false?"The licence does not allow ads or other paid work.":"Read the licence before you use it for ads or other paid work."}${c.licence?` Licence: ${esc(c.licence)}.`:""}</p>`:"")
    +(own&&c.unused?`<p class="note warn">${whyNot(c.unused)}</p>`:"")
    +(c.damaged?`<p class="note warn">${DAMAGED}.</p>`:"")
    +(own||set?`${c.why||FITNOTE[c.fit]?`<p class="note small">${esc(c.why||FITNOTE[c.fit])}</p>`:""}${(set?c.files:(c.halves||[c]).map(x=>({...x,here:true}))).map(f=>`<div class="file"><b>${esc(f.path)}</b><span class="dust small">${gb(f.size)}${f.here?"":", missing"}</span></div>`).join("")}${c.pair?`<div style="margin-top:18px">${check(`data-act="fast" data-name="${esc(c.pair)}"`,c.fast,"The speed-up is built in","Such models say Lightning, Lightx2v, distilled or 4 steps on their page. When videos come out burnt or blurred, try it the other way.")}</div>`:""}`:"")
    +`<form method="dialog" class="end">${(own||set)&&rowOf(set?"set:"+c.id:c.path)?`<button type="button" class="quiet" data-act="delmodel" data-id="${esc(set?"set:"+c.id:c.path)}">${icon("trash")}Delete</button>`:""}${c.url?`<a class="btn" href="${esc(c.url)}" target="_blank" rel="noopener noreferrer">Open on ${c.site==="civitai"?"Civitai":"Hugging Face"}</a>`:""}${own?tryBtn(I.items.findIndex(i=>i.path===c.path)):""}${set&&lacks(c)?`<button type="button" class="primary" data-act="getset" data-id="${c.id}">${c.missing?"Download "+gb(c.missing):"Get its program"}</button>`:""}<button>Close</button></form>`;
  if(had) ([...d.querySelectorAll("button,select,summary")].find(x=>(had.act||had.z)&&!x.disabled&&x.dataset.act===had.act&&x.dataset.z===had.z&&x.dataset.n===had.n)||d.querySelector("h2")).focus({preventScroll:true});
}
async function openModel(from,n){
  const me=card={c:{mine:I?.items,set:I?.sets,found:Z.items,fit:finds?.items}[from][n],own:from==="mine",set:from==="set",v:0}; me.v=me.c.pick||0;
  const d=$("#dialog"); d.className="model"; d.onclose=()=>{card=null; d.innerHTML="";}; paintModel(); d.showModal(); d.scrollTop=0;
  if(from==="mine"||from==="set"||me.c.site!=="huggingface") return;
  try{Object.assign(me,await api("/models/files?"+new URLSearchParams({repo:me.c.id,kind:me.c.type==="LORA"?"lora":me.c.kind||"picture"})));}catch(e){me.error=e.message;}
  if(card===me) paintModel();
}

// ---- downloads ----
const got=r=>{loads=r.items; paintLoads(); watchLoads();};
const queue=(b,...all)=>{b.disabled=true; return all.reduce((p,body)=>p.then(()=>api("/models/download",body)),Promise.resolve()).then(r=>{got(r); if(card) paintModel(); if(page==="models"&&Z.tab==="mine") paintMine(); toast("The download has started. You can go on working.");},e=>{b.disabled=false; watchLoads(); oops(e);});};
// files that a site keeps for people with an account: said once, with the way to get them
function paintLocked(){
  const box=$("#locked"), all=loads.filter(d=>d.needs); if(!box) return;
  const kept=[...box.querySelectorAll("input")].map(i=>[i.name,i.value]), size=all.reduce((a,d)=>a+d.size,0), tight=I&&size+5e9>I.hardware.free;
  put(box,all.length?`<form id="unlock"><h2>${all.length===1?"1 download needs":`${all.length} downloads need`} a free account</h2>${Object.keys(SITE).filter(s=>all.some(d=>d.needs===s)).map(s=>{const [name,where,first,then,terms]=SITE[s];
    return `<ol><li><a href="${where}" target="_blank" rel="noopener noreferrer">Open your ${name} account</a>: ${first}.</li><li>${then}${terms}</li><li>Paste it here. It stays on this computer and is sent only to ${name}.</li></ol>${field(name+" key",`<input type="password" name="${s}" data-k="unlock-${s}" autocomplete="off">`)}`;}).join("")}
    <ul>${all.map(d=>`<li><span>${d.page?`<a href="${esc(d.page)}" target="_blank" rel="noopener noreferrer">${esc(d.name)}</a>`:esc(d.name)} <span class="dust small">${esc(d.file)}</span></span><span class="dust small">${gb(d.size)}</span><button type="button" class="quiet" data-act="unload" data-id="${d.id}" aria-label="Remove ${esc(d.name)} from the list" title="Remove from the list">${icon("x")}</button></li>`).join("")}</ul>
    ${tight?`<p class="err small">All of them together do not fit on the disk (${gb(I.hardware.free)} free). Remove what you do not need.</p>`:""}
    <div class="btnrow"><button class="primary">${icon("download")}Save the key and download ${gb(size)}</button>${all.length>1?`<button type="button" class="quiet" data-act="unloadall">Remove all from the list</button>`:""}</div></form>`:"");
  for(const [n,v] of kept){const i=box.querySelector(`[name="${n}"]`); if(i&&!i.value) i.value=v;}  // the list changed while a key was being pasted
}
function paintLoads(){
  paintLocked();
  const row=d=>{const run=d.status==="running", say={waiting:"Waiting for the one before it",running:d.step||`${gb(d.done)}${d.size?` of ${gb(d.size)}`:""}${d.left?`, ${about(d.left)} left`:""}`,done:"Installed",stopped:"Stopped. What has arrived is kept.",error:d.error}[d.status];
    return `<div class="load"><div><b>${esc(d.name)}</b> <span class="dust small">${esc(d.file)}</span><div class="small ${d.status==="error"?"err":"dust"}">${esc(say)}</div></div><div>${d.status==="stopped"||d.status==="error"?`${d.shut&&d.page?`<button class="primary" data-act="seeversions" data-v="${esc(d.page)}">See its versions</button> `:""}<button data-act="again" data-id="${d.id}">Try again</button> `:""}${run&&d.step?"":`<button data-act="unload" data-id="${d.id}">${run||d.status==="waiting"?"Stop":"Remove from list"}</button>`}</div>${run?`<progress max="${d.size||1}"${d.step?"":` value="${d.done}"`} aria-label="${esc(d.name)}"></progress>`:""}</div>`;};
  const all=loads.filter(d=>!d.needs), past=all.filter(d=>d.status==="done");
  put($("#loads"),all.filter(d=>d.status!=="done").map(row).join("")+(past.length?`<details class="past"><summary>${past.length===1?"1 download is":past.length+" downloads are"} finished</summary>${past.map(row).join("")}${past.length>1?`<button type="button" class="quiet" data-act="unloadall" data-k="done">Clear this list</button>`:""}</details>`:""));
}
let pace={};                         // id -> [time, bytes] when this page first saw it running
function watchLoads(){
  clearTimeout(loadTimer);
  loadTimer=setTimeout(async()=>{
    let r; try{const l=await api("/models/downloads"); r=l.items; if(l.restarting&&!again) health();}catch{return watchLoads();}
    const ready=r.filter(d=>d.status==="done"&&loads.some(o=>o.id===d.id&&o.status!=="done")), broke=r.find(d=>d.status==="error"&&loads.some(o=>o.id===d.id&&o.status!=="error"));
    for(const d of r) if(d.status==="running"){const [t,b]=pace[d.id]??=[Date.now(),d.done], s=(Date.now()-t)/1000; if(s>5&&d.done>b) d.left=(d.size-d.done)*s/(d.done-b);} else delete pace[d.id];
    loads=r; paintLoads(); if(page==="setup") paintSetup();
    if(broke&&(card||!$("#loads"))) toast(broke.needs?`${broke.name} needs a free ${SITE[broke.needs][0]} account.`:`${broke.name}: ${broke.error}`,"showloads",broke.needs?"Show me how":"Show");
    if(broke&&card) paintModel();  // its button said "Downloading…"
    if(ready.length){toast(`${ready[0].name} is installed.`,...page==="models"?[]:["showloads","Show"]); if(page==="models"){loadMine(); loadFound();} if(page==="setup") loadSetup(true); if(card) paintModel(); api("/models").then(m=>M=m,()=>{});}
    if(active()) watchLoads();
  },loads.length?1000:0);
}

// a search that a button starts
async function searchModels(what){
  if($("#dialog").open) await closed(); Object.assign(Z,what); acts.tab({dataset:{v:"find"}}); await find(); $("#find")?.scrollIntoView({block:"start"});
}
let typed=0;
document.addEventListener("input",e=>{
  const z=e.target.dataset.z, list=page==="models"&&e.target.dataset.list;
  if(list){relist(list,e.target.value); return list==="found"?find():list==="fits"?paintFound():paintMine();}
  if(!z) return;
  if(z==="own"){const at=e.target.selectionStart; ownSeek=e.target.value; paintMine(); $("#mbody [data-z=own]").setSelectionRange(at,at); return;}
  if(z==="version"){card.v=+e.target.value; card.more=false; paintModel(); return $("#dialog [data-z=version]").focus();}
  Z[z]=e.target.value; clearTimeout(typed);
  if(z==="kind"){Z.base=Z.kind==="video"?VIDEOS[0]:""; paintFind(); $("#find [data-z=kind]").focus();}
  typed=setTimeout(()=>{if(page==="models"&&Z.tab==="find") find();},z==="q"?700:0);
});
Object.assign(acts,together(acts,{
  tab:b=>{Z.tab=b.dataset.v; paintTab();}, model:b=>openModel(b.dataset.from,+b.dataset.n), more:()=>find(true),
  onlyworks:()=>{relist("works",!LISTED.works); paintFound(); $("#found [data-k=onlyworks]")?.focus();},
  hidemine:()=>{relist("hide",!LISTED.hide); paintFound();}, widen:b=>{wider.add(b.dataset.v); paintFound();},
  get:b=>{const {c,v,files}=card, n=+b.dataset.n; queue(b,c.versions?{site:"civitai",id:c.versions[v].id,file:c.versions[v].files[n].name}:{site:"huggingface",id:c.id,file:files[n].name});},
  fast:async b=>{try{I=await api("/models/fast",{name:b.dataset.name,on:b.checked}); if(card?.own) card.c=I.items.find(i=>i.pair===b.dataset.name)||card.c;}catch(e){b.checked=!b.checked; oops(e);}},
  getparts:b=>{queue(b,{site:"parts",id:b.dataset.path,file:""});},
  renewmodel:b=>{queue(b,{site:"again",id:b.dataset.path,file:""});},
  getset:b=>{queue(b,{site:"set",id:b.dataset.id,file:""});},
  getrig:b=>{queue(b,...I.sets.filter(s=>s.advised&&lacks(s)&&!coming(s)).map(s=>({site:"set",id:s.id,file:""})));},
  unfind:()=>{asked++; Object.assign(Z,{on:false,loading:false,items:null,error:"",q:"",kind:"picture",base:""}); paintFind(); paintFound(); $("#find [data-z=q]").focus();},
  findown:()=>{const q=ownSeek; ownSeek=""; searchModels({q,base:"",kind:"picture",site:"civitai"});},
  trymodel:b=>tryModel(I.items[+b.dataset.n].use),
  setversion:b=>{card.v=+b.dataset.n; paintModel(); $("#dialog [data-z=version]")?.focus();}, otherfiles:b=>{card.more=!b.parentNode.open;},
  othersite:b=>searchModels({site:b.dataset.v,base:""}),
  throughflow:async()=>{if($("#dialog").open) await closed(); go("#/make/flow");},
  findbase:b=>searchModels({q:"",base:b.dataset.v,kind:"picture",site:"civitai"}), findlike:()=>{const {c,v}=card; searchModels({q:"",base:c.versions[v].base,kind:c.type==="LORA"?"lora":c.kind||"picture",site:"civitai"});},
  seeversions:async b=>{await searchModels({q:b.dataset.v.split("?")[0],base:"",kind:"picture",site:"civitai"}); if(Z.items?.length===1&&!$("#dialog").open) openModel("found",0);},
  showloads:()=>{$("#dialog").close(); if(!$("#loads")) location.hash="#/models"; else ($("#locked form")||$("#loads")).scrollIntoView({block:"center"});},
  unloadall:async b=>{b.disabled=true; try{let r; for(const d of loads.filter(b.dataset.k?d=>d.status==="done":d=>d.needs)) r=await api("/models/stop/"+d.id,{}); if(r) got(r);}catch(e){oops(e);}},
  unload:b=>api("/models/stop/"+b.dataset.id,{}).then(got,oops), again:b=>api("/models/again/"+b.dataset.id,{}).then(got,oops),
  rescan:async b=>{b.disabled=true; await loadMine(); try{M=await api("/models");}catch(e){oops(e);} b.disabled=false;},
}));
