"use strict";
// The settings beside the viewer: the panels of the whole film, and the three sides of a scene. Every field says where its value
// goes: data-g film, data-s settings, data-f the selected scene, data-c the open cast member (see the input listener in app.js).
const PANELS=[["look","look","Look"],["cast","person","Cast"],["voice","voice","Voice"],["music","music","Music"],["text","text","Text"],["finish","mix","Finish"],["story","story","Story"],["notes","notes","Notes"]];
const SIDES=[["picture","Picture"],["move","Movement"],["sound","Sound"],["text","Text"]];
// a clip of the user's own on the timeline of the Edit room has no words for a model
const joint=s=>F.mode==="edit"&&!s.continues&&(s.photo||s.state!=="new"&&!!current(s)?.source);
const sidesOf=s=>joint(s)?[["move",s.photo?"Photo":"Clip"],["sound","Sound"],["text","Text"]]:SIDES;
const sideOf=s=>sidesOf(s).some(([v])=>v===side)?side:"move";
const REMIX=[[0,"Not at all"],[.3,"A little"],[.5,"Clearly"],[.7,"A lot"]];
const STRENGTH=[[.4,"Light"],[.6,"Soft"],[.8,"Normal"],[1,"Strong"],[1.2,"Very strong"]];
const BEATS=[["4","4/4, most songs"],["3","3/4, a waltz"],["2","2/4, a march"],["6","6/8, rocking"]];
const GENRES=["orchestral film score","solo piano","ambient pads","acoustic guitar folk","lo-fi hip hop","synthwave","jazz trio","epic trailer drums","electronic house","indie rock","string quartet","oud and ney"];
const can=k=>M.can[k]!==false;       // until the engines answer, nothing is ruled out
// one of the user's sounds: its name and Remove, or the button that adds it
const mine=(use,name,label,more="")=>name?`<div class="mine">${icon({music:"music",logo:"picture"}[use]||"voice")}<span title="${esc(name)}">${esc(name)}</span>${more}<button type="button" class="quiet" data-act="unuse" data-use="${use}">Remove</button></div>`:`<button type="button" class="mine" data-act="upload" data-use="${use}">${icon("upload")}${label}</button>`;
const slide=(attrs,label,v,min,max,step,unit)=>{const id="f"+(++uid);return `<div class="slide"><label for="${id}">${label}</label><output for="${id}">${v}${unit}</output><input type="range" id="${id}" ${attrs} min="${min}" max="${max}" step="${step}" value="${v}" data-unit="${unit}"></div>`;};
const needs=(what,model)=>`<p class="note small">${what} needs ${model}. <a href="#/models">Get it on the Models page</a></p>`;
const beats=cur=>BEATS.map(([v,n])=>opt(v,n,cur)).join("");
const keys=cur=>opt("","Automatic",cur)+O.keys.map(k=>opt(k,k,cur)).join("");
const genres=cur=>`<div class="chips" role="group" aria-label="Styles of music">${GENRES.map(g=>`<button type="button" class="chip" data-act="genre" data-v="${g}" aria-pressed="${cur.includes(g)}">${cap(g)}</button>`).join("")}</div>`;
const withGenre=(text,g)=>text.includes(g)?text.split(", ").filter(x=>x!==g).join(", "):[text.trim(),g].filter(Boolean).join(", ");
const nameless=c=>c.name||{person:"Someone",place:"A place",object:"A thing"}[c.kind];
const voiceName=c=>c.voice?M.voices.find(v=>v.id===c.voice)?.name||"Saved voice":c.sample?c.sample.name:"";
const airOf=c=>c?.kind==="place"&&!!c.sample?.air;
const face=c=>c.image?`<img src="${url(c.image)}" alt="">`:icon({person:"person",place:"place",object:"object"}[c.kind]);

let member=null;                     // the open cast member
let side="picture";                  // the open side of a scene

