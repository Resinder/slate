"""Writes the storyboard: synopsis -> scenes.
Any OpenAI-compatible chat API works (local Ollama by default, others through SLATE_LLM_*)."""
import http.client, os, re, json, queue, threading, uuid, urllib.error, urllib.request
import draw, finish, stage
from config import ACTING, VOICE_HOW, MOTION_EN, SHOTS, ANGLES, LENSES, LIGHTS, TRANSITIONS, LANG_NAMES

SAME = "the language of the text above"  # instead of the name of a language
LLM_BASE  = os.getenv("SLATE_LLM_BASE", "http://127.0.0.1:11434/v1")
LLM_MODEL = os.getenv("SLATE_LLM_MODEL", "gemma4:12b")  # also checks the scenes (reviewer.py), so one download does both. pens.py changes it to what suits this computer
LLM_CONTEXT = 16384  # tokens for the question and the answer together; 24 scenes need about 5000, and gemma4 takes hardly more memory for it
LLM_KEY   = os.getenv("SLATE_LLM_KEY", "")

# a scene that continues starts from the previous scene's last frame; any other scene gets a first frame of its own
CONTINUES=('"continues":"true ONLY if this is the same uninterrupted shot as the previous scene (same place, same subject already in view), '
           'false when the place, time, subject or framing changes"')

# No example of a style here: a local writer copies it into the film, whatever the story is.
# The picture model draws whatever the text names, so a character described in the style turns up in every scene, also instead of another one.
STYLE=('"style":"the visual style only, 6-14 words: the medium, two or three colours and the mood that suit THIS story, in colour unless the synopsis asks for black and white. NO time of day, weather, person, animal, object or place here, it is added to every scene"')
CAST=('"cast":[{"name":"short English name as the scenes use it, one entry per character even if the story reveals who they are later","kind":"person, place or object (an animal counts as person)","look":"what it looks like in every scene: age, build, hair, clothes, material, colours; under 20 words","manner":"only for a person or an animal: how their VOICE sounds, sex and age first, then two or three words that fit them, such as male, elderly, deep and hoarse"}]')
FINISH=f'"finish":"the grade that goes over the whole finished film and suits the style, one of: {", ".join(finish.LOOKS)}. none for everything that is drawn or animated"'
LOOK=STYLE+","+FINISH+","+CAST
MANNER='"manner":"how a narrator tells this story, for a voice actor, English, 2 to 6 words, such as warm storyteller or dry documentary, whatever suits THIS one"'
_one=lambda table: ", ".join(k for k in table)
SCENE=('"visual":"what the camera sees in THIS scene, English, present tense. Begin with the place, the time of day and the weather, and say them again in every scene, because each picture is drawn on its own; then who is there and one clear action. When only hands or a part of somebody are seen, say whose, with age and sex: the wrinkled hands of an old woman. Do NOT repeat the style or the looks, they are added automatically",'
       '"action":"what MOVES from the first second of this scene to its last, for a video model that already sees the picture: who does what and how fast, then hair, cloth, water, smoke or light. English, 15-45 words, one action only, nothing that is done and undone. When somebody holds or uses a thing, say how it is at the start and at the end: the closed diary stays closed, or the closed box is open at the end. Say who by what is seen, with age and sex, such as the old man, never by name. No place, looks, style or camera",'
       '"cast":["names from the cast above that are visible in this scene; whatever is named here must have an entry with a look above"],'
       '"blocking":"where each one is in the frame and which way they face, under 15 words",'
       f'"shot":"one of: {_one(SHOTS)}; a wide shot for an aerial or crane move","angle":"one of: {_one(ANGLES)}","light":"one of: {_one(LIGHTS)}","motion":"one of: {_one(MOTION_EN)}",'
       '"sound":"what can be HEARD in this scene besides voices and music, English, 10-25 words: each thing that makes a sound and how it sounds, near or far, indoors or outdoors"')

ALOUD="written to be said aloud: natural spoken sentences, with a comma or full stop where a speaker takes a breath"  # the voices rest at the marks, see pipeline.breathe
def _line(dialogue, narration, lang):
    if not dialogue: return f'"narration":"{narration}, {ALOUD}","how":"empty in nearly every scene. Only where the story turns: 1-4 English words how the narrator says this one line differently, such as slower and darker"'
    return ('"speaker":"the name from the cast of the one person who speaks in this scene, seen from the front in a medium shot or close-up; empty when a narrator tells it",'
            f'"how":"how THIS speaker sounds right now. First what their own body does to the voice, one or more, only if the story says it of this very person at this moment: {_one(VOICE_HOW["body"])}. Never take it over from another person or from the scene before: who nurses an ill person is not ill, who has recovered is not ill any more. '
            f'Then the feeling: {_one(VOICE_HOW["mood"])}, or 1-4 English words of your own. With commas between, such as: ill, eating, afraid. Empty when it is said normally; for the narrator nearly always",'
            f'"narration":"what the speaker says in this scene in {lang}, 5-14 spoken words that move the story on or answer the line before, {ALOUD}, without quotation marks or name; or the narrator\'s line when there is no speaker",'
            f'"replies":[{{"speaker":"who answers, a name from the cast","how":"how THIS person sounds, as above","narration":"the answer in {lang}, 3-12 spoken words"}}] with 1 to 3 more lines, only when people talk to each other in this scene, and then all of them are in its cast; else []')

meanwhile = lambda words=0: None  # called while an answer is on its way, with its length so far; web/jobs.py ends a job here that was stopped
def why(e):
    """The reason in the answer of a service that refused; the error itself holds only a number."""
    said=e.read(2000).decode(errors="replace")
    try: said=json.loads(said)["error"]; said=said["message"] if isinstance(said,dict) else str(said)
    except (ValueError,KeyError,TypeError): pass
    return f"{said[:300]} ({e.code})"
