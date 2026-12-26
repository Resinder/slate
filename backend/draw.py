"""Slate Studio — draw: which picture models and style add-ons there are, told from the tensors inside the files, and the
ComfyUI graph that draws with each. Runs nothing itself: pipeline.py sends the graph, models.py knows names and downloads."""
import os, random, re
from functools import lru_cache
from pathlib import Path
from config import *
from families import FAMILIES, HF_BASES, OF_BASE
import models, remote, stills

N = lambda kind,**inputs: {"class_type":kind,"inputs":inputs}

NEGATIVE = "low quality, blurry, distorted, extra fingers, bad anatomy, text, watermark"  # for the models that listen to one (cfg above 1)

# ---------------- what is in a file ----------------
def recognise(tensors):
    """{tensor name: shape} of a model -> (its family or None, does it bring its own text encoders and VAE)."""
    s={k.removeprefix("model.diffusion_model."):v for k,v in tensors.items()}
    has=lambda *p: any(k.startswith(p) for k in tensors)
    whole=has("text_encoders.","conditioner.","cond_stage_model.") and has("vae.","first_stage_model."); fits=lambda k,n: k in s and (n is None or (*s[k],0,0)[1]==n)
    return next((n for n,f in FAMILIES.items() if (whole or "text" in f) and all(fits(*x) for x in f["file"].items())),None),whole

def recognise_lora(tensors):
    """The family an add-on was made for, or None: then it is for video, or for a model Slate cannot draw with."""
    s={k.replace(".","_"):v for k,v in tensors.items()}
    top=lambda rx: max((int(m[1]) for k in s if (m:=re.search(rx,k))),default=-1)
    single,double=top(r"single_(?:transformer_)?blocks_(\d+)_"),top(r"double_blocks_(\d+)_")
    if single>=0: double=max(double,top(r"(?<!single_)transformer_blocks_(\d+)_"))
    # shortcut: told by the number of blocks, so an add-on that touches only the first blocks of Flux.1 looks like one for klein, unless Civitai knows it (all_loras asks there first)
    if single>=0 or double>=0: return next((n for n,f in FAMILIES.items() if "blocks" in f and double<f["blocks"][0] and single<f["blocks"][1]),None)
    return next((n for n,f in FAMILIES.items() for rx,wide in f.get("lora",()) if any(re.search(rx,k) and (wide is None or wide in v) for k,v in s.items())),None)

@lru_cache(4096)
def _look(path, size, at, lora):  # size and at: a changed file is looked at again
    try: t=models.header(path)[0]
    except (OSError,ValueError): t={}
    return recognise_lora(t) if lora else recognise(t)
# a file in the ComfyUI of another computer cannot be looked into: of those Slate knows only its own, by name
NAMED = {Path(p).name:OF_BASE[b] for s in MODEL_SETS for repo,p,folder,_ in s["files"] if folder in models.MAIN for b in [next((b for rx,b in HF_BASES if re.search(rx,repo,re.I)),None)] if b}
def look(f, lora=False):
    if remote.has(f): return None if lora else (NAMED.get(f.name),False)
    st=f.stat(); return _look(str(f),st.st_size,st.st_mtime_ns,lora)

# ---------------- what is installed ----------------
def files(*folders):
    """Every safetensors file in these model folders that is not damaged: [(folder, path in it, file)]."""
    return [(d,f.relative_to(MODELS/d).as_posix(),f) for d in folders if (MODELS/d).is_dir() for f in sorted((MODELS/d).rglob("*.safetensors")) if models.whole(f)]\
        +[(d,n,MODELS/d/n) for d in folders for n in remote.names(d) if n.endswith(".safetensors") and not (MODELS/d/n).is_file()]
def plain(name): return name.replace("\\","/").removesuffix(".safetensors")

def all_models():
    """{name: {family, whole, folder, file}} of the picture models. name: the path in its folder without the extension, as films store it."""
    out={}
    for folder,rel,f in files(*models.MAIN):
        family,whole=look(f)
        if family: out.setdefault(plain(rel),{"family":family,"whole":whole and folder=="checkpoints","folder":folder,"file":rel})
    return out