// "scene 2", "scenes 2 and 4", "scenes 2, 4 and 5"
const inScenes=n=>`scene${n.length>1?"s":""} ${n.length>1?n.slice(0,-1).join(", ")+" and "+n.at(-1):n[0]}`;
// The scenes side by side, one row for each one that is seen in several of them. The server compares after a render, or when asked.
function looksPart(){
  const got=F.same, many=F.scenes.filter(s=>s.take!==null).length>1, off=busy()||!many?" disabled":"";
  const row=x=>{const odd=x.scenes.filter(q=>q.state==="other"), like=x.scenes.find(q=>q.state==="same"), no=q=>F.scenes.findIndex(s=>s.id===q.id)+1, c=F.cast.find(c=>c.id===x.id), saved=!!(c?.saved&&c.image)&&can("references"), shows=saved&&c.base===c.image;  // shows: the film has the picture of the library
    return `<article class="alike"><h4>${esc(cap(x.name))}</h4><p class="dust small">${esc(x.look)}</p><div class="peeks">${x.scenes.filter(q=>no(q)).map(q=>{const s=F.scenes[no(q)-1], say={other:"looks different",same:"looks the same",unclear:"too small or dark to tell",fine:"different, and fine"}[q.state];
      return `<button type="button" class="${q.state}" data-act="pick" data-id="${s.id}" data-k="w${esc(x.name)}${s.id}" title="${cap(say)}" aria-label="Scene ${no(q)}: ${say}"><img src="${url(current(s)?.thumb)}" alt=""><span>${no(q)}${{other:" ≠",same:icon("check"),fine:icon("check"),unclear:" ?"}[q.state]}</span></button>`;}).join("")}</div>`
      +(odd.length?`<ul class="small">${odd.map(q=>`<li><b>Scene ${no(q)}:</b> ${esc(q.clash)}</li>`).join("")}</ul>`+(saved?`<button type="button" data-act="alike" data-v="${esc(x.name)}" data-id="" data-k="l${esc(x.name)}"${off} title="${shows?"They are made again from its picture there":"This film has another picture now. It takes the one from the library, and every scene that shows it is made again"}">${icon("redo")}Make ${inScenes(odd.map(no))} match the library</button>`:"")
      +(like&&!shows&&can("references")?`<button type="button" data-act="alike" data-v="${esc(x.name)}" data-id="${like.id}" data-k="a${esc(x.name)}"${off} title="${x.id?"They are made again from the picture in the cast":`Takes the look from scene ${no(like)} into the cast`}">${icon("redo")}Make ${inScenes(odd.map(no))} match</button>`:""):"")+`</article>`;};
  return `<section id="looks"><h3>Do they look the same?</h3>`
    +(!got?`<p class="dust small">Slate Studio looks at the finished scenes and shows who or what looks different in one of them.${many?"":" For this, render at least two scenes."}</p>`
      :(got.fresh?"":`<p class="note small">Scenes have changed since this check.</p>`)+(got.things.map(row).join("")||`<p class="dust small">Nobody and nothing is seen clearly in two scenes.</p>`))
    +`<button type="button" class="full" data-act="compare" data-k="compare"${off}>${icon("look")}${got?"Check again":"Check now"}</button></section>`;
}
function castPanel(){
  const st=F.settings, any=F.cast.length;
  const card=c=>{const n=F.scenes.filter(s=>s.cast.includes(c.id)).length, open=c.id===member, id=`data-id="${c.id}"`;
    return `<article class="member${open?" open":""}"><button type="button" class="row" data-act="member" ${id} data-k="m${c.id}" aria-expanded="${open}"><span class="face">${face(c)}</span><span class="txt"><b>${esc(nameless(c))}</b><small>${cap(c.kind)}, ${n?`in ${n} scene${n===1?"":"s"}`:"in no scene yet"}</small></span></button>`
      +(open?`<div class="body"><div class="tools">${can("references")?`<button type="button" data-act="portrait" data-with="look" ${id}${c.look?"":" disabled"} title="Draw them from the description">${icon(c.image?"redo":"picture")}${c.image?"Draw again":"Draw"}</button>`:""}<button type="button" data-act="upload" data-use="cast" ${id}>${icon("upload")}Use a photo</button>${c.image&&can("references")?`<button type="button" data-act="retouch" ${id}>${icon("pen")}Change it</button>${paintButton("paintscene",id)}`:""}${c.own?`<button type="button" data-act="unown" ${id}>${icon("x")}Remove photo</button>`:""}<button type="button" data-act="bring" ${id}>${icon("person")}Take from the library</button></div>`
        +`<div class="seg" role="group" aria-label="Kind">${O.kinds.map(k=>`<button type="button" data-act="kindof" data-v="${k}" aria-pressed="${c.kind===k}">${k==="object"?"Thing":cap(k)}</button>`).join("")}</div>`
        +field("Name",`<input type="text" data-c="name" maxlength="60" value="${esc(c.name)}" placeholder="${{person:"Ada",place:"The lighthouse",object:"The brass key"}[c.kind]}">`)
        +field(c.kind==="person"?"How they look, in every scene":"What it looks like, in every scene",`<textarea data-c="look" placeholder="${{person:"Age, hair, face, clothes. For example: woman in her 30s, short dark hair, mustard yellow coat",place:"Building, colours, time, weather",object:"Material, colour, shape, size"}[c.kind]}">${esc(c.look)}</textarea>`)+(c.image&&c.own?`<div class="tools"><button type="button" data-act="fromphoto" ${id}>${icon("spark")}Describe it from the photo</button></div>`:"")
        +(c.kind==="person"?`<span class="lab">Voice</span><div class="mine">${c.sample&&!c.voice?listen(c.sample.wav):icon("voice")}<span>${esc(voiceName(c))||"Slate Studio picks one that fits"}</span>${voiceName(c)?`<button type="button" class="quiet" data-act="unvoice" ${id}>Remove</button>`:""}</div><div class="tools"><button type="button" data-act="voice" ${id}>${icon("mix")}Choose a voice</button><button type="button" data-act="upload" data-use="voice" ${id}>${icon("upload")}Use a recording</button></div>${voiceName(c)?"":field("How their voice sounds",`<input type="text" data-c="manner" maxlength="120" value="${esc(c.manner||"")}" placeholder="${esc(cap(c.fits||"male, elderly, deep and hoarse"))}">`)+`<p class="note small">Sex and age first, then what fits them. Other words give another voice, and their lines are recorded again.</p>`}${slide(`data-c="speed"`,"How fast they speak",c.speed,.5,1.5,.05,"×")}`:"")
        +(airOf(c)?`<span class="lab">Sound of this place</span><div class="mine">${listen(c.sample.wav)}<span>${esc(c.sample.name)}</span><button type="button" class="quiet" data-act="unvoice" ${id}>Remove</button></div>`:"")
        +(c.saved?`<span class="lab">${ASPECTS[c.kind].title}</span><p class="dust small">${c.looks?.length?`${c.looks.map(l=>esc(l.name)).join(", ")}. Each scene says under Picture which one it shows.`:{person:"Short hair, a coat, ill, older: draw them in the library, then bring them here.",place:"Night, rain, the other side, and a sound that runs on under all scenes there: make them in the library, then bring them here.",object:"The back, the side, opened: draw them in the library, then bring them here."}[c.kind]}</p><div class="tools"><button type="button" data-act="filmlooks" ${id}>${icon("person")}${{person:"Get the looks from the library",place:"Get views and sound from the library",object:"Get the views from the library"}[c.kind]}</button></div>`:"")
        +`<div class="tools"><button type="button" data-act="tolibrary" ${id} title="To use them in other films">${icon("look")}${c.saved?"Update in the library":"Save to the library"}</button></div><button type="button" class="quiet" data-act="dismiss" ${id}>${icon("trash")}Remove from the film</button></div>`:"")+`</article>`;};
  return `<p class="dust small lead">People, places and things that come back. Slate Studio draws each one once and builds every scene from that picture, so they stay the same.</p>`+newerNotes()
    +(any?check(`data-s="consistent"`,st.consistent,"Keep them the same in every scene"):"")
    +(!can("references")?needs("Keeping people the same","FLUX.2 klein"):any&&st.consistent&&(st.imgmodel!=="auto"||st.lora)?`<p class="note small">Not used now: it only works with the picture model on Auto and without a style add-on.</p>`:!can("faces")&&F.cast.some(c=>c.kind==="person")?needs("Checking that faces match","the small Face check model"):"")
    +`<div class="cast">${F.cast.map(card).join("")}</div>`
    +`<div class="tools">${O.kinds.map(k=>`<button type="button" data-act="cast" data-v="${k}" data-k="add${k}">${icon({person:"person",place:"place",object:"object"}[k])}Add ${k==="object"?"thing":k}</button>`).join("")}<button type="button" data-act="bring" data-k="bring">${icon("story")}Add from the library</button></div>`
    +(can("references")&&F.cast.some(c=>!c.image&&c.look)?`<button type="button" class="full" data-act="portrait" data-id="">${icon("spark")}Draw everyone without a picture</button>`:"")
    +(F.mode==="edit"?"":looksPart());
}
function musicPanel(){
  const st=F.settings, song=F.song, ai=!song||st.remix;
  if(!st.music) return check(`data-s="music"`,false,"Music");
  return check(`data-s="music"`,true,"Music")+mine("music",song,"Use my own music")
    +(song?field("AI may change it",`<select data-s="remix">${REMIX.map(([v,n])=>`<option value="${v}"${v===(st.remix||0)?" selected":""}>${n}</option>`).join("")}</select>`):"")
    +(!ai?"":field("What it should sound like",`<textarea data-s="musicstyle" placeholder="From the moods of the scenes">${esc(st.musicstyle)}</textarea>`)+genres(st.musicstyle)
      +`<div class="pair">${field("Tempo (BPM)",`<input type="number" data-s="tempo" data-auto="1" min="40" max="220" value="${st.tempo||""}" placeholder="Automatic">`)}${field("Time",`<select data-s="beat">${beats(st.beat)}</select>`)}</div>`
      +field("Key: major sounds bright, minor sad",`<select data-s="key">${keys(st.key)}</select>`)
      +field("Lyrics",`<textarea data-s="lyrics" placeholder="Leave empty for music without singing.&#10;[verse]&#10;…&#10;[chorus]&#10;…">${esc(st.lyrics)}</textarea>`)+field("They sing in",`<select data-s="lyrics_lang">${langs(st.lyrics_lang)}</select>`)
      +`<button type="button" class="full" data-act="score">${icon("spark")}${F.tunes.length?"Compose another version":"Compose it now"}</button>`)
    +(F.tunes.length?`<h3>Versions</h3>${ai?"":`<p class="dust small" style="margin-bottom:10px">Your own music plays in the film. Take it out to use one of these.</p>`}<ul class="tries">${F.tunes.map((t,n)=>`<li>${listen(t.wav)}<span>Version ${n+1}, ${clock(t.sec)}</span>${!ai?"":t.used?`<span class="good small">In the film</span>`:`<button type="button" data-act="tune" data-v="${esc(t.wav)}">Use</button>`}</li>`).join("")}</ul>`:"");
}
// a picture of the film with the text on it, drawn by the server from what it has saved; samples() loads it
const shown=part=>`<img class="sample" data-sample="${part}" alt="How it looks on your film" style="aspect-ratio:${F.size.join("/")}" hidden>`;
let drawn=Date.now();                // goes up when a change is saved: then the pictures are drawn again
function samples(){
  const st=F.settings, on={caption:st.captions,title:st.title_text.trim(),card:st.card};
  document.querySelectorAll("[data-sample]").forEach(i=>{const part=i.dataset.sample; i.hidden=!on[part]; if(on[part]) i.src=`/film/${F.fid}/text/${part}.jpg?v=${drawn}`;}); seeZone();
}
const chips=(act,label,list,cur)=>`<div class="chips" role="group" aria-label="${label}">${list.map(([v,n,about=""])=>`<button type="button" class="chip" data-act="${act}" data-v="${v}" data-k="${act}${v}" title="${about}" aria-pressed="${[cur].flat().includes(v)}">${n}</button>`).join("")}</div>`;
const tint=(label,k)=>field(label,`<input type="color" data-s="${k}" value="${esc(F.settings[k])}">`);
function textPanel(){
  const st=F.settings, c=st.captions;
  return `<h3>Brand</h3>${brandChips("filmbrand",F.brand?.id)}<h3>Captions</h3>`+(!st.narrate&&!c&&!anyHeard()?`<p class="note small">Captions show the spoken words, and those are off for this film.<br><button type="button" data-act="speak">Turn them on</button></p>`:
    chips("caption","Style of the captions",[["","None"],...Object.entries(O.captions).map(([k,about])=>[k,k,about])],c)
    +(c?`<p class="dust small">${O.captions[c]}</p><div class="zoned">${shown("caption")}</div><div class="pair">${field("Where",`<select data-s="captions_at">${O.places.map(p=>opt(p,cap(p),st.captions_at)).join("")}</select>`)}${field("Language",`<select data-s="captions_lang">${opt("","As spoken",st.captions_lang)}${langs(st.captions_lang)}</select>`)}</div>`
      +slide(`data-s="captions_size"`,"Size",st.captions_size,60,160,5,"%")+(c==="Pop"||c==="Sing-along"?tint("Colour of the spoken word","accent"):"")+zoneChips():""))+captionAll()
    +(F.subtitles.length?`<button type="button" class="full" data-act="exports" data-v="subs">${icon("download")}Subtitles as files</button>`:"")
    +`<h3>Opening title</h3>`+field("First line large, the others small",`<textarea data-s="title_text" placeholder="${esc(F.title)||"The name of the film"}&#10;A film by …">${esc(st.title_text)}</textarea>`)+shown("title")
    +`<span class="lab">Lettering of title and end card</span>`+chips("lettering","Lettering",O.lettering.map(l=>[l,l]),st.lettering)
    +`<h3>Logo</h3>`+(F.logo?`<div class="mine"><img src="${url(F.logo.image)}" alt=""><span title="${esc(F.logo.name)}">${esc(F.logo.name)}</span><button type="button" class="quiet" data-act="unuse" data-use="logo">Remove</button></div>`
      +field("In the picture",`<select data-s="logo_at">${opt("","Only on the end card",st.logo_at)}${O.corners.map(p=>opt(p,cap(p),st.logo_at)).join("")}</select>`)+slide(`data-s="logo_size"`,"Size",st.logo_size,5,50,1,"%")
      :mine("logo","","Add a logo")+`<button type="button" class="mine" data-act="ourlogo">${icon("logo")}Take one you made here</button><p class="dust small">A PNG with a transparent background looks best.</p>`)
    +`<h3>End card</h3>`+check(`data-s="card"`,st.card,"End with a card",F.mode==="ad"?"What people should do now, with your logo.":"Closing words, with your logo.")
    +(st.card?field("First line large, the others small",`<textarea data-s="card_text" placeholder="${F.mode==="ad"?"Try it today&#10;yourshop.com":"The end"}">${esc(st.card_text)}</textarea>`)+shown("card")
      +slide(`data-s="card_sec"`,"Seconds",st.card_sec,1,10,1," s")+tint("Background","card_color"):"");
}
const filmPanels={
  look:()=>{const st=F.settings, format=`<span class="lab">Format</span>${shapes(st.fmt,true)}<div class="field"></div>`
    +(st.fmt==="Custom"?`<div class="pair">${field("Width",`<input type="number" data-s="cw" min="256" max="1920" step="16" value="${st.cw}">`)}${field("Height",`<input type="number" data-s="ch" min="256" max="1920" step="16" value="${st.ch}">`)}</div>`:"");
    return (F.mode==="edit"?format+`<h3>For scenes made with AI</h3>`:"")+choice("look",lookOf(F.style)).replace("Automatic",F.style?"Your own words":"Choose a look")
    +field("The look in words, used in every scene",`<textarea data-g="style" placeholder="Medium, light, colours. English works best.">${esc(F.style)}</textarea>`)
    +(F.mode==="edit"?"":format)
    +(F.scenes.some(s=>s.takes.length)?`<p class="note small">Another format or look means rendering the scenes again. Your takes are kept if you switch back.</p>`:"")
    +`<h3>What draws the pictures</h3>`+brush("imgmodel",`data-s="imgmodel"`,st.imgmodel)
    +brush("lora",`data-s="lora"`,st.lora||"",st.imgmodel)+`${st.lora?field("Its strength",`<select data-s="lora_weight">${STRENGTH.map(([v,n])=>opt(v,n,st.lora_weight??.8)).join("")}</select>`):`<p class="dust small">An add-on gives every picture one style.</p>`}`
    +(st.lora&&F.scenes.some(s=>s.image)?`<p class="note small">Used for pictures drawn from now on.</p>`:"")
    +animator(`data-s="vidmodel"`,st.vidmodel)+(st.vidmodel!=="auto"&&F.scenes.some(s=>s.takes.length)?`<p class="note small">Used for scenes animated from now on. The takes you have stay as they are.</p>`:"")+`<h3>Preset</h3><p class="dust small">Keep these settings under a name for your other films.</p><div class="tools"><button type="button" data-act="savepreset">${icon("plus")}Save as preset</button><button type="button" data-act="presets">${icon("copy")}Use a preset</button></div>`
    +(F.mode==="edit"?"":`<h3>Your own material</h3><button type="button" class="mine" data-act="upload" data-use="picture">${icon("upload")}Add pictures or videos as scenes</button>`);},
  cast:castPanel,
  voice:()=>{const st=F.settings, people=F.cast.filter(c=>c.kind==="person"), told=people.some(c=>c.id===st.told_by)?st.told_by:"", saved=M.voices.find(v=>v.id===st.voice)?.name, name=st.voice?saved||"Saved voice":F.narrator||""; return check(`data-s="narrate"`,st.narrate,"Spoken words","The narrator, and characters who speak. A scene gets longer when its words need it.")
    +(!st.narrate?"":field("Language",`<select data-s="lang">${langs(st.lang)}</select>`)
      +(people.length?field("Who tells the film",`<select data-s="told_by">${opt("","A narrator",told)}${people.map(c=>opt(c.id,nameless(c),told)).join("")}</select>`):"")
      +(told?`<p class="note small">The same voice as in their own lines. You change it under Cast.</p>`:"")
      +(told?"":`<span class="lab">Narrator</span><div class="mine">${!name&&F.teller?listen(F.teller,"Hear the voice"):icon("voice")}<span>${esc(name)||(F.teller?"Made for this film":"Automatic voice")}</span>${name?`<button type="button" class="quiet" data-act="unvoice" data-id="">Remove</button>`:""}</div><div class="tools"><button type="button" data-act="upload" data-use="voice">${icon("upload")}Use my voice</button><button type="button" data-act="voice" data-id="">${icon("mix")}Choose a voice</button>${name||F.scenes.some(s=>s.line&&!s.speaker)?`<button type="button" data-act="tolibrary">${icon("look")}Save to the library</button>`:""}</div>`
      +(name?"":`<p class="note small">A recording of a real person sounds most natural: read a few sentences aloud, the way the film should be told.</p>`+field("How the film is told",`<input type="text" data-s="manner" maxlength="120" value="${esc(st.manner)}" placeholder="Warm storyteller, dry documentary">`)+`<p class="note small">Slate Studio makes a voice that fits these words. Other words give another voice, and the narrator is recorded again.</p>`))
      +(!told&&(can("steady")||st.reader)?field("Who reads the narrator",`<select data-s="reader">${opt("",(can("natural")?"FireRedTTS3":"VoxCPM2")+", more natural",st.reader)}${opt("steady","ZONOS3-Mini, more even",st.reader)}</select>`):"")
      +slide(`data-s="speed"`,"Pace of all voices",st.speed,.5,1.5,.05,"×")
      +field("Sound of the recording",`<select data-s="voice_effect">${opt("","Clean",st.voice_effect)}${O.voice_effects.map(e=>opt(e,cap(e),st.voice_effect)).join("")}</select>`)
      +`<div class="tools">${namesButton()}</div><p class="note small">Characters have their own voices: open them under Cast. To hear a line, open its scene and choose Sound.</p>`);},
  music:musicPanel, text:textPanel, notes:()=>notesPanel(),
  finish:()=>{const st=F.settings; return looksRow()+`<fieldset class="field rates"><legend class="lab">Pictures per second</legend>${[...O.fps,...O.fps.some(f=>f.fps===st.fps)?[]:[{fps:st.fps,about:"How this film was made"}]].map(f=>`<label><input type="radio" name="fps" data-s="fps" value="${f.fps}"${f.fps===st.fps?" checked":""}><b>${f.fps}</b><span>${f.about}</span></label>`).join("")}</fieldset>`
    +(F.scenes.some(s=>s.takes.length)?`<p class="note small">Another number means rendering the movement of every scene again.</p>`:"")
    +field("Enlarge the film to",`<select data-s="upscale">${O.upscales.map(u=>opt(u,u==="None"?"Original size":u,st.upscale)).join("")}</select>`)
    +(st.upscale==="None"?"":fineDetail(`data-s="detail"`,st.detail))
    +check(`data-s="fade"`,st.fade,"Fade in and out","The film opens from black and ends in black.")
    +check(`data-s="match"`,st.match,"Match colours between scenes","Scenes that look nearly the same get the same brightness and colours. A night stays a night.")
    +(st.match?slide(`data-s="match_by"`,"How much",st.match_by,0,100,10,"%")+check(`data-s="match_tone"`,st.match_tone,"Match contrast and black too","A pale, flat scene gets nearer to the others."):"")
    +`<h3>Sound mix</h3>`+effectsOn("From what is heard in each scene. Open a scene and choose Sound to change it or try it.")
    +slide(`data-s="vol_voice"`,"Voices",st.vol_voice,0,200,5,"%")+slide(`data-s="vol_music"`,"Music",st.vol_music,0,200,5,"%")+slide(`data-s="vol_sfx"`,"Effects",st.vol_sfx,0,200,5,"%")
    +`<h3>Quality</h3>`+check(`data-s="qc_check"`,st.qc_check,"Check every scene","Compares the picture with your description and scores it. Then compares the scenes: do people, things and places look the same in all of them?")
    +(st.qc_check?check(`data-s="autofix"`,st.autofix,"Redo weak scenes by itself","A weak picture is redrawn before it is animated, a weak take is rendered again. The best one is kept."):"")
    +(st.qc_check&&st.autofix?`<div class="pair">${field("Redo below (0-100)",`<input type="number" data-s="qc_threshold" min="0" max="100" value="${st.qc_threshold}">`)}${field("Tries per scene",`<input type="number" data-s="qc_retries" min="1" max="3" value="${st.qc_retries}">`)}</div>`:"");},
  story:()=>`<button type="button" class="full" data-act="script">${icon("spark")}Ask the writer to change the script</button>`+(F.scenes.length?`<button type="button" class="full" data-act="openings">${icon("split")}Try other openings</button>`:"")+field(F.mode==="ad"?"Brief":"Synopsis",`<textarea class="tall" data-g="synopsis">${esc(F.synopsis)}</textarea>`)+(F.cta?`<p class="note small">Call to action: ${esc(F.cta)}</p>`:""),
};
// "How it is said" is one text, "ill, whispering": the chips put known states in and take them out again
const mannersIn=how=>how.split(",").map(x=>x.trim()).filter(Boolean);
const manners=how=>[["body","What they are going through"],["mood","How they say it"]].map(([k,name])=>`<span class="lab">${name}</span>`+chips("manner",name,O.voice_how[k].map(x=>[x,cap(x)]),mannersIn(how.toLowerCase()))).join("")
  +mannersIn(how.toLowerCase()).filter(x=>["body","mood"].some(k=>O.voice_how[k].includes(x))).map(x=>`<div class="mine">${listen(`/static/examples/manners/${slug(x)}.mp3`,"Hear an example")}<span>${cap(x)}, as Drama 3 says it</span></div>`).join("")+(can("acting")?"":needs("Real sobs, gasps, shouts and laughs","Drama 3"));
