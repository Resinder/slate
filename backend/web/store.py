"""Slate Studio — HTTP: what there is to choose from, and models from Civitai and Hugging Face."""
from pathlib import Path
import animate, brands, draw, families, film, finds, finish, library, logo, looks, planner, poster, rig, room, stage, titles
import models as M
import pipeline as P
from config import *
from fastapi import APIRouter, Body, HTTPException
from web.common import ask_site
from web.jobs import GPU, JOBS, no_job

router=APIRouter()

@router.get("/options")
def options():
    return {"cameras":list(MOTION_EN),"shots":list(SHOTS),"angles":list(ANGLES),"lenses":list(LENSES),"lights":list(LIGHTS),"looks":LOOKS,"finishes":finish.shown(),"transitions":list(TRANSITIONS),"glides":TALK_MOVES,
            "poses":[{"name":k,"group":p["group"],"about":p["words"],"tags":p["tags"],"thing":p.get("thing"),"tall":p.get("tall",1.75)} for k,p in stage.POSES.items()],
            "actions":[{"name":k,"about":p["words"],"from":p["from"],"to":p["to"],"path":p.get("path",[0,0,0])} for k,p in stage.ACTIONS.items()],"gazes":stage.GAZES,"most_on_stage":stage.MOST,
            "fps":[{"fps":k,"about":v} for k,v in FPS_ABOUT.items()],"voice_design":VOICE_DESIGN,"voice_effects":list(VOICE_EFFECTS),"voice_how":{k:list(v) for k,v in VOICE_HOW.items()},"keys":KEYS,"kinds":planner.KINDS,"facts":library.FACTS,"look_ideas":{k:list(v) for k,v in looks.IDEAS.items()},"formats":[{"name":k,"w":w,"h":h} for k,(w,h) in FORMATS.items()],
            "upscales":["None",*film.LARGE],"captions":{k:v["about"] for k,v in titles.CAPTIONS.items()},"places":titles.PLACES,"corners":titles.CORNERS[1:],"lettering":list(titles.LETTERING),"text_sizes":{f:{k:v*x[1] for k,v in titles.TEXTS.items()} for f,x in titles.LETTERING.items()},"max_sounds":film.SOUNDS_MAX,"marks":list(logo.MARKS),"layouts":logo.LAYOUTS,"poster_sizes":[{"id":k,"name":v[0],"w":v[1],"h":v[2]} for k,v in poster.SIZES.items()],"poster_styles":poster.STYLES,"poster_sides":poster.SIDES,"langs":LANG_NAMES,"defaults":film.DEFAULTS,"max_pictures":MAX_PICTURES,"max_scenes":MAX_SCENES,"platforms":PLATFORMS,"good":families.GOOD}

@router.get("/models")
def models():
    names=draw.usable(); own=draw.best(names)
    return {"image_models":names,"image_titles":draw.titles(),"image_about":draw.told({n:m for n,m in draw.all_models().items() if n in names}),"image_auto":own[0] if len(own)==1 else "","video_models":animate.usable(),"video_titles":animate.titles(),"video_about":animate.told(),"video_auto":animate.auto(),"flows":rig.named(),"loras":rig.loras(),"voices":library.voices(),"brands":brands.listed(),"can":{k:M.has(k) for k in ("references","faces","lips","speech","steady","natural","music","effects","detail","dub","cutout","acting","pose","follow","solid","change")}}

def more_parts(path, half=False):
    """Download the text encoders, VAE and so on that a model (its path in MODELS) still needs; half: also the other half of a video model."""
    m=next((m for m in draw.all_models().values() if f"{m['folder']}/{m['file']}"==path),None)
    if m: M.fetch(Path(path).stem,[PARTS[p] for p in draw.missing(m)])
    if n:=animate.of(path):
        m=animate.all_models()[n]; M.fetch(Path(path).stem,animate.missing(n,m))
        if half and m["other"]: M.other_half(path)
M.busy=lambda: any(j["status"]=="running" for j in list(JOBS.values())); M.arrived=more_parts

def bases():
    """The base models that the picture models on this computer belong to: an add-on needs one of its own family."""
    fits={m["family"] for m in draw.all_models().values()}; return [b for b,f in draw.OF_BASE.items() if f in fits]
M.own=bases
def parts():
    """{base model: bytes} of what a model without its text encoder and VAE brings along, as far as it is not here."""
    return {b:n for b,f in draw.OF_BASE.items() if draw.FAMILIES[f].get("text") and (n:=sum(PARTS[p][3] for p in draw.missing({"whole":False,"family":f})))}
