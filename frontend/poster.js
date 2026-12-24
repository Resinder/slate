"use strict";
// The poster room's result: one design, shown in every size, open for changes. The server lays it out (backend/poster.py); every change goes to /poster/<id> and comes back drawn.
// The room and its form are in quick.js.
let bill=null, billSize="portrait", billWant="", billPast=[], billStep=0;   // the open poster, the size on show, earlier states of it, when the last change began
let billTimer=0, billBusy=false, billAgain=false;                           // a change waits to be saved; a draft is being drawn; it has changed meanwhile
const BILLWORDS=[["head","Headline",160],["text","Text",400],["call","Button",40],["small","Small print",160]], DESIGN=["head","text","call","small","style","font","upper","side","at","zoom","logo","ground","ink","accent"];
const billFile=(size,w)=>`/poster/${bill.id}/${size}.jpg?w=${w}&v=${bill.v}`, design=(b=bill)=>Object.fromEntries(DESIGN.map(k=>[k,structuredClone(b[k])])), billHas=k=>bill.has.includes(k);
async function showPoster(x){
  billWant=x?.id||""; if(billTimer&&bill?.id!==x?.id) savePoster(bill); if(!x){if(bill){bill=null; put($("#edit"),"");} return;}
  if(bill?.id===x.id&&$("#edit").firstChild&&(billTimer||bill.v>=x.at)) return;  // newer in the library: another picture has arrived
  let b; try{b=await api("/poster/"+x.id);}catch(e){if(billWant===x.id){bill=null; put($("#edit"),""); oops(e);} return;}
  if(page==="quick"&&billWant===x.id){if(bill?.id!==x.id) billPast=[]; bill=b; paintPoster();}
}
function paintPoster(){
  const x=library.find(x=>x.id===bill.id), name=saveAs(x).replace(/\.\w+$/,"");
  put($("#edit"),`<figure class="made"><div class="bill" tabindex="0" role="group" aria-label="The poster. The arrow keys move the picture."><img alt="${esc(x.title)}" draggable="false"></div><figcaption>
      <div class="sizes" role="group" aria-label="Size">${O.poster_sizes.map(s=>`<button type="button" data-act="billsize" data-v="${s.id}" data-k="bs${s.id}"><img alt="" style="aspect-ratio:${s.w}/${s.h}"><b>${s.name}</b><small>${s.w} × ${s.h}</small></button>`).join("")}</div>
      <div class="btnrow"><a class="btn primary" href="/poster/${bill.id}.zip" download title="Every size as PNG, and the print size also as PDF">${icon("download")}Download all sizes</a><a class="btn" id="billone" data-name="${esc(name)}">This size</a><a class="btn" href="/poster/${bill.id}/print.pdf" download="${esc(name)}.pdf">PDF to print</a><button type="button" class="quiet" data-act="billundo">${icon("undo")}Undo</button>${moreActs(x)}</div></figcaption></figure>
    <div class="setting"><div>${BILLWORDS.map(([k,n,most])=>field(n,k==="head"||k==="text"?`<textarea data-b="${k}" rows="${k==="head"?2:3}" maxlength="${most}">${esc(bill[k])}</textarea>`:`<input type="text" data-b="${k}" maxlength="${most}" value="${esc(bill[k])}">`)).join("")}
        <details><summary>${billHas("picture")?"Another picture":"Add a picture"}</summary>${field("What should it show?",`<textarea class="billwords" rows="2" placeholder="A cup of coffee on a wet stone table"></textarea>`)}<button type="button" data-act="billdraw">${icon("spark")}Draw it</button>
          <div class="field own"><span class="lab">Or your own</span>${drop("billpic","A picture: drop it here or click",ACCEPT.image,` data-b="picture"`)}</div>${can("references")?check(`id="billnew"`,false,"Put what it shows into a new picture"):""}</details>
        <details${billHas("logo")?" open":""}><summary>Logo</summary>${billHas("logo")?check(`data-b="logo"`,bill.logo,"Show the logo"):""}${drop("billlogo",billHas("logo")?"Another logo: drop it here or click":"Your logo: drop it here or click",ACCEPT.image,` data-b="sign"`)}<button type="button" class="quiet" data-act="ourlogo" data-to="bill">${icon("logo")}Take one you made here</button></details></div>
      <div><div id="billlook"></div></div></div>`);
  tellPoster(); posterRows();
}
function posterRows(){ // what depends on the other choices
  const styles=Object.entries(O.poster_styles).filter(([k])=>k==="words"||billHas(k==="cut"?"cut":"picture")), same=p=>["ground","ink","accent"].every(k=>p[k]===bill[k]);
  put($("#billlook"),`<span class="lab">Brand</span>${brandChips("billbrand","")}<span class="lab">Layout</span>${chips("billstyle","Layout",styles,bill.style)}${billHas("picture")&&!billHas("cut")&&!can("cutout")?needs("The layout “Cut out”","the Cut-out model"):""}
    <span class="lab">Where the words stand</span>${chips("billside","Where the words stand",Object.entries(O.poster_sides),bill.side)}
    ${bill.style==="words"?"":`${slide(`data-b="zoom"`,"Size of the picture",bill.zoom,.4,3,.05,"×")}${bill.at||bill.zoom!==1?`<button type="button" class="quiet" data-act="billreset">${icon("redo")}Place the picture by itself</button>`:""}`}
    <span class="lab">Colours</span><div class="chips hues" role="group" aria-label="Colours that go with the picture">${bill.palettes.map((p,i)=>`<button type="button" data-act="billset" data-n="${i}" data-k="bp${i}" aria-pressed="${same(p)}" aria-label="Set ${i+1}" style="background:${p.ground};color:${p.ink}"><b>Aa</b><i style="background:${p.accent}"></i></button>`).join("")}</div>
    <div class="spots">${[["ground","Ground"],["ink","Words"],["accent","Button"]].map(([k,n])=>`<label><input type="color" data-b="${k}" data-k="bc${k}" value="${bill[k]}">${n}</label>`).join("")}</div>
    <span class="lab">Lettering</span><div class="fonts" role="group" aria-label="Lettering">${O.lettering.map(f=>`<button type="button" data-act="billfont" data-v="${f}" data-k="bf${f}" title="${f}" aria-pressed="${bill.font===f}"><img src="${lettersIn(f,bill.head.split("\n")[0].trim().slice(0,18)||f)}" alt="${f}" onerror="this.parentNode.hidden=true"></button>`).join("")}</div>${check(`data-b="upper"`,bill.upper,"Capitals only")}`);
}
function tellPoster(){ // everything that shows the design as it is saved
  const e=$("#edit"), p=e?.querySelector(".bill"); if(!p) return; const s=O.poster_sizes.find(s=>s.id===billSize), one=$("#billone");
  p.style.setProperty("--shape",s.w/s.h); p.firstChild.src=billFile(billSize,Math.min(s.w,s.w>s.h?1200:800)); p.classList.toggle("still",bill.style==="words"||!billHas("picture"));
  e.querySelectorAll("[data-act=billsize]").forEach(b=>{b.firstChild.src=billFile(b.dataset.v,240); b.setAttribute("aria-pressed",b.dataset.v===billSize);});
  one.href=`/poster/${bill.id}/${billSize}.png?v=${bill.v}`; one.download=`${one.dataset.name} ${s.name}.png`; e.querySelector("[data-act=billundo]").disabled=!billPast.length;
}
function posterSet(change){
  if(performance.now()-billStep>700) billPast.push(design()); billStep=performance.now();  // one drag is one step back
  if(change.style&&(change.style==="cut")!==(bill.style==="cut")) Object.assign(change,{at:null,zoom:1});  // cut out, the place of the subject is meant, else that of the whole picture
  Object.assign(bill,change); draftPoster(); const b=bill; clearTimeout(billTimer); billTimer=setTimeout(()=>savePoster(b),350);
}
async function draftPoster(){ // shown at once, small and not saved
  if(billBusy){billAgain=true; return;} billBusy=true; const p=$("#edit .bill").firstChild;
  do{billAgain=false; p.src=billFile(billSize,480)+"&draft="+encodeURIComponent(JSON.stringify(design())); await p.decode().catch(()=>{});}while(billAgain&&bill&&p.isConnected);
  billBusy=false;
}
async function savePoster(b){
  clearTimeout(billTimer); billTimer=0;
  try{const got=await api("/poster/"+b.id,design(b)); b.v=got.v; if(bill===b&&!billTimer){tellPoster(); paintLibrary();}}catch(e){oops(e);}
}
function posterTyped(k,v,el){
  if(el.type==="file") return; posterSet({[k]:v});
  if(k==="head"||k==="upper"||el.type==="color"||k==="zoom"){clearTimeout(posterTyped.t); posterTyped.t=setTimeout(()=>bill&&$("#billlook")&&document.activeElement?.type!=="color"&&posterRows(),400);}
}
async function posterTook(what,file){ // a picture or a logo of the user's
  const id=bill.id, fd=new FormData(); fd.set("file",file); if(what==="picture") fd.set("keep",!$("#billnew")?.checked);
  try{const got=await api(`/poster/${id}/${what==="picture"?"picture":"logo"}`,fd); if(what==="picture") return posterJob(got.job_id); if(bill?.id===id){bill=got; paintPoster(); paintLibrary();}}catch(e){oops(e); if(bill?.id===id) paintPoster();}
}
function posterJob(id){going=going.filter(g=>g.id!==id); going.push({id,kind:"poster",title:bill.head.split("\n")[0]||"Poster"}); watch(); if(innerWidth<=900) $("#orders").scrollIntoView({block:"center"});}

