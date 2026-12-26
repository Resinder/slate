"use strict";
// The sound channels under the clips: what the narrator says, what the characters say, effects, the user's own sounds and music, each as blocks that can be
// made again alone. Muting and "only this" are for listening in the quick preview (rough.js); the volume is that of the film, as under Finish.
const CHANNELS=[["narr","Narrator","voice","7ed491","vol_voice"],["cast","Characters","lips","e29bc0","vol_voice"],["fx","Effects","sound","6fa3d0","vol_sfx"],["own","Your sounds","upload","a79bec",""],["music","Music","music","ffcb3d","vol_music"]];
let block=null;                                             // the selected block: {ch, id: of its scene, n: which line}; a selected clip or sound of the user's own goes before it
let shownCh="narr";                                         // on a phone one channel is there at a time
const muted=new Set(), solo=new Set();                      // channels, while listening
const chName=c=>CHANNELS.find(x=>x[0]===c)[1];
const charOf=x=>F.cast.find(c=>c.id===x.speaker);
const channelsNow=()=>{const st=F.settings, on={narr:st.narrate,cast:st.narrate&&F.scenes.some(s=>[s,...s.replies||[]].some(charOf)),fx:st.sfx,own:F.sounds.length||F.mode==="edit",music:true}; return CHANNELS.filter(([c])=>on[c]);};
const silent=c=>{const here=channelsNow().map(x=>x[0]), only=here.some(x=>solo.has(x)); return only?!solo.has(c):muted.has(c)&&here.includes(c);};
const quieted=()=>(muted.size||solo.size)&&channelsNow().some(([c])=>silent(c));
const quietWords=()=>{const all=channelsNow().map(x=>x[0]), on=all.filter(c=>solo.has(c)); return on.length?`Only ${on.map(chName).join(", ")}`:`Muted: ${all.filter(silent).map(chName).join(", ")}`;};
const waveUrl=(wav,sec,colour)=>`/wave/${encodeURIComponent(wav)}?c=${colour}&n=${Math.max(30,Math.min(1200,Math.round(sec/5)*30))}`;  // six lines a second

// ---------------- what lies where ----------------
function blocks(){
  const st=F.settings, at=starts(), out=[], add=b=>{b.key=`${b.ch}${b.id}-${b.n||0}`; b.scenes||=[b.id]; b.versions||=[]; b.from||=0; out.push(b);};
  F.scenes.forEach((s,i)=>{
    const begin=at[i], long=span(s,i), e=s.effect, where=clipName(i,s);
    if(st.narrate){
      const l=s.line, fresh=!!spoken(s), parts=l?.parts?.length?l.parts:l?[{at:0,sec:l.sec,wav:l.wav}]:[]; let all=s.recording?[s]:linesOf(s); const whole=parts.length!==all.length&&fresh; if(whole) all=all.slice(0,1);
      const guess=all.map(x=>Math.max(.8,x.narration.length/14)), fit=Math.min(1,(long-.4)/guess.reduce((a,b)=>a+b,0)); let next=Math.min(.3,long/10);  // not said yet: about as long as such a line gets
      all.forEach((x,n)=>{
        const c=charOf(x), p=parts.length===all.length?parts[n]:whole?{at:0,sec:l.sec,wav:l.wav}:null, o=fresh?p.at-lineAt(s,i,0):next, from=fresh?Math.max(0,-o):0, len=fresh?Math.min(p.sec-from,long-Math.max(0,o)):guess[n]*fit; next+=len;
        if(len>0) add({ch:c?"cast":"narr",id:s.id,n,where,at:begin+Math.max(0,o),len,from,sec:p?.sec||len,wav:p?.wav,who:c&&nameless(c),text:s.recording?"Your recording: "+s.recording:whole?says(s):x.narration,mine:!!s.recording,talks:s.talks,state:fresh?"ok":l?"stale":"missing",versions:fresh&&!whole&&l.versions?.[n]||[]});
      });
    }
    if(st.sfx){
      const before=out.findLast(b=>b.ch==="fx"), own={ch:"fx",id:s.id,where,at:begin,len:long,cuts:[]};
      if(brings(s)) add({...own,text:"Its own sound",plain:true,state:"ok"});
      else if(!(s.air?s.sound:heard(s))){if(s.air) add({...own,text:s.air.name,plain:true,state:"ok"});}
      else if(e?.fresh&&before?.source===e.from&&before.last===i-1){before.cuts.push(begin-before.at); before.len+=long; before.last=i; before.scenes.push(s.id); before.where=`${F.mode==="edit"?"Clips":"Scenes"} ${F.scenes.findIndex(x=>x.id===before.id)+1} to ${i+1}`;}
      else add({...own,text:heard(s),last:i,source:e?.fresh?e.from:null,from:e?.at||0,sec:e?.sec||long,wav:e?.wav,state:e?.fresh?"ok":e?"stale":"missing",versions:e?.versions});
    }
  });
  if(st.music) add({ch:"music",id:"",where:"The whole film",at:0,len:planned(),text:F.song||st.musicstyle||"Music from the scenes' moods",state:F.music?"ok":F.tunes.length?"stale":"missing",mine:!!F.song&&!st.remix,wav:F.music?.wav,sec:F.music?.sec,versions:F.song&&!st.remix?[]:F.tunes});
  return out;
}
const heldBlock=()=>block&&!sel&&!heldTone()&&blocks().find(b=>b.ch===block.ch&&(b.n||0)===block.n&&(b.scenes.includes(block.id)||b.id===block.id))||null;
const beingMade=b=>{const j=busy()&&F.job; return !!j&&({voice:b.ch==="narr"||b.ch==="cast",sound:b.ch==="fx"}[j.what]?b.scenes.includes(j.scene):j.what==="score"&&b.ch==="music");};
const STATES={stale:"Changed",missing:"Not made yet"};

