"use strict";
// The play head, and playing a film before it is rendered: the browser shows the clips, voices and music one after another.
// The levels are close to those of the finished film (master_mix in pipeline.py); titles come with the render, and a few transitions look a little different there.
let T=0;                                                    // the play head, in seconds of the film
let watching=false;                                         // the viewer shows the film although a scene is selected
let haste=1, rewind=0;                                         // how fast it plays; how fast backwards
let rolling=false, ahead=false, ticked=0, looped=0, spot=0, viewer="";  // ahead: changed since the server last said what is rendered; spot: the time on show
const deck={line:new Audio(),own:new Audio(),tail:new Audio(),air:new Audio(),music:new Audio()}, laid=new Map();  // laid: a player for each sound of tones.js
const ROUGH=`<div class="rough" data-act="roll"><video muted playsinline preload="auto"></video><video muted playsinline preload="auto"></video>${`<div class="photo"><div><img alt="" hidden><img alt=""></div></div>`.repeat(2)}<p class="txt" hidden></p><p class="said" hidden></p><p class="put" hidden></p></div>`;

const bare=s=>s.state==="new"&&!s.image&&!s.visual&&!linesOf(s).length&&!s.recording;                 // nothing in it yet
const plays=s=>s.state!=="new"&&!(s.photo&&s.state==="stale")?current(s):null;  // the take that is seen; a changed photo is shown as it will be
const spoken=s=>F.settings.narrate&&s.line?.fresh&&says(s)?s.line:null;
const lineAt=(s,i,o)=>{const l=spoken(s), t=plays(s); return o-(t?.lead?t.lead-ends(t)[0]:Math.max(0,Math.min(.3+(mixOf(s,i)?.6:0),span(s,i)-l.sec-.2)));};  // o seconds into the scene, how far its recording is; as in placed() of film.py
const heardAt=(s,i,o)=>{ // the words under the picture: all, or in a recorded conversation the line that is being said
  const all=linesOf(s), p=!s.recording&&spoken(s)?.parts; if(!p?.length||p.length!==all.length) return all.map(x=>x.narration).join(" ");
  const at=lineAt(s,i,o); return all[Math.max(0,p.findLastIndex(x=>x.at<=at))].narration;
};
const whole=s=>{const t=plays(s), l=spoken(s); return t?lasts(t):Math.max(+s.seconds||5,l?l.sec+.5:0);};
const first=(t,i)=>ends(t)[0]+(i?1/(t.fps||32):0);          // a clip begins one frame late: that frame is the last one of the clip before
const span=(s,i)=>{const t=plays(s); return Math.max(.04,t?lasts(t)-(i?1/(t.fps||32):0):whole(s));};
const starts=()=>{let at=0; return F.scenes.map((s,i)=>{const b=at; at+=span(s,i); return b;});};
const mixOf=(s,i)=>i&&s.enter&&!s.continues?Math.min(s.enter_sec,Math.max(.1,span(s,i)-.1)):0;  // seconds of the transition it starts with
const planned=()=>F.scenes.reduce((a,s,i)=>a+span(s,i),0);
const clipAt=t=>Math.max(0,starts().findLastIndex(b=>b<=t+1e-6));
const rough=()=>!(F.built&&!ahead)||quieted();          // the finished film is one sound: nothing in it can be muted
const onFilm=()=>watching||!sel&&!board;
const finished=()=>onFilm()&&!rough()?$("#screen>video"):null;  // the rendered film, when that is what the viewer shows

