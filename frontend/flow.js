"use strict";
// The workflow room: #/make/flow lists the user's own ComfyUI workflows and adds one; #/make/flow/<id> is one of them as a form, or something it made (then the form has its settings).
let flow=null, flowShown="";                 // the open workflow with its fields; the result on show, without one it is the newest
const isFlow=f=>/\.json$/i.test(f.name);
// what a room without a picture of its own has on its door
const wired=()=>`<svg class="wires" viewBox="0 0 300 130" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><path d="M92 34C122 34 112 58 142 58M92 92C122 92 112 70 142 70M204 58C230 58 222 40 248 40"/>${[[34,18,58,34],[34,76,58,34],[142,42,62,40],[248,24,58,34]].map(([x,y,w,h],i)=>`<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="6"/><path class="soft" d="M${x+9} ${y+11}h${w*.5}M${x+9} ${y+20}h${w*.32}"/><circle cx="${i===3?x:x+w}" cy="${y+16}" r="3"/>`).join("")}</svg>`;

// ---- all of them ----
async function flowsPage(){
  page="flows"; flow=null; document.title="Workflows · Slate Studio";
  app.innerHTML=`<div class="page quick"><form id="flowadd"><h1>Use a ComfyUI workflow</h1>
    <div class="field"><span class="lab">Your workflow</span>${drop("file","A .json file: drop it here or click",".json,.png"," required")}</div>
    <button class="primary submit">Make a form of it</button>
    <ol class="note small steps"><li>Open the workflow in ComfyUI.</li><li>Choose File → Export Workflow (API).</li><li>Bring the file here. A PNG that ComfyUI made with it works too.</li></ol>
    <p class="note small">It may use all nodes that come with ComfyUI. Add-ons (custom nodes) and nodes of paid services do not run in Slate Studio.</p></form><div><div id="flowlist"></div></div></div>`;
  await paintFlows();
}
async function paintFlows(){
  let all; try{[all]=[(await api("/flows")).items]; library=(await api("/gallery")).items;}catch(e){return oops(e);} if(page!=="flows") return;
  const what={image:"pictures",video:"videos",audio:"sound",model:"3D models"}, tile=w=>{const last=library.find(x=>x.asked?.flow===w.id);
    return `<article class="tile"><a href="#/make/flow/${w.id}" data-k="w${w.id}"><div class="pic">${last?clipWork(last).media:icon("flow")}</div><h3>${esc(w.name)}</h3><p class="dust small">Makes ${w.makes.map(m=>what[m]).join(" and ")}</p></a>
      <button type="button" class="icon" data-act="flowdrop" data-id="${w.id}" data-title="${esc(w.name)}" title="Delete" aria-label="Delete ${esc(w.name)}">${icon("trash")}</button></article>`;};
  put($("#flowlist"),all.length?`<div class="shelf"><h2>Your workflows</h2><span class="dust small">${all.length}</span></div><div class="grid">${all.map(tile).join("")}</div>`
    :`<div class="empty">${icon("flow")}<h2>All the power, none of the wires</h2><p>Bring a workflow you built in ComfyUI. Slate Studio finds the settings that matter and makes a simple form of them. What it makes lands in Your work, ready for your films.</p></div>`);
}
async function flowTake(file){ // a workflow, from the form or dropped on a page
  const fd=new FormData(); fd.set("file",file); try{go("#/make/flow/"+(await api("/flows",fd)).id);}catch(e){oops(e);}
}
async function flowAdd(form){const b=form.querySelector(".submit"); b.disabled=true; await flowTake(form.elements.file.files[0]); b.disabled=false;}

