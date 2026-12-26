"use strict";
// Sounds under the film: made longer than their file, faded, louder or softer right on the timeline, and moved along when clips before them change. stretch.py does the longer ones.

// ---------------- sounds go with their clips ----------------
let follows=true; try{follows=localStorage.getItem("slate.follow")!=="0";}catch{}  // the one switch: when clips are added, moved, cut or deleted, the sounds that begin in a clip stay with its picture
const anchors=()=>({at:starts(),clips:F.scenes.map((s,i)=>({id:s.id,from:plays(s)?first(plays(s),i):0})),tones:new Map(F.sounds.map(x=>[x.id,x.at]))});
function carryTones(was){ // was: anchors() from before the change. Says whether something moved
  if(!follows||!was) return false; const now=starts(); let some=false;
  for(const x of F.sounds){
    if(was.tones.get(x.id)!==x.at) continue;  // new, or moved by the change itself
    const n=Math.max(0,was.at.findLastIndex(b=>b<=x.at+.02)), c=was.clips[n]; if(!c) continue;
    let i=F.scenes.findIndex(s=>s.id===c.id), off=x.at-was.at[n];
    if(i>=0){const s=F.scenes[i]; off=Math.max(0,off-(plays(s)?first(plays(s),i)-c.from:0));}
    else{const next=was.clips.slice(n+1).map(c=>F.scenes.findIndex(s=>s.id===c.id)).find(i=>i>=0); i=next??-1;}  // its clip is gone: it stays at the place where that was
    const at=Math.max(0,cap3(i>=0?now[i]+off:Math.min(x.at,planned()))); if(Math.abs(at-x.at)>.002){x.at=at; some=true;}
  }
  return some;
}
const followButton=()=>`<button class="quiet icon follow" data-act="follow" data-k="bfollow" aria-pressed="${follows}" title="Sounds move with their clips: ${follows?"on":"off"}" aria-label="Sounds move with their clips">${icon("follow")}</button>`;

// ---------------- longer, slower ----------------
const ramp=(x,k)=>x[k]??(x.fade?Math.min(1,x.len/2):0);    // seconds; fade is how older films say both
const toneMore=x=>x.sec-x.from-x.len;                      // seconds of its file that are not heard yet
const goesOn2=x=>!!x.base&&x.sec*(x.speed||1)>x.base.sec+.05;  // it goes on already
const heardFrom=(t,name)=>{listenAt=Math.max(0,t-2); toast(name,"listen","Listen");}; let listenAt=0;
let stretching=false;
async function stretchTone(id,body,say){ // the server makes the longer or slower file; one step to undo
  if(busy()||stretching) return; const {fid}=F; stretching=true; let v; if(rolling) roll(false);
  try{await settle(); v=await api(`/film/${fid}/sound/${id}`,body);}catch(e){oops(e);} stretching=false;
  if(page!=="film"||F.fid!==fid) return; if(!v){$("#tracks")._html=null; return paintStrip();}
  const {seam}=v; delete v.seam; F=v; turned(v); ahead=true; sel=null; also.clear(); tone=id; drawn++; $("#tracks")._html=null; paint(); paintFields(); const x=F.sounds.find(x=>x.id===id); if(x) heardFrom(seam??x.at+2,say(x,seam));
}
function askKind(x){ // -> "go on", "speak" or null. A voice never goes on by itself: its words would come twice
  return new Promise(ok=>{const d=$("#dialog"), way=(v,pic,name,text)=>`<button class="way" value="${v}">${icon(pic)}<span><b>${name}</b><small>${text}</small></span></button>`; d.className="pluses"; d._html=null;
    d.innerHTML=`<h2>What is in ${esc(x.name)}?</h2><p>It ends here. Slate Studio can make it longer.</p><form method="dialog"><div class="ways">${way("go on","music","Music or a sound","It goes on from a place that fits, in time")}${way("speak","voice","Somebody speaks","The same words, a little slower")}</div><div class="end"><button value="">Cancel</button></div></form>`;
    d.returnValue=""; d.onclose=()=>{d.className=""; ok(d.returnValue||null);}; d.showModal();});
}
async function longerTone(id,len){ // this sound should last len seconds, more than there is of it
  let x=F.sounds.find(x=>x.id===id); if(!x||busy()) return; const kind=x.talk?"speak":goesOn2(x)?"go on":await askKind(x);
  x=page==="film"&&F.sounds.find(y=>y.id===id); if(!x||!kind) return paintStrip();
  if(kind==="go on") return stretchTone(id,{upto:x.from+len},x=>`${x.name} goes on without a gap.`);
  const now=x.speed||1, there=x.sec-x.from, to=Math.max(.8,Math.floor(now*there/len*100)/100);  // all that is left of it, slower
  if(to>=now) return toast("A voice sounds natural only up to a quarter slower, and this one is there already.");
  const most=now*there/to; if(!x.talk||x.len<there-.01){x.talk=true; x.len=cap3(there); ahead=true; dirty();}
  if(!await ask("Speak slower?",`${x.name} then lasts ${secs(most)}${most<len-.05?", the longest that still sounds natural":""}. The voice stays as high as it is.`,"Speak slower","Cancel","primary")) return paintStrip();
  stretchTone(id,{speed:to},x=>`${x.name} speaks slower now.`);
}
const speeded=(x,v)=>stretchTone(x.id,{speed:v/100},x=>`${x.name} plays at ${Math.round((x.speed||1)*100)}% now.`);

