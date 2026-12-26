"use strict";
// The way in: the rooms of the studio and the menu that leads to them, the first page, a tile for whatever was made (all of them: works.js), and what a file can be used for.
// A room makes one kind of thing. mode: what the writer plans (a film has its pages in app.js); kind: what /generate calls it (quick.js); page: it has its own.
const ROOMS=[
  {id:"film",name:"Film",pic:"scenes",mode:"film",line:"From an idea to a finished film with voices and music",door:"looks/modern-cinema"},
  {id:"ad",name:"Ad",pic:"ad",mode:"ad",line:"A spot with your product, logo and call to action",door:"looks/commercial"},
  {id:"edit",name:"Edit",pic:"cut",mode:"edit",line:"Your own videos, photos and music on a timeline",door:"looks/35-mm-film"},
  {id:"video",name:"Video",pic:"motion",kind:"video",line:"One clip, a photo that moves, or a new look for your own",door:"looks/science-fiction"},
  {id:"picture",name:"Picture",pic:"picture",kind:"image",line:"Draw one, or change one you have",door:"looks/watercolour"},
  {id:"logo",name:"Logo",pic:"logo",kind:"logo",line:"A mark and a name that stay sharp at any size",door:"logos"},
  {id:"poster",name:"Poster",pic:"poster",kind:"poster",line:"One design in every size, for print and social",door:"posters"},
  {id:"object",name:"3D",pic:"object",kind:"object",line:"An object to turn around, from words or a photo",door:"objects"},
  {id:"music",name:"Music",pic:"music",kind:"music",line:"A song or a score, with or without singing"},
  {id:"voice",name:"Voice",pic:"voice",kind:"voice",line:"A text, spoken by any voice, also by your own"},
  {id:"dub",name:"Dubbing",pic:"globe",kind:"dub",page:id=>id?dubPage(id):dubsPage(),line:"Your video or recording in another language"},
  {id:"flow",name:"Workflow",pic:"flow",kind:"flow",page:id=>flowPage(id),line:"Your own ComfyUI workflows, as simple forms",draw:()=>wired()},
];
const MENU=[["Make",ROOMS.map(r=>["#/make/"+r.id,r.name,r.pic])],["Keep",[["#/work","Your work","work"],["#/library","Library","story"],["#/brands","Brands","look"]]],["Studio",[["#/models","Models","models"],["#/setup","Setup","mix"]]]];
const roomOf=kind=>ROOMS.find(r=>r.kind===kind), madeIn=mode=>ROOMS.find(r=>r.mode===mode)||ROOMS[0];
function paintMenu(){
  const at=location.hash.split("/").slice(0,3).join("/")||"#/", link=([to,name,pic])=>`<a href="${to}" data-k="${to}"${to===at||at.startsWith(to+"/")?` aria-current="page"`:""}>${icon(pic)}<span>${name}</span></a>`;
  put($("#lookup"),icon("search")); $("#lookup").title=keysHere("Search (Ctrl+K)"); put($("#rooms"),`<button type="button" class="lookup" data-act="lookup" data-k="lookup" aria-keyshortcuts="Control+K Meta+K">${icon("search")}<span>Search</span><kbd aria-hidden="true">${keysHere("Ctrl K").replace("⌘ ","⌘")}</kbd></button>`+link(["#/","Home","home"])+MENU.map(([name,list])=>`<div class="${name.toLowerCase()}" role="group" aria-label="${name}"><b aria-hidden="true">${name}</b>${list.map(link).join("")}</div>`).join(""));
  const menu=$(".menu"); if(menu.scrollHeight>menu.clientHeight) $("#rooms [aria-current]")?.scrollIntoView({block:"nearest"});
}
const go=to=>{if(location.hash===to) route(); else location.hash=to;};

// ================= what was made: films and everything else as one kind of tile =================
const filmWork=f=>({id:f.fid,room:madeIn(f.mode).id,file:f.file,href:"#/film/"+f.fid,title:f.title,at:f.mtime,brand:f.brand,about:f.about,starred:f.starred,project:f.project,running:f.status==="running",badge:clock(f.seconds),thumb:f.thumb,seen:!!(f.thumb||f.file),
  line:`${f.status==="running"?`<span class="live">Rendering</span>`:f.mode==="edit"&&f.status!=="done"?"Not finished yet":STATUS[f.status]}, ${f.scenes} ${f.mode==="edit"?"clip":"scene"}${f.scenes===1?"":"s"}`,
  media:f.file?`<video src="${url(f.file)}" poster="${f.thumb?url(f.thumb):""}" preload="none" muted loop playsinline></video>`:f.thumb?`<img src="${url(f.thumb)}" alt="" loading="lazy">`:icon("scenes")});
