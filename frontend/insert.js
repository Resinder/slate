"use strict";
// The + between two clips and at both ends of the timeline: a scene from one sentence, a file, a title or a black moment, at exactly this place.
let gap=null;                                               // {fid, n}: where the next clips go, once the + was pressed
const plusAt=(n,end=false)=>`<button class="plus${end?" last":""}" data-act="plus" data-v="${n}" data-k="plus${n}" aria-haspopup="dialog" title="Add something here" aria-label="Add something ${n?`after ${clipName(n-1).toLowerCase()}`:"at the beginning"}">${icon("plus")}</button>`;
const gapNow=()=>{const n=gap?.fid===F.fid?Math.min(gap.n,F.scenes.length):null; gap=null; return n;};  // good for one time

function plusOpen(b){
  if(busy()) return; const n=+b.dataset.v, d=$("#dialog"), way=(act,pic,name,text)=>`<button type="button" class="way" data-act="${act}">${icon(pic)}<span><b>${name}</b><small>${text}</small></span></button>`;
  gap={fid:F.fid,n}; if(rolling) roll(false); d._html=null; d.className="pluses"; d.onclose=()=>{d.className="";};
  d.innerHTML=`<h2>${n?n<F.scenes.length?`Add between ${n} and ${n+1}`:"Add at the end":"Add at the beginning"}</h2>
    <form method="dialog" id="plusone"><label for="pluswish">A new scene. What is seen in it?</label><textarea id="pluswish" rows="2" maxlength="2000" placeholder="A small boat on a calm lake at sunrise"></textarea><button type="button" class="primary" data-act="plusscene">${icon("spark")}Add the scene</button></form>
    <div class="ways">${way("plusfiles","upload","Your video or photo","Music and sounds too")}${way("pluswork","work","From your work","What you made here before")}${way("plustitle","text","A title","Words on black, 3 seconds")}${way("plusblack","frame","A black moment","1 second to breathe")}</div>
    <form method="dialog" class="end"><button>Cancel</button></form>`;
  d.showModal(); if(!noMouse) $("#pluswish").focus();
}
function cutIn(had){ // had: the scenes that were there. What went on from the clip before starts with a cut when something new comes between, so its video stays as it is
  let some=false; F.scenes.forEach((s,i)=>{if(i&&s.continues&&had.has(s.id)&&!had.has(F.scenes[i-1].id)){s.continues=false; some=true;}}); return some;
}
async function plusScene(){
  const box=$("#pluswish"), wish=box.value.trim(); if(!wish){box.focus(); return toast("Say in a sentence what is seen, for example “a small boat on a lake”.");}
  await closed(); if(page!=="film"||busy()) return; const n=gapNow()??F.scenes.length;
  const s=blankScene({visual:wish}); side="picture"; const had=new Set(F.scenes.map(s=>s.id)); insert([s],n); cutIn(had); paint(); paintFields(); if(F.mode!=="edit"){watching=false; paint(); paintFields();}
  toast("The scene is added. It is made with the film"+(F.mode==="edit"?".":", or now with “Render this scene”."));
}
function blackPicture(){ // in the shape of the film
  const [w,h]=F.size, c=document.createElement("canvas"); c.width=640; c.height=Math.max(2,Math.round(640*h/w/2)*2); const g=c.getContext("2d"); g.fillStyle="#000"; g.fillRect(0,0,c.width,c.height); return new Promise(ok=>c.toBlob(ok,"image/png"));
}
async function plusBlack(title){
  await closed(); if(page!=="film"||busy()) return; const n=gapNow()??F.scenes.length, {fid}=F, had=new Set(F.scenes.map(s=>s.id));
  await upload([new File([await blackPicture()],`${F.title}.png`,{type:"image/png"})],"picture","",n);
  const s=page==="film"&&F.fid===fid&&F.scenes.find(s=>!had.has(s.id)); if(!s) return;
  const was=anchors(); paced(s,title?3:1); carryTones(was); Object.assign(s,{motion:"static",text:title?"Your title":"",...(title&&{text_at:"middle",text_size:"large"})}); sel=s.id; also.clear(); ahead=true; dirty();  // the same step for undo as the picture
  if(title){side="text"; sheetMore=true;} paint(); paintFields(); if(F.mode==="edit") seek(starts()[F.scenes.indexOf(s)]); if(title){const box=$("#fields [data-f=text]"); box?.focus(); box?.select();}
}
const insertActs={
  plus:plusOpen, plusscene:plusScene, plustitle:()=>plusBlack(true), plusblack:()=>plusBlack(false),
  plusfiles:async()=>{const keep=gap; $("#dialog").close(); gap=keep; choose("clips");},
  pluswork:async()=>{const keep=gap; await closed(); await timelineActs.fromwork(); gap=keep;},
};
document.addEventListener("keydown",e=>{if(e.key==="Enter"&&!e.shiftKey&&!e.isComposing&&e.target.id==="pluswish"){e.preventDefault(); plusScene();}});