def _lines(url, body, timeout, key=""):
    """What a service answers, line by line as it comes. timeout: seconds of silence. Read in a thread of its own: before the first word there is nothing to wake up on, and that can take minutes."""
    h={"Content-Type":"application/json"}|({"Authorization":"Bearer "+key} if key else {}); got=queue.SimpleQueue(); left=threading.Event()
    def read():
        try:
            with urllib.request.urlopen(urllib.request.Request(url,data=json.dumps(body).encode(),headers=h),timeout=timeout) as r:
                for line in r:
                    if left.is_set(): return  # Ollama stops writing when nobody listens
                    got.put(line)
            got.put(None)
        except urllib.error.HTTPError as e: got.put(OSError(why(e)))
        except (ConnectionError,http.client.HTTPException) as e: print("writer:",repr(e)[:200]); got.put(OSError("The writer stopped in the middle of its answer. Check that Ollama is running, then try again."))
        except Exception as e: got.put(e)
    threading.Thread(target=read,daemon=True).start()
    try:
        while True:
            meanwhile()
            try: line=got.get(timeout=.3)
            except queue.Empty: continue
            if line is None: return
            if isinstance(line,Exception): raise line
            yield line
    finally: left.set()

def ollama(base, body, timeout=300, most=4096):
    """Ollama's answer to /api/chat. A slow computer may write for as long as it needs, only silence counts. most: tokens, because a model that repeats itself never ends."""
    text=""; words=0
    for line in _lines(base+"/api/chat",{**body,"stream":True,"options":{"num_predict":most,**body.get("options",{})}},timeout):
        d=json.loads(line)
        if d.get("error"): raise OSError(f"Ollama: {d['error']}")
        new=d["message"]["content"]; text+=new; words+=new.count(" "); meanwhile(words)
        if d.get("done"): return text
    raise OSError("Ollama stopped in the middle of its answer")

def _llm_chat(messages, timeout=900, as_json=False):
    body={"model":LLM_MODEL,"messages":messages}
    if ":11434" in LLM_BASE:  # Ollama's own endpoint: only there the model leaves the GPU at once, and the context has a size (else 4096 tokens below 24 GB, too few for a long film)
        body.update({"think":False,"keep_alive":0,"options":{"temperature":0.7,"num_ctx":LLM_CONTEXT}},**({"format":"json"} if as_json else {}))  # thinking makes a storyboard no better, only slower
        return ollama(LLM_BASE.removesuffix("/v1"),body,timeout,LLM_CONTEXT)
    body.update({"stream":False,"temperature":0.7},**({"response_format":{"type":"json_object"}} if as_json else {}))
    return json.loads(b"".join(_lines(LLM_BASE+"/chat/completions",body,timeout,LLM_KEY)))["choices"][0]["message"]["content"]  # shortcut: the whole answer within the timeout, read it as a stream too when somebody runs a slow one

REPLIES_MAX = 7
PART = re.compile(r"style|shot|angle|visual|where|look_[0-9a-f]{6}|light|lens|camera|action|moves|ending|spoken")  # of what the models are told about a scene, see film.prompt
def reworded(x):
    """{part: {text: what the user wants the models to be told instead, of: what it stood in for}}. An empty text leaves the part out."""
    return {k:{"text":v["text"].strip()[:2000],"of":str(v.get("of") or "")[:4000]} for k,v in x.items() if isinstance(k,str) and PART.fullmatch(k) and isinstance(v,dict) and isinstance(v.get("text"),str)} if isinstance(x,dict) else {}
NO_MOOD = re.compile(r"(?:none|no music|silence|silent|n/?a|null|-*)\.?",re.I)  # an answer, but nothing to compose from
def normalize_scene(s):
    photo=s.get("photo") is True; sec=float(s.get("seconds") or 5)
    pick=lambda k,table,none="": v if (v:=str(s.get(k) or "").lower().strip()) in table else none
    return {"visual":str(s.get("visual","")).strip(),"action":str(s.get("action") or "").strip()[:1000],"motion":pick("motion",MOTION_EN,"static"),"shot":pick("shot",SHOTS),"angle":pick("angle",ANGLES),
        "lens":pick("lens",LENSES),"light":pick("light",LIGHTS),"enter":pick("enter",TRANSITIONS),"enter_sec":round(max(0.2,min(3,float(s.get("enter_sec") or 0.6))),2),"blocking":str(s.get("blocking") or "").strip()[:500],"ending":str(s.get("ending") or "").strip()[:1000],
        "cast":list(dict.fromkeys(str(c) for c in s.get("cast") or [] if isinstance(c,str)))[:8],"off":list(dict.fromkeys(c for c in s.get("off") or [] if isinstance(c,str)))[:40],"wears":{str(k):v for k,v in w.items() if isinstance(v,str)} if isinstance(w:=s.get("wears"),dict) else {},"speaker":str(s.get("speaker") or ""),"lips":s.get("lips") is not False,
        "photo":photo,"seconds":round(max(0.5,min(60,sec)),2) if photo else max(2,min(30,int(sec))),  # photo: a still picture, no video model
        "narration":str(s.get("narration","")).strip(),"how":str(s.get("how") or "").strip()[:120],"music_mood":"" if NO_MOOD.fullmatch(mood:=str(s.get("music_mood") or "").strip()) else mood,"sound":str(s.get("sound") or "").strip()[:500],
        "replies":[{"speaker":str(r.get("speaker") or ""),"narration":str(r.get("narration") or "").strip()[:1000],"how":str(r.get("how") or "").strip()[:120]} for r in s.get("replies") or [] if isinstance(r,dict)][:REPLIES_MAX],  # what is said after the first line, in the same fields
        "stage":stage.checked(s.get("stage")),"stage_end":stage.checked(s.get("stage_end")),
        "vol":100 if s.get("vol") is None else max(0,min(200,int(s["vol"]))),"fit":pick("fit",("fill","whole")),  # vol: how loud its own sound is; fit: how a photo sits in the frame, see film.whole
        "text":str(s.get("text") or "").strip()[:300],"text_at":pick("text_at",("top","middle","bottom"),"bottom"),"text_size":pick("text_size",("small","medium","large"),"medium"),
        "continues":str(s.get("continues","")).lower()=="true","reworded":reworded(s.get("reworded"))}