const madeOn=at=>new Date(at*1000).toLocaleString("en-GB",{day:"numeric",month:"short",year:"numeric",hour:"2-digit",minute:"2-digit"});  // the name of what has none
const clipWork=x=>{const r=roomOf(x.kind), clear=x.asked?.cutout?` class="clear"`:""; return {...x,clear,nameless:!x.title,room:r.id,href:`#/make/${r.id}/${x.id}`,title:x.title||`${r.name}, ${madeOn(x.at)}`,line:r.name,thumb:x.type==="model"?x.id+".view.png":x.type==="image"&&x.kind!=="logo"?x.file:"",seen:true,
  media:x.kind==="logo"?`<img class="paper" src="${logoFile(x,"colour","svg")}" alt="" loading="lazy">`:x.kind==="poster"?`<img class="allbill" src="/poster/${x.id}/wide.jpg?w=640&v=${x.at}" alt="" loading="lazy">`:x.type==="model"?standing(x):x.type==="video"?`<video data-near src="${url(x.file)}#t=0.5" preload="none" muted loop playsinline></video>`:x.type==="image"?`<img${clear} src="${url(x.file)}" alt="" loading="lazy">`:`<img class="wave" src="/wave/${encodeURIComponent(x.file)}" alt="" loading="lazy">`};};
const dubWork=d=>({id:d.id,room:"dub",file:d.file,href:"#/make/dub/"+d.id,title:d.title,at:d.at,starred:d.starred,project:d.project,running:d.step!==null,seen:true,line:dubHow(d),media:d.sound?`<img class="wave" src="/wave/${encodeURIComponent(d.file||d.src)}?v=${d.at}" alt="" loading="lazy">`:`<video data-near src="${url(d.file||d.src)}#t=0.5" preload="none" muted loop playsinline></video>`});
const dayOf=at=>{const d=new Date(at*1000), now=new Date(); return d.toDateString()===now.toDateString()?"today":d.toLocaleDateString("en-GB",{day:"numeric",month:"short",...(d.getFullYear()===now.getFullYear()?{}:{year:"numeric"})});};
const tiled=new Map();                   // what the tiles on the page show, for their menu
const workTile=(x,line=x.line,now=false)=>tiled.set(x.id,x)&&(line=[line,!(page==="work"&&inProject)&&esc(x.project||""),page==="work"&&!x.nameless&&dayOf(x.at)].filter(Boolean).join(", "),`<article class="tile"><a href="${x.href}" data-k="w${x.id}"${now?` aria-current="true"`:""}><div class="pic">${x.media}${x.starred?`<span class="badge fave">${icon("star")}<span class="sr">Favourite</span></span>`:""}${x.badge?`<span class="badge">${x.badge}</span>`:""}</div>
  <h3>${esc(x.title)}</h3>${line?`<p class="dust small">${line}</p>`:""}</a>${/\.(wav|mp3|flac)$/.test(x.file||"")?`<div class="onpic">${listen(x.file,"Listen to "+esc(x.title.slice(0,60)))}</div>`:""}${page==="work"?pickButton(x):""}<button class="icon" popovertarget="deeds" data-act="tilemenu" data-id="${x.id}" data-k="t${x.id}" aria-haspopup="menu" title="Rename, download, project, delete" aria-label="More for ${esc(x.title.slice(0,60))}">${icon("more")}</button></article>`);
