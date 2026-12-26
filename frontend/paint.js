"use strict";
// Painting over a part of a picture, to have only that drawn anew (backend/paint.py). A dialog of its own, because it also opens above the one of the library.
// The result is shown first; use() puts it where the old picture was, and until then nothing has changed.
let PT=null;                                 // {src, name or file, use, strokes:[{r,at:[[x,y]]}], size, x, y, job, got}: places are parts of the picture, r and size parts of its longer side
const easel=document.createElement("dialog"); easel.id="painting"; document.body.append(easel);
const eas=s=>easel.querySelector(s);
function paintOver(what){
  PT={strokes:[],size:.08,x:.5,y:.5,job:"",got:"",...what};
  easel.innerHTML=`<div class="shead"><h2 id="paintname">Paint over a part</h2><button type="button" class="icon quiet" data-p="close" aria-label="Close">${icon("x")}</button></div>
    <p class="dust small" id="painthint">${noMouse?"Paint with your finger":"Paint"} over what should change, and a little over its edge. Everything else stays exactly as it is.<span class="sr"> With the keyboard: the arrows move the brush, Space paints, Shift and an arrow paints a line.</span></p>
    <div class="easel"><img src="${esc(PT.src)}" alt="The picture"><canvas tabindex="0" role="application" aria-label="Painting" aria-describedby="painthint"></canvas><i hidden></i></div>
    <form><fieldset class="brushing"><div class="easelbar">${slide(`name="size"`,"Brush",8,1,30,1,"%")}<button type="button" class="quiet" data-p="undo">${icon("undo")}Undo</button><button type="button" class="quiet" data-p="clear">${icon("x")}Clear</button></div>
      ${field("What should be there?",`<textarea name="words" rows="2" maxlength="1000" placeholder="A hand with five fingers, relaxed"></textarea>`)}</fieldset>
      <p class="dust small easelsays" role="status"></p>
      <div class="end brushing"><button type="button" data-p="out">${icon("trash")}Take it out</button><button class="primary">${icon("spark")}Draw it</button></div>
      <div class="end drawing"><button type="button" class="stop" data-p="stop">Stop</button></div>
      <div class="end looking"><button type="button" data-p="before" aria-pressed="false">Show before</button><button type="button" data-p="back">${icon("pen")}Back to the brush</button><button type="button" data-p="again">${icon("redo")}Another version</button><button type="button" class="primary" data-p="use">${icon("check")}Use it</button></div></form>`;
  const img=eas("img"), c=eas("canvas"), mine=PT; easelStage("brushing");
  img.onload=()=>{if(PT!==mine||c.dataset.ready) return; const k=Math.min(1,1600/Math.max(img.naturalWidth,img.naturalHeight)); c.width=Math.round(img.naturalWidth*k); c.height=Math.round(img.naturalHeight*k); c.dataset.ready=1; paintStrokes();};
  img.onerror=()=>{if(PT===mine){easel.close(); toast("Your browser cannot show this picture. Save it as JPG or PNG and try again.");}};
  easel.showModal(); c.focus();
}
function easelStage(now,says=""){
  easel.dataset.now=now; for(const n of ["brushing","drawing","looking"]) easel.querySelectorAll("."+n).forEach(e=>{if(e.tagName==="FIELDSET") e.disabled=now!==n; else e.hidden=now!==n;});
  eas("canvas").hidden=now==="looking"; eas(".easel i").hidden=true; eas(".easelsays").textContent=says;
}
function drawStrokes(g,colour){
  const {width:w,height:h}=g.canvas; g.strokeStyle=colour; g.lineCap=g.lineJoin="round";
  for(const s of PT.strokes){g.lineWidth=Math.max(1,s.r*Math.max(w,h)); g.beginPath(); s.at.forEach(([x,y],i)=>i?g.lineTo(x*w,y*h):g.moveTo(x*w,y*h)); g.lineTo(s.at.at(-1)[0]*w+.01,s.at.at(-1)[1]*h); g.stroke();}
}
function paintStrokes(){const c=eas("canvas"), g=c.getContext("2d"); g.clearRect(0,0,c.width,c.height); drawStrokes(g,"#ffcb3d"); easel.querySelectorAll("[data-p=undo],[data-p=clear]").forEach(b=>{b.disabled=!PT.strokes.length;});}
function brushAt(){ // the ring that shows where the brush is, and how large
  const c=eas("canvas"), r=eas(".easel i"), d=PT.size*Math.max(c.clientWidth,c.clientHeight); r.hidden=c.hidden; Object.assign(r.style,{width:d+"px",height:d+"px",left:PT.x*c.clientWidth+"px",top:PT.y*c.clientHeight+"px"});
}
function paintMask(){const c=document.createElement("canvas"), of=eas("canvas"); c.width=of.width; c.height=of.height; const g=c.getContext("2d"); g.fillStyle="#000"; g.fillRect(0,0,c.width,c.height); drawStrokes(g,"#fff"); return new Promise(ok=>c.toBlob(ok,"image/png"));}
async function paintGo(words){
  const mine=PT; if(!mine.strokes.length){toast("Paint over the part that should change first."); return eas("canvas").focus();}
  mine.words=words; mine.job="-"; easelStage("drawing","Sending the picture"); eas("[data-p=stop]").focus();
  try{
    const fd=new FormData(); fd.set("mask",await paintMask(),"mask.png"); fd.set("words",words); mine.file?fd.set("file",mine.file):fd.set("name",mine.name);
    const job=await api("/paint",fd); mine.job=job.job_id; if(PT!==mine) return api("/cancel/"+job.job_id,{}).catch(()=>{});
    const got=await jobDone(job,j=>{if(PT===mine&&eas(".easelsays").textContent!==j.step) eas(".easelsays").textContent=j.step;}); if(PT!==mine) return;
    mine.got=got; const img=eas("img"); img.src=url(got); await img.decode().catch(()=>{}); if(PT!==mine) return;
    easelStage("looking","This is how it would look. Nothing is changed before you use it."); eas("[data-p=before]").setAttribute("aria-pressed",false); eas("[data-p=use]").focus();
  }catch(e){if(PT===mine){easelStage("brushing"); eas("canvas").focus(); if(e.message!=="Stopped.") oops(e);}}finally{mine.job="";}
}
const easelDoes={
  close:()=>easel.close(), undo:()=>{PT.strokes.pop(); paintStrokes(); if(!PT.strokes.length) eas("canvas").focus();}, clear:()=>{PT.strokes=[]; paintStrokes(); eas("canvas").focus();},
  out:()=>paintGo(""), again:()=>paintGo(PT.words), stop:()=>{if(PT.job.length>1) api("/cancel/"+PT.job,{}).catch(oops);},
  before:b=>{const on=b.getAttribute("aria-pressed")!=="true"; b.setAttribute("aria-pressed",on); eas("img").src=on?PT.src:url(PT.got);},
  back:()=>{eas("img").src=PT.src; easelStage("brushing"); eas("canvas").focus();},
  use:async b=>{const mine=PT; b.disabled=true; try{await mine.use(mine.got,mine.words); if(PT===mine) easel.close();}catch(e){oops(e); b.disabled=false;}},
};
easel.addEventListener("click",e=>{const b=e.target.closest("[data-p]"); if(b) easelDoes[b.dataset.p](b);});
easel.addEventListener("submit",e=>{e.preventDefault(); e.stopPropagation(); const el=eas("[name=words]"), words=el.value.trim(); if(words) return paintGo(words); toast("Say what should be there, or choose “Take it out”."); el.focus();});
easel.addEventListener("input",e=>{if(e.target.name!=="size") return; PT.size=e.target.value/100; e.target.previousElementSibling.textContent=e.target.value+"%"; brushAt();});
easel.addEventListener("close",()=>{if(PT?.job.length>1) api("/cancel/"+PT.job,{}).catch(()=>{}); if(PT?.file) URL.revokeObjectURL(PT.src); PT=null; easel.innerHTML="";});
window.addEventListener("hashchange",()=>easel.close());
const onEasel=e=>{const r=eas("canvas").getBoundingClientRect(); return [(e.clientX-r.x)/r.width,(e.clientY-r.y)/r.height];};
easel.addEventListener("pointerdown",e=>{
  const c=eas("canvas"); if(e.target!==c||e.button||!e.isPrimary||easel.dataset.now!=="brushing") return; c.setPointerCapture(e.pointerId); [PT.x,PT.y]=onEasel(e); PT.strokes.push(PT.now={r:PT.size,at:[[PT.x,PT.y]]}); paintStrokes(); brushAt();
});
easel.addEventListener("pointermove",e=>{
  if(!PT||!e.isPrimary||e.target!==eas("canvas")||easel.dataset.now!=="brushing") return; [PT.x,PT.y]=onEasel(e); brushAt(); if(!PT.now) return;
  const all=e.getCoalescedEvents?.()||[]; PT.now.at.push(...(all.length?all:[e]).map(onEasel)); paintStrokes();
});
for(const k of ["pointerup","pointercancel"]) easel.addEventListener(k,()=>{if(PT) PT.now=null;});
easel.addEventListener("pointerout",e=>{if(PT&&!PT.now&&e.target===eas("canvas")) eas(".easel i").hidden=true;});
easel.addEventListener("paste",e=>e.stopPropagation());  // not for the page behind it, and neither are the keys
easel.addEventListener("keydown",e=>{
  e.stopPropagation(); if(easel.dataset.now!=="brushing") return; const by={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key], c=eas("canvas"), on=e.target===c;
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="z"&&e.target.name!=="words"){e.preventDefault(); if(PT.strokes.length) easelDoes.undo(); return;}
  if(!on||!by&&e.key!==" ") return; e.preventDefault(); const from=[PT.x,PT.y], step=Math.max(.01,PT.size/2)*Math.max(c.width,c.height), to=v=>Math.max(0,Math.min(1,v));
  if(by){PT.x=to(PT.x+by[0]*step/c.width); PT.y=to(PT.y+by[1]*step/c.height);} if(!by||e.shiftKey){PT.strokes.push({r:PT.size,at:[from,[PT.x,PT.y]]}); paintStrokes();} brushAt();
});

