"""Slate Studio — draw: which picture models and style add-ons there are, told from the tensors inside the files, and the
ComfyUI graph that draws with each. Runs nothing itself: pipeline.py sends the graph, models.py knows names and downloads."""
import os, random, re
from functools import lru_cache
from pathlib import Path
from config import *
import models, stills

N = lambda kind,**inputs: {"class_type":kind,"inputs":inputs}

# text, vae: the parts it needs (names in PARTS); type: what ComfyUI calls its text encoder; base: how to draw when the exact
# model is unknown; mp: the megapixels it was taught on (it draws at that size and the picture is scaled; others draw at any size)
FAMILIES = {
    "zimage": {"text":("qwen_3_4b",),"type":"lumina2","vae":"ae","latent":"EmptySD3LatentImage","base":"ZImageTurbo"},
    "klein4": {"text":("qwen_3_4b",),"type":"flux2","vae":"flux2-vae","latent":"EmptyFlux2LatentImage","base":"Flux.2 Klein 4B"},
    "klein9": {"text":("qwen_3_8b",),"type":"flux2","vae":"flux2-vae","latent":"EmptyFlux2LatentImage","base":"Flux.2 Klein 9B"},
    "flux":   {"text":("t5xxl","clip_l"),"type":"flux","vae":"ae","latent":"EmptySD3LatentImage","base":"Flux.1 D"},
    "sdxl":   {"latent":"EmptyLatentImage","base":"SDXL 1.0","mp":1.05},
    "sd15":   {"latent":"EmptyLatentImage","base":"SD 1.5","mp":0.4},
}
OF_BASE = {"ZImageTurbo":"zimage","ZImageBase":"zimage","Flux.2 Klein 4B":"klein4","Flux.2 Klein 4B-base":"klein4","Flux.2 Klein 9B":"klein9","Flux.2 Klein 9B-base":"klein9",
    "Flux.1 D":"flux","Flux.1 S":"flux","SDXL 1.0":"sdxl","Illustrious":"sdxl","Pony":"sdxl","NoobAI":"sdxl","SD 1.5":"sd15"}  # base model, as Civitai names it -> family
NEGATIVE = "low quality, blurry, distorted, extra fingers, bad anatomy, text, watermark"  # for the models that listen to one (cfg above 1)

# ---------------- what is in a file ----------------
def recognise(tensors):
    """{tensor name: shape} of a model -> (its family or None, does it bring its own text encoders and VAE)."""
    s={k.removeprefix("model.diffusion_model."):v for k,v in tensors.items()}
    has=lambda *p: any(k.startswith(p) for k in tensors); wide=lambda k: (*s.get(k,()),0,0)[1]
    whole=has("text_encoders.","conditioner.","cond_stage_model.") and has("vae.","first_stage_model."); text=wide("txt_in.weight")
    if wide("cap_embedder.1.weight")==2560 and "cap_pad_token" in s: return "zimage",whole
    if wide("img_in.weight")==128 and text in (7680,12288): return "klein4" if text==7680 else "klein9",whole
    if wide("img_in.weight")==64 and text==4096 and "vector_in.in_layer.weight" in s: return "flux",whole
    if wide("input_blocks.0.0.weight")==4 and whole:  # 9 channels: for retouching only
        return {2048:"sdxl",768:"sd15"}.get(wide("input_blocks.4.1.transformer_blocks.0.attn2.to_k.weight")),whole
    return None,whole

def recognise_lora(tensors):
    """The family an add-on was made for, or None: then it is for video, or for a model Slate cannot draw with."""
    s={k.replace(".","_"):v for k,v in tensors.items()}
    top=lambda rx: max((int(m[1]) for k in s if (m:=re.search(rx,k))),default=-1)
    single,double=top(r"single_(?:transformer_)?blocks_(\d+)_"),top(r"double_blocks_(\d+)_")
    if single>=0: double=max(double,top(r"(?<!single_)transformer_blocks_(\d+)_"))
    # shortcut: told by the number of blocks, so an add-on that touches only the first blocks of Flux.1 looks like one for klein, unless Civitai knows it (all_loras asks there first)
    if single>=0 or double>=0: return "flux" if single>23 or double>7 else "klein9" if single>19 or double>4 else "klein4"
    if top(r"(?:^|_)layers_(\d+)_(?:attention|adaLN_modulation|feed_forward)")>=0 and any(3840 in v for v in s.values()): return "zimage"
    for k,v in s.items():
        if len(v)>1 and re.search(r"(input|output|middle|down|up|mid)_block.*attn2_to_k_(lora_down|lora_A)",k): return {2048:"sdxl",768:"sd15"}.get(v[1])
    return "sdxl" if any(k.startswith("lora_te2_") for k in s) else None

