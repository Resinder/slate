"use strict";
// The storyboard: every scene as a card. It stays open while a scene is chosen, and cards are moved by mouse, finger or keyboard. It changes F.scenes like the timeline does.
let board=false;                     // the storyboard is on show, not the film with its timeline
let boardAs="cards";                 // or "small": only the pictures
let boardTop=0;                      // how far it was scrolled when it was left
let cardAt=null;                     // the card that the Tab key goes to
let hand=null, dropped2=false;       // the cards that the pointer holds; dropped2: this click ended a drag
try{if(localStorage.getItem("slate.board")==="small") boardAs="small";}catch{}
const onBoard=()=>board&&!watching;
const BOARD=`<div class="board" role="group" aria-label="Scenes"></div>`;
const cards=()=>[...document.querySelectorAll(".board>.card")], cardOf=id=>$(`.board>[data-id="${id}"]`);
const showCard=id=>cardOf(id)?.scrollIntoView({block:"nearest"});

// ---------------- painting ----------------
const moves=s=>s.motion==="static"?"Still camera":s.motion==="crash zoom"?"Jumps closer":WHY.motion[s.motion]?.split(/[:;,]/)[0]||nameOf("motion",s.motion);  // what the camera does, in words
function cardHtml(s){ // without what a move or a click changes: the number and the frame around it
  const p=thumb(s), t=current(s), words=says(s), here=F.cast.filter(c=>s.cast.includes(c.id)), who=here.filter(c=>c.kind!=="place"), where=here.filter(c=>c.kind==="place").map(nameless).join(", ");
  const notes=todo(s).length, pics=s.takes.length+(next(s)?1:0), badge=(pic,n,what)=>`<span class="tally" title="${n} ${what}">${icon(pic)}<span aria-hidden="true">${n}</span><span class="sr">${n} ${what}</span></span>`;
  return `<span class="frame">${p?`<img src="${url(p)}" alt="" loading="lazy" decoding="async" draggable="false">`:icon("picture")}<span class="no"></span><span class="meta"><span>${clock(s.state!=="new"&&t?lasts(t):s.seconds)}</span>${flag(s,false)||`<span class="dust">${s.state==="new"?p?"":"No picture":"Rendered"}</span>`}</span></span>
    <span class="words"><span class="sees">${esc(s.visual)||`Empty scene. ${noMouse?"Tap":"Click"} to describe it.`}</span><span class="says">${words?quote(s):""}</span>
    <span class="moves">${icon("motion")}<span class="sr">Camera: </span>${esc(moves(s))}</span>
    <span class="foot">${who.length?`<span class="folk">${who.map(c=>`<span class="one" title="${esc(nameless(c))}">${c.image?`<img src="${url(c.image)}" alt="" loading="lazy" draggable="false">`:`<i aria-hidden="true">${esc(nameless(c).slice(0,1))}</i>`}<span class="sr">${esc(nameless(c))}</span></span>`).join("")}</span>`:""}<span class="where">${esc(where)}</span>${notes?badge("notes",notes,notes>1?"notes":"note"):""}${pics>1?badge("picture",pics,"pictures"):""}</span></span>`;
}
function paintBoard(){ // only the cards that changed are written again, and a card that moved is moved: its picture stays loaded
  const box=$(".board"); if(!box||hand?.on) return; box.classList.toggle("small",boardAs==="small");
  const run=busy(), chosen=new Set(held()), old=new Map(cards().map(c=>[c.dataset.id,c])), a=document.activeElement, kept=box.contains(a)&&a;
  if(!F.scenes.some(s=>s.id===cardAt)) cardAt=sel||F.scenes[0]?.id;
  for(const [id,c] of old) if(!F.scenes.some(s=>s.id===id)) c.remove();
  let before=null;
  F.scenes.forEach((s,i)=>{
    let c=old.get(s.id); if(!c){c=document.createElement("button"); c.type="button"; c.className="card"; Object.assign(c.dataset,{act:"clip",id:s.id,k:"b"+s.id});}
    const html=cardHtml(s); if(c._html!==html) c.innerHTML=c._html=html;
    const no=c.querySelector(".no"); if(no.textContent!==String(i+1)) no.innerHTML=`<span class="sr">Scene </span>${i+1}`;
    c.classList.toggle("busy",run&&F.job?.scene===s.id); c.classList.toggle("held",chosen.has(s.id)); c.setAttribute("aria-pressed",chosen.has(s.id)); c.tabIndex=s.id===cardAt?0:-1;
    const at=before?before.nextElementSibling:box.firstElementChild; if(at!==c) box.insertBefore(c,at); before=c;
  });
  let add=box.querySelector(".add"); if(run) add?.remove(); else if(!add){add=document.createElement("button"); add.className="add"; Object.assign(add.dataset,{act:"add",k:"badd"}); add.innerHTML=icon("plus")+"Scene"; box.append(add);}
  if(kept&&kept.isConnected&&document.activeElement!==kept) kept.focus({preventScroll:true});  // a card that is moved loses it
}
function boardBar(){ // over the board, and over the film: which of the two, and what belongs to the board
  const on=onBoard(), run=busy(), n=held().length, tab=(v,k,name)=>`<button data-act="board" data-v="${v}" data-k="${k}" aria-pressed="${on===!!v}">${name}</button>`, as=(v,name)=>`<button data-act="boardas" data-v="${v}" data-k="as${v}" aria-pressed="${boardAs===v}">${name}</button>`;
  const step=(act,name,key,off)=>`<button class="icon" data-act="${act}" data-k="b${act}" title="${name} (${keysHere(key)})" aria-label="${name}"${off?" disabled":""}>${icon(act)}</button>`;
  return `<div class="seg" role="group" aria-label="View">${tab("1","board","Storyboard")}${tab("","film","Timeline")}</div>`+(on?`<div class="seg" role="group" aria-label="Show as">${as("small","Pictures")}${as("cards","Cards")}</div>${step("undo","Undo","Ctrl+Z",run||!past.length)}${step("redo","Redo","Ctrl+Y",run||!future.length)}${n>1?`<span class="small many">${n} selected</span>`:""}<span class="grow"></span><button data-act="printboard" data-k="print" title="On paper or as a PDF, for whoever has to approve it">${icon("download")}<span>Print or PDF</span></button>`:"");
}
function goBoard(on){ // what is chosen stays chosen, and the board is where it was
  still(); board=on; watching=false; if(on) tone=null; paint(); paintFields(); if(on) $(".board")&&sel&&showCard(sel); else{follow(true); $(`#strip [data-k="${sel}"]`)?.scrollIntoView({block:"nearest",inline:"nearest"});}
}