KINDS = ("person","place","object")
def normalize_plan(plan):
    """Check and complete what the writer made: {title, lang, style, cast, scenes}, or None when there is no scene in it.
    Scenes name the cast members they show by id. Someone without a look is only a name in the scene's text."""
    cast={}; out=[]
    for c in plan.get("cast") or []:
        c=c if isinstance(c,dict) else {}; name=str(c.get("name") or "").strip()[:60]; look=str(c.get("look") or "").strip(" .")
        if name and look: cast.setdefault(known_as(name),{"id":uuid.uuid4().hex[:6],"kind":c["kind"] if c.get("kind") in KINDS else "person","name":name[:1].upper()+name[1:],"look":look,"manner":" ".join(str(c.get("manner") or "").split()).strip(" .")[:120]*(c.get("kind") not in ("place","object"))})
    who=lambda name: cast.get(known_as(name),{}).get("id","")
    for raw in plan.get("scenes") or []:
        s=normalize_scene(raw)
        if not s["visual"]: continue
        s["cast"]=[c for c in dict.fromkeys(who(n) for n in raw.get("cast") or []) if c]; s["speaker"]=who(raw.get("speaker"))
        s["replies"]=[{**r,"speaker":who(r["speaker"])} for r in s["replies"] if r["narration"]]
        s["wears"]={}  # asked apart, see who_wears
        for x in (s,*s["replies"]):
            if not x["speaker"]: x["how"]="" if any(w.strip().lower() in ACTING for w in x["how"].split(",")) else x["how"]  # a narrator tells it and does not act it, unless the user wants it otherwise
            elif x["speaker"] not in s["cast"]: s["cast"].insert(0,x["speaker"])
        out.append(s)
    if not out: return None
    out[0]["continues"]=False; told=[x for s in out for x in (s,*s["replies"]) if x["narration"] and not x["speaker"]]
    if 3*sum(bool(x["how"]) for x in told)>len(told):  # where every line is something special none is, and the voice jumps
        for x in told: x["how"]=""
    lang=str(plan.get("lang") or "").strip().lower(); lang=next((k for k,name in LANG_NAMES.items() if lang in (k,name.lower())),"")
    return {"title":called(str(plan.get("title","")),80), "lang":lang, "style":str(plan.get("style","")).strip(), "finish":str(plan.get("finish") or "").strip().lower(), "manner":str(plan.get("manner") or "").strip(" ."), "cast":list(cast.values()), "scenes":out}

def known_as(name): return str(name or "").strip().casefold().replace("i\u0307","i").replace("ı","i")  # IŞIK, Işık and ışık are one person
def called(text, most=60):
    """A title from the first words of a text, never cut inside a word."""
    t=" ".join(text.split()); return t if len(t)<=most else t[:most].rsplit(" ",1)[0].rstrip(" ,;:-")+"…"

def _parse_plan(content, seen=(), strict=False, known=()):
    """The plan in the model's answer, also when there is other text or a code fence around it.
    seen, known: see plan_film. Each of seen gets one scene, in their order; strict: refuse another number of scenes."""
    plan=json.loads(re.search(r'\{.*\}', content, re.S).group(0))
    if seen:
        got=plan.get("scenes") or []
        if strict and len(got)!=len(seen): raise ValueError(f"{len(got)} scenes for {len(seen)} pictures")
        # shot, angle and light are in the picture already; other words for them would work against it
        plan["scenes"]=[{**s,"visual":words if sec else s.get("visual") or words,"shot":"","angle":"","light":"","continues":False,**({"seconds":sec} if sec else {})} for s,(words,sec) in zip([*got,*[{}]*len(seen)],seen)]
    return _with(known,plan)

PLAIN = {*"a an the of and with or old young little big small tall man woman boy girl child lady mr mrs ms miss dr sir captain king queen prince princess doctor professor uncle aunt".split()}  # words in a name that alone name nobody
def _words(name): return [w for x in known_as(name).split() if (w:=x.strip(".,;:!?\"()"))]
def same_one(name, kind, known):
    """Whom of known the writer means with this name: "Elif" is "Elif Arslan", and so is "Elif Arslan Hanim". None when nobody fits, or two. Elif's mother is somebody else."""
    new=_words(name); fits=[]
    for k in known:
        if kind and k["kind"]!=kind: continue
        old=_words(k["name"]); short,long=(new,old) if len(new)<=len(old) else (old,new); more=[w for w in long if w not in short]
        if {*short}<={*long} and {*short}-PLAIN and (long is old or not {*more}&{"of","and","with","&","ve"}): fits.append(k)
    return next((k for k in known if known_as(k["name"])==known_as(name)),None) or (fits[0] if len(fits)==1 else None)
def named(c, text, cast=()):
    """Is this one in the text, by the whole name, or a person by the first name when no other person in the cast has it?"""
    if re.search(rf"(?<!\w){re.escape(c['name'])}(?!\w)",text,re.I): return True
    first=next((w for w in _words(c["name"]) if w not in PLAIN),""); shown=c["name"].split()
    if c["kind"]!="person" or len(shown)<2 or not first or any(x is not c and x["kind"]=="person" and first in _words(x["name"]) for x in cast): return False
    return any(w[:1].isupper() and known_as(w)==first for w in re.findall(r"\w+",text))
def _with(known, plan):
    """The checked plan (see normalize_plan), with known in the cast and in every scene that is about them."""
    cast=[]; whose={}; drawn={}; given=[{**c,"name":str(c.get("name") or ""),"kind":c["kind"] if c.get("kind") in KINDS else "person"} for c in plan.get("cast") or [] if isinstance(c,dict)]
    others=[c for c in given if not same_one(c["name"],c["kind"],known)]
    for c in given:  # a second "Elif" beside the "Elif Arslan" of the library would be drawn as a stranger
        k=same_one(c["name"],c["kind"],known); drawn.setdefault(known_as((k or c)["name"]),c)  # how the writer imagines them
        if k and known_as(k["name"])!=known_as(c["name"]) and not same_one(c["name"],c["kind"],others): whose[known_as(c["name"])]=k["name"]
        else: cast.append(c)
    here={known_as(c["name"]) for c in cast}
    def real(name):
        if not isinstance(name,str) or known_as(name) in here: return name
        return whose.get(known_as(name)) or (same_one(name,"",known) or {"name":name})["name"]
    if known: plan["scenes"]=[{**s,**({"cast":[real(n) for n in s["cast"]]} if isinstance(s.get("cast"),list) else {}),**({"speaker":real(s["speaker"])} if "speaker" in s else {}),
        **({"replies":[{**r,"speaker":real(r.get("speaker"))} if isinstance(r,dict) else r for r in s["replies"]]} if isinstance(s.get("replies"),list) else {})} if isinstance(s,dict) else s for s in plan.get("scenes") or []]
    his=lambda k,what: drawn.get(known_as(k["name"]),{}).get(what)
    plan["cast"]=[{**k,"look":k["look"] or (not k.get("image") and his(k,"look")) or k["name"],"manner":k.get("manner") or his(k,"manner")} for k in known]+cast  # the first of a name counts
    plan=normalize_plan(plan); names={known_as(k["name"]) for k in known}
    for s in plan["scenes"] if plan else []:  # it sometimes writes about somebody and forgets to say that they are in the scene
        s["cast"]=[*s["cast"],*(c["id"] for c in plan["cast"] if known_as(c["name"]) in names and c["id"] not in s["cast"] and named(c,s["visual"],plan["cast"]))][:8]
    return plan