@lru_cache(4096)
def _look(path, size, at, lora):  # size and at: a changed file is looked at again
    try: t=models.header(path)[0]
    except (OSError,ValueError): t={}
    return recognise_lora(t) if lora else recognise(t)
def look(f, lora=False): st=f.stat(); return _look(str(f),st.st_size,st.st_mtime_ns,lora)

# ---------------- what is installed ----------------
def files(*folders):
    """Every safetensors file in these model folders that is not damaged: [(folder, path in it, file)]."""
    return [(d,f.relative_to(MODELS/d).as_posix(),f) for d in folders if (MODELS/d).is_dir() for f in sorted((MODELS/d).rglob("*.safetensors")) if models.whole(f)]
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
        out[n]={"family":m["family"],"base":base if OF_BASE.get(base)==m["family"] else FAMILIES[m["family"]]["base"],"image":(i.get("images") or [""])[0]}
    return out

# ---------------- how to draw ----------------
def settings(name, family):
    """Steps, cfg, sampler, scheduler and guidance for a model: those of its base model."""
    says=lambda rx: re.search(rx,name,re.I); base=models.known(name).get("base")
    if OF_BASE.get(base)!=family:
        base=FAMILIES[family]["base"]
        if family=="zimage" and says("base") and not says("turbo"): base="ZImageBase"
        if family=="flux" and says("schnell"): base="Flux.1 S"
        if family in ("klein4","klein9") and says("base"): base+="-base"
    own=BASES[base]
    if family=="sdxl" and says("lightning|hyper|turbo|dmd|lcm"): own={"steps":8,"cfg":2}  # made for few steps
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
    g["p"]=N("CLIPTextEncode",clip=clip,text=prompt); pos=["p",0]
    g["n"]=N("CLIPTextEncode",clip=clip,text=NEGATIVE) if how["cfg"]>1 else N("ConditioningZeroOut",conditioning=["p",0])
    if how["guidance"]: g["fg"]=N("FluxGuidance",conditioning=pos,guidance=how["guidance"]); pos=["fg",0]
    if src: g|={"i":N("LoadImage",image=src),"is":N("ImageScale",image=["i",0],upscale_method="lanczos",width=gw,height=gh,crop="center"),"l":N("VAEEncode",pixels=["is",0],vae=vae)}
    else: g["l"]=N(f["latent"],width=gw,height=gh,batch_size=1)
    if f["latent"]=="EmptyFlux2LatentImage":  # its steps depend on the size of the picture. A redraw takes the last part of a longer row of steps, as KSampler does
        change=max(change,0.05)
        g|={"s":N("Flux2Scheduler",steps=round(how["steps"]/change),width=gw,height=gh),"sd":N("SplitSigmasDenoise",sigmas=["s",0],denoise=change),"k":N("KSamplerSelect",sampler_name=how["sampler"]),
            "r":N("RandomNoise",noise_seed=seed),"cg":N("CFGGuider",model=model,positive=pos,negative=["n",0],cfg=float(how["cfg"])),
            "a":N("SamplerCustomAdvanced",noise=["r",0],guider=["cg",0],sampler=["k",0],sigmas=["sd",1],latent_image=["l",0])}
    else: g["a"]=N("KSampler",model=model,seed=seed,steps=how["steps"],cfg=float(how["cfg"]),sampler_name=how["sampler"],scheduler=how["scheduler"],positive=pos,negative=["n",0],latent_image=["l",0],denoise=change)
    g["d"]=N("VAEDecode",samples=["a",0],vae=vae); last=["d",0]
    if (gw,gh)!=(w,h): g["fit"]=N("ImageScale",image=last,upscale_method="lanczos",width=int(w),height=int(h),crop="center"); last=["fit",0]
    g["o"]=N("SaveImage",images=last,filename_prefix="slate_still")
    return g
