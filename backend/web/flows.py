"""Slate Studio — HTTP: the user's own ComfyUI workflows."""
import os, json, re, shutil, uuid, time
from pathlib import Path
import film, flow, rig, solid
import pipeline as P
from config import OUTDIR
from fastapi import APIRouter, Form, Body, File, UploadFile, HTTPException
from web.common import KINDS, PLAIN, from_library, receive, swept
from web.jobs import start_job

router=APIRouter()

def of_flow(fn, *args):
    """A function of flow.py that may have to ask ComfyUI."""
    try: return from_library(fn,*args)
    except OSError as e: print("flow:",repr(e)[:200]); raise HTTPException(409,"ComfyUI is not ready yet. It starts together with Slate Studio, so try again in a minute.")

@router.get("/flows")
def flows(): return {"items":flow.entries()}
@router.post("/flows")
def flow_add(file:UploadFile=File(...)): return {"id":of_flow(flow.add,file.file.read(flow.BIG+1),Path(file.filename or "").stem or "Workflow")}
@router.get("/flows/{id}")
def flow_show(id:str): return {**of_flow(flow.show,id),**of_flow(rig.shown,id)}
@router.post("/flows/{id}")
def flow_rename(id:str, name:str=Body(...,embed=True)): from_library(flow.rename,id,name); return {"ok":True}
@router.delete("/flows/{id}")
def flow_delete(id:str):
    """The clip of its trial goes at once; what the trial measured stays with the workflow, for when it is brought back."""
    try: clip=((flow.get(id).get("use") or {}).get("tried") or {}).get("file")
    except (KeyError,ValueError): clip=None  # gone already, or damaged
    from_library(flow.delete,id)
    if clip: film.discard(clip)
    return {"ok":True}

@router.post("/flows/{id}/try")
def flow_try(id:str, as_:str=Body(...,alias="as"), at:dict[str,str]=Body(...), values:dict[str,str|bool|int|float]=Body({}), base:str=Body("",max_length=60)):
    """Try a workflow as a picture or video model. at: which field is what, see rig.ROLES; values: the rest of the form as it should stay; base: what its model is called, for its style add-ons. Only when the trial works is it kept."""
    d=from_library(flow.get,id); said=of_flow(flow.specs,d["graph"]); form={f["key"]:f for f in flow.fields(d["graph"],said)}
    use={"as":as_,"at":from_library(rig.checked,d["graph"],said,as_,at),"values":{k:v for k,v in values.items() if k in form and form[k]["kind"]!="seed"}}
    if base.strip() and "addon" in use["at"]: use["base"]=base.strip()
    from_library(rig.filled,d["graph"],said,use,"x",dict.fromkeys(r for r in ("first","last") if r in use["at"]),(1280,720),2)  # what does not fit is refused before it waits
    jid=uuid.uuid4().hex[:12]
    def work(j):
        got=rig.trial(j,d["graph"],said,use,OUTDIR/f"try_{jid}")
        try: old=rig.keep(id,{**use,"tried":got})
        except KeyError: film.discard(got["file"]); raise RuntimeError("This workflow was deleted meanwhile.")
        if old: film.discard(old)
        return got["file"]
    return start_job(jid,work,kind="flow",title=f"{d['name']}, a trial")
@router.delete("/flows/{id}/use")
def flow_unuse(id:str):
    """It is only for its own page again."""
    if old:=from_library(rig.keep,id,None): film.discard(old)
    return {"ok":True}

def flow_file(file, kind, jid, label):
    """An uploaded file for a field of a workflow, as ComfyUI can read it."""
    raw=receive(file,jid); wrong=HTTPException(400,f"{label}: this file is not a {kind if kind!='model' else '3D model'} Slate Studio can read."); end=Path(file.filename or "").suffix.lower()
    if kind=="model":
        if end not in (".glb",".gltf",".obj",".fbx",".stl",".ply"): raise wrong
        return raw,end
    try: what,sound=P.probe(raw)
    except RuntimeError: raise wrong
    if kind=="picture" and what=="image": out=raw.with_suffix(".png"); P.own_photo(raw,out,clear=True); return out,""
    if kind=="video" and what=="video" and (tone:=P.even(raw)+(P.sdr(raw) or "null"))!="null": out=raw.with_name(raw.name+"_own.mp4"); P.ff("-i",raw,"-map","0:v:0","-map","0:a:0?","-vf",tone,"-c:v","libx264","-preset","fast","-crf","14","-c:a","aac","-b:a","256k",out); return out,""
    if kind=="video" and what=="video" or kind=="sound" and sound: return raw,end if re.fullmatch(r"\.\w{2,5}",end) else ".mp4" if kind=="video" else ".wav"
    raise wrong