// ---------------- on the timeline ----------------
const toneLook=x=>`--in:${ramp(x,"fade_in")};--out:${ramp(x,"fade_out")};--vol:${x.vol}`;
const toneKnobs=`<i class="knob" data-turn="fade_in" title="Pull: fade in"></i><i class="knob" data-turn="fade_out" title="Pull: fade out"></i><i class="loud" data-turn="vol" title="Pull up or down: louder or softer"></i>`;
const says2=(el,text)=>{let b=el.querySelector("b"); if(!b){b=document.createElement("b"); el.append(b);} b.textContent=text;};  // the new value, on what is in the hand
function turnTone(e){ // a knob or the line for how loud
  const g=grab, x=F.sounds.find(y=>y.id===g.id), w=g.was; if(!x) return letGo(true); const dx=e.clientX-g.x, dy=e.clientY-g.y;
  if(!g.on){if(Math.hypot(dx,dy)<3) return; liftTone();}
  if(g.turn==="vol"){x.vol=Math.max(0,Math.min(200,Math.round((w.vol-dy/44*200)/5)*5)); says2(g.el,x.vol+"%");}
  else{const other=g.turn==="fade_in"?"fade_out":"fade_in", v=Math.max(0,Math.min(30,x.len-ramp(w,other),ramp(w,g.turn)+(g.turn==="fade_in"?dx:-dx)/pps)); x[other]=ramp(w,other); x[g.turn]=cap2(v); x.fade=false; says2(g.el,secs(v));}
  g.el.style.setProperty("--in",ramp(x,"fade_in")); g.el.style.setProperty("--out",ramp(x,"fade_out")); g.el.style.setProperty("--vol",x.vol);
}
const lengthFields=x=>{const left=planned()-x.at-x.len;
  return field("Lasts, in seconds",`<input type="number" data-y="lasts" min="0.1" max="900" step="any" value="${+x.len.toFixed(2)}">`)+(left>.1?`<button type="button" class="wide" data-act="tofilmend" data-k="tofilmend">${icon("right")}Until the film ends</button>`:"")
    +slide(`data-y="speed"`,"Speed, at the same pitch",Math.round((x.speed||1)*100),80,125,1,"%")+slide(`data-y="fade_in"`,"Fade in",+ramp(x,"fade_in").toFixed(1),0,10,.1," s")+slide(`data-y="fade_out"`,"Fade out",+ramp(x,"fade_out").toFixed(1),0,10,.1," s");};
function lastTone(x,len){if(!(len>=SHORTEST)) return; if(len<=x.len+toneMore(x)+.02) change(()=>{x.len=cap3(Math.min(len,x.sec-x.from));}); else longerTone(x.id,len);}
document.addEventListener("change",e=>{ // these wait until the value is chosen: every one of them is work for the server
  const k=e.target.dataset?.y, x=(k==="lasts"||k==="speed")&&page==="film"&&F&&heldTone(); if(!x||busy()) return; const v=+e.target.value; if(e.target.checkValidity()&&e.target.value) k==="speed"?speeded(x,v):lastTone(x,v);
});
const stretchActs={
  follow:()=>{follows=!follows; try{localStorage.setItem("slate.follow",follows?"1":"0");}catch{} paintTools(); toast(follows?"Sounds move with their clips now.":"Sounds stay at their second now, whatever happens to the clips.");},
  tofilmend:()=>{const x=heldTone(); if(x&&!busy()) lastTone(x,cap3(planned()-x.at));},
  listen:()=>{$("#toast").hidden=true; if(page==="film"&&!busy()){seek(listenAt); roll(true);}},
};