// Who answers in the scene. 7: REPLIES_MAX in planner.py
const answers=(s,people)=>s.replies.map((r,n)=>{const at=`data-n="${n}"`, no=n+2; return `<div class="answer"><div class="row"><select data-a="speaker" ${at} data-k="as${n}" aria-label="Who says line ${no}">${opt("","Narrator",r.speaker)}${people.map(p=>opt(p.id,nameless(p),r.speaker)).join("")}</select><button type="button" class="quiet" data-act="unanswer" ${at} aria-label="Remove line ${no}" title="Remove this line">${icon("trash")}</button></div>
    <textarea data-a="narration" ${at} data-k="an${n}" maxlength="1000" aria-label="Line ${no}" placeholder="The answer">${esc(r.narration)}</textarea>
    <input type="text" data-a="how" ${at} data-k="ah${n}" maxlength="120" list="manners" aria-label="How line ${no} is said" placeholder="Said normally. Or: whispering, afraid" value="${esc(r.how)}"></div>`;}).join("")
  +(s.replies.length?`<datalist id="manners">${Object.values(O.voice_how).flat().map(x=>`<option value="${esc(x)}">`).join("")}</datalist>`:"")
  +(s.replies.length<7?`<div class="tools"><button type="button" data-act="answer" data-k="answer">${icon("plus")}Add an answer</button></div>`:"");