// ---- where it is offered ----
const paintButton=(act,more="",name="Paint over a part")=>can("references")?`<button type="button" data-act="${act}" data-k="${act}" ${more}>${icon("brush")}${name}</button>`:"";
const paintedFile=async(got,name)=>new File([await(await fetch(url(got))).blob()],name,{type:"image/png"});
const paintActs={
  paintscene:b=>{ // of a scene, or of somebody in the cast
    const id=b.dataset.id||sel, fid=F.fid, x=F.scenes.find(s=>s.id===id)||F.cast.find(c=>c.id===id), of=x.image;
    paintOver({src:url(of),name:of,use:async file=>{await settle(); const v=await api(`/film/${fid}/painted`,{scene:id,file,of}); if(F?.fid===fid) took(v,"The picture is changed.");}});},
  paintmade:b=>{const x=library.find(x=>x.id===b.dataset.id);
    paintOver({src:url(x.file),name:x.file,use:async file=>{const {id}=await api("/paint/keep",{file,title:(x.title||"Picture").replace(/, painted over$/,"").slice(0,100)+", painted over",of:x.id}); go("#/make/picture/"+id); toast("The new picture is here. The one before is still there.");}});},
  paintmine:()=>{const file=$("#quick [name=file]").files[0];
    paintOver({src:URL.createObjectURL(file),file,use:async got=>{const {id}=await api("/paint/keep",{file:got,title:file.name.replace(/\.\w+$/,"").slice(0,100)+", painted over"}); go("#/make/picture/"+id);}});},
  paintbill:()=>{const {id}=bill, on=billPage, pic=leaf().pic;
    paintOver({src:url(pic)+"?v="+bill.v,name:pic,use:async got=>{if(billTimer&&bill?.id===id) await savePoster(bill); const fd=new FormData(); fd.set("file",await paintedFile(got,"picture.png")); fd.set("placed",true); fd.set("page",on); const {job_id}=await api(`/poster/${id}/picture`,fd); if(bill?.id===id) posterJob(job_id);}});},
  paintentry:()=>{const mine=E, was=mine.photo;
    paintOver({...(was?{src:URL.createObjectURL(was.file),file:was.file}:{src:mine.image,name:mine.image}),use:async got=>{const file=await paintedFile(got,"picture.png"); if(E!==mine) return; if(was) URL.revokeObjectURL(was.url);
      Object.assign(mine,{photo:{file,name:file.name,url:URL.createObjectURL(file),invented:was?was.invented:true},touched:true}); paintEntry();}});},  // who agreed to the photo has agreed to this one
  paintlook:()=>{const mine=E, id=mine.open, l=mine.looks.find(l=>l.id===id);
    paintOver({src:l.file,name:l.file,use:async got=>{const fd=new FormData(); fd.set("file",await paintedFile(got,"picture.png")); fd.set("painted",true); looked(mine,await api(`/library/${mine.id}/looks/${id}/photo`,fd)); if(E===mine) paintEntry();}});},
};
