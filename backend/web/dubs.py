"""Slate Studio — HTTP: a video in another language."""
import os, re, uuid
from pathlib import Path
from typing import Literal
import dub, engines, projects, stars, titles
import models as M
import pipeline as P
from config import LANG_NAMES, OUTDIR
from fastapi import APIRouter, Form, Body, File, UploadFile, HTTPException
from fastapi.responses import Response
from web.common import receive
from web.jobs import running, start_job

router=APIRouter()

def get_dub(did):
    d=dub.load(did) if re.fullmatch("[0-9a-f]{12}",did) else None
    if not d: raise HTTPException(404,"This video does not exist any more.")
    return d
def dub_words(**langs):
    """Refuse a language that is not in the list, and to work without what dubbing needs."""
    for l in langs.values():
        if l and l not in LANG_NAMES: raise HTTPException(400,f"There is no language “{l}” here.")
    if not (M.has("dub") and engines.comfy_python()): raise HTTPException(400,"Slate Studio cannot listen yet. Download Dubbing on the Models page; ComfyUI is needed as well.")
    if not M.has("speech"): raise HTTPException(400,"Dubbing needs VoxCPM2 to speak. You can download it on the Models page.")
def new_dub(raw, name, to, lang, people, move=os.replace):
    """raw: the video or the recording, which goes with the dub (move) or stays where it is (a copy)."""
    try: kind,sound=P.probe(raw)
    except RuntimeError: sound=False
    if not sound or kind not in ("video","audio"): raise HTTPException(400,"Choose a video with sound or a recording: MP4, MOV, MKV, WEBM, MP3, WAV or M4A.")
    did=uuid.uuid4().hex[:12]; end=Path(name or "").suffix.lower()
    if kind=="audio":  # as FLAC it has a length, and a browser finds every second in it
        src=OUTDIR/f"{did}_source.flac"; told=P.ff("-i",raw,"-map","0:a:0","-map_metadata","-1","-sample_fmt","s16",src)
        d=dub.create(did,src,name or "Recording",to,lang,people,".wav" if re.search(r" Audio: (pcm_|flac|alac)",told.split("Output #")[0]) else ".mp3"); dub.save(d); return d
    src=OUTDIR/f"{did}_source{end if end in ('.mp4','.mov','.mkv','.webm','.avi','.m4v') else '.mp4'}"
    move(raw,src)
    try: P.ff_dur(src)
    except ValueError: whole=src.with_name(f"{did}_whole"); P.ff("-i",src,"-map","0:v:0","-map","0:a:0","-c","copy","-f","matroska",whole); os.replace(whole,src)  # a browser's recording does not say how long it is
    d=dub.create(did,src,name,to,lang,people); dub.save(d); return d
def dub_job(did, work, **extra):
    dub.change(did,lambda d: d.update(error=None))
    return start_job(did,work,lambda msg: dub.change(did,lambda d: d.update(error=msg)),**extra)

@router.get("/dubs")
def dubs(): fav=stars.all_(); of=projects.all_(); return {"items":[{"starred":d["id"] in fav,"project":of.get(d["id"],""),**{k:v[k] for k in ("id","title","to","src","file","sound","ready","step","error")},"lines":len(v["lines"]),"at":dub.manifest(d["id"]).stat().st_mtime} for d in dub.all_dubs() for v in (dub.view(d,running(d["id"])),)]}
@router.post("/dub")
def dub_create(file:UploadFile=File(...), to:str=Form(...), lang:str=Form(""), people:int=Form(0,ge=0,le=20), sure:bool=Form(False)):
    """Listen to a video or a recording and translate it. sure: the user says that they may use the voices."""
    if not sure: raise HTTPException(400,"Confirm first that you may use these voices.")
    if not to: raise HTTPException(400,"Choose the new language.")
    dub_words(to=to,lang=lang); raw=receive(file,"dub")
    try: d=new_dub(raw,file.filename,to,lang,people)
    finally: raw.unlink(missing_ok=True)
    dub_job(d["id"],lambda j: dub.analyse(j,d["id"])); return dub.view(d,running(d["id"]))
@router.get("/dub/{did}")
def dub_get(did:str): j=running(did); return dub.view(get_dub(did),j)
def dub_change(did, fn):
    with dub.lock:
        if running(did): raise HTTPException(409,"Slate Studio is working on this one. Stop it first, or wait until it is done.")
        d=get_dub(did)
        try: fn(d)
        except (KeyError,TypeError): raise HTTPException(400,"bad edit")
        except ValueError as e: raise HTTPException(400,str(e))
        dub.save(d)
    return dub.view(d)
@router.post("/dub/{did}")
def dub_edit(did:str, lines:list[dict]=Body([]), names:dict=Body({})): return dub_change(did,lambda d: dub.edit(d,lines,names))
@router.post("/dub/{did}/lines")
def dub_lines(did:str, what:Literal["split","join","drop","add","undo"]=Body(), line:str=Body(""), at:float=Body(0,ge=0,allow_inf_nan=False)):
    """Split, join, take out or add a line: see dub.rearrange."""
    def work(d):
        if not d["lines"] or what in ("split","join","drop") and not any(l["id"]==line for l in d["lines"]): raise ValueError("There is no such line any more.")
        dub.rearrange(d,what,line,at)
    return dub_change(did,work)
@router.get("/dub/{did}/subtitles.srt")
def dub_subtitles(did:str, of:Literal["said","text"]="said"):
    """What is said as a subtitle file: the new words, or the original ones (text)."""
    return Response(titles.srt([(l["start"],l["end"]-l["start"],l[of]) for l in get_dub(did)["lines"] if l[of]]),media_type="application/x-subrip")
@router.post("/dub/{did}/make")
def dub_make(did:str, what:str=Body("all"), line:str=Body(""), to:str=Body(""), lang:str=Body(""), people:int=Body(0,ge=0,le=20)):
    """what: all (say what is missing, then the video), say (one line again), translate (one line, or all of them, also into another language: to),
    listen (from the beginning; lang and people when Slate got them wrong)."""
    with dub.lock:
        if running(did): raise HTTPException(409,"Slate Studio is already working on this one.")
        d=get_dub(did); dub_words(to=to,lang=lang); one=next((l for l in d["lines"] if l["id"]==line),None)
        if what not in ("all","say","translate","listen"): raise HTTPException(400,"unknown work")
        if line and not one or what=="say" and not (one and one["said"]): raise HTTPException(400,"There is no line to say yet.")
        if what=="translate" and one and not one["text"]: raise HTTPException(400,"Write first what is said in the original, or write the new words yourself.")
        if what=="all" and not any(l["said"] for l in d["lines"]): raise HTTPException(400,"No line has a translation yet.")
        dub.change(did,lambda x: (x.pop("before",None),x.update(to=to if to and not one and what in ("translate","listen") else x["to"])))
        if what=="listen": dub.change(did,lambda x: x.update(lang=lang,people=people))
        dub_job(did,(lambda j: dub.analyse(j,did)) if what=="listen" else lambda j: dub.make(j,did,what,line)); return dub.view(get_dub(did),running(did))