const hearable=s=>{const b=$("#fields [data-act=record]"); if(b) b.disabled=!linesOf(s).length;};
const voiceless=(s,id)=>[s,...s.replies].forEach(x=>{if(x.speaker===id) x.speaker="";});
function withManner(how,v){
  const all=mannersIn(how), rest=all.filter(x=>x.toLowerCase()!==v), now=(rest.length<all.length?rest:O.voice_how.body.includes(v)?[v,...all]:[...all,v]).join(", ");
  return now.length>120?how:now;  // the field holds no more
}
function formManners(form){const el=form.elements.how; if(el) put(form.querySelector(".manners"),manners(el.value));}
const chip=(act,id,on,pic,name)=>`<button type="button" class="chip${pic?" who":""}" data-act="${act}" data-id="${id}" data-k="${act}${id}" aria-pressed="${on}">${pic}${esc(name)}</button>`;
const asPhoto=s=>check(`data-f="photo"`,s.photo,"Keep it a still photo","It stands still, or the camera moves over it slowly. Off: the video model brings it to life.");
const SPEEDS=[.25,.5,.75,1,1.25,1.5,2,4,8];
const inFrame=now=>`<span class="lab">In the frame</span>`+chips("inframe","In the frame",[["fill","Fill it","What stands out is cut away"],["whole","Show all of it","Before a blurred copy of itself"]],now?"whole":"fill");
const paceOf=s=>`<span class="lab">Speed</span>`+chips("speed","Speed",SPEEDS.map(x=>[x,x===1?"Normal":x+"×",x<1?"Slower":x>1?"Faster":""]),current(s).speed||1);
const begins=s=>F.scenes[0]===s?"":choice("enter",s.enter)+(s.enter?slide(`data-f="enter_sec"`,"How long the transition takes",s.enter_sec,...MIX,.1," s"):"");
const ownMove=s=>(s.photo?asPhoto(s)+field("Seconds",`<input type="number" data-f="seconds" min="0.5" max="60" step="any" value="${s.seconds}">`)
    +`<span class="lab">Camera over the photo</span><div class="chips" role="group" aria-label="Camera over the photo">${["static",...Object.keys(O.glides)].map(m=>`<button type="button" class="chip" data-act="glide" data-v="${m}" data-k="g${m}" aria-pressed="${s.motion===m}">${m==="static"?"Still":nameOf("motion",m)}</button>`).join("")}</div>`
    :paceOf(s)+slide(`data-f="closer"`,"Closer",s.closer||0,0,50,1,"%")+`<p class="note small">Pull the edges of the clip on the timeline to trim it, or press S to split it at the play head.</p>`)
  +inFrame(s.fit?s.fit==="whole":s.whole)+begins(s);
