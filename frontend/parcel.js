"use strict";
// ================= everything of a finished film in one zip: its versions, subtitles, texts, covers and posters (GET /film/{fid}/package) =================
const parcelPart=()=>fold("parcel","Everything in one zip","For a client, to keep",`<p class="dust">For a client or your archive: the film and its versions, subtitles, the text, cover and posters, in folders.</p>
    <button type="button" data-act="parcel">${icon("download")}Choose what goes in</button>`);
async function parcelDialog(b){
  const {fid,title}=F, d=$("#dialog"); let got; b.disabled=true;
  try{await settle(); got=await api(`/film/${fid}/package`);}catch(e){b.disabled=false; return oops(e);}
  if(!b.isConnected) return;  // closed meanwhile
  await closed(); const {films,posters}=got, editor=films.some(f=>f.editor);
  const holds=f=>esc([...f.platforms,f.subtitles.length&&`subtitles (${f.subtitles.map(tongue).join(", ")})`,f.post&&"text for the post",f.cover&&"cover"].filter(Boolean).join(", "));
  const row=f=>check(`name="films" value="${f.fid}"${f.done?"":" disabled"}`,f.done,esc(f.title),f.done?`The film${holds(f)?", "+holds(f):""} · ${gb(f.size).replace(" ","&nbsp;")}`:"Not up to date. Open it and update it first.");
  d.className="export openings parcel"; d.onclose=()=>{d.innerHTML=""; d.onchange=null;};
  d.innerHTML=`<div class="shead"><h2>Everything in one zip</h2><form method="dialog"><button class="icon quiet" aria-label="Close">${icon("x")}</button></form></div>
    <p class="dust">${films.length>1?"The other versions get a folder each.":"Shorter versions, other openings and languages of this film would be here too."}</p>
    <div role="group" aria-labelledby="parcelfilms"><span class="lab" id="parcelfilms">${films.length>1?"Versions of the film":"The film"}</span>${films.map(row).join("")}</div>
    ${posters.length?`<div role="group" aria-labelledby="parcelposters"><span class="lab" id="parcelposters">Posters</span>${posters.map(p=>check(`name="posters" value="${p.id}"`,true,`<img src="/poster/${p.id}/portrait.jpg?w=80" alt="">${esc(p.title)}`,p.pictures>1?`${p.pictures} pictures to swipe through, in all sizes`:"In all sizes, and as a PDF to print")).join("")}</div>`:""}
    ${editor?`<span class="lab">For a video editor</span>${check(`name="editor"`,false,"The zip with clips, sound tracks and timeline","Most clients only need the finished film.")}`:""}
    <div class="end" id="parcelget"></div>`;
  d.onchange=()=>{
    const on=k=>[...d.querySelectorAll(`[name=${k}]:checked`)].map(x=>x.value), ids=on("films"), pics=on("posters"), more=on("editor").length, n=films.filter(f=>ids.includes(f.fid)).reduce((n,f)=>n+f.size+(more?f.editor:0),0);
    $("#parcelget").innerHTML=ids.length||pics.length?`<a class="btn primary" href="/film/${fid}/package.zip?films=${ids}&posters=${pics}${more?"&editor=1":""}" download="${esc(saveAs({title,file:".zip"}))}">${icon("download")}Download the zip${n?" · "+gb(n):""}</a>`:`<button type="button" class="primary" disabled>Choose what goes in</button>`;
  };
  d.onchange(); d.showModal();
}
const parcelActs={parcel:parcelDialog};
