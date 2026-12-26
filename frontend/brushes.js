"use strict";
// Choosing what draws and animates: a picture model, a style add-on that works with it, a video model. The value stays in a hidden <select>, so a form, a film
// or a preset sees an ordinary field; what people see is a button with an example, and behind it all of them with theirs.
const asBrush=as=>flowsAs(as).map(x=>({...x,base:"",family:x.family||"workflow"}));  // without a family of its own no add-on goes with it
const BRUSHES={
  imgmodel:{name:"Picture model",ask:"Which model draws?",none:"auto",icon:"picture",plain:"Automatic",list:()=>M.image_models.map(id=>({id,name:M.image_titles[id]||id,...M.image_about?.[id]})).concat(asBrush("picture"))},
  vidmodel:{name:"Video model",ask:"Which model animates?",none:"auto",icon:"motion",plain:"Automatic",list:()=>(M.video_models||[]).map(id=>({id,name:M.video_titles[id]||id,...M.video_about?.[id]})).concat(asBrush("video"))},
  lora:{name:"Style add-on (LoRA)",ask:"Which style?",none:"",icon:"spark",plain:"No add-on",list:()=>M.loras},
};
const brushIn=(k,one)=>app.querySelector(one?`.brush [data-f=${k}]`:`.brush [name=${k}],.brush [data-s=${k}]`)  /* one: that of the open scene, where nothing chosen means as in the film */, brushNow=(k,v)=>BRUSHES[k].list().find(x=>x.id===v);
const goodAt=base=>{const g=goods(); return g[base]||g[{ZImageBase:"ZImageTurbo"}[base]||(base||"").replace(/-base$/,"")]||"";};
const matches=(lora,model)=>!lora?.family||(model?.family?lora.family===model.family:!lora.only);  // only: Auto has no model for it, just a workflow
const sample=(x,pic)=>icon(pic)+(x?.image?`<img src="${esc(x.image)}" alt="" loading="lazy" referrerpolicy="no-referrer">`:"");  // the icon stays behind it, in case the picture does not load
function brushFace(k,v,model){
  const b=BRUSHES[k], x=brushNow(k,v), off=k==="lora"&&v&&!matches(x,brushNow("imgmodel",model));
  return `<span class="ex">${sample(x,b.icon)}</span><span class="txt"><small${off?` class="warn"`:""}>${off?"Does not work with this picture model":b.name}</small><span class="named">${esc(v===b.none?b.plain:x?.name||(!v?"As in the film":v.startsWith("flow:")?"A workflow that is not here":v))}</span></span>`;
}
// attrs: what the field is called there; model: the picture model that an add-on has to work with
const brush=(k,attrs,v,model="auto")=>`<div class="brush"><select hidden ${attrs}>${attrs.startsWith("data-f")?opt("","As in the film",v):""}${({lora:loras,vidmodel:animators}[k]||models)(v)}</select><button type="button" class="choice" data-act="brush" data-v="${k}" data-k="b${k}"${attrs.startsWith("data-f")?" data-one":""}>${brushFace(k,v,model)}</button></div>`;
function paintBrushes(){for(const k in BRUSHES){const s=brushIn(k); if(s) put(s.nextElementSibling,brushFace(k,s.value,brushIn("imgmodel")?.value));}}
function takeBrush(what,one){ // one step, so that one undo takes back all of it
  if(one) return change(()=>Object.assign(scene(),what));
  if(page==="film") return change(()=>Object.assign(F.settings,what)); for(const k in what) brushIn(k).value=what[k]; paintBrushes();
}
function brushDialog(k,one){
  const b=BRUSHES[k], cur=brushIn(k,one).value, model=one?null:brushNow("imgmodel",brushIn("imgmodel").value), lora=one?null:brushNow("lora",brushIn("lora").value), d=$("#dialog"), auto=M.image_titles[M.image_auto];
  const all=b.list(), here=k==="lora"?all.filter(x=>matches(x,model)):all, away=all.length-here.length, first=(k==="lora"?model:brushNow(k,cur))?.base, order=[first,...Object.keys(goods())], at=x=>(order.indexOf(x)+1||99);
  const groups=Object.entries(Object.groupBy(here.sort((x,y)=>at(x)-at(y)||byName(x.base||"",y.base||"")||byName(x.name,y.name)).sort((x,y)=>!!x.as-!!y.as),x=>x.as?"flow":k==="lora"&&x.base||""));
  const kind=x=>x.as?"from ComfyUI":[baseName(x.base)!==x.name&&baseName(x.base),goodAt(x.base)].filter(Boolean).join(": ");
  const tile=x=>`<div class="tile"><button class="open" data-act="chosen" data-v="${esc(x.id)}" aria-pressed="${x.id===cur}"><span class="pic">${sample(x,x.as?"flow":b.icon)}</span><h3>${esc(x.name)}</h3>${k==="lora"?"":`<p class="dust small">${esc(cap(kind(x)))}</p>`}</button></div>`;
  const none=k==="lora"?"The model draws in its own way":k==="vidmodel"?`Slate Studio chooses. Now: ${esc(M.video_auto)}${goodAt(M.video_auto)?`, ${goodAt(M.video_auto)}`:""}`:lora?`One that works with ${esc(lora.name)}`:auto?`Slate Studio chooses. Now: ${esc(auto)}`:"Slate Studio chooses by your words";
  sifts.brush=""; d.className="choices"; d.onclose=()=>{d.innerHTML=""; d.className="";};
  d.innerHTML=`<div class="shead"><h2>${b.ask}</h2>${siftBox("brush",all.length,{lora:"style add-ons",vidmodel:"video models"}[k]||"picture models","#dialog .rack .tile")}<form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>
    <div class="racks"><p class="dust sifted" role="status"></p>${one?`<button type="button" class="choice" data-act="chosen" data-v="" aria-pressed="${!cur}"><span class="ex">${icon("scenes")}</span><span class="txt">As in the film<small>${esc(F.settings[k]==="auto"?"Automatic":brushNow(k,F.settings[k])?.name||F.settings[k])}</small></span></button>`:""}<button type="button" class="choice" data-act="chosen" data-v="${b.none}" aria-pressed="${cur===b.none}"><span class="ex">${icon(k==="lora"?"x":"spark")}</span><span class="txt">${b.plain}<small>${none}</small></span></button>
    ${groups.map(([base,xs])=>`<section class="rack">${base==="flow"?"<h3>Your workflows</h3>":base?`<h3>For ${esc(baseName(base))} models</h3>`:""}<div class="grid">${xs.map(tile).join("")}</div></section>`).join("")}
    <div class="rackend">${away?`<p class="dust">${away} more ${away===1?"works":"work"} only with ${model?`other picture models than ${esc(model.name)}`:"a workflow of yours. Choose that as the picture model first"}.</p>${model?`<button type="button" data-act="brushall">Let Slate Studio choose the model</button>`:""}`:""}<button type="button" class="quiet" data-act="findbrush" data-v="${k}">${icon("search")}Find more ${{lora:"add-ons",vidmodel:"video models"}[k]||"picture models"}</button></div></div>`;
  chosen=v=>{
    if(!brushIn(k,one)) return; if(one){takeBrush({[k]:v},true); document.querySelector(`[data-k=b${k}][data-one]`)?.focus(); return;}
    const now=brushNow("imgmodel",v), had=brushNow("lora",brushIn("lora").value), off=k==="imgmodel"&&had&&!matches(had,now);
    takeBrush(off?{imgmodel:v,lora:""}:{[k]:v}); if(off) toast(`The style add-on ${had.name} does not work with ${now.name}, so it is off now.`);
    document.querySelector(`[data-k=b${k}]`)?.focus();
  };
  if(!d.open) d.showModal(); (d.querySelector("[aria-pressed=true]")||d.querySelector(".racks .choice")).focus();
}
const brushActs={
  brush:b=>brushDialog(b.dataset.v,"one" in b.dataset),
  brushall:()=>{takeBrush({imgmodel:"auto"}); brushDialog("lora");},
  findbrush:async b=>{
    const k=b.dataset.v, lora=k==="lora", now=brushIn("imgmodel")?.value, base=lora&&(brushNow("imgmodel",now)||brushNow("imgmodel",M.image_auto))?.base||"";
    await closed(); Object.assign(Z,{tab:"find",on:true,items:null,q:"",base,kind:{lora:"lora",vidmodel:"video"}[k]||"picture",site:"civitai"}); location.hash="#/models";
  },
};
