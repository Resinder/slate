"use strict";
// The timeline: clips as long as they last, moved, trimmed, split and copied by mouse, touch or keyboard. It changes F.scenes; film.py keeps the takes.
let zoom=0, pps=60;                                         // zoom: chosen pixels for a second, 0: as it fits but never tiny, -1: the whole film; pps: the pixels in use
let grab=null, pressed=0, swallow=false;                    // what the pointer holds; swallow: this click ended a drag
let clipped=null;                                           // the clipboard: {fid, list}
const also=new Set();                                       // the clips selected together with sel
const held=()=>F.scenes.filter(s=>s.id===sel||also.has(s.id)).map(s=>s.id);
const TIMELINE=`<div id="tools" role="toolbar" aria-label="Editing"></div><div id="time"><div id="lanes"><div id="ruler" role="slider" tabindex="0" aria-label="Play head" aria-valuemin="0"></div><div id="tracks"></div><div id="mark" hidden></div><div id="head"><i></i></div></div><div id="adds"></div></div><div id="menu" popover role="menu" aria-label="Clip"></div>`;
const clipName=(i,s)=>F.mode==="edit"?`Clip ${i+1}`:`Scene ${i+1}`;
const lengthOf=sec=>sec<10?sec.toFixed(1)+"s":clock(sec);
const MIX=[.2,3];                                           // the shortest and the longest transition
const chained=(s,i)=>i>0&&s.continues&&!!plays(s)&&!current(s).source;  // it starts from the last picture of the clip before

