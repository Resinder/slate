"use strict";
// Search, in the menu and with Ctrl+K: one field for what was made and kept, pages and settings, the scenes of the open film, and the help.
// It looks in the page itself. What it has not loaded yet comes in while the dialog is open; a list that does not arrive is left out.
let hunt=null;                           // {all: what does not change while it is open, rows: what fits, at: the chosen one}
const CAPS={"This film":6,"Go to":6,"Latest work":6,"Your work":6,"Projects":4,"Library":5,"Brands":4,"Presets":4,"Workflows":4,"Help":4};  // in this order when they fit equally well
const TAGS={film:"movie story synopsis narrated",ad:"commercial advert spot product campaign",edit:"cut footage editor trim recordings",video:"clip animate restyle motion",picture:"image photo draw illustration",logo:"sign emblem brand",poster:"flyer banner print social post",object:"model mesh glb print turntable",music:"song score sound effect tune",voice:"narration speech tts read aloud clone",dub:"translate translation language subtitles",flow:"comfyui workflow json",notes:"client customer feedback comments approve approval send for review",  // other words for the rooms
  look:"style model",cast:"people characters places things face",text:"captions subtitles title logo end card brand",story:"writer script openings shorter",finish:"format resolution sharpness effects"};  // and for the settings of a film
const macKeys=/Mac|iPhone|iPad/.test(navigator.platform), keysHere=s=>macKeys?s.replace(/Ctrl[+ ]Y/,"⇧⌘Z").replace(/Ctrl\+?/g,"⌘").replace(/^Del$/,"⌫"):s;

// waits until a page is there: ready() gives what is needed of it
async function reach(to,ready){
  if(location.hash!==to) location.hash=to;
  for(let i=0;i<60;i++){await new Promise(r=>setTimeout(r,50)); if(location.hash!==to) return; const got=ready(); if(got) return got;}
}
const toSpot=(to,at)=>async()=>{ // a part of a page that is folded or stands far down
  const el=await reach(to,()=>$(at)?.firstElementChild&&$(at)); if(!el) return; const fold=el.querySelector("details"); if(fold) fold.open=true;
  el.scrollIntoView({block:"start",behavior:calm.matches?"auto":"smooth"}); (el.querySelector("summary,button,a,input")||app).focus({preventScroll:true});
};
const helpOpen=async()=>{await guideLoad(); if(!guide.open){guide.key=guideKey(); guideOpen(true);}};