// ---------------- painting ----------------
function blockHtml(b,colour,first){
  const now=beingMade(b), held=block&&b===heldNow, said=now?"Making…":STATES[b.state], act=b.plain?`data-act="hears" data-id="${b.id}"`:`data-act="block" data-ch="${b.ch}" data-id="${b.id}" data-n="${b.n||0}"`;
  return `<button class="block ${b.state}${now?" busy":""}" ${act} data-k="${b.key}" tabindex="${first?0:-1}" aria-current="${held}" style="--at:${b.at};--len:${b.len};--from:${b.from};--full:${b.sec||b.len}" title="${esc(b.text)}"><span class="sr">${chName(b.ch)}, ${b.where.toLowerCase()}, ${secs(b.len)}${said?`, ${said.toLowerCase()}`:""}: </span>${b.wav&&b.ch!=="music"?`<img src="${waveUrl(b.wav,b.sec||b.len,colour)}" alt="" loading="lazy" draggable="false">`:""}${(b.cuts||[]).map(x=>`<i style="--at:${x}"></i>`).join("")}<span class="n">${b.who?`<b>${esc(b.who)}</b> `:""}${esc(b.text)}</span>${said&&b.len*pps>84?`<span class="m" aria-hidden="true">${said}</span>`:""}</button>`;
}
let heldNow=null;                                           // the selected block, while the rows are painted
function rowHtml([c,name,,colour],all){
  if(c==="own") return tonesHtml(); const st=F.settings, edit=F.mode==="edit", mine=all.filter(b=>b.ch===c), at=starts();
  if(c==="music") return `<button class="score block ${st.music?mine[0].state:"off"}${beingMade({ch:c,scenes:[]})?" busy":""}" ${st.music?`data-act="block" data-ch="music" data-id="" data-n="0"`:`data-act="panel" data-v="music"`} data-k="score" aria-current="${mine[0]===heldNow&&!!heldNow}"${st.music&&F.music?` style="--pic:url('${waveUrl(F.music.wav,F.music.sec,colour)}');--long:${F.music.sec}"`:""}><span>${icon("music")}${st.music?esc(mine[0].text):edit?noMouse?"Add a song":"Drop a song here":"No music"}</span>${mine[0]&&mine[0].state!=="ok"?`<em class="m">${beingMade(mine[0])?"Making…":STATES[mine[0].state]}</em>`:""}</button>`;
  // where a scene has nothing in this channel, a click says what it should be
  const free=F.scenes.map((s,i)=>c==="narr"&&!says(s)||c==="fx"&&!all.some(b=>b.ch==="fx"&&b.scenes.includes(s.id))?`<button class="block add" data-act="${c==="fx"?"hears":"words"}" data-id="${s.id}" data-k="${c}a${s.id}" tabindex="-1" style="--at:${at[i]};--len:${span(s,i)}" aria-label="${c==="fx"?"Say what is heard in":"Add words to"} ${clipName(i,s).toLowerCase()}">${icon("plus")}</button>`:"").join("");
  const first=mine.includes(heldNow)?heldNow:mine[0]; return mine.map(b=>blockHtml(b,colour,b===first)).join("")+free;
}
const chButtons=c=>{const n=chName(c), level=CHANNELS.find(x=>x[0]===c)[4]; return `<button class="quiet" data-act="chmute" data-ch="${c}" data-k="chm${c}" aria-pressed="${muted.has(c)}" aria-label="Mute ${n}" title="Mute it while you listen">M</button><button class="quiet" data-act="chsolo" data-ch="${c}" data-k="chs${c}" aria-pressed="${solo.has(c)}" aria-label="Only ${n}" title="Hear only this while you listen">S</button>${level?`<button class="quiet" data-act="chvol" data-ch="${c}" data-k="chv${c}" aria-haspopup="dialog" aria-label="Volume of ${n}" title="Volume in the film">${icon("mix")}</button>`:""}`;};
function paintRows(){
  const all=blocks(), here=channelsNow(), written=F.scenes.some(s=>s.text), slimmer=slim.matches; heldNow=heldBlock(); if(heldNow) heldNow=all.find(b=>b.key===heldNow.key);
  if(!here.some(([c])=>c===shownCh)) shownCh=here[0][0];
  const rows=slimmer?here.filter(([c])=>c===shownCh):here, quiet=quieted()?`<button class="quiet hush" data-act="challs" data-k="challs" title="Hear everything again">${esc(quietWords())}${icon("x")}</button>`:"", toDo=c=>all.filter(b=>b.ch===c&&b.state!=="ok").length;
  put($("#rows"),rows.map(x=>`<div class="row${silent(x[0])?" off":""}" role="group" aria-label="${x[1]}" style="--c:#${x[3]}">${rowHtml(x,all)}</div>`).join(""));
  put($("#names"),slimmer?"":`<div class="over" role="status">${quiet}</div><div class="name" style="height:${written?118:88}px"><span>${icon("picture")}${F.mode==="edit"?"Clips":"Picture"}</span></div>`+rows.map(([c,n,pic,colour])=>`<div class="name" data-ch="${c}" style="--c:#${colour}"><span>${icon(pic)}${n}</span>${chButtons(c)}</div>`).join(""));
  if(!slimmer) document.querySelectorAll("#rows>.row").forEach((r,i)=>{$(`#names [data-ch="${rows[i][0]}"]`).style.height=r.offsetHeight+4+"px";});  // the user's own sounds take as many lines as they need
  put($("#which"),!slimmer?"":`<select aria-label="Channel" data-ch="pick" data-k="chpick">${here.map(([c,n])=>`<option value="${c}"${c===shownCh?" selected":""}>${n}${toDo(c)?` (${toDo(c)} to make)`:""}</option>`).join("")}</select>${chButtons(shownCh)}${quiet?`<div role="status">${quiet}</div>`:""}`);
}
const roomFor=()=>$("#time").clientWidth-$("#names").offsetWidth;  // pixels of the timeline that are seen