// ---------------- painting ----------------
function moreTools(b){ // on a phone: the tools that do not stand in front, by name
  const run=busy(), n=held().length||+!!heldTone(), item=(act,pic,name,off=false,more="")=>actsItem(act,pic,name,"",more+(off?" disabled":""));
  fillActs(b,item("redo","redo","Redo",run||!future.length)+item("cutto","cutbefore","Cut away what is before",run,` data-v="0"`)+item("cutto","cutafter","Cut away what is after",run,` data-v="1"`)+item("freeze","freeze","Freeze the picture",run)+item("copy","copy","Duplicate",run||!n)+item("addtext","text","Words on the clip",run)+(F.sounds.length?item("follow","follow",`Sounds move with their clips: ${follows?"on":"off"}`):"")
    +item("zoomby","plus","Zoom in",false,` data-v="1.4"`)+item("zoomby","minus","Zoom out",false,` data-v="0.7"`)+item("fit","frame","Show the whole film")+(document.fullscreenEnabled?item("full","full","Full screen"):"")+item("pick","scenes",`Settings of the ${F.mode==="edit"?"project":F.mode==="ad"?"ad":"film"}`));
}
function paintTools(){
  const play=`<span class="center"><button class="icon" data-act="roll" data-k="broll" title="Play from the play head (Space)" aria-label="${rolling?"Pause":"Play"}">${icon(rolling?"pause":"play")}</button><span id="now"></span></span>`;
  const run=busy(), t=heldTone(), n=held().length||+!!t, many=n>1?`<span class="dust small many">${n} selected</span>`:"";
  if(slim.matches){
    const front=(act,pic,name,off,more="")=>`<button class="quiet front" data-act="${act}" data-k="b${act}"${off?" disabled":""}${more}>${icon(pic)}<span>${name}</span></button>`;
    put($("#tools"),play+many+front("undo","undo","Undo",run||!past.length)+front("split","split","Split",run)+front("drop","trash","Delete",run||!n)+front("moretools","more","Tools",false,` popovertarget="deeds" aria-haspopup="menu"`)); return follow();
  }
  const b=(act,pic,name,key="",off=false,more="")=>`<button class="quiet icon" data-act="${act}" data-k="b${act}${more.replace(/\W/g,"")}" title="${name}${key?` (${keysHere(key)})`:""}" aria-label="${name}"${off?" disabled":""}${more}>${icon(pic)}</button>`;
  put($("#tools"),`<button class="quiet whole" data-act="pick" data-id="" data-k="whole" aria-pressed="${!sel&&!t}" title="Settings of the whole film">${icon("scenes")}<span>${F.mode==="edit"?"Project":F.mode==="ad"?"Ad":"Film"}</span></button><i></i>
    ${b("undo","undo","Undo","Ctrl+Z",run||!past.length)}${b("redo","redo","Redo","Ctrl+Y",run||!future.length)}<i></i>
    ${b("cutto","cutbefore","Cut away everything before the play head","Q",run,` data-v="0"`)}${b("split","split","Split at the play head","S",run)}${b("cutto","cutafter","Cut away everything after the play head","W",run,` data-v="1"`)}${b("freeze","freeze","Freeze the picture at the play head","H",run)}${b("copy","copy","Duplicate","Ctrl+D",run||!n)}${b("drop","trash","Delete","Del",run||!n)}<i></i>${b("addtext","text","Words on the clip at the play head","T",run)}${F.sounds.length?followButton():""}
    ${play}
    <span class="end">${many}${b("zoomby","minus","Zoom out","−",false,` data-v="0.7"`)}<button class="quiet fit" data-act="fit" data-k="bfit" title="Show the whole film">Fit</button>${b("zoomby","plus","Zoom in","+",false,` data-v="1.4"`)}${document.fullscreenEnabled?b("full","full","Full screen","F"):""}${b("shortcuts","help","Keys","?")}</span>`);
}
const stamp=t=>`${Math.floor(t/60)}:${(t%60<10?"0":"")+(Math.floor(t%60*10+1e-6)/10).toFixed(1)}`;
function paintRuler(){
  const all=planned(), step=[.5,1,2,5,10,15,30,60,120,300,600].find(x=>x*pps>=64)||1200; let h="";
  for(let t=0;t<=all+.01;t+=step) h+=`<span style="left:${t*pps}px">${step<1?stamp(t):clock(t)}</span>`;
  for(const n of todo()){const t=noteAt(n); if(t!=null) h+=`<i class="pin" style="left:${t*pps}px"></i>`;}
  put($("#ruler"),h); $("#ruler").setAttribute("aria-valuemax",all.toFixed(1));
}
function paintStrip(){
  const box=$("#lanes"); if(!box||grab?.on||onBoard()) return; const written=F.scenes.some(s=>s.text);
  const run=busy(), st=F.settings, all=planned(), edit=F.mode==="edit", wide=$("#time").clientWidth, fits=(wide-(edit?250:170))/all;
  pps=zoom>0?zoom:Math.max(zoom?1:edit&&wide>600?14:26,Math.min(120,fits)); box.style.setProperty("--z",pps); box.style.setProperty("--all",Math.max(all,tonesEnd())); box.style.setProperty("--film",all);
  const words=(s,i)=>says(s), lane=(cls,act,k,s,text,title,label,on)=>`<button class="say${cls}${on?" on":""}" data-act="${act}" data-id="${s.id}" data-k="${k}${s.id}" title="${title}"${text?"":` aria-label="${label}"`}>${text?`<span class="sr">${label}: </span>${text}`:""}</button>`;
  put($("#tracks"),`<div class="lane">`+F.scenes.map((s,i)=>{
    const t=plays(s), p=thumb(s), said=words(s), n=i+1, now=run&&F.job?.scene===s.id, fx=s.enter&&!s.continues;
    const link=i?`<button class="link${s.broken?" broken":""}${fx?" fx":""}" data-act="link" data-id="${s.id}" data-k="l${s.id}"${joint(s)?` aria-haspopup="dialog"`:` aria-pressed="${s.continues}"`}${run?" disabled":""}
      title="${joint(s)?(s.enter?`Starts with: ${s.enter}`:"A cut")+". Click to choose a transition.":s.broken?`${clipName(i-1)} has changed since: this one no longer starts where it ends. Make a new take to repair it.`:s.continues?"One continuous shot with the clip before. Click to cut instead.":s.enter?`Starts with: ${s.enter}. Click to continue the shot before without a cut.`:"A cut. Click to continue the shot before without a cut."}" aria-label="${joint(s)?`Transition to ${clipName(i).toLowerCase()}`:`${clipName(i)} continues the one before`}">${fx||joint(s)?icon(fx?"mix":"cut"):LINK(s.continues)}</button>`:"";
    const wave=t?.sound&&!s.mute?`<img class="wave" src="/wave/${encodeURIComponent(t.sound)}" alt="" draggable="false">`:"";
    return `<div class="col${s.id===sel||also.has(s.id)?" held":""}" data-id="${s.id}" style="--sec:${span(s,i)};--in:${t?first(t,i):0};--full:${t?t.sec:0};--mix:${mixOf(s,i)}${i&&thumb(F.scenes[i-1])?`;--was:url('${url(thumb(F.scenes[i-1]))}')`:""}">${link}${run?"":plusAt(i)+(i===F.scenes.length-1?plusAt(n,true):"")}<button class="shot ${s.state}${now?" busy":""}${p?"":" plain"}" data-act="clip" data-id="${s.id}" data-k="${s.id}" aria-current="${s.id===sel}"${p?` style="--pic:url('${url(p)}')"`:""}><span class="sr">${clipName(i)}: ${esc((s.visual||(s.photo?"photo":t?"video":"empty")).slice(0,80))}${["",secs(span(s,i)),flag(s).replace(/<[^>]+>/g,"")].filter((x,n)=>!n||x).join(", ")}</span>
      ${p?"":`<span class="txt" aria-hidden="true">${esc(s.visual)||(edit?"Empty":"Empty scene")}</span>`}${i?`<i class="blend"></i>`:""}${wave}<span class="no" aria-hidden="true">${n}</span><span class="meta" aria-hidden="true"><span>${lengthOf(span(s,i))}</span>${flag(s)}</span></button>${run?"":`${chained(s,i)&&!ends(t)[0]?"":`<i class="edge" data-edge="0"></i>`}<i class="edge" data-edge="1"></i>${mixOf(s,i)*pps>=26?`<i class="edge" data-edge="2" title="Pull to make the transition longer or shorter"></i>`:""}`}${written?lane(" put","title","i",s,esc(s.text),esc(s.text)||"Put words on this clip",`Words on the picture of ${clipName(i).toLowerCase()}`,!!s.text):""}${st.narrate?lane("","words","w",s,said?s.recording?speaker(s)+esc(said):linesOf(s).map(x=>speaker(x)+esc(x.narration)).join(" "):"",esc(said)||"Add words to this clip",`Words of ${clipName(i).toLowerCase()}`,!!said):""}${st.sfx?lane(" fx","hears","h",s,esc(heard(s)),esc(heard(s)),`Sound effects of ${clipName(i).toLowerCase()}`):""}</div>`;
  }).join("")+`</div>${tonesHtml()}<button class="score${st.music?"":" off"}" data-act="panel" data-v="music" data-k="score"${st.music&&F.music?` style="--pic:url('/wave/${encodeURIComponent(F.music.wav)}');--long:${F.music.sec}"`:""}><span>${icon("music")}${st.music?esc(F.song||st.musicstyle||"Music from the scenes' moods"):edit?noMouse?"Add a song":"Drop a song here":"No music"}</span></button>`);
  put($("#adds"),run?"":edit?`<button class="add" data-act="addfiles" data-k="addfiles">${icon("upload")}Files</button><button class="add" data-act="fromwork" data-k="fromwork">${icon("work")}Your work</button><button class="add" data-act="add" data-k="add">${icon("spark")}AI scene</button>`
    :`<button class="add" data-act="add" data-k="add">${icon("plus")}Scene</button><button class="add" data-act="addfiles" data-k="addfiles">${icon("upload")}Files</button>`);
  T=Math.min(T,all); paintRuler(); paintTools(); follow();
}
function follow(into){ // the play head and the clock
  const h=$("#head"); if(!h) return; const x=T*pps, box=$("#time"), at=x-box.scrollLeft; h.style.transform=`translateX(${x}px)`;
  const r=$("#ruler"), now=`${stamp(T)} / ${stamp(planned())}`; r.setAttribute("aria-valuenow",T.toFixed(2)); r.setAttribute("aria-valuetext",stamp(T)); const n=$("#now"); if(n&&n.textContent!==now) n.textContent=now;
  if(into&&(at<0||at>box.clientWidth-24)) box.scrollLeft=rolling||at<0?x-24:x-box.clientWidth+40;
}
function zoomTo(z,x){ // the time under the pointer, or the play head, stays where it is
  const box=$("#time"), left=box.getBoundingClientRect().left, at=x===undefined?T*pps-box.scrollLeft:x-left, t=x===undefined?T:(at+box.scrollLeft)/pps;
  zoom=Math.max(Math.min(26,(box.clientWidth-40)/planned()),Math.min(400,z)); paintStrip(); box.scrollLeft=t*pps-Math.max(0,Math.min(box.clientWidth-40,at));
}
const slot=x=>{const t=(x-$("#lanes").getBoundingClientRect().left)/pps, at=starts(); return F.scenes.filter((s,i)=>at[i]+span(s,i)/2<t).length;};  // the gap between two clips nearest to the pointer
function mark(n,t){const m=$("#mark"); if(!m) return; m.hidden=n<0; if(n>=0) m.style.left=(t??starts()[n]??planned())*pps+"px";}  // before clip n, or at second t

