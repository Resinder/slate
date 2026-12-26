// Opens every page in the engines of Chrome, Firefox and Safari, on a computer and on a phone, and does the daily work in them. Fails on an error in a page, on something wider than the screen, and on work that does not get done.
// It runs against the pretend studio (pretend.py). Once: npm install --no-save playwright && npx playwright install. Then: node tools/walk.js [chromium] [firefox] [webkit] [phone]
const {spawn}=require("child_process"), path=require("path"), assert=require("assert"), {chromium,firefox,webkit,devices}=require("playwright");
const PORT=7897, U=`http://127.0.0.1:${PORT}/`, DESK={viewport:{width:1440,height:830}}, FOUND=[];
const KINDS={chromium:[chromium,DESK],firefox:[firefox,DESK],webkit:[webkit,DESK],phone:[webkit,devices["iPhone 13"]]};
const ROOMS=["film","ad","edit","video","picture","logo","poster","object","music","voice","dub","flow"].map(r=>"make/"+r);
const get=async at=>(await fetch(U+at)).json(), pause=ms=>new Promise(r=>setTimeout(r,ms));
const until=async(what,fn,sec=20)=>{for(const end=Date.now()+sec*1000;;await pause(150)){const v=await fn(); if(v) return v; assert(Date.now()<end,"did not happen: "+what);}};