// ---------------- moving ----------------
function moveTo(){ // to a place that is far away
  const ids=held(), d=$("#dialog"), {fid}=F; if(!ids.length||busy()||ids.length===F.scenes.length) return; d.className=""; d._html=null;
  d.innerHTML=`<h2>Move ${ids.length>1?`${ids.length} scenes`:clipName(F.scenes.findIndex(s=>s.id===ids[0])).toLowerCase()}</h2><form method="dialog"><label for="moveto">To the place before</label><select id="moveto">${F.scenes.map((s,i)=>ids.includes(s.id)?"":`<option value="${s.id}">${i+1}. ${esc((s.visual||"Empty scene").slice(0,60))}</option>`).join("")}<option value="">The end of the film</option></select>
    <div class="end"><button value="">Cancel</button><button class="primary" value="yes">Move</button></div></form>`;
  d.returnValue=""; d.onclose=()=>{const to=d.querySelector("select").value, n=F?.scenes.findIndex(s=>s.id===to); if(d.returnValue!=="yes"||page!=="film"||F.fid!==fid||busy()) return; place(ids,to&&n>=0?n:F.scenes.length);};
  d.showModal();
}
const roller=()=>{const b=$(".board"); return b.scrollHeight>b.clientHeight+1?b:app;};  // what scrolls: the board, on a small screen the page
document.addEventListener("pointerdown",e=>{
  const c=e.target.closest?.(".board>.card"); dropped2=false; if(!c||e.button||page!=="film"||busy()||hand) return;
  hand={id:c.dataset.id,card:c,x:e.clientX,y:e.clientY,on:false}; if(finger(e)) hand.wait=setTimeout(()=>{if(hand) takeUp();},350);
});
function takeUp(){
  const h=hand; h.on=true; h.ids=also.has(h.id)||h.id===sel?held():[h.id]; h.ghost=h.card.querySelector(".frame").cloneNode(true); h.ghost.className="frame ghost ofboard"; if(h.ids.length>1) h.ghost.dataset.many=h.ids.length;
  h.mark=document.createElement("i"); h.mark.className="between"; $("#view").append(h.ghost,h.mark); for(const c of cards()) c.classList.toggle("lifted",h.ids.includes(c.dataset.id)); carryCard(h.x,h.y);
  const roll=()=>{if(hand!==h) return; const r=roller(), q=r.getBoundingClientRect(), v=h.y<q.top+50?-1:h.y>Math.min(q.bottom,innerHeight)-50?1:0; if(v){r.scrollTop+=v*11; carryCard(h.x,h.y);} requestAnimationFrame(roll);}; roll();
}
function carryCard(x,y){ // between the two cards nearest to the pointer
  const h=hand; h.x=x; h.y=y; h.ghost.style.transform=`translate(${x-30}px,${y-24}px)`; let best=null, near=Infinity;
  cards().forEach((c,i)=>{const r=c.getBoundingClientRect(), far=Math.hypot(Math.max(r.left-x,0,x-r.right),3*Math.max(r.top-y,0,y-r.bottom)); if(far<near){near=far; best={r,n:i+(x>r.left+r.width/2),after:x>r.left+r.width/2};}});
  h.to=best.n; h.mark.style.cssText=`left:${best.after?best.r.right+3:best.r.left-7}px;top:${best.r.top}px;height:${best.r.height}px`;
}
function putDown(cancel){
  const h=hand; hand=null; clearTimeout(h?.wait); if(!h?.on) return; dropped2=true; setTimeout(()=>{dropped2=false;}); h.ghost.remove(); h.mark.remove(); cards().forEach(c=>c.classList.remove("lifted"));
  if(!cancel) place(h.ids,h.to); paintBoard();
}
document.addEventListener("pointermove",e=>{
  const h=hand; if(!h) return; if(h.on) return carryCard(e.clientX,e.clientY);
  if(Math.hypot(e.clientX-h.x,e.clientY-h.y)>(finger(e)?9:5)){if(finger(e)) putDown(true); else{takeUp(); carryCard(e.clientX,e.clientY);}}  // a finger that moves at once scrolls
});
document.addEventListener("pointerup",e=>{if(hand?.on) carryCard(e.clientX,e.clientY); if(hand) putDown();});  // a quick hand lets go before the last move is told
 document.addEventListener("pointercancel",()=>hand&&putDown(true));
