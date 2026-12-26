"""Slate Studio — HTTP: Slate Studio itself: setup, updates, engines, health, help."""
import os, uuid, threading, time
import api, dub, engines, film, fresh, help, pens, phones, place, report, setup, trash
import models as M
import pipeline as P
from config import FRONTEND, HERE, OUTDIR, broken
from fastapi import APIRouter, Body, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from web.common import about, ask_site
from web.jobs import JOBS, begin, no_job, running, start_job

router=APIRouter()

@router.get("/help")
def help_parts(): return {"parts":help.parts()}

@router.post("/help/ask")
def help_ask(question:str=Body(...), page:str=Body("")):
    """An answer from the help: a job when the writer can write one, else at once the parts that fit, and why (busy, writer)."""
    question=question.strip()[:500]
    if not question: raise HTTPException(400,"Write your question first.")
    fits=lambda why: {"parts":help.matching(question),"why":why}
    if M.busy(): return fits("busy")  # a render keeps the graphics card and its models
    w=setup.writer()
    if not (w["running"] and w["has"]): return fits("writer")
    def work(j):
        j["step"]="Reading the help"; P.release("comfy")
        try: got=help.answer(question,page)
        except OSError as e: print("help:",e); got=None
        return got or fits("writer")
    return start_job(uuid.uuid4().hex[:12],work)

SERVER = None  # uvicorn's, when this file is the program that runs
def restart():
    """Start Slate again once nothing runs that would be lost: only at its start it looks for programs and folders."""
    if restart.on: return
    restart.on=M.hold=True
    def work():
        while M.busy() or any(d["status"]=="running" for d in list(M.DOWNLOADS.values())): time.sleep(.5)  # the new process goes on with the downloads
        with begin: M.leaving=not M.busy()
        if not M.leaving: return work()  # a job came in between
        time.sleep(2)  # open pages hear of it, and do not say that Slate has stopped
        if SERVER: SERVER.should_exit=True
    threading.Thread(target=work,daemon=True).start()
restart.on=False; setup.changed=restart
def listen():
    """What is switched on decides who can reach the server. Its address is given to it once, at the start."""
    if not SERVER or SERVER.config.host!=setup.listens(): restart()

@router.get("/setup")
def setup_show(): return setup.status()
@router.post("/setup/get")
def setup_get(what:str=Body(...,embed=True)): ask_site(setup.get,what); return M.downloads()
@router.post("/setup/folders")
def setup_folders(folders:dict=Body(...)): ask_site(setup.set_folders,folders); return health()
@router.post("/setup/writer")
def setup_writer(model:str=Body(...,embed=True)):
    no_job("Choose another writer"); ask_site(setup.set_writer,model); return setup.status()
@router.delete("/setup/writer")
def setup_writer_remove(model:str): no_job("Delete the model"); ask_site(pens.remove,model); return setup.status()
@router.get("/setup/films")
def setup_films(): return place.status(running)
@router.post("/setup/films")
def setup_films_move(folder:str=Body(...,embed=True)):
    """Keep the films in another folder: a job that copies them, then Slate starts again."""
    no_job("Move your films"); where=ask_site(place.wish,folder)
    if restart.on: raise HTTPException(409,"Slate Studio is about to start again. Try it after that.")
    if any(d["status"]=="running" for d in M.DOWNLOADS.values()): raise HTTPException(409,"Something is being downloaded. Stop it, or wait until it is there, and then move your films.")
    if place.gone(): place.switch(where); restart(); return {}
    def work(j): place.move(where,j); restart()
    place.job=uuid.uuid4().hex[:12]; return start_job(place.job,work)
@router.delete("/setup/films")
def setup_films_forget(): no_job("Delete the old copy"); ask_site(place.forget); return place.status(running)
@router.post("/setup/restart")
def setup_restart(): restart(); return health()
@router.post("/setup/shortcut")
def setup_shortcut(): ask_site(setup.shortcut); return {"ok":True}
@router.post("/quit")
def quit():
    """End Slate and its engines, as closing its window does. Downloads go on with the next start."""
    with begin: no_job("Shut down Slate Studio"); M.leaving=bool(SERVER)
    if SERVER: threading.Timer(.5,setattr,(SERVER,"should_exit",True)).start()  # after this answer
    return {"ok":True}
@router.get("/setup/version")
def setup_version(): return ask_site(fresh.news)
@router.post("/setup/version")
def setup_update():
    """Update Slate itself. A job like any other, so nothing renders in the meantime; then Slate starts again."""
    no_job("Update Slate Studio")
    def work(j): fresh.get(lambda s: j.update(step=s)); restart()
    return start_job(uuid.uuid4().hex[:12],work)
@router.get("/setup/api")
def setup_api(): return setup.api_status()
@router.post("/setup/api")
def setup_api_open(on:bool=Body(...,embed=True)): setup.save(api_open=on); listen(); return setup.api_status()  # the gate follows at once, the address with the restart
@router.post("/setup/api/keys")
def setup_api_key(name:str=Body(...,embed=True)):
    """Make a key. This is the only time it is shown."""
    if not name.strip(): raise HTTPException(400,"Give the key a name, for example the tool that will use it.")
    return {"key":setup.new_key(name),**setup.api_status()}
@router.delete("/setup/api/keys/{id}")
def setup_api_key_remove(id:str): setup.remove_key(id); return setup.api_status()
def linked(request): return phones.status(request.url.port or 80,not SERVER or SERVER.config.host!="127.0.0.1")
@router.get("/setup/phones")
def setup_phones(request:Request): return linked(request)
@router.post("/setup/phones")
def setup_phones_open(request:Request, on:bool=Body(...,embed=True)): setup.save(phones_open=on); listen(); return linked(request)
@router.post("/setup/phones/code")
def setup_phones_code(request:Request, own:bool=Body(...,embed=True)):
    """Whether the device that uses the code on show may delete."""
    phones.for_own(own); return linked(request)