// ---------------- changing ----------------
const cap2=x=>Math.round(x*100)/100;
function paced(s,x){s.seconds=s.photo?Math.max(KEEP,Math.min(60,cap2(x))):Math.max(2,Math.min(30,Math.round(x))); if(s.photo&&s.state==="ok") s.state="stale";}  // the length of a photo, or of a scene without a take
function setEnds(s,a,b){ // leave out a seconds at the start and b at the end, in whole pictures; at least KEEP seconds stay
  const t=current(s), fps=t.fps||32, most=Math.floor((t.sec-KEEP)*fps+1e-6), whole=x=>Math.max(0,Math.round(x*fps)); a=whole(a); b=whole(b); if(a+b>most) return false;
  if(a||b) t.trim=[a/fps,b/fps]; else delete t.trim; return true;
}
const footage=s=>s.photo?null:plays(s);                    // what can only be cut shorter; a photo lasts as long as it is told to
const twinOf=s=>({...structuredClone(s),id:newId(),like:s.like||s.id});  // the server copies the takes of the scene it is like
const short=()=>toast("At least half a second of a clip has to stay.");
function cutTo(n){ // the clip under the play head begins (0) or ends (1) there
  if(heldTone()) return cutTone(n);
  const i=clipAt(T), s=F.scenes[i], at=starts()[i], o=T-at, t=footage(s); if(busy()) return;
  if(!n&&chained(s,i)&&!ends(t)[0]) return toast("This clip goes on from the last picture of the one before. Cut the link between them first.");
  if((n?o:span(s,i)-o)<(t||s.photo?KEEP:2)-.01) return t||s.photo?short():toast("A scene that is not rendered yet lasts at least 2 seconds.");
  if(!n&&o<.02) return;
  change(()=>{if(!t) paced(s,n?o:span(s,i)-o); else{const [a,b]=ends(t); n?setEnds(s,a,t.sec-first(t,i)-o):setEnds(s,a+o,b);}}); seek(n?at+span(s,i):at);
}
function split(){
  if(heldTone()) return splitTone();
  const i=clipAt(T), s=F.scenes[i], o=T-starts()[i], t=footage(s), long=span(s,i); if(busy()) return;
  if(!t&&!s.photo) return toast("Render this scene first, then it can be split.");
  if(o<KEEP-.01||long-o<KEEP-.01) return short();
  const b=twinOf(s); Object.assign(b,{continues:false,enter:"",narration:"",replies:[],recording:false,line:null});
  if(t){ // no picture is lost or shown twice: the join leaves the first one of the second part out
    const fps=t.fps||32, x=Math.round((first(t,i)+o)*fps)/fps, [a,e]=ends(t), was=t.trim;
    if(!setEnds(s,a,t.sec-x)||!setEnds(b,x-1/fps,e)){if(was) t.trim=was; else delete t.trim; return short();}
    const now=t.trim; if(was) t.trim=was; else delete t.trim; change(()=>{t.trim=now; F.scenes.splice(i+1,0,b); sel=b.id; also.clear();});
  }else change(()=>{paced(s,o); paced(b,long-o); F.scenes.splice(i+1,0,b); sel=b.id; also.clear();});  // shortcut: the camera move starts again in the second part, until moves can run over several clips
}
async function freeze(){ // the picture under the play head stands still for 2 seconds, then the clip goes on; close to an end of the clip it goes before or after it
  const i=clipAt(T), s=F.scenes[i], t=footage(s), o=T-starts()[i], long=span(s,i), {fid}=F, many=F.scenes.length; if(busy()) return;
  if(s.photo) return toast("A photo stands still already. Pull its edge to make it last longer.");
  if(!t) return toast("Render this scene first, then its picture can be frozen.");
  if(rolling) roll(false); const frame=Math.min(first(t,i)+o,t.sec-ends(t)[1]-1/(t.fps||32)); let n=o<long/2?i:i+1;
  if(o>=KEEP&&long-o>=KEEP){tone=null; split(); if(F.scenes.length>many) n=i+1;}
  const cut=F.scenes.length>many; await upload([{of:s.id,frame,name:F.title}],"picture","",n); if(!cut||page!=="film"||F.fid!==fid) return;
  if(F.scenes.length===many+2){past.pop(); paintTools();} else if(F.scenes.length===many+1){undo(); future.pop(); paintTools();}  // one step to undo; without the picture the clip is whole again
}
function place(ids,n){ // the clips go to the gap before clip n
  const is=s=>ids.includes(s.id), list=[...F.scenes.slice(0,n).filter(s=>!is(s)),...F.scenes.filter(is),...F.scenes.slice(n).filter(s=>!is(s))];
  if(list.every((s,i)=>s===F.scenes[i])) return; change(()=>{F.scenes=list;}); if(sel) T=starts()[F.scenes.findIndex(s=>s.id===sel)]; paintStrip(); if(onFilm()) show(); else if(onBoard()) showCard(ids[0]);
}
const half=x=>{const n=Math.round(x*2)/2; return Math.abs(n-x)*pps<6?n:Math.round(x*10)/10;};  // it sticks at half seconds
function overlap(n,want,slides){ // clip n over the one before it: {n, sec: of the transition, cut: seconds that leave the end of the one before}; null: there is no room
  const a=F.scenes[n-1], b=F.scenes[n], now=mixOf(b,n), t=footage(a), cuts=slides&&(t||a.photo), most=Math.min(MIX[1],span(b,n)-.1,cuts?now+span(a,n-1)-KEEP:MIX[1]);
  if(most<MIX[0]) return null; const sec=want<MIX[0]?0:Math.min(most,want); return {n,sec,cut:cuts?Math.max(sec-now,t?-ends(t)[1]:-60):0};
}
function layOver(m){ // shows it while the clip is in the hand
  document.querySelectorAll("#tracks .col").forEach((c,i)=>{const s=F.scenes[i], sec=span(s,i)-(m&&i===m.n-1?m.cut:0); c.style.setProperty("--sec",sec); c.querySelector(".meta span").textContent=lengthOf(sec); c.style.setProperty("--mix",m?.n===i?m.sec:mixOf(s,i)); c.classList.toggle("sliding",m?.n===i);
    if(m?.n===i) c.dataset.mix=m.sec?`${cap(s.enter||"dissolve")} ${m.sec.toFixed(1)} s`:"A cut";});
}
function blend(m){
  const a=F.scenes[m.n-1], b=F.scenes[m.n]; if(m.sec===mixOf(b,m.n)) return;
  change(()=>{const t=footage(a); if(m.cut){if(t) setEnds(a,ends(t)[0],ends(t)[1]+m.cut); else paced(a,span(a,m.n-1)-m.cut);} if(m.sec){b.enter||="dissolve"; b.enter_sec=cap2(m.sec);} else b.enter=""; sel=b.id; also.clear(); side="move"; if(F.mode==="edit") watching=true;});
  T=starts()[m.n]+m.sec/2; if(onFilm()) seek(T); else follow(true);  // the middle of it is on show
}
function shift(by){if(heldTone()) return nudgeTone(by); const ids=held(), at=ids.map(id=>F.scenes.findIndex(s=>s.id===id)); if(!ids.length||busy()) return; const n=by<0?Math.min(...at)-1:Math.max(...at)+2; if(n>=0&&n<=F.scenes.length) place(ids,n);}
function insert(list,n){change(()=>{F.scenes.splice(n,0,...list); also.clear(); if(list.length>1) list.forEach(s=>also.add(s.id)); sel=list[0].id;}); if(onBoard()){T=starts()[n]; showCard(sel);} else seek(starts()[n]);}
const copies=()=>held().map(id=>JSON.stringify(F.scenes.find(s=>s.id===id)));
function take2(){const list=copies(); if(!list.length) return false; clipped={fid:F.fid,list}; return true;}
function paste(){
  if(!clipped||busy()) return; if(clipped.fid!==F.fid) return toast("Clips can only be pasted in the film they come from.");
  const ids=held(), at=starts(), n=ids.length?F.scenes.findIndex(s=>s.id===ids.at(-1))+1:F.scenes.filter((s,i)=>at[i]+span(s,i)/2<T).length; insert(clipped.list.map(x=>twinOf(JSON.parse(x))),n);
}
function duplicate(){if(heldTone()) return copyTone(); const list=copies(); if(list.length&&!busy()) insert(list.map(x=>twinOf(JSON.parse(x))),F.scenes.findIndex(s=>s.id===held().at(-1))+1);}
function discard(quietly){
  if(heldTone()) return dropTone();
  const ids=held(), i=F.scenes.findIndex(s=>ids.includes(s.id)), name=clipName(i); if(!ids.length||busy()) return;
  change(()=>{F.scenes=F.scenes.filter(s=>!ids.includes(s.id)); if(!F.scenes.length) F.scenes.push(blankScene({})); also.clear(); sel=F.scenes[Math.min(i,F.scenes.length-1)].id;});
  seekTo(sel); if(!quietly) toast(ids.length>1?`${ids.length} clips are deleted.`:`${name} is deleted.`,"undo","Undo");
}
const seekTo=id=>{const i=F.scenes.findIndex(s=>s.id===id); if(i>=0) T=starts()[i]; if(onFilm()) seek(T); else follow(true);};
const allClips=()=>{F.scenes.forEach(s=>also.add(s.id)); sel||=F.scenes[0].id; if(F.mode==="edit") watching=true; paint(); paintFields();};