// which model films the scene and why; paint() keeps it too
const filmedBy=s=>s?.films?`<p class="note small">Filmed with ${esc(s.films[0])}: ${esc(s.films[1])}.</p>`:"";
// what the video model is told. paint() keeps the note under it: only the server knows that the words are older than the description
const agedWords=s=>s?.action&&(s.acted??s.visual)!==s.visual?`<p class="note small">Not used now: the description has changed since this was written. Change it too, or keep it.<br><button type="button" data-act="fits" data-k="fits">It still fits</button></p>`:"";
const moving=s=>field("What moves",`<textarea data-f="action" placeholder="Optional. For example: the old man turns his head slowly, his coat moves in the wind">${esc(s.action)}</textarea>`)+`<div id="aged" role="status">${agedWords(s)}</div>`;
// a video of somebody who shows how to move
const leadCard=s=>!s.follow&&!can("follow")?needs("Taking the movement from a video","SCAIL-2"):`<span class="lab">Movement from a video</span><div class="ending">${s.follow?`<video src="${url(s.follow.clip)}" poster="${url(s.follow.thumb)}" muted loop playsinline controls preload="none" aria-label="The video that shows the movement"></video>`:`<span class="ex">${icon("motion")}</span>`}<div class="tools"><button type="button" data-act="upload" data-use="follow">${icon("upload")}${s.follow?"Another video":"Choose a video"}</button>${s.follow?`<button type="button" data-act="unlead">${icon("x")}Remove</button>`:""}</div></div>
  <p class="note small">${s.follow?"Slate Studio takes only the movement. Who we see, and where, stays as in the first picture."+(s.speaker&&s.narration?" The lips do not follow the voice in this scene.":"")+(s.continues?" At the start of this scene the people jump into the first pose of the video.":"")+(s.still?" The camera cannot make this move here. It can move closer, back, sideways, up or down.":""):"Film yourself, or anybody, doing it. The people in this scene move the same way, up to 30 seconds."}</p>`;