// ---------------- the panel ----------------
const ONLY={narr:"Only this line is spoken again. The picture and every other sound stay.",fx:"Only these effects are made again. The picture, the voices and the music stay.",music:"Only the music is composed again. Everything else stays."}; ONLY.cast=ONLY.narr;
const blockInfo=b=>`<div class="shead"><h2 class="cut">${b.who?`${esc(b.who)}'s line`:{narr:"Narrator's line",cast:"Line",fx:"Effects",music:"Music"}[b.ch]}</h2></div><p class="dust small blockat">${b.where}, ${stamp(b.at)} to ${stamp(b.at+b.len)}</p>`;
const canMake=b=>can(b.ch==="fx"?"effects":b.ch==="music"?"music":"speech");
function blockFields(b){
  const voice=b.ch==="narr"||b.ch==="cast", scene1=clipName(F.scenes.findIndex(s=>s.id===b.id)).toLowerCase(), now=beingMade(b);
  return `<p class="note blocktext">${esc(b.text)}</p>`
    +(b.scenes.length>1?`<p class="note small">One recording runs on under ${b.where.toLowerCase()}. Another version changes it in all of them.</p>`:"")
    +(b.state==="stale"?`<p class="note warn small">${voice?"The words or the voice":b.ch==="fx"?"What is heard here":"What the music should be"} changed after this was made. The next update of the film makes it again, or do it now.</p>`:b.state==="missing"?`<p class="note small">Not made yet. The next update of the film makes it, or do it now.</p>`:"")
    +(voice&&b.talks&&!b.mine?`<p class="note warn small">The lips move with this recording. With another version they may not match until you make a new take of the scene. The picture is not drawn again by itself.</p>`:"")
    +(b.mine?`<div class="btnrow line">${b.wav?listen(b.wav):""}<span class="dust small">It is your own file, so there is no other version of it.</span></div>`
      :canMake(b)?`<button type="button" class="primary full" data-act="blockagain" data-k="blockagain">${icon(b.state==="ok"?"redo":"spark")}${now?"Making…":b.state==="ok"?"Another version":"Make it"}</button><p class="dust small">${voice?`In ${b.who?`${esc(b.who)}'s`:"the narrator's"} voice. `:""}${ONLY[b.ch]}</p>`
      :needs(...(b.ch==="fx"?["The effects","Stable Audio 3"]:b.ch==="music"?["Music","ACE-Step 1.5"]:["Speech","VoxCPM2"])))
    +(b.versions.length?`<h3>Versions</h3><ul class="tries">${b.versions.map((v,n)=>`<li>${listen(v.wav,`Listen to version ${n+1}`)}<span>Version ${n+1}, ${secs(v.sec)}</span>${v.wav===b.wav?`<span class="good small">In the film</span>`:`<button type="button" data-act="blockuse" data-v="${esc(v.wav)}" data-k="use${n}" aria-label="Use version ${n+1}">Use</button>`}</li>`).join("")}</ul>`:"")
    +(b.ch==="music"?`<button type="button" class="quiet full" data-act="panel" data-v="music">Style, tempo, lyrics</button>`:`<button type="button" class="quiet full" data-act="${voice?"words":"hears"}" data-id="${b.id}">Change ${voice?"the words":"what is heard"} in ${scene1}</button>`);
}