// A list can hold thousands of tiles: they come onto the page a stretch at a time, as its end comes near (put() watches the button), or by the button. A page has one such list.
const STRETCH=60; let tilesUpTo=STRETCH, longList=null;  // how many tiles stand there; {list, draw}
const tilesOf=(list,draw=x=>workTile(x))=>{longList={list,draw}; return `<div class="grid">${list.slice(0,tilesUpTo).map(draw).join("")}</div>${list.length>tilesUpTo?`<div class="more"><button type="button" data-act="showmore" data-k="showmore">Show more</button></div>`:""}`;};
const farther=new IntersectionObserver(all=>all.forEach(e=>{if(e.isIntersecting&&e.target.isConnected) grow(e.target);}),{rootMargin:"1200px",scrollMargin:"1200px"});
function grow(b){
  const row=b.closest(".more"), grid=row.previousElementSibling, from=tilesUpTo, {list,draw}=longList, was=tilesOf(list,draw); let box=row; while(!box._html) box=box.parentElement;
  tilesUpTo+=STRETCH; const now=tilesOf(list,draw); grid.insertAdjacentHTML("beforeend",list.slice(from,tilesUpTo).map(draw).join(""));
  box._html=box._html.replace(was,()=>now);  // so that the next refresh finds nothing new and leaves the page alone
  grid.querySelectorAll("video[data-near][preload=none]").forEach(v=>near.observe(v)); if(document.activeElement===b) grid.children[from].querySelector("a").focus({preventScroll:true});
  farther.unobserve(b); if(list.length>tilesUpTo) farther.observe(b); else row.remove();  // watched anew, it says at once whether it is still near
  paintPicked();
}
// One menu for all tiles, outside the page, so that it stays while the page paints itself again. The browser opens and closes it (popovertarget); before that the click fills it.
const actsItem=(act,pic,name,id,more="")=>`<button type="button" class="quiet" role="menuitem" data-act="${act}" data-id="${id}"${more}>${icon(pic)}${name}</button>`;
const titled=x=>` data-title="${esc(x.title.slice(0,120))}"`;
function fillActs(b,html){
  const m=$("#deeds"), r=b.getBoundingClientRect(), low=r.top>innerHeight-r.bottom, wide=r.right>280; m.innerHTML=html; [...m.children].find(x=>!x.disabled).autofocus=true;
  Object.assign(m.style,{top:low?"auto":r.bottom+4+"px",bottom:low?innerHeight-r.top+4+"px":"auto",left:wide?"auto":"8px",right:wide?document.documentElement.clientWidth-r.right+"px":"auto",maxHeight:(low?r.top:innerHeight-r.bottom)-12+"px"});
  document.querySelector("[data-open]")?.removeAttribute("data-open"); b.dataset.open="";
}
const kitOf=x=>x.kind==="logo"||x.kind==="poster"?`/${x.kind}/${x.id}.zip`:x.file&&url(x.file);  // what Download gets
document.addEventListener("click",e=>{if(e.target.closest("#deeds")) $("#deeds").hidePopover();},true);   // first, so that the focus is back on the button before a dialog opens
document.addEventListener("toggle",e=>{if(e.target.id==="deeds"&&e.newState==="closed") document.querySelector("[data-open]")?.removeAttribute("data-open");},true);
document.addEventListener("keydown",e=>{
  if(!e.target.closest("#deeds")) return; const list=[...$("#deeds").children].filter(x=>!x.disabled), n=list.indexOf(document.activeElement), to={ArrowDown:(n+1)%list.length,ArrowUp:(n||list.length)-1,Home:0,End:list.length-1}[e.key]; if(to!==undefined){e.preventDefault(); list[to].focus();}
});
let work=[];                             // everything, the newest first
async function loadWork(){
  const [films,clips,dubs]=await Promise.all([api("/films"),api("/gallery"),api("/dubs"),loadSerials()]);
  work=[...films.items.map(filmWork),...clips.items.filter(x=>x.kind!=="dub").map(clipWork),...dubs.items.map(dubWork)].sort((a,b)=>b.at-a.at);
}
async function paintWork(){
  const here=page; try{await loadWork();}catch(e){if(page==="home") paintHome(); if(page===here&&!work.length) failed($(here==="home"?"#latest":"#all"),e); else if(page===here) pollTimer=setTimeout(paintWork,4000); return;} if(page!==here) return;
  if(page==="home") paintHome(); else paintAll();
  clearTimeout(pollTimer); if(work.some(x=>x.running)) pollTimer=setTimeout(paintWork,4000);
}

