"""Slate Studio — animate: what brings a picture to life. Slate's own Wan 2.2, LTX-2, or a Wan 2.2 image-to-video model of the user. Such a model is two files, one for the strong noise (high) and one
for the rest (low). Tells from the files which belong together and what they still need; the graph itself is in pipeline.py."""
import re
from functools import lru_cache
from pathlib import Path
from config import *
import draw, models, remote

SET = next(s for s in MODEL_SETS if s["id"]=="video")
QUICK = "ltx-2"  # what a film calls LTX-2 when it animates, and not only moves lips
OWN = {Path(p).name for s in MODEL_SETS for _,p,folder,_ in s["files"] if folder in models.MAIN}  # Slate's own; they have their place in the sets
FAST = re.compile(r"distill|lightx2v|light(ning|speed)|(?<!\d)[48][ _-]?steps?|rapid|turbo",re.I)

@lru_cache(4096)
def _wan(path, size, at):  # size and at: a changed file is looked at again
    """Takes noise, a mask and a picture (36 channels), and no separate look at the picture as Wan 2.1 does: half of Wan 2.2 image to video."""
    try: s={k.removeprefix("model.diffusion_model."):v for k,v in models.header(path)[0].items()}
    except (OSError,ValueError): return False
    return s.get("patch_embedding.weight",[])[:2]==[5120,36] and not any(k.startswith("img_emb.") for k in s)

def all_models():
    """{name: {high, low: (folder, path in it) or None, other: the path of a half that is not here}}. name: the high half's path without the extension, as films store it."""
    found={"high":{},"low":{}}; out={}
    for folder,rel,f in draw.files("diffusion_models","unet"):
        if remote.has(f): continue
        st=f.stat()
        if f.name in OWN or not _wan(str(f),st.st_size,st.st_mtime_ns) or not (h:=models.half(rel,"wan2.2")): continue  # high and low look the same inside: only names tell
        found[h[0]].setdefault(rel.lower(),((folder,rel),h[1]))
    for own,other in found["high"].values():
        low=found["low"].pop(other.lower(),None); out[draw.plain(own[1])]={"high":own,"low":low and low[0],"other":"" if low else other}
    for own,other in found["low"].values(): out[draw.plain(other)]={"high":None,"low":own,"other":other}
    return out

def halves(m): return [f"{x[0]}/{x[1]}" for x in (m["high"],m["low"]) if x]  # their paths in MODELS
def of(path): return next((n for n,m in all_models().items() if path in halves(m)),None)
def about(m): return next((i for p in halves(m) if (i:=models.known(p.split("/",1)[1]))),{})

def fast(name, m):
    """Is the speed-up built in (4 steps)? The user knows best; until they say so, the name tells."""
    said=models.stored("models.json").get("fast:"+name)
    return bool(FAST.search(f"{name} {about(m).get('name') or ''}")) if said is None else said
def missing(name, m):
    """What it still needs besides its two halves, as MODEL_SETS lists files."""
    return [f for f in SET["files"] if f[2] not in models.MAIN and not (f[2]=="loras" and fast(name,m)) and not models.there(MODELS/f[2]/Path(f[1]).name)]

def usable(): return [n for n,m in all_models().items() if m["high"] and m["low"] and not missing(n,m)]+[QUICK]*models.has("quick")
RISES = ("aerial","crane up")  # tried on a card: LTX-2 climbs, Wan 2.2 stays where it is. Sideways LTX-2 loses the place, so that stays with Wan
def films(model, move, roomy):
    """The model for a scene with this camera move, as pick() takes it. What the user chose stays. roomy: its first picture is wide, see config.STARTS."""
    return QUICK if model in ("","auto") and move in RISES and roomy and models.has("quick") else model
def titles():
    """{name: how people know that model}; its file name when two models would be called the same."""
    all_=all_models(); out={n:"LTX-2" if n==QUICK else about(all_[n]).get("name") or n for n in usable()}; names=list(out.values())
    return {n:t if names.count(t)==1 else n for n,t in out.items()}

def told():
    """{name: {base, image}} for titles(): what people see of them, like draw.told."""
    all_=all_models(); return {n:{"base":"LTX-2" if n==QUICK else i.get("base"),"image":(i.get("images") or [""])[0]} for n in usable() for i in [models.stored("models.json").get("set:quick",{}) if n==QUICK else about(all_[n])]}
def auto():
    """The name of what pick() takes when nobody chose."""
    return "Wan 2.2" if models.has("video") or not (own:=usable()) else titles()[own[0]]

def pick(model="auto"):
    """The files to animate with: {high, low, fast}, QUICK, or None for Slate's own Wan. auto: that one, or without it a model of the user, or LTX-2."""
    if model in ("","auto"):
        if models.has("video") or not (own:=usable()): return None
        model=own[0]
    if model==QUICK:
        if not models.has("quick"): raise RuntimeError("LTX-2 video is not installed. Choose another video model, or download it on the Models page.")
        return QUICK
    m=all_models().get(model)
    if not m: raise RuntimeError(f"The video model “{model}” is not installed. Choose another one, or download it on the Models page.")
    if lack:=([m["other"]] if m["other"] else [])+[Path(f[1]).name for f in missing(model,m)]:
        raise RuntimeError(f"The video model “{model}” still needs {', '.join(lack)}. Download it on the Models page.")
    return {"high":m["high"][1],"low":m["low"][1],"fast":fast(model,m)}