@router.get("/models/found")
def models_found(again:bool=False):
    """What else suits this computer, and newer versions of what is here. Asked from the sites once a day."""
    return ask_site(finds.found,bases(),again)
@router.get("/models/installed")
def models_installed():
    """What is there, whether Slate can work with it, and which files it still needs for that."""
    r=M.installed(); all_=draw.all_models(); path=lambda m:f"{m['folder']}/{m['file']}"; mine={path(m):m for m in all_.values()}; fits={m["family"] for m in mine.values()}
    loras={"loras/"+l["file"]:n for n,l in draw.all_loras().items() if l["family"] in fits}; loras|={f"loras/{l['id']}.safetensors":l["id"] for l in rig.loras() if l.get("only")}; use={path(m):["imgmodel",n] for n,m in all_.items()}|{p:["lora",n] for p,n in loras.items()}  # use: which choice of the rooms this is
    for i in r["items"]:
        m=mine.get(i["path"]); i["works"]=bool(m) or i["path"] in loras; i["use"]=use.get(i["path"])
        i["needs"]=[{"file":Path(PARTS[p][1]).name,"size":PARTS[p][3]} for p in (draw.missing(m) if m else [])]
        if not (i["works"] or i["mine"] or i["damaged"] or i["kind"]=="part"): i["base"]=M.base_of(i["base"] or "",i["file"]); i["unused"]=M.unused(i["kind"],i["base"],f"{i['name'] or ''} {i['file']}")
    by={i["path"]:i for i in r["items"]}
    for n,m in animate.all_models().items():  # two files, shown as one model. pair: its name; other: the file of the half that is not here
        both=[by[p] for p in animate.halves(m) if p in by]
        if not both: continue
        i=both[0]; told=next((x for x in both if x["name"]),i)
        i|={**{k:told[k] for k in ("name","by","about","base","words","images","ads","licence","url","site")},"kind":"video","works":True,"unused":None,"use":["vidmodel",n],"pair":n,"other":m["other"].rsplit("/",1)[-1],"fast":animate.fast(n,m),
            "halves":[{k:x[k] for k in ("path","file","size")} for x in both],"needs":[{"file":Path(f[1]).name,"size":f[3]} for f in animate.missing(n,m)],"size":sum(x["size"] for x in both),"fit":max((x["fit"] for x in both),key=M.FITS.index)}
        for x in both[1:]: r["items"].remove(x)
    return {**r,"bases":bases(),"families":list(draw.OF_BASE),"parts":parts(),"own":finds.here(),"rows":room.rows(r)}
@router.get("/models/search")
def models_search(site:str="civitai", q:str="", kind:str="picture", base:str="", cursor:str="", order:str="popular"): return ask_site(M.search,site,q.strip()[:200],kind,base,cursor,order)
@router.get("/models/files")
def models_files(repo:str, kind:str="lora"): return ask_site(M.hugging_models,repo,kind)
@router.get("/models/downloads")
def models_downloads(): return M.downloads()
@router.post("/models/download")
def models_download(site:str=Body(...), id:str|int=Body(...), file:str=Body("")):
    if site=="parts": ask_site(more_parts,id,True); return M.downloads()
    if site=="again": ask_site(M.renew,str(id)); return M.downloads()
    return ask_site(M.download,site,id,file)
@router.post("/models/stop/{did}")
def models_stop(did:str): M.stop(did); return M.downloads()
@router.post("/models/again/{did}")
def models_again(did:str): M.again(did); return M.downloads()
@router.post("/models/delete")
def models_delete(what:list[str]=Body(...,embed=True)):
    """what: ids of the rows of /models/installed."""
    no_job("Delete models")
    if not GPU.acquire(blocking=False): no_job("Delete models"); raise HTTPException(409,"Something is being made. Try again in a moment.")
    try: ask_site(room.clear,what,models_installed())
    finally: GPU.release()
    return models_installed()
@router.post("/models/fast")
def models_fast(name:str=Body(...), on:bool=Body(...)):
    """Say whether a video model has the speed-up built in."""
    if name not in animate.all_models(): raise HTTPException(404,"This model is not installed any more.")
    M.remember("fast:"+name,on); return models_installed()
@router.get("/models/keys")
def models_keys_work(): return M.check_keys()
@router.post("/models/keys")
def models_keys(keys:dict=Body(...)): ask_site(M.set_keys,keys); return M.has_keys()
