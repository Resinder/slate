"""Slate Studio — finds: models on Civitai and Hugging Face that suit this computer and are not here yet, and newer versions of those that are."""
import re, threading, time, urllib.error
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode
import models as M
from config import *

DAY, MOST = 86400, 24  # how long an answer holds; how many models of a kind are kept
SHY = re.compile(r"babe|nice ?girl|sexy|waifu|sfw",re.I)  # in a name: fine to search for, not to suggest unasked
plain = lambda name: re.sub(r"[^a-z0-9]","",name.lower())
lock = threading.Lock()  # two pages that ask at once get one search

def mine():
    """{path in MODELS: what is known} of the models that came from one of the two sites and are still here."""
    return {rel:i for rel,i in M.stored("models.json").items() if isinstance(i,dict) and i.get("site") and not rel.startswith("set:") and (MODELS/rel).is_file()}

def here():
    """["site:id"] of what is on this computer: the user's own models, and Slate's sets."""
    sets={("huggingface",repo) for s in MODEL_SETS if M.has(s["id"]) for repo,_,folder,_ in s["files"] if folder not in ("text_encoders","vae")}
    return sorted(f"{site}:{id}" for site,id in {(i["site"],i["id"]) for i in mine().values() if i.get("id")}|sets)

def version(i): return i["url"].rsplit("=",1)[-1] if i["site"]=="civitai" else i.get("sha","")
def has(got, n): return any(i["site"]==n["site"] and i["id"]==n["model"] and version(i)==str(n["version"]) for i in got.values())

def discover(bases):
    """[card] of what people like and Slate can use at full speed on this card. bases: the base models that the user has a picture model for."""
    sets={("huggingface",repo) for files in (*(s["files"] for s in MODEL_SETS),PARTS.values()) for repo,*_ in files}|{("huggingface",s["about"]) for s in MODEL_SETS}
    whole_pair=lambda c: any(f.get("mate") for f in M.hugging_files(c["id"]))  # Wan 2.2 is two files: one alone is of no use
    look=[("civitai","picture",list(BASES),lambda c:c["works"]),("huggingface","picture","",lambda c:c["base"] in BASES),
          ("civitai","video",M.ANIMATES,lambda c:c["works"]),("huggingface","video",M.ANIMATES,whole_pair)]
    if bases: look+=[("civitai","lora",list(bases),lambda c:c["base"] in bases),("huggingface","lora","",lambda c:c["base"] in bases)]
    def one(x):
        site,kind,base,good=x
        return [c for c in M.search(site,"",kind,base,)["items"] if c["fit"]=="fits" and not c.get("paid") and c["images"] and (site,c["id"]) not in sets and good(c)
                and not SHY.search(c["name"]) and plain(c["name"]) not in map(plain,bases)]  # the base model itself, packed by somebody else
    found={}
    for (_,kind,_,_),cards in zip(look,each(one,look)):
        if cards is None: continue
        nth={}  # the best of every base model first, then the second best of each: one family would fill the page otherwise
        for c in cards: nth[c["base"]]=c["nth"]=nth.get(c["base"],0)+1
        found.setdefault(kind,[]).extend(cards)
    return [c for cards in found.values() for c in sorted(cards,key=lambda c:c.pop("nth"))[:MOST]]

def each(fn, things):
    """[fn(thing)], None where a site did not answer; raises when none did."""
    lost=[]
    def one(x):
        try: return fn(x)
        except (OSError,ValueError,KeyError,M.Problem) as e: lost.append(e); return None
    with ThreadPoolExecutor(8) as ex: out=list(ex.map(one,things))
    if things and len(lost)==len(things): raise next((e for e in lost if isinstance(e,OSError)),M.Problem("The sites gave an answer that Slate Studio does not understand. Try again later."))
    each.lost+=len(lost); return out
each.lost=0