// ---- one of them ----
async function flowPage(id){
  if(!id) return flowsPage();
  const at=location.hash; let x, w;
  try{library=(await api("/gallery")).items; x=library.find(x=>x.id===id&&x.asked?.flow); const of=x?x.asked.flow:id;
    if(page==="flow"&&flow?.id===of){flowShown=x?id:""; flowResult(); if(x) innerWidth<=900?$("#result").scrollIntoView():$("main").scrollTo(0,0); return;}  // what is typed in the form stays
    page="flow"; flow=null; app.innerHTML=`<p class="page dust">Opening…</p>`; w=await api("/flows/"+of);
  }catch(e){
    if(location.hash!==at) return; if(e.status===404){oops(e); location.hash="#/make/flow"; return;}
    page="flow"; flow=null; app.innerHTML=`<div class="page"><div class="empty" role="alert">${icon("flow")}<h2>This workflow cannot be opened now</h2><p>${esc(e.message)}</p><button type="button" class="primary" data-act="flowagain">Try again</button><a href="#/make/flow">All workflows</a></div></div>`; return;
  }
  if(location.hash!==at) return;
  flow=w; flowShown=x?id:""; document.title=w.name+" · Slate Studio";
  app.innerHTML=`<div class="page quick"><form id="flowform"></form><div class="out"><div id="orders" aria-live="polite"></div><div id="result"></div><div id="library"></div></div></div>`;
  flowFill(x?x.asked.values:LEFT["flow"+w.id]||{}); paintOrders(); flowResult();
}
function flowField(f,v){
  const name=`name="${esc(f.key)}"`, hint=f.about?` title="${esc(f.about)}"`:"", label=esc(f.label), files={picture:["A picture",ACCEPT.image],video:["A video",ACCEPT.follow],sound:["A sound",ACCEPT.sound],model:["A 3D model",".glb,.gltf,.obj,.fbx,.stl,.ply"]}[f.kind];
  if(files) return `<div class="field"${hint}><span class="lab">${label}</span>${drop(esc(f.key),files[0]+": drop it here or click",files[1]," required")}</div>`;
  if(f.kind==="switch") return check(name+hint,v,label);
  if(f.kind==="seed") return field(label,`<input type="number" ${name} data-auto="1" min="0" max="${Number.MAX_SAFE_INTEGER}" placeholder="New each time" title="The same number with the same settings gives the same result">`)+(v===f.value?"":`<p class="note small">The last one was ${esc(v)}.</p>`);
  if(f.kind==="choice"){const gone=!f.options.some(o=>String(o)===String(v)), list=f.options.map(o=>opt(String(o),String(o),gone?"":String(v))).join("");
    return field(label,`<select ${name}${hint} required>${gone?opt("","Choose one",""):""}${list}</select>`)+(gone?`<p class="note small warn">“${esc(v)}” is not on this computer. Choose another one, or <a href="#/models">get it on the Models page</a>.</p>`:"");}
  if(f.kind==="words") return field(label,`<textarea ${name}${hint} maxlength="20000">${esc(v)}</textarea>`);
  if(f.kind==="number") return field(label,`<input type="number" ${name}${hint} value="${esc(v)}" min="${f.min??-Number.MAX_SAFE_INTEGER}" max="${f.max??Number.MAX_SAFE_INTEGER}" step="${f.whole?1:"any"}" required>`);
  return field(label,`<input type="${f.kind==="colour"?"color":"text"}" ${name}${hint} value="${esc(v)}">`);
}
function flowFill(values){
  const row=f=>flowField(f,values[f.key]??f.value), main=flow.fields.filter(f=>f.main), more=flow.fields.filter(f=>!f.main), nodes=[...new Set(more.map(f=>f.node))];
  $("#flowform").innerHTML=`<a class="btn quiet" href="#/make/flow">${icon("left")}All workflows</a><div class="flowname"><h1>${esc(flow.name)}</h1><button type="button" class="quiet icon" data-act="flowname" title="Rename" aria-label="Rename the workflow">${icon("pen")}</button></div>
    ${main.length?`<div class="ofnode">${main.map(row).join("")}</div>`:`<p class="note small">This workflow has nothing to fill in. Run it as it is.</p>`}
    ${more.length?`<details><summary>All settings&ensp;<span class="dust">${more.length}</span></summary>${nodes.map(n=>`<fieldset class="ofnode"><legend>${esc(n)}</legend>${more.filter(f=>f.node===n).map(row).join("")}</fieldset>`).join("")}</details>`:""}
    <div class="send"><label class="pill" title="How many">${icon("copy")}<select name="count" aria-label="How many">${[1,2,3,4].map(n=>opt(n,n+"×",1)).join("")}</select></label><button class="primary">Run the workflow</button></div>`;
  if(more.some(f=>f.missing)) $("#flowform details").open=true;
}
// what the form says, without the files, an empty seed and a choice that is still open
const flowTyped=()=>Object.fromEntries(flow.fields.flatMap(f=>{const el=$("#flowform").elements[f.key]; return !el||el.type==="file"||(f.kind==="seed"||f.missing)&&!el.value?[]:[[f.key,f.kind==="switch"?el.checked:["number","seed"].includes(f.kind)?+el.value:el.value]];}));
const flowLeave=()=>{if(flow&&$("#flowform")) LEFT["flow"+flow.id]=flowTyped();};
async function flowGo(form){
  const w=flow, values=flowTyped(), b=form.querySelector(".send .primary"), title=flow.fields.filter(f=>f.main&&f.kind==="words").map(f=>values[f.key].trim()).find(Boolean)||flow.name; b.disabled=true;
  const fd=new FormData(); fd.set("values",JSON.stringify(values)); for(const f of flow.fields){const file=form.elements[f.key]?.files?.[0]; if(file){fd.append("fields",f.key); fd.append("files",file);}}
  try{for(let i=0;i<+form.elements.count.value;i++){const {job_id:id}=await api(`/flows/${w.id}/run`,fd); going.push({id,kind:"flow",flow:w.id,title:title.slice(0,80)}); watch();}}catch(e){oops(e);} b.disabled=false;
  if(page!=="flow"||flow!==w) return;
  if(flowShown) location.hash="#/make/flow/"+w.id;  // the new one is shown when it is ready
  if(innerWidth<=900) $("#orders").scrollIntoView({block:"center"});
}
function flowResult(){
  if(!flow) return;
  const list=library.filter(x=>x.asked?.flow===flow.id).map(x=>({...clipWork(x),href:"#/make/flow/"+x.id})), x=list.find(x=>x.id===flowShown)||list[0];
  put($("#result"),x?madeFigure(x):`<div class="empty">${icon("flow")}<h2>Ready to run</h2><p>What this workflow makes appears here and in Your work.</p></div>`); putMade(list,x);
}
const flowActs={
  flowagain:()=>route(),
  flowname:async()=>{const w=flow, name=await askText("Rename the workflow",`What should “${w.name}” be called?`,"Rename"); if(!name) return;
    try{await api("/flows/"+w.id,{name});}catch(e){return oops(e);} w.name=name; if(flow===w){$("#flowform h1").textContent=name; document.title=name+" · Slate Studio";}},
  flowdrop:async b=>{const {id,title}=b.dataset; if(!await ask("Delete this workflow?",`“${title}” leaves Slate Studio. What it made stays in Your work, and so does your file in ComfyUI.`,"Delete")) return;
    try{await api("/flows/"+id,undefined,"DELETE");}catch(e){oops(e);} delete LEFT["flow"+id]; paintFlows();},
};
