"""Slate Studio — HTTP: series, projects whose episodes have the same cast. The name of one is no part of an address: it may hold any character."""
import re, uuid
import library, planner, series
import pipeline as P
from fastapi import APIRouter, Body, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from web.common import from_library, no_room, receive
from web.jobs import GPU, running, start_job

router=APIRouter()

@router.get("/series")
def series_names(): return {"names":sorted(series.all_(),key=str.casefold)}
@router.post("/series")
def series_start(name:str=Body(...,embed=True)):
    """Make a series of a project: its people, places and things, the settings and the music of its last film."""
    from_library(series.start,name,running); return series.show(name)
@router.get("/series/one")
def series_one(name:str): return from_library(series.show,name)
@router.post("/series/change")
def series_change(name:str=Body(...), looks:dict[str,str]=Body({}), add:list[str]=Body([]), out:list[str]=Body([]), preset:str|None=Body(None)):
    """looks: how somebody looks now, {entry: look}, "" for the usual look. add, out: entries of the library. preset: its id, "" for none. What is not said stays."""
    from_library(series.change,name,looks,add,out,preset); return series.show(name)
@router.post("/series/story")
def series_story(name:str=Body(...), fid:str=Body(...), text:str=Body("")):
    """What happened in an episode, in the user's words; empty: the writer may tell it again."""
    from_library(series.user_says,name,fid,text); return series.show(name)
@router.post("/series/tell")
def series_tell(name:str=Body(...,embed=True)):
    """A job: the writer tells every episode that has no story yet, or changed since. Never one that the user told."""
    from_library(series.get,name)
    def work(j):
        if not GPU.locked(): P.release("comfy")
        try: series.tell(name,lambda text: j.update(step=text))
        except (OSError,ValueError,KeyError,TypeError,AttributeError) as e: print("series: tell:",repr(e)[:200]); raise RuntimeError("The writer (Ollama) did not answer. Check that it is running.")
        planner.meanwhile()
    return start_job(uuid.uuid4().hex[:12],work,beside=True,title="The story so far",what="write")
@router.post("/series/theme")
def series_theme(name:str=Form(...), file:UploadFile=File(None)):
    """The theme music of every new episode; without a file there is none any more."""
    from_library(series.get,name); new=None
    if file:
        raw=receive(file,f"ser_{uuid.uuid4().hex[:12]}"); wav=raw.with_name(raw.name+".wav")
        try:
            if not P.probe(raw)[1]: raise ValueError("There is no sound in this file.")
            P.own_sound(raw,wav); new=series.theme(wav,library.text(file.filename or "Theme",120),P.ff_dur(wav))
        except (ValueError,RuntimeError) as e: no_room(e); raise HTTPException(400,str(e) if isinstance(e,ValueError) else "Slate Studio cannot read this file.")
        finally: raw.unlink(missing_ok=True); wav.unlink(missing_ok=True)
    with series.lock: from_library(series.get,name); series.put(name,theme=new)
    return series.show(name)
@router.get("/series/theme/{file}")
def series_theme_file(file:str):
    f=series.folder()/file
    if not re.fullmatch(series.THEME,file) or not f.is_file(): raise HTTPException(404,"This is not there any more.")
    return FileResponse(f,headers={"X-Content-Type-Options":"nosniff"})
