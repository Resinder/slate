"""Slate Studio — models: what is installed, what each file is (asked from Civitai and Hugging Face), what fits this
computer, and downloads. Knows nothing about films; web/store.py exposes it, pipeline.py asks it how to draw with a model."""
import contextlib, ctypes, hashlib, html, json, os, re, shutil, struct, subprocess, sys, threading, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote, unquote, urlencode
import remote
from awake import awake
from suits import why, FITS, GB, WHOLE, day, fit, full_size, grade, load, paid, pick, rank, stem, base_of, unused
from config import *

CIVITAI, HUGGING = "https://civitai.com", "https://huggingface.co"
SITES = {"civitai":CIVITAI, "huggingface":HUGGING}
NAMES = {"civitai":"Civitai", "huggingface":"Hugging Face"}
site_of = lambda url: next((s for s,home in SITES.items() if url.startswith(home+"/")),"")
lock = threading.RLock()  # hold it around reading and writing models.json and the download list
busy = lambda: False      # web/store.py: is a render running? Reading 40 GB files would slow it down

class Problem(Exception):
    """Something the user can act on; the message is shown as it is."""

# ---------------- files in DATA ----------------
def stored(name): return read_own(DATA/name,[] if name=="downloads.json" else {})
def store(name, value):
    DATA.mkdir(exist_ok=True); put(DATA/name,json.dumps(value).encode())
def remember(key, info):
    with lock: d=stored("models.json"); d[key]=info; store("models.json",d)
WHO = {"civitai":"/api/v1/me", "huggingface":"/api/whoami-v2"}  # who a key belongs to; 401 when nobody has it
def knows(site, key):
    """Does a site know this key? None when it does not say, for example because it cannot be reached now."""
    try: urllib.request.urlopen(urllib.request.Request(SITES[site]+WHO[site],headers={"User-Agent":"slate-studio","Authorization":"Bearer "+key}),timeout=15).close(); return True
    except urllib.error.HTTPError as e: return False if e.code==401 else None
    except OSError: return None
    except ValueError: return False  # signs that no key has
def check_keys():
    """{site: "" without a key, "works", "refused" or "saved" when the site does not say}"""
    keys=stored("keys.json")
    with ThreadPoolExecutor(2) as ex: return dict(zip(SITES,ex.map(lambda s: {True:"works",False:"refused",None:"saved"}[knows(s,keys[s])] if keys.get(s) else "",SITES)))
def set_keys(keys):
    """Save API keys ("" clears one). A wrong one is refused here, not at the first download; what waited for a key starts again."""
    keys={k:str(v).strip() for k,v in keys.items() if k in SITES}
    for site,key in keys.items():
        if key and knows(site,key) is False: raise Problem(f"{NAMES[site]} does not know this key. Copy it again.")
    with lock:
        store("keys.json",{**stored("keys.json"),**keys})
        for d in list(DOWNLOADS.values()):
            if "key" in d["error"] and keys.get(site_of(d["url"])): again(d["id"])
def has_keys(): k=stored("keys.json"); return {s:bool(k.get(s)) for s in SITES}

# ---------------- the two sites ----------------
def ask(url, headers={}, timeout=40):
    r=urllib.request.Request(url,headers={"User-Agent":"slate-studio",**headers})
    key=stored("keys.json").get(site_of(url))
    if key: r.add_unredirected_header("Authorization","Bearer "+key)  # never sent on to the file server
    return urllib.request.urlopen(r,timeout=timeout)
def fetch_json(url):
    with ask(url) as r: return json.loads(r.read()), r.headers

def plain(text, limit=600):
    """Readable text from a description in HTML."""
    t=re.sub(r"<(script|style)\b.*?</\1>","",text or "",flags=re.S); t=re.sub(r"</(p|li|h\d|div)>|<br\s*/?>","\n",t)
    t=re.sub(r"[ \t]+"," ",html.unescape(re.sub(r"<[^>]+>","",t))); t=re.sub(r"\s*\n\s*","\n",t).strip()
    return t if len(t)<=limit else t[:limit].rsplit(" ",1)[0]+"…"

ADULT = re.compile(r"nsfw|nude|porn|hentai|\bsex|erotic|💋|🔞",re.I)
def pictures(v):
    """What a version shows of itself. Of a video its first picture: models.js knows by "anim=false" that there is more, and plays it."""
    return [i["url"].replace("/original=true/","/anim=false,width=450/" if i.get("type")=="video" else "/width=450/") for i in v.get("images",[]) if i.get("nsfwLevel",99)<=1 and i.get("type","image") in ("image","video")][:4]
def civitai_info(m, v):
    """A Civitai model as the UI shows it, with the details of one of its versions."""
    return {"site":"civitai","id":m["id"],"name":m["name"],"by":(m.get("creator") or {}).get("username",""),"about":plain(m.get("description")),
        "type":m["type"],"base":v.get("baseModel") or "","words":v.get("trainedWords") or [],"images":pictures(v),"ads":"Image" in (m.get("allowCommercialUse") or []),
        "licence":"","downloads":(m.get("stats") or {}).get("downloadCount",0),"likes":(m.get("stats") or {}).get("thumbsUpCount",0),"at":v.get("publishedAt") or "","paid":paid(v),"url":f"{CIVITAI}/models/{m['id']}?modelVersionId={v['id']}"}
MODEL_FILES = ("Model","Pruned Model","Diffusion Model","UNet")  # what Civitai calls the file with the model itself
def unread(files):
    """The kinds of model files among these that Slate Studio leaves out: [(name, type)] -> ["GGUF"]."""
    kinds=lambda n: "GGUF" if n.endswith(".gguf") else ("Nunchaku" if re.search("svdq|nunchaku",n) else "DF11" if "df11" in n else "NF4") if n.endswith(".safetensors") and grade(n)=="nf4" else "CKPT" if n.endswith((".ckpt",".pt",".pth")) else ""
    return sorted({k for n,t in files if t in MODEL_FILES and (k:=kinds(n.lower()))})