def _plan(sysmsg, usr, seen=(), known=()):
    for first in (True,False):  # a local model now and then returns broken JSON, or another number of scenes
        try: return _parse_plan(_llm_chat([{"role":"system","content":sysmsg},{"role":"user","content":usr}],as_json=True),seen,first,known)
        except Exception as e: print("planner:", repr(e)[:200])

NO_WORDS = "none, find the one story that the pictures and videos below tell together"
def _pictures(seen):
    if not seen: return ""
    films=any(sec for _,sec in seen)
    return ("\nThe user already has the first picture of every scene"+(", or the whole scene as a video" if films else "")+". They show, in this order:\n"
        +"\n".join(f"{i}. "+(f"FINISHED VIDEO, {sec:.0f} seconds, room for at most {max(3,int(sec*2.2))} spoken words: " if sec else "")+words for i,(words,sec) in enumerate(seen,1))
        +'\nScene 1 begins with picture 1, scene 2 with picture 2, and so on. Leave none out, join none and keep the order. The "visual" of a scene keeps the place, light, people and things of its picture, and adds one clear action that starts from there. '
         'Someone who can be the same in several pictures is ONE entry in the cast. The "style" is the look these pictures already have.\n'
         +('A finished video stays as it is: nothing can be added to what it shows, and its line has to fit into its time.\n' if films else ""))

def _chosen(known):
    if not known: return ""
    return ("\nThe user has already chosen these for the cast:\n"+"\n".join(f'- "{k["name"]}", {k["kind"]}'+(f': {k["look"]}' if k["look"] else "") for k in known)
        +'\nEach of them is in the cast and in at least one scene, and what happens is about them. Use exactly these names, also in the "visual", never a second name for the same one. Add others to the cast only when the story needs them.\n')

def _by_scene(text, n):
    """The answer for each of n scenes, {number: what}. The model sometimes leaves the numbers empty: when there are as many answers as scenes, they are in their order."""
    pairs=json.loads(text,object_pairs_hook=lambda x: x); inner=next((v for k,v in pairs if k=="scenes" and isinstance(v,list)),None); pairs=inner if inner is not None and all(isinstance(x,tuple) for x in inner) else pairs
    plain=lambda v: dict(v) if isinstance(v,list) and all(isinstance(x,tuple) for x in v) else v; keys=[k.strip() for k,_ in pairs]
    if len(pairs)==n and (len({*keys})<n or not all(k.isdigit() for k in keys)): return {i:plain(v) for i,(_,v) in enumerate(pairs,1)}
    return {int(k):plain(v) for k,(_,v) in zip(keys,pairs) if k.isdecimal()}
def who_wears(plan, known, story="", begins={}):
    """Which look the chosen people, places and things have in each scene of a plan: fills "wears" with {cast id: look id}. A question of its own: asked together with the storyboard, a local model forgets it.
    People are asked for together, and each place or thing by itself. Without an answer everybody and everything looks as usual.
    begins: {name: look}, how people look when an episode begins; for them "" in "wears" says that a scene shows the usual look, as in a flashback."""
    ids={known_as(c["name"]):c["id"] for c in plan["cast"]}; looks={known_as(k["name"]):{known_as(l["name"]):l for l in k.get("looks") or [] if l["name"]} for k in known}; can=[k for k in known if looks[known_as(k["name"])]]
    scenes=(f"The story: {story[:3000]}\n" if story else "")+"The scenes of the film:\n"+"\n".join(f'{n}. {s["visual"]}'+(f' | Said: {said}' if (said:=" ".join(x["narration"] for x in (s,*s["replies"]) if x["narration"])) else "") for n,s in enumerate(plan["scenes"],1))
    listed=lambda some: "\n".join(f'"{k["name"]}": '+", ".join(f'"{l["name"]}"'+(f" ({l['words'][:80]})" if l["words"] not in ("",l["name"]) else "") for l in looks[known_as(k["name"])].values()) for k in some)
    begins={known_as(n):known_as(l) for n,l in begins.items() if l}; began=[k for k in can if begins.get(known_as(k["name"])) in looks[known_as(k["name"])]]; past={}
    people=[k for k in can if k.get("kind","person")=="person" and k not in began]; rest=[k for k in can if k not in people and k not in began]; asks=[]
    if people: asks.append(("You watch over the continuity of a film: hair, clothes and health.","\n\nThere are pictures of these people with other looks:\n"+listed(people)
        +"\n\nGo through the scenes one by one. In which does somebody have one of these looks, because the scene or the story says so? What changes for long, such as cut hair, stays in the scenes after it; an illness ends when they are well again. At most one look for each person in a scene. Leave out the scenes where they look as usual. "
         'Use exactly these names. Answer with JSON, the number of the scene first: {"2":{"name of the person":"name of the look"}}, or {} when nobody looks different.'))
    # asked which scenes to name, the model named none; as a choice for every scene it was right in 12 of 12
    for k in rest:
        name=json.dumps(k["name"],ensure_ascii=False); usual=(k.get("facts") or {}).get("light") or (k.get("sight") or {}).get("light") if k["kind"]=="place" else "seen from the front"
        asks.append(("You watch over the continuity of a film: time of day, weather, and which side of a place or a thing is seen.",f"\n\nThere are these pictures of {name}:\n- as it is"+(f" ({usual})" if usual else "")+"\n"
            +"\n".join(f'- {l["name"]}'+(f" ({l['words'][:80]})" if l["words"] not in ("",l["name"]) else "") for l in looks[known_as(k["name"])].values())
            +"\n\nFor EVERY scene, choose the one picture that fits its time of day, its weather and the side that is seen. When two fit, the weather counts more than the time of day. Choose the first one when nothing else is said, or when it is not in the scene. Use exactly these names, without what is in brackets. "
            +"Answer with JSON, one line for every scene: {"+",".join(f'"{n}":{{{name}:"name of the picture"}}' for n in range(1,len(plan["scenes"])+1))+"}"))
    # asked for the scenes where it is otherwise, the model never found a flashback; as a choice for every scene it was right in 15 of 15
    for k in began:
        mine=looks[known_as(k["name"])]; now=mine[begins[known_as(k["name"])]]; before=next(n for n in ("Before","In earlier times","Long before") if known_as(n) not in mine); past[known_as(k["name"])]=known_as(before)
        said=lambda l: f" ({l['words'][:80]})" if l["words"] not in ("",l["name"]) else ""
        asks.append(("You watch over the continuity of a film: hair, clothes and health.",f"\n\nThere are these pictures of {json.dumps(k['name'],ensure_ascii=False)}:\n- {now['name']}{said(now)}: how they look now, since the episode before\n- {before}"+(f" ({k['look'][:200]})" if k.get("look") else "")+": how they looked in earlier times\n"
            +"".join(f"- {l['name']}{said(l)}\n" for l in mine.values() if l is not now)
            +f'\nFor EVERY scene, choose the one picture that fits. A scene that plays today shows how they look now. A memory, an old photo that comes alive, or a scene that plays years ago shows "{before}". An illness counts more than both and ends when they are well again. Use exactly these names, without what is in brackets. '
            +"Answer with JSON, one line for every scene: {"+",".join(f'"{n}":"name of the picture"' for n in range(1,len(plan["scenes"])+1))+"}",k["name"]))
    for role,ask,*alone in asks:
        try: got=_by_scene(re.search(r"\{.*\}",_llm_chat([{"role":"system","content":role+" Output ONLY valid JSON."},{"role":"user","content":scenes+ask}],as_json=True),re.S).group(0),len(plan["scenes"]))
        except Exception as e: print("who_wears:", repr(e)[:200]); continue
        for n,s in enumerate(plan["scenes"],1):
            w=got.get(n); w={alone[0]:w} if alone and isinstance(w,str) else w
            for p,l in (w if isinstance(w,dict) else {}).items():
                has=looks.get(known_as(p),{}) if known_as(p) in ids and isinstance(l,str) else {}
                if has and past.get(known_as(p)) in (known_as(l),known_as(l.split(" (")[0])): s["wears"][ids[known_as(p)]]=""
                elif x:=has.get(known_as(l)) or has.get(known_as(l.split(" (")[0])) if has else None: s["wears"][ids[known_as(p)]]=x["id"]  # it may say what was in brackets all the same