// ================= the first page =================
// a sound that nobody made yet, for the door of a room without one
const humming=n=>`<svg class="wave" viewBox="0 0 90 100" preserveAspectRatio="none" aria-hidden="true"><path d="${Array.from({length:90},(_,i)=>{const h=48*Math.max(.04,Math.abs(Math.sin(i*.9+n)*Math.cos(i*.23+n*2))*(.35+.65*Math.sin(Math.PI*i/90))); return `M${i+.5} ${(50-h).toFixed(1)}V${(50+h).toFixed(1)}`;}).join("")}"/></svg>`;
function homePage(){
  page="home"; document.title="Slate Studio";
  app.innerHTML=`<div class="page home"><div class="glow"></div><div class="mhead"><h1>What do you want to make?</h1><button type="button" data-act="start">${icon("upload")}Start from a file</button></div><div id="latest"></div><div id="doors"></div></div>`;
  if(work.length) paintHome(); paintWork();  // else the doors wait for the answer: the latest work stands above them and would push them away
}
function paintHome(){
  const door=(r,i)=>{const last=work.find(x=>x.room===r.id&&x.seen);
    return `<a class="door to${r.id}" href="#/make/${r.id}" data-k="d${r.id}">${last?last.media:r.door?`<img src="/static/examples/${r.door}.webp" alt="">`:r.draw?r.draw():humming(i)}<span><b>${r.name}</b>${r.line}</span></a>`;};
  put($("#doors"),ROOMS.map(door).join(""));
  glow($(".glow"),work.find(x=>x.thumb)?.thumb);
  put($("#latest"),work.length?`<div class="shelf"><h2>Pick up where you left off</h2><a href="#/work" class="dust small">See all ${work.length}</a></div><div class="grid">${work.slice(0,4).map(x=>workTile(x)).join("")}</div>`:"");
}