// ---------------- making and choosing ----------------
function blockAgain(){
  const b=heldBlock(); if(!b||busy()||b.mine) return; if(rolling) roll(false);
  if(b.ch==="music") return render("score"); if(b.ch==="fx") return render("sound",b.id); return render("voice",b.id,b.state==="ok"?String(b.n):"");  // without a number only what is missing is said
}
const saidIn=s=>s.recording||!s.line?.fresh?[]:s.line.parts?.length?s.line.parts.map(p=>p.wav):[s.line.wav];
async function useVersion(wav){ // nothing is made: another recording goes into the film
  const b=heldBlock(), v=b?.versions.find(x=>x.wav===wav); if(!v||busy()) return; const {fid}=F;
  if(b.ch==="music") panelActs.tune({dataset:{v:wav}});
  else change(()=>{
    const s=F.scenes.find(x=>x.id===(b.source||b.id));
    if(b.ch==="fx"){F.scenes.forEach(x=>{if(x.effect?.fresh&&x.effect.from===b.source) x.effect={...x.effect,wav,sec:v.sec};}); s.noise=wav;}
    else{s.spoken=saidIn(s).with(b.n,wav); const l=s.line; s.line=l.parts.length?{...l,parts:l.parts.with(b.n,{...l.parts[b.n],wav,sec:v.sec})}:{...l,wav,sec:v.sec};}
  });
  try{await settle();}catch(e){return oops(e);} if(page!=="film"||F.fid!==fid) return;
  paintFields(); const now=heldBlock(); if(now&&now.wav!==wav&&b.ch!=="music") toast("This version does not fit here any more."); else toast("This version is in the film now. The picture stays.","undo","Undo");
}
function rechoose(had){ // undo and redo: what was chosen then goes into the film again. The server passes over a name that is no version
  for(const s of F.scenes){
    const was=had.scenes.find(x=>x.id===s.id), e=s.effect, lines=saidIn(s); if(!was) continue;
    if(e?.fresh&&e.wav!==was.effect?.wav){const of=F.scenes.find(x=>x.id===e.from); if(of) of.noise=e.wav;}
    if(lines.length&&lines+""!==saidIn(was)+"") s.spoken=lines;
  }
}
function hush(fn){ // what is heard changes, not the film. The finished film is one sound: while something is quiet, the quick preview plays
  const on=rolling, at=T; fn(); paint(); if(on&&!rolling){T=at; roll(true);} else if(!on&&onFilm()) seek(at);
}
const flip=(set,c)=>{set.has(c)?set.delete(c):set.add(c);};
function volumeOf(b){
  const k=CHANNELS.find(x=>x[0]===b.dataset.ch)[4], name={vol_voice:"Voices",vol_sfx:"Effects",vol_music:"Music"}[k], m=$("#level");
  m.innerHTML=slide(`data-s="${k}"`,`${name} in the film`,F.settings[k],0,200,5,"%")+`<p class="dust small">${k==="vol_voice"?"Narrator and characters together. ":""}The same setting as under Finish.</p>`; m.setAttribute("aria-label",`Volume of ${chName(b.dataset.ch)}`); m.querySelector("input").disabled=busy();
  m.showPopover(); beside(m,b.getBoundingClientRect().left,b.getBoundingClientRect().top-m.offsetHeight-6); m.querySelector("input").focus();
}
const beside=(m,x,y)=>{m.style.left=Math.max(8,Math.min(x,innerWidth-m.offsetWidth-8))+"px"; m.style.top=Math.max(8,Math.min(y,innerHeight-m.offsetHeight-8))+"px";};
document.addEventListener("toggle",e=>{if(e.target.id==="level"&&e.newState==="closed"&&page==="film") paintFields();},true);  // the panel may show the same slider
document.addEventListener("change",e=>{if(e.target.dataset?.ch==="pick"){shownCh=e.target.value; paintRows();}});
function blockMenu(){ // -> what a right click on the selected block offers
  const b=heldBlock(), item=(act,name,off=false,more="")=>`<button role="menuitem" class="quiet" data-act="${act}"${more}${off?" disabled":""}><span>${name}</span></button>`; if(!b) return "";
  return item("hear","Listen to this alone",!b.wav||b.state!=="ok",` data-f="${esc(b.wav||"")}"`)+(b.mine||!canMake(b)?"":item("blockagain",b.state==="ok"?"Another version":"Make it"))
    +(b.versions.length>1?b.versions.map((v,n)=>item("blockuse",`Version ${n+1}${v.wav===b.wav?", in the film":""}`,v.wav===b.wav,` data-v="${esc(v.wav)}"`)).join(""):"")
    +item("chsolo",solo.has(b.ch)?"Hear all channels":`Hear only ${chName(b.ch).toLowerCase()}`,false,` data-ch="${b.ch}"`)+item("chmute",muted.has(b.ch)?"Hear this channel again":"Mute this channel",false,` data-ch="${b.ch}"`);
}
function walkBlocks(el,k){ // the arrow keys: along a channel, and from one to the next at about the same second
  const rows=[...document.querySelectorAll("#rows>.row")].map(r=>[...r.querySelectorAll(".block,.tone")].sort((a,b)=>a.getBoundingClientRect().left-b.getBoundingClientRect().left)).filter(r=>r.length), n=rows.findIndex(r=>r.includes(el)), i=rows[n].indexOf(el), left=e=>e.getBoundingClientRect().left;
  const near=list=>list.findLast(x=>left(x)<=left(el)+4)||list[0], to=k==="ArrowLeft"?rows[n][i-1]:k==="ArrowRight"?rows[n][i+1]:k==="ArrowDown"?rows[n+1]&&near(rows[n+1]):n?near(rows[n-1]):near([...document.querySelectorAll("#tracks .shot")]);
  if(to){to.focus({preventScroll:true}); to.scrollIntoView({block:"nearest",inline:"nearest"});}
}
const channelActs={
  block:b=>{const {ch,id,n}=b.dataset; pick(null); block={ch,id,n:+n}; shownCh=ch; if(F.mode!=="edit"){board=false; watching=true;} const x=heldBlock(); if(x&&(T<x.at-.01||T>x.at+x.len)) T=x.at; paint(); paintFields(); if(x&&!rolling&&onFilm()) seek(T);},
  blockagain:blockAgain, blockuse:b=>useVersion(b.dataset.v), chvol:volumeOf,
  chmute:b=>hush(()=>flip(muted,b.dataset.ch)), chsolo:b=>hush(()=>flip(solo,b.dataset.ch)), challs:()=>hush(()=>{muted.clear(); solo.clear();}),
};
