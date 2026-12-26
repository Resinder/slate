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
    <div class="field"><span class="lab">Your workflow</span>${drop("file","A .json file: drop or paste it, or click",".json,.png"," required")}</div>
    <button class="primary submit">Make a form of it</button>
    <ol class="note small steps"><li>Open the workflow in ComfyUI.</li><li>Choose File → Export Workflow (API).</li><li>Bring the file here. A PNG that ComfyUI made with it works too.</li></ol>
    <p class="note small">It may use all nodes that come with ComfyUI. Add-ons (custom nodes) and nodes of paid services do not run in Slate Studio.</p>
    <div id="flowhow" class="note"><b>For a model that Slate Studio does not know</b><ol class="small steps"><li>In ComfyUI, open Workflow → Browse Templates and choose one for your model. Run it once there.</li><li>Export it and bring it here, as above.</li><li>Under its form, open “Use it as a model” and try it. Then your films can use it.</li></ol><p class="small">Read the licence of the model before you use it for ads or other paid work.</p></div></form><div><div id="flowlist"></div></div></div>`;
  await paintFlows();
}
async function paintFlows(){
  clearTimeout(pollTimer); let all; try{[all]=[(await api("/flows")).items]; library=(await api("/gallery")).items;}catch(e){if(page==="flows"){if($("#flowlist .tile")) pollTimer=setTimeout(paintFlows,4000); else failed($("#flowlist"),e);} return;} if(page!=="flows") return; all=inTurn(all,ORDERS,"flows");
  const what={image:"pictures",video:"videos",audio:"sound",model:"3D models"}, tile=w=>{const last=library.find(x=>x.asked?.flow===w.id);
    return `<article class="tile"><a href="#/make/flow/${w.id}" data-k="w${w.id}"><div class="pic">${last?clipWork(last).media:icon("flow")}</div><h3>${esc(w.name)}</h3><p class="dust small">Makes ${w.makes.map(m=>what[m]).join(" and ")}</p></a>
      ${keptDots("flows",w)}</article>`;};
  put($("#flowlist"),all.length?`<div class="shelf"><h2>Your workflows</h2><span class="dust small">${all.length}</span>${all.length>1?`<span class="selects">${siftBox("flows",all.length,"your workflows",".grid>.tile")}${orderPick("flows",ORDERS)}</span>`:""}</div><div class="grid">${all.map(tile).join("")}</div>`
    :`<div class="empty">${icon("flow")}<h2>All the power, none of the wires</h2><p>Bring a workflow you built in ComfyUI. Slate Studio finds the settings that matter and makes a simple form of them. What it makes lands in Your work, ready for your films.</p></div>`); sift("flows");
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
    page="flow"; flow=null; app.innerHTML=`<div class="page"></div>`; return failed(app.firstChild,e,["#/make/flow","All workflows"]);
  }
  if(location.hash!==at) return;
  flow=w; flowShown=x?id:""; document.title=w.name+" · Slate Studio";
  app.innerHTML=`<div class="page quick"><div><form id="flowform"></form><div id="flowrig"></div></div><div class="out"><div id="orders" aria-live="polite"></div><div id="result"></div><div id="library"></div></div></div>`;
  flowFill(x?x.asked.values:LEFT["flow"+w.id]||{}); rigStart(); paintOrders(); flowResult();
}
function flowField(f,v){
  const name=`name="${esc(f.key)}"`, hint=f.about?` title="${esc(f.about)}"`:"", label=esc(f.label), files={picture:["A picture",ACCEPT.image],video:["A video",ACCEPT.follow],sound:["A sound",ACCEPT.sound],model:["A 3D model",".glb,.gltf,.obj,.fbx,.stl,.ply"]}[f.kind];
  if(files) return `<div class="field"${hint}><span class="lab">${label}</span>${drop(esc(f.key),files[0]+": drop or paste it, or click",files[1]," required")}</div>`;
  if(f.kind==="switch") return check(name+hint,v,label);
  if(f.kind==="seed") return field(label,`<input type="number" ${name} data-auto="1" min="0" max="${Number.MAX_SAFE_INTEGER}" placeholder="New each time" title="The same number with the same settings gives the same result">`)+(v===f.value?"":`<p class="note small">The last one was ${esc(v)}.</p>`);
  if(f.kind==="choice"){const gone=!f.options.some(o=>String(o)===String(v)), list=f.options.map(o=>opt(String(o),f.names?.[o]||String(o),gone?"":String(v))).join("");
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
  try{for(let i=0;i<+form.elements.count.value;i++){const {job_id:id}=await api(`/flows/${w.id}/run`,fd); going.push({id,kind:"flow",flow:w.id,title:title.slice(0,80)}); watch(); gather(id);}}catch(e){oops(e);} b.disabled=false;
  if(page!=="flow"||flow!==w) return;
  if(flowShown) location.hash="#/make/flow/"+w.id;  // the new one is shown when it is ready
  if(innerWidth<=900) $("#orders").scrollIntoView({block:"center"});
}
function flowResult(){
  if(!flow) return;
  const list=library.filter(x=>x.asked?.flow===flow.id).map(x=>({...clipWork(x),href:"#/make/flow/"+x.id})), x=list.find(x=>x.id===flowShown)||list[0];
  put($("#result"),x?madeFigure(x):`<div class="empty">${icon("flow")}<h2>Ready to run</h2><p>What this workflow makes appears here and in Your work.</p></div>`); putMade(list,x);
}

// ---- as a model: what stands for the words, the picture, the size and the length, and a trial run. rig.py finds them and measures the trial ----
let rig={};                                  // {as, at: {role: key of a field}, job, step} of the open workflow
const RIGAS={picture:"It draws pictures",video:"It animates a picture"}, RIGROLES={ // what a role is called, which fields can have it, and what it means when none has
  words:["What is seen",["words","text"]],first:["First picture",["picture"]],last:["Last picture",["picture"],"A scene cannot be led to a last picture. Its words alone say how it ends."],
  width:["Width",["number"],"The size cannot be set. What it makes is cropped to the film."],height:["Height",["number"]],addon:["Style add-on (LoRA)",["choice"],"No style add-on of a film can go into this workflow."],length:["Length",["number"],"It always makes videos of its own length."]};
const rigStart=()=>{const u=flow.use, as=u?.as||""; rig={as,at:{...(as&&flow.found[as]),...u?.at},base:u?.base??flow.base}; paintModelUse();};
function rigTried(t){
  const facts=[`${t.size[0]} × ${t.size[1]}`,t.sec&&`${t.sec} s at ${Math.round(t.fps)} pictures a second`,t.sec&&(t.sound?"with sound":"without sound"),`made in ${spent(t.took)}`].filter(Boolean).join(", "), u=url(t.file);
  return `<figure class="made">${!t.file?"":t.sec?`<video src="${u}" controls loop playsinline aria-label="The trial"></video>`:`<img src="${u}" alt="The trial">`}<figcaption><p class="small">${esc(facts)}</p></figcaption></figure>`
    +(t.shaped||!rig.at.width?"":`<p class="note small warn">It did not take the size it was asked for. Choose other fields for width and height, or none.</p>`)+(t.starts===false?`<p class="note small warn">The video does not seem to begin with the picture it was given. Look at it before you count on it.</p>`:"")
    +`<p class="note small">It works, and Slate Studio keeps this. You find it under “Your workflows” where a ${t.sec?"video":"picture"} model is chosen: in a film, in one of its scenes, and under ${t.sec?"Video":"Picture"}. Slate Studio never picks it by itself.</p>`;
}
// a field in the lists: its name, its node, and the number of that where two are called the same
const rigName=(f,all)=>{const of=f=>f.label.includes(f.node)?f.label:`${f.label} (${f.node})`; return of(f)+(all.some(x=>x!==f&&of(x)===of(f))?`, node ${f.key.split(".")[0]}`:"")+(f.value===null||f.value===""?"":`: ${String(f.value).slice(0,30)}`);};
const modelsAnew=()=>api("/models").then(m=>{M=m;}).catch(()=>{});  // the lists of models have it from now on, or no longer
const spent=s=>s<90?`${Math.max(1,Math.round(s))} s`:`${Math.round(s/60)} min`;
function paintModelUse(){
  const uses=Object.keys(flow.found||{}); if(!uses.length) return put($("#flowrig"),"");
  const u=flow.use, same=u&&u.as===rig.as&&Object.keys({...u.at,...rig.at}).every(k=>(u.at[k]||"")===(rig.at[k]||""))&&(!rig.at.addon||(u.base||"")===rig.base), chip=(v,name)=>`<button type="button" class="chip" data-act="rigas" data-v="${v}" data-k="rigas${v}" aria-pressed="${rig.as===v}">${name}</button>`;
  const row=k=>{const [name,kinds,without]=RIGROLES[k], cur=rig.at[k]||"", can=flow.fields.filter(f=>kinds.includes(f.kind)&&(k!=="addon"||flow.addons.includes(f.key))); if(!can.length) return without?`<p class="note small">${without}</p>`:"";
    return field(name,`<select data-rig="${k}"${rig.job?" disabled":""}>${opt("",k==="words"||k==="first"?"Choose one":"None",cur)}${can.map(f=>opt(f.key,rigName(f,can),cur)).join("")}</select>`)+(!cur&&without?`<p class="note small">${without}</p>`:"")
      +(k==="addon"&&cur?field("Its model is",`<select data-rig="base"${rig.job?" disabled":""}>${opt("","I do not know",rig.base)}${[...new Set([...flow.bases,rig.base].filter(Boolean))].map(b=>opt(b,baseName(b),rig.base)).join("")}</select>`)+`<p class="note small">${rig.base?`A film that uses this workflow offers your style add-ons for ${esc(baseName(rig.base))}. They come on top of the one in the workflow.`:"Without that Slate Studio cannot tell which style add-ons go with it, and offers none."}</p>`:"");};
  put($("#flowrig"),`<details${rig.as||rig.open?" open":""}><summary>Use it as a model</summary><div class="chips" role="group" aria-label="What it is used for">${chip("","Only here")}${uses.map(v=>chip(v,RIGAS[v])).join("")}</div>
    ${rig.as?`<p class="note small">Slate Studio found these fields. Correct what is wrong. Everything else stays as it is in the form above.</p>${(rig.as==="video"?["words","first","last","width","height","length"]:["words","width","height","addon"]).map(row).join("")}
      <p class="note small">Read the licence of its model before you use what it makes for ads or other paid work.</p>
      ${rig.job?`<div class="now"><span class="live">Trial</span><span class="dust small" role="status">${esc(rig.step||"Waiting for its turn")}</span><button type="button" class="stop" data-act="rigstop" data-k="rigstop"${rig.job==="…"?" disabled":""}>Stop</button></div>`:`<button type="button" class="${same&&u.tried?"":"primary"}" data-act="rigtry" data-k="rigtry">${same&&u.tried?"Try it again":"Try it"}</button>`}
      ${u?.tried&&u.as===rig.as?same?rigTried(u.tried):`<p class="note small">What you had tried before stays in use until this works.</p>`:""}`
    :`<p class="note small">Slate Studio can find the fields for words, pictures and size itself, and give them what a scene needs. It tries the workflow once before it counts.</p>`}</details>`);
}
document.addEventListener("change",e=>{const k=e.target.dataset?.rig; if(k==="base"&&flow){rig.base=e.target.value; paintModelUse();} else if(k&&flow){rig.at={...rig.at,[k]:e.target.value}; paintModelUse();}});
const flowActs={
  rigas:async b=>{
    const w=flow, as=b.dataset.v; if(rig.job||as===rig.as) return;
    if(!as&&w.use){try{await api(`/flows/${w.id}/use`,undefined,"DELETE");}catch(e){return oops(e);} w.use=null; modelsAnew(); if(flow!==w) return;}
    rig={as,at:{...(as&&w.found[as]),...(w.use?.as===as&&w.use.at)},base:w.use?.base??w.base,open:true}; paintModelUse();
  },
  rigtry:async()=>{
    const w=flow, mine=rig; if(mine.job||![...$("#flowform").elements].every(e=>e.type==="file"||e.reportValidity())) return;  // the trial has a picture of its own
    mine.job="…"; mine.step=""; paintModelUse(); const now=()=>flow===w&&rig===mine;
    try{
      const job=await api(`/flows/${w.id}/try`,{as:mine.as,at:mine.at,base:mine.base||"",values:flowTyped()}); mine.job=job.job_id; if(now()) paintModelUse(); await jobDone(job,j=>{if(now()&&mine.step!==j.step){mine.step=j.step; paintModelUse();}});
      const use=(await api("/flows/"+w.id)).use; w.use=use; modelsAnew(); if(flow?.id===w.id&&flow!==w){flow.use=use; paintModelUse();} else if(!now()) toast(`${w.name} works as a model.`);
      mine.job=""; if(now()){paintModelUse(); $("#flowrig .made")?.scrollIntoView({block:"nearest"});}
    }catch(e){if(e.message!=="Stopped.") oops(e);}
    mine.job=""; if(now()) paintModelUse();
  },
  rigstop:()=>rig.job&&api("/cancel/"+rig.job,{}).catch(oops),
  flowname:async()=>{const w=flow, name=await askText("Rename the workflow","","Rename",false,w.name); if(!name) return;
    try{await api("/flows/"+w.id,{name});}catch(e){return oops(e);} w.name=name; if(flow===w){$("#flowform h1").textContent=name; document.title=name+" · Slate Studio";}},
};
