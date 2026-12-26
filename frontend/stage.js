"use strict";
// The stage: where the people of a scene stand, what pose they are in, where they look, and what they do until its end.
// The server draws what the camera sees (backend/stage.py); the view from above is drawn here, in metres: x to the right, z toward the camera.
const STAGE={s:null,from:"",later:false,talks:false,end:false,who:"",list:false,find:"",view:{},error:"",touched:false,drag:null,eye:null,asked:0,timer:0,grip:"",hold:null};
const FIGURES=["#5b8fdc","#e08a50","#57b56a","#b45fb0"];  // the mannequins' colours in backend/stage.py
const LOOKING={ahead:"Straight ahead",camera:"Into the camera",left:"To their left",right:"To their right",up:"Up",down:"Down"};
const HEAD=[["Head turned to their left",73,-73],["Head tilted to their left",40,-40],["Head down",60,-65]];  // how far a neck goes: NECK in backend/stage.py
const GRIPS={head:"Head",neck:"Upper body",lelb:"Left elbow",lwri:"Left hand",relb:"Right elbow",rwri:"Right hand",lkne:"Left knee",lank:"Left foot",rkne:"Right knee",rank:"Right foot"};
const POSE_GROUPS={standing:"Standing",sitting:"Sitting",moving:"Moving",gestures:"Gestures",ground:"On the ground",things:"Things"};
const poseGroups=()=>[...new Set([...Object.keys(POSE_GROUPS),...O.poses.map(p=>p.group)])].map(g=>[g,POSE_GROUPS[g]||cap(g)]);  // a new folder of poses needs no line here
const poseOf=name=>O.poses.find(p=>p.name===name)||O.poses.find(p=>p.name==="stand");
const isThing=p=>!!poseOf(p.pose).thing;
const posePic=(name,group)=>`/static/examples/poses/${group}/${slug(name)}.webp`;
const crowd=()=>STAGE.s[STAGE.end?"stage_end":"stage"];
const picked=()=>crowd().find(p=>p.id===STAGE.who)||crowd()[0];
const seenNow=()=>STAGE.view[STAGE.end?"end":"start"];
const calledOn=(p,all)=>{const c=F.cast.find(c=>c.id===p.who); return c?nameless(c):isThing(p)?"A thing":all.length>1?`Person ${all.indexOf(p)+1}`:"Somebody";};
const wrapTurn=a=>Math.round(((a+180)%360+360)%360-180);
const toward=(p,x,z)=>wrapTurn(Math.atan2(x-p.x,z-p.z)*180/Math.PI);
const onSet=v=>+Math.max(-8,Math.min(8,v)).toFixed(2);
const goesOn=s=>s.continues&&F.scenes[0]!==s;  // its first picture is there already, so only its end can be placed
const onStage=s=>(goesOn(s)?0:s.stage.length)+s.stage_end.length>0;
const newcomer=(who,pose,all)=>({id:[..."abcdefgh"].find(i=>all.every(p=>p.id!==i)),who,pose,x:all.length?onSet(Math.max(...all.map(p=>p.x))+.9):0,z:0,turn:0,gaze:"ahead",tall:poseOf(pose).tall});
function everyone(s){ // the people of the scene side by side; nobody in the cast: somebody
  const all=[], here=F.cast.filter(c=>c.kind==="person"&&s.cast.includes(c.id)).map(c=>c.id).slice(0,O.most_on_stage);
  for(const id of here.length?here:[""]) all.push(newcomer(id,"stand",all));
  const mid=all.at(-1).x/2; all.forEach(p=>p.x=onSet(p.x-mid)); return all;
}
function offStage(s,who){ // somebody leaves the scene
  for(const k of ["stage","stage_end"]){const gone=s[k].filter(p=>p.who===who).map(p=>p.id); s[k]=s[k].filter(p=>p.who!==who); s[k].forEach(p=>{if(gone.includes(p.gaze)) p.gaze="ahead";});}
}

