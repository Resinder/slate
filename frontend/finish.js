"use strict";
// The look of the whole film (backend/finish.py), on the page: the same tables as an SVG filter, so that the quick preview and every clip show it at once. Glow and grain come with the render.
const lookId=k=>"look-"+k.replace(/ /g,"-");
function hangLooks(){ // once, when the options are there
  if($("#finishes")) return; const rows=m=>m.map(r=>r.join(" ")+" 0 0").join(" ")+" 0 0 0 1 0";
  document.body.insertAdjacentHTML("beforeend",`<svg id="finishes" width="0" height="0" aria-hidden="true" style="position:absolute">${Object.entries(O.finishes).map(([k,l])=>`<filter id="${lookId(k)}" x="0" y="0" width="1" height="1" color-interpolation-filters="sRGB"><feColorMatrix values="${rows(l.matrix)}"/><feComponentTransfer>${["R","G","B"].map((c,i)=>`<feFunc${c} type="table" tableValues="${l.tables[i].join(" ")}"/>`).join("")}</feComponentTransfer></filter>`).join("")}</svg>`);
}
const worn=k=>k&&k!=="none"&&O.finishes[k]?`url(#${lookId(k)})`:"";
function wearLook(el,on){ // el: around the pictures. on: they are not in the finished film, which has its look already
  const k=F.settings.finish, l=O.finishes[k], look=on&&worn(k); hangLooks();
  if(look){el.style.setProperty("--look",look); el.style.setProperty("--corners",[0,.25,.5,.75,1].map(d=>`rgb(0 0 0/${(1-Math.cos(Math.acos((1-l.corners)**.25)*d)**4).toFixed(3)}) ${d*100}%`).join(","));}
  else{el.style.removeProperty("--look"); el.style.removeProperty("--corners");}
}
const looksRow=()=>{const pic=F.scenes.map(thumb).find(Boolean); hangLooks();
  return `<span class="lab">Look of the whole film</span><div class="finishes" role="group" aria-label="Look of the whole film">${Object.entries(O.finishes).map(([k,l])=>`<button type="button" data-act="finish" data-v="${k}" data-k="fi${k}" title="${l.about}" aria-pressed="${F.settings.finish===k}"><span class="pic"${worn(k)?` style="filter:${worn(k)}"`:""}>${pic?`<img src="${url(pic)}" alt="">`:""}</span>${l.title}</button>`).join("")}</div>
    <p class="note small">${O.finishes[F.settings.finish].about}. You see tone and colour at once; the fine grain and the glow come with the finished film.</p>`;};
const finishActs={finish:b=>{const v=b.dataset.v; change(()=>F.settings.finish=v); $(`#fields [data-k="fi${v}"]`)?.focus();}};