// ---------------- the user's files ----------------
const behind=()=>gapNow()??(held().length?F.scenes.findIndex(s=>s.id===held().at(-1))+1:F.scenes.length);
async function addClips(files,n,to){ // pictures and videos become clips at this place; the first sound becomes the music when there is none, the others lie at the play head. to: "music", or the second where the sounds go
  if(page!=="film") return startEdit(files); n??=behind();
  const seen=files.filter(f=>!isSound(f)), heard=files.filter(isSound); if(busy()) return;
  if(seen.length) await upload(seen,"picture","",n); if(!heard.length||page!=="film") return;
  if(to==="music"||to===undefined&&!(F.settings.music&&F.music)){await upload([heard.shift()],"music"); to=undefined;} if(heard.length&&page==="film") await layTones(heard,to);
}

// ---------------- pointer ----------------
const catching=(t,spots)=>{const n=spots.reduce((a,b)=>Math.abs(b-t)<Math.abs(a-t)?b:a); return Math.abs(n-t)*pps<6?n:t;}, toneEnds=()=>F.sounds.flatMap(x=>[x.at,x.at+x.len]);
const scrub=e=>seek(catching((e.clientX-$("#lanes").getBoundingClientRect().left)/pps,[0,...starts(),planned(),...toneEnds()]));  // the play head catches at the cuts
const finger=e=>e.pointerType==="touch";
const place2=e=>e.target.closest?.(".score:not([data-act=addtones])")?"music":e.target.closest?.(".tones,[data-act=addtones]")?Math.max(0,(e.clientX-$("#lanes").getBoundingClientRect().left)/pps):F.settings.music&&F.music&&e.target.closest?.("#lanes")?Math.max(0,(e.clientX-$("#lanes").getBoundingClientRect().left)/pps):undefined;  // where a dropped sound goes
document.addEventListener("pointerdown",e=>{
  const at=s=>e.target.closest?.(s); if(page!=="film"||e.button||grab) return; swallow=false;
  if(at("#ruler,#head i")){grab={kind:"seek",on:false,was:rolling}; if(rolling) roll(false); $("#ruler").focus({preventScroll:true}); e.preventDefault(); return scrub(e);}
  const bit=at("#tracks .bit"); if(bit) return grabTone(e,bit);
  const col=at("#tracks .col"), id=col?.dataset.id; if(!col||busy()) return;
  const edge=at(".edge"), i=F.scenes.findIndex(s=>s.id===id), s=F.scenes[i];
  if(edge?.dataset.edge==="2"){e.preventDefault(); grab={kind:"mix",n:i,x:e.clientX,was:mixOf(s,i)};}
  else if(edge){e.preventDefault(); const n=+edge.dataset.edge, t=footage(s); grab={kind:"edge",id,n,col,x:e.clientX,cut:[...ends(t)],sec:span(s,i),at:starts()[i]+(n?span(s,i):0)};}
  else if(at(".shot")){grab={kind:"move",id,shot:at(".shot"),x:e.clientX,y:e.clientY,from:e.clientX-$("#lanes").getBoundingClientRect().left,high:e.clientY}; if(finger(e)) pressed=setTimeout(()=>{if(grab?.kind==="move") lift(grab.x,grab.y);},350);}
});
function lift(x,y){ // the clip is in the hand now
  const g=grab, many=also.has(g.id)?held():[g.id]; g.on=true; g.ids=many; if(rolling) roll(false);
  g.ghost=g.shot.cloneNode(true); g.ghost.removeAttribute("data-k"); g.ghost.className+=" ghost"; g.ghost.style.width=Math.min(150,g.shot.offsetWidth)+"px"; if(many.length>1) g.ghost.dataset.many=many.length;
  $("#strip").append(g.ghost); carryTo(x,y);
  const slide=()=>{if(grab!==g) return; const b=$("#time"), r=b.getBoundingClientRect(), v=g.x<r.left+36?-1:g.x>r.right-36?1:0; if(v){b.scrollLeft+=v*9; carryTo(g.x,g.y);} requestAnimationFrame(slide);}; slide();
}
function carryTo(x,y){const g=grab; g.x=x; g.y=y; g.ghost.style.transform=`translate(${x-24}px,${y-34}px)`; g.to=slot(x); g.over=slid(g); layOver(g.over); g.ghost.hidden=!!g.over; mark(g.over?-1:g.to);
  document.querySelectorAll("#tracks .col").forEach(c=>c.classList.toggle("lifted",!g.over&&g.ids.includes(c.dataset.id)));}