def civitai_versions(m):
    """The versions of a model that have a usable file, as its maker lists them; of each the files that suit this computer best come first. of: the version as Civitai gives it; left: kinds of files that Slate does not read."""
    versions=[]; hw=hardware(); lora=m.get("type")=="LORA"
    for v in m.get("modelVersions",[]):
        files=[]; base=v.get("baseModel") or ""
        for f in v.get("files",[]):
            size=round(f.get("sizeKB",0)*1024); kind=f.get("type"); g=grade(f["name"],(f.get("metadata") or {}).get("fp"),size,"" if lora else base)
            if not usable(f["name"]) or kind not in (*MODEL_FILES,"VAE") or size<1024000 or g=="nf4" or base in WHOLE and kind in MODEL_FILES[2:]: continue  # smaller ones are placeholders
            part="VAE" if kind=="VAE" else "LoRA" if not lora and (re.search(r"(?<![a-z])lora(?![a-z])",f["name"],re.I) or size<0.12*full_size(base)) else ""  # some makers file an add-on under models
            files.append({"name":f["name"],"size":size,"part":part,"grade":g,"fit":fit(load(f["name"],size,base),hw),
                "whole":bool(re.search(r"(?<![a-z])aio(?![a-z])|all-?in-?one",f["name"],re.I) or g=="full" and 0<1.4*full_size(base)<size)})  # whole: it brings its own text encoder and VAE
        if rank(files,hw,lora) and not files[0]["part"] and v.get("availability","Public")=="Public":
            versions.append({"id":v["id"],"name":v["name"],"base":base,"words":v.get("trainedWords") or [],"files":files,"images":pictures(v),"at":v.get("publishedAt") or "","paid":paid(v),"left":unread([(f["name"],f.get("type")) for f in v.get("files",[])]),"of":v})
    for v in versions:
        for f in v["files"]:
            if two:=mate(versions,v["id"],f["name"],v["base"]): f["mate"]={"name":two[1]["name"],"size":two[1]["size"]}
    return versions
def shy(m): return m.get("nsfw") or ADULT.search(m["name"]+" "+" ".join(m.get("tags") or []))
own = lambda: []  # web/store.py: the base models that the user has a model for
def civitai_card(m, have=(), asked=(), want=None):
    """A search result, or None when it is not for this app (adult, or no usable file). pick: the version that suits this user, and picked: why it is not the first one; want: the id of the one that was asked for."""
    if shy(m) or not (versions:=civitai_versions(m)): return None
    n=next((n for n,v in enumerate(versions) if want and str(v["id"])==want),None); n,said=(n,"") if n is not None else pick(versions,hardware(),m["type"]=="LORA",have,asked)
    v=versions[n]; f=v["files"][0]; card={**civitai_info(m,v["of"]),"versions":versions,"pick":n,"picked":said,"fit":f["fit"],"size":f["size"]+(f.get("mate") or {}).get("size",0)}
    card["images"]=v["images"] or next((v["images"] for v in versions if v["images"]),[])
    for v in versions: del v["of"]
    return card

FREE = {"apache-2.0","mit","bsd-3-clause","bsd-2-clause","cc0-1.0","cc-by-4.0","cc-by-sa-4.0","openrail","openrail++","creativeml-openrail-m","unlicense"}
def hugging_card(m, readme=""):
    text=lambda v:v if isinstance(v,str) else ", ".join(map(str,(v or [])[:2]))
    c=m.get("cardData") or {}; lic=text(c.get("license_name") or c.get("license"))
    ads=True if lic in FREE else False if re.search(r"\bnc\b|non-?commercial",lic) else None  # None: the user has to read it
    body=re.sub(r"\A---\n.*?\n---\n","",readme.replace("\r\n","\n"),flags=re.S)
    found=re.findall(r"!\[[^\]]*\]\(([^)\s]+)",body)+re.findall(r"<img[^>]+src=[\"']([^\"']+)",body)
    images=[u if u.startswith("https://") else f"{HUGGING}/{m['id']}/resolve/main/{quote(u.lstrip('./'))}" for u in found
            if not re.search(r"shields\.io|badge|logo|\.svg|^http:|^data:",u,re.I)][:4]
    body=re.sub(r"```.*?```|<!--.*?-->|!\[[^\]]*\]\([^)]*\)","",body,flags=re.S); body=re.sub(r"\[([^\]]*)\]\([^)]*\)",r"\1",body)
    paragraphs=(re.sub(r"[*`]|^\s*(>|-{3,}|={3,}).*","",plain(p),flags=re.M).strip() for p in re.split(r"\n\s*\n",body) if not p.lstrip().startswith(("#","|")))
    about=next((p for p in paragraphs if len(re.sub(r"\S*://\S*|[^\w ]","",p))>60 and "|" not in p and "｜" not in p),"")  # not a row of links
    word=c.get("instance_prompt")
    return {"site":"huggingface","id":m["id"],"name":m["id"].split("/")[-1],"by":m["id"].split("/")[0],"about":about,"type":"LORA" if "lora" in m.get("tags",[]) else m.get("pipeline_tag") or "",
        "base":next((b for rx,b in HF_BASES if re.search(rx,text(c.get("base_model")) or m["id"],re.I)),text(c.get("base_model"))),"words":[word] if word and isinstance(word,str) else [],
        "images":images or [f"https://cdn-thumbnails.huggingface.co/social-thumbnails/models/{m['id']}.png"],"ads":ads,"licence":lic,"downloads":m.get("downloads",0),"likes":m.get("likes",0),"at":m.get("createdAt") or "",  # downloads: of the last 30 days, Hugging Face does not say more in its lists
        "url":f"{HUGGING}/{m['id']}","gated":bool(m.get("gated"))}
def hugging_info(repo):
    return hugging_card(fetch_json(f"{HUGGING}/api/models/{repo}")[0],hugging_readme(repo))
def hugging_readme(repo):
    try:
        with ask(f"{HUGGING}/{repo}/raw/main/README.md",timeout=15) as r: return r.read(300000).decode("utf-8","replace")
    except OSError: return ""

def usable(name):
    """One complete safetensors file. Pickle files can run code; parts of a split model are of no use here."""
    n=name.lower().rsplit("/",1)[-1]
    return n.endswith(".safetensors") and not re.search(r"-\d{5}-of-\d{5}|^\d+\.",n) and not re.match(r"(diffusion_pytorch_)?model\.",n)

# Wan 2.2 is two models that work one after the other. The sites offer them as two files, often as two versions, and only the names tell which is which
WAN22 = re.compile(r"wan\D{0,12}2[._ ]?2",re.I)
SIDE = re.compile(r"(?i:high)(?!(?i:er|ly|light|res|quality|detail|def|v?ram))|(?<![A-Za-z])(?i:low)(?!(?i:er|v?ram))|Low(?!er|V?RAM)|(?<=[a-z0-9])LOW(?!V?RAM)")
LETTER = re.compile(r"(?<![A-Za-z0-9])[HhLl][Nn]?(?![A-Za-z0-9])")
def half(name, about=""):
    """("high" or "low", what the other half is called) for a file of Wan 2.2 (a path; the file name counts more than its folders), or None."""
    if not WAN22.search(f"{about} {name}"): return None
    for part in (name.rsplit("/",1)[-1],name):
        rx=next((r for r in (SIDE,LETTER) if r.search(part)),None)
        if not rx: continue
        sides={m[0][0].lower() for m in rx.finditer(part)}
        if len(sides)>1: return None
        def turn(m):
            w=m[0]; new=("low" if w[0] in "hH" else "high") if len(w)>2 else ("l" if w[0] in "hH" else "h")+w[1:].lower()
            return new.upper() if w.isupper() else new.capitalize() if w[0].isupper() else new
        other=SIDE.sub(turn,name); return "high" if sides=={"h"} else "low",LETTER.sub(turn,other) if rx is LETTER else other