// everything that can be found: group, picture, name, a line below it, other words for it, what happens then
const SETS="Settings of this film";
function huntAll(){
  const all=[], add=(group,pic,name,line,words,run,img="")=>all.push({group,pic,name,line,words,run,img}), at=to=>()=>go(to);
  if(page==="film"&&F){
    PANELS.filter(([v])=>v!=="story"||F.mode!=="edit").forEach(([v,pic,name])=>add("This film",pic,name,SETS,TAGS[v]||"",()=>acts.panel({dataset:{v}})));
    F.scenes.forEach((s,i)=>add("This film","scenes",`${F.mode==="edit"?"Clip":"Scene"} ${i+1}`,s.narration||s.visual,`${s.visual} ${s.narration} ${s.text||""}`,()=>pick(s.id)));
  }
  add("Go to","home","Home","Everything you can make","start",at("#/"));
  ROOMS.forEach(r=>add("Go to",r.pic,r.name,r.line,"new make "+TAGS[r.id],at("#/make/"+r.id)));
  [["#/work","Your work","work","Everything you made","files folder films"],["#/library","Library","story","People, places, things and voices","characters clone face voice cast"],["#/brands","Brands","look","Logo, colours and voice of a company","corporate identity"],["#/models","Models","models","What draws, films, speaks and composes","download checkpoint"],["#/setup","Setup","mix","What Slate Studio needs, folders and accounts","settings options install"]].forEach(([to,name,pic,line,words])=>add("Go to",pic,name,line,words,at(to)));
  [["Accounts and keys","person","Civitai and Hugging Face","#accounts","api key token login"],["On other devices","phone","Open Slate Studio on a phone, a tablet or another computer","#phones","mobile qr code scan wifi remote device"],["Connect other tools","flow","Claude, Cursor, n8n, scripts","#connect","api mcp make key"],["Backup","download","Save what you keep, or bring it back","#backup","restore export another computer"],["Where your films are","work","Put them on another disk","#filmsat","move folder drive space full external"],["Folders","work","Where programs and models are","#where","path disk drive comfyui"],["Updates of Slate Studio","redo","Which version this is","#version","new upgrade"]].filter(()=>!FAR)
    .forEach(([name,pic,line,spot,words])=>add("Go to",pic,name,line,words,toSpot("#/setup",spot)));
  add("Go to","spark","Find more models","On Civitai and Hugging Face","download add-on lora checkpoint",()=>acts.showfits());
  add("Go to","trash","Recently deleted","Bring something back","undo restore trash bin",()=>acts.trash());
  add("Go to","spark","Being made","What runs, what waits, and how to stop it","queue jobs render progress order",()=>acts.jobs());
  add("Go to","mix","Engines","Start or stop them, and what uses the memory","gpu vram log",()=>acts.settings());
  add("Go to","help","Problem report","To copy, when something goes wrong","error bug log support",()=>acts.report());
  for(const x of work){const r=ROOMS.find(r=>r.id===x.room), made=`${r.name}, ${madeOn(x.at)}`; add("Your work",r.pic,x.title,x.title===made?"No name yet":made,`${x.asked?.topic||""} ${x.about||""} ${x.project||""}`,at(x.href),x.thumb?url(x.thumb):x.room==="poster"?`/poster/${x.id}/wide.jpg?w=640&v=${x.at}`:x.room==="logo"?logoFile(x,"colour","svg"):"");}
  for(const p of projectNames()) add("Projects","work",p,things(work.filter(x=>x.project===p).length),"client campaign folder",()=>openProject(p));
  for(const e of kept) add("Library",SORTS[e.kind][1],e.name,keptLine(e),keptWords(e),async()=>{if(await reach("#/library",()=>page==="library"&&$("#kept").firstChild&&kept.some(x=>x.id===e.id))) openEntry(e.id);},e.image?url(e.small):"");
  for(const b of brandList()) add("Brands","look",b.name,"Brand","",at("#/brands/"+b.id));
  for(const p of presets) add("Presets","spark",p.name,`Start a film with it. ${presetLine(p)}`,p.style,async()=>{if(await reach("#/make/film",()=>page==="films"&&$("[data-act=presets]"))) usePreset(p.id);});
  for(const w of hunt.flows) add("Workflows","flow",w.name,"Workflow","comfyui",at("#/make/flow/"+w.id));
  for(const p of guide.parts||[]) add("Help","ask",p.title,p.text.split(/\n|(?<=\.) /)[0],p.text,async()=>{await helpOpen(); guide.reply={parts:[p.id],why:"found"}; paintReply(); $("#guidereply").scrollIntoView({block:"nearest"});});
  return all;
}
function huntFits(asked){
  const typed=folded(asked).trim(), n=typed.split(/\s+/).length;
  if(!typed) return hunt.all.filter(x=>x.group==="Your work").slice(0,CAPS["Latest work"]).map(x=>({...x,group:"Latest work"}));
  const rank=x=>{const name=folded(x.name); return name.startsWith(typed)?0:(" "+name).includes(" "+typed)?1:hasWords(name,asked)?2:(x.group==="Go to"||x.line===SETS)&&(" "+x.words).includes(" "+typed)?1:3;};
  const found=hunt.all.filter(x=>hasWords(`${x.name} ${x.words}`,asked)).map(x=>({...x,rank:rank(x)})), best=g=>Math.min(...found.filter(x=>x.group===g).map(x=>x.rank));
  const rows=Object.keys(CAPS).filter(g=>found.some(x=>x.group===g)).sort((a,b)=>best(a)-best(b)).flatMap(g=>{
    const of=found.filter(x=>x.group===g).sort((a,b)=>a.rank-b.rank), more=g==="Your work"&&of.length>CAPS[g];
    return [...of.slice(0,CAPS[g]),...more?[{group:g,pic:"right",name:`All ${of.length} in Your work`,line:"",run:()=>{seeking=asked; showing=wearing=inProject=""; go("#/work");}}]:[]];});
  if(n>1||!rows.length) rows.push({group:"Ask",pic:"ask",name:`Ask Slate: “${asked.trim()}”`,line:"The writer answers from the help, in your language",run:async()=>{await helpOpen(); const f=$("#helpform"); f.elements.question.value=asked.trim(); askSlate(f);}});
  return rows;
}
function paintHunt(fresh){ // fresh: other words, so the best one is chosen; else the chosen one stays while more comes in
  const box=$("#hits"), input=$("#hunt"); if(!hunt||!box) return; const was=hunt.rows[hunt.at];
  hunt.rows=huntFits(input.value); hunt.at=fresh||!was?0:Math.max(0,hunt.rows.findIndex(x=>x.group===was.group&&x.name===was.name&&x.line===was.line));
  const groups=[...new Set(hunt.rows.map(x=>x.group))];
  put(box,groups.map((g,k)=>`<div role="group" aria-labelledby="hits${k}"><b id="hits${k}">${g}</b>${hunt.rows.map((x,i)=>x.group!==g?"":`<div role="option" id="hit${i}" data-act="hit" data-n="${i}"><span class="pic">${x.img?`<img src="${esc(x.img)}" alt="" loading="lazy">`:icon(x.pic)}</span><span><strong>${esc(x.name)}</strong>${x.line?`<small>${esc(x.line)}</small>`:""}</span></div>`).join("")}</div>`).join("")
    ||`<p class="dust">Type a name, a page, or a question.</p>`);
  $("#hitcount").textContent=input.value.trim()?`${hunt.rows.length} found`:""; huntAt(hunt.at,fresh);
}
function huntAt(n,scroll=true){
  hunt.at=n; $("#hits").querySelectorAll("[role=option]").forEach(el=>el.setAttribute("aria-selected",+el.dataset.n===n));
  const el=$("#hit"+n); if(el){$("#hunt").setAttribute("aria-activedescendant",el.id); if(scroll) n?el.scrollIntoView({block:"nearest"}):$("#hits").scrollTo(0,0);} else $("#hunt").removeAttribute("aria-activedescendant");
}
async function huntRun(n){const x=hunt?.rows[n]; if(!x) return; await closed(); try{await x.run();}catch(e){oops(e);}}
function huntOpen(){
  const d=$("#dialog"); if(d.open||!O||!M) return; hunt={all:[],rows:[],at:0,flows:[]};
  d.className="hunt"; d._html=null; d.onclose=()=>{hunt=d.onclose=null; d.className=""; d.innerHTML="";};
  d.innerHTML=`<div class="huntfor">${icon("search")}<input type="search" id="hunt" role="combobox" aria-expanded="true" aria-controls="hits" aria-autocomplete="list" aria-label="Search everything" placeholder="Search everything, or ask" autocomplete="off" spellcheck="false" maxlength="200"><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>
    <div id="hits" role="listbox" aria-label="Found"></div><p id="hitcount" class="sr" role="status"></p><p class="huntkeys dust small" aria-hidden="true"><span><kbd>↑ ↓</kbd> choose</span><span><kbd>Enter</kbd> open</span><span><kbd>Esc</kbd> close</span></p>`;
  const input=$("#hunt"), mine=hunt; input.oninput=()=>paintHunt(true);
  input.onkeydown=e=>{
    const last=hunt.rows.length-1, to={ArrowDown:hunt.at<last?hunt.at+1:0,ArrowUp:hunt.at?hunt.at-1:last}[e.key];
    if(to!==undefined&&last>=0){e.preventDefault(); huntAt(to);} else if(e.key==="Enter"&&!e.isComposing){e.preventDefault(); huntRun(hunt.at);}
  };
  const came=()=>{if(hunt!==mine) return; hunt.all=huntAll(); paintHunt(false);}; d.showModal(); came(); input.focus();
  for(const load of [loadWork(),refetch(),api("/presets").then(r=>{presets=r.items;}),api("/flows").then(r=>{mine.flows=r.items;}),guideLoad()]) load.then(came,()=>{});
}
Object.assign(acts,together(acts,{lookup:huntOpen,hit:b=>huntRun(+b.dataset.n)}));
document.addEventListener("keydown",e=>{
  if(!(e.ctrlKey||e.metaKey)||e.shiftKey||e.altKey||e.key.toLowerCase()!=="k") return;
  e.preventDefault(); if(hunt) $("#dialog").close(); else huntOpen();
});
