"""Slate Studio — workflows the user made in ComfyUI, as simple forms: reading the file, which of its settings become fields, and filling them in.
A workflow is what ComfyUI exports for programs: {node: {class_type, inputs, _meta}}, where an input is a value or a link [node, output].
Each is a file of its own, DATA/flows/<id>.json. What a node knows about its settings is asked of ComfyUI every time, as models come and go."""
import copy, json, random, re, struct, threading, time, uuid
from urllib.parse import quote
import config, models, trash, pipeline as P

MOST=2000; BIG=20*2**20  # nodes; bytes of a file
EXPORT="In ComfyUI open the workflow, choose File → Export Workflow (API), and bring the file it saves."
UPLOADS={"image_upload":"picture","video_upload":"video","audio_upload":"sound","file_upload":"model"}
MAKES={"IMAGE":"image","VIDEO":"video","AUDIO":"audio","MESH":"model","FILE_3D_GLB":"model"}  # what goes into a node that saves -> what comes out
NAMES={"text":"Description","ckpt_name":"Model","unet_name":"Model","clip_name":"Text encoder","vae_name":"VAE","lora_name":"Style add-on (LoRA)","cfg":"How closely it follows the words (CFG)","denoise":"How much changes","fps":"Pictures per second","frame_rate":"Pictures per second","batch_size":"How many at once"}
FIRST={"width","height","length","duration","seconds","fps","frame_rate","aspect_ratio","megapixels"}  # these stand at the top of the form
lock=threading.RLock()

# ================= THE FILE =================
def in_png(raw):
    """The workflow that ComfyUI writes into its pictures, or None."""
    at=8
    while at+8<=len(raw):
        n,kind=struct.unpack(">I4s",raw[at:at+8]); key,_,rest=raw[at+8:at+8+n].partition(b"\0"); at+=12+n
        if kind==b"tEXt" and key==b"prompt": return rest

def read(raw):
    """An exported workflow, or a picture made with it -> its graph with nothing but what is needed."""
    if len(raw)>BIG: raise ValueError("This file is too large for a workflow.")
    png=raw.startswith(b"\x89PNG"); raw=in_png(raw) if png else raw
    if not raw: raise ValueError("There is no workflow in this picture. "+EXPORT)
    try: d=json.loads(raw.decode("utf-8-sig"))
    except (ValueError,RecursionError): raise ValueError("This file is not a workflow. "+EXPORT)
    if isinstance(d,dict) and isinstance(d.get("prompt"),dict): d=d["prompt"]  # as it is sent to ComfyUI
    if isinstance(d,dict) and isinstance(d.get("nodes"),list): raise ValueError("This is a workflow for the editor of ComfyUI, not for other programs. "+EXPORT)
    if not isinstance(d,dict) or not d or not all(isinstance(n,dict) and isinstance(n.get("class_type"),str) and isinstance(n.get("inputs"),dict) and re.fullmatch(r"[\w:-]{1,80}",k) for k,n in d.items()):
        raise ValueError("This file is not a workflow. "+EXPORT)
    if len(d)>MOST: raise ValueError(f"A workflow may have up to {MOST} nodes.")
    title=lambda n: str(m.get("title") or "")[:120] if isinstance(m:=n.get("_meta"),dict) else ""
    return {k:{"class_type":n["class_type"],"inputs":n["inputs"],"_meta":{"title":title(n)}} for k,n in d.items()}

# ================= WHAT COMFYUI KNOWS ABOUT IT =================
def ask(kind): return P.jget(config.COMFY+"/object_info/"+quote(kind,safe="")).get(kind)

def specs(graph):
    """What ComfyUI says about the nodes -> {class: its description}. Refuses what cannot run here."""
    said={k:ask(k) for k in sorted({n["class_type"] for n in graph.values()})}
    if gone:=[k for k,s in said.items() if not s]:
        raise ValueError(f"This workflow uses {'nodes' if len(gone)>1 else 'a node'} that this ComfyUI does not have: {', '.join(gone[:6])}. Slate Studio runs ComfyUI without add-ons (custom nodes), so use the nodes that come with it.")
    if paid:=[s.get("display_name") or k for k,s in said.items() if s.get("api_node")]:
        raise ValueError(f"“{paid[0]}” sends your work to a paid service on the internet. Slate Studio only runs what stays on this computer.")
    inside(graph,said); return said