def mate(versions, vid, name, about=""):
    """The other half of a file on Civitai, among the versions of its model: (version, file) or None."""
    if not (h:=half(name,about)): return None
    at=next((i for i,v in enumerate(versions) if v["id"]==vid),0); word=half(versions[at]["name"],"wan2.2")
    hits=[(i,v,f) for i,v in enumerate(versions) for f in v.get("files",[]) if f["name"].lower()==h[1].lower()]
    best=min(hits,key=lambda x:(not (word and x[1]["name"].lower()==word[1].lower()),abs(x[0]-at)),default=None); return best and best[1:]

ANIMATES = "Wan Video 2.2 I2V-A14B"  # the kind that animate.py works with
VIDEO_BASES = [ANIMATES,"Wan Video 2.2 T2V-A14B","Wan Video 2.2 TI2V-5B","Wan Video 14B i2v 720p","Wan Video 14B i2v 480p","Wan Video 14B t2v","LTXV 2.3","LTXV2","LTXV","Hunyuan Video","MiniMax H3"]  # as Civitai names them
VIDEO = re.compile(r"wan[-_ ]?(\d|video|animate)|ltx|video|svd|minimax-h3(?!-image)",re.I)  # the same, in the names of repositories
KINDS = {"picture":("Checkpoint","text-to-image"), "lora":("LORA",None), "video":("Checkpoint","image-to-video")}
ORDERS = {"popular":("Most Downloaded","Month","downloads"),"downloads":("Most Downloaded","AllTime","downloads"),"likes":("Highest Rated","AllTime","likes"),"new":("Newest","AllTime","createdAt")}  # sort and period on Civitai, sort on Hugging Face
PAGE = re.compile(r"(?:https?://)?(?:www\.)?(?:civitai\.\w+/(?:api/v1/)?models/(\d+)(?:\S*?modelVersionId=(\d+))?|(?:huggingface\.co|hf\.co)/(?!datasets/|spaces/)([\w.-]+/[\w.-]+))\S*",re.I)
def by_address(m):
    """(card, kind) of the model whose page was pasted instead of words. A version in the address comes first."""
    try:
        if m[1]:
            found=fetch_json(f"{CIVITAI}/api/v1/models/{m[1]}")[0]; adult=shy(found); c=civitai_card(found,own(),want=m[2]); left=unread([(f["name"],f.get("type")) for v in found.get("modelVersions",[]) for f in v.get("files",[])])
            kind=c and ("lora" if c["type"]=="LORA" else "video" if c["base"] in VIDEO_BASES else "picture")
        else:
            c=hugging_info(m[3]); adult=ADULT.search(c["id"]); kind="lora" if c["type"]=="LORA" else "video" if VIDEO.search(c["id"]) else "picture"
            left=unread([(x["path"],"Model") for x in tree(c["id"])]); c=None if adult or not (found:=hugging_models(c["id"],kind))["size"] else {**c,"fit":found["fit"],"size":found["size"],"works":found["works"]}
    except urllib.error.HTTPError as e:
        if e.code not in (401,404) or e.code==401 and m[1]: raise  # Hugging Face says 401 for what does not exist
        raise Problem("There is no model at this address, or it is private.")
    if not c: raise Problem("Its site marks this model as one for adults, so Slate Studio does not offer it. You can download the file there and copy it into your model folder." if adult else f"This model only comes as {' and '.join(left)}, a kind of file that Slate Studio cannot use. Look for another copy of it." if left else "This model has no single .safetensors file that Slate Studio can use.")
    return c,kind
def search(site, q="", kind="picture", base="", cursor="", order="popular"):
    """One page of results: {"items":[card], "next":cursor, "left":how many have no file that Slate can use}. What fits this computer comes first, and that in the order of the site. The address of a model's page gives that model.
    Only for Civitai: base may be a list."""
    if site not in SITES: raise Problem("Unknown site.")
    if order not in ORDERS: raise Problem("Unknown order.")
    by,period,by_hugging=ORDERS[order]
    ctype,tag=KINDS.get(kind,KINDS["picture"]); left=0
    if site=="huggingface" and re.fullmatch(r"[\w.-]+/[\w.-]+",q): q="https://huggingface.co/"+q  # its name there, "maker/model", is an address too
    if page:=PAGE.fullmatch(q): c,kind=by_address(page); items=[c]; after=""; site=c["site"]
    elif site=="civitai":
        p={"limit":30,"types":ctype,"nsfw":"false","sort":by,"period":"AllTime" if q else period}  # with words, Civitai finds next to nothing in a month
        if q: p["query"]=q
        if base or kind=="video": p["baseModels"]=base or VIDEO_BASES
        if cursor: p["cursor"]=cursor
        d,_=fetch_json(f"{CIVITAI}/api/v1/models?"+urlencode(p,doseq=True))
        have=own(); found=[m for m in d["items"] if not shy(m)]; items=[c for m in found if (c:=civitai_card(m,have,[base] if isinstance(base,str) and base else base))]; left=len(found)-len(items); after=(d.get("metadata") or {}).get("nextCursor")
    else:
        p={"limit":20 if kind=="lora" else 40,"full":"true","cardData":"true","sort":by_hugging,"filter":"lora" if kind=="lora" else "diffusion-single-file"}
        if q or base: p["search"]=(q+" "+re.sub(r"^Wan Video (\S+) (\w+)-",r"Wan\1 \2 ",base)).strip()  # Civitai's "Wan Video 2.2 I2V-A14B" is called "Wan2.2-I2V-A14B" here
        if q and tag: del p["filter"]; p["pipeline_tag"]=tag
        if cursor: p["cursor"]=cursor
        d,head=fetch_json(f"{HUGGING}/api/models?"+urlencode(p)); m=re.search(r"[?&]cursor=([^&>]+)",head.get("Link") or ""); after=m and unquote(m[1])
        d=[m for m in d if not {"not-for-all-audiences","mlx"} & set(m.get("tags",[])) and not ADULT.search(m["id"])
           and (kind=="lora" or "lora" not in m.get("tags",[]) and bool(VIDEO.search(m["id"]))==(kind=="video"))]; left=len(d); d=[m for m in d if any(usable(s["rfilename"]) for s in m.get("siblings",[]))]; left-=len(d)
        with ThreadPoolExecutor(16) as ex: sizes=ex.map(lambda m:suited(m["id"],kind),d); items=[{**hugging_card(m,text),**f} for m,text,f in zip(d,ex.map(lambda m:hugging_readme(m["id"]),d),sizes)]; left+=len(items); items=[c for c in items if not c.pop("none",False)]; left-=len(items)
    for c in items:
        c["kind"]=kind
        c["works"]=c.get("works",False) if site=="huggingface" else c["type"]=="Checkpoint" and (c["base"] in BASES or c["base"]==ANIMATES and any(f.get("mate") for f in c["versions"][c["pick"]]["files"]))
        odd=not c["works"] if kind=="video" or site=="civitai" and c["type"]=="Checkpoint" else bool(c["base"]) and c["base"] not in BASES
        if odd: c["unused"]=unused(kind,c["base"],c["name"])
    items.sort(key=lambda c:(FITS.index(c["fit"]) if c["fit"] else 0,site=="civitai" and kind=="picture" and not c["works"],bool(c.get("paid"))))  # what Slate cannot draw with comes after what it can, and what costs money last
    return {"items":items,"next":str(after or ""),"left":left}