def newer():
    """{path in MODELS: its newer version, and how that one runs here} for the models that have one. Slate's own model sets come with new versions of Slate."""
    by={"civitai":{},"huggingface":{}}
    for rel,i in mine().items(): by[i["site"]].setdefault(i["id"],{})[rel]=i
    def civitai(ids):  # many in one request: Civitai refuses somebody who asks for fifty models one by one. One that its maker took away is not in the answer
        return {m["id"]:m for m in M.fetch_json(f"{M.CIVITAI}/api/v1/models?"+urlencode({"ids":ids,"limit":100,"nsfw":"true"},doseq=True))[0]["items"]}
    def hugging(ids):
        try: return {ids[0]:M.hugging_files(ids[0])}
        except urllib.error.HTTPError as e:
            if e.code in (401,403,404,410): return {}  # its maker took it away, or closed it
            raise
    ids=list(by["civitai"]); asks=[(civitai,"civitai",ids[n:n+50]) for n in range(0,len(ids),50)]+[(hugging,"huggingface",[id]) for id in by["huggingface"]]
    out={}
    for (_,site,_),now in zip(asks,each(lambda a:a[0](a[2]),asks)):
        for id,m in (now or {}).items():
            for rel,i in by[site].get(id,{}).items():
                if n:=(of_civitai if site=="civitai" else of_hugging)(m,rel,i): out[rel]={**n,"site":site,"model":id}
    return out

def of_civitai(m, rel, i):
    """The latest free version for the same base model; of its files the one most like ours, or the one that suits this computer when that does not fit.
    shortcut: makers also give variants as versions ("anime", "photo"), so the page says what it is called and leaves the choice to the user."""
    ours=next((v for v in m.get("modelVersions",[]) if str(v["id"])==version(i)),None); name=rel.rsplit("/",1)[-1]
    if not ours: return None
    side=(M.half(name,i.get("base") or "") or [""])[0]; size=(MODELS/rel).stat().st_size; best=None
    for v in M.civitai_versions(m):
        files=[f for f in v["files"] if not f["part"] and (M.half(f["name"],v["base"]) or [""])[0]==side]
        if files and not v["paid"] and v["base"]==ours.get("baseModel") and v["at"]>(ours.get("publishedAt") or "9") and (not best or v["at"]>best["at"]):
            f=min(files,key=lambda f:abs(f["size"]-size)); f=f if f["fit"]=="fits" else files[0]; best={"version":v["id"],"file":f["name"],"size":f["size"]+(f.get("mate") or {}).get("size",0),"fit":f["fit"],"name":v["name"],"at":v["at"],"about":M.plain(v["of"].get("description"),400)}
    return best

def of_hugging(files, rel, i):
    """The same file, when it is another one today.
    shortcut: not for the two halves of a Wan model, because the new ones have the names of the old ones and would be taken for them."""
    name=i.get("file") or rel.rsplit("/",1)[-1]; f=next((f for f in files if M.called(i["id"],f["name"])==name),None)
    if not f or M.half(f["name"],i["id"]) or not f["sha"] or (f["sha"]==i["sha"] if i.get("sha") else f["size"]==(MODELS/rel).stat().st_size): return None
    return {"version":f["sha"],"file":f["name"],"size":f["size"],"fit":f["fit"],"name":"","at":"","about":""}

def found(bases, again=False):
    """{"at", "items", "newer", "part"}: asked once a day, or again. part: a site did not answer, so there may be more."""
    with lock:
        d=M.stored("found.json"); sign=["free",M.hardware()["vram"],MOST,*bases]  # the word changes when the cards hold something else
        if again or d.get("sign")!=sign or time.time()-d["at"]>(DAY if not d["part"] else 600):
            each.lost=0; d={"sign":sign,"items":discover(bases),"newer":newer(),"at":time.time(),"part":each.lost>0}; M.store("found.json",d)
    got=mine()
    return {"at":d["at"],"part":d["part"],"items":d["items"],"newer":{rel:{**n,"here":has(got,n)} for rel,n in d["newer"].items() if rel in got and version(got[rel])!=str(n["version"])}}
