"use strict";
// Who and what the words of a scene name: they are put into the scene while the user writes. Whom the user took off (scene.off) stays off.
const NAMING={was:null,timer:0};
const lowered=t=>String(t||"").replace(/[İIı]/g,"i").toLowerCase();  // İrem, Irem and irem are one name, and no letter moves
const PLAIN_WORDS=new Set("a an the of and with or old young little big small tall man woman boy girl child lady mr mrs ms miss dr sir captain king queen prince princess doctor professor uncle aunt bir bay bayan genç yaşlı küçük büyük".split(" "));
const HARD={k:"[kğ]",p:"[pb]",t:"[td]","ç":"[çc]"};  // sokak, sokağa
const asIs=t=>t.replace(/[.*+?^${}()|[\]\\/]/g,"\\$&");
// A name with an apostrophe and any ending (Kaya's, Kaya'nın), or with a Turkish ending written on to it (sokakta) or an English s (cars). whole: also with one letter (sokağa), which in a person's name makes somebody else (Ann, Anne)
const nameSearch=(name,whole)=>{const n=lowered(name).trim().replace(/^(the|an?|bir) /,""), last=n.at(-1), ends="n?[iuü]n|n?[dt][ae]n?|y?l[ae]|y[iuüae]|l[ae]r[iuüae]?n?"+(whole?"|n?[iuüae]|e?s":"");
  return n.length>1&&new RegExp(`(?<![\\p{L}\\p{N}])(?:${asIs(n)}(?:['’]\\p{L}+|(?<on>${n.length>2||whole?ends:"(?!)"}))?|${asIs(n.slice(0,-1))}${whole&&HARD[last]||"(?!)"}(?<soft>[iuüae]))(?![\\p{L}\\p{N}])`,"gu");};