def tree(repo):
    if not re.fullmatch(r"[\w.-]+/[\w.-]+",repo): raise Problem("Unknown repository.")
    return [x for x in fetch_json(f"{HUGGING}/api/models/{repo}/tree/main?recursive=true")[0] if x["type"]=="file"]
def hugging_files(repo, wanted=usable, files=None):
    hw=hardware(); base=next((b for rx,b in HF_BASES if re.search(rx,repo,re.I)),"")
    files=[{"name":x["path"],"size":x["size"],"sha":(x.get("lfs") or {}).get("oid",""),"fit":fit(load(x["path"],x["size"],base),hw)} for x in (tree(repo) if files is None else files) if wanted(x["path"])]
    by={f["name"].lower():f for f in files}
    for f in files:
        if (h:=half(f["name"],repo)) and (o:=by.get(h[1].lower())): f["mate"]={"name":o["name"],"size":o["size"]}
    return files

PIECE = re.compile(r"(?<![a-z])(text_?enc|clip|vae|ae(sd|f1)?(?![a-z])|tae|audio|vision)",re.I)
def hugging_models(repo, kind="lora"):
    """The files of a repository, the one that suits this computer best first, and size and fit of that one. Text encoders and VAEs are parts, as are add-ons where a whole model is asked for.
    many: they are different models, not copies of one, so only their names say which to take. works: for video, there is a pair that starts from a picture."""
    all_=tree(repo); lora=kind=="lora"; base=next((b for rx,b in HF_BASES if re.search(rx,repo,re.I)),""); files=[]
    for f in hugging_files(repo,files=all_):
        g=grade(f["name"],size=f["size"],base="" if lora else base)
        if g=="nf4" or f.get("mate") and half(f["name"],repo)[0]=="low": continue  # comes with the other half
        part="LoRA" if not lora and "lora" in f["name"].lower() else "part" if PIECE.search(f["name"]) or not lora and f["size"]<max(5e8,0.12*full_size(base)) else ""; files.append({**f,"grade":g,"part":part})
    rank(files,hardware(),lora); moves=lambda f: bool(f.get("mate") and re.search(r"i2v|image.?to.?video",f"{repo} {f['name']}",re.I))
    if kind=="video": files.sort(key=lambda f:(bool(f["part"]),not moves(f)))
    models=[f for f in files if not f["part"]]; f=models[0] if models else None; works=bool(f and moves(f)); models=[x for x in models if moves(x)] if works and kind=="video" else models
    if f and not lora: f["why"]=why([f,*(x for x in models if x is not f)],hardware())
    return {"files":files,"works":works,"many":len({stem(f["name"].rsplit("/",1)[-1]) for f in models})>1,"left":unread([(x["path"],"Model") for x in all_]),
        "fit":f and f["fit"],"size":f["size"]+(f.get("mate") or {}).get("size",0) if f else 0}
def suited(repo, kind):
    try: found=hugging_models(repo,kind)
    except (OSError,ValueError,KeyError,Problem): return {"fit":None,"size":0,"works":True}
    return {"fit":found["fit"],"size":found["size"],"works":found["works"],"none":not found["size"]}

# ---------------- this computer ----------------
def cards():
    """[(name, bytes)] of the graphics cards, of any make, as the system knows them. Works before there is an engine to ask."""
    if sys.platform=="darwin":  # one memory for everything, of which macOS lets the graphics part have about three quarters
        name=subprocess.run(["sysctl","-n","machdep.cpu.brand_string"],capture_output=True,text=True,timeout=10).stdout.strip(); return [(name,memory()*3//4)] if name.startswith("Apple") else []
    if sys.platform!="win32": return [("AMD graphics card",int(f.read_text())) for f in Path("/sys/class/drm").glob("card*/device/mem_info_vram_total")]
    import winreg; out=[]; key=r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,key) as k:
        for i in range(winreg.QueryInfoKey(k)[0]):
            try:
                with winreg.OpenKey(k,winreg.EnumKey(k,i)) as s: out.append((winreg.QueryValueEx(s,"DriverDesc")[0],int(winreg.QueryValueEx(s,"HardwareInformation.qwMemorySize")[0])))
            except (OSError,TypeError,ValueError): pass  # not a card, or one that says nothing
    return out
def memory():
    if sys.platform!="win32": return os.sysconf("SC_PAGE_SIZE")*os.sysconf("SC_PHYS_PAGES")
    kb=ctypes.c_ulonglong(); ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(kb)); return kb.value*1024
def hardware():
    """{"gpu","vram","ram"} in bytes, and "shared" where they are one memory; vram 0 when it cannot be told. The engine knows every make of card, nvidia-smi only its own."""
    if hardware.known and time.time()-hardware.at<300: return hardware.known
    hw={"gpu":"","vram":0,"ram":0}
    try:
        with urllib.request.urlopen(COMFY+"/system_stats",timeout=3) as r: s=json.loads(r.read())
        d=s["devices"][0]
        if d.get("type")=="mps": raise ValueError  # a Mac: no name, and all memory as if it were free for pictures
        hw={"gpu":re.sub(r"^\S*:\d+ | : .*$","",d["name"]),"vram":d["vram_total"],"ram":s["system"]["ram_total"]}
    except (OSError,ValueError,KeyError,IndexError):
        try:
            name,mb=subprocess.run(["nvidia-smi","--query-gpu=name,memory.total","--format=csv,noheader,nounits"],capture_output=True,text=True,timeout=10).stdout.splitlines()[0].rsplit(",",1)
            hw.update(gpu=name.strip(),vram=int(mb)*2**20)
        except (OSError,ValueError,IndexError,subprocess.TimeoutExpired):
            try: hw["gpu"],hw["vram"]=max(cards(),key=lambda c:c[1])
            except (OSError,ValueError): pass
        hw["ram"]=memory(); hw["shared"]=sys.platform=="darwin"
    hardware.known,hardware.at=hw,time.time(); return hw