// ---- in the scene's panel ----
const stageCard=(s,end)=>{const all=end?s.stage_end:s.stage;
  return `<button type="button" class="choice big" data-act="stage" data-k="stage" data-end="${end?1:""}"><span class="ex"><img data-stage="${end?"end":"start"}" alt="" hidden>${icon("person")}</span><span class="txt"><small>${end?"Position and pose at the end":"Position and pose"}</small>${all.length?all.map(p=>`${esc(calledOn(p,all))}: ${esc(p.pose)}${p.limbs?", changed":""}`).join("<br>"):end?"Free":"Place everyone"}</span></button>`;};
const stageSeen={key:"",out:null};
async function stageThumbs(){
  const s=scene(); if(!s||!document.querySelector("#fields [data-stage]")||!onStage(s)) return;
  const ask={scene:{...words(s),continues:goesOn(s)},w:F.size[0],h:F.size[1]}, key=JSON.stringify([s.stage,s.stage_end,s.shot,s.angle,s.lens,s.motion,s.speaker,goesOn(s),F.size]);
  if(key!==stageSeen.key){let out; try{out=await api("/stage",ask);}catch{return;} stageSeen.key=key; stageSeen.out=out;}
  if(s===scene()) document.querySelectorAll("#fields [data-stage]").forEach(i=>{const v=stageSeen.out[i.dataset.stage]; if(v){i.src=v.image; i.hidden=false;}});
}

// ---- the dialog ----
function stageDialog(end){
  const s=scene(), d=$("#dialog"), T=STAGE, later=goesOn(s);
  Object.assign(T,{s:{...words(s),continues:later},from:s.id,later,talks:s.talks,end:later||end,list:false,find:"",view:{},error:"",touched:false,drag:null,grip:"",hold:null});
  if(!later&&!s.stage.length){T.s.stage=everyone(s); T.end=false;}
  T.who=crowd()[0]?.id||""; d.className="onstage"; d.returnValue="";
  const pick4=[["shot","Shot size",O.shots],["angle","Camera angle",O.angles],["lens","Lens",O.lenses],["motion","Camera move",O.cameras]];
  d.innerHTML=`<div class="shead"><h2>Position and pose</h2><div class="seg" role="group" aria-label="Which moment"></div><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>
    <div class="set"><div class="views">
      <figure class="lookin" style="--shape:${F.size[0]/F.size[1]}"><img id="seen" alt="What the camera sees" hidden><div id="grips" role="group" aria-label="Arms, legs and upper body"></div></figure><div id="gripbar"></div><div id="stagenote" role="status"></div>
      <div class="lenses">${pick4.map(([k,name,list])=>field(name,`<select data-t="${k}">${k==="motion"?"":opt("","Automatic",T.s[k])}${(Array.isArray(list)?list:Object.keys(list)).map(v=>opt(v,nameOf(k,v),T.s[k])).join("")}</select>`)).join("")}</div>
      <figure class="above"><svg id="above" role="group" aria-label="The stage from above"></svg><figcaption>From above. Drag people to move them, and the yellow dot to turn them.</figcaption></figure></div>
    <div id="person"></div></div>
    <form method="dialog" class="end">${onStage(s)?`<button type="button" class="quiet" data-act="stageoff">${icon("trash")}Clear the stage</button>`:""}<button class="primary" value="use">Use this</button></form>`;
  d.onclose=()=>{const use=d.returnValue==="use"||T.touched; clearTimeout(T.timer); T.asked++; T.hold=null; d.innerHTML=d.returnValue=""; if(use) stageUsed();};
  bindAbove($("#above")); bindGrips($("#grips")); paintStage(); seeStage(0); d.showModal(); $("#person button")?.focus({preventScroll:true});
}
function stageUsed(){
  const T=STAGE, s=page==="film"&&F.scenes.find(s=>s.id===T.from); if(!s) return;
  change(()=>{for(const k of ["stage","stage_end","shot","angle","lens","motion"]) s[k]=T.s[k]; for(const p of [...s.stage,...s.stage_end]) if(p.who&&!s.cast.includes(p.who)) s.cast.push(p.who);});
  document.querySelector(`#fields [data-k="stage"]`)?.focus();
}
function seeStage(wait=140){ // the newest picture wins; an older one that comes late is left out
  const T=STAGE, n=++T.asked; clearTimeout(T.timer);
  T.timer=setTimeout(async()=>{
    let out=T.view, error=""; try{out=await api("/stage",{scene:T.s,w:F.size[0],h:F.size[1]});}catch(e){error=e.message||"The preview did not arrive.";}
    if(n!==T.asked) return; T.view=out; T.error=error; showSeen(); if(!T.drag) paintAbove();
  },wait);
}
function showSeen(){
  const T=STAGE, v=seenNow(), img=$("#seen"), all=crowd(), out=all.filter(p=>v?.out?.includes(p.id));
  img.hidden=!v||!all.length; if(v) img.src=v.image; paintGrips();
  const close=["close-up","extreme close-up"].includes(T.s.shot)&&all.filter(p=>!isThing(p)).length>1;
  put($("#stagenote"),[T.error&&`<span class="err">${esc(T.error)}</span>`,
    out.length&&`${out.map(p=>esc(calledOn(p,all))).join(" and ")} ${out.length>1?"are":"is"} outside the picture${close?". A close-up shows one person: the one who speaks, or else the first":""}.`,
    T.end&&all.length&&T.s.motion==="orbit"&&"The camera walks around them here, so the video model gets this end in words, without a last picture.",
    T.end&&all.length&&T.talks&&"Somebody speaks in this scene. The model that moves the lips gets this end in words, without a last picture."].filter(Boolean).map(t=>`<p class="note small">${t}</p>`).join(""));
}
function paintStage(){
  const T=STAGE;
  put($("#dialog .shead .seg"),T.later?"":[["","At the start"],["1","At the end"]].map(([v,n])=>`<button type="button" data-act="stagetime" data-v="${v}" aria-pressed="${T.end===!!v}">${n}</button>`).join(""));
  $("#dialog .shead .seg").hidden=T.later; paintAbove(); paintPerson(); showSeen();
}
function changed(fn,form=true){fn(); STAGE.touched=true; form?paintStage():paintAbove(); seeStage();}