// ================= what a file can be used for =================
// One list for something made here and for the user's own file. room: where it goes; as: the field of that room's form that takes it; many: how many files at once; keep: an entry of the library; now: these fields, ordered at once.
const FILMS=[{room:"film",many:99,pic:"scenes",name:"Start a film with it"},{room:"ad",many:99,pic:"ad",name:"Start an ad with it"},{room:"edit",many:99,pic:"cut",name:"Edit it on a timeline"}];
const USES={
  image:[{room:"video",as:"file",pic:"motion",name:"Make it move"},{room:"picture",as:"file",pic:"pen",name:"Draw it differently"},{room:"picture",many:20,needs:"cutout",now:{kind:"image",cutout:true},pic:"cut",name:"Remove its background"},{room:"picture",as:"refs",many:4,needs:"references",pic:"plus",name:"Put it in a new picture"},{room:"poster",as:"file",pic:"poster",name:"Make a poster of it"},{room:"logo",as:"file",pic:"logo",name:"Make a logo of it"},{room:"object",as:"file",needs:"solid",pic:"object",name:"Make a 3D model of it"},...FILMS,{keep:"person",pic:"person",name:"Keep it in the library"}],
  video:[{room:"video",as:"file",tick:"restyle",needs:"change",pic:"look",name:"Change what is in it"},{room:"video",as:"file",pic:"sound",name:"Give it a voice, music or effects"},{room:"dub",as:"file",needs:"dub",pic:"globe",name:"Say it in another language"},...FILMS],
  logo:[{room:"video",as:"file",pic:"motion",name:"Make it move"},{room:"picture",as:"refs",many:4,needs:"references",pic:"plus",name:"Put it on something"},{room:"poster",as:"logo",pic:"poster",name:"Put it on a poster"}],
  poster:[{room:"video",as:"file",pic:"motion",name:"Make it move"},...FILMS],
  object:[{room:"picture",as:"refs",many:4,needs:"references",pic:"plus",name:"Put it in a new picture"},{room:"video",as:"file",pic:"motion",name:"Make it move"},{room:"poster",as:"file",pic:"poster",name:"Make a poster of it"},{keep:"object",pic:"story",name:"Keep it in the library"}],
  music:[{room:"music",as:"file",pic:"redo",name:"Play it differently"},{room:"edit",pic:"cut",name:"Put pictures to it"}],
  voice:[{room:"dub",as:"file",needs:"dub",pic:"globe",name:"Say it in another language"},{keep:"voice",pic:"voice",name:"Keep this voice in the library"}],
};
const usesOf=(kinds,n=1)=>(kinds.length>1?FILMS:USES[kinds[0]]).filter(u=>(u.many||1)>=n&&(!u.needs||can(u.needs)));
let carried=null;                        // {files,use}: on their way into a room
async function carry(files,use,from){  // from: what they are, when they were made here
  if(use.now){
    go("#/make/"+use.room); for(const f of files){const fd=new FormData(); Object.entries({...use.now,file:f}).forEach(([k,v])=>fd.append(k,v)); await order(fd);}
    return;
  }
  if(!use.keep){carried={files,use}; return go("#/make/"+use.room);}
  const [file]=files, got={file,name:file.name,url:URL.createObjectURL(file),invented:!!from?.asked&&!from.asked.files&&!from.asked.voice}; openEntry(); E.kind=use.keep; if(use.keep==="voice") setSound(got); else{Object.assign(E,{photo:got,touched:true}); paintEntry();}
}
function unpack(){ // the room is open
  if(!carried) return; const {files,use}=carried; carried=null; if(use.room==="edit") return startEdit(files); if(!use.as) return writing?toast("The writer is busy. Try again when the storyboard is ready."):addPics(files);
  const el=$(`#app form [name=${use.as}]`), t=new DataTransfer(); if(!el) return;
  files.forEach(f=>t.items.add(f)); el.files=t.files; el.dispatchEvent(new Event("change",{bubbles:true}));
  const box=$("#quick [name=restyle]"); if(box&&use.as==="file"){box.checked=!!use.tick; if(use.tick) box.closest("details").open=true;}
  $("#app form :is([name=topic],[name=to])").focus();
}
// Browsers and Windows know fewer kinds of files than the server can open, so these go by their names. The others go by what the browser says.
const ENDS={sound:"mp3 wav m4a m4b aac flac ogg oga opus wma amr 3ga aif aiff caf mka weba ac3 mp2",video:"mp4 mov m4v mkv webm avi wmv mpg mpeg mts m2ts 3gp flv ogv",image:"heic heif avif jp2"};
const kindOf=f=>{const end=f.name.split(".").at(-1).toLowerCase(), [type]=f.type.split("/"); return Object.keys(ENDS).find(k=>ENDS[k].split(" ").includes(end))||{audio:"sound",video:"video",image:"image"}[type]||"";};
const isSound=f=>kindOf(f)==="sound", isVideo=f=>kindOf(f)==="video";
const filesOf=kind=>`${kind==="sound"?"audio":kind}/*,.${ENDS[kind].replaceAll(" ",",.")}`;  // for a file field
let offered=[];                          // the user's own files and what they can be used for, in the dialog that asks
function offer(files){
  const saved=files.find(isFilm), backup=files.find(isBackup); if(saved) return openFilm(saved); if(backup) return bringBack(backup);
  if(files.length===1&&isFlow(files[0])) return flowTake(files[0]);
  const kinds=[...new Set(files.map(kindOf))], d=$("#dialog"); if(!files.length||d.open) return;
  if(kinds.includes("")) return toast("Slate Studio works with pictures, videos and sound.");
  if(kinds.includes("sound")&&files.length>1) return toast("One sound at a time, please.");
  const uses=kinds[0]==="sound"?[...USES.music,...USES.voice]:usesOf(kinds,files.length), show=URL.createObjectURL(files[0]), many=files.length>1; offered=[files,uses];
  d.className="offer"; d.onclose=()=>{URL.revokeObjectURL(show); d.innerHTML="";};
  d.innerHTML=`<div class="shead"><h2>What should happen with ${many?`these ${files.length} files`:"it"}?</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>
    ${kinds[0]==="sound"?`<audio src="${show}" controls aria-label="Your file"></audio>`:kindOf(files[0])==="video"?`<video src="${show}" controls muted playsinline aria-label="Your file"></video>`:`<img src="${show}" alt="">`}<p class="dust small">${esc(files.map(f=>f.name).join(", "))}</p>
    <div class="uses">${uses.map((u,i)=>`<button type="button" data-act="offered" data-n="${i}">${icon(u.pic)}${many?u.name.replace(/\bit\b/,"them").replace("its background","their backgrounds"):u.name}</button>`).join("")}</div>`;
  d.showModal(); d.querySelector(".uses button").focus();
}
const saveAs=x=>(x.title.slice(0,80).replace(/[^\p{L}\p{N} ]+/gu,"").trim()||"Slate Studio")+x.file.slice(x.file.lastIndexOf("."));
const saveFile=f=>{const a=Object.assign(document.createElement("a"),{href:URL.createObjectURL(f),download:f.name}); a.click(); setTimeout(()=>URL.revokeObjectURL(a.href),9000);};
async function fetched(x){ // something made here, as a file
  if(x.kind==="object") return new File([await solidSeen(x)],saveAs({...x,file:".png"}),{type:"image/png"});
  const r=await fetch(x.kind==="logo"?`/logo/${x.id}/paper.png`:url(x.file)); if(!r.ok) throw new Error("This file is not there any more."); const blob=await r.blob(); return new File([blob],saveAs(x),{type:blob.type});
}
const homeActs={
  showmore:grow,
  start:()=>{const f=document.createElement("input"); Object.assign(f,{type:"file",accept:ACCEPT.clips+",.slate,.slatebackup,.json",multiple:true,onchange:()=>offer([...f.files])}); f.click();},
  offered:async b=>{const [files,uses]=offered, u=uses[b.dataset.n]; await closed(); await carry(files,u).catch(oops);},
  tilemenu:b=>{const x=tiled.get(b.dataset.id), file=kitOf(x);
    fillActs(b,actsItem("rename","pen","Rename",x.id,titled(x))+(file?`<a role="menuitem" href="${esc(file)}" download="${file.endsWith(".zip")?"":esc(saveAs(x))}">${icon("download")}Download</a>`:"")
      +actsItem("starone","star",x.starred?"Remove from favourites":"Add to favourites",x.id,` data-v="${x.starred?"":1}"`)+actsItem("fileone","work",x.project?"Move to another project":"Put in a project",x.id,' aria-haspopup="dialog"')+(x.href.startsWith("#/film/")||x.kind==="logo"||x.kind==="poster"?actsItem("duplicate","copy","Make a copy",x.id,titled(x)):"")+(page==="work"?actsItem("pickthis","check","Choose several",x.id):"")+actsItem("remove","trash","Delete",x.id,titled(x)));},
  filmmenu:b=>{const x={title:F.title}, off=busy()?" disabled":"";
    fillActs(b,actsItem("copydialog","copy","Copy or save…",F.fid,' aria-haspopup="dialog"')+actsItem("fileone","work","Put in a project",F.fid,' aria-haspopup="dialog"')+actsItem("clearfilm","models","Free up space…",F.fid,off+' aria-haspopup="dialog"')+actsItem("remove","trash","Delete",F.fid,titled(x)+off));},
  usemenu:b=>{const x=library.find(x=>x.id===b.dataset.id); fillActs(b,usesOf([x.kind]).map((u,i)=>actsItem("use",u.pic,u.name,x.id,` data-n="${i}"`)).join("")+(x.type==="video"?actsItem("cover","picture","Take a picture from it",x.id,' aria-haspopup="dialog"'):""));},
  rename:async b=>{const {id,title}=b.dataset, name=await askText("Rename","","Rename",false,title); if(!name||name===title) return;
    try{const got=await api(`/item/${id}/name`,{title:name}); toast("Renamed."); if(page==="dub"&&dub?.id===id){dub.title=got.title; paintDubName(); paintDub();}
      await repaint(); if(L?.id===id) paintLogo(); if(bill?.id===id) paintPoster();}catch(e){oops(e);}},
  duplicate:async b=>{const {id,title}=b.dataset; toast(`Copying “${title.slice(0,60)}”…`); try{const f=await api(`/${/^#.film/.test(tiled.get(id).href)?"film":"item"}/${id}/copy`,{}); toast(`“${f.title}” is ready.`); repaint();}catch(e){oops(e);}},
  // something made here goes on like any other file
  use:async b=>{const x=library.find(x=>x.id===b.dataset.id), u=usesOf([x.kind])[b.dataset.n]; b.disabled=true;
    try{await carry([await fetched(x)],u,x);}catch(e){oops(e);} b.disabled=false;},
};