function slid(g){ // a clip that does not reach another place lies over its neighbour: that makes a transition, and sliding it back takes it away
  const i=F.scenes.findIndex(s=>s.id===g.id), by=(g.x-$("#lanes").getBoundingClientRect().left-g.from)/pps, able=n=>F.scenes[n]&&n>0&&!F.scenes[n].continues, has=n=>able(n)&&mixOf(F.scenes[n],n);
  if(g.ids.length>1||g.to!==i&&g.to!==i+1||Math.abs(g.y-g.high)>70||Math.abs(by)*pps<6) return null;
  const n=by<0?(able(i)?i:has(i+1)&&i+1):(has(i)?i:able(i+1)&&i+1); return n?overlap(n,half(mixOf(F.scenes[n],n)+(n===i?-by:by)),true):null;
}
function pullMix(e){const g=grab; if(!g.on){if(Math.abs(e.clientX-g.x)<3) return; g.on=true; if(rolling) roll(false);} g.over=overlap(g.n,Math.max(MIX[0],half(g.was+(e.clientX-g.x)/pps)),false); layOver(g.over);}
function pull(e){ // an edge
  const g=grab, i=F.scenes.findIndex(s=>s.id===g.id), s=F.scenes[i]; let d=(e.clientX-g.x)/pps;
  if(!g.on){if(Math.abs(e.clientX-g.x)<3) return; if(rolling) roll(false); snap(); g.on=true; g.stood=anchors(); g.before=T; ahead=true; watching=true; g.col.classList.add("pulled"); paintView();}
  const held=catching(g.at+d,g.n?[g.before,...toneEnds()]:[g.before]); held===g.at+d?mark(-1):mark(0,held); d=held-g.at;  // it catches on the play head, and its end where a sound begins or ends
  const t=footage(s); if(!t) paced(s,g.sec+(g.n?d:-d)); else{const fps=t.fps||32, c=[...g.cut], most=Math.floor((t.sec-KEEP-c[1-g.n])*fps+1e-6)/fps; c[g.n]=Math.max(0,Math.min(most,c[g.n]+(g.n?-d:d))); setEnds(s,...c);}
  const now=span(s,i), k=plays(s); g.col.style.setProperty("--sec",now); if(k) g.col.style.setProperty("--in",first(k,i)); if(!g.n) g.col.style.marginLeft=(g.sec-now)*pps+"px";
  g.col.querySelector(".meta span").textContent=now.toFixed(1)+"s"; show(starts()[i]+(g.n?now-.03:0));
}
function unmoved(){ // a drag that was broken off: back to how it was before
  if(past.at(-1)===asnow()){past.pop(); ahead=pending||!!saving; paintStrip();} else{undo(); future.pop();} paintTools();  // it can end before anything has moved
}
function letGo(cancel){
  const g=grab; clearTimeout(pressed); grab=null; if(!g?.on) return; swallow=true; setTimeout(()=>{swallow=false;}); mark(-1);
  if(g.kind==="move"||g.kind==="mix"){g.ghost?.remove(); $("#tracks")._html=null; paintStrip(); if(!cancel) g.over?blend(g.over):g.ids&&place(g.ids,g.to); return;}
  if(g.kind==="tone") return layDown(g,cancel); if(g.kind!=="edge") return;
  $("#tracks")._html=null; if(cancel) return unmoved(); carryTones(g.stood); sel=g.id; also.clear(); if(F.mode!=="edit") watching=true; paint(); paintFields(); dirty(); if(onFilm()) show();
}
document.addEventListener("pointermove",e=>{
  const g=grab; if(!g) return; if(g.kind==="seek") return scrub(e); if(g.kind==="mix") return pullMix(e);
  if(g.kind==="tone") return pullTone(e); if(g.kind==="edge") return pull(e); if(g.on) return carryTo(e.clientX,e.clientY);
  if(Math.hypot(e.clientX-g.x,e.clientY-g.y)>(finger(e)?9:5)){if(finger(e)) letGo(true); else lift(e.clientX,e.clientY);}  // a finger that moves at once scrolls
});
document.addEventListener("pointerup",()=>letGo()); document.addEventListener("pointercancel",()=>letGo(true));
document.addEventListener("touchmove",e=>{if(grab?.on) e.preventDefault();},{passive:false});
document.addEventListener("click",e=>{if(swallow&&e.target.closest?.("#strip")){e.stopPropagation(); e.preventDefault();} swallow=false;},true);
document.addEventListener("click",e=>{if(e.target.matches?.("#time,#lanes,#tracks,.lane,.tones")&&(sel||heldTone())) pick(null);});  // beside the clips
document.addEventListener("wheel",e=>{const box=e.target.closest?.("#time"); if(!box||!(e.ctrlKey||e.metaKey)) return; e.preventDefault(); zoomTo(pps*Math.exp(-e.deltaY*.002),e.clientX);},{passive:false});
addEventListener("resize",()=>{if(page==="film"&&F) paintStrip();});
document.addEventListener("contextmenu",e=>{
  const hit=e.target.closest?.("#tracks :is(.shot,.tone)"); if(!hit) return; e.preventDefault(); if(busy()||grab?.on) return; letGo(true);
  const r=hit.getBoundingClientRect(), sound=hit.matches(".tone"); if(sound) toneActs.tone(hit); else if(!held().includes(hit.dataset.id)) pick(hit.dataset.id);
  const m=$("#menu"), item=(act,name,key,off,more="")=>`<button role="menuitem" class="quiet" data-act="${act}"${more}${off?" disabled":""}><span>${name}</span><kbd>${keysHere(key)}</kbd></button>`, i=F.scenes.findIndex(s=>s.id===sel);
  m.innerHTML=item("split","Split at the play head","S")+(sound?item("cutto","Cut away what is before","Q",false,` data-v="0"`)+item("cutto","Cut away what is after","W",false,` data-v="1"`)+item("copy","Duplicate","Ctrl+D")+item("left","A little earlier","Ctrl+←")+item("right","A little later","Ctrl+→"):item("freeze","Freeze the picture","H")+item("copy","Duplicate","Ctrl+D")+item("clipcopy","Copy","Ctrl+C")+item("clipcut","Cut","Ctrl+X")+item("clippaste","Paste after it","Ctrl+V",!clipped)+item("left","Move earlier","Ctrl+←",!i)+item("right","Move later","Ctrl+→",i===F.scenes.length-1))+item("drop","Delete","Del");
  m.setAttribute("aria-label",sound?"Sound":"Clip"); m.showPopover(); const x=e.clientX||r.left+20, y=e.clientY||r.top+20; m.style.left=Math.min(x,innerWidth-m.offsetWidth-8)+"px"; m.style.top=Math.min(y,innerHeight-m.offsetHeight-8)+"px"; m.querySelector("button:enabled").focus();
});
document.addEventListener("click",e=>{if(e.target.closest?.("#menu [data-act]")) $("#menu")?.hidePopover();});