// ---- the dots in the picture pull an arm, a leg or the upper body; the server knows the body and the camera ----
function paintGrips(){
  const T=STAGE, p=picked(), at=p&&!$("#seen").hidden&&seenNow()?.camera.grips?.[p.id]||{}; if(!at[T.grip]&&!T.hold) T.grip="";
  put($("#grips"),Object.entries(at).map(([g,[x,y]])=>`<button type="button" class="grip" data-k="grip${g}" data-act="grip" data-id="${g}" aria-pressed="${g===T.grip}" style="left:${x*100}%;top:${y*100}%" aria-label="${GRIPS[g]}. The arrow keys move it." title="${GRIPS[g]}"></button>`).join(""));
  put($("#gripbar"),!Object.keys(at).length?"":(T.grip?`<b>${GRIPS[T.grip]}</b><button type="button" data-act="gripnear" data-k="near" data-v=".08" title="Nearer to the camera">Nearer</button><button type="button" data-act="gripnear" data-k="far" data-v="-.08" title="Farther from the camera">Farther</button>`:"Drag a dot to move an arm, a leg, the head or the upper body.")
    +(p.limbs?`<button type="button" class="quiet" data-act="gripsoff" data-k="gripsoff">${icon("undo")}Back to “${esc(p.pose)}”</button>`:""));
}
// Every pull is told from where the body was when it began, so nothing adds up. One request at a time; the newest point wins.
function hold(grip){const T=STAGE; clearTimeout(T.timer); T.asked++; return T.hold={grip,id:picked().id,end:T.end,scene:structuredClone(T.s),near:0,busy:false,more:false,done:false};}
async function pullTo(h){
  const T=STAGE; h.more=true; if(h.busy) return; h.busy=true;
  while(h.more&&T.hold===h){
    h.more=false; let out; try{out=await api("/stage/pull",{scene:h.scene,w:F.size[0],h:F.size[1],end:h.end,id:h.id,grip:h.grip,x:h.x,y:h.y,near:h.near});}catch(e){if(T.hold===h){T.error=e.message; T.hold=null; showSeen();} return;}
    if(T.hold!==h) return; const {limbs,...v}=out; crowd().find(p=>p.id===h.id).limbs=limbs; T.touched=true; T.error=""; T.view={...T.view,[h.end?"end":"start"]:v}; showSeen();
  }
  h.busy=false; if(h.done) letGrip(h);
}
function letGrip(h){h.done=true; if(h.busy||STAGE.hold!==h) return; STAGE.hold=null; changed(()=>{});}
function bindGrips(el){
  const T=STAGE, at=e=>{const r=el.getBoundingClientRect(); return [(e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height,r];};
  el.onpointerdown=e=>{ // dots can lie close together: the nearest one
    if(e.button||T.hold||!e.target.closest(".grip")) return; e.preventDefault(); const [x,y,r]=at(e), dots=seenNow().camera.grips[picked().id], far=g=>Math.hypot((dots[g][0]-x)*r.width,(dots[g][1]-y)*r.height), g=Object.keys(dots).sort((a,b)=>far(a)-far(b))[0];
    T.grip=g; Object.assign(hold(g),{dx:dots[g][0]-x,dy:dots[g][1]-y}); el.setPointerCapture(e.pointerId); paintGrips(); el.querySelector(`[data-id=${g}]`)?.focus();
  };
  el.onpointermove=e=>{const h=T.hold; if(!h||h.dx===undefined||h.done) return; const [x,y]=at(e); h.x=x+h.dx; h.y=y+h.dy; pullTo(h);};
  el.onpointerup=el.onpointercancel=()=>{const h=T.hold; if(h?.dx===undefined) return; if(h.x===undefined){T.hold=null; seeStage(0);} else letGrip(h);};
  el.onkeydown=e=>{
    const by={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key], g=e.target.dataset.id; if(!by||!g) return; e.preventDefault(); if(T.hold) return;
    const [x,y]=seenNow().camera.grips[picked().id][g], h=Object.assign(hold(T.grip=g),{x:x+by[0]*.02,y:y+by[1]*.02}); pullTo(h); letGrip(h);
  };
}
async function poseTook(el){ // the pose of the person in a photo, turned to this camera as in the photo
  const T=STAGE, s=T.s, p=picked(), b=$("#person [data-act=posephoto]"), fd=new FormData(); fd.append("file",el.files[0]); el.value=""; b.disabled=true; b.lastChild.textContent="Reading the pose…"; let got; T.error="";
  try{got=await api("/stage/photo",fd);}catch(e){T.error=e.message;}
  if(T.s!==s||!$("#person")) return; if(!got){paintPerson(); return showSeen();}
  const cam=seenNow()?.camera.at; changed(()=>{takePose(p,got.pose); p.limbs=got.limbs; if(cam) p.turn=wrapTurn(toward(p,...cam)+got.turn);});
}

// ---- the view from above ----
function paintAbove(){
  const T=STAGE, svg=$("#above"), all=crowd(), cam=seenNow()?.camera, before=T.end?T.s.stage:[];
  if(!T.drag){ // the view keeps its size while somebody is dragged
    const pts=[...all,...before,{x:0,z:0}], ends=(k,list)=>[Math.min(...list.map(p=>p[k])),Math.max(...list.map(p=>p[k]))], mid=k=>{const [a,b]=ends(k,pts); return (a+b)/2;}; T.eye=null;
    if(cam){const [x,z]=[mid("x"),mid("z")], dx=cam.at[0]-x, dz=cam.at[1]-z, far=Math.hypot(dx,dz), k=Math.min(1,3/(far||1)); T.eye={x:x+dx*k,z:z+dz*k,far:k<1?Math.round(far):0}; pts.push(T.eye);}
    const [x,X]=ends("x",pts), [z,Z]=ends("z",pts); svg.setAttribute("viewBox",`${x-1.1} ${z-1.1} ${X-x+2.2} ${Z-z+2.2}`);
  }
  const body=(p,i,ghost)=>{
    const {thing}=poseOf(p.pose), fill=FIGURES[i%FIGURES.length], on=!ghost&&p===picked(), name=esc(calledOn(p,ghost?before:all));
    const shape=thing?`<rect x="${-p.tall*thing[0]/2}" y="${-p.tall*thing[1]/2}" width="${p.tall*thing[0]}" height="${p.tall*thing[1]}" rx=".04" fill="${fill}"/>`
      :`<g transform="scale(${p.tall/1.75})"><ellipse rx=".27" ry=".14" fill="${fill}"/><path d="M-.07 .08L0 .22L.07 .08z" fill="#fff"/><circle r=".115" fill="${fill}" stroke="#fff" stroke-width=".025"/></g>`;
    if(ghost) return `<g transform="translate(${p.x} ${p.z}) rotate(${-p.turn})" opacity=".3">${shape}</g>`;
    return `<g class="body" transform="translate(${p.x} ${p.z})" data-p="${p.id}" tabindex="0" role="button" aria-pressed="${on}" aria-label="${name}. The arrow keys move, with Shift they turn."><circle class="ring" r=".5"/><g transform="rotate(${-p.turn})">${shape}${on?`<path class="stick" d="M0 .3V.6"/><circle class="turn" data-turn="${p.id}" cy=".72" r=".12"/>`:""}</g><text y="-.6">${name}</text></g>`;};
  const way=before.map(a=>{const b=all.find(p=>p.id===a.id); return b&&Math.hypot(b.x-a.x,b.z-a.z)>.3?`<path class="way" d="M${a.x} ${a.z}L${b.x} ${b.z}"/>`:"";}).join("");
  let eye=""; if(cam&&T.eye){
    const {x,z,far}=T.eye, a=Math.atan2(cam.to[0],cam.to[1]), half=cam.half*Math.PI/180, level=Math.hypot(...cam.to)>.35, ray=q=>`${x+Math.sin(q)*20} ${z+Math.cos(q)*20}`;
    eye=(level&&!far?`<path class="sees" d="M${x} ${z}L${ray(a-half)}L${ray(a+half)}z"/>`:"")+`<g class="eye" transform="translate(${x} ${z}) rotate(${-a*180/Math.PI})"><rect x="-.16" y="-.24" width=".32" height=".34" rx=".05"/><path d="M-.07 .1H.07L.14 .26H-.14z"/></g><text x="${x}" y="${z+.62}">${far?`Camera, ${far} m away`:level?"Camera":"Camera, from above"}</text>`;}
  const key=document.activeElement?.closest?.("#above .body")?.dataset.p;
  svg.innerHTML=`<defs><pattern id="metres" width="1" height="1" patternUnits="userSpaceOnUse"><path d="M1 0H0V1"/></pattern></defs><rect x="-60" y="-60" width="120" height="120" fill="url(#metres)"/>${eye}${before.map((p,i)=>body(p,i,true)).join("")}${way}${all.map((p,i)=>[!isThing(p),body(p,i)]).sort((a,b)=>a[0]-b[0]).map(x=>x[1]).join("")}`;
  if(key&&key===T.who) svg.querySelector(`[data-p="${key}"]`)?.focus();
}
function bindAbove(svg){
  const T=STAGE, at=e=>{const q=new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.getScreenCTM().inverse()); return [q.x,q.y];};
  const choose=id=>{T.who=id; T.list=false; paintStage();};
  svg.onpointerdown=e=>{
    const id=e.target.closest("[data-p]")?.dataset.p; if(!id||e.button) return; e.preventDefault();
    const p=crowd().find(p=>p.id===id), [x,z]=at(e); T.drag={p,turn:!!e.target.dataset.turn,dx:p.x-x,dz:p.z-z}; svg.setPointerCapture(e.pointerId); choose(id);
  };
  svg.onpointermove=e=>{const g=T.drag; if(!g) return; const [x,z]=at(e); changed(()=>{if(g.turn) g.p.turn=toward(g.p,x,z); else{g.p.x=onSet(x+g.dx); g.p.z=onSet(z+g.dz);}},false);};
  svg.onpointerup=svg.onpointercancel=()=>{if(T.drag){T.drag=null; paintStage(); svg.querySelector(`[data-p="${T.who}"]`)?.focus();}};
  svg.addEventListener("focusin",e=>{const id=e.target.dataset.p; if(id&&id!==picked()?.id&&!T.drag) choose(id);});
  svg.onkeydown=e=>{
    const by={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key], p=crowd().find(p=>p.id===e.target.dataset.p); if(!by||!p) return; e.preventDefault();
    changed(()=>{if(e.shiftKey) p.turn=wrapTurn(p.turn+(by[0]||by[1])*10); else{p.x=onSet(p.x+by[0]*.1); p.z=onSet(p.z+by[1]*.1);}});
  };
}