@router.post("/flows/{id}/run")
def flow_run(id:str, values:str=Form("{}"), fields:list[str]=Form([]), files:list[UploadFile]=File([])):
    """values: {key: value} as JSON, for the fields that should differ from the workflow. files go into the fields that are named in the same order."""
    try: given=json.loads(values); assert isinstance(given,dict)
    except (ValueError,AssertionError,RecursionError): raise HTTPException(400,"values must be an object")
    if len(fields)!=len(files) or len(set(fields))<len(fields): raise HTTPException(400,"every file needs a field of its own")
    d=from_library(flow.get,id); said=of_flow(flow.specs,d["graph"]); form={f["key"]:f for f in flow.fields(d["graph"],said)}; jid=uuid.uuid4().hex[:12]; own={}
    from_library(flow.fill,d["graph"],said,given,dict.fromkeys(fields,""))  # what does not fit is refused before anything is read or waits
    try:
        for key,file in zip(fields,files): own[key]=flow_file(file,form[key]["kind"],jid,form[key]["label"])
    except BaseException: swept(jid); raise
    def work(j):
        j["step"]=f"Running {d['name']}"; sent={}
        for key,(f,end) in own.items(): name=f.with_name(f.name+end) if end else f; f.replace(name); sent[key]=P.to_input(name,"flow")
        graph,used=flow.fill(d["graph"],said,given,sent); P.only("flow")
        got=[f for f in P.comfy_run(graph,3600,every=True) if f.suffix[1:].lower() in KINDS or f.suffix.lower() in PLAIN]
        if not got: raise RuntimeError("The workflow has run, but it made no picture, video, sound or 3D model that Slate Studio can show.")
        got.sort(key=lambda f: ("video","model","image","audio").index(KINDS[PLAIN.get(f.suffix.lower(),f.suffix.lower())[1:]]))  # the first stands for the run
        title=next((used[k].strip() for k,f in form.items() if f["main"] and f["kind"]=="words" and used[k].strip()),"")[:200] or d["name"]; ids=[jid]+[uuid.uuid4().hex[:12] for _ in got[1:]]; names=[]
        for i,f in reversed([*zip(ids,got)]):  # so the first is the newest, also when all are written within one tick of the clock
            j["step"]="Saving the result"; P.check_stop(); end=f.suffix.lower(); note={"title":title,"asked":{"flow":id,"values":used,"files":bool(own)}}; new=OUTDIR/f"{i}{PLAIN.get(end,end)}"; part=OUTDIR/f"{jid}_{i}{new.suffix}"
            if end in PLAIN: P.ff("-i",f,part)
            else: shutil.copy(f,part)
            kind={"audio":"music","model":"object"}.get(t:=KINDS[new.suffix[1:]],t)
            if kind=="object": solid.look(part,OUTDIR/f"{jid}_seen.png",note.setdefault("yaw",25)); os.replace(OUTDIR/f"{jid}_seen.png",OUTDIR/f"{i}.view.png")
            os.utime(part,(time.time()-ids.index(i)*.05,)*2); names.insert(0,new.name); film.put(OUTDIR/f"{i}.json",json.dumps({**note,"kind":kind}).encode()); os.replace(part,new)
        film.put(OUTDIR/f"{jid}.json",json.dumps({**json.loads((OUTDIR/f"{jid}.json").read_text(encoding="utf-8")),"made":names}).encode()); return names[0]
    return start_job(jid,work,done=lambda: swept(jid),kind="flow",title=d["name"])