// Whether a Turkish ending fits what it is written on to: its vowels follow the last one of the name (Bar: bara, not bare), d is t after a hard letter
const turkish=t=>t.toLocaleLowerCase("tr"), HIGH={a:"ı","ı":"ı",e:"i",i:"i",o:"u",u:"u","ö":"ü","ü":"ü"};
function fits(name,end){
  if(/^e?s$/.test(end)) return end===(/(s|x|z|ch|sh)$/i.test(name.trim())?"es":"s");
  const vowels=turkish(name).match(/[aeıioöuü]/g)||[]; let v=vowels.at(-1);
  if(/^n?[dt]/.test(end)&&/[fstkçşhp]$/.test(turkish(name).trim())!==/^n?t/.test(end)) return false;
  if(end==="e"&&vowels.length<2&&name.trim().length>2) return false;  // pine, stripe: more often an English word than Pin and an ending
  return [...end].every(c=>{if(!/[aeıioöuü]/.test(c)||!v) return true; const good=/[ae]/.test(c)?c===(/[aıou]/.test(v)?"a":"e"):c===HIGH[v]; v=c; return good;});
}
// "Can he win?", "Mark the spot": at the beginning of a sentence these are no names when such a word follows
const ASKS=/^(can|will|may)$/, BEGINS=/^(can|will|may|mark|grace|hope|pat|sue|grant|rob|chase|chance|skip|drew|bill|frank|rose)$/;
const noName=(text,at,word)=>{const next=text.slice(at+word.length), w=lowered(word);
  return BEGINS.test(w)&&/(^|[.!?:;…"“”\n])\s*$/.test(text.slice(0,at))&&(/^\s+(the|an?|this|that|these|those|it|its|he|she|we|you|they|i|him|her|his|them|us|our|your|my|their|there|all|some|any|no|not|every)(\w*one|\w*body)?(?![\p{L}\p{N}'’])/iu.test(next)||ASKS.test(w)&&/^\s+\p{Lu}[^.!…\n]*\?/u.test(next));};
function named(text,cast){ // the ids of those in the text. The longest name first: "Young Kaya" is not "Kaya"
  let low=lowered(text); const got=[], big=c=>/^\p{Lu}/u.test(c.name.trim());
  const find=(c,name,own)=>{const re=nameSearch(name,c.kind!=="person"); let hit=false; if(re) low=low.replace(re,(m,...x)=>{
    const {on,soft}=x.pop(), at=x.at(-2), end=on||soft, person=c.kind==="person";
    if((own||person&&big(c))&&!/\p{Lu}/u.test(text[at])||end&&!fits(name,turkish(text.slice(at+m.length-end.length,at+m.length)))||person&&noName(text,at,m)) return m;
    hit=true; return " ".repeat(m.length);}); if(hit&&!got.includes(c.id)) got.push(c.id);};
  const all=cast.filter(c=>c.name?.trim()).sort((a,b)=>b.name.trim().length-a.name.trim().length), firsts=c=>lowered(c.name).trim().split(/\s+/).filter(w=>!PLAIN_WORDS.has(w));
  for(const c of all) find(c,c.name);
  for(const c of all.filter(c=>c.kind==="person"&&/\s/.test(c.name.trim()))){const [first]=firsts(c); if(first&&!all.some(x=>x!==c&&x.kind==="person"&&firsts(x).includes(first))) find(c,first,true);}
  return got;
}
const NAMED_IN=["visual","action","ending","blocking"], shownWords=s=>NAMED_IN.map(k=>s[k]||"").join("\n");
const namedNow=()=>new Map(F.scenes.map(s=>[s.id,named(shownWords(s),F.cast)]));
// To be called before the words of a scene, or who is in the cast, change. A little later, those who are named since then are put in.
// A scene that has a picture already is left alone, unless it is the one that is written: a new person in it means drawing it again.
function readNames(){
  const fid=F.fid, at=scene()?.id; NAMING.was??={fid,m:namedNow()}; clearTimeout(NAMING.timer);
  NAMING.timer=setTimeout(()=>{
    const was=NAMING.was; NAMING.was=null; if(page!=="film"||F?.fid!==was.fid||busy()) return;
    const now=namedNow(), add=F.scenes.map(s=>[s,s.id===at||!s.takes.length&&!s.image?now.get(s.id).filter(id=>!(was.m.get(s.id)||[]).includes(id)&&!s.cast.includes(id)&&!s.off?.includes(id)).slice(0,Math.max(0,CAST_MAX-s.cast.length)):[]]).filter(([,ids])=>ids.length);
    if(!add.length) return; snap(); typedLast=""; add.forEach(([s,ids])=>s.cast.push(...ids));
    const who=[...new Set(add.flatMap(([,ids])=>ids))].map(id=>nameless(F.cast.find(c=>c.id===id))).join(" and "), here=scene();
    if(here) here.cast.forEach(id=>document.querySelector(`#fields [data-act=inscene][data-id="${id}"]`)?.setAttribute("aria-pressed","true"));  // in place: somebody is typing
    paintStrip(); paintView(); paintTools(); dirty(); toast(`${who}: now in ${add.length>1?add.length+" scenes":add[0][0]===here?"this scene":clipName(F.scenes.indexOf(add[0][0])).toLowerCase()}, because the words say so.`,"undo","Undo");
  },700);
}
const hereFirst=(s,people)=>[...people].sort((a,b)=>s.cast.includes(b.id)-s.cast.includes(a.id));
// "Kaya: Come on!" as the words of a scene: the name is not to be read out, it says who speaks
const saidBy=s=>{const m=/^\s*([^:\n]{2,60}):\s*(\S[^]*)$/.exec(s.narration||""), people=F.cast.filter(c=>c.kind==="person"&&c.name), ids=m&&named(m[1][0].toUpperCase()+m[1].slice(1),people); return ids?.length===1&&!s.recording?{c:people.find(c=>c.id===ids[0]),line:m[2]}:null;};
const saysIt=s=>{const x=saidBy(s); return x?`<button type="button" class="wide" data-act="saysit">${icon("voice")}${esc(x.c.name)} says this</button>`:"";};
const mentionActs={saysit:()=>{const s=scene(), x=saidBy(s); if(x) change(()=>{s.speaker=x.c.id; s.narration=x.line; if(!s.cast.includes(x.c.id)) s.cast.push(x.c.id);}); $("#fields [data-f=narration]")?.focus();}};