// ---- the chosen person ----
function paintPerson(){
  const el=$("#person"), key=document.activeElement?.closest?.("#person [data-k]")?.dataset.k;
  el.innerHTML=STAGE.list?poseList():personForm(); if(STAGE.list) findPose(); if(key) el.querySelector(`[data-k="${CSS.escape(key)}"]`)?.focus();
}
function personForm(){
  const T=STAGE, all=crowd(), p=picked();
  if(!p) return `<p class="lead">The end of this scene is free: the video model decides how the movement goes on.</p><button type="button" class="wide" data-act="stageend">${icon("person")}${T.later?"Place everyone":"Begin with where they are at the start"}</button>`;
  const thing=isThing(p), others=all.filter(o=>o!==p), fits=F.cast.filter(c=>(c.kind==="person")!==thing), who=F.cast.some(c=>c.id===p.who)?p.who:"";
  const pill=(act,id,on,name,pic="")=>`<button type="button" class="chip${pic?" who":""}" data-act="${act}" data-id="${esc(id)}" data-k="${act}${esc(id)}"${on===null?"":` aria-pressed="${on}"`}>${pic}${esc(name)}</button>`;
  const row=(name,list)=>`<span class="lab">${name}</span><div class="chips" role="group" aria-label="${name}">${list.join("")}</div>`;
  return `<div class="chips" role="group" aria-label="On the stage">${all.map((o,i)=>pill("stagepick",o.id,o===p,calledOn(o,all),`<i class="dot" style="background:${FIGURES[i%FIGURES.length]}"></i>`)).join("")}${all.length<O.most_on_stage?pill("stageadd","person",null,"Person",icon("plus"))+pill("stageadd","thing",null,"Thing",icon("plus")):""}</div>
    <button type="button" class="choice big" data-act="stageposes" data-k="pose"><span class="ex"><img src="${posePic(p.pose,poseOf(p.pose).group)}" alt=""></span><span class="txt"><small>${thing?"What it is":p.limbs?"Pose, changed":"Pose"}</small>${esc(cap(p.pose))}</span></button>
    ${thing?"":can("pose")?`<button type="button" class="wide" data-act="posephoto" data-k="posephoto">${icon("picture")}Take the pose from a photo</button><input type="file" id="posephoto" accept="${ACCEPT.image}" aria-label="A photo of somebody in the pose" hidden>`:needs("Taking a pose from a photo","the pose reader")}
    ${T.end||thing?"":`<span class="lab">What happens until the end</span><div class="acts">${O.actions.map(a=>`<button type="button" data-act="stagedo" data-id="${esc(a.name)}"><img src="${posePic(a.name,"actions")}" alt="" loading="lazy">${esc(cap(a.name))}</button>`).join("")}</div>`}
    ${fits.length?row(thing?"Which one":"Who this is",[pill("stagewho","",!who,thing?"Anything":"Anybody"),...fits.map(c=>pill("stagewho",c.id,who===c.id,nameless(c),mini(c)))]):""}
    ${thing?"":row("Looks",[...O.gazes.map(g=>pill("stagelook",g,p.gaze===g,LOOKING[g]||g)),...others.map(o=>pill("stagelook",o.id,p.gaze===o.id,"At "+calledOn(o,all)))])}
    ${thing?"":HEAD.map(([name,most,least],i)=>slide(`data-t="head${i}"`,name,p.limbs?.head?.[i]||0,least,most,1,"°")).join("")}
    ${row("Turn toward",[pill("stageturn","",null,"The camera"),...others.map(o=>pill("stageturn",o.id,null,calledOn(o,all))),all.length===2&&!all.some(isThing)?pill("stageface","",null,"Face each other"):""])}
    ${slide(`data-t="turn"`,"Turned",p.turn,-180,180,5,"°")}${slide(`data-t="tall"`,"Height",p.tall,thing?.1:.5,thing?6:2.4,.05," m")}
    <div class="tools">${T.end&&!T.later?`<button type="button" data-act="stagefree">${icon("x")}Leave the end free</button>`:""}${all.length>1||T.end?`<button type="button" data-act="stageout">${icon("trash")}Take ${esc(calledOn(p,all))} off</button>`:""}</div>`;
}
const poseList=()=>`<div class="find"><button type="button" class="quiet icon" data-act="stageposes" aria-label="Back">${icon("left")}</button><input type="search" data-t="find" value="${esc(STAGE.find)}" placeholder="Find a pose: wave, phone, work…" aria-label="Find a pose"></div><div id="poses"></div>`;
function findPose(){
  const found=O.poses.filter(x=>hasWords([x.name,x.group,x.about,...x.tags].join(" "),STAGE.find));
  $("#poses").innerHTML=poseGroups().map(([g,name])=>{const list=found.filter(x=>x.group===g);
    return list.length?`<h3>${name}</h3><div class="poses">${list.map(x=>`<button type="button" data-act="stagepose" data-id="${esc(x.name)}" aria-pressed="${x.name===picked().pose}"><img src="${posePic(x.name,g)}" alt="" loading="lazy">${esc(cap(x.name))}</button>`).join("")}</div>`:"";}).join("")
    ||`<p class="dust">There is no such pose. Take one that is close, and say the rest under “What we see”.</p>`;
}
function takePose(p,name){
  const was=isThing(p), pose=poseOf(name); p.pose=name; delete p.limbs;
  if(was!==!!pose.thing){p.who=""; p.gaze="ahead";} if(was||pose.thing) p.tall=pose.tall;  // a thing has its own size; a person stays as tall as they are
}
function stageTyped(k,v){
  if(k==="find"){STAGE.find=v; findPose();}
  else if(k.startsWith("head")) changed(()=>{const p=picked(), head=[...p.limbs?.head||[0,0,0]]; head[k[4]]=v; const {head:_,...rest}=p.limbs||{}, limbs=head.some(Boolean)?{...rest,head}:rest; if(Object.keys(limbs).length) p.limbs=limbs; else delete p.limbs;},false);
  else changed(()=>(k==="turn"||k==="tall"?picked():STAGE.s)[k]=v,false);
}
const stageActs={
  stage:b=>stageDialog(!!b.dataset.end),
  stageoff:()=>{const T=STAGE; T.s.stage=[]; T.s.stage_end=[]; T.touched=true; $("#dialog").close(); toast("The stage is empty.","undo","Undo");},
  stagetime:b=>{STAGE.end=!!b.dataset.v; STAGE.list=false; paintStage(); document.querySelector("#dialog .seg [aria-pressed=true]").focus();},
  stagepick:b=>{STAGE.who=b.dataset.id; paintStage();},
  stageadd:b=>changed(()=>{const all=crowd(), thing=b.dataset.id==="thing", free=F.cast.find(c=>(c.kind==="person")!==thing&&c.kind!=="place"&&STAGE.s.cast.includes(c.id)&&all.every(p=>p.who!==c.id)), n=newcomer(free?.id||"",thing?O.poses.find(p=>p.thing).name:"stand",all);
    if(thing){const {thing:[,deep],tall}=poseOf(n.pose); n.x=0; n.z=onSet(Math.min(...all.map(p=>p.z),0)-tall*deep/2-.6);}  // behind everyone, so that it hides nobody
    all.push(n); STAGE.who=n.id; const last=STAGE.s.stage_end; if(!STAGE.end&&last.length&&last.length<O.most_on_stage&&last.every(p=>p.id!==n.id)) last.push({...n});}),
  stageposes:()=>{STAGE.list=!STAGE.list; STAGE.find=""; paintPerson(); $(STAGE.list?"#person [type=search]":"#person [data-k=pose]").focus();},
  stagepose:b=>{STAGE.list=false; changed(()=>takePose(picked(),b.dataset.id)); $("#person [data-k=pose]").focus();},
  grip:b=>{STAGE.grip=b.dataset.id; paintGrips();},
  gripnear:b=>{const T=STAGE; if(T.hold||!T.grip) return; const h=Object.assign(hold(T.grip),{near:+b.dataset.v}); pullTo(h); letGrip(h);},
  gripsoff:()=>changed(()=>{delete picked().limbs;}),
  posephoto:()=>$("#posephoto").click(),
  stagewho:b=>changed(()=>{const id=b.dataset.id, me=picked().id; for(const o of [...STAGE.s.stage,...STAGE.s.stage_end]) if(o.id===me) o.who=id; else if(id&&o.who===id) o.who="";}),
  stagelook:b=>changed(()=>picked().gaze=b.dataset.id),
  stageturn:b=>{const p=picked(), o=crowd().find(o=>o.id===b.dataset.id), to=o?[o.x,o.z]:seenNow()?.camera.at; if(to) changed(()=>p.turn=toward(p,...to));},
  stageface:()=>changed(()=>{const [a,b]=crowd(); a.turn=toward(a,b.x,b.z); b.turn=toward(b,a.x,a.z); a.gaze=b.id; b.gaze=a.id;}),
  stagedo:b=>changed(()=>{ // sets both moments; the way is told from the person: to the left, ahead, turned
    const T=STAGE, p=picked(), a=O.actions.find(a=>a.name===b.dataset.id), [aside,ahead,turn]=a.path, r=p.turn*Math.PI/180; p.pose=a.from; delete p.limbs;
    if(!T.s.stage_end.length) T.s.stage_end=structuredClone(T.s.stage); let e=T.s.stage_end.find(o=>o.id===p.id); if(!e) T.s.stage_end.push(e={});
    delete e.limbs; Object.assign(e,p,{pose:a.to,x:onSet(p.x+aside*Math.cos(r)+ahead*Math.sin(r)),z:onSet(p.z-aside*Math.sin(r)+ahead*Math.cos(r)),turn:wrapTurn(p.turn+turn),gaze:turn?"ahead":p.gaze}); T.end=true;}),
  stageend:()=>changed(()=>{const T=STAGE, last=T.later?F.scenes[F.scenes.findIndex(s=>s.id===T.from)-1]:T.s, from=T.later&&last.stage_end.length?last.stage_end:last.stage;
    T.s.stage_end=from.length?structuredClone(from):everyone(T.s); T.who=T.s.stage_end[0].id;}),
  stagefree:()=>changed(()=>STAGE.s.stage_end=[]),
  stageout:()=>changed(()=>{const T=STAGE, {id}=picked(); for(const k of T.end?["stage_end"]:["stage","stage_end"]){T.s[k]=T.s[k].filter(p=>p.id!==id); T.s[k].forEach(p=>{if(p.gaze===id) p.gaze="ahead";});} T.who=crowd()[0]?.id||"";}),
};