// ---- the picture is moved on the poster itself ----
function movePicture(dx,dy,from){ // by parts of what is on show
  const cut=bill.style==="cut", s=O.poster_sizes.find(s=>s.id===billSize), most=Math.max(s.w,s.h)*bill.zoom, [x,y]=from||bill.at||(cut?[.5,.5]:bill.focus), to=v=>Math.max(0,Math.min(1,v));
  posterSet({at:cut?[to(x+dx),to(y+dy)]:[to(x-dx*s.w/most),to(y-dy*s.h/most)]});
}
const movable=e=>{const p=e.target.closest?.(".bill:not(.still)"); return bill&&p;};
document.addEventListener("pointerdown",e=>{
  const p=movable(e); if(!p||e.button) return; const box=p.firstChild.getBoundingClientRect(), from=bill.at||(bill.style==="cut"?[.5,.5]:bill.focus), start=[e.clientX,e.clientY], was=bill; let moved=false;
  p.setPointerCapture(e.pointerId); p.onpointermove=m=>{if(bill!==was||!moved&&Math.hypot(m.clientX-start[0],m.clientY-start[1])<4) return; moved=true; p.classList.add("held"); movePicture((m.clientX-start[0])/box.width,(m.clientY-start[1])/box.height,from);};
  p.onpointerup=p.onpointercancel=()=>{p.onpointermove=null; p.classList.remove("held"); if(moved&&bill===was) posterRows();};
});
document.addEventListener("keydown",e=>{const by={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key]; if(!by||!movable(e)) return; e.preventDefault(); movePicture(by[0]*.02,by[1]*.02);});
const posterActs={
  billsize:b=>{billSize=b.dataset.v; tellPoster();}, billstyle:b=>{posterSet({style:b.dataset.v}); posterRows();}, billside:b=>{posterSet({side:b.dataset.v}); posterRows();}, billfont:b=>{posterSet({font:b.dataset.v}); posterRows();},
  billset:b=>{const {ground,ink,accent}=bill.palettes[b.dataset.n]; posterSet({ground,ink,accent}); posterRows();}, billreset:()=>{posterSet({at:null,zoom:1}); posterRows();},
  billundo:()=>{Object.assign(bill,billPast.pop()); billStep=0; paintPoster(); $("#edit [data-act=billundo]").focus(); savePoster(bill);},
  billdraw:async b=>{const el=$("#edit .billwords"), words=el.value.trim(); if(!words){toast("Say what the picture should show."); return el.focus();}
    const fd=new FormData(); fd.set("picture",words); b.disabled=true; try{posterJob((await api(`/poster/${bill.id}/picture`,fd)).job_id);}catch(e){oops(e);} b.disabled=false;},
};
