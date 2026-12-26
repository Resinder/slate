"""Slate Studio — HTTP: paint over a part of a picture and have only that drawn anew. The result is a picture to look at first; the page then puts it where the old one was."""
import json, re, shutil, uuid
import film, paint, projects
import models as M
import pipeline as P
from config import OUTDIR, mtime
import cv2
from fastapi import APIRouter, Body, File, Form, HTTPException, UploadFile
from web.common import picture_at, picture_in, swept
from web.films import get_film, idle, shown
from web.jobs import start_job

router=APIRouter()

def painted(file):
    f=OUTDIR/file
    if not re.fullmatch(r"paint_[0-9a-f]{12}\.png",file) or not f.is_file(): raise HTTPException(404,"This picture is not there any more. Have it drawn once more.")
    return f

@router.post("/paint")
def paint_over(mask:UploadFile=File(...), words:str=Form(""), name:str=Form(""), file:UploadFile|None=File(None)):
    """Draw a part of a picture anew. mask: a picture that is white where it should change and black elsewhere. words: what should be there; without them, what stands there is taken out.
    name: the picture as the page knows it, a name in outputs or /library/<entry>/<name>; or file, one that is uploaded. A job; its result is the name of a new picture in outputs, one of the last ten: nothing else has changed yet."""
    if not M.has("references"): raise HTTPException(400,"Painting over a picture needs FLUX.2 klein. You can download it on the Models page.")
    jid=uuid.uuid4().hex[:12]
    try: im,m=paint.opened(picture_in(file,jid,"own") if file and file.filename else picture_at(name),picture_in(mask,jid,"mask"))
    except ValueError as e: raise HTTPException(400,str(e))
    finally: swept(jid)
    def work(j):
        said=words.strip()[:1000]
        if said: j["step"]="Reading your words"; said=P.in_english(said)
        j["step"]="Drawing the part"; new=paint.over(im,m,said,OUTDIR/jid); P.check_stop()
        old=sorted(OUTDIR.glob("paint_*.png"),key=mtime)[:-9]; film.put(OUTDIR/f"paint_{jid}.png",cv2.imencode(".png",new)[1].tobytes())
        for f in old: film.discard(f.name)
        return f"paint_{jid}.png"
    return start_job(jid,work,done=lambda: swept(jid))

@router.post("/paint/keep")
def paint_keep(file:str=Body(...), title:str=Body(""), of:str=Body("")):
    """Keep a result as a picture of its own. of: the id of the one it was made from; the new one goes into the same project."""
    f=painted(file); id=uuid.uuid4().hex[:12]; film.put(OUTDIR/f"{id}.json",json.dumps({"title":" ".join(title.split())[:120] or "Painted over","named":True,"kind":"image"}).encode())
    shutil.copy(f,part:=OUTDIR/f"{id}_made.png"); part.replace(OUTDIR/f"{id}.png")
    if of: projects.follow(of,id)
    return {"id":id}

@router.post("/film/{fid}/painted")
def film_painted(fid:str, scene:str=Body(...), file:str=Body(...), of:str=Body(...)):
    """Make a result the picture of a scene, or of somebody in the cast. of: the picture it was made from; when there is another one by now, that stays."""
    with film.lock:
        idle(fid); ctx=get_film(fid); f=painted(file); s=next((s for s in ctx["scenes"] if s["id"]==scene),None); x=s or next((c for c in ctx["cast"] if c["id"]==scene),None)
        if not x: raise HTTPException(404,"This scene does not exist any more.")
        if x["image"]!=of: raise HTTPException(409,"There is another picture here by now. Paint over that one.")
        was=film.snapshot(ctx); x["image"]=film.keep_picture(ctx,scene,f)
        if s:
            if of in (s.get("shape") or {}): s["shape"]={x["image"]:s["shape"][of]}
            film.image_changed(s)
        else: film.redrawn(ctx,x)
        film.save(ctx)
    return shown(ctx,was)