@router.post("/setup/phones/{id}")
def setup_phones_change(id:str, request:Request, name:str=Body(None), own:bool=Body(None)): phones.change(id,name,own); return linked(request)
@router.delete("/setup/phones/{id}")
def setup_phones_drop(id:str, request:Request): setup.remove_key(id,"phones"); return linked(request)
@router.get("/device")
def device(request:Request):
    """The device that asks: what it is called here, and whether it may delete."""
    x=phones.who(request.cookies.get(phones.COOKIE,"")); return {"name":x["name"] if x else "","own":not x or phones.deletes(x)}
@router.get("/pair")
def pair_page(): return FileResponse(FRONTEND/"pair.html",headers={"Cache-Control":"no-store"})
@router.post("/pair")
def pair(request:Request, code:str=Body(...,embed=True)):
    """A phone that has scanned the code gets its key, in a cookie that no script can read."""
    r=JSONResponse({"ok":True})
    if phones.who(request.cookies.get(phones.COOKIE,"")): return r  # it was connected already
    key=phones.pair(code,request.headers.get("user-agent",""))
    if not key: raise HTTPException(403,"This is not the code that is on the Setup page now. Each one works once, for ten minutes, and ends after five wrong tries.")
    r.set_cookie(phones.COOKIE,key,max_age=phones.KEEP,httponly=True,samesite="lax"); return r
@router.post("/update")
def update():
    """Update ComfyUI. A job like any other, so nothing renders in the meantime."""
    no_job("Update")
    if not engines.updater() and not setup.built(): raise HTTPException(400,"Slate Studio can only update a ComfyUI that it installed, or the portable version. Update yours the way you installed it.")
    def work(j): j["step"]="Updating ComfyUI"; engines.update() if engines.updater() else setup.renew_comfy(j)
    return start_job(uuid.uuid4().hex[:12],work)
@router.post("/engines/{what}")
def engines_do(what:str):
    if what=="start": engines.wake()
    elif what=="stop": no_job("Stop the engines"); engines.stop()
    else: raise HTTPException(404,"not found")
    return health()

RUNS=fresh.version()[0]; SINCE=time.time()  # what this program is, whatever happens to its files

def outdated():
    """Whether the program on the disk is newer than the one that runs."""
    return any(f.name.endswith(".py") and not f.name.startswith("test_") and f.stat().st_mtime>SINCE for d in (HERE,HERE/"web") for f in os.scandir(d))

def named(id, j):
    """What a page says about a job: its kind (none for a small task), what it does, the mode of a film, a title."""
    f=film.load(id); note=f or dub.load(id); kind="film" if f else "dub" if note else j.get("kind")
    return {"id":id,"kind":kind,"what":j.get("what"),"mode":(note or {}).get("mode"),"title":j.get("title") or (note or (about(m) if (m:=api.made(id)) else {})).get("title","")}

def at_work():
    """The jobs that run or wait, the running one first."""
    return [{**(n:=named(id,j)),"step":j["step"],"active":j["active"],"from":phones.other(j.get("by")),"left":film.left(f,j) if j["active"] and n["kind"]=="film" and (f:=film.load(id)) else 0}
        for id,j in sorted(JOBS.items(),key=lambda x: (not x[1].get("active"),x[1]["at"])) if j["status"]=="running"]

def lately():
    """The long jobs that ended in the last ten minutes: a page tells of them, whatever it shows."""
    out=[]
    for id,j in list(JOBS.items()):
        if j["status"] not in ("done","error") or time.time()-j["ended"]>600 or j["ended"]-j["at"]<20: continue
        n=named(id,j)
        if n["kind"]: out.append({**n,"status":j["status"],"at":j["ended"]})
    return out

@router.get("/health")
def health():
    if place.back(): restart()
    s=engines.states()  # a dead port takes seconds to refuse on Windows; the engines are watched in the background
    w=setup.writer()
    voice=next((s[v] for v in engines.VOICES if s[v]["state"] in ("ready","starting","failed")),s["voice"])
    return {"engine":s["comfy"],"voice":voice,"writer":{"name":"Ollama","state":"ready" if w["running"] else "stopped","error":"" if w["has"] or not w["running"] else f"Its model {w['model']} is not on this computer yet."},
            "needs":setup.needs(),"restarting":restart.on,"runs":RUNS,"outdated":outdated(),"jobs":at_work(),"ended":lately(),"away":place.gone(),"broken":broken(),"free":setup.disk(OUTDIR)}

@router.get("/disk")
def disk():
    """Bytes that the films, and everything else made with Slate, take on the disk, and what is free there."""
    films={p.name[:12] for p in OUTDIR.glob("*.job.json")}; size={True:0,False:0}
    for f in os.scandir(OUTDIR):
        try:
            if f.is_file(): size[f.name[:12] in films]+=f.stat().st_size
        except OSError: pass  # removed a moment ago
    return {"films":size[True],"count":len(films),"other":size[False],"deleted":sum(trash.sized(d) or 0 for d in trash.folders()),"free":setup.disk(OUTDIR)}

@router.get("/report")
def problem():
    """What somebody who helps needs to know. The page shows it to the user, who sends it or not."""
    return {"text":report.text((RUNS,fresh.version()[1]),[j for j in list(JOBS.values()) if j["error"]][-3:])}
