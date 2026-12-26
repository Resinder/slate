"use strict";
// Leave out the start or the end of a take, without a new render. t.trim: the seconds left out at both ends; the clip itself stays whole.
const KEEP=0.5;                                             // as in film.py: a take keeps at least this many seconds
const ends=t=>t?.trim||[0,0];
const lasts=t=>t?t.sec-ends(t)[0]-ends(t)[1]:0;             // seconds of a take that are in the film
const trims=s=>s.takes.map(t=>t.trim||null);
const setTrims=(s,all)=>s.takes.forEach((t,n)=>{if(all[n]) t.trim=all[n]; else delete t.trim;});
const secs=x=>x.toFixed(1)+" s";
let trimmedAt=0;                                            // one drag, or a held arrow key, is one step to undo

function paintTrim(s,t){ // the handles keep their markup while they move, so a save in the middle of a drag does not take them away
  const box=$("#trim"), i=F.scenes.indexOf(s), all=t&&Math.round(t.sec*(t.fps||32)), run=busy();
  if(!t||t.sec<=KEEP) return put(box,"");
  const [a,b]=ends(t).map(x=>Math.round(x*(t.fps||32))), chained=i&&s.continues&&!t.source, after=F.scenes[i+1], follows=after?.continues&&after.take!==null&&!current(after).source;
  const handle=(n,name,off)=>`<input type="range" min="0" max="${all}" data-trim="${n}" data-k="trim${n}" aria-label="${name}" aria-describedby="trimsay"${off||run?" disabled":""}>`;
  put(box,`<div class="cut" style="--pic:url('${url(t.thumb)}')"><i></i>${handle(0,"Start of the scene",chained&&!a)}${handle(1,"End of the scene")}</div><div class="cuts small"><span id="trimmed"></span><button class="quiet" data-act="untrim" data-k="untrim"${run?" disabled":""}>Show all</button></div><div id="trimsay" class="small" aria-live="polite"></div>`);
  const [from,to]=box.querySelectorAll("input"), cut=box.firstChild; from.value=a; to.value=all-b;
  from.ariaValueText=`${secs(ends(t)[0])} left out at the start`; to.ariaValueText=`${secs(ends(t)[1])} left out at the end`;
  cut.style.setProperty("--a",a/all); cut.style.setProperty("--b",b/all); box.querySelector("button").hidden=!a&&!b;
  put($("#trimmed"),a||b?`<b>${secs(lasts(t))}</b> of ${secs(t.sec)}`:"Drag the ends to trim");
  put($("#trimsay"),(s.lost?`<p class="warn">The spoken line is cut off: ${secs(s.lost)} of it do not fit.</p>`:"")
    +(after?.broken&&follows?`<p class="warn">Scene ${i+2} no longer starts where this one ends. <button data-act="pick" data-id="${after.id}">Go to scene ${i+2}</button></p>`:follows?`<p class="dust">Scene ${i+2} goes on from the last frame here. Trim the end, and one of the two has to be made again.</p>`:"")
    +(chained&&!a?`<p class="dust">The start stays: it goes on from the last frame of scene ${i}.</p>`:""));
}
function trimmed(n,at){ // a handle was moved to this frame
  const s=scene(), t=current(s), fps=t.fps||32, all=Math.round(t.sec*fps), most=Math.max(0,Math.floor((t.sec-KEEP)*fps)), cut=ends(t).map(x=>Math.round(x*fps));
  if(Date.now()-trimmedAt>1000) snap(); trimmedAt=Date.now(); ahead=true;
  cut[n]=Math.max(0,Math.min(most-cut[1-n],n?all-at:at)); t.trim=cut.some(Boolean)?cut.map(x=>x/fps):undefined;
  const v=$("#screen video"); if(v){v.pause(); v.currentTime=((n?all-cut[1]-1:cut[0])+0.5)/fps;}  // the first or last frame that stays
  paintTrim(s,t); paintStrip(); dirty();
}
// a single take plays from its new start to its new end, again and again
function keepInside(v){
  const t=sel&&current(scene()); if(!t?.trim||v.paused||!v.isConnected||v._loop||onFilm()) return;
  v._loop=requestAnimationFrame(()=>{v._loop=0; keepInside(v);});
  const [a,b]=ends(t); if(!v.seeking&&(v.currentTime<a-0.05||v.currentTime>=t.sec-b)) v.currentTime=a;
}
document.addEventListener("play",e=>{if(e.target.matches("#screen video,#shown video")) keepInside(e.target);},true);
const trimActs={untrim:()=>{change(()=>{delete current(scene()).trim;}); $("#trim input:enabled")?.focus(); const v=$("#screen>video"); if(v?.paused) v.play();}};
