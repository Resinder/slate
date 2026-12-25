"use strict";
// The play head, and playing a film before it is rendered: the browser shows the clips, voices and music one after another.
// The levels are close to those of the finished film (master_mix in pipeline.py); titles come with the render, and a few transitions look a little different there.
let T=0;                                                    // the play head, in seconds of the film
let watching=false;                                         // the viewer shows the film although a scene is selected
let rolling=false, ahead=false, ticked=0, looped=0, spot=0, viewer="";  // ahead: changed since the server last said what is rendered; spot: the time on show
const deck={line:new Audio(),own:new Audio(),tail:new Audio(),music:new Audio()}, laid=new Map();  // laid: a player for each sound of tones.js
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
const rough=()=>!(F.built&&!ahead);
const onFilm=()=>watching||!sel&&!board;
const finished=()=>onFilm()&&!rough()?$("#screen>video"):null;  // the rendered film, when that is what the viewer shows

function moved(s,p){ // the camera move over a photo at p (0–1), as the render makes it
  const path=O.glides[s.motion]; if(!path) return "none";
  const k=s.motion==="crash zoom"?Math.max(0,Math.min(1,(p-.15)/.08)):p, [z,x,y]=path[0].map((a,n)=>a+(path[1][n]-a)*k);
  return `scale(${z}) translate(${-(1-1/z)*x*100}%,${-(1-1/z)*y*100}%)`;
}
function mixed(name,p){ // how a transition looks at p (0-1): the new picture, the one before under it, what is behind both
  const q=p*100, ease=x=>{x=Math.max(0,Math.min(1,x)); return x*x*(3-2*x);}, late=p*(1-ease(1-p/.8)), gone=`opacity:${1-ease(5*p)}`;  // the paces are those of ffmpeg's xfade
  return {"through black":[`opacity:${late}`,gone],"through white":[`opacity:${late}`,gone,"#fff"],"blur":[`opacity:${p};filter:blur(${3-3*p}cqw)`,`filter:blur(${3*p}cqw)`],
    "smooth":[`mask-image:linear-gradient(to left,#000 ${q*1.4-40}%,transparent ${q*1.4}%)`],"wipe":[`clip-path:inset(0 0 0 ${100-q}%)`],"slide":[`translate:${100-q}%`,`translate:${-q}%`],"push up":[`translate:0 ${100-q}%`,`translate:0 ${-q}%`],
    "circle":[`mask-image:radial-gradient(circle,#000 ${3*q-150}%,transparent ${3*q-50}%)`],"zoom":[`opacity:${1-ease(2-2*p)}`,`scale:${1/Math.max(.05,ease(1-2*p))}`]}[name]||[`opacity:${p}`];
}
function cue(v,at){ // the video stands at this time, or goes on from there
  const off=Math.abs(v.currentTime-at);
  if(rolling){if(v.paused&&!v.ended) v.play().catch(()=>{}); if(off>.3&&!v.seeking) v.currentTime=at;}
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
  for(const el of [...vids,...photos]){el.classList.toggle("on",el===on); el.classList.toggle("was",el===was); el.style.cssText=(el===on?look[0]:el===was?look[1]:"")||""; if(el!==on&&el!==was&&el.pause&&!el.paused) el.pause();}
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
function sounds(){ // what is heard at the play head
  const i=clipAt(T), s=F.scenes[i], st=F.settings, o=T-starts()[i], t=plays(s), l=spoken(s), part=x=>x/100;
  const hold=(a,file,at,vol)=>{
    if(!file){a.pause(); return false;}
    if(a.dataset.f!==file){a.dataset.f=file; a.src=url(file); a.currentTime=Math.max(0,at); a.volume=0;}
    vol=Math.max(0,Math.min(1,vol)); a.volume+=Math.max(-.08,Math.min(.08,vol-a.volume));  // no clicks
    if(a.paused&&!a.ended) a.play().catch(()=>{}); if(!a.seeking&&Math.abs(a.currentTime-at)>.15){a.currentTime=at; if(a.ended) a.play().catch(()=>{});}
    return true;
  };
  const at=l&&lineAt(s,i,o);
  let talk=hold(deck.line,l&&at>=0&&at<l.sec&&l.wav,at,part(st.vol_voice));
  const own=t?.sound&&!s.mute, from=(t?ends(t)[0]:0)+o; if(own&&s.speech) talk=true;
  hold(deck.own,own?t.sound:st.sfx&&s.effect?.fresh&&s.effect.wav,from,part(s.vol)*(own&&s.speech?part(st.vol_voice):.7*part(st.vol_sfx)));
  const b=F.scenes[i-1], bt=b&&plays(b), left=bt?Math.min(mixOf(s,i),ends(bt)[1]):0, dying=o<left&&(bt.sound?!b.mute&&bt.sound:st.sfx&&b.effect?.fresh&&b.effect.wav);  // the clip before dies away under a transition
  hold(deck.tail,dying,bt?.sec-(bt?ends(bt)[1]:0)+o,part(b?.vol)*(1-o/left)*(bt?.sound&&b.speech?part(st.vol_voice):.7*part(st.vol_sfx)));
  for(const [id,a] of laid) if(!F.sounds.some(x=>x.id===id)){a.pause(); laid.delete(id);}
  for(const x of F.sounds){
    const p=T-x.at, on=p>=0&&p<x.len, soft=x.fade?Math.min(1,x.len/2):0; if(on&&x.talk) talk=true; if(!on&&!laid.has(x.id)) continue; if(!laid.has(x.id)) laid.set(x.id,new Audio());
    hold(laid.get(x.id),on&&x.wav,x.from+p,part(x.vol)*(x.talk?part(st.vol_voice):.7*part(st.vol_sfx))*(soft?Math.min(1,p/soft,(x.len-p)/soft):1));
  }
  const m=st.music&&F.music; hold(deck.music,m?.wav,m?T%m.sec:0,(talk?.35:.85)*part(st.vol_music)*Math.min(1,(planned()-T)/2));
}
function tick(now){
  if(!rolling) return; if(page!=="film"||!onFilm()) return roll(false);
  const film=finished(), all=planned(), passed=Math.max(0,Math.min(.25,(now-ticked)/1000));  // a frame can carry a time from before the click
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
function roll(on=!rolling){
  if(on){
    if(F.scenes.every(bare)) return; if(playing) hear(playing); if(!onFilm()){watching=true; paintView();}
    if(T>=planned()-.05) seek(0);
    // Safari on iPhone plays a sound by itself only when its player was loaded during a tap, and this is one
    for(const x of F.sounds) if(!laid.has(x.id)) laid.set(x.id,new Audio());
    for(const a of [...Object.values(deck),...laid.values()]) if(!a.dataset.f) a.load();
  }
  const film=finished(); rolling=on; cancelAnimationFrame(looped); mute();
  if(film){if(on&&film.paused) film.play().catch(()=>{}); else if(!on&&!film.paused) film.pause();} else show();
  ticked=performance.now(); if(on) looped=requestAnimationFrame(tick); paintTools(); follow();
}
function seek(t){ // the play head goes here
  T=Math.max(0,Math.min(planned(),t)); if(!onFilm()){watching=true; paintView();}
  const film=finished(); if(film) film.currentTime=T; else show(); if(!film&&rolling) sounds(); follow(true);
}
function still(){if(rolling) roll(false); mute();}
// the film's own player and the play head go together; these events do not bubble
for(const kind of ["play","pause","seeking","seeked","timeupdate"]) document.addEventListener(kind,e=>{
  const v=e.target; if(page!=="film"||!v.matches?.("#screen video")) return;
  if(v.closest(".rough")){if(kind==="seeked"&&!rolling&&v.matches(".on,.was")) show(spot); return;}
  if(v===finished()){
    if(kind==="play"&&!rolling) roll(true); else if(kind==="pause"&&rolling&&!v.seeking) roll(false); else if(!rolling&&kind!=="play"){T=Math.min(planned(),v.currentTime); follow();}
  }else if(sel&&kind==="timeupdate"&&!onFilm()){const i=F.scenes.indexOf(scene()), t=current(scene()); if(t){T=Math.min(planned(),starts()[i]+Math.max(0,Math.min(span(scene(),i),v.currentTime-first(t,i)))); follow();}}
},true);
document.addEventListener("visibilitychange",()=>{if(document.hidden&&rolling&&!finished()) roll(false);});