function moved(s,p){ // the camera move over a photo at p (0–1), as the render makes it
  const path=O.glides[s.motion]; if(!path) return "none";
  const k=s.motion==="crash zoom"?Math.max(0,Math.min(1,(p-.15)/.08)):p, [z,x,y]=path[0].map((a,n)=>a+(path[1][n]-a)*k);
  return `scale(${z}) translate(${-(1-1/z)*x*100}%,${-(1-1/z)*y*100}%)`;
}
function mixed(name,p){ // how a transition looks at p (0-1): the new picture, the one before under it, what is behind both
  const q=p*100, ease=x=>{x=Math.max(0,Math.min(1,x)); return x*x*(3-2*x);}, late=p*(1-ease(1-p/.8)), gone=`opacity:${1-ease(5*p)}`;  // the paces are those of ffmpeg's xfade
  return {"through black":[`opacity:${late}`,gone],"through white":[`opacity:${late}`,gone,"#fff"],"blur":[`opacity:${p};filter:blur(${3-3*p}cqw) var(--look,)`,`filter:blur(${3*p}cqw) var(--look,)`],
    "smooth":[`mask-image:linear-gradient(to left,#000 ${q*1.4-40}%,transparent ${q*1.4}%)`],"wipe":[`clip-path:inset(0 0 0 ${100-q}%)`],"slide":[`translate:${100-q}%`,`translate:${-q}%`],"push up":[`translate:0 ${100-q}%`,`translate:0 ${-q}%`],
    "circle":[`mask-image:radial-gradient(circle,#000 ${3*q-150}%,transparent ${3*q-50}%)`],"zoom":[`opacity:${1-ease(2-2*p)}`,`scale:${1/Math.max(.05,ease(1-2*p))}`]}[name]||[`opacity:${p}`];
}
const nearer=s=>s?.closer?`;transform-origin:50% 40%;transform:scale(${1+s.closer/100})`:"";  // as concat_clips does it
function cue(v,at){ // the video stands at this time, or goes on from there
  const off=Math.abs(v.currentTime-at);
  if(rolling){if(v.playbackRate!==haste) v.playbackRate=haste; if(v.paused&&!v.ended) v.play().catch(()=>{}); if(off>.3&&!v.seeking) v.currentTime=at;}
  else{if(!v.paused) v.pause(); if(!v.seeking&&off>.01) v.currentTime=at;}  // still seeking: "seeked" comes back here
}
function show(t=T){
  const box=$("#screen>.rough"); spot=t; if(!box||!F.scenes.length) return;
  const i=clipAt(t), s=F.scenes[i], o=Math.min(span(s,i),t-starts()[i]), vids=[...box.querySelectorAll("video")], photos=[...box.querySelectorAll(".photo")], [txt,said,put]=box.querySelectorAll("p");
  const free=(els,key,not)=>{els=els.filter(e=>e!==not); return els.find(e=>e.dataset.key===key)||els.find(e=>!e.classList.contains("on"))||els[0];};
  const drawn=(s,i,o,not)=>{ // the element with the picture of clip i, o seconds after its start; without o it only waits there
    const k=plays(s); if(!k&&!s.image) return null; const key=s.id+(k?k.clip:s.image), el=free(k?vids:photos,key,not), fresh=el.dataset.key!==key; el.dataset.key=key;
    if(k){if(fresh){el.src=url(k.clip); el.currentTime=first(k,i);} if(o!==undefined) cue(el,Math.min(first(k,i)+o+(rolling?0:.2/(k.fps||32)),k.sec-.02)); return el;}
    const [back,img]=el.firstChild.children; if(fresh) img.src=back.src=url(s.image); back.hidden=!(s.photo&&(s.fit?s.fit==="whole":s.whole)); el.firstChild.style.transform=s.photo?moved(s,Math.min(1,(o||0)/span(s,i))):"none"; return el;
  };
  const on=drawn(s,i,o), took=on?mixOf(s,i):0, was=o<took?drawn(F.scenes[i-1],i-1,span(F.scenes[i-1],i-1)+o,on):null, look=was?mixed(s.enter,o/took):[];
  if(!was&&F.scenes[i+1]) drawn(F.scenes[i+1],i+1,undefined,on);  // the next one waits at its first picture
  for(const el of [...vids,...photos]){el.classList.toggle("on",el===on); el.classList.toggle("was",el===was); el.style.cssText=((el===on?look[0]:el===was?look[1]:"")||"")+nearer(el===on?s:el===was?F.scenes[i-1]:null); if(el!==on&&el!==was&&el.pause&&!el.paused) el.pause();}
  box.style.background=look[2]||""; txt.hidden=!!on; if(!txt.hidden) txt.textContent=s.visual||(F.mode==="edit"?"An empty clip":`Scene ${i+1} is not rendered yet.`);
  const words=F.settings.narrate?heardAt(s,i,o):""; said.hidden=!words; if(words&&said.textContent!==words) said.textContent=words; said.classList.toggle("up",!!s.text&&s.text_at==="bottom");
  put.hidden=!s.text; if(s.text){ // as titles.py writes it: a font size there is the height of a line
    const font=F.settings.lettering, high=O.text_sizes[font][s.text_size]*100; if(put.textContent!==s.text) put.textContent=s.text; put.dataset.at=s.text_at;
    put.style.cssText=`font-family:"slate ${font}";line-height:${high}cqmin;font-size:${high/letterFace(font)}cqmin;opacity:${rolling?Math.max(0,Math.min(1,o/.3,(span(s,i)-o)/.3)):1}`;
  }
}
const faces=new Map();
function letterFace(name){ // the height of a line in this lettering, beside its font size; loads the font
  let f=faces.get(name); if(!f){faces.set(name,f={high:1.2}); new FontFace("slate "+name,`url(/lettering/${encodeURIComponent(name)}.ttf)`).load().then(x=>{
    document.fonts.add(x); const c=document.createElement("canvas").getContext("2d"); c.font=`100px "slate ${name}"`; const m=c.measureText("x"); f.high=(m.fontBoundingBoxAscent+m.fontBoundingBoxDescent)/100; if(page==="film") show(spot);}).catch(()=>{});}
  return f.high;
}
const mute=()=>[...Object.values(deck),...laid.values()].forEach(a=>a.pause());
function noise(i){ // what is heard in clip i besides the voices: its file, where in it the clip begins, what is left of it after the clip, how loud
  const s=F.scenes[i], st=F.settings, t=s&&plays(s), own=t?.sound&&!s.mute, e=st.sfx&&s?.effect;
  return own?{wav:t.sound,at:ends(t)[0],left:ends(t)[1],vol:s.vol/100*(s.speech?st.vol_voice:.7*st.vol_sfx)/100,talk:s.speech}:e?.fresh?{wav:e.wav,at:e.at,left:e.sec-e.at-span(s,i),vol:s.vol/100*.7*st.vol_sfx/100}:null;
}
function around(i,o){ // the sound o seconds into clip i, and that of the clip before while it still goes on; as in tracks() of film.py
  const s=F.scenes[i], now=noise(i), b=noise(i-1); if(!b) return [now&&{...now,at:now.at+o},null];
  const long=span(F.scenes[i-1],i-1), came=mixOf(s,i), on=now&&b.wav===now.wav&&Math.abs(b.at+long-now.at)<.06?0:came?Math.min(came,b.left):s.on&&!b.talk?Math.min(.8,long/2,span(s,i)/2,b.left):0, q=o/on;
  if(!(o<on)) return [now&&{...now,at:now.at+o},null];
  return [now&&{...now,at:now.at+o,vol:now.vol*(came?1:Math.sin(q*Math.PI/2))},{...b,at:b.at+long+o,vol:b.vol*(came?1-q:Math.cos(q*Math.PI/2))}];
}
function sounds(){ // what is heard at the play head
  const i=clipAt(T), s=F.scenes[i], st=F.settings, o=T-starts()[i], t=plays(s), l=spoken(s), part=x=>x/100, heardIn=c=>silent(c)?0:1;
  const hold=(a,file,at,vol)=>{
    if(!file){a.pause(); return false;}
    if(a.playbackRate!==haste) a.playbackRate=haste;
    if(a.dataset.f!==file){a.dataset.f=file; a.src=url(file); a.currentTime=Math.max(0,at); a.volume=0;}
    vol=Math.max(0,Math.min(1,vol)); a.volume+=Math.max(-.08,Math.min(.08,vol-a.volume));  // no clicks
    if(a.paused&&!a.ended) a.play().catch(()=>{}); if(!a.seeking&&Math.abs(a.currentTime-at)>.15){a.currentTime=at; if(a.ended) a.play().catch(()=>{});}
    return true;
  };
  const at=l&&lineAt(s,i,o);
  const who=l&&(!s.recording&&l.parts?.length===linesOf(s).length?linesOf(s)[Math.max(0,l.parts.findLastIndex(x=>x.at<=at))]:s.recording?s:linesOf(s)[0]);
  let talk=hold(deck.line,l&&at>=0&&at<l.sec&&l.wav,at,part(st.vol_voice)*(who?heardIn(charOf(who)?"cast":"narr"):1));
  if(t?.sound&&!s.mute&&s.speech) talk=true;
  const [now,old]=around(i,o); if(old&&deck.own.dataset.f===old.wav&&deck.tail.dataset.f!==old.wav) [deck.own,deck.tail]=[deck.tail,deck.own];  // it plays on where it is
  const fx=heardIn("fx"); hold(deck.own,now?.wav,now?.at,now?.vol*fx); hold(deck.tail,old?.wav,old?.at,old?.vol*fx);
  const x=!(t?.sound&&!s.mute)&&s.air; hold(deck.air,x&&x.wav,x?(F.scenes.slice(0,i).reduce((sum,y,n)=>sum+(y.air?.wav===x.wav&&!(plays(y)?.sound&&!y.mute)?span(y,n):0),0)+o)%x.sec:0,s.vol/100*.35*part(st.vol_sfx)*fx);  // the sound of the place goes on where it stopped, as in tracks() of film.py
  for(const [id,a] of laid) if(!F.sounds.some(x=>x.id===id)){a.pause(); laid.delete(id);}
  for(const x of F.sounds){
    const p=T-x.at, on=p>=0&&p<x.len, come=ramp(x,"fade_in"), away=ramp(x,"fade_out"); if(on&&x.talk) talk=true; if(!on&&!laid.has(x.id)) continue; if(!laid.has(x.id)) laid.set(x.id,new Audio());
    hold(laid.get(x.id),on&&x.wav,x.from+p,heardIn("own")*part(x.vol)*(x.talk?part(st.vol_voice):.7*part(st.vol_sfx))*Math.min(1,come?p/come:1,away?(x.len-p)/away:1));
  }
  const m=st.music&&F.music; hold(deck.music,m?.wav,m?T%m.sec:0,heardIn("music")*(talk?.35:.85)*part(st.vol_music)*Math.min(1,(planned()-T)/2));
}
function tick(now){
  if(!rolling) return; if(page!=="film"||!onFilm()) return roll(false);
  const film=finished(), all=planned(), passed=haste*Math.max(0,Math.min(.25,(now-ticked)/1000));  // a frame can carry a time from before the click
  ticked=now;
  if(film) T=Math.min(all,film.currentTime);
  else{
    const i=clipAt(T), s=F.scenes[i], t=plays(s), v=t&&$("#screen .rough>video.on"), begin=starts()[i];
    if(!v||v.error) T+=passed;
    else if(v.ended) T=begin+span(s,i)+1e-5;
    else if(!v.paused&&!v.seeking&&v.readyState>2) T=Math.max(T,begin+v.currentTime-first(t,i));  // the picture is the clock; it waits while a clip loads
    if(T>=all-.001){T=all; return roll(false);}
    show(); sounds();
  }
  follow(true); looped=requestAnimationFrame(tick);
}
const filmOn=()=>{const was=board; watching=true; board=false; if(was) paint(); else paintView();};  // the film comes on show; from the board, its timeline too
function roll(on=!rolling){
  if(on){
    if(F.scenes.every(bare)) return; if(playing) hear(playing); if(!onFilm()) filmOn();
    if(T>=planned()-.05) seek(0);
    // Safari on iPhone plays a sound by itself only when its player was loaded during a tap, and this is one
    for(const x of F.sounds) if(!laid.has(x.id)) laid.set(x.id,new Audio());
    for(const a of [...Object.values(deck),...laid.values()]) if(!a.dataset.f) a.load();
  }
  const film=finished(); if(!on) haste=1; rewind=0; rolling=on; cancelAnimationFrame(looped); mute(); if(film) film.playbackRate=haste;
  if(film){if(on&&film.paused) film.play().catch(()=>{}); else if(!on&&!film.paused) film.pause();} else show();
  ticked=performance.now(); if(on) looped=requestAnimationFrame(tick); paintTools(); follow();
}
function reel(by){ // J K L, as in every editing program: again is faster
  if(!by) return roll(false); if(F.scenes.every(bare)) return;
  if(by>0){if(rolling){haste=haste<2?haste*2:haste; const film=finished(); if(film) film.playbackRate=haste;} else roll(true); return;}
  const faster=rewind?Math.min(4,rewind*2):1; if(rolling) roll(false); cancelAnimationFrame(looped); rewind=faster; let was=performance.now();
  const step=now=>{if(!rewind||rolling||page!=="film") return; const t=T-rewind*Math.min(.25,(now-was)/1000); was=now; seek(t); if(t<=0){rewind=0; return;} looped=requestAnimationFrame(step);}; looped=requestAnimationFrame(step);  // without sound
}
function seek(t){ // the play head goes here
  T=Math.max(0,Math.min(planned(),t)); if(!onFilm()) filmOn();
  const film=finished(); if(film) film.currentTime=T; else show(); if(!film&&rolling) sounds(); follow(true);
}
function still(){rewind=0; if(rolling) roll(false); mute();}
// the film's own player and the play head go together; these events do not bubble
for(const kind of ["play","pause","seeking","seeked","timeupdate"]) document.addEventListener(kind,e=>{
  const v=e.target; if(page!=="film"||!v.matches?.("#screen video")) return;
  if(v.closest(".rough")){if(kind==="seeked"&&!rolling&&v.matches(".on,.was")) show(spot); return;}
  if(v===finished()){
    if(kind==="play"&&!rolling) roll(true); else if(kind==="pause"&&rolling&&!v.seeking) roll(false); else if(!rolling&&kind!=="play"){T=Math.min(planned(),v.currentTime); follow();}
  }else if(sel&&kind==="timeupdate"&&!onFilm()){const i=F.scenes.indexOf(scene()), t=current(scene()); if(t){T=Math.min(planned(),starts()[i]+Math.max(0,Math.min(span(scene(),i),v.currentTime-first(t,i)))); follow();}}
},true);
document.addEventListener("visibilitychange",()=>{if(document.hidden&&rolling&&!finished()) roll(false);});
