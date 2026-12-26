"use strict";
// The writer works on the open film: changes one scene, adds one, or goes through the whole script. The server says what would be
// different; it goes into the film here like an edit by hand, so it is saved, undone and rendered again like one.
const PARTS={visual:"the picture",action:"what moves",cast:"who is in it",blocking:"where everyone is",shot:"the shot",angle:"the angle",lens:"the lens",light:"the light",motion:"the camera movement",ending:"how it ends",seconds:"the length",
  speaker:"who speaks",how:"how it is said",narration:"the words",replies:"the answers",music_mood:"the music",sound:"the sounds"};
let thinking=null;                   // {fid, text} while the writer works: one thing at a time
let rewritten=new Set();             // scenes the writer changed last, marked until the next time
const unchanged=(a,b)=>JSON.stringify(a)===JSON.stringify(b);

// The scenes with the writer's changes. was: the scenes it read. What the user changed or added meanwhile stays.
function merged(now,was,got,make){
  const before=new Map(was.map(s=>[s.id,s])), kept=new Set(got.map(g=>g.id)), touched=new Map(), find=id=>now.find(s=>s.id===id), fresh=[];
  for(const g of got){const s=g.id&&find(g.id); if(s) for(const k in g.set) if(unchanged(s[k],before.get(g.id)[k])){s[k]=g.set[k]; if(k in PARTS) touched.set(g.id,[...touched.get(g.id)||[],k]);}}
  const gone=s=>before.has(s.id)&&!kept.has(s.id)&&unchanged(words(s),words(before.get(s.id))), order=got.map(g=>g.id).filter(id=>before.has(id));
  let out=now.filter(s=>!gone(s)); const moved=!unchanged(order,was.map(s=>s.id).filter(id=>kept.has(id)));
  if(moved){  // the writer moved scenes
    out=order.map(find).filter(Boolean); now.forEach((s,i)=>{if(!out.includes(s)&&!gone(s)) out.splice(i?out.indexOf(now[i-1])+1:0,0,s);});
  }
  let last=null;
  for(const g of got){
    if(g.id){last=find(g.id)||last; continue;}
    const s=make(g.set); out.splice(last?out.indexOf(last)+1:0,0,s); fresh.push(s.id); last=s;
  }
  return {scenes:out,moved,touched,fresh,gone:now.filter(gone).length};
}