// ---------------- keys ----------------
const HELP=[["Space","Play, pause"],["← →","One picture back, forward; with Shift one second"],["↑ ↓","To the cut before, after"],["Home End","To the start, the end"],["J K L","Play backwards, stop, play; J or L again is faster"],["S","Split at the play head"],["Q W","Cut away what is before, after the play head"],["H","Freeze the picture at the play head for 2 seconds"],["T","Words on the clip at the play head"],["Del","Delete the selected clips or sound"],["Ctrl+C X V","Copy, cut, paste"],["Ctrl+D","Duplicate"],["Ctrl+A","Select all clips"],["Ctrl+← →","Move the selected clips or sound"],["Alt+← →","On the storyboard: move the scenes; the arrows alone go from card to card"],["Ctrl+Z Y","Undo, redo"],["+ −","Zoom; also Ctrl with the wheel"],["F","Full screen"],["Ctrl+K","Search everything, also in this film"]];
function keyHelp(){const d=$("#dialog"); d.className="keylist"; d.onclose=()=>{d.className="";}; d._html=null;
  d.innerHTML=`<h2>Keys and gestures</h2><p class="dust">Drag a clip to move it, pull its edges to trim it. Slide it a little over the clip beside it and the two blend; slide it back for a cut. ${keysHere("Ctrl")} or Shift and a click selects several. Drop files where they should go. With a sound selected, S, Q and W cut the sound instead of the clip; pull its end and it goes on, pull its line to make it louder or softer, and its corners to fade it.</p><dl>${HELP.map(([k,v])=>`<div><dt>${k.split(" ").map(x=>`<kbd>${keysHere(x)}</kbd>`).join(" ")}</dt><dd>${keysHere(v)}</dd></div>`).join("")}</dl><form method="dialog" class="end"><button class="primary">Close</button></form>`; d.showModal();}