const mini=c=>`<span class="face">${face(c)}</span>`;
// a scene can have a picture or video model of its own; asked only where there is something to choose
const ownModel=(k,s)=>s[k]||(k==="imgmodel"?M.image_models.length>1||flowsAs("picture").length:M.video_models?.length||flowsAs("video").length)||F.settings[k]!=="auto"?brush(k,`data-f="${k}"`,s[k]||""):"";
const weSee=s=>field("What we see",`<textarea data-f="visual" placeholder="Who does what, and where. English works best.">${esc(s.visual)}</textarea>`);
// which look the people of this scene have in it; nothing chosen is how they usually look
const looksHere=s=>F.cast.filter(c=>c.looks?.length&&s.cast.includes(c.id)).map(c=>field(`How ${esc(nameless(c))} looks here`,`<select data-w="${c.id}" data-k="w${c.id}">${opt("","As usual",s.wears[c.id]||"")}${c.looks.map(l=>opt(l.id,l.name,s.wears[c.id]||"")).join("")}</select>`)).join("");
const sides={
  picture:s=>(onSheet()?"":weSee(s))
    +`<span class="lab">In this scene</span><div class="chips" role="group" aria-label="In this scene">${F.cast.map(c=>chip("inscene",c.id,s.cast.includes(c.id),mini(c),nameless(c))).join("")}<button type="button" class="chip" data-act="panel" data-v="cast">${icon("plus")}${F.cast.length?"Edit cast":"Add a person, place or thing"}</button></div>`+looksHere(s)
    +(can("references")||onStage(s)?goesOn(s)?"":stageCard(s):needs("Placing people exactly","FLUX.2 klein"))
    +(!goesOn(s)&&s.stage.length?"":field(can("references")?"Or in words":"Where everyone is",`<input type="text" data-f="blocking" value="${esc(s.blocking)}" placeholder="for example: Ada left, the door behind her">`))
    +`<div class="choices4">${["shot","angle","lens","light"].map(k=>choice(k,s[k])).join("")}</div>`
    +(s.own||s.continues&&F.scenes[0]!==s?"":onStage(s)&&can("references")?(s.imgmodel?`<p class="note small">FLUX.2 klein draws this scene, because only that can place people exactly.</p>`:""):ownModel("imgmodel",s)+(s.imgmodel&&s.imgmodel!=="auto"&&F.settings.consistent&&s.cast.length&&can("references")?`<p class="note small">With a model of its own, only the words say how the people and places here look.</p>`:"")+(F.settings.lora&&s.imgmodel&&!matches(brushNow("lora",F.settings.lora),brushNow("imgmodel",s.imgmodel))?`<p class="note small">The style add-on of the film does not work with this model, so it is left out here.</p>`:""))
    +(s.continues&&F.scenes[0]!==s?`<p class="note small">This scene goes on where the last one ends, so the first picture is already there. These words guide its movement.</p>`:"")+getsPart(s),
  text:s=>field("Words on the picture",`<textarea data-f="text" maxlength="300" placeholder="For example: Istanbul, 1987">${esc(s.text)}</textarea>`)
    +`<span class="lab">Where</span>`+chips("textat","Where",[["top","Top"],["middle","Middle"],["bottom","Bottom"]],s.text_at)
    +`<span class="lab">Size</span>`+chips("textsize","Size",[["small","Small"],["medium","Medium"],["large","Large"]],s.text_size)
    +`<span class="lab">Lettering, for the whole film</span>`+chips("lettering","Lettering",O.lettering.map(l=>[l,l]),F.settings.lettering)
    +`<p class="note small">They are there as long as the clip. A title over the opening and captions of what is said are among the settings of the whole film, under Text.</p>`,
  move:s=>joint(s)||s.photo?ownMove(s):(s.state!=="new"&&current(s)?.source?paceOf(s)+inFrame(s.whole):s.image&&s.own?asPhoto(s):"")+choice("motion",s.motion).replace(`class="choice"`,`class="choice big"`)+`<div id="filmedby" role="status">${filmedBy(s)}</div>`+(joint(s)||s.photo||s.state!=="new"&&current(s)?.source||s.follow||s.talks?"":ownModel("vidmodel",s))
    +(s.follow||s.talks?"":moving(s))
    +(s.talks&&s.still?`<p class="note small">The camera stands still here, because somebody speaks. ${s.continues?"In a scene that continues the previous shot it can only move closer.":"It can move closer, back, sideways, up or down."}</p>`:"")
    +(F.scenes[0]===s?"":check(`data-f="continues"`,s.continues,"Continue the previous shot","No cut: this scene starts from the last frame of the one before."))
    +(s.continues?"":begins(s))
    +field("Seconds",`<input type="number" data-f="seconds" min="2" max="30" value="${s.seconds}">`)
    +leadCard(s)
    +(s.follow?"":(can("references")||s.stage_end.length?stageCard(s,true):"")
    +(!can("references")?needs("Choosing how a scene ends","FLUX.2 klein"):field("How it ends",`<textarea data-f="ending" placeholder="Optional. What has changed at the end: the door is open, she holds the letter">${esc(s.ending)}</textarea>`))
    +(can("references")||s.end?`<div class="ending">${s.end?`<img src="${url(s.end)}" alt="Last picture of this scene">`:`<span class="ex">${icon("picture")}</span>`}<div class="tools">${s.end_own||!can("references")?"":`<button type="button" data-act="ending"${s.stage_end.length?"":` data-with="ending"${s.ending?"":" disabled"}`}>${icon(s.end?"redo":"picture")}${s.end?"Draw again":"Draw the last picture"}</button>`}<button type="button" data-act="upload" data-use="end">${icon("upload")}Use a picture</button>${s.end_own?`<button type="button" data-act="unend">${icon("x")}Remove mine</button>`:""}</div></div>`:mine("end","","Use my own last picture")))+getsPart(s),
  sound:s=>{const st=F.settings, people=F.cast.filter(c=>c.kind==="person"), c=people.find(c=>c.id===s.speaker), l=s.line;
    if(!st.narrate) return `<p class="note">Spoken words are off for this film.<br><button type="button" data-act="speak">Turn them on</button></p>`+mood(s)+noises(s);
    return `<span class="lab">Who speaks</span><div class="chips" role="group" aria-label="Who speaks">${chip("speaker","",!c,"","Narrator")}${hereFirst(s,people).map(p=>chip("speaker",p.id,p===c,mini(p),nameless(p))).join("")}</div>`
      +field(c?`What ${esc(nameless(c))} says`:"What the narrator says",`<textarea data-f="narration" placeholder="Leave empty for none."${s.recording?" disabled":""}>${esc(s.narration)}</textarea>`)+`<div id="saysit">${saysIt(s)}</div>`
      +(s.recording||!s.narration&&!s.how?"":field("How it is said",`<input type="text" data-f="how" maxlength="120" value="${esc(s.how||"")}" placeholder="Normally. Or in your own words: tired but relieved">`)
        +manners(s.how||""))
      +(s.recording?"":answers(s,hereFirst(s,people)))
      +(s.recording?"":!can("speech")?needs("Speech","VoxCPM2"):`<div class="btnrow line">${l&&l.fresh?`${listen(l.wav)}<span class="dust small">${l.sec.toFixed(1)} s</span>`:""}<button type="button" data-act="record"${linesOf(s).length?"":" disabled"}>${icon("voice")}${l&&l.fresh?"Say it again":"Hear it"}</button></div>`)
      +mine("recording",s.recording,"Use my own recording",l&&s.recording?listen(l.wav):"")
      +(!s.recording&&linesOf(s).length>1?`<p class="note small">Lips do not move yet in a scene where several lines are said.</p>`:c?can("lips")?check(`data-f="lips"`,s.lips,"Move the lips","We see them say it. Best with the face large and turned to the camera, up to about 11 seconds."):needs("Moving lips","LTX-2"):"")+mood(s)+noises(s);},
};
const fineDetail=(attrs,on)=>can("detail")||on?check(attrs,on,"Draw fine detail","Skin, hair and cloth are drawn again instead of only made larger. About half a minute for every second of film.")+(can("detail")?"":needs("Fine detail","SeedVR2")):needs("Drawing fine detail","SeedVR2");
const effectsOn=hint=>can("effects")||F.settings.sfx?check(`data-s="sfx"`,F.settings.sfx,"Sound effects",hint)+(can("effects")?"":needs("The effects","Stable Audio 3")):needs("Sound effects","Stable Audio 3");
const brings=s=>s.state!=="new"&&!!current(s)?.sound&&!s.mute;
// what is heard in a scene besides voices and music; a video with its own sound needs none
const noises=s=>(s.state!=="new"&&current(s)?.sound?`<h3>The sound of ${current(s).source?"your video":"this clip"}</h3>`+check(`data-f="mute"`,s.mute,"Mute it","The scene can get sound effects instead.")
    +(s.mute?"":check(`data-f="speech"`,s.speech,"Somebody speaks in it","The music goes down for them, as it does for the narrator.")):"")
  +(brings(s)?slide(`data-f="vol"`,"How loud",s.vol,0,200,5,"%"):(s.air?`<h3>The place</h3><div class="mine">${listen(s.air.wav)}<span>${esc(s.air.name)}</span></div><p class="dust small">Runs on under every scene there. You can take it out under Cast.</p>`:"")+`<h3>Effects</h3>`+effectsOn("Rain, steps, a door: in every scene of the film.")
  +(!F.settings.sfx?"":field("What we hear",`<textarea data-f="sound" maxlength="500" placeholder="${s.air?"Empty: only the sound of the place":"Empty: Slate Studio goes by what we see"}. For example: rain on a tin roof, close, and far thunder">${esc(s.sound)}</textarea>`)
    +(can("effects")?`<div class="btnrow line">${s.effect?.fresh?listen(s.effect.wav,"Listen to the effects"):""}<button type="button" data-act="noise"${s.sound||s.visual&&!s.air?"":" disabled"}>${icon("sound")}${s.effect?.fresh?"Another version":"Hear it"}</button></div>`:"")
    +(F.scenes.some(x=>!x.sound&&!x.air&&!brings(x))?`<p class="note small">Described sounds fit better than those guessed from the picture.</p><button type="button" class="wide" data-act="describesounds">${icon("spark")}Let the writer describe all scenes</button>`:"")));