def for_brand(brief, b):
    """The brief, and above it whose it is and what the writer should know about them. b: a brand, what a film keeps of one, or None.
    A local model may take the language from the background, so ask tongue() for it first."""
    if not (b and b.get("name")): return brief
    return (f'for the brand "{b["name"]}".\n'+(f'[Background, only for true facts and for the way the brand talks: {b["about"]}]\n' if b.get("about") else "")
        +f"What is asked for: {brief or NO_WORDS}")

def for_series(brief, before, now):
    """The brief of a new episode, and above it what has happened so far and how people look by now (now: [(name, words)]). Like for_brand, it is for the writer only."""
    return ((f"[What happened in the episodes before, only so that this one goes on from there; do not tell it again: {before}]\n" if before else "")
        +(f"[How they look now, also in every \"visual\": {'; '.join(f'{n}: {w}' for n,w in now)}]\n" if now else "")+f"This is a new episode of a series. What happens in it: {brief or NO_WORDS}")
def _text(ask):
    """An answer that is one text, or ValueError, URLError and the like."""
    got=json.loads(re.search(r"\{.*\}",_llm_chat([{"role":"system","content":"You keep the story of a series. Output ONLY valid JSON."},{"role":"user","content":ask+'\n\nReturn {"text":"..."}'}],as_json=True),re.S).group(0))["text"]
    if not isinstance(got,str) or not got.strip(): raise ValueError("no text")
    return " ".join(got.split())
def recap(title, scenes, lang):
    """What happened in an episode, in two or three sentences. scenes: [(what is seen, [(who, what they say)])]."""
    return _text(f'The episode "{title}":\n'+"\n".join(f"{n}. {seen}"+"".join(f' | {who or "The narrator"}: {said}' for who,said in lines) for n,(seen,lines) in enumerate(scenes,1))[:12000]
        +f"\n\nTell what happened in it, in two or three sentences in {lang}, at most 60 words, for somebody who writes the next episode: what is different at the end, what is still open, and what has changed about somebody for good. Use the names as they stand. Add nothing that is not there, and say nothing about pictures or cameras.")[:STORY]
def shorter(text, words):
    """Older episodes pulled together."""
    return _text(f"What happened in the first episodes of a series:\n{text}\n\nPull this together into one text of at most {words} words, in the same language. Keep who is who, what changed for good and what is still open. Add nothing.")
STORY = 1500  # characters for one episode

def tongue(text):
    """The language a text is written in, as a key of LANG_NAMES. "" when it is none of them, or the writer does not answer."""
    if not text.strip(): return ""
    try:
        said=json.loads(re.search(r"\{.*\}",_llm_chat([{"role":"system","content":"You recognise languages. Output ONLY valid JSON."},{"role":"user","content":f'In which language is this written? Names of people, places and brands do not count.\n\n{text[:600]}\n\nReturn {{"lang":"one of: {_one(LANG_NAMES)}, or other"}}'}],as_json=True,timeout=120),re.S).group(0))["lang"]
        return said if said in LANG_NAMES else ""
    except Exception as e: print("tongue:", repr(e)[:200]); return ""

def plan_film(synopsis, n_scenes, lang="English", dialogue=False, seen=(), known=()):
    """Synopsis -> a plan (see normalize_plan). None if the LLM is unreachable.
    style = the visual style, put in front of every scene's prompt. dialogue: the characters speak, instead of a narrator.
    lang = language for the narration lines (visual prompts stay English for the image/video model).
    seen: what the user's own pictures and videos show, one for each scene, as (words, seconds of the video or 0); the synopsis may be empty then.
    known: who and what the user chose for the cast, as {name, kind, look}. They keep their name and look."""
    sysmsg="You are a film director. Output ONLY valid JSON, no prose, no markdown fences."
    usr=(f"Synopsis: {synopsis or NO_WORDS}\nBreak into exactly {n_scenes} scenes. {_pictures(seen)}{_chosen(known)}"
         "First define ONE visual style and the CAST: one entry for EACH character, creature, important object or place that appears in more than one scene, not only the hero. Vary the shots and angles as a real director does. "
         f'Return a JSON object: {{"lang":"the language of the synopsis, one of: {_one(LANG_NAMES)}","story":"the synopsis retold in English, 1-3 sentences","title":"short film title in {lang}, 2-5 words",{MANNER},{LOOK},'
         f'"scenes":[{{{SCENE},'
         f'"seconds":5,{_line(dialogue,"narration line for this scene in "+lang+", 8-14 words, telling the story instead of describing the picture, never repeating an earlier line",lang)},"music_mood":"short English music style/mood",{CONTINUES}}}]}}')
    return _plan(sysmsg, usr, seen, known)

