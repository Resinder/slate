"use strict";
// ================= the storyboard on paper, for whoever has to say yes to it; the browser's print window also saves it as a PDF =================
function sheetsHtml(){
  const at=starts(), st=F.settings, music=!st.music?"":F.song?`your music, ${F.song}`:st.musicstyle, n=F.scenes.length;
  const line=x=>{const who=F.cast.find(c=>c.id===x.speaker); return `<p class="line"><b>${esc(who?nameless(who):"Narrator")}${x.how?` <i>(${esc(x.how)})</i>`:""}</b>${esc(x.narration)}</p>`;};
  const row=(s,i)=>{const p=next(s)||onBill(s), camera=["shot","angle","lens","light"].filter(k=>s[k]).map(k=>nameOf(k,s[k])+(k==="angle"&&/^(low|high|ground)$/.test(s[k])?" angle":""));
    if(s.motion!=="static") camera.push(nameOf("motion",s.motion));
    if(i) camera.push(s.continues?"No cut":s.enter?nameOf("enter",s.enter):""); const words=st.narrate?linesOf(s):[];
    return `<tr><th scope="row">${i+1}<small>${clock(at[i])}<br>${secs(span(s,i))}</small></th><td><div class="cell">${p?`<img src="${url(p)}" alt="">`:"No picture yet"}</div></td>
      <td><p>${esc(s.visual)}</p>${s.text?`<p class="line"><b>On the picture</b>${esc(s.text)}</p>`:""}<p class="with">${camera.filter(Boolean).map(esc).join(", ")}</p></td>
      <td>${words.map(line).join("")||(st.narrate&&s.recording?`<p class="line"><b>A recording</b>${esc(s.recording)}</p>`:"")}${st.sfx&&s.sound?`<p class="line"><b>Sound</b>${esc(s.sound)}</p>`:""}</td></tr>`;};
  const cast=F.cast.filter(c=>c.image||c.look);
  return `<h1>${esc(F.title)}</h1><p class="facts">Storyboard, ${new Date().toLocaleDateString("en-GB",{day:"numeric",month:"long",year:"numeric"})}. ${n} scene${n===1?"":"s"}, ${clock(planned())} long, ${F.size.join("×")}.${music?` Music: ${esc(music)}.`:""}</p>
    <table style="--ar:${F.size[0]/F.size[1]}"${F.size[0]<F.size[1]?` class="tall"`:""}><thead><tr><th scope="col"><span class="sr">Scene</span></th><th scope="col">Picture</th><th scope="col">What we see</th><th scope="col">What we hear</th></tr></thead><tbody>${F.scenes.map(row).join("")}</tbody></table>
    ${F.cta?`<p class="facts">Call to action: ${esc(F.cta)}</p>`:""}
    ${cast.length?`<h2>Who and what is in it</h2><ul class="who">${cast.map(c=>`<li>${c.image?`<img src="${url(c.image)}" alt="">`:""}<div><b>${esc(nameless(c))}</b><p>${esc(c.look)}</p></div></li>`).join("")}</ul>`:""}
    <div class="yes"><span>Changes</span><span>Approved by</span><span>Date</span></div>`;
}
function laySheets(){ // also for Ctrl+P, which prints without asking us first
  if($("#sheets")||page!=="film"||F.mode==="edit"||!F.scenes.length) return;
  const el=document.createElement("section"); el.id="sheets"; el.innerHTML=sheetsHtml(); document.body.append(el); document.title=F.title+" storyboard";  // the name of the PDF
}
async function printBoard(){
  try{await settle();}catch(e){return oops(e);}
  $("#sheets")?.remove(); laySheets(); await Promise.all([...document.querySelectorAll("#sheets img")].map(i=>i.decode().catch(()=>{}))); if($("#sheets")) print();
}
addEventListener("beforeprint",laySheets); addEventListener("afterprint",()=>{if($("#sheets")){$("#sheets").remove(); paint();}});
