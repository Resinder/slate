"""Slate Studio — rig: a workflow of the user (flow.py) as a picture or video model: which of its fields are the words, the first picture, the size and the length, and a trial run
that measures what comes out. What the user chose and what the trial showed is kept in the workflow's own file, as "use":
{as: picture or video, at: {role: key of a field}, base: what its model is called, when it takes add-ons, values: the rest of the form, tried: what the trial showed}. Without "tried" (from a backup) it does not count."""
import functools, math, re, time
from collections import deque
import config, draw, families, flow, models, pipeline as P, suits

AS={"picture":"image","video":"video"}  # what it is used for -> what it has to make
ROLES={"picture":("words","width","height","addon"),"video":("words","first","last","width","height","length")}
NEEDS={"picture":("words",),"video":("words","first")}
KINDS={"words":("words","text"),"first":("picture",),"last":("picture",),"width":("number",),"height":("number",),"length":("number",),"addon":("choice",)}
CALLED={"words":"the words","first":"the first picture","last":"the last picture","width":"the width","height":"the height","length":"the length","addon":"the style add-on"}
LENGTH=re.compile(r"length|num_?frames|frames(_number)?|video_length|duration|seconds",re.I); SECONDS=re.compile(r"duration|second",re.I)

NOWORDS=re.compile(r"expression|sigmas|find|delimiter|regex\w*|pattern",re.I); ORDERS=re.compile(r"system.?prompt|^\W*you are ",re.I)  # text that is a formula or a pattern; orders for a language model inside the workflow

# ================= WHAT IS WHAT =================
def source(graph, id, name):
    """The key of the field that an input gets its value from: its own, or that of the node that is there to hold one value."""
    v=graph[id]["inputs"].get(name)
    if not flow.link(graph,v): return f"{id}.{name}"
    return f"{v[0]}.value" if list(graph[v[0]]["inputs"])==["value"] else ""

def behind(graph, ends):
    """The nodes that lead to these, the nearest first."""
    seen={}; todo=deque(ends)
    while todo:
        if (k:=todo.popleft()) in seen: continue
        seen[k]=1; todo.extend(v[0] for v in graph[k]["inputs"].values() if flow.link(graph,v))
    return list(seen)

def goes(graph, id):
    """What a picture is for, by the names of the inputs it reaches, also through nodes that only change it: "last", "first" or ""."""
    todo=[id]; seen=set(); names=[]
    while todo:
        if (k:=todo.pop()) in seen: continue
        seen.add(k)
        for n,x in graph.items():
            for name,v in x["inputs"].items():
                if not (flow.link(graph,v) and v[0]==k): continue
                if re.fullmatch(r"(input_)?(image|images|pixels|input|value)\d*",name.rsplit(".",1)[-1],re.I): todo.append(n)
                else: names.append(name.lower())
    return next((role for role,rx in (("last",r"(^|_|\.)(end|last)(_|$)"),("first",r"(^|_|\.)(start|first)(_|$)")) if any(re.search(rx,n) for n in names)),"")

def sizes(graph, form):
    """[(key of the width, key of the height)] of every node that has both, those on the way to the sampler's latent and near the end first."""
    drawn=flow.reached(graph,"latent"); order=behind(graph,[k for k,n in graph.items() if "filename_prefix" in n["inputs"] or n["class_type"] in flow.SHOWS]); out=[]
    for k in sorted(order,key=lambda k: k not in drawn):  # sorted keeps the order otherwise
        for w in [n for n in graph[k]["inputs"] if n.rsplit(".",1)[-1]=="width" and n[:-5]+"height" in graph[k]["inputs"]]:  # also "resize_type.width", a part of a choice
            pair=source(graph,k,w),source(graph,k,w[:-5]+"height")
            if pair[0]!=pair[1] and all(form.get(x,{}).get("kind")=="number" for x in pair) and pair not in out: out.append(pair)
    return out

