"use strict";
// The language of the pages. words.py puts SPEAKS into the page: lang, own (whether it was chosen here, not by the browser), all, and words.
// tr("English text",{name}) gives the translation, with {name} filled in. The text stands there as it is, so that test_words.py finds it, and is HTML: what comes from a user goes through esc() first.
const tr=(text,v={})=>(SPEAKS.words[text]??text).replace(/\{(\w+)\}/g,(m,k)=>v[k]??m);
const langName=l=>{const n=new Intl.DisplayNames([l],{type:"language"}).of(l); return n[0].toLocaleUpperCase(l)+n.slice(1);};  // each in its own language, so that everybody finds theirs
const langPick=()=>`<label class="small langpick">${tr("Language")} <select data-k="lang" id="lang"><option value="">${tr("As in the browser")}</option>${SPEAKS.all.map(l=>`<option value="${l}" lang="${l}"${SPEAKS.own&&l===SPEAKS.lang?" selected":""}>${langName(l)}</option>`).join("")}</select></label>`;
document.addEventListener("change",e=>{if(e.target.id!=="lang") return;
  document.cookie=`slate_lang=${e.target.value};path=/;samesite=lax;max-age=${e.target.value?31536000:0}`; location.reload();});
