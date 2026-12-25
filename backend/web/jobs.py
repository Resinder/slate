"""Slate Studio — HTTP: the job queue: one at a time, because there is one graphics card; and the memory it may use."""
import contextlib, os, re, threading, time, traceback
import engines
import models as M
import pipeline as P
import planner
import report
from awake import awake
from config import MIN_FREE_RAM
import psutil
from fastapi import APIRouter, HTTPException

router=APIRouter()
JOBS={}

GPU = threading.Lock(); begin = threading.Lock()
def running(jid): j=JOBS.get(jid); return j if j and j["status"]=="running" else None

def watch_memory(j, every=1):
    """Makes room when the computer is about to run out of memory, and stops the job when that does not help: a full memory freezes the whole computer."""
    low=0; step=""
    while j["active"]:
        low=low+1 if psutil.virtual_memory().available<MIN_FREE_RAM else 0
        if step and not P.LOW.is_set():
            if j["step"]==ROOM: j["step"]=step  # not when the user has cancelled it
            step=""
        if low>=(45 if step else 3):  # ComfyUI needs some seconds to stop and to give its memory back
            if not P.YIELDS.is_set(): j["step"]=step or j["step"]; j["starved"]=True; P.STOP.set(); return
            P.YIELDS.clear(); P.LOW.set(); step=j["step"]; j["step"]=ROOM
        time.sleep(every)
ROOM="Low on memory: making room, then going on"

def hungry():
    """The other programs that use the most memory, as a sentence."""
    ours={os.getpid(),*(p.pid for p in engines.children(psutil.Process()))}; use={}
    for p in psutil.process_iter(["name","memory_info"]):
        name=(p.info["name"] or "").removesuffix(".exe"); m=p.info["memory_info"]
        if m and p.pid not in ours and not re.match("python|svchost|system|memory compression|memcompression",name,re.I): use[name]=use.get(name,0)+getattr(m,"private",m.rss)
    top=[f"{n[:1].upper()+n[1:]} ({b/2**30:.0f} GB)" for n,b in sorted(use.items(),key=lambda x:-x[1])[:2] if b>2**30]
    return f" Most of the rest is used by {' and '.join(top)}." if top else ""

mine = threading.local()  # .j: the job that this thread does
def meanwhile(words=0):
    j=getattr(mine,"j",None)
    if not j: return
    if j["cancel"] or not j["beside"] and P.STOP.is_set(): raise P.Cancelled()
    if words>=100 and not P.LOW.is_set(): j["step"]=re.sub(r", \d+ words so far$","",j["step"])+f", {words} words so far"
planner.meanwhile=meanwhile

def start_job(jid, fn, failed=lambda msg:None, done=lambda:None, beside=False, **extra):
    """beside: it only writes, so it does not wait until the graphics card is free."""
    with begin:
        if running(jid): raise HTTPException(409,"This is being worked on.")  # a double click
        j=JOBS[jid]={"status":"running","step":"Waiting for the current job to finish","result":None,"error":None,"active":False,"cancel":False,"beside":beside,"at":time.time(),**extra}
    name=(j.get("kind") or "").capitalize()  # only what takes long has one
    def work():
        end="error"
        with contextlib.nullcontext() if beside else GPU, awake("Making something"):
            mine.j=j; began=time.time(); beside or P.STOP.clear(); j["active"]=True
            if not beside: threading.Thread(target=watch_memory,args=(j,),daemon=True).start()
            try:
                if j["cancel"]: raise P.Cancelled()
                name and report.say(f"{name}: started"); j["step"]="Starting"; j["result"]=fn(j); end="done"
            except P.Cancelled:
                if j.get("starved") and not j["cancel"]:
                    P.release("comfy"); j["error"]=f"Stopped at “{j['step']}”: this computer was almost out of memory.{hungry()} Close other programs, or choose a smaller format or shorter scenes, and render again. What is finished is kept."
                    failed(j["error"])
                end="error" if j["error"] else "cancelled"
            except Exception as e:
                traceback.print_exc(); j["error"]=str(e)[:600] or repr(e); failed(j["error"])
            finally:
                try:
                    if j["error"]: report.say(f"{name or 'A task'}: failed. {j['error']}")
                    elif name: report.say(f"{name}: {'stopped' if end=='cancelled' else 'finished'} after {time.time()-began:.0f} s")
                    if engines.watching.is_set() and not beside: engines.tidy(0)  # what is worth keeping is copied by now; tests and scripts leave the folders alone
                finally:
                    try: done()
                    finally: j["ended"]=time.time(); j["status"]=end; j["active"]=False  # last: who sees the end finds nothing half cleared away
    threading.Thread(target=work,daemon=True).start()
    return {"job_id":jid}

@router.post("/cancel/{jid}")
def cancel(jid:str):
    j=running(jid)
    if j:
        j["cancel"]=True; j["step"]="Stopping"
        if j["active"] and not j["beside"]: P.STOP.set()
    return {"ok":bool(j)}

@router.get("/status/{jid}")
def status(jid:str): return JOBS.get(jid) or {"status":"unknown"}

def no_job(what):
    if M.busy(): raise HTTPException(409,f"A render is running. {what} when it is done.")