document.addEventListener("keydown",e=>{
  const el=e.target, k=e.key, low=k.toLowerCase(), ctrl=e.ctrlKey||e.metaKey, typing=el.matches?.("input,textarea,select,video,audio");
  if(page!=="film"||!F||$("#dialog").open) return;
  if(boardKey(e)) return;
  if(grab?.on){if(k==="Escape"){e.preventDefault(); letGo(true);} return;}
  if(el.closest?.("#menu")){const list=[...$("#menu").querySelectorAll("button:enabled")], n=list.indexOf(el); if(k==="ArrowDown"||k==="ArrowUp"){e.preventDefault(); list.at((n+(k==="ArrowDown"?1:-1))%list.length).focus();} return;}
  if(k==="Escape"&&onSheet()&&!e.defaultPrevented&&!guide.open&&!$(":is(#menu,#deeds):popover-open")){e.preventDefault(); return pick(null);}
  if(typing&&!(el.dataset.trim&&ctrl)) return;
  const go=fn=>{e.preventDefault(); if(!e.repeat||["ArrowLeft","ArrowRight","ArrowUp","ArrowDown","z","y"].includes(low)||/Arrow/.test(k)) fn();};
  if(ctrl){
    if(low==="z") return go(e.shiftKey?redo:undo); if(low==="y") return go(redo);
    if(low==="a"&&!busy()) return go(allClips); if(low==="d") return go(duplicate); if(low==="v"&&clipped) return go(paste);
    if((low==="c"||low==="x")&&getSelection().isCollapsed&&held().length) return go(()=>{if(take2()&&low==="x") discard();});
    if(k==="ArrowLeft"||k==="ArrowRight") return go(()=>shift(k==="ArrowLeft"?-1:1)); return;
  }
  if(e.altKey) return;
  const on=el.closest?.("button,a,summary"), strip=el.closest?.("#strip"), ruler=el.id==="ruler", fps=F.settings.fps;
  if(k===" "&&(!on||el.matches(".shot"))) return go(()=>roll());
  if(k==="ArrowLeft"||k==="ArrowRight"){
    const by=k==="ArrowLeft"?-1:1; if(rolling) roll(false);
    if(onFilm()||ruler) return go(()=>seek(T+by*(e.shiftKey?1:1/fps)));
    return go(()=>{const ids=[null,...F.scenes.map(s=>s.id)], n=ids.indexOf(sel)+by; if(n>=0&&n<ids.length) pick(ids[n]);});
  }
  if(k==="ArrowUp"||k==="ArrowDown"){if(on&&!strip) return; const at=[...starts(),planned()], to=k==="ArrowUp"?at.findLast(b=>b<T-.02):at.find(b=>b>T+.02); return go(()=>to!==undefined&&seek(to));}
  if(k==="Home") return go(()=>seek(0)); if(k==="End") return go(()=>seek(planned()));
  if(k==="Delete"||k==="Backspace") return (held().length||heldTone())&&go(()=>discard());
  if(k==="+"||k==="=") return go(()=>zoomTo(pps*1.4)); if(k==="-") return go(()=>zoomTo(pps*.7));
  if(low==="j") return go(()=>reel(-1)); if(low==="k") return go(()=>reel(0)); if(low==="l") return go(()=>reel(1));
  if(low==="s") return go(split); if(low==="q") return go(()=>cutTo(0)); if(low==="w") return go(()=>cutTo(1));
  if(low==="h") return go(freeze); if(low==="t") return go(addText); if(low==="f") return go(fullScreen); if(k==="?") return go(keyHelp);
});
const fullScreen=()=>document.fullscreenElement?document.exitFullscreen():$("#screen").requestFullscreen?.().catch(()=>{});
function addText(){const s=F.scenes[clipAt(T)], at=T; if(busy()) return; if(rolling) roll(false); side="text"; sheetMore=true; pick(s.id); if(F.mode==="edit") seek(at); $("#fields [data-f=text]")?.focus();}