def inputs(spec): return {k:v for part in ("required","optional") for k,v in ((spec.get("input") or {}).get(part) or {}).items()}

def told(spec, name, values):
    """What a node says about one of its settings -> (type, details), or None. A dot leads to a setting that belongs to a choice: format.quality."""
    group=inputs(spec); path=""; got=None
    for part in name.split("."):
        path=f"{path}.{part}" if path else part; s=group.get(part)
        if not isinstance(s,list) or not s: return None
        more=s[1] if len(s)>1 and isinstance(s[1],dict) else {}; got=("COMBO",{**more,"options":s[0]}) if isinstance(s[0],list) else (s[0],more)
        chosen=next((o for o in got[1].get("options") or [] if isinstance(o,dict) and o.get("key")==values.get(path)),{}); group=inputs({"input":chosen.get("inputs")})
    return got

PLACE=re.compile(r"(^|[_.])(folder|path|dir|directory|file|filename|filepath)(_|$)",re.I); AWAY=re.compile(r"[\\/~]|[A-Za-z]:|(.*[\\/])?\.\.([\\/]|$)",re.S)
def inside(graph, said):
    """A workflow is a stranger's file: refuses a field that leads out of ComfyUI's own folders, and one that gets its place from another node, where nobody can see it."""
    for n in graph.values():
        for name,v in n["inputs"].items():
            if name=="filename_prefix" or not (t:=told(said[n["class_type"]],name,n["inputs"])): continue  # that one is always our own, see fill
            if not (any(t[1].get(u) for u in UPLOADS) or t[0] in ("STRING","COMBO") and PLACE.search(name)): continue
            if isinstance(v,list) or isinstance(v,str) and AWAY.match(v): raise ValueError(f"The field “{name}” of “{said[n['class_type']].get('display_name') or n['class_type']}” leads to a place outside ComfyUI's own folders, or may do so. Slate Studio does not run such a workflow.")

SHOWS={"PreviewImage":("SaveImage","images","image"),"PreviewAudio":("SaveAudio","audio","audio")}  # what only shows its result -> what saves it, from which input, and what that is
def saved(kind, spec):
    """What a node of this class saves that Slate Studio can show, as a set."""
    has=inputs(spec)
    if not spec.get("output_node") or "filename_prefix" not in has: return set()
    return {"video" if "WEBM" in kind else MAKES[t] for v in has.values() if isinstance(v[0],str) for t in v[0].split(",") if t in MAKES}

def makes(graph, said):
    """What a run makes: image, video, audio, model. What is only shown counts when nothing is saved."""
    kinds={n["class_type"] for n in graph.values()}
    if out:=set().union(*(saved(k,said[k]) for k in kinds)) or {SHOWS[k][2] for k in kinds if k in SHOWS}: return sorted(out)
    raise ValueError("This workflow does not save a picture, a video, a sound or a 3D model. Give it a node such as Save Image.")

# ================= THE FORM =================
def link(graph, v): return isinstance(v,list) and len(v)==2 and isinstance(v[0],str) and v[0] in graph

def reached(graph, what):
    """Every node whose result ends up in an input called like this (positive or negative)."""
    seen=set(); todo=[v[0] for n in graph.values() for k,v in n["inputs"].items() if what in k.lower() and link(graph,v)]
    while todo:
        if (k:=todo.pop()) in seen: continue
        seen.add(k); todo+=[v[0] for i,v in graph[k]["inputs"].items() if link(graph,v) and i not in ("positive","negative")]
    return seen

