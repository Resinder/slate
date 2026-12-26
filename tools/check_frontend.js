// Runs the page's scripts as index.html loads them, on a page that is not there. Finds what `node --check` cannot see:
// a name used in two files, two buttons with one name, something used before it exists. node tools/check_frontend.js
const fs=require("fs"), path=require("path"), vm=require("vm"), dir=path.join(__dirname,"../frontend");
const names=[...fs.readFileSync(path.join(dir,"index.html"),"utf8").matchAll(/<script src="\/static\/([\w.]+)"/g)].map(m=>m[1]);
const any=new Proxy(function(){},{get:(_,k)=>k===Symbol.toPrimitive?()=>"":k===Symbol.iterator?function*(){}:k==="then"?undefined:any,set:()=>true,apply:()=>any,construct:()=>any});
const heard=[], hear=(kind,f)=>{heard.push([kind,f]);}, doc=new Proxy(any,{get:(_,k)=>k==="addEventListener"?hear:any[k]});
const page=vm.createContext({console,URL,Intl,document:doc,location:{hash:"",search:"",origin:"",pathname:"/"},history:any,localStorage:any,sessionStorage:any,navigator:any,addEventListener:hear,matchMedia:()=>any,
  setTimeout:()=>0,clearTimeout(){},setInterval:()=>0,clearInterval(){},requestAnimationFrame:()=>0,fetch:()=>new Promise(()=>{}),Audio:any,Image:any,ResizeObserver:any,IntersectionObserver:any,MutationObserver:any});
page.window=page.self=page; vm.runInContext(`const SPEAKS={lang:"en",own:false,all:["en"],words:{}};`,page);  // words.py puts it into the page
const all=fs.readdirSync(dir).filter(n=>n.endsWith(".js")), lost=all.filter(n=>!names.includes(n));
if(lost.length) throw new Error("not in index.html: "+lost);
// what may happen while the rest still loads: the window changes its size (a phone does at nearly every start), a key, another tab
const early=n=>{for(const [kind,f] of heard) if(["resize","keydown","focus","visibilitychange"].includes(kind)) try{f({key:"a",target:{matches:()=>false,closest:()=>null},preventDefault(){}});}catch(e){throw new Error(`${kind} after ${n}, before the rest is there: ${e.message}`);}};
const home={};                       // function -> its file: of two functions with one name the later one wins without a word
for(const n of names){
  const code=fs.readFileSync(path.join(dir,n),"utf8"); vm.runInContext(code,page,{filename:n}); if(names.indexOf(n)<names.indexOf("app.js")) early(n);
  for(const [,f] of code.matchAll(/^(?:async )?function\*? ?(\w+)/gm)){if(home[f]) throw new Error(`function ${f} is in ${home[f]} and in ${n}`); home[f]=n;}
}
// the quick preview crosses the effects as film.tracks does (backend/test_cuts.py): one level, from the cut on, and a recording that runs on is one
const same=(a,b,what)=>{if(JSON.stringify(a)!==JSON.stringify(b)) throw new Error(`${what}: ${JSON.stringify(a)} is not ${JSON.stringify(b)}`);};
const film=(...more)=>vm.runInContext("F=JSON.parse("+JSON.stringify(JSON.stringify({settings:{sfx:true,vol_sfx:100,vol_voice:100},scenes:more.map((m,n)=>({id:"s"+n,state:"ok",take:0,vol:100,takes:[{clip:n+".mp4",sec:4,fps:24}],effect:{wav:n+".wav",at:0,sec:12,fresh:true},...m}))}))+")",page);
const at=(i,o)=>vm.runInContext(`around(${i},${o})`,page).map(x=>x&&[x.wav,+x.at.toFixed(2),+(x.vol/.7).toFixed(2)]);
film({},{on:true}); same(at(1,.4),[["1.wav",.4,.71],["0.wav",4.4,.71]],"a scene that goes on"); same(at(1,1),[["1.wav",1,1],null],"after it");
film({},{}); same(at(1,.1),[["1.wav",.1,1],null],"a cut"); film({},{enter:"dissolve",enter_sec:1}); same(at(1,.5),[["1.wav",.5,1],["0.wav",4.5,.5]],"a transition");
film({},{on:true,effect:{wav:"0.wav",at:4,sec:12,fresh:true}}); same(at(1,.1),[["0.wav",4.1,1],null],"one recording");
// the channels: a recording that runs on is one block, a line lies in the channel of who says it, and muting ends when the channel is gone
film({},{effect:{wav:"0.wav",at:4,sec:12,fresh:true,from:"s0"}},{effect:null}); vm.runInContext(`Object.assign(F.settings,{narrate:true,music:false}); F.tunes=[]; F.sounds=[]; F.cast=[{id:"c",name:"Ada"}]; F.scenes.forEach((s,i)=>{s.sound="wind"; s.narration=""; s.replies=[]; if(!i) s.effect.from="s0";}); Object.assign(F.scenes[1],{speaker:"",narration:"One.",replies:[{speaker:"c",narration:"Two."}],line:{wav:"l.wav",sec:3,fresh:true,versions:[],parts:[{at:0,sec:1,wav:"a.wav"},{at:1.4,sec:1.6,wav:"b.wav"}]}})`,page);
same(vm.runInContext(`blocks().map(b=>[b.ch,b.id,b.state,b.scenes.length,b.wav||""])`,page),[["fx","s0","ok",2,"0.wav"],["narr","s1","ok",1,"a.wav"],["cast","s1","ok",1,"b.wav"],["fx","s2","missing",1,""]],"blocks");
same(vm.runInContext(`(()=>{const l=[]; solo.add("cast"); l.push(silent("narr"),silent("cast")); F.scenes[1].replies=[]; l.push(silent("narr")); solo.clear(); return l;})()`,page),[true,false,false],"only the characters");
// sounds stay with the picture of their clip when clips change, and with their second when the switch is off
const clips=(...list)=>list.map(([id,sec,cut=0])=>({id,state:"ok",take:0,vol:100,takes:[{clip:id+".mp4",sec:sec+cut,fps:24,...(cut&&{trim:[cut,0]})}]}));
const moved=(before,after,...ats)=>vm.runInContext(`(()=>{F=${JSON.stringify({settings:{},scenes:clips(...before),sounds:ats.map((at,n)=>({id:"t"+n,at,len:1}))})}; const was=anchors(); F.scenes=${JSON.stringify(clips(...after))}; carryTones(was); return F.sounds.map(x=>Math.round(x.at*10)/10);})()`,page);
const two=[["a",4],["b",4]]; same(moved(two,[["n",3],...two],1,5),[4,8],"a clip before them"); same(moved(two,[["a",4],["n",3],["b",4]],1,5),[1,8],"a clip between them");
same(moved(two,[["b",4],["a",4]],1,5),[5,1],"clips change places"); same(moved(two,[["a",3,1],["b",4]],2,5),[1,4],"the beginning is cut away"); same(moved(two,[["b",4]],1,5),[1,1],"the clip is deleted");
vm.runInContext("follows=false",page); same(moved(two,[["n",3],...two],1,5),[1,5],"the switch is off"); vm.runInContext("follows=true",page);
// a clip that went on from the one before starts with a cut when something is put between them
same(vm.runInContext(`(()=>{F={settings:{},sounds:[],scenes:[{id:"a"},{id:"n"},{id:"b",continues:true},{id:"c",continues:true}]}; cutIn(new Set(["a","b","c"])); return F.scenes.map(s=>!!s.continues);})()`,page),[false,false,false,true],"something between two clips of one shot");
// who is named in the words of a scene, also with Turkish endings; the longest name first, and nobody by half a name
const folk=[["k","person","Kaya"],["y","person","Young Kaya"],["s","person","The Shadow"],["g","place","Old gym"],["r","place","Sokak"],["a","person","Ada"],["n","person","Ann"],["e","person","Elif Arslan"],["i","person","İrem"],["t","object","Kupa"]].map(([id,kind,name])=>({id,kind,name}));
for(const [text,ids] of [["Kaya hits.","k"],["Kaya'nın yumruğu, Ada’ya","ak"],["Kaya's fist","k"],["Kayanın yumruğu","k"],["Young Kaya runs","y"],["Young Kaya and Kaya","ky"],["the Shadow waits","s"],["a shadow on the wall",""],["In the OLD GYM","g"],["Sokağa çıkar","r"],["boş sokakta","r"],["Adam sits",""],["Anne sings",""],
  ["Elif turns","e"],["Arslan turns",""],["IREM ve irem","i"],["Kupayı kaldırır","t"],["bir kaya düşer",""],["",""]]) same(vm.runInContext(`named(${JSON.stringify(text)},${JSON.stringify(folk)}).sort().join("")`,page),ids,"named in: "+text);
