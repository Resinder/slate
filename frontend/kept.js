"use strict";
// ================= the three dots on what is kept: the library, brands and workflows =================
// The same menu as on what was made (home.js: fillActs). data-what is the first part of the address on the server.
const keptDots=(what,x)=>`<button type="button" class="icon" popovertarget="deeds" data-act="keptmenu" data-what="${what}" data-id="${x.id}" data-title="${esc(x.name)}" data-k="t${x.id}" aria-haspopup="menu" title="Rename, delete" aria-label="More for ${esc(x.name)}">${icon("more")}</button>`;
const binButton=()=>`<button type="button" class="quiet" data-act="trash" data-k="trash" title="Recently deleted">${icon("trash")}Recently deleted</button>`;
// what other pages choose from, after something came back
const refetch=()=>Promise.all([loadKept(),api("/brands").then(r=>{M.brands=r.items;})]);
async function dropKept(what,id,title){
  letGoOf(id); await api(`/${what}/${id}`,undefined,"DELETE"); gone=[id]; toast(`“${title}” is deleted.`,"undelete","Undo");
  if(what==="brands"){M.brands=brandList().filter(b=>b.id!==id); if(DRAFT.brand===id) DRAFT.brand="";}
  if(what==="flows") delete LEFT["flow"+id];
}
const keptActs={
  keptmenu:b=>{const {what,id,title}=b.dataset, item=(act,pic,name)=>actsItem(act,pic,name,id,` data-what="${what}" data-title="${esc(title)}"`);
    fillActs(b,item("keptname","pen","Rename")+(what==="flows"?"":item("keptcopy","copy","Make a copy"))+(what==="library"?item("keptstar","star",kept.find(e=>e.id===id)?.liked?"Remove from favourites":"Add to favourites")+item("pickthis","check","Choose several"):"")+item("keptdrop","trash","Delete"));},
  keptname:async b=>{const {what,id,title}=b.dataset, name=(await askText("Rename","","Rename",false,title)); if(!name||name===title) return;
    try{if(what==="library") await sendEntry({...kept.find(e=>e.id===id),name,without:[]}); else await api(`/${what}/${id}`,{name}); toast("Renamed."); await repaint();}catch(e){oops(e);}},
  keptstar:async b=>{const e=kept.find(e=>e.id===b.dataset.id); try{await sendEntry({...e,liked:!e.liked,without:[]}); await repaint();}catch(x){oops(x);}},
  keptcopy:async b=>{const {what,id}=b.dataset; try{const x=await api(`/${what}/${id}/copy`,{}); toast(`“${x.name}” is ready.`); await repaint();}catch(e){oops(e);}},
  keptdrop:async b=>{const {what,id,title}=b.dataset; try{await dropKept(what,id,title);}catch(e){oops(e);} await repaint(); intoPage();},
};