def lengths(graph, form):
    """{key of a field that says how long the video gets: is it in seconds}, those near the end first."""
    drawn=flow.reached(graph,"latent"); out={}
    for k in sorted(behind(graph,list(graph)[::-1]),key=lambda k: k not in drawn):
        for name in graph[k]["inputs"]:
            key=source(graph,k,name)
            if k in drawn and LENGTH.fullmatch(name.rsplit(".",1)[-1]) and form.get(key,{}).get("kind")=="number": out.setdefault(key,bool(SECONDS.search(name)))
    for key,f in form.items():  # a number that somebody named so, and that goes through some arithmetic first
        if f["kind"]=="number" and key.endswith(".value") and LENGTH.search(f["label"]): out.setdefault(key,bool(SECONDS.search(f["label"])))
    return dict(sorted(out.items(),key=lambda x: not x[1]))  # seconds, where there are any: frames are often made from them

def loaders(graph, said, form):
    """The keys of the fields where a node takes a style add-on for a model that comes in and goes out again, the one nearest the end first."""
    out=[]; plug=lambda k: (said[graph[k]["class_type"]].get("output") or [""])[0]=="MODEL"
    for k in behind(graph,[k for k,n in graph.items() if "filename_prefix" in n["inputs"] or n["class_type"] in flow.SHOWS]):
        i=graph[k]["inputs"]
        if flow.link(graph,i.get("model")) and "strength_model" in i and form.get(f"{k}.lora_name",{}).get("kind")=="choice" and plug(k): out.append(f"{k}.lora_name")
    return out

def find(graph, said):
    """{as: {role: key}}: what the fields of a workflow seem to be, for each use that what it makes allows."""
    form={f["key"]:f for f in flow.fields(graph,said)}; at={}; made=flow.makes(graph,said)
    says=[k for k,f in form.items() if f["kind"] in KINDS["words"] and f["label"]!="What it should avoid" and not NOWORDS.fullmatch(k.rsplit(".",1)[-1])]; says.sort(key=lambda k: bool(ORDERS.search(form[k]["label"]) or ORDERS.search(str(form[k]["value"])))); good=flow.reached(graph,"positive")|flow.reached(graph,"conditioning")
    if words:=[k for k in says if k.split(".",1)[0] in good and (form[k]["kind"]=="words" or k.endswith(".value"))] or [k for k in says if form[k]["kind"]=="words"]: at["words"]=words[0]
    pics={k:goes(graph,k.split(".",1)[0]) for k,f in form.items() if f["kind"]=="picture"}
    if first:=[k for k,r in pics.items() if r=="first"] or [k for k,r in pics.items() if r!="last"]: at["first"]=first[0]
    if last:=[k for k,r in pics.items() if r=="last"]: at["last"]=last[0]
    if pair:=sizes(graph,form): at["width"],at["height"]=pair[0]
    if long:=lengths(graph,form): at["length"]=next(iter(long))
    if adds:=loaders(graph,said,form): at["addon"]=adds[0]
    return {u:{r:at[r] for r in ROLES[u] if r in at} for u,what in AS.items() if what in made}

def checked(graph, said, as_, at):
    """What the user says the fields are, or ValueError."""
    if as_ not in AS: raise ValueError("unknown choice")
    form={f["key"]:f for f in flow.fields(graph,said)}
    if AS[as_] not in flow.makes(graph,said): raise ValueError(f"This workflow does not make a {as_}.")
    at={r:k for r,k in at.items() if k}
    for r,k in at.items():
        if r not in ROLES[as_] or form.get(k,{}).get("kind") not in KINDS[r]: raise ValueError("One of these fields is not in the workflow. Choose again.")
    if at.get("addon") and at["addon"] not in loaders(graph,said,form): raise ValueError("This field does not take a style add-on for the model. Choose again.")
    if lack:=[CALLED[r] for r in NEEDS[as_] if r not in at]: raise ValueError(f"Say which field takes {' and '.join(lack)}. Without that Slate Studio cannot use it as a {as_} model.")
    if ("width" in at)!=("height" in at): raise ValueError("Choose both, the width and the height, or none of them.")
    if len(set(at.values()))<len(at): raise ValueError("Every field can stand for one thing only.")
    for left in [spare(graph,said,as_,at,last=True)]+([] if needs_last(graph,said,at) else [spare(graph,said,as_,at)]):
        if away:=[form[k]["label"] for r,k in at.items() if r!="last" and k.split(".",1)[0] not in left]: raise ValueError(f"“{'”, “'.join(away)}” goes away together with a file that a film does not have. Choose another field for it, or none.")
    return at