AT_ONCE = 12  # shots of a finished script in one question: more do not fit into LLM_CONTEXT together with their answer
def _shot(n, s):
    says=[f'{l["speaker"] or "The narrator"} says'+(" (only heard, not seen)" if l["off"] or not l["speaker"] else "")+(f' ({l["how"]})' if l["how"] else "")+f': "{l["narration"]}"' for l in s["lines"]]
    return f"{n}. "+" | ".join([x for x in (s["seen"],*says) if x]+[f"{name}: {s[k]}" for k,name in (("text","Written on the picture"),("sound","Sound"),("music","Music")) if s[k]])
def plan_script(shots, ad=False, known=()):
    """The scenes of a finished script (screenplay.read) -> a plan (see normalize_plan) with exactly its words. The writer only finds the pictures. None if it is unreachable.
    known: see plan_film."""
    sysmsg="You are the director of a film whose script is finished. Output ONLY valid JSON, no prose, no markdown fences."
    speakers=list(dict.fromkeys(l["speaker"] for s in shots for l in s["lines"] if l["speaker"])); plan={}; cast=[]; got={}
    for first in range(1,len(shots)+1,AT_ONCE):
        nos=range(first,min(first+AT_ONCE,len(shots)+1)); answered=False
        for _ in range(2):  # a local model now and then returns broken JSON, or forgets a shot
            if all(n in got for n in nos): break
            if plan:  # the later parts look like the first one
                begin=f'The style is decided: {plan["style"]}. Already in the cast: '+"; ".join(f'{c.get("name")}, {c.get("kind")}: {c.get("look")}' for c in cast)+". "; head=CAST.replace("one entry per character","only those who are not in the cast yet, one entry per character")
            else:
                begin="First define ONE visual style and the CAST: one entry for EACH character, creature, important object or place that appears in more than one shot. "
                head=f'"lang":"the language of the spoken words, one of: {_one(LANG_NAMES)}","title":"short title in that language, 2-5 words",{MANNER},{LOOK}'
            usr=(f"This is part of the finished script of {'an ad' if ad else 'a film'} with {len(shots)} shots. Its words are final: they are spoken as they stand, so do not write, change or translate them.\n"
                 +"\n".join(_shot(n,shots[n-1]) for n in nos)+f"\n{_chosen(known)}\nWrite the pictures for shots {nos[0]} to {nos[-1]}, one entry for each number, none left out and none joined. "
                 'What the script says is seen has to be in the "visual". Where it says nothing about the picture, find one that carries what is said. Who speaks is in the shot, from the front in a medium shot or close-up, unless they are only heard. '
                 +(f"The people who speak are {', '.join(speakers)}: use exactly these names in the cast and in every shot. " if speakers else "")+begin+"Vary the shots and angles as a real director does. "
                 f'Return a JSON object: {{{head},'
                 f'"scenes":[{{"scene":{nos[0]},{SCENE},"music_mood":"short English music style/mood",{CONTINUES}}}]}}')
            try:
                said=json.loads(re.search(r"\{.*\}",_llm_chat([{"role":"system","content":sysmsg},{"role":"user","content":usr}],as_json=True),re.S).group(0)); found=[x for x in said["scenes"] if isinstance(x,dict)]
            except Exception as e: print("planner:",repr(e)[:200]); continue
            answered=True; plan=plan or {k:str(said.get(k) or "") for k in ("lang","title","manner","style","finish")}; cast+=[c for c in said.get("cast") or [] if isinstance(c,dict)]
            for x in found:
                if str(x.get("scene")).strip().isdigit() and int(x["scene"]) in nos and str(x.get("visual") or "").strip(): got.setdefault(int(x["scene"]),x)
        if not answered: return None
    scenes=[]
    for n,s in enumerate(shots,1):
        x=got.get(n,{}); line,*replies=s["lines"] or [{}]; keep={k:x[k] for k in ("action","cast","blocking","shot","angle","light","motion","continues") if x.get(k)}
        scenes.append({**keep,"visual":x.get("visual") or s["seen"] or "The same place, a moment later","sound":x.get("sound") or s["sound"],"music_mood":x.get("music_mood") or s["music"],"text":s["text"],"seconds":s["seconds"] or 4,
            **({"continues":False} if s["cut"] else {}),**{k:line.get(k,"") for k in ("speaker","how","narration")},"replies":replies,"lips":not line.get("off")})
    plan=_with(known,{**plan,"cast":cast+[{"name":n,"kind":"person","look":n} for n in speakers],"scenes":scenes}); whom=lambda name: same_one(name,"person",plan["cast"])
    for s,raw in zip(plan["scenes"],shots):  # who is only heard is not in the picture, unless it shows them
        for c in [c for l in raw["lines"] if l["off"] and l["speaker"] and (c:=whom(l["speaker"]))]:
            if c["id"] in s["cast"] and not named(c,s["visual"],plan["cast"]) and not any(l["speaker"] and whom(l["speaker"]) is c and not l["off"] for l in raw["lines"]): s["cast"].remove(c["id"])
    return plan

def translate(lines, lang):
    """{line: the line in that language}, for captions and other words on the picture. None when the writer does not answer."""
    ask=(f"Translate these lines of a film into {lang}, as subtitles: natural and no longer than the original. The names of people, products and companies stay as they are. "
         f"Return a JSON object with the same keys: {json.dumps(dict(enumerate(lines)),ensure_ascii=False)}")
    for _ in range(2):
        try:
            got=json.loads(re.search(r"\{.*\}",_llm_chat([{"role":"system","content":"You translate film subtitles. Output ONLY valid JSON."},{"role":"user","content":ask}],as_json=True),re.S).group(0))
            return {x:got[str(i)].strip() for i,x in enumerate(lines)}
        except Exception as e: print("translate:", repr(e)[:200])