def all_loras():
    out={}
    for _,rel,f in files("loras"):
        family=OF_BASE.get(models.known(rel,("loras",)).get("base")) or look(f,True)
        if family: out[plain(rel)]={"family":family,"file":rel}
    return out

def where(name):
    """The installed file of a text encoder or VAE, as a path in MODELS, or None. A text encoder may be of any precision: the names start the same."""
    own=Path(PARTS[name][1]).name; vae=PARTS[name][2]=="vae"
    hits=[(d,rel) for d,rel,f in files(*(("vae",) if vae else ("text_encoders","clip"))) if f.name==own or not vae and f.stem.startswith(name)]
    return "/".join(min(hits,key=lambda r:(Path(r[1]).name!=own,len(r[1])))) if hits else None
def part(name): w=where(name); return w and w.split("/",1)[1]  # as ComfyUI names it: the path in its folder
def missing(m):
    """The parts that a model of all_models() still needs."""
    f=FAMILIES[m["family"]]; return [] if m["whole"] else [p for p in (*f["text"],f["vae"]) if not part(p)]

def usable(lora=""):
    """Names of the models that can draw now; with lora only those it works with."""
    family=lora and all_loras().get(plain(lora),{}).get("family")
    return [n for n,m in all_models().items() if not missing(m) and (not lora or m["family"]==family)]

def best(names):
    """Those of names that Auto may take: Slate's own model, else the ones that understand whole sentences, else all.
    The older families (SDXL, SD 1.5) leave out half of what was asked and invent lettering, so nobody gets them without choosing them."""
    all_=all_models(); family=lambda n: all_.get(n,{}).get("family")
    for own in ("picture","references"):
        stems={Path(p).stem for s in models.MODEL_SETS if s["id"]==own for _,p,folder,_ in s["files"] if folder in models.MAIN}
        if hit:=[n for n in names if n.rsplit("/",1)[-1] in stems]: return hit[:1]
    return [n for n in names if family(n) and "mp" not in FAMILIES[family(n)]] or list(names)

def titles():
    """{name: how people know that model}; its file name when two models would be called the same."""
    own={Path(p).stem:s["name"] for s in models.MODEL_SETS for _,p,folder,_ in s["files"] if folder in models.MAIN}
    out={n:own.get(n.rsplit("/",1)[-1]) or models.known(n).get("name") or n for n in usable()}; all_=list(out.values())
    return {n:t if all_.count(t)==1 else n for n,t in out.items()}

def told(all_, folders=models.MAIN):
    """{name: {family, base, image}} for those of all_models() or all_loras(): what people see of them, and by which the page tells what goes together."""
    own={Path(p).stem:"set:"+s["id"] for s in models.MODEL_SETS for _,p,folder,_ in s["files"] if folder in models.MAIN}; sets=models.stored("models.json"); out={}
    for n,m in all_.items():
        i=models.known(n,folders) or sets.get(own.get(n.rsplit("/",1)[-1]),{}); base=i.get("base")
        out[n]={"family":m["family"],"base":base if OF_BASE.get(base)==m["family"] else usual(m["family"]),"image":(i.get("images") or [""])[0]}
    return out

# ---------------- how to draw ----------------
usual = lambda family: next(iter(FAMILIES[family]["bases"]))  # the base model that counts when the exact one is unknown
def settings(name, family):
    """Steps, cfg, sampler, scheduler and guidance for a model: those of its base model."""
    says=lambda rx: re.search(rx,name,re.I); base=models.known(name).get("base")
    f=FAMILIES[family]; quick,few=f.get("quick",("",{}))
    if OF_BASE.get(base)!=family: base=next((b for b,i in f["bases"].items() if "named" in i and says(i["named"])),usual(family))
    own=few if quick and says(quick) else BASES[base]
    return {"sampler":"euler","scheduler":"simple","guidance":0,**own}

def taught(name):
    """The megapixels a model draws well at, or None: it draws at any size."""
    m=all_models().get(plain(name)); return m and FAMILIES[m["family"]].get("mp")