// ordinary words are nobody: Turkish endings follow the vowel and the last letter of the name, and a capital at the beginning of a sentence says little
const things=[["b","place","Bar"],["c","object","Car"],["u","object","Cup"],["p","object","Cap"],["i","object","Pin"],["e","place","Ev"],["g","object","Glove"],["o","object","Araba"],["s","place","Sokak"],["C","person","Can"],["W","person","Will"],["G","person","Grace"],["M","person","Mark"],["K","person","Kaya"]].map(([id,kind,name])=>({id,kind,name}));
for(const [text,ids] of [["He fights with bare hands",""],["She takes care of him",""],["A cube of ice",""],["A man in a cape",""],["A pine tree",""],["a cabin in the woods, a taxi",""],["Bara girer","b"],["Arabaya biner","o"],["Sokağa çıkar","s"],["Evde oturur","e"],["Eve döner","e"],["EVİN ÖNÜ","e"],["even now",""],
  ["two cars","c"],["red gloves","g"],["Can he win?",""],["Will the boy win? Can Kaya win?","K"],["He waits. Mark the spot.",""],["Can'ın yumruğu","C"],["Can koşar.","C"],["Can Kaya'ya vurur.","CK"],["Grace hits the bag. Mark runs.","GM"],["He asks if Will can win.","W"]]) same(vm.runInContext(`named(${JSON.stringify(text)},${JSON.stringify(things)}).sort().join("")`,page),[...ids].sort().join(""),"named in: "+text);
same(vm.runInContext(`(()=>{F={cast:${JSON.stringify(folk)}}; return ["Kaya: Come on!","kaya : a: b","At 8: he ran","Kaya and Ada: we"].map(narration=>{const x=saidBy({narration}); return x&&[x.c.id,x.line];});})()`,page),[["k","Come on!"],["k","a: b"],null,null],"who says it");
console.log("ok:",names.length,"scripts");
