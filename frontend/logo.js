"use strict";
// The logo room's result: not a finished picture but a drawing whose words, lettering, layout and colours can still be changed.
// Every change goes to /logo/<id> and comes back drawn; the room and its form are in quick.js.
let lFor=""; // where a logo chosen in the dialog goes: the film, the poster's form, the open poster or the open brand
let L=null, lOn="colour", lTimer=0, lTurn=0, lPast=[], lWant="";       // the open logo; the version on show; earlier states of it
const VERSIONS=[["colour","In colour"],["white","White"],["black","Black"]];
const logoFile=(x,on,ext)=>`/logo/${x.id}/${on}.${ext}?v=${x.at}`, lettersIn=(font,text)=>`/lettering/${encodeURIComponent(font)}.svg?text=${encodeURIComponent(text.trim().slice(0,40))}`;
async function showLogo(x){
  lWant=x?.id||""; if(!x){if(L){L=null; put($("#edit"),"");} return;}
  if(L?.id===x.id&&$("#edit").firstChild&&(L.at>=x.at||lLeft||lStep&&performance.now()-lStep<3000)) return;  // newer in the library: it was changed in another window
  let l; try{l=await api("/logo/"+x.id);}catch(e){if(lWant===x.id){L=null; put($("#edit"),""); oops(e);} return;}
  if(page==="quick"&&lWant===x.id){L=l; lPast=[]; paintLogo();}
}
const layoutRow=()=>L.mark&&L.name.trim()?`<span class="lab">Layout</span>`+chips("logolayout","Layout",Object.entries(O.layouts),L.layout):"";
const fontRow=()=>{const text=L.name.trim(); return text?`<span class="lab">Lettering</span><div class="fonts" role="group" aria-label="Lettering">${O.lettering.map(f=>`<button type="button" data-act="logofont" data-v="${f}" data-k="lf${f}" title="${f}" aria-pressed="${L.font===f}"><img src="${lettersIn(f,text)}" alt="${f}" onerror="this.parentNode.hidden=true"></button>`).join("")}</div>`:"";};
const spots=()=>[...L.fills.map((c,i)=>[L.fills.length>1?`Mark ${i+1}`:"Mark","fills",c,i]),...(L.name.trim()?[["Name","ink",L.ink]]:[]),...(L.name.trim()&&L.tagline.trim()?[["Second line","tagink",L.tagink]]:[])];
const colourRow=()=>`<span class="lab">Colours</span><div class="spots">${spots().map(([n,k,c,i=""])=>`<label><input type="color" data-o="${k}" data-n="${i}" data-k="lc${k}${i}" value="${c}">${n}</label>`).join("")}</div>`;
function paintLogo(){
  const x=library.find(x=>x.id===L.id), name=saveAs(x).replace(/\.\w+$/,"");
  put($("#edit"),`<figure class="made"><div class="proof"><img alt="${esc(x.title)}"></div><figcaption>
      <div class="btnrow versions"><div class="seg" role="group" aria-label="Version">${VERSIONS.map(([v,n])=>`<button type="button" data-act="logoon" data-v="${v}" data-k="lo${v}">${n}</button>`).join("")}</div><button type="button" class="quiet" data-act="logoundo">${icon("undo")}Undo</button></div>
      <div class="btnrow"><a class="btn primary" href="/logo/${L.id}.zip" download title="Every layout in colour, black and white, as SVG and PNG, and a profile picture">${icon("download")}Download all files</a><a class="btn" data-ext="svg" download="${esc(name)}.svg">SVG</a><a class="btn" data-ext="png" download="${esc(name)}.png">PNG</a><button type="button" data-act="logobrand" title="Its logo, colours and lettering for your films, ads and posters">${icon("look")}Make a brand of it</button>${moreActs(x)}</div></figcaption></figure>
    <div class="setting"><div>${field("Name",`<input type="text" data-o="name" maxlength="60" value="${esc(L.name)}">`)}${field("Second line",`<input type="text" data-o="tagline" maxlength="90" value="${esc(L.tagline)}" placeholder="What you do, or since when">`)}
      <div id="llayout"></div>${slide(`data-o="size"`,"Size of the name",L.size,.4,2.5,.05,"×")}${slide(`data-o="spacing"`,"Space between letters",L.spacing,-.1,1,.02,"")}${check(`data-o="upper"`,L.upper,"Capitals only")}<div id="lcolours"></div></div><div id="lfonts"></div></div>
    <p class="note small">Before you use a logo in business, look in your country's trademark register for one that is like it.</p>`);
  tellLogo(); logoRows();
}
function logoRows(){put($("#llayout"),layoutRow()); put($("#lfonts"),fontRow()); put($("#lcolours"),colourRow());}
function tellLogo(){ // everything that shows the drawing
  const e=$("#edit"), p=e?.querySelector(".proof"); if(!p) return; p.dataset.on=lOn; p.firstChild.src=logoFile(L,lOn,"svg");
  e.querySelectorAll("[data-ext]").forEach(a=>{a.href=logoFile(L,lOn,a.dataset.ext);}); e.querySelectorAll("[data-act=logoon]").forEach(b=>b.setAttribute("aria-pressed",b.dataset.v===lOn));
  e.querySelector("[data-act=logoundo]").disabled=!lPast.length;
}
let lStep=0;                                 // when the last change began: one drag of a slider is one step back
function logoSet(k,v,n){
  if(performance.now()-lStep>700) lPast.push(structuredClone(L)); lStep=performance.now();
  if(k==="name"&&L.mark&&!L.name.trim()&&v.trim()&&L.layout==="mark") L.layout="beside";  // its first name: show it
  if(k==="fills") L.fills[n]=v; else L[k]=v;
  const l=L; clearTimeout(lTimer); lTimer=setTimeout(()=>saveLogo(L?.id===l.id?L:l),180);  // also when another one is open by then
}
let lLeft=null;                              // could not be saved while Slate was away
async function saveLogo(l=L){
  const turn=++lTurn; if(!l||!l.mark&&!l.name.trim()) return;  // letters alone, and somebody is typing them anew
  const {id,at,mark,...rest}=l;
  try{const got=await api("/logo/"+id,rest); if(lLeft?.id===id) lLeft=null; if(L!==l||turn!==lTurn) return; l.at=got.at; tellLogo(); paintLibrary();}catch(e){if(!e.status) lLeft=l; if(L===l) oops(e);}
}
function logoTyped(k,v,el){logoSet(k,v,+el.dataset.n); if(k==="name"||k==="tagline"){clearTimeout(logoTyped.t); logoTyped.t=setTimeout(()=>L&&$("#lfonts")&&logoRows(),350);}}
const logoActs={
  logoon:b=>{lOn=b.dataset.v; tellLogo();},
  logolayout:b=>{logoSet("layout",b.dataset.v); logoRows();}, logofont:b=>{logoSet("font",b.dataset.v); logoRows();},
  logoundo:()=>{const {at}=L; L={...lPast.pop(),at}; lStep=0; paintLogo(); $("#edit [data-act=logoundo]").focus(); saveLogo();},
  // a logo made here goes into a film or on a poster
  ourlogo:async b=>{lFor=b.dataset.to||"";
    let list; try{list=(await api("/gallery")).items.filter(x=>x.kind==="logo");}catch(e){return oops(e);} const d=$("#dialog"); d.className="logos"; d.onclose=()=>{d.innerHTML="";};
    d.innerHTML=`<div class="shead"><h2>Which logo?</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>`+(list.length?`<div class="fonts">${list.flatMap(x=>[["colour",""],["white"," in white"]].map(([on,say])=>`<button type="button" class="on${on}" data-act="takelogo" data-id="${x.id}" data-v="${on}" data-title="${esc(saveAs(x))}"><img src="${logoFile(x,on,"svg")}" alt="${esc(x.title)}${say}"></button>`)).join("")}</div>`
      :`<p>You have not made a logo yet.</p><a class="btn primary" href="#/make/logo" data-act="shut">Make one</a>`); d.showModal();
  },
  takelogo:async b=>{const {id,v,title}=b.dataset; b.disabled=true;
    try{const r=await fetch(`/logo/${id}/${v}.png`); if(!r.ok) throw new Error("This logo is not there any more."); const blob=await r.blob(); await closed(); const file=new File([blob],title,{type:"image/png"});
      if(lFor==="form"){const el=$("#quick [name=logo]"), t=new DataTransfer(); t.items.add(file); el.files=t.files; showFile(el);} else if(lFor==="bill") posterTook("sign",file); else if(lFor==="brand") brandTook(file); else upload([file],"logo");}catch(e){oops(e); b.disabled=false;}},
};
