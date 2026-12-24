"use strict";
// The writer works on the open film: changes one scene, adds one, or goes through the whole script. The server says what would be
// different; it goes into the film here like an edit by hand, so it is saved, undone and rendered again like one.
const PARTS={visual:"the picture",cast:"who is in it",blocking:"where everyone is",shot:"the shot",angle:"the angle",lens:"the lens",light:"the light",motion:"the camera movement",ending:"how it ends",seconds:"the length",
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

async function askWriter(text,wish,id="",add=false){
  if(thinking) return toast("The writer is still at work.");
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
const writerActs={
  describesounds:()=>askWriter("The writer is listening to the scenes…",'Fill in "sound" in every scene where it is empty: what we hear there. Change nothing else.'),
  rewrite:async()=>{const id=sel, n=F.scenes.indexOf(scene())+1, wish=await askText(`What should change in scene ${n}?`,"Write it in any language. The writer changes only what has to change. For example: make it night, a shorter line, more tension.","Change it"); if(wish) askWriter(`The writer is changing scene ${n}…`,wish,id);},
  between:async()=>{const id=sel, n=F.scenes.indexOf(scene())+1, wish=await askText(`Add a scene after scene ${n}`,"What should happen in it? Leave this empty and the writer decides.","Write it",true); if(wish!==null) askWriter("The writer is writing a scene…",wish,id,true);},
  script:async()=>{const wish=await askText("What should change in the whole script?","Scenes that already fit stay as they are, with their takes. For example: make it funnier, or: Ada should not speak.","Change it"); if(wish) askWriter("The writer is going through the script…",wish);},
};
