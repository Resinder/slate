// Runs the page's scripts as index.html loads them, on a page that is not there. Finds what `node --check` cannot see:
// a name used in two files, two buttons with one name, something used before it exists. node tools/check_frontend.js
const fs=require("fs"), path=require("path"), vm=require("vm"), dir=path.join(__dirname,"../frontend");
const names=[...fs.readFileSync(path.join(dir,"index.html"),"utf8").matchAll(/<script src="\/static\/([\w.]+)"/g)].map(m=>m[1]);
const any=new Proxy(function(){},{get:(_,k)=>k===Symbol.toPrimitive?()=>"":k===Symbol.iterator?function*(){}:k==="then"?undefined:any,set:()=>true,apply:()=>any,construct:()=>any});
const page=vm.createContext({console,URL,Intl,document:any,location:{hash:"",search:"",origin:"",pathname:"/"},history:any,localStorage:any,sessionStorage:any,navigator:any,addEventListener(){},matchMedia:()=>any,
  setTimeout:()=>0,clearTimeout(){},setInterval:()=>0,clearInterval(){},requestAnimationFrame:()=>0,fetch:()=>new Promise(()=>{}),Audio:any,Image:any,ResizeObserver:any,IntersectionObserver:any,MutationObserver:any});
page.window=page.self=page;
const all=fs.readdirSync(dir).filter(n=>n.endsWith(".js")), lost=all.filter(n=>!names.includes(n));
if(lost.length) throw new Error("not in index.html: "+lost);
const home={};                       // function -> its file: of two functions with one name the later one wins without a word
for(const n of names){
  const code=fs.readFileSync(path.join(dir,n),"utf8"); vm.runInContext(code,page,{filename:n});
  for(const [,f] of code.matchAll(/^(?:async )?function\*? ?(\w+)/gm)){if(home[f]) throw new Error(`function ${f} is in ${home[f]} and in ${n}`); home[f]=n;}
}
console.log("ok:",names.length,"scripts");