document.addEventListener("touchmove",e=>{if(hand?.on) e.preventDefault();},{passive:false});
document.addEventListener("contextmenu",e=>{if(hand&&e.target.closest?.(".board")) e.preventDefault();});  // a long touch takes the card up
document.addEventListener("click",e=>{if(dropped2&&e.target.closest?.("#view")){e.stopPropagation(); e.preventDefault();} dropped2=false;},true);
document.addEventListener("click",e=>{if(e.target.matches?.(".board")&&sel) pick(null);});  // beside the cards
document.addEventListener("focusin",e=>{if(e.target.matches?.(".board>.card")&&e.target.dataset.id!==cardAt){cardAt=e.target.dataset.id; cards().forEach(c=>{c.tabIndex=c.dataset.id===cardAt?0:-1;});}});

// ---------------- keys ----------------
function boardKey(e){ // true: this key was for the board, or would cut something that is not on show
  const k=e.key, c=e.target.closest?.(".board>.card"), done=()=>{e.preventDefault(); return true;};
  if(hand?.on){if(k==="Escape") putDown(true); return done();}
  if(!onBoard()) return false; if(k==="Escape"&&sel&&!onSheet()&&!e.defaultPrevented&&!guide.open&&!$(":is(#menu,#deeds):popover-open")&&!e.target.matches?.("input,textarea,select")){pick(null); return done();}
  if(e.ctrlKey||e.metaKey||e.target.matches?.("input,textarea,select,video,audio")) return false;
  if(e.altKey){if(!/^Arrow(Left|Right)$/.test(k)||!sel&&!c) return false; if(c&&!held().includes(c.dataset.id)) pick(c.dataset.id); shift(k==="ArrowLeft"?-1:1); return done();}
  if(c&&/^(Arrow|Home$|End$)/.test(k)){
    const all=cards(), i=all.indexOf(c), r=c.getBoundingClientRect(); let to=all[{ArrowRight:i+1,ArrowLeft:i-1,Home:0,End:all.length-1}[k]];
    if(k==="ArrowDown"||k==="ArrowUp"){const down=k==="ArrowDown", next=(down?all.slice(i+1):all.slice(0,i).reverse()).map(x=>[x,x.getBoundingClientRect()]).filter(([,q])=>down?q.top>r.top+4:q.top<r.top-4), row=next.filter(([,q])=>Math.abs(q.top-next[0][1].top)<4); to=row.sort((a,b)=>Math.abs(a[1].left-r.left)-Math.abs(b[1].left-r.left))[0]?.[0];}
    if(to){to.focus({preventScroll:true}); to.scrollIntoView({block:"nearest"}); if(e.shiftKey&&!busy()){if(!sel) sel=c.dataset.id; also.add(sel); also.add(c.dataset.id); also.add(to.dataset.id); paint(); paintFields();}} return done();
  }
  return !e.target.closest?.("button,a,summary")&&/^(ArrowUp|ArrowDown|Home|End)$/.test(k)||/^[sqwh+=-]$/i.test(k);
}
const boardActs={board:b=>goBoard(!!b.dataset.v), moveto:moveTo, boardas:b=>{boardAs=b.dataset.v; try{localStorage.setItem("slate.board",boardAs);}catch{} paintView(); if(sel) showCard(sel);}};