# ================= FILLING IT IN =================
def spare(graph, said, as_, at, last=False):
    """The graph without the files that nobody gives it: what stands on them goes too, where a node can do without. last: there is a last picture this time. ValueError when nothing is left that makes what is wanted."""
    form=flow.fields(graph,said); unused={f["key"].split(".",1)[0]:f["label"] for f in form if f["kind"] in flow.UPLOADS.values() and f["key"]!=at.get("first") and not (last and f["key"]==at.get("last"))}
    graph={k:{**n,"inputs":dict(n["inputs"])} for k,n in graph.items()}; gone=list(unused)
    while gone:
        k=gone.pop(); graph.pop(k,None)
        for n,x in graph.items():
            for name in [i for i,v in x["inputs"].items() if isinstance(v,list) and len(v)==2 and v[0]==k]:
                del x["inputs"][name]
                if "." in name or name in ((said[x["class_type"]].get("input") or {}).get("required") or {}): gone.append(n)
    try: left=flow.makes(graph,said) if graph else []
    except ValueError: left=[]
    if AS[as_] not in left: raise ValueError(f"This workflow cannot run without a file for “{'”, “'.join(unused.values())}”, and a film has none for it. Take that node out in ComfyUI, then bring the workflow again.")
    return graph
def needs_last(graph, said, at):
    """Can it only go from one picture to another?"""
    try: return bool(at.get("last") and not spare(graph,said,"video",at))
    except ValueError: return True

def told(graph, said, key):
    """What the node that uses a number says about it, also when another node only holds the number."""
    id,name=key.split(".",1)
    if name=="value": id,name=next(((k,i) for k,n in graph.items() for i,v in n["inputs"].items() if flow.link(graph,v) and v[0]==id),(id,name))
    return (flow.told(said[graph[id]["class_type"]],name,graph[id]["inputs"]) or ("",{}))[1]