def graph(name, prompt, w, h, lora="", weight=0.8, src=None, change=1.0, seed=None):
    """The graph that draws a picture. src: a picture in ComfyUI's input folder to redraw; change (0-1): how far to move away from it."""
    m=all_models().get(plain(name))
    if not m: raise RuntimeError(f"The picture model “{name}” is not installed. Choose another one, or download it on the Models page.")
    if lack:=missing(m): raise RuntimeError(f"The picture model “{name}” still needs {', '.join(Path(PARTS[p][1]).name for p in lack)}. Download it on the Models page.")
    f=FAMILIES[m["family"]]; how=settings(name,m["family"]); seed=random.randint(1,2**31) if seed is None else seed; change=float(change) if src else 1.0
    own=lambda rel: rel.replace("/",os.sep); k=(f["mp"]*1e6/(w*h))**0.5 if "mp" in f and not stills.NEAR[0]<=w*h/1e6/f["mp"]<=stills.NEAR[1] else 1; gw,gh=(max(256,round(x*k/16)*16) for x in (w,h))
    g={"m":N("CheckpointLoaderSimple",ckpt_name=own(m["file"])) if m["folder"]=="checkpoints" else N("UNETLoader",unet_name=own(m["file"]),weight_dtype="default")}
    model,clip,vae=["m",0],["m",1],["m",2]
    if not m["whole"]:
        text=[own(part(p)) for p in f["text"]]; clip,vae=["c",0],["v",0]; g["v"]=N("VAELoader",vae_name=own(part(f["vae"])))
        g["c"]=N("CLIPLoader",clip_name=text[0],type=f["type"],device="default") if len(text)==1 else N("DualCLIPLoader",clip_name1=text[0],clip_name2=text[1],type=f["type"],device="default")
    if lora:
        l=all_loras().get(plain(lora))
        if not l: raise RuntimeError(f"The style add-on “{lora}” is not installed. Choose another one, or download it on the Models page.")
        g["lo"]=N("LoraLoader",model=model,clip=clip,lora_name=own(l["file"]),strength_model=float(weight),strength_clip=float(weight)); model,clip=["lo",0],["lo",1]
    if "through" in f: kind,more=f["through"]; g["x"]=N(kind,model=model,**more); model=["x",0]
    g["p"]=N("CLIPTextEncode",clip=clip,text=prompt); pos=["p",0]
    g["n"]=N("CLIPTextEncode",clip=clip,text=f.get("without",NEGATIVE)) if how["cfg"]>1 else N("ConditioningZeroOut",conditioning=["p",0])
    if how["guidance"]: g["fg"]=N("FluxGuidance",conditioning=pos,guidance=how["guidance"]); pos=["fg",0]
    if src: g|={"i":N("LoadImage",image=src),"is":N("ImageScale",image=["i",0],upscale_method="lanczos",width=gw,height=gh,crop="center"),"l":N("VAEEncode",pixels=["is",0],vae=vae)}
    else: g["l"]=N(f["latent"],width=gw,height=gh,batch_size=1)
    if f.get("by_size"):  # a redraw takes the last part of a longer row of steps, as KSampler does
        change=max(change,0.05)
        g|={"s":N("Flux2Scheduler",steps=round(how["steps"]/change),width=gw,height=gh),"sd":N("SplitSigmasDenoise",sigmas=["s",0],denoise=change),"k":N("KSamplerSelect",sampler_name=how["sampler"]),
            "r":N("RandomNoise",noise_seed=seed),"cg":N("CFGGuider",model=model,positive=pos,negative=["n",0],cfg=float(how["cfg"])),
            "a":N("SamplerCustomAdvanced",noise=["r",0],guider=["cg",0],sampler=["k",0],sigmas=["sd",1],latent_image=["l",0])}
    else: g["a"]=N("KSampler",model=model,seed=seed,steps=how["steps"],cfg=float(how["cfg"]),sampler_name=how["sampler"],scheduler=how["scheduler"],positive=pos,negative=["n",0],latent_image=["l",0],denoise=change)
    g["d"]=N("VAEDecode",samples=["a",0],vae=vae); last=["d",0]
    if (gw,gh)!=(w,h): g["fit"]=N("ImageScale",image=last,upscale_method="lanczos",width=int(w),height=int(h),crop="center"); last=["fit",0]
    g["o"]=N("SaveImage",images=last,filename_prefix="slate_still")
    return g