hardware.known,hardware.at=None,0

def advise(sets, hw):
    """Mark which of Slate's model sets suit this computer: advised (get it), needed (no film without it), first (what a first film with a voice and music takes), and why not.
    shortcut: by size alone; measure on smaller cards when somebody has one."""
    need=lambda s: s["heavy"]+2*GB; by={s["id"]:s for s in sets}; card=hw["vram"]
    small=bool(card) and need(by["picture"])>1.25*card  # then klein draws everything: a third of the size
    for s in sets:
        s["needed"]=s["id"] in ("video","references" if small else "picture"); s["why"]=""
        if s["fit"]=="large": s["why"]="It needs a larger card."
        elif s["id"]=="picture" and small: s["why"]="FLUX.2 klein draws the pictures on your card: it is much smaller."
        elif card and need(s)>1.75*card and not s["needed"]: s["why"]="Most of it would run from system memory here, which takes very long."
        elif s["ads"] is False: s["why"]="Its licence does not allow ads."
        s["advised"]=not s["why"]; s["first"]=s["needed"] or s["id"]=="speech" or s["id"]=="music" and s["advised"]  # without a voice a film that speaks stops
        if s["missing"] and remote.listed() and not all(remote.ours(f["path"]) for f in s["files"]): s["why"]="Its files go into the ComfyUI on the other computer."; s["advised"]=s["first"]=False

# ---------------- what is installed ----------------
MAIN = ("checkpoints","diffusion_models","unet")  # folders of complete models; the others hold parts of them
def start_of(path):
    """What a safetensors file says of its tensors, and where they begin; raises ValueError for anything else."""
    with open(path,"rb") as f:
        n=int.from_bytes(f.read(8),"little")
        if not 2<=n<=100_000_000: raise ValueError("not a safetensors file")
        return json.loads(f.read(n)), 8+n
def header(path):
    """{tensor name: shape} and the metadata of a safetensors file; raises ValueError for anything else."""
    d,_=start_of(path); meta=d.pop("__metadata__",None) or {}; return {k:v["shape"] for k,v in d.items()}, meta

@lru_cache(4096)
def as_long(path, size, at):
    try: d,start=start_of(path); return size==start+max((v["data_offsets"][1] for k,v in d.items() if k!="__metadata__"),default=0)
    except (ValueError,LookupError,TypeError,AttributeError): return False
def whole(path):
    """Is a model file as long as it says it should be? ComfyUI loads a longer one without a word, and draws rubbish with it.
    shortcut: a change that keeps the length is not seen; compare the SHA256 if that ever happens."""
    if path.suffix.lower()!=".safetensors": return True
    try: st=path.stat(); return as_long(str(path),st.st_size,st.st_mtime_ns)
    except OSError: return True  # another program holds it: nothing is known
def there(path): return path.is_file() and whole(path) or remote.has(path)

def folder_of(keys):
    """The model folder a file belongs in, by its tensors: file names and site categories are often wrong."""
    any_=lambda *p:any(k.startswith(p) for k in keys)
    if any(re.search(r"lora_|\.lora\.|\.lokr_|\.hada_",k) for k in keys): return "loras"
    if any_("model.diffusion_model."): return "checkpoints" if any_("first_stage_model.","vae.","cond_stage_model.","conditioner.","text_encoders.") else "diffusion_models"
    if any_("model.layers.","encoder.block.","text_model.","language_model.","model.embed_tokens"): return "text_encoders"
    if any_("decoder.") and sum(not k.startswith(("encoder.","decoder.","quant_conv.","post_quant_conv.","bn.","conv1.","conv2.")) for k in keys)<.1*len(keys): return "vae"  # some bring a few numbers of their own
    return "diffusion_models"

def known(name, folders=MAIN):
    """What is known about a model, by its name: the path in its folder, with or without the extension."""
    n=name.replace("\\","/").removesuffix(".safetensors")
    return next((v for k,v in stored("models.json").items() if k.startswith(folders) and k.split("/",1)[1].removesuffix(".safetensors")==n),{})
@lru_cache(4096)
def _part(path, size, at):  # size and at: a changed file is looked at again
    try: return folder_of(header(path)[0]) in ("vae","text_encoders")
    except (OSError,ValueError): return False
def is_part(f):
    """Is this a VAE or a text encoder, wherever it lies?"""
    try: st=f.stat(); return _part(str(f),st.st_size,st.st_mtime_ns)
    except OSError: return False
def kind(rel, info):
    top=rel.split("/")[0]; n=rel.lower(); base=info.get("base") or ""
    if top=="loras": return "lora"
    if top not in MAIN or is_part(MODELS/rel): return "part"
    if "ace_step" in n: return "music"
    return "video" if re.search(r"Wan|LTX|Video|SVD|MiniMax",base) or base not in BASES and re.search(r"wan2|wan_|ltx|hunyuan.?video|svd|minimax.?h3(?!.?image)",n) else "picture"
WITH = {}  # model set that needs a program of its own -> (is that here, get it); setup.py fills it in
def program(sid): return sid not in WITH or remote.speaks(sid) or WITH[sid][0]()
_looked=threading.local()
@contextlib.contextmanager
def once():
    """Within it each model set is looked for one time only: for a list of many films."""
    _looked.sets={}
    try: yield
    finally: _looked.sets=None
def has(sid):
    """Is a whole model set of Slate's installed, with the program that runs it?"""
    sets=getattr(_looked,"sets",None)
    if sets is None: return _has(sid)
    if sid not in sets: sets[sid]=_has(sid)
    return sets[sid]
def _has(sid):
    return remote.speaks(sid) or program(sid) and all(there(MODELS/folder/Path(p).name) for s in MODEL_SETS if s["id"]==sid for _,p,folder,_ in s["files"])
def unknown(have, mine, info):
    again=lambda i: i.get("site")=="civitai" and not i["images"] and not i.get("seen")  # from before pictures were taken from videos
    return [r for r in have if (r not in info or again(info[r])) and r not in mine and r.endswith(".safetensors") and r.split("/")[0] in (*MAIN,"loras") and whole(MODELS/r)]

