"use strict";
// An SVG, chosen by the user or found on a web page, becomes a PNG here: the server reads only pixels, and in a picture nothing of an SVG can run or load.
async function drawSvg(text,side=1400){
  const no=()=>{throw new Error("This SVG cannot be read. Save it as a PNG and try again.");}, el=new DOMParser().parseFromString(text,"text/html").querySelector("svg"); if(!el) no();
  el.querySelectorAll("*").forEach(x=>{if(x.localName.includes(":")) x.remove();});  // what drawing programs note for themselves
  for(const x of [el,...el.querySelectorAll("*")]) for(const a of [...x.attributes]) if(!a.namespaceURI&&!/^[a-z_][\w.-]*$/i.test(a.name)) x.removeAttribute(a.name);  // HTML allows names that XML does not
  const px=k=>/^\s*[\d.]+\s*(px)?\s*$/.test(el.getAttribute(k)||"")?parseFloat(el.getAttribute(k)):0, box=(el.getAttribute("viewBox")||"").trim().split(/[\s,]+/).map(Number);
  let w=px("width"), h=px("height"); if(box.length===4&&box[2]>0&&box[3]>0) [w,h]=box.slice(2); else if(w&&h) el.setAttribute("viewBox",`0 0 ${w} ${h}`); else no();
  const k=side/Math.max(w,h); w=Math.max(1,Math.round(w*k)); h=Math.max(1,Math.round(h*k)); el.setAttribute("width",w); el.setAttribute("height",h); el.style.display="inline";
  const src=URL.createObjectURL(new Blob([new XMLSerializer().serializeToString(el)],{type:"image/svg+xml"}));
  try{
    const i=new Image(), c=document.createElement("canvas"); await new Promise((ok,bad)=>{i.onload=ok; i.onerror=bad; i.src=src;}).catch(no); c.width=w; c.height=h; const g=c.getContext("2d"); g.drawImage(i,0,0,w,h);
    if(!g.getImageData(0,0,w,h).data.some((v,n)=>n%4===3&&v)) throw new Error("There is nothing to see in this SVG."); return await new Promise(ok=>c.toBlob(ok,"image/png"));
  }finally{URL.revokeObjectURL(src);}
}
async function withoutSvg(form){ // a form for the server, with a PNG for every SVG
  if(![...form.values()].some(v=>v.type==="image/svg+xml")) return form; const out=new FormData();
  for(const [k,v] of form) if(v.type==="image/svg+xml") out.append(k,await drawSvg(await v.text()),v.name.replace(/\.svg$/i,"")+".png"); else out.append(k,v);
  return out;
}