const mood=s=>F.settings.music&&!F.song?field("Mood of the music here",`<input type="text" data-f="music_mood" value="${esc(s.music_mood)}" placeholder="for example: hopeful piano">`):"";
function paintFields(){
  if(page!=="film"||!F) return; const s=scene(), el=$("#fields"), sheet=onSheet(); el.disabled=$("#first").disabled=busy(); el.hidden=sheet&&!sheetMore; $("#first").innerHTML=sheet&&!joint(s)?weSee(s):"";
  const x=heldTone(), b=heldBlock(); el.innerHTML=x?toneFields(x):b?blockFields(b):s?sides[sideOf(s)](s):filmPanels[panel](); samples(); stageThumbs(); showGets();
}
const someone=b=>F.cast.find(c=>c.id===b.dataset.id);
const WISHES=[["Night","Make it a clear night with cold moonlight."],["Winter","Make it deep winter: snow on everything and a pale grey sky."],["Rain","Make it a rainy day: wet ground, dark clouds and falling rain."],["Golden hour","Give it the low, warm light just before sunset."],
  ["Watercolour","Turn the whole video into a hand-painted animated film with soft watercolour backgrounds and clean outlines."],["Anime","Turn the whole video into a hand-drawn anime film with painted backgrounds and clean lines."],["Old film","Turn it into a black and white film from the 1920s, with grain and scratches."]];