def fields(graph, said):
    """The settings of a workflow as fields of a form, the most important first (main)."""
    avoid=reached(graph,"negative")-reached(graph,"positive"); feeds={v[0]:(n["class_type"],i) for n in graph.values() for i,v in n["inputs"].items() if link(graph,v)}; out=[]
    for id,n in graph.items():
        spec=said[n["class_type"]]; own=n["_meta"]["title"]; node=own or spec.get("display_name") or n["class_type"]; named=bool(own) and own not in (spec.get("display_name"),n["class_type"])
        for name,value in n["inputs"].items():
            if name=="filename_prefix" or not isinstance(value,(str,int,float,bool)) or not (t:=told(spec,name,n["inputs"])) or t[1].get("hidden"): continue
            kind,more=t; role=name.rsplit(".",1)[-1]; giver=role=="value" and list(n["inputs"])==["value"]  # a node that is there to hold one value; what it is for shows where it goes
            if giver: role=feeds.get(id,("",role))[1].rsplit(".",1)[-1]
            f={"key":f"{id}.{name}","node":node,"label":node if giver and named else NAMES.get(role) or role.replace("_"," ").capitalize(),"value":value,"about":str(more.get("tooltip") or "")[:300]}; low=role.lower()
            if kind=="COMBO" and (up:=next((u for u in UPLOADS if more.get(u)),None)): f|={"kind":UPLOADS[up],"value":None,"label":own if named else {"picture":"Your picture","video":"Your video","sound":"Your sound","model":"Your 3D model"}[UPLOADS[up]]}
            elif kind=="COMBO":
                f|={"kind":"choice","options":[o for o in more.get("options") or [] if isinstance(o,(str,int,float))]}
                if value not in f["options"]: f["missing"]=True
            elif kind=="INT" and low.endswith("seed"): f|={"kind":"seed","label":"Seed"}
            elif kind in ("INT","FLOAT") and not isinstance(value,(str,bool)): f|={"kind":"number","whole":kind=="INT",**{k:more[k] for k in ("min","max","step") if isinstance(more.get(k),(int,float)) and abs(more[k])<2**53}}
            elif kind=="BOOLEAN": f|={"kind":"switch","value":bool(value)}
            elif kind=="COLOR" and re.fullmatch("#[0-9a-fA-F]{6}",str(value)): f|={"kind":"colour"}
            elif kind=="STRING":
                f|={"kind":"words" if more.get("multiline") or len(str(value))>60 else "text","value":str(value)}
                if id in avoid or "negative" in low: f["label"]="What it should avoid"
                elif named and role=="text": f["label"]=own
            else: continue
            up=f["kind"] in UPLOADS.values(); shy=f["label"]=="What it should avoid"
            f["rank"]=0 if f.get("missing") else 1 if f["kind"]=="words" and not shy else 2 if up else 3 if shy else 4 if giver or low in FIRST else 9; f["main"]=f["rank"]<9 and f["kind"]!="seed"; out.append(f)
    out.sort(key=lambda f:f["rank"])
    twice=[f["label"] for f in out if f["main"]]
    for f in out:
        del f["rank"]
        if f["main"] and twice.count(f["label"])>1 and f["node"]!=f["label"]: f["label"]+=f" ({f['node']})"
    return out

def fitting(f, v):
    """A value from outside, as the field wants it."""
    k=f["kind"]; bad=ValueError(f"{f['label']}: “{str(v)[:60]}” does not fit here.")
    if k in ("words","text"):
        if not isinstance(v,str): raise bad
        return v[:20000]
    if k=="switch":
        if not isinstance(v,bool): raise bad
        return v
    if k=="colour":
        if not re.fullmatch("#[0-9a-fA-F]{6}",str(v)): raise bad
        return v
    if k=="choice":
        for o in f["options"]:
            if str(o)==str(v): return o
        raise ValueError(f"{f['label']}: “{str(v)[:120]}” is not on this computer. Choose another one, or download it on the Models page." if f.get("missing") else str(bad))
    if isinstance(v,bool): raise bad
    try: x=v if isinstance(v,int) else float(v); whole=k=="seed" or f["whole"]; x=int(x) if whole else float(x)
    except (TypeError,ValueError,OverflowError): raise bad
    if x!=x or abs(x)==float("inf"): raise bad
    return max(0,min(2**53-1,x)) if k=="seed" else max(f.get("min",x),min(f.get("max",x),x))