def installed():
    """Everything the page needs. Files that are not known yet are looked up in the background (see scan)."""
    info=stored("models.json"); hw=hardware(); have={}
    for f in MODELS.rglob("*") if MODELS.is_dir() else []:
        if f.suffix.lower() in (".safetensors",".gguf",".ckpt",".pth",".pt",".onnx") and f.stat().st_size>2**20: have[f.relative_to(MODELS).as_posix()]=f.stat().st_size
    sets=[]; mine=set()
    for s in MODEL_SETS:
        files=[{"file":Path(p).name,"path":f"{folder}/{Path(p).name}","size":size} for _,p,folder,size in s["files"]]
        for f in files: f["here"]=remote.speaks(s["id"]) or there(MODELS/f["path"])
        mine|={f["path"] for f in files}; card=info.get("set:"+s["id"],{})
        sets.append({**card,"id":s["id"],"name":s["name"],"job":s["job"],"ads":s.get("ads",card.get("ads")),"licence":s.get("licence",card.get("licence")),"files":files,
            "size":sum(f["size"] for f in files),"heavy":(sum if s["id"]=="acting" else max)(f["size"] for f in files if not f["path"].startswith("text_encoders/")),"missing":sum(f["size"] for f in files if not f["here"]),"program":program(s["id"])})
        sets[-1]["fit"]=fit(sets[-1]["heavy"],hw)  # heavy: without the text encoders, which work before the model and leave; both halves of a voice that acts work at once
    advise(sets,hw)
    items=[]
    for rel,size in have.items():
        i=info.get(rel,{}); k=kind(rel,i)
        items.append({"path":rel,"file":rel.rsplit("/",1)[-1],"kind":k,"size":size,"at":(MODELS/rel).stat().st_mtime,"fit":fit(load(rel,size,i.get("base")),hw),"mine":rel in mine,"damaged":not whole(MODELS/rel),
                      **{x:i.get(x) for x in ("name","by","about","base","words","images","ads","licence","url","site")}})
    items.sort(key=lambda i:(i["kind"],(i["name"] or i["file"]).lower()))
    start_scan(have,mine); disk=next((shutil.disk_usage(p) for p in (MODELS,*MODELS.parents) if p.is_dir()),None)  # the folder comes with the first model
    return {"hardware":{**hw,"free":disk.free if disk else 0,"disk":disk.total if disk else 0},"sets":sets,"items":items,"scanning":scan.now,"keys":has_keys(),"folder":str(MODELS)}

def forget(paths):
    """These files are deleted (room.py): what was known of them goes, and their finished downloads leave the list."""
    with lock:
        for id,d in list(DOWNLOADS.items()):
            if d["status"]=="done" and any(Path(p).name==d["file"] for p in paths): DOWNLOADS.pop(id)
        d=stored("models.json")
        try: any(p in d for p in paths) and store("models.json",{k:v for k,v in d.items() if k not in paths})
        except OSError as e: print("models:",e)  # it only knows of a file that is not there

def hashes(path):
    """SHA256 of the file, and of its tensors only: SwarmUI writes a title into files, which changes the first one."""
    whole,data=hashlib.sha256(),hashlib.sha256()
    with open(path,"rb") as f:
        n=f.read(8); whole.update(n); whole.update(f.read(int.from_bytes(n,"little")))
        while b:=f.read(4<<20):
            whole.update(b); data.update(b)
            while busy(): time.sleep(2)
    return whole.hexdigest(), data.hexdigest()[:12]

def identify(rel):
    """Ask Civitai what a file is. At least its own title when Civitai does not know it; raises OSError when it cannot be asked."""
    try: title=header(MODELS/rel)[1].get("modelspec.title","")
    except ValueError: return {}
    for h in hashes(MODELS/rel):
        try: v,_=fetch_json(f"{CIVITAI}/api/v1/model-versions/by-hash/{h}")
        except urllib.error.HTTPError as e:
            if e.code==404: continue
            raise
        return civitai_info(fetch_json(f"{CIVITAI}/api/v1/models/{v['modelId']}")[0],v)
    return {"name":title} if title else {}

def refresh(i):
    """The same version as Civitai tells of it today, without reading the file again."""
    try: m,_=fetch_json(f"{CIVITAI}/api/v1/models/{i['id']}")
    except urllib.error.HTTPError as e:
        if e.code==404: return i
        raise
    return next((civitai_info(m,v) for v in m.get("modelVersions",[]) if i["url"].endswith(f"={v['id']}")),i)

def scan(have, mine):
    try:
        info=stored("models.json")
        for s in MODEL_SETS:
            if "set:"+s["id"] not in info: scan.now=s["name"]; remember("set:"+s["id"],hugging_info(s["about"]))
        for rel in sorted(unknown(have,mine,info),key=have.get): scan.now=rel.rsplit("/",1)[-1]; remember(rel,{**(info.get(rel) or {}),**(refresh(info[rel]) if info.get(rel) else identify(rel)),"seen":True})
    except (OSError,ValueError,KeyError) as e: print("models: lookup stopped:",repr(e)[:200]); scan.retry=time.time()+300  # offline: ask again later
    finally: scan.now=""
scan.now,scan.retry="",0
def start_scan(have, mine):
    with lock:
        info=stored("models.json")
        if scan.now or time.time()<scan.retry or all("set:"+s["id"] in info for s in MODEL_SETS) and not unknown(have,mine,info): return
        scan.now="models"
    threading.Thread(target=scan,args=(have,mine),daemon=True).start()

# ---------------- downloads, one at a time ----------------
DOWNLOADS = {}  # id -> what the UI shows and what the download needs; what is not done yet is also in downloads.json
arrived = lambda path: None  # web/store.py: there is a new model (its path in MODELS); it may need more files
GET = {}      # how to get something that is not a model: "how" of the download -> function; setup.py adds its own
hold = False  # Slate is about to start again: the rest of the list waits for that
leaving = False  # it ends now: a job that began in these seconds would be lost
def downloads():
    """needs: the site that gives the file only with an API key, while there is none. shut: the maker sells it, so trying again does not help. page: where the site shows the model."""
    with lock: all_=[dict(d) for d in DOWNLOADS.values()]
    has=has_keys(); needs=lambda d,s: s if d["status"]=="error" and "API key" in d["error"] and s and not has[s] else ""
    return {"items":[{**{k:d[k] for k in ("id","name","file","size","done","status","error","step","how")},"needs":needs(d,site_of(d["url"])),"page":(d["info"] or {}).get("url",""),"shut":d.get("shut",False)} for d in all_],"restarting":hold}