const timelineActs={
  addtext:addText, moretools:moreTools, title:b=>{side="text"; sheetMore=true; pick(b.dataset.id); if(F.mode==="edit") seekTo(b.dataset.id); $("#fields [data-f=text]")?.focus();},
  clip:(b,e)=>{ // with Ctrl or Shift several
    const id=b.dataset.id, i=F.scenes.findIndex(s=>s.id===id);
    if((e?.ctrlKey||e?.metaKey||e?.shiftKey)&&!busy()){
      if(e.shiftKey&&sel){const j=F.scenes.findIndex(s=>s.id===sel); F.scenes.slice(Math.min(i,j),Math.max(i,j)+1).forEach(s=>also.add(s.id));}
      else if(held().includes(id)&&held().length>1){also.add(sel); also.delete(id); if(sel===id) sel=[...also][0];} else{if(sel) also.add(sel); also.add(id); sel=id;}
      if(F.mode==="edit") watching=true; paint(); return paintFields();
    }
    if(slim.matches&&!sheetMore) side="picture"; const x=e?.detail?(e.clientX-b.getBoundingClientRect().left)/pps:0; pick(id); if(F.mode==="edit") seek(starts()[i]+Math.max(0,Math.min(span(F.scenes[i],i)-.02,x)));
  },
  roll:()=>roll(), redo:()=>redo(), split, freeze, cutto:b=>cutTo(+b.dataset.v), copy:duplicate, drop:()=>discard(), left:()=>shift(-1), right:()=>shift(1),
  clipcopy:take2, clipcut:()=>{if(take2()) discard();}, clippaste:paste,
  zoomby:b=>zoomTo(pps*b.dataset.v), fit:()=>{zoom=-1; paintStrip(); $("#time").scrollLeft=0;}, full:fullScreen, shortcuts:keyHelp,
  addfiles:()=>{gap=null; choose("clips");}, startedit:()=>choose("clips"),
  fromwork:async()=>{ // what was made in the other rooms goes in like any other file
    try{await loadWork();}catch(e){return oops(e);} const d=$("#dialog"), list=work.filter(x=>x.file&&!x.running&&x.id!==F?.fid&&x.file!==F?.file); d.className="fromwork"; d.onclose=()=>{d.className="";}; d._html=null;
    put(d,`<h2>Add from your work</h2>${list.length?`<div class="grid kept">${list.map((x,i)=>`<div class="tile"><button type="button" class="open"${i?"":" autofocus"} data-act="tick" data-id="${x.id}" aria-pressed="false"><div class="pic">${x.media}${x.badge?`<span class="badge">${x.badge}</span>`:""}</div><h3>${esc(x.title)}</h3></button></div>`).join("")}</div>`:`<p class="dust">Nothing is finished yet. Films, videos, pictures and music you make here appear in this list.</p>`}
      <form method="dialog" class="end"><button>Cancel</button><button type="button" class="primary" data-act="takein" disabled>Add</button></form>`); d.showModal();},
  tick:b=>{b.setAttribute("aria-pressed",b.getAttribute("aria-pressed")!=="true"); const n=$("#dialog").querySelectorAll("[data-act=tick][aria-pressed=true]").length, add=$("#dialog [data-act=takein]"); add.disabled=!n; add.textContent=n?`Add ${n}`:"Add";},
  takein:async b=>{b.disabled=true; b.textContent="Adding…"; const list=[...$("#dialog").querySelectorAll("[data-act=tick][aria-pressed=true]")].map(x=>work.find(w=>w.id===x.dataset.id));
    try{const files=await Promise.all(list.map(fetched)); await closed(); await addClips(files);}catch(e){oops(e); b.disabled=false; b.textContent="Add";}},
};

// ---------------- a new project ----------------
let waiting=null;                                           // the files for the project that is opening: {fid, files}
const editStart=()=>`<h1>Put your film together</h1>
  <button type="button" class="droparea" data-act="startedit"${writing?" disabled":""}><span class="reel" aria-hidden="true">${[3,2,5,2,4].map(n=>`<i style="flex-grow:${n}"></i>`).join("")}</span><b>${writing?"Opening…":noMouse?"Choose videos, photos and music":"Drop your videos, photos and music here"}</b><span>${noMouse?"":"or click to choose them. "}They come in order on a timeline, ready to move, trim and split.</span></button>
  <p class="kind"><button type="button" class="quiet" data-act="blank"${writing?" disabled":""}>Start with an empty timeline</button></p>`;
const nearest=(list,r)=>{const off=f=>Math.abs(Math.log(f.w/f.h/r)); return [...list].sort((a,b)=>off(a)-off(b)||b.w*b.h-a.w*a.h)[0];};  // of these formats the one most like r, width by height; the larger of two alike
function proportion(file){ // width by height of a picture or video; null when the browser cannot read it
  if(!file) return null; const el=document.createElement(isVideo(file)?"video":"img"), src=URL.createObjectURL(file);
  return new Promise(done=>{const end=()=>{const w=el.videoWidth||el.naturalWidth, h=el.videoHeight||el.naturalHeight; URL.revokeObjectURL(src); done(w&&h?w/h:/.hei[cf]$/i.test(file.name)?heicShape(file):null);};
    el.onloadedmetadata=el.onload=el.onerror=end; setTimeout(end,4000); el.src=src;});
}
async function heicShape(file){ // most browsers cannot open a phone's photo, but it says at its beginning how large it is and how the phone was held
  const head=await file.slice(0,1<<18).arrayBuffer(), d=new DataView(head), t=new TextDecoder("latin1").decode(head); let w=0, h=0; // shortcut: the largest picture and any turn in the file count; follow its item numbers when a phone turns only a part
  for(const {index:i} of t.matchAll(/ispe/g)) if(i+16<=head.byteLength&&d.getUint32(i+8)>w) [w,h]=[d.getUint32(i+8),d.getUint32(i+12)];
  const turn=t.indexOf("irot"), r=w/h; return w&&h?turn>0&&d.getUint8(turn+4)&1?1/r:r:null;
}
async function startEdit(files=[]){ // the film takes the format nearest to the first file
  if(writing) return; writing=true; if(page==="films") paintBrief(); let v;
  try{
    const r=await proportion(files.find(f=>!isSound(f))), fmt=DRAFT.settings.fmt||r&&nearest(O.formats,r).name;
    v=await api("/film",{blank:true,mode:"edit",settings:fmt?{fmt}:{}}); if(!files.length) untouched=v; gather(v.fid);
  }catch(e){oops(e);}
  writing=false; if(!v){if(page==="films") paintBrief(); return;} waiting={fid:v.fid,files}; location.hash="#/film/"+v.fid;
}