def fill(graph, said, given, files):
    """The workflow with what the form says -> (graph, the values used). given: {key: value}; files: {key: a name in ComfyUI's input folder}. An empty seed is a new one."""
    graph=copy.deepcopy(graph); form=fields(graph,said); used={}; mark=f"slate_flow{uuid.uuid4().hex[:6]}"  # new every time: for a name it knows ComfyUI would answer with the files of the last run, which are gone
    if strange:=(set(given)|set(files))-{f["key"] for f in form}: raise ValueError(f"This workflow has no setting “{sorted(strange)[0][:80]}”.")
    for f in form:
        key=f["key"]; id,name=key.split(".",1); up=f["kind"] in UPLOADS.values(); v=given.get(key)
        if up:
            if key not in files: raise ValueError(f"{f['label']}: choose a file.")
            graph[id]["inputs"][name]=files[key]; continue
        if key in files or key in given and v is None and f["kind"]!="seed": raise ValueError(f"{f['label']}: this does not fit here.")
        if f["kind"]=="seed" and v in (None,""): v=random.randrange(2**32)
        elif v=="" and f["kind"]=="number" or key not in given: v=f["value"]
        graph[id]["inputs"][name]=used[key]=fitting(f,v)
    inside(graph,said); saves=any(saved(k,s) for k,s in said.items())
    for n in graph.values():
        if not saves and n["class_type"] in SHOWS: n["class_type"],what,_=SHOWS[n["class_type"]]; n["inputs"]={what:n["inputs"].get(what),"filename_prefix":mark}
        elif "filename_prefix" in inputs(said.get(n["class_type"],{})): n["inputs"]["filename_prefix"]=mark
    return graph,used

# ================= KEEPING THEM =================
def home(id):
    if not re.fullmatch("[0-9a-f]{12}",id): raise KeyError(id)
    return config.DATA/"flows"/f"{id}.json"
KNOWN=("id","name","at","makes","graph")
def write(d):
    f=home(d["id"]); f.parent.mkdir(parents=True,exist_ok=True); config.put(f,json.dumps(d).encode())
def get(id):
    try: return config.read_note(home(id),*KNOWN)
    except (OSError,ValueError): raise KeyError(id)
def entries():
    """All of them by name, without their graphs."""
    out=[]
    for f in (config.DATA/"flows").glob("*.json"):
        try: d=get(f.stem); out.append({k:d[k] for k in ("id","name","at","makes")})
        except KeyError: print("flows: cannot read",f)
    return sorted(out,key=lambda d:d["name"].casefold())
def called(name):
    if not (name:=" ".join(name.split())[:60]): raise ValueError("Give it a name.")
    return name

def add(raw, name):
    graph=read(raw); d={"id":uuid.uuid4().hex[:12],"name":called(name),"at":time.time(),"makes":makes(graph,specs(graph)),"graph":graph}; write(d); return d["id"]
def titled(form):
    """Gives every choice between model files "names": {file: how people know it}. A file that nobody knows, or that shares its name with another one, keeps its own."""
    known={p.rsplit("/",1)[-1]:s["name"] for s in models.MODEL_SETS for _,p,folder,_ in s["files"] if folder in models.MAIN}
    known|={k.split("/",1)[1]:i["name"] for k,i in models.stored("models.json").items() if "/" in k and isinstance(i,dict) and i.get("name")}
    for f in form:
        if f["kind"]!="choice": continue
        names={o:known.get(p:=o.replace("\\","/")) or known.get(p.rsplit("/",1)[-1]) for o in f["options"] if isinstance(o,str)}; all_=list(names.values())
        if names:={o:n for o,n in names.items() if n and all_.count(n)==1}: f["names"]=names
    return form
def show(id): d=get(id); return {**{k:d[k] for k in ("id","name","makes")},"fields":titled(fields(d["graph"],specs(d["graph"])))}
def rename(id, name):
    with lock: write({**get(id),"name":called(name)})
def delete(id):
    """To "Recently deleted"."""
    with lock:
        try: trash.hold(id,"flow.json",get(id))
        except KeyError: return True
        home(id).unlink(missing_ok=True)
    return True
def restore(id):
    with lock:
        if home(id).exists(): raise ValueError("It is here already.")
        write(trash.held(id,"flow.json")); trash.drop(id)
    return True