def closed(d, answer=None):
    """Why a site does not give a file: its maker sells it, it wants a key, or the key there is does not open it. answer: the refusal itself, which holds the reason."""
    site=site_of(d["url"]) or "huggingface"; name=NAMES[site]; until=(d["info"] or {}).get("paid",""); said={}
    try: said=json.loads(answer.read(4000)) if answer else {}
    except (OSError,ValueError): pass
    if isinstance(said,dict) and "early access" in f"{said.get('error')} {said.get('message')}".lower(): until=str(said.get("deadline") or until or "always")
    if until:
        d["shut"]=True; free=day(until)
        return Problem(f"The maker gives this file only to people who paid for it on Civitai. "+(f"It will be free from {free}." if free else "See if another version of the model is free, or buy it on its page and try again."))
    if has_keys()[site]: return Problem(f"{name} does not give this file with your key. Open the model's page: it may be paid, or ask you to accept terms first.")
    return Problem(f"{name} gives this file only to people with an account{'' if site=='civitai' else ' who accepted its terms'}. Add your {name} API key, then try again.")

def add(name, url, size, sha, folder, info, file, how=""):
    if not how and (no:=remote.refusal(file,folder)): raise Problem(no)
    did=hashlib.sha1(url.encode()).hexdigest()[:12]
    with lock:
        if DOWNLOADS.get(did,{}).get("status") in ("waiting","running"): return
        DOWNLOADS.pop(did,None)
        DOWNLOADS[did]={"id":did,"name":name,"file":file,"size":size,"done":0,"status":"waiting","error":"","step":"","folder":folder,"url":url,"sha":(sha or "").lower(),"info":info,"how":how,"stop":False}
        begin()
def begin():
    keep()
    if not begin.working: begin.working=True; threading.Thread(target=work,daemon=True).start()
begin.working=False
def keep(): store("downloads.json",[d for d in DOWNLOADS.values() if d["status"]!="done"])
def resume():
    """Go on with what was not finished when Slate ended."""
    with lock:
        for d in stored("downloads.json"):
            if d["how"] and d["how"] not in GET: continue  # something an older Slate needed
            DOWNLOADS[d["id"]]={**d,"step":"","stop":False,"status":"waiting" if d["status"]=="running" else d["status"]}
        if DOWNLOADS: begin()

def safe_name(name):
    n=re.sub(r'[<>:"/\\|?*,\x00-\x1f]',"_",name.replace("\\","/").rsplit("/",1)[-1]).strip(". ")[-150:]
    if not n.lower().endswith(".safetensors"): raise Problem("Only safetensors files can be downloaded.")
    return n

def here(name): return any(there(MODELS/d/name) for d in (*MAIN,"loras"))
def civitai_add(m, v, f): add(m["name"],f["downloadUrl"],round(f.get("sizeKB",0)*1024),(f.get("hashes") or {}).get("SHA256"),"",civitai_info(m,v),safe_name(f["name"]))
def civitai_mate(m, vid, name):
    """Queue the other half of a model, when Civitai has it and it is not here. False: there is none."""
    v,f=mate(m.get("modelVersions",[]),vid,name,next((v.get("baseModel") or "" for v in m.get("modelVersions",[]) if v["id"]==vid),"")) or (None,None)
    if not f or not usable(f["name"]) or not (f.get("downloadUrl") or "").startswith(CIVITAI+"/api/download/"): return False
    if not here(safe_name(f["name"])): civitai_add(m,v,f)
    return True
def called(repo, path):
    """What a file of a repository is called here. Halves that only differ in their folders take the folder's name with them."""
    name=safe_name(path)
    if name.startswith("pytorch_lora_weights"): return repo.split("/")[1]+".safetensors"
    return safe_name(path.replace("/","_")) if half(path,repo) and not half(name,repo) else name
def hugging_add(repo, f, info): add(repo.split("/")[1],f"{HUGGING}/{repo}/resolve/main/{quote(f['name'])}",f["size"],f["sha"],"",info,called(repo,f["name"]))
def other_half(path):
    """Queue the other half of a model that is installed (its path in MODELS), from where this one came from."""
    i=stored("models.json").get(path) or {}; name=path.rsplit("/",1)[-1]; h=half(name,"wan2.2") or half(path,"wan2.2"); lost=Problem(f"Slate Studio does not find the other half. It should be called {h[1].rsplit('/',1)[-1] if h else 'like this one'}: look for it on the page this file is from.")
    if i.get("site")=="civitai":
        m,_=fetch_json(f"{CIVITAI}/api/v1/models/{i['id']}"); vid=int(i["url"].rsplit("=",1)[-1])
        names=[f["name"] for v in m.get("modelVersions",[]) if v["id"]==vid for f in v.get("files",[])]  # the file may have another name here
        if not any(civitai_mate(m,vid,n) for n in sorted(names,key=lambda n:n!=name)): raise lost
    elif i.get("site")=="huggingface":
        f=next((f for f in hugging_files(i["id"]) if h and called(i["id"],f["name"]).lower()==h[1].rsplit("/",1)[-1].lower()),None)
        if not f: raise lost
        hugging_add(i["id"],f,i)
    else: raise lost

def renew(path):
    """Get a damaged model again (its path in MODELS) from where it came from. The new file takes its place."""
    if there(MODELS/path): raise Problem("This file is not damaged.")
    i=stored("models.json").get(path) or {}; folder,name=path.rsplit("/",1) if "/" in path else ("",path)
    if d:=next((d for d in list(DOWNLOADS.values()) if d["file"]==name and d["status"] in ("stopped","error")),None): return again(d["id"])
    lost=Problem("Slate Studio does not find this file any more. Look for the model under “Find more”, or delete the file.")
    if i.get("site")=="civitai":
        m,_=fetch_json(f"{CIVITAI}/api/v1/models/{i['id']}"); v=next((v for v in m.get("modelVersions",[]) if i["url"].endswith(f"={v['id']}")),{})
        files=[f for f in v.get("files",[]) if usable(f["name"]) and (f.get("downloadUrl") or "").startswith(CIVITAI+"/api/download/")]
        f=next((f for f in files if safe_name(f["name"])==name),files[0] if len(files)==1 else None)  # it may have another name here
        if not f: raise lost
        add(m["name"],f["downloadUrl"],round(f.get("sizeKB",0)*1024),(f.get("hashes") or {}).get("SHA256"),folder,civitai_info(m,v),name)
    elif i.get("site")=="huggingface":
        f=next((f for f in hugging_files(i["id"]) if called(i["id"],f["name"])==name),None)
        if not f: raise lost
        hugging_add(i["id"],f,i)
    else: raise lost

def fetch(name, files):
    """Queue files, as MODEL_SETS and PARTS list them, that are not here yet."""
    for repo,path,folder,size in files:
        if there(MODELS/folder/Path(path).name): continue
        sha=next((f["sha"] for f in hugging_files(repo,path.__eq__)),"")
        add(name,f"{HUGGING}/{repo}/resolve/main/{quote(path)}",size,sha,folder,None,Path(path).name)