function changeDialog(){ // -> what to change about the selected scene's video, and who to put in it
  const d=$("#dialog"), cast=F.cast.filter(c=>c.image); d.className="vox alter";
  d.innerHTML=`<h2>Change this video</h2><form method="dialog"><p id="hint">Say what should be different. The movement and the camera stay as they are, and so does the take you have now.</p>${can("change")?`<textarea aria-label="What should change" aria-describedby="hint" placeholder="For example: make it night, or: give him a red coat."></textarea>
    <div class="chips" role="group" aria-label="Ideas">${WISHES.map(([n,v])=>`<button type="button" class="chip" data-act="wish" data-v="${v}">${n}</button>`).join("")}</div>
    ${cast.length?`<span class="lab">Put somebody or something from the cast in it</span><div class="chips" role="group" aria-label="From the cast">${cast.map(c=>chip("putin",c.id,false,mini(c),nameless(c))).join("")}</div>`:""}
    <p class="note small">This takes ${about(60+lasts(current(scene()))*F.change_time)}.</p>`:needs("Changing a video","Bernini-R")}<div class="end"><button value="" formnovalidate>Cancel</button>${can("change")?`<button class="primary" value="yes">Change it</button>`:""}</div></form>`;
  return new Promise(ok=>{const box=d.querySelector("textarea"), who=()=>[...d.querySelectorAll("[data-act=putin][aria-pressed=true]")].map(b=>b.dataset.id);
    const check=()=>{if(box) box.required=!who().length;}; check(); d.oninput=check; d.returnValue="";
    d.querySelector("form").onsubmit=()=>{}; d.onclick=()=>setTimeout(check); d.onclose=()=>{d.onclick=d.oninput=null; ok(d.returnValue==="yes"?[box.value.trim(),who()]:null);}; d.showModal(); box?.focus();});
}
const panelActs={
  glide:b=>change(()=>{const s=scene(); s.motion=b.dataset.v; if(s.state==="ok") s.state="stale";}),
  speed:b=>{if(+b.dataset.v!==(current(scene()).speed||1)) render("speed",sel,b.dataset.v);},
  inframe:b=>{const s=scene(), v=b.dataset.v; if(b.getAttribute("aria-pressed")==="true") return; if(!s.photo) return render("fit",sel,v); change(()=>{s.fit=v; if(s.state==="ok") s.state="stale";});},
  textat:b=>change(()=>scene().text_at=b.dataset.v), textsize:b=>change(()=>scene().text_size=b.dataset.v),
  change:async()=>{const id=sel, wish=await changeDialog(); if(wish) render("change",id,...wish);}, putin:b=>b.setAttribute("aria-pressed",b.getAttribute("aria-pressed")!=="true"),
  wish:b=>{const t=$("#dialog textarea"); t.value=b.dataset.v; t.focus();},
  side:b=>{side=b.dataset.v; paintInfo(); paintFields();}, member:b=>{member=member===b.dataset.id?null:b.dataset.id; paintFields(); document.querySelector(`[data-k="m${b.dataset.id}"]`)?.focus();},
  cast:b=>{change(()=>{const c={id:newId(),kind:b.dataset.v,name:"",look:"",image:null,own:false,manner:"",voice:"",sample:null,speed:1}; F.cast.push(c); member=c.id;}); $("#fields [data-c=name]").focus();},
  kindof:b=>change(()=>F.cast.find(c=>c.id===member).kind=b.dataset.v),
  dismiss:b=>{const c=someone(b); change(()=>{F.cast.splice(F.cast.indexOf(c),1); F.scenes.forEach(s=>{s.cast=s.cast.filter(i=>i!==c.id); offStage(s,c.id); voiceless(s,c.id);});}); toast(`${nameless(c)} is out of the film.`,"undo","Undo");},
  compare:()=>render("same"), alike:b=>render("alike",b.dataset.id,b.dataset.v),
  portrait:b=>render("cast",b.dataset.id), unown:b=>change(()=>{const c=someone(b); c.own=false; c.unown=true;}),
  unvoice:b=>change(()=>{const c=someone(b); if(c){c.voice=""; c.sample=null; c.unsaid=true;} else{F.settings.voice=""; F.narrator=false; F.narrator_file=null;}}),
  retouch:async b=>{const id=b.dataset.id||sel, text=await askText("What should change?","Everything else stays as it is. For example: make it night, or: give her a red scarf.","Change it"); if(text) render("retouch",id,text);},
  inscene:b=>change(()=>{const s=scene(), id=b.dataset.id; s.off=(s.off||[]).filter(i=>i!==id); if(s.cast.includes(id)){s.off.push(id); s.cast=s.cast.filter(i=>i!==id); offStage(s,id); voiceless(s,id);} else s.cast.push(id);}),
  manner:b=>{const form=b.closest("form"), v=b.dataset.v; if(form){form.elements.how.value=withManner(form.elements.how.value,v); formManners(form);} else change(()=>{const s=scene(); s.how=withManner(s.how||"",v);});},
  answer:()=>{const s=scene(), last=s.replies.at(-1)||s, folk=F.cast.filter(c=>c.kind==="person"&&c.id!==last.speaker), who=(folk.find(c=>s.cast.includes(c.id))||folk[0])?.id||"";
    change(()=>{s.replies.push({speaker:who,narration:"",how:""}); if(who&&!s.cast.includes(who)) s.cast.push(who);}); $(`#fields [data-k=an${s.replies.length-1}]`)?.focus();},
  unanswer:b=>{change(()=>scene().replies.splice(+b.dataset.n,1)); $("#fields [data-act=answer]")?.focus();},
  speaker:b=>change(()=>{const s=scene(), id=b.dataset.id; s.speaker=id; if(id&&!s.cast.includes(id)) s.cast.push(id);}),
  speak:()=>change(()=>F.settings.narrate=true), record:()=>render("voice",sel), noise:()=>render("sound",sel), ending:()=>render("end",sel), fits:()=>{change(()=>{const s=scene(); delete s.acted; s.fits=true;}); $("#fields [data-f=action]").focus();}, unlead:()=>change(()=>{const s=scene(); s.follow=null; s.unlead=true;}), unend:()=>change(()=>{const s=scene(); s.end_own=false; s.end=null; s.unend=true;}),
  caption:b=>change(()=>F.settings.captions=b.dataset.v), lettering:b=>change(()=>F.settings.lettering=b.dataset.v),
  score:()=>render("score"), tune:b=>change(()=>{F.tune=b.dataset.v; F.tunes.forEach(t=>t.used=t.wav===F.tune);}),
  genre:b=>{if(page==="quick"){const t=$("#quick [name=topic]"); Q.topic=t.value=withGenre(t.value,b.dataset.v); b.setAttribute("aria-pressed",t.value.includes(b.dataset.v));} else change(()=>F.settings.musicstyle=withGenre(F.settings.musicstyle,b.dataset.v));},
};