def stepped(n, step, own, up=False):
    """The number that a node accepts next to n: its own one and any number of steps from there (frames: 81, 85, ... or 97, 105, ...)."""
    rest=own%step; k=(n-rest)/step; return int((-(-(n-rest)//step) if up else round(k))*step+rest)
SPLIT={"clip_l","clip_g","clip_h","t5xxl","llama","text_g","text_l","bert","mt5xl"}  # one text, for several encoders of one node

def added(graph, said, at, addon):
    """The graph with one more add-on (name, strength), in a node of the same kind behind the one that the user named. Those of the workflow stay: often one of them makes it fast, and a picture without that is ruined."""
    name,weight=addon; have=addons().get(draw.plain(name)); id=at["addon"].split(".",1)[0]; new="slate_addon"; n=graph[id]; k=n["class_type"]
    can=(flow.told(said[k],"lora_name",n["inputs"]) or ("",{}))[1].get("options") or []; file=have and next((o for o in can if str(o).replace("\\","/")==have["file"]),None)  # only a name that ComfyUI itself lists
    if not file: raise ValueError(f"The style add-on “{name}” is not installed. Choose another one, or download it on the Models page.")
    graph={i:{**x,"inputs":{a:[new,v[1]] if isinstance(v,list) and len(v)==2 and v[0]==id else v for a,v in x["inputs"].items()}} for i,x in graph.items()}
    own={**n["inputs"],"lora_name":file,"model":[id,0],**{s:float(weight) for s in ("strength_model","strength_clip") if s in n["inputs"]},**({"clip":[id,1]} if "clip" in n["inputs"] else {})}
    return {**graph,new:{**n,"inputs":own}}

def filled(graph, said, use, words, files, size=None, sec=None, rate=24, addon=None):
    """The workflow as it is sent -> (graph, {width, height, length} asked for). files: {"first", "last": a name in ComfyUI's input folder}; size: (width, height) wanted, at the number of pixels the workflow has; sec: seconds, never more than its own length; rate: its frames a second, as far as somebody has seen them; addon: (name, strength) of a style add-on."""
    at=use["at"]; graph=spare(graph,said,use["as"],at,"last" in files); form={f["key"]:f for f in flow.fields(graph,said)}; asked={}
    given={k:v for k,v in use["values"].items() if k in form and form[k]["kind"]!="seed" and form[k]["kind"] not in flow.UPLOADS.values()}; now=lambda k: given.get(k,form[k]["value"])
    id,name=at["words"].split(".",1); was=now(at["words"])
    for k,f in form.items():
        if k==at["words"] or f["kind"] in KINDS["words"] and f["label"]!="What it should avoid" and was and now(k)==was or name in SPLIT and k.split(".",1)[0]==id and k.split(".",1)[1] in SPLIT: given[k]=words
    if size and "width" in at:
        pair=at["width"],at["height"]; own=[int(now(k)) for k in pair]; k=(own[0]*own[1]/(size[0]*size[1]))**.5
        want=[stepped(x*k,max(16,int(told(graph,said,key).get("step") or 1)),0) for x,key in zip(size,pair)]; asked.update(width=want[0],height=want[1])
        for two in [two for two in {pair,*sizes(graph,form)} if [int(now(x)) for x in two]==own]: given.update(zip(two,want))  # also a node that brings the first picture to this size, or plans the steps for it
    if sec and "length" in at:
        all_=lengths(graph,form); key=at["length"]; own=now(key); inseconds=all_.get(key,bool(SECONDS.search(form[key]["label"])))
        want=min(own,sec) if inseconds else min(own,stepped(sec*rate,max(1,int(told(graph,said,key).get("step") or 1)),int(own),up=True)); asked["length"]=want
        if form[key].get("whole"): want=max(1,int(want))
        for k,s in all_.items():
            if s==inseconds and now(k)==own: given[k]=want
        given[key]=want
    done=flow.fill(graph,said,given,{at[r]:f for r,f in files.items() if r in at})[0]; return added(done,said,at,addon) if addon else done,asked
def longest(graph, said, use, rate):
    """The seconds that it makes at most at once, or None when no field says that."""
    if not (key:=use["at"].get("length")): return None
    form={f["key"]:f for f in flow.fields(graph,said)}; own=float(use["values"].get(key,form[key]["value"])); seconds=lengths(graph,form).get(key,bool(SECONDS.search(form[key]["label"])))
    return own if seconds else (own-1)/rate

# ================= THE TRIAL =================
WORDS={"picture":"A woman in a yellow coat stands on the quay of a small harbour, fishing boats behind her, soft morning light","video":"The woman turns her head and smiles, the boats rock gently on the water"}
SAMPLE=config.FRONTEND/"examples"/"shots"/"wide.webp"
SHAPES=((1280,720),(1024,1024))

def like(a, b):
    """How much two pictures show the same, -1 to 1, by where they are light and dark."""
    import cv2, numpy as np
    x,y=(cv2.resize(cv2.imdecode(np.fromfile(str(f),np.uint8),cv2.IMREAD_GRAYSCALE),(32,18),interpolation=cv2.INTER_AREA).astype(float).ravel() for f in (a,b))
    return float(np.corrcoef(x,y)[0,1]) if x.std() and y.std() else 0.

def one_of(files, kind):
    """The file that counts: the last one of its kind, as a workflow may also save what it made on the way."""
    ends={"image":(".png",".jpg",".jpeg",".webp"),"video":(".mp4",".webm",".mov",".mkv")}[kind]; return next((f for f in reversed(files) if f.suffix.lower() in ends),None)

def trial(j, graph, said, use, out):
    """Make one picture, or a clip of about two seconds, and say what came out. The file goes to out, with the ending it needs. Raises when it does not work."""
    as_,at=use["as"],use["at"]; own=[next((f["value"] for f in flow.fields(graph,said) if f["key"]==at.get(k)),0) for k in ("width","height")]; own=[use["values"].get(at.get(k),v) for k,v in zip(("width","height"),own)]
    shape=next(s for s in SHAPES if not own[1] or abs(float(own[0])/float(own[1])/(s[0]/s[1])-1)>.05)  # another shape than its own: only that shows whether the size can be set
    first=out.with_name(out.name+"_first.png"); files={}
    try:
        if as_=="video":
            P.ff("-i",SAMPLE,"-vf",P.fill(*shape),"-frames:v","1",first); files["first"]=P.to_input(first,"flow")
            if needs_last(graph,said,at): files["last"]=P.to_input(first,"flow")
        send,asked=filled(graph,said,use,WORDS[as_],files,shape,2); j["step"]="Drawing a picture to try it" if as_=="picture" else "Animating a picture to try it"; P.only("flow"); t0=time.time()
        got=one_of(P.comfy_run(send,3600,every=True),AS[as_])
        if not got: raise RuntimeError(f"The workflow has run, but it made no {as_}.")
        took=time.time()-t0; j["step"]="Looking at the result"; P.check_stop(); kind,sound=P.probe(got); w,h=P.ff_size(got); r={"took":round(took,1),"size":[w,h],"shaped":abs(w/h/(shape[0]/shape[1])-1)<.08}  # sizes go in steps, so the shape is never exact
        if as_=="picture": new=out.with_suffix(".png"); P.ff("-i",got,"-frames:v","1",new)
        else:
            if kind!="video": raise RuntimeError("The workflow has run, but its video cannot be read.")
            rate=re.search(r"([\d.]+) fps",P.says(got)); fps=float(rate[1]) if rate else 24.0; n=round(P.ff_dur(got,seen=True)*fps); seen=out.with_name(out.name+"_seen.png")
            try: start=like(first,P.frame_at(got,0,seen))>.5  # shortcut: tried on made pictures only; it warns and never refuses, until real models have shown where the line is
            finally: config.rid(seen)
            r|={"fps":fps,"sec":round(n/fps,2),"sound":sound,"starts":start,"most":round(longest(graph,said,use,fps) or n/fps,2),"pair":needs_last(graph,said,at)}
            new=out.with_suffix(".mp4"); P.ff("-i",got,"-c:v","libx264","-pix_fmt","yuv420p","-vf",P.even(got)+"null","-c:a","aac",new)
        return {**r,"asked":asked,"file":new.name,"at":time.time()}
    finally: config.rid(first)

# ================= IN A FILM =================
MARK="flow:"  # a film, a scene and a form call it flow:<id of the workflow>, where others have the name of a model
@functools.lru_cache(64)
def _note(id, at): return flow.get(id)  # at: a changed file is read again
def of(model):
    """The workflow with this name, as it is kept, or None: another kind of model, or the workflow is gone."""
    id=model.removeprefix(MARK)
    try: return _note(id,flow.home(id).stat().st_mtime_ns) if model.startswith(MARK) else None
    except (OSError,KeyError,ValueError): return None
def tried(model):
    """What its trial showed, or {}."""
    return ((of(model) or {}).get("use") or {}).get("tried") or {}
# ---- style add-ons: which of them are made for the model inside a workflow. Only people and names tell: Slate Studio cannot read a model of a kind it does not know ----
MAIN=re.compile(r"(ckpt|unet|model|diffusion_model)(_name)?"); kin=lambda base: families.OF_BASE.get(base) or base  # models of one family take each other's add-ons
def base(graph):
    """What the main model of a workflow is called on Civitai, by its page or its name, or ""."""
    files=[v for k in behind(graph,list(graph)[::-1]) for i,v in graph[k]["inputs"].items() if isinstance(v,str) and MAIN.fullmatch(i)]
    return next((b for v in files if (b:=suits.base_of(models.known(v).get("base") or "",v))),"")
def addons():
    """{name: {file, base, family}} of every add-on here of which somebody knows what it is made for."""
    out={}; own=draw.all_loras()
    for _,rel,_ in draw.files("loras"):
        n=draw.plain(rel); b=models.known(rel,("loras",)).get("base") or ""
        if b:=(b or draw.usual(own[n]["family"])) if n in own else suits.base_of(b,rel): out[n]={"file":rel,"base":b,"family":own[n]["family"] if n in own else kin(b)}
    return out
def family(model):
    """The family whose add-ons a workflow takes, or "": it has no place for one, or nobody said what its model is."""
    u=(of(model) or {}).get("use") or {}; return kin(u.get("base") or "") if (u.get("at") or {}).get("addon") else ""
def takes(model, lora):
    """Does this add-on go into that workflow? One that is gone does: then ready() says so by its name."""
    f=family(model); a=addons().get(draw.plain(lora)); return bool(lora and f and (not a or a["family"]==f))
def loras():
    """pipeline.loras(), and those that only a workflow can use. only: that is so, thus Auto has no model for it."""
    out=P.loras(); fits={f for e in named() if (f:=e["family"])}; ids={l["id"] for l in out}
    for n,a in addons().items() if fits else ():
        if a["family"] in fits and n not in ids: i=models.known(n,("loras",)); out.append({"id":n,"name":i.get("name") or n,"words":i.get("words") or [],"family":a["family"],"base":a["base"],"image":(i.get("images") or [""])[0],"only":True})
    return out
def named():
    """Those that worked, for the lists of models: [{id, name, as, family}]; family: see there. Never in draw.usable() or animate.usable(): what Slate Studio chooses by itself is not among them."""
    return [{"id":m,"name":e["name"],"as":of(m)["use"]["as"],"family":family(m)} for e in flow.entries() if tried(m:=MARK+e["id"])]
def title(model): return (of(model) or {"name":"a workflow that is not here"})["name"]
def arrives(model):
    """Can it be told the picture that a clip ends with? Slate Studio's own video models can."""
    return not model.startswith(MARK) or "last" in ((of(model) or {}).get("use") or {"at":{}})["at"]
def pace(model): t=tried(model); return t.get("took",0)/max(.5,t.get("sec",0)) if t else 0  # seconds for one second of video

def ready(model, as_, lora=""):
    """(graph, what ComfyUI says about its nodes, use), or RuntimeError with what is missing, by name. Waits for ComfyUI, so only a job asks."""
    d=of(model)
    if not d: raise RuntimeError(f"The workflow that was chosen as the {as_} model is not on this computer. Choose another {as_} model.")
    use=d.get("use") or {}
    if use.get("as")!=as_ or not use.get("tried"): raise RuntimeError(f"The workflow “{d['name']}” has not been tried as a {as_} model here. Open it under Workflow and press “Try it”.")
    P.engines.ready("comfy",P.check_stop)
    try: said=flow.specs(d["graph"]); at=checked(d["graph"],said,as_,use["at"]); filled(d["graph"],said,use,"x",{k:"x.png" for k in ("first","last") if k in at},(1280,720),2,addon=(lora,.8) if lora else None)
    except ValueError as e: raise RuntimeError(f"The workflow “{d['name']}” cannot run. {e}")
    return d["graph"],said,use
def made(send, as_, model):
    if got:=one_of(P.comfy_run(send,3600,every=True),AS[as_]): return got
    raise RuntimeError(f"The workflow “{title(model)}” has run, but it made no {as_}.")

def picture(prompt, model, w, h, lora="", weight=.8):
    """A picture in the shape of w×h, as many pixels as the workflow makes -> file. An add-on that is made for another kind of model is left out."""
    lora=lora if takes(model,lora) else ""; graph,said,use=ready(model,"picture",lora); P.only(model); got=made(filled(graph,said,use,prompt+(P.trigger(lora) if lora else ""),{},(w,h),addon=(lora,weight) if lora else None)[0],"picture",model); out=got.with_name(got.stem+"_f.png")
    P.ff("-i",got,"-frames:v","1","-vf",f"crop='min(iw,ih*{w}/{h})':'min(ih,iw*{h}/{w})'",out); return out

def evened(src, w, h, fps, out):
    """A clip as the film needs it: its size and its frame rate. Pictures in between are drawn where the workflow makes fewer; without the file for that, some are shown twice."""
    rate=re.search(r"([\d.]+) fps",P.says(src)); rate=float(rate[1]) if rate else fps
    if rate<fps*.95 and ((f:=config.MODELS/"frame_interpolation"/config.SMOOTH).is_file() or P.remote.has(f)):
        up=next((k for k in range(2,6) if rate*k>=fps and rate*k%fps<.01),max(3,math.ceil(fps/rate)))
        g={"v":P.N("LoadVideo",file=P.to_input(src,"flow")),"c":P.N("GetVideoComponents",video=["v",0])}
        g|={"cv":P.N("CreateVideo",images=P.smooth(g,["c",0],up),fps=rate*up),"o":P.N("SaveVideo",video=["cv",0],filename_prefix="film_clip",format="auto",codec="auto")}; src=P.comfy_run(g,timeout=1800)
    return P.own_clip(src,w,h,out,0,fps)

def clip(prompt, sec, start, w, h, name, status, fps, end=None, before=None, model=""):
    """What pipeline.render_one_scene does, with a workflow: as many parts as its length asks for, each from the last picture of the one before. Its sound goes to name_sound.wav, when it makes any."""
    graph,said,use=ready(model,"video"); t=use["tried"]; out=config.OUTDIR/f"{name}.mp4"; heard=config.OUTDIR/f"{name}_sound.wav"; parts=[]; track=[]; done=0; config.rid(heard)
    if t.get("pair") and (not end or sec>t["most"]+.3): raise RuntimeError(f"The workflow “{title(model)}” only goes from one picture to another, in at most {t['most']:.0f} seconds. Say how the scene ends, make it shorter, or choose another video model.")
    try:
        while not parts or sec-done>.3:  # what is missing then is less than anybody sees: the last picture stays for it
            if len(parts)==60: raise RuntimeError(f"The workflow “{title(model)}” makes clips that are too short for this scene. Try it again under Workflow.")
            left=max(1,math.ceil((sec-done)/t["most"]-.05)); n=len(parts); status(f"part {n+1} of {n+left}" if n+left>1 else "")
            if n: start=P.last_frame_to_input(parts[-1],f"{name}c{n}")
            P.only(model); got=made(filled(graph,said,use,prompt if left==1 else before or prompt,{"first":start,**({"last":end} if end and left==1 and "last" in use["at"] else {})},(w,h),(sec-done)/left,t["fps"])[0],"video",model)
            parts.append(evened(got,w,h,fps,config.OUTDIR/f"{name}_c{n}.mp4")); long=P.ff_dur(parts[-1])-(1/fps if n else 0); done+=long
            if P.probe(got)[1]: track.append((P.own_sound(got,config.OUTDIR/f"{name}_c{n}.wav"),long))
            else: track.append((None,long))
        whole=P.concat_clips(parts,config.OUTDIR/f"{name}_c.mp4",fps); parts.append(whole)
        if done>sec+.5 and not end: P.ff("-i",whole,"-t",f"{sec:.3f}","-c:v","libx264","-pix_fmt","yuv420p","-preset","fast","-crf","16",out)
        else: P.own_clip(whole,w,h,out,sec,fps)
        P.build_track(track,P.ff_dur(out),heard); return out
    finally:
        for f in [*parts,*(x for x,_ in track if x)]: config.rid(f)

# ================= KEEPING IT =================
def clean(use):
    """What a backup says about it, checked; it has to be tried again, as this may be another computer. None when it is not right."""
    try:
        as_,at,values=use["as"],use["at"],use["values"]; key=lambda k: isinstance(k,str) and len(k)<200
        ok=as_ in AS and all(r in ROLES[as_] and key(k) for r,k in at.items()) and all(key(k) and isinstance(v,(str,int,float,bool)) and len(str(v))<=20000 for k,v in values.items()) and len(values)<=5000 and isinstance(b:=use.get("base",""),str) and len(b)<=60
        return {"as":as_,"at":dict(at),"values":dict(values),**({"base":b} if b else {})} if ok else None
    except (KeyError,TypeError,AttributeError): return None

def keep(id, use):
    """use: None when the workflow is only for its own page again. Returns the name of the trial's file that nobody needs any more."""
    with flow.lock:
        d=flow.get(id); old=((d.pop("use",None) or {}).get("tried") or {}).get("file"); flow.write({**d,**({"use":use} if use else {})}); return old
def shown(id):
    """What the page of the workflow shows: what was found, and what the user keeps."""
    d=flow.get(id); t=(d.get("use") or {}).get("tried")
    if t and not (config.OUTDIR/t["file"]).is_file(): t["file"]=""  # the workflow was deleted and brought back
    said=flow.specs(d["graph"]); adds=loaders(d["graph"],said,{f["key"]:f for f in flow.fields(d["graph"],said)}); own=base(d["graph"])
    # bases: what its model can be called; those of the add-ons that are here count most
    return {"found":find(d["graph"],said),"use":d.get("use"),"addons":adds,"base":own,"bases":sorted({own,*families.OF_BASE,*(a["base"] for a in addons().values()),*(b for b,_ in suits.GUESS[1:5])}-{""},key=str.lower) if adds else []}
