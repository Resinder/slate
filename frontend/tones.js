"use strict";
// The user's own sounds under the film: pieces that lie at any second, moved, trimmed, split and mixed. film.py: lay_sounds.
let tone=null;                                              // the selected sound; a selected clip goes before it
const heldTone=()=>!sel&&F.sounds.find(x=>x.id===tone)||null;
const cap3=x=>Math.round(x*1000)/1000, SHORTEST=.1;
const tonesEnd=()=>Math.max(0,...F.sounds.map(x=>x.at+x.len));

// ---------------- painting ----------------
const placeTone=x=>`--at:${x.at};--len:${x.len};--from:${x.from};${toneLook(x)}`;
function tonesHtml(){
  const run=busy(), rows=[], all=planned();
  if(!F.sounds.length) return F.mode==="edit"?`<button class="score off" data-act="addtones" data-k="addtones"${run?" disabled":""}><span>${icon("sound")}${noMouse?"Add sounds":"Drop sounds here"}: a voice, an effect, another song</span></button>`:"";
  const h=[...F.sounds].sort((a,b)=>a.at-b.at).map(x=>{ // sounds at the same time lie below each other
    let r=rows.findIndex(end=>end<=x.at+.001); if(r<0) r=rows.length; rows[r]=x.at+x.len;
    return `<div class="bit${heldTone()===x?" held":""}${x.talk?" talk":""}${x.at>=all?" past":""}" data-id="${x.id}" style="${placeTone(x)};--row:${r};--full:${x.sec}"><button class="tone" data-act="tone" data-id="${x.id}" data-k="n${x.id}" aria-current="${heldTone()===x}" aria-label="Sound ${esc(x.name)}, from ${stamp(x.at)}, ${secs(x.len)}" title="${esc(x.name)}${x.at>=all?" (the film ends before it)":""}"><img src="/wave/${encodeURIComponent(x.wav)}" alt="" draggable="false"${x.vol?"":" hidden"}><span>${esc(x.name)}</span></button>${run?"":`<i class="edge" data-edge="0"></i><i class="edge" data-edge="1"></i>${toneKnobs}`}</div>`;}).join("");
  return `<div class="tones" style="--rows:${rows.length}">${h}</div>`;
}
const toneInfo=x=>`<div class="shead"><h2 class="cut">${esc(x.name)}</h2><button class="quiet icon" data-act="copy" data-k="copy" title="Duplicate" aria-label="Duplicate"${busy()?" disabled":""}>${icon("copy")}</button><button class="quiet icon" data-act="drop" data-k="drop" title="Delete" aria-label="Delete"${busy()?" disabled":""}>${icon("trash")}</button></div>`;
const toneFields=x=>slide(`data-y="vol"`,"How loud",x.vol,0,200,5,"%")
  +check(`data-y="talk"`,x.talk,"Somebody speaks in it","The music goes down for them, as it does for the narrator.")
  +lengthFields(x)
  +field("Starts at second",`<input type="number" data-y="at" min="0" max="36000" step="any" value="${+x.at.toFixed(2)}">`)
  +`<p class="note small">Drag it on the timeline to move it. Pull its end to the right and it goes on, longer than its file. S splits it at the play head.</p>`;
function toneTyped(k,v,el){
  const x=heldTone(); if(!x||el.type==="number"&&(!el.value||!el.checkValidity())) return;
  if(k==="lasts"||k==="speed") return;  // stretch.js
  if(k==="fade_in"||k==="fade_out"){const other=k==="fade_in"?"fade_out":"fade_in"; x[other]=ramp(x,other); x.fade=false;}
  x[k]=v; ahead=true; paintStrip(); paintView(); dirty();
}

