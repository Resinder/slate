"use strict";
// A new film from a finished script: its words stay as they are, and the brief shows how it is divided into scenes while it is typed.
let SC={text:"",got:null,error:""}, scriptTimer=0;  // what POST /script said about this text
const scriptOn=()=>DRAFT.exact&&!pics.length&&DRAFT.mode!=="edit";
const SCRIPT_HINT="Narrator: Every morning begins the same way.\n[A woman opens the blinds]\nAda (yawning): Not today.\n\nScreenplays, tables with picture and sound, and plain text for a narrator work too, also from a PDF, Word or Final Draft file.";
let LONG=null; try{LONG=JSON.parse(localStorage.getItem("slate.script"));}catch{}  // a script for several films: {title, parts: [{text, seen, scenes, seconds, made}]}, kept until each is written
const keepLong=v=>{LONG=v; try{v?localStorage.setItem("slate.script",JSON.stringify(v)):localStorage.removeItem("slate.script");}catch{}};  // a browser may refuse
const longAt=text=>LONG?LONG.parts.findIndex(p=>p.text.split("\n",1)[0]===text.split("\n",1)[0]):-1;  // the first line is the title, with the number of the part
const longName=()=>LONG.title?`“${LONG.title}”`:"Your script";
function longDone(text){const n=longAt(text); if(n<0) return; LONG.parts[n].made=true; keepLong(LONG.parts.every(p=>p.made)?null:LONG);}
function longParts(){
  const at=longAt(DRAFT.synopsis), all=LONG.parts, off=writing?" disabled":"";
  return `<details class="divided"${at<0||$("#cuts .divided")?.open?" open":""}><summary>${at<0?`${esc(longName())} is too long for one film. It makes ${all.length}.`:`Part ${at+1} of ${all.length} of ${esc(longName())}`}</summary>
    <p class="dust small">Every part becomes a film of its own. For the same faces in all of them, keep your people in the library and choose them with “From your library”.</p>
    <ol>${all.map((p,n)=>`<li><button type="button" class="quiet" data-act="scriptpart" data-n="${n}"${n===at?' aria-current="true"':""}${off}><b>${esc(p.seen||"Part "+(n+1))}</b><span class="dust small">${p.scenes} scene${p.scenes===1?"":"s"}, about ${clock(p.seconds)}${p.made?`<span class="ok">${icon("check")}Written</span>`:""}</span></button></li>`).join("")}</ol>
    ${at<0?"":`<button type="button" class="quiet" data-act="droplong"${off}>Forget the other parts</button>`}</details>`;
}
function longNext(){ // below an empty brief
  if(!LONG) return ""; const n=LONG.parts.findIndex(p=>!p.made); return `<button type="button" data-act="scriptpart" data-n="${n}">${icon("text")}<span>Go on with ${esc(longName())}: part ${n+1} of ${LONG.parts.length}</span></button>`;
}
const and=list=>new Intl.ListFormat("en").format(list);
function scriptCuts(){
  const {got,error}=SC, open=$("#cuts details:not(.divided)")?.open; if(!DRAFT.synopsis.trim()) return ""; if(error) return `<p class="note warn">${esc(error)}</p>`; if(!got) return "";
  if(got.parts) return LONG?longParts():""; const parts=longAt(DRAFT.synopsis)<0?"":longParts();
  const n=got.scenes.length, who=[...new Set(got.scenes.flatMap(s=>s.lines.map(l=>l.speaker)))], names=who.filter(Boolean), all=[...names.slice(0,4),...(names.length>4?[`${names.length-4} more`]:[]),...(who.includes("")?["a narrator"]:[])], talk=all.length?and(all)+(who.length>1?" speak":" speaks"):"nobody speaks";
  return parts+`<details${open?" open":""}><summary>${n} scene${n===1?"":"s"}, about ${clock(got.scenes.reduce((t,s)=>t+(s.seconds||4),0))}: ${esc(talk)}</summary><ol>${got.scenes.map(s=>`<li>${s.seen?`<p class="dust">${esc(s.seen)}</p>`:""}${s.lines.map(l=>`<p><b>${esc(l.speaker||"Narrator")}</b>${l.how||l.off&&l.speaker?` <span class="dust">(${esc([l.how,l.off&&l.speaker?"not seen":""].filter(Boolean).join(", "))})</span>`:""} ${esc(l.narration)}</p>`).join("")}${[["text","On the picture"],["sound","Sound"],["music","Music"]].filter(([k])=>s[k]).map(([k,name])=>`<p class="dust">${name}: ${esc(s[k])}</p>`).join("")}</li>`).join("")}</ol></details>`;
}
function scriptRead(){ // after a pause in typing
  clearTimeout(scriptTimer); if(!scriptOn()) return; if(!DRAFT.synopsis.trim()) return put($("#cuts"),""); if(SC.text===DRAFT.synopsis) return;
  scriptTimer=setTimeout(async()=>{const text=DRAFT.synopsis, now={text,got:null,error:""}; try{now.got=await api("/script",{text});}catch(e){now.error=e.message;} if(DRAFT.synopsis===text){SC=now; if(now.got?.parts){const {title,parts}=now.got; keepLong({title,parts:parts.map(p=>({...p,made:LONG?.parts.some(o=>o.made&&o.text===p.text)}))});} put($("#cuts"),scriptCuts());}},SC.text?400:0);
}
async function scriptTake(file){
  if(!file||writing) return; const fd=new FormData(); fd.set("file",file);
  try{const {text}=await api("/script/file",fd); clearPics(); DRAFT.exact=true; DRAFT.synopsis=text; if(page==="films"){paintBrief(); $("#synopsis").focus();}}catch(e){oops(e);}
}
const isScript=f=>/\.(txt|md|fountain|fdx|pdf|docx?|rtf)$/i.test(f.name);  // .doc and .rtf cannot be read: the server says what to do
const scriptActs={
  scriptpart:b=>{const at=longAt(DRAFT.synopsis); if(at>=0){LONG.parts[at].text=DRAFT.synopsis; keepLong(LONG);}  // what was changed in it stays
    clearPics(); DRAFT.exact=true; DRAFT.synopsis=LONG.parts[b.dataset.n].text; paintBrief(); $("#synopsis").focus(); $("#synopsis").setSelectionRange(0,0); $("#synopsis").scrollTop=0;},
  droplong:async()=>{if(!await ask("Forget the other parts?","This part stays here, and so do the films that are written already. To divide the script again, open it again.","Forget them","Keep them")) return; keepLong(null); paintBrief(); $("#synopsis").focus();},
  exact:()=>{DRAFT.exact=!DRAFT.exact; paintBrief(); $("[data-act=exact]").focus();},
  openscript:()=>{const f=document.createElement("input"); Object.assign(f,{type:"file",accept:".pdf,.docx,.fdx,.fountain,.txt,.md,text/plain",onchange:()=>scriptTake(f.files[0])}); f.click();},
};
