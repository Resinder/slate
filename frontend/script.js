"use strict";
// A new film from a finished script: its words stay as they are, and the brief shows how it is divided into scenes while it is typed.
let SC={text:"",got:null,error:""}, scriptTimer=0;  // what POST /script said about this text
const scriptOn=()=>DRAFT.exact&&!pics.length&&DRAFT.mode!=="edit";
const SCRIPT_HINT="Narrator: Every morning begins the same way.\n[A woman opens the blinds]\nAda (yawning): Not today.\n\nScreenplays, tables with picture and sound, and plain text for a narrator work too, also from a PDF, Word or Final Draft file.";
const and=list=>new Intl.ListFormat("en").format(list);
function scriptCuts(){
  const {got,error}=SC, open=$("#cuts details")?.open; if(!DRAFT.synopsis.trim()) return ""; if(error) return `<p class="note warn">${esc(error)}</p>`; if(!got) return "";
  const n=got.scenes.length, who=[...new Set(got.scenes.flatMap(s=>s.lines.map(l=>l.speaker)))], names=who.filter(Boolean), all=[...names.slice(0,4),...(names.length>4?[`${names.length-4} more`]:[]),...(who.includes("")?["a narrator"]:[])], talk=all.length?and(all)+(who.length>1?" speak":" speaks"):"nobody speaks";
  return `<details${open?" open":""}><summary>${n} scene${n===1?"":"s"}, about ${clock(got.scenes.reduce((t,s)=>t+(s.seconds||4),0))}: ${esc(talk)}</summary><ol>${got.scenes.map(s=>`<li>${s.seen?`<p class="dust">${esc(s.seen)}</p>`:""}${s.lines.map(l=>`<p><b>${esc(l.speaker||"Narrator")}</b>${l.how||l.off&&l.speaker?` <span class="dust">(${esc([l.how,l.off&&l.speaker?"not seen":""].filter(Boolean).join(", "))})</span>`:""} ${esc(l.narration)}</p>`).join("")}${[["text","On the picture"],["sound","Sound"],["music","Music"]].filter(([k])=>s[k]).map(([k,name])=>`<p class="dust">${name}: ${esc(s[k])}</p>`).join("")}</li>`).join("")}</ol></details>`;
}
function scriptRead(){ // after a pause in typing
  clearTimeout(scriptTimer); if(!scriptOn()) return; if(!DRAFT.synopsis.trim()) return put($("#cuts"),""); if(SC.text===DRAFT.synopsis) return;
  scriptTimer=setTimeout(async()=>{const text=DRAFT.synopsis, now={text,got:null,error:""}; try{now.got=await api("/script",{text});}catch(e){now.error=e.message;} if(DRAFT.synopsis===text){SC=now; put($("#cuts"),scriptCuts());}},SC.text?400:0);
}
async function scriptTake(file){
  if(!file||writing) return; const fd=new FormData(); fd.set("file",file);
  try{const {text}=await api("/script/file",fd); clearPics(); DRAFT.exact=true; DRAFT.synopsis=text; if(page==="films"){paintBrief(); $("#synopsis").focus();}}catch(e){oops(e);}
}
const isScript=f=>/\.(txt|md|fountain|fdx|pdf|docx?|rtf)$/i.test(f.name);  // .doc and .rtf cannot be read: the server says what to do
const scriptActs={
  exact:()=>{DRAFT.exact=!DRAFT.exact; paintBrief(); $("[data-act=exact]").focus();},
  openscript:()=>{const f=document.createElement("input"); Object.assign(f,{type:"file",accept:".pdf,.docx,.fdx,.fountain,.txt,.md,text/plain",onchange:()=>scriptTake(f.files[0])}); f.click();},
};