// ---------------- changing ----------------
const missed=()=>toast("Move the play head over the selected sound first.");
function cutTone(n){ // it begins (0) or ends (1) at the play head
  const x=heldTone(), o=T-x.at; if(busy()) return; if(o<SHORTEST||x.len-o<SHORTEST) return missed();
  change(()=>{if(n) x.len=cap3(o); else{x.at=cap3(T); x.from=cap3(x.from+o); x.len=cap3(x.len-o);}});
}
function twinTone(x,more,then=()=>{}){change(()=>{const y={...x,id:newId(),like:x.like||x.id,...more}; F.sounds.push(y); tone=y.id; then();});}  // the server knows the file of the one it is like
const manyTones=()=>F.sounds.length>=O.max_sounds&&(toast(`A film can have ${O.max_sounds} sounds of your own.`),true);
function splitTone(){
  const x=heldTone(), o=T-x.at; if(busy()||manyTones()) return; if(o<SHORTEST||x.len-o<SHORTEST) return missed();
  twinTone(x,{at:cap3(T),from:cap3(x.from+o),len:cap3(x.len-o)},()=>{x.len=cap3(o);});
}
const copyTone=()=>{const x=heldTone(); if(!busy()&&!manyTones()) twinTone(x,{at:cap3(x.at+x.len)});};
const nudgeTone=by=>{const x=heldTone(); if(!busy()) change(()=>{x.at=Math.max(0,cap3(x.at+by*.1));});};
function dropTone(){const x=heldTone(); if(busy()) return; change(()=>{F.sounds=F.sounds.filter(y=>y!==x); tone=null;}); toast(`${x.name} is taken out.`,"undo","Undo");}
async function layTones(files,at=T){ // one after another from this second on
  const was=new Set(F.sounds.map(x=>x.id)), {fid}=F; await upload(files,"sound","",at); if(page!=="film"||F.fid!==fid) return;
  const x=F.sounds.find(x=>!was.has(x.id)); if(x){sel=null; also.clear(); tone=x.id; if(F.mode!=="edit"){board=false; watching=true;} paint(); paintFields();}
}

// ---------------- pointer; the handlers are in timeline.js ----------------
function grabTone(e,el){
  const x=F.sounds.find(x=>x.id===el.dataset.id), edge=e.target.closest(".edge"), turn=e.target.dataset.turn; if(!x||busy()||stretching) return;
  if(turn){e.preventDefault(); grab={kind:"tone",id:x.id,el,turn,x:e.clientX,y:e.clientY,was:{...x}}; return;}
  grab={kind:"tone",id:x.id,el,edge:edge?+edge.dataset.edge:-1,x:e.clientX,was:{...x},spots:[0,...starts(),planned(),T,...F.sounds.filter(y=>y!==x).flatMap(y=>[y.at,y.at+y.len])]};
  if(edge) e.preventDefault(); else if(finger(e)) pressed=setTimeout(()=>{if(grab?.kind==="tone") liftTone();},350);
}
function liftTone(){if(rolling) roll(false); snap(); grab.on=true; ahead=true; grab.el.classList.add("pulled");}
function pullTone(e){
  if(grab.turn) return turnTone(e); const g=grab, x=F.sounds.find(y=>y.id===g.id), w=g.was, by=e.clientX-g.x; if(!x) return letGo(true);
  if(!g.on){if(Math.abs(by)<(finger(e)?9:3)) return; if(finger(e)&&g.edge<0) return letGo(true); liftTone();}  // a finger that moves at once scrolls
  let caught=-1; const d=by/pps, near=t=>{const n=g.spots.reduce((a,b)=>Math.abs(b-t)<Math.abs(a-t)?b:a); return Math.abs(n-t)*pps<7?n:null;}, stick=t=>{const n=near(t); if(n===null) return t; caught=n; return n;};
  if(g.edge<0){const a=near(w.at+d), b=near(w.at+w.len+d), off=(n,t)=>n===null?1e9:Math.abs(n-t); caught=off(a,w.at+d)<=off(b,w.at+w.len+d)?a??-1:b;
    x.at=Math.max(0,cap3(caught<0?w.at+d:caught===a?a:b-w.len));}
  else if(!g.edge){const c=Math.max(-w.from,-w.at,Math.min(w.len-SHORTEST,stick(w.at+d)-w.at)); x.at=cap3(w.at+c); x.from=cap3(w.from+c); x.len=cap3(w.len-c);}
  else {x.len=cap3(Math.max(SHORTEST,Math.min(900,stick(w.at+w.len+d)-w.at))); const over=x.len-(w.sec-w.from); says2(g.el,secs(x.len)+(over>.02?w.talk?", slower":", goes on":""));}
  for(const k of ["at","len","from"]) g.el.style.setProperty("--"+k,x[k]); mark(caught<0?-1:0,caught);
}
function layDown(g,cancel){
  $("#tracks")._html=null; if(cancel) return unmoved(); const x=F.sounds.find(y=>y.id===g.id), len=x?.len;
  if(g.edge===1&&len>x.sec-x.from+.02){unmoved(); sel=null; also.clear(); tone=g.id; paint(); paintFields(); return longerTone(g.id,len);}  // longer than its file: stretch.js
  sel=null; also.clear(); tone=g.id; if(F.mode!=="edit"){board=false; watching=true;} paint(); paintFields(); dirty();
}

const toneActs={
  tone:b=>{pick(null); tone=b.dataset.id; if(F.mode!=="edit"){board=false; watching=true;} paint(); paintFields();},
  addtones:()=>choose("sound"),
};