def dub(lines, lang, shorter=False):
    """Lines of a video, [(speaker, text, most letters it may have)], in another language, to be spoken in the time they had; or in the same
    language in fewer words. A list as long as lines."""
    ask=((f"These {lang} lines take too long to say. Say each in fewer words, in {lang}: keep what matters, leave out the rest." if shorter else
          f"Translate what is said in a video into {lang}, to be spoken by the same people in the same time. Say everything that is said, as somebody would say it in {lang}, and choose words that fit what they talk about. Every name, number and fact stays exactly the same. Write numbers and abbreviations as words.")+
         " most_letters is the room a line has, spaces counted: stay below it. The lines follow each other and belong together. "
         "Return a JSON object with the same keys, and the new text as the value: {\"0\": \"...\"}. The lines: "+json.dumps({i:{"speaker":w,"text":t,"most_letters":n} for i,(w,t,n) in enumerate(lines)},ensure_ascii=False))
    for _ in range(2):
        try:
            got=json.loads(re.search(r"\{.*\}",_llm_chat([{"role":"system","content":"You write the lines of dubbed videos. Output ONLY valid JSON."},{"role":"user","content":ask}],as_json=True),re.S).group(0))
            out=[" ".join((x["text"] if isinstance(x:=got[str(i)],dict) else x).split()) for i in range(len(lines))]  # it sometimes answers in the shape it was asked in
            if all(out): return out
        except Exception as e: print("dub:", repr(e)[:200])
    raise RuntimeError("The writer did not answer. Is Ollama running? Nothing is lost.")

def poster(brief, lang=SAME, pages=1):
    """The words of a poster for something and what its picture shows -> {head,text,call,small,picture,pages}. pages: how many pictures the post has; what stands on those after the first is in pages: [{head,text,call}]."""
    ask=(f"Write a poster or a post for this: {brief}\n"+
         (f"It is a post of {pages} pictures that people swipe through. The poster is the first one: its headline makes them want to see the next, and its call is empty. pages are the other {pages-1} in their order. Each says one thing of its own that the first one promised; none repeats another.\n" if pages>1 else "")+
         'Return a JSON object: {"head":"the headline, 2-6 words, the one thing somebody walking past should keep","text":"one sentence with the reason to care, at most 16 words","call":"what to do now, 2-4 words, or empty","small":"place, date or terms, only when they are given above, else empty",'
         '"picture":"in English: one strong picture for it with ONE clear main subject and a calm background, as a photographer would describe it, 15-35 words, without any writing in it"'+
         (',"pages":[{"head":"2-7 words","text":"one or two short sentences, at most 30 words","call":"empty; only on the last one what to do now, 2-4 words"}]' if pages>1 else "")+'}\n'
         f"head, text, call and small are in {lang}, written as people really speak it. Never invent a date, a price, an address, a name or a promise.")
    words=lambda x,*keys: {k:" ".join(str(x.get(k) or "").split()) for k in keys}
    for last in (False,True):
        try:
            got=json.loads(re.search(r"\{.*\}",_llm_chat([{"role":"system","content":"You are a copywriter at a good advertising agency. Output ONLY valid JSON."},{"role":"user","content":ask}],as_json=True),re.S).group(0))
            out=words(got,"head","text","call","small","picture"); more=got.get("pages") if pages>1 else None
            out["pages"]=[p for x in (more if isinstance(more,list) else []) if isinstance(x,dict) and ((p:=words(x,"head","text","call"))["head"] or p["text"])][:pages-1]
            if out["head"] and out["picture"] and (len(out["pages"])==pages-1 or last and out["pages"]): return out  # one picture less is better than none
        except Exception as e: print("poster:", repr(e)[:200])
    raise RuntimeError("The writer did not answer. Is Ollama running? You can also write the words yourself and choose your own picture.")

def sorted_out(look, kind, fields):
    """One text about somebody or something as {field: words}, of which nothing is lost or made up. The last field takes what fits nowhere else."""
    ask=(f"Sort this description of a {kind} into the fields {', '.join(fields)}. Use only words of the description, in its own language. Leave a field out when the description does not say it. {fields[0]} is a noun with what belongs to it, such as {'old fisherman' if fields[0]=='who' else 'brass lamp'}. "
         f"Everything it says stands in exactly one field; what fits no other goes to {fields[-1]}. Output ONLY JSON: {{\"field\": \"words\"}}.\n\n{look}")
    for _ in range(2):
        try:
            got=json.loads(re.search(r"\{.*\}",_llm_chat([{"role":"system","content":"You sort descriptions into fields. Output ONLY valid JSON."},{"role":"user","content":ask}],as_json=True),re.S).group(0))
            if out:={k:v for k in fields if (v:=", ".join(map(str,x)) if isinstance(x:=got.get(k),list) else str(x or "").strip())}:
                bag={k:set(re.findall(r"\w+",v.casefold())) for k,v in out.items()}  # "short white beard" is no height: what stands in another field already is made up. Only who or what it is always stays
                return {k:v for n,(k,v) in enumerate(out.items()) if k==fields[0] or not any(bag[k]<bag[o] or bag[k]==bag[o] and m<n for m,o in enumerate(out) if o!=k)}
        except Exception as e: print("sorted_out:", repr(e)[:200])
    raise RuntimeError("The writer did not answer. Is Ollama running? You can also fill in the fields yourself.")

SEEN = {"place":("light, state, view","light: the time of day and the light. state: the weather and what has happened to the place, such as wet ground, broken windows, decorated for a feast. view: only when another side or part of it is wanted, which one"),
    "object":("state, view","state: what has happened to it, such as broken, dirty, wrapped. view: only when it is seen from another side or opened, such as seen from behind")}