function wide(){ // runs in the page: what stands out on the right, unless something around it scrolls or cuts it off
  const w=document.documentElement.clientWidth, held=e=>e&&e!==document.body&&(getComputedStyle(e).overflowX!=="visible"&&e.getBoundingClientRect().right<=w+2||held(e.parentElement));
  if(document.querySelector("#tools")?.checkVisibility()&&document.querySelector("#tools").scrollWidth>document.querySelector("#tools").clientWidth+2) return ["the timeline's tools, under the panel beside them"];
  return [...document.querySelectorAll("main *,header *,nav *")].filter(e=>e.checkVisibility()&&!e.closest("svg")&&e.getBoundingClientRect().right>w+2&&!held(e.parentElement)).slice(0,3).map(e=>`<${e.tagName.toLowerCase()} class="${e.className}">`);
}
async function walk(name){
  const [engine,look]=KINDS[name], browser=await engine.launch(), page=await (await browser.newContext(look)).newPage(); let at="";
  const found=text=>{FOUND.push(`${name}, #/${at}: ${text}`); console.log("  "+FOUND.at(-1));};
  page.setDefaultTimeout(15000); page.on("pageerror",e=>found(e.message)); page.on("dialog",d=>d.accept());
  await page.addInitScript(()=>{try{localStorage.setItem("slate.guide.off","1");}catch{}});  // about:blank has none
  const press=s=>{const b=page.locator(s).filter({visible:true}).first(); return look.hasTouch?b.tap():b.click();};
  const open=async to=>{at=to; await page.goto("about:blank"); await page.goto(U+"#/"+to); await page.locator("h1:visible,h2:visible,#title:visible").first().waitFor();};
  const does=async(what,fn)=>{try{await fn(); console.log(" ",name,what);}catch(e){found(`${what}: ${e.message.split("\n")[0]}`);}};

  let fid="";
  await does("writes a storyboard",async()=>{
    await open("make/film"); await page.locator("textarea:visible").first().fill("A robot finds a flower."); await page.getByText("Write storyboard").first().click();
    await page.waitForURL(/film\/\w{12}/); fid=page.url().split("/").pop(); await until("three scenes",async()=>await page.locator(".card").count()===3);
  });
  await does("says how long a new film gets, and keeps the rarer shapes under More",async()=>{
    await open("make/film"); const n=page.locator("[data-d=scenes]"), says=()=>page.locator("#roughly").innerText(), more=page.locator("[data-k='Feed 4:5 (560×704)']"), was=await n.inputValue();
    assert.equal(await says(),"about 20 s"); await n.fill("18"); assert.equal(await says(),"about 1:30 min"); await n.fill(was);
    assert(!await more.isVisible()); await press("[data-act=briefmore]"); await more.click(); assert.equal(await page.locator(".setup .shapes [aria-pressed=true]").innerText(),"4:5"); await press(".setup [data-v^='YouTube 16:9']"); await press("[data-act=briefmore]");
    const b=await page.locator("#brief .go .primary").boundingBox(); assert(b.y+b.height<=page.viewportSize().height,"the button is below the first screen");
  });
  await does("says why a film that is being made cannot be changed",async()=>{
    await open("film/"+fid); const why=await page.evaluate(()=>{const was=[F.status,F.job]; F.status="running"; F.job={what:"film",step:"Waiting for the current job to finish"}; paint(); paintFields(); const e=document.querySelector("#whylocked"), t=[e.innerText,document.querySelector("#fields").disabled,!!e.querySelector("[data-act=stop]")]; [F.status,F.job]=was; paint(); paintFields(); return [...t,e.innerText];});
    assert(/queue/.test(why[0])&&why[1]&&why[2]&&!why[3],"the reason: "+why);
  });
  await does("changes a scene, and takes it back",async()=>{
    await press(".card"); const words=page.locator("#side textarea:visible").first(), was=await words.inputValue(), kept=async v=>JSON.stringify((await get("film/"+fid)).scenes[0]).includes(v);
    await words.fill("Çağrı ışığı görür"); await until("saved",()=>kept("Çağrı ışığı görür")); await press("[data-k=bundo]"); await until("taken back",()=>kept(was)); assert.equal(await words.inputValue(),was);
  });
  await does("keeps the title typed here when another device changed the film first",async()=>{
    await open("film/"+fid); const was=await page.locator("#title").inputValue(), title=async v=>(await get("film/"+fid)).title===v;
    await page.evaluate(async id=>{await api("/film/"+id,{rev:F.rev,style:"chalk"}); const t=$("#title"); t.value="Mine"; t.dispatchEvent(new Event("input",{bubbles:true}));},fid);  // at once: a page that gets the focus looks for the newest film first
    const mine=page.locator("#toast [data-act=undo]"); await mine.waitFor(); assert(await title(was),"written over what the other one did");
    await (look.hasTouch?mine.tap():mine.click()); await until("mine instead",()=>title("Mine")); assert.equal(await page.locator("#title").inputValue(),"Mine"); await page.locator("#title").fill(was); await until("the title is back",()=>title(was));
  });
  await does("moves scenes on the storyboard, which stays open",async()=>{
    await open("film/"+fid); if(!await page.locator(".board").isVisible()) await press("#vtabs [data-k=board]"); const order=()=>page.evaluate(()=>F.scenes.map(s=>s.id)), [a,b,c]=await order(), card=id=>page.locator(`.card[data-id="${id}"]`);
    await card(a).click(); await page.locator("#info .shead h2").filter({hasText:"Scene 1"}).waitFor(); assert(await page.locator(".board").isVisible(),"the board closed");
    if(look.hasTouch) await press("[data-k=sheetshut]"); else{
      const to=await card(c).boundingBox(), at=await card(a).boundingBox(); await page.mouse.move(at.x+40,at.y+40); await page.mouse.down(); await page.mouse.move(to.x+to.width-9,to.y+40); await page.mouse.up(); assert.deepEqual(await order(),[b,c,a],"dragged in one quick move");
      await press("#vtabs [data-act=undo]"); assert.deepEqual(await order(),[a,b,c]);
    }
    await card(b).focus(); await page.keyboard.press("Alt+ArrowLeft"); assert.deepEqual(await order(),[b,a,c]); assert.equal(await page.evaluate(()=>document.activeElement.dataset.id),b,"the card lost the keyboard"); if(look.hasTouch) await press("[data-k=sheetshut]"); await press("#vtabs [data-act=undo]");  // the sheet lies over the cards
    await page.locator("#vtabs [data-act=printboard]").focus(); for(const k of ["End","Home","ArrowRight"]) await page.keyboard.press(k); assert(await page.locator(".board").isVisible(),"a key on a button closed the board");
    await card(c).click(); if(look.hasTouch) await press("[data-act=scenemore]"); await press("#side [data-act=moveto]"); await page.selectOption("#moveto",a); await press("dialog .primary"); await until("moved to the front",async()=>(await order())[0]===c);
    if(look.hasTouch) await press("[data-k=sheetshut]"); await press("#vtabs [data-k=film]"); await page.locator("#strip").waitFor(); assert.equal(await page.evaluate(()=>sel),look.hasTouch?null:c,"what is chosen"); await press("#vtabs [data-k=board]"); await press("#vtabs [data-act=undo]"); assert.deepEqual(await order(),[a,b,c]); await until("saved",async()=>(await get("film/"+fid)).scenes.map(s=>s.id).join()===[a,b,c].join());
  });
  await does("makes the film",async()=>{
    await fetch(U+`film/${fid}/render`,{method:"POST",headers:{"Content-Type":"application/json"},body:'{"what":"film"}'}); await until("the film",async()=>(await get("film/"+fid)).file,90);
  });
  await does("plays it before it is put together",async()=>{ // the clips, voices and music one after another
    await open("film/"+fid); for(let i=0;i<4;i++){
      await page.evaluate(()=>{ahead=true; seek(0);}); await press("[data-k=broll]"); await until("playing",()=>page.evaluate(()=>rolling&&T>.4),8); await press("[data-k=broll]"); await until("paused",()=>page.evaluate(()=>!rolling),3);}
  });
  if(look.hasTouch) await does("opens a scene in a sheet, and the tools by name",async()=>{
    await open("film/"+fid); await press(".shot"); const sheet=page.locator("#side.ofscene"), more=sheet.locator("[data-act=rewrite]"); await sheet.locator(".shead img").waitFor();
    const [top,shot]=await page.evaluate(()=>[document.querySelector("#side").getBoundingClientRect().top,document.querySelector(".shot").getBoundingClientRect().bottom]); assert(shot<=top,"the sheet covers the scene on the timeline");
    assert(!await more.isVisible()); await press("[data-act=scenemore]"); await more.waitFor();
    const [last,edge]=await page.evaluate(()=>{const m=document.querySelector("main"); m.scrollTop=m.scrollHeight; return [Math.max(...[...document.querySelectorAll(".film>:not(#side)")].filter(e=>e.checkVisibility()).map(e=>e.getBoundingClientRect().bottom)),document.querySelector("#side").getBoundingClientRect().top];}); assert(last<=edge+1,`the sheet covers the last ${Math.round(last-edge)} pixels of the page`);
    await press("[data-k=sheetshut]"); await sheet.waitFor({state:"detached"});
    for(const t of ["Undo","Split","Delete"]){const b=await page.locator("#tools button").filter({hasText:t}).boundingBox(); assert(b.width>=44&&b.height>=44,t+" is too small for a finger");}
    await press("[data-act=moretools]"); await page.locator("#deeds").getByText("Freeze the picture").waitFor(); await page.keyboard.press("Escape");
  });
  await does("makes one line again and takes the first one back, and hears one channel alone",async()=>{
    await open("film/"+fid); const line=async()=>(await get("film/"+fid)).scenes[0].line, was=(await line()).wav, takes=async()=>JSON.stringify((await get("film/"+fid)).scenes.map(s=>s.takes)), drawn=await takes();
    if(look.hasTouch) await page.locator("#which select").selectOption("narr"); await press("#rows [data-ch=narr]"); await press("[data-act=blockagain]"); await until("another version",async()=>(await line()).wav!==was); await until("it is shown",()=>page.evaluate(()=>!busy()&&document.querySelectorAll("#fields .tries li").length===2));
    await press("[data-act=blockuse]"); await until("the first version",async()=>(await line()).wav===was); assert.equal(await takes(),drawn,"a picture was made again");
    await press("[data-act=chsolo]"); assert(await page.evaluate(()=>rough()&&silent("music")&&!silent("narr")),"the music is still heard"); await press("[data-act=challs]"); assert(!await page.evaluate(()=>quieted()));
  });
  await does("exports it",async()=>{await press("[data-act=exports]"); await page.locator("dialog[open]").waitFor(); const zip=page.locator("dialog [data-v=editor]"); assert(!await zip.isVisible(),"the rest is not folded"); await press("[data-fold=editor] summary"); await zip.waitFor(); await page.keyboard.press("Escape"); await page.locator("dialog[open]").waitFor({state:"hidden"});});
  await does("edits files of its own",async()=>{
    await open("make/edit"); const [choose]=await Promise.all([page.waitForEvent("filechooser"),press("main [data-act=startedit]")]), clips=path.join(__dirname,"../frontend/examples/cameras/");
    await choose.setFiles([clips+"aerial.mp4",clips+"crane-up.mp4"]); await page.waitForURL(/film\/\w{12}/); await until("two clips",async()=>await page.locator(".shot").count()===2);
  });
  await does("adds a scene and a black moment between two clips",async()=>{
    await press("[data-act=plus][data-v='1']"); await page.locator("#pluswish").fill("A small boat on a lake"); await press("[data-act=plusscene]"); await until("the scene between them",()=>page.evaluate(()=>F.scenes.length===3&&F.scenes[1].visual==="A small boat on a lake"));
    if(look.hasTouch) await page.evaluate(()=>pick(null));
    await press("[data-act=plus][data-v='0']"); await press("[data-act=plusblack]"); await until("the black moment at the beginning",()=>page.evaluate(()=>F.scenes.length===4&&F.scenes[0].photo&&!pending&&!saving));
  });
  await does("makes a sound longer than its file",async()=>{
    const rate=8000, wav=Buffer.alloc(44+rate*4); wav.write("RIFF",0); wav.writeUInt32LE(36+rate*4,4); wav.write("WAVEfmt ",8); wav.writeUInt32LE(16,16); wav.writeUInt16LE(1,20); wav.writeUInt16LE(1,22); wav.writeUInt32LE(rate,24); wav.writeUInt32LE(rate*2,28); wav.writeUInt16LE(2,32); wav.writeUInt16LE(16,34); wav.write("data",36); wav.writeUInt32LE(rate*4,40);
    for(let n=0;n<rate*2;n++) wav.writeInt16LE(Math.round(8000*Math.sin(n*.2)*(n%2000<900?1:.2)),44+n*2);
    await page.evaluate(b=>layTones([new File([Uint8Array.from(atob(b),c=>c.charCodeAt(0))],"rain.wav",{type:"audio/wav"})],0),wav.toString("base64")); await until("the sound",()=>page.evaluate(()=>F.sounds.length===1));
    await press("[data-act=tofilmend]"); await press("dialog[open] .way[value='go on']"); await until("it lasts as long as the film",()=>page.evaluate(()=>F.sounds[0].base&&Math.abs(F.sounds[0].at+F.sounds[0].len-planned())<.1));
    await until("undo",async()=>{await press("#tools [data-act=undo]"); return page.evaluate(()=>!F.sounds[0]?.base);});
  });
  for(const [room,made] of [["picture","img"],["video","video"],["music","audio"],["voice","audio"]]) await does(`makes one: ${room}`,async()=>{
    const words=`Something for ${name}`; await open("make/"+room); await page.locator("#quick textarea:visible").first().fill(words); await page.evaluate(()=>document.querySelector("#quick").requestSubmit());
    await until("the result",()=>page.evaluate(([w,t])=>{const m=document.querySelector(".made"); return m?.innerText.includes(w)&&!!(m.querySelector(t)||document.querySelector(t));},[words,made]),40);
  });
  await does("paints over a part of a picture and has only that drawn anew",async()=>{
    await open("make/picture"); await press("[data-act=paintmade]"); await page.locator("#painting canvas[data-ready]").waitFor(); const box=await page.locator("#painting canvas").boundingBox(), x=box.x+box.width*.4, y=box.y+box.height*.5, was=page.url();
    if(look.hasTouch) await page.touchscreen.tap(x,y); else{await page.mouse.move(x,y); await page.mouse.down(); await page.mouse.move(x+40,y+10,{steps:4}); await page.mouse.up();}
    await page.locator("#painting [name=words]").fill("a red ball"); await press("#painting .primary:not([data-p])"); await press("[data-p=use]"); await until("a new picture",()=>page.url()!==was); await page.locator("#result img").waitFor();
  });
  await does("searches",async()=>{await open(""); if(look.hasTouch) await press("[aria-label^=Search],.lookup"); else await page.keyboard.press("Control+k"); await page.locator("dialog[open] input").waitFor(); await page.keyboard.type("robot"); await page.locator("dialog[open]").getByText("Robot").first().waitFor();});
  await does("finds the latest work first",async()=>{
    await open(""); await page.locator("#latest .tile").first().waitFor(); const [last,doors]=await page.evaluate(()=>["#latest .tile","#doors"].map(s=>document.querySelector(s).getBoundingClientRect()));
    assert(last.top<doors.top&&last.bottom<page.viewportSize().height,"the latest work is not on the first screen");
  });
  await does("reads the name of what is being made",async()=>{
    const name="Lighthouse night, open on Saturday"; await open("make/poster"); await page.evaluate(t=>{going=[{id:"x",kind:"poster",title:t,step:"Waiting for the current job to finish"}]; paintOrders();},name);
    const cut=await page.locator("#orders .what").evaluate(e=>e.scrollWidth-e.clientWidth); await page.evaluate(()=>{going=[]; paintOrders();}); assert(cut<=0,`the name is cut by ${cut} pixels`);
  });
  for(const to of ["",...ROOMS,"work","library","brands","models","setup","film/"+fid]) await does("opens "+(to||"home"),async()=>{
    await open(to); await pause(700); const out=await page.evaluate(wide); assert(!out.length,"wider than the screen: "+out);
  });
  if(!look.hasTouch) for(const [width,height] of [[960,480],[1024,768]]) await does(`shows the film in a window of ${width}×${height}`,async()=>{
    await page.setViewportSize({width,height}); await page.locator("#view").waitFor(); await pause(300); const out=await page.evaluate(wide); assert(!out.length,"wider than the screen: "+out);
    assert(await page.evaluate(()=>document.querySelector("#view").offsetHeight>=240),"nothing is left of the picture");
  });
  await browser.close();
}
(async()=>{
  const names=process.argv.slice(2), studio=spawn(process.env.PYTHON||"python",["-X","utf8",path.join(__dirname,"pretend.py"),PORT],{stdio:["ignore","inherit","inherit"]});
  try{
    let ended=false; studio.on("error",e=>{console.log(e.message); ended=true;}); studio.on("exit",()=>{ended=true;});
    await until("the pretend studio starts",async()=>{assert(!ended,"the pretend studio ended"); try{return (await fetch(U+"health")).ok;}catch{return false;}},60);
    for(const n of names.length?names:Object.keys(KINDS)){console.log(n); await walk(n);}
  }finally{await fetch(U+"quit",{method:"POST"}).catch(()=>{}); setTimeout(()=>studio.kill(),8000).unref();}
  console.log(FOUND.length?`${FOUND.length} found:\n${FOUND.join("\n")}`:"ok"); process.exitCode=FOUND.length?1:0;
})().catch(e=>{console.log(e); process.exitCode=1;});
