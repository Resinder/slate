// Runs the page's scripts as index.html loads them, on a page that is not there. Finds what `node --check` cannot see:
// a name used in two files, two buttons with one name, something used before it exists. node tools/check_frontend.js
const fs=require("fs"), path=require("path"), vm=require("vm"), dir=path.join(__dirname,"../frontend");
const names=[...fs.readFileSync(path.join(dir,"index.html"),"utf8").matchAll(/<script src="\/static\/([\w.]+)"/g)].map(m=>m[1]);
const any=new Proxy(function(){},{get:(_,k)=>k===Symbol.toPrimitive?()=>"":k===Symbol.iterator?function*(){}:k==="then"?undefined:any,set:()=>true,apply:()=>any,construct:()=>any});
const heard=[], hear=(kind,f)=>{heard.push([kind,f]);}, doc=new Proxy(any,{get:(_,k)=>k==="addEventListener"?hear:any[k]});
const page=vm.createContext({console,URL,Intl,document:doc,location:{hash:"",search:"",origin:"",pathname:"/"},history:any,localStorage:any,sessionStorage:any,navigator:any,addEventListener:hear,matchMedia:()=>any,
  setTimeout:()=>0,clearTimeout(){},setInterval:()=>0,clearInterval(){},requestAnimationFrame:()=>0,fetch:()=>new Promise(()=>{}),Audio:any,Image:any,ResizeObserver:any,IntersectionObserver:any,MutationObserver:any});
page.window=page.self=page;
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
console.log("ok:",names.length,"scripts");