def look_change(words, who="person", kind="person"):
    """What a user says is different about somebody (or a place: light, state, view; or a thing: state, view) -> ({hair, build, clothes, state, age}, how they speak now), in English and as things that can be seen; None when the writer does not answer."""
    ask=(f"A picture model draws the same {who} again, but: {words}\nSay what is to be seen, in English, in these fields: hair, build, clothes, state, age. Leave out what does not change, and never describe the face itself. "
         "build: name the parts, such as round full cheeks, double chin, broad waist. state: illness, tiredness or a wound shown by the skin, the eyes and the hair, such as pale skin, dark circles under the eyes, sweaty forehead; never a red nose. "
         "age: the age and its signs, such as at 50, first grey hairs, fine lines round the eyes. how: how the voice sounds then, in at most five words of the language of the user, or empty when it stays the same. "
         "Output ONLY JSON: {\"hair\":\"\",\"build\":\"\",\"clothes\":\"\",\"state\":\"\",\"age\":\"\",\"how\":\"\"}")
    if kind!="person":
        names,told=SEEN[kind]; ask=f"A picture model draws the same {who} again, but: {words}\nSay what is to be seen, in English, in these fields: {names}. Leave out what does not change. {told}. Output ONLY JSON: "+json.dumps(dict.fromkeys(names.split(", "),""))
    try:
        got=json.loads(re.search(r"\{.*\}",_llm_chat([{"role":"system","content":f"You describe pictures of {'people' if kind=='person' else 'places and things'}. Output ONLY valid JSON."},{"role":"user","content":ask}],as_json=True),re.S).group(0))
        say=lambda k: v if (v:=" ".join(str(got.get(k) or "").split()))[:200] and not NO_MOOD.fullmatch(v) else ""
        out={k:v[:200] for k in (("hair","build","clothes","state","age") if kind=="person" else SEEN[kind][0].split(", ")) if (v:=say(k))}; return (out,say("how")[:120]) if out else None
    except Exception as e: print("look_change:", repr(e)[:200])

def in_english(words):
    """A description of a voice, of how somebody speaks, of sounds or of a change to a video, in English. None when the writer does not answer."""
    try: return " ".join(_llm_chat([{"role":"system","content":"You translate short descriptions of a voice, of a way to speak, of sounds or of a change to a video into plain English. Keep the meaning and names like image 1, and add nothing. Output ONLY the translation, in lower case."},{"role":"user","content":words}],timeout=120).split()).strip(' ."“”')[:600] or None
    except Exception as e: print("in_english:", repr(e)[:200])

def names_in(names, text): return [n for n in names if re.search(rf"(?<!\w){re.escape(n)}(?!\w)",text)]
def seen_in_english(texts, names):
    """{text: the same in English} of descriptions that pictures are drawn from. names: of the cast, which stay. What the writer did not answer, or lost a name of, is not in it."""
    out={}
    for _ in range(2):
        left=[x for x in texts if x not in out]
        if not left: break
        ask=("Put these descriptions of pictures into plain English for a model that draws them. Keep every person, thing, pose, action, number and colour, name things by their usual English word, and add nothing. What is English already stays word for word. "
             +(f"These are names of people, places and things. They stay exactly as they are written here, also when they mean something: {json.dumps(names,ensure_ascii=False)}. " if names else "")
             +f"Return a JSON object with the same keys: {json.dumps(dict(enumerate(left)),ensure_ascii=False)}")
        try: got=json.loads(re.search(r"\{.*\}",_llm_chat([{"role":"system","content":"You translate descriptions of pictures into English. Output ONLY valid JSON."},{"role":"user","content":ask}],timeout=300,as_json=True),re.S).group(0))
        except OSError as e: print("seen_in_english:", repr(e)[:200]); break  # nobody is there
        except Exception as e: print("seen_in_english:", repr(e)[:200]); continue
        for i,x in enumerate(left):
            if isinstance(y:=got.get(str(i)),str) and (y:=" ".join(y.split()).strip(" .,")) and all(n in y for n in names_in(names,x)): out[x]=y[:4000]
    return out

def voice_for(name, look, line):
    """How the voice of somebody in a film sounds, in English: "male, elderly, deep and hoarse". Empty when the writer does not answer."""
    try: return " ".join(_llm_chat([{"role":"system","content":"You cast voices for a film. Say how the voice of this character sounds: male or female, then child, teenager, young adult, middle-aged or elderly, then two or three words that fit them. When nothing says the sex, decide by the name. Output ONLY that, in English, in lower case, such as: male, elderly, deep and hoarse"},
        {"role":"user","content":f"Name: {name}\nLook: {look}\nSays: {line}"}],timeout=120).split()).strip(" .\"")[:120]
    except Exception as e: print("voice_for:", repr(e)[:200]); return ""

def pick_model(hint, candidates):
    """Pick the best image model for the given style/brief from candidates. The writer chooses only when several are equally good (draw.best)."""
    cands=draw.best([c for c in (candidates or []) if c])
    if not cands: raise RuntimeError("No picture model is installed yet. Download one on the Models page.")
    if len(cands)==1: return cands[0]
    try:
        c=_llm_chat([{"role":"system","content":"You choose the best text-to-image model for a style. Reply with ONLY the exact model name from the list, nothing else."},
                     {"role":"user","content":f"Style/brief: {hint}\nAvailable models: {cands}\nWhich one best fits this style? Reply only the name."}], timeout=120)
        name=c.strip().strip('"').splitlines()[0].strip()
        return name if name in cands else cands[0]
    except Exception:
        return cands[0]

def plan_ad(brief, n_scenes, lang="English", cta="", dialogue=False, seen=(), known=()):
    """Product/brief -> {style, scenes} tuned for a short commercial. Same shape as plan_film (reuses the render pipeline).
    Scene 1 is a hook; the last scene delivers the call to action."""
    sysmsg="You are a creative director for short video ads. Output ONLY valid JSON, no prose, no markdown fences."
    cta_txt=f' The call to action is: "{cta}".' if cta.strip() else ""
    usr=(f"Product / brief: {brief or NO_WORDS}\nCreate a punchy {n_scenes}-scene commercial. {_pictures(seen)}{_chosen(known)}"
         f"Scene 1 must be a strong hook; the final scene delivers the call to action.{cta_txt} "
         "Keep it energetic and product-focused, short beats. "
         "First define ONE visual style and the CAST: the product, and every person or place that appears in more than one scene. "
         f'Return a JSON object: {{"lang":"the language of the brief, one of: {_one(LANG_NAMES)}","story":"the brief retold in English, 1-3 sentences","title":"short ad title in {lang}, 2-5 words",{MANNER},{LOOK},'
         f'"scenes":[{{{SCENE},'
         f'"seconds":3,{_line(dialogue,"punchy voiceover for this scene in "+lang+", 4-9 words, never repeating an earlier line",lang)},"music_mood":"short English music style/mood",{CONTINUES}}}]}}')
    return _plan(sysmsg, usr, seen, known)