const atWork=()=>thinking&&(toast("The writer is still at work."),true);
async function askWriter(text,wish,id="",add=false){
  if(atWork()) return;
  const {fid}=F; let got, was; thinking={fid,text}; paint();
  try{await settle(); was=JSON.parse(JSON.stringify(F.scenes)); got=(await jobDone(await api(`/film/${fid}/rewrite`,{wish,scene:id,add}))).scenes;}catch(e){oops(e);}
  thinking=null; if(page==="film") paint(); if(!got) return;
  if(page!=="film"||F.fid!==fid) return toast("The writer is ready, but you left the film. Nothing was changed.");
  if(busy()) return toast("The film is rendering now, so the writer changed nothing. Ask again when it is done.");
  let m; change(()=>{
    m=merged(F.scenes,was,got,blankScene); F.scenes=m.scenes; rewritten=new Set([...m.touched.keys(),...m.fresh]);
    if(!scene()) sel=null; if(add) sel=m.fresh[0]; else if(!id){sel=null; board=true;}
  });
  const no=id=>F.scenes.findIndex(s=>s.id===id)+1, list=new Intl.ListFormat("en"), many=n=>`${n} scene${n===1?"":"s"}`;
  if(!rewritten.size&&!m.gone&&!m.moved){past.pop(); return toast("You changed this yourself meanwhile, so your words stay.");}
  toast(add?`Scene ${no(m.fresh[0])} is new.`:id?`Scene ${no(id)}: ${list.format(m.touched.get(id).map(k=>PARTS[k]))} changed.`
    :"The writer "+list.format([m.touched.size&&`changed ${many(m.touched.size)}`,m.fresh.length&&`added ${many(m.fresh.length)}`,m.gone&&`took out ${many(m.gone)}`,m.moved&&"changed the order"].filter(Boolean))+".","undo","Undo");
}
let OPEN=null;                       // {fid, done, list}: other first scenes the writer found for a film
async function findOpenings(){
  if(thinking) return toast("The writer is still at work.");
  const {fid,title}=F, done=F.status==="done"; let list; thinking={fid,text:"The writer is looking for other ways to begin…"}; paint();
  try{await settle(); list=(await jobDone(await api(`/film/${fid}/openings`,{}))).openings;}catch(e){oops(e);}
  thinking=null; if(page==="film") paint(); if(!list) return; OPEN={fid,done,list};
  if(page==="film"&&F.fid===fid&&!$("#dialog").open) openingsDialog(); else toast(`Other openings for “${title}” are written.`,"showopenings","Show");
}
function openingsDialog(){
  offerFilms(OPEN,"Other openings",`Show each to different people and keep the one they stay for. Every opening you choose becomes a film of its own${OPEN.done?", and only its first scene is made new":""}.`,
    g=>[esc(cap(g.name)),esc(g.set.visual)+[g.set,...g.set.replies].filter(x=>x.narration).map(x=>`<q>${esc(x.narration)}</q>`).join("")], g=>({opening:g.set,name:cap(g.name)}));
}
let CUTS=null;                       // {fid, done, list, failed, scenes}: shorter versions the writer found in a film. scenes: the film's, as they were then
async function findShorter(){
  if(thinking) return toast("The writer is still at work.");
  const {fid,title}=F, lengths=cutLengths().filter(n=>EX.cuts.includes(n)).map(Number), scenes=F.scenes.map(s=>({id:s.id,pic:onBill(s),words:[s,...s.replies||[]].map(x=>x.narration).filter(Boolean)})); let got;
  if($("#dialog").open) await closed(); thinking={fid,text:"The writer is choosing scenes for the shorter versions…"}; paint();
  try{await settle(); got=await jobDone(await api(`/film/${fid}/shorter`,{lengths}));}catch(e){oops(e);}
  thinking=null; if(page==="film") paint(); if(!got) return; CUTS={fid,done:true,list:got.versions,failed:got.failed,scenes};
  if(page==="film"&&F.fid===fid&&!$("#dialog").open) shorterDialog(); else toast(`Shorter versions of “${title}” are written.`,"showshorter","Show");
}
function shorterDialog(){
  const {scenes,failed}=CUTS, of=x=>scenes.find(s=>s.id===x.id);
  offerFilms(CUTS,"Shorter versions",`Every version you choose becomes a film of its own, with the scenes you see here. Only its words are spoken anew and its music is made to fit.${failed.length?` The writer found no good version of ${new Intl.ListFormat("en").format(failed.map(String))} seconds.`:""}`,
    v=>[`${v.sec} seconds`,`<span class="strip">${v.scenes.map(x=>of(x)?.pic?`<img src="${url(of(x).pic)}" alt="">`:"").join("")}</span>${v.scenes.length} of ${scenes.length} scenes${v.scenes.flatMap(x=>"narration" in x?[x.narration]:of(x)?.words||[]).filter(Boolean).map(t=>`<q>${esc(t)}</q>`).join("")}`],
    v=>({shorter:v,name:`${v.sec} seconds`}));
}
// Suggestions of the writer: each one that stays switched on becomes a film of its own. card: its name and what to say about it, as HTML; body: what makes a copy become it.
function offerFilms({fid,done,list},title,note,card,body){
  const d=$("#dialog"); d.className="export openings"; d.returnValue=""; d.onclose=()=>{const on=[...d.querySelectorAll("input:checked")].map(x=>body(list[+x.value])); d.innerHTML=""; d.oninput=null; if(d.returnValue==="yes"&&on.length) makeFilms(fid,done,on);};
  d.innerHTML=`<div class="shead"><h2>${title}</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>
    <form method="dialog"><p class="dust">${note}</p>
    ${list.map((g,i)=>check(`name="o${i}" value="${i}"`,true,...card(g))).join("")}
    <button class="primary" value="yes"></button></form>`;
  const count=()=>{const n=d.querySelectorAll("input:checked").length, b=d.querySelector(".primary"); b.disabled=!n; b.textContent=n===1?"Make 1 film":`Make ${n} films`;}; d.oninput=count; count(); d.showModal();
}
async function makeFilms(fid,done,on){
  const made=[]; lasting("Copying the film…");
  try{
    if(F?.fid===fid) await settle();
    for(const b of on){const v=await api(`/film/${fid}/copy`,b); made.push(v); if(done) await api(`/film/${v.fid}/render`,{what:"film"});}
  }catch(e){return toast((made.length?`${made.length} of ${on.length} films are there. `:"")+e.message);}
  copied=made[0].fid; toast(made.length===1?(done?"The new film is being made.":"The new film is ready to look at."):done?`${made.length} new films are being made, one after the other.`:`${made.length} new films are ready to look at.`,"opencopy",made.length===1?"Open":"Open the first");
}
const writerActs={
  openings:findOpenings, showopenings:openingsDialog, shorter:findShorter, showshorter:shorterDialog,
  describesounds:()=>askWriter("The writer is listening to the scenes…",'Fill in "sound" in every scene where it is empty: what we hear there. Change nothing else.'),
  rewrite:async()=>{if(atWork()) return; const id=sel, n=F.scenes.indexOf(scene())+1, wish=await askText(`What should change in scene ${n}?`,"Write it in any language. The writer changes only what has to change. For example: make it night, a shorter line, more tension.","Change it"); if(wish) askWriter(`The writer is changing scene ${n}…`,wish,id);},
  between:async()=>{if(atWork()) return; const id=sel, n=F.scenes.indexOf(scene())+1, wish=await askText(`Add a scene after scene ${n}`,"What should happen in it? Leave this empty and the writer decides.","Write it",true); if(wish!==null) askWriter("The writer is writing a scene…",wish,id,true);},
  script:async()=>{if(atWork()) return; const wish=await askText("What should change in the whole script?","Scenes that already fit stay as they are, with their takes. For example: make it funnier, or: Ada should not speak.","Change it"); if(wish) askWriter("The writer is going through the script…",wish);},
};