def download(site, id, file=""):
    """Queue a model: site "set" with a set's id, "civitai" with a version id, "huggingface" with a repository and a file."""
    if site=="set":
        s=next((s for s in MODEL_SETS if s["id"]==id),None)
        if not s: raise Problem("Unknown model.")
        if not program(id): WITH[id][1]()  # first: it says when this computer cannot run it
        fetch(s["name"],s["files"])
    elif site=="civitai":
        if not str(id).isdigit(): raise Problem("Unknown model.")
        v,_=fetch_json(f"{CIVITAI}/api/v1/model-versions/{id}")
        f=next((f for f in v["files"] if f["name"]==file),None)
        if not f or not f["downloadUrl"].startswith(CIVITAI+"/api/download/"): raise Problem("This file is not available any more.")
        if f.get("sizeKB",1000)<100: raise Problem("This is only a placeholder, not a model. Its page on Civitai says where the model is.")
        m,_=fetch_json(f"{CIVITAI}/api/v1/models/{v['modelId']}"); civitai_add(m,v,f); civitai_mate(m,v["id"],f["name"])
    elif site=="huggingface":
        files=hugging_files(id); f=next((f for f in files if f["name"]==file),None)
        if not f: raise Problem("This file is not available any more.")
        info=hugging_info(id); hugging_add(id,f,info); two=next((x for x in files if x["name"]==f.get("mate",{}).get("name")),None)
        if two and not here(called(id,two["name"])): hugging_add(id,two,info)
    else: raise Problem("Unknown site.")
    return downloads()

def stop(did):
    with lock:
        d=DOWNLOADS.get(did)
        if not d: return
        d["stop"]=True
        if d["status"]=="waiting": d["status"]="stopped"
        elif d["status"]!="running":  # finished, failed or stopped before: take it off the list, with the part that is there
            DOWNLOADS.pop(did)
            try: (MODELS/f"slate_{did}.part").unlink(missing_ok=True)
            except OSError: pass
        keep()

def again(did):
    with lock:
        d=DOWNLOADS.get(did)
        if d and d["status"] in ("stopped","error"): add(*(d[k] for k in ("name","url","size","sha","folder","info","file","how")))

@awake("Downloading")
def work():
    while True:
        with lock:
            d=next((d for d in DOWNLOADS.values() if d["status"]=="waiting"),None)
            if not d or hold: begin.working=False; return
            d["status"]="running"
        try: now="done" if GET.get(d["how"],transfer)(d) else "stopped" if d["stop"] else "waiting"
        except Problem as e: d["error"],now=str(e),"error"
        except Exception as e: print("download:",repr(e)[:300]); d["error"],now="The download failed. Try again: it goes on from where it stopped.","error"
        try:
            with lock: d["step"],d["status"]="",now; keep()  # in one step: nobody sees "done" while the list on the disk still has it
        except OSError as e: print("downloads:",e)  # a full disk: the others go on, or say so themselves
        if d["status"]=="done" and not d["how"]:
            try: arrived(f"{d['folder']}/{d['file']}")
            except Exception as e: print("arrived:",repr(e)[:200])

def paused(d): return d["stop"] or hold and not d["how"]  # the next Slate goes on with a model; the parts of a program are finished first
def transfer(d, place=None):
    """Download, check and put in its folder; or let place(file, d) put it there, when it is not a model.
    False when the user stopped it or Slate starts again, also from place; what arrived is kept for the next try."""
    MODELS.mkdir(parents=True,exist_ok=True); part=MODELS/f"slate_{d['id']}.part"; h=hashlib.sha256(); have=0; tries=0
    if part.is_file():
        with part.open("rb") as f:
            while b:=f.read(4<<20): h.update(b); have+=len(b)
    d["done"]=have
    while not have or have<d["size"]:
        if paused(d): return False
        try:
            with ask(d["url"],{"Range":f"bytes={have}-"} if have else {}) as r:
                if "text/html" in (r.headers.get("Content-Type") or ""): raise closed(d)
                if have and r.status!=206: have=0; h=hashlib.sha256()  # the server starts from the beginning
                d["size"]=have+int(r.headers.get("Content-Length") or 0) or d["size"]
                if shutil.disk_usage(MODELS).free<d["size"]-have+5*GB: raise Problem(f"Not enough disk space: {d['size']/GB:.0f} GB are needed, and 5 GB should stay free.")
                with part.open("ab" if have else "wb") as f:
                    while not paused(d) and (b:=r.read(1<<20)): f.write(b); h.update(b); have+=len(b); d["done"]=have; tries=0
            if have<d["size"] and not paused(d): raise OSError("the connection closed early")
        except urllib.error.HTTPError as e:
            if d["how"] and e.code<500 and e.code!=416: raise Problem(f"The site does not give the file ({e.code}). Try again later.")
            if e.code in (401,403): raise closed(d,e)
            if e.code in (404,410): raise Problem("This file is not available any more.")
            if e.code==416: part.unlink(); raise Problem("The file on the site has changed. Try again.")
            tries+=1
        except OSError as e:
            if e.errno==28: raise Problem("The disk is full.")
            tries+=1  # a dropped connection
        if tries>=6: raise Problem("The connection keeps failing. Try again later: the download goes on from where it stopped.")
        if tries: time.sleep(min(30,2**tries))
    if d["sha"] and h.hexdigest()!=d["sha"] or part.stat().st_size!=have: part.unlink(); raise Problem("The file arrived damaged and was deleted. Try again.")
    if place:
        if place(part,d) is False: return False
        part.unlink(); return True
    try:
        keys=[] if d["file"].endswith((".onnx",".gguf",".ckpt",".bin",".json")) else header(part)[0]  # these only come from MODEL_SETS
        if keys and not as_long(str(part),have,part.stat().st_mtime_ns): raise ValueError("not as long as it says")
    except ValueError: part.unlink(); raise Problem("This is not a valid safetensors file. It was deleted.")
    folder=d["folder"] or folder_of(keys); to=MODELS/folder/d["file"]; to.parent.mkdir(parents=True,exist_ok=True)
    if there(to): to=to.with_name(f"{to.stem}-{d['id'][:6]}{to.suffix}")  # another model with the same file name; a damaged file makes room for the new one
    for n in range(60):  # Windows: a virus scanner reads a large new file for a while
        try: os.replace(part,to); break
        except PermissionError:
            if n==59: raise
            d["step"]="Another program is reading the file, for example a virus scanner"; time.sleep(1)
    try: d["info"] and remember(f"{folder}/{to.name}",{**d["info"],"sha":d["sha"],"file":d["file"]})  # finds.py knows by these when there is a newer one
    except OSError as e: print("models:",e)  # the model is there and works, only without its picture and words
    d["file"],d["folder"]=to.name,folder
    return True
