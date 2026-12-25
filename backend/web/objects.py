"""Slate Studio — HTTP: 3D models."""
import os, json, re, uuid
from pathlib import Path
import film, planner, projects, solid
import models as M
import pipeline as P
from config import OUTDIR
import cv2, numpy as np
from fastapi import APIRouter, Form, File, UploadFile, HTTPException
from web.common import about, inside, picture_in, swept
from web.jobs import start_job

router=APIRouter()

# A 3D model is <id>.glb, with a picture of it on a clear ground beside it: <id>.view.png. "yaw" in its note is the side to look at it from.
TURNS={"16:9":(1920,1080),"9:16":(1080,1920),"1:1":(1080,1080),"4:5":(1080,1350)}
def stands(f):
    """Whether what a picture shows already stands on a clear ground, so that nothing has to be cut out."""
    img=cv2.imdecode(np.fromfile(f,np.uint8),cv2.IMREAD_UNCHANGED); return img.ndim==3 and img.shape[2]==4 and .02<(img[...,3]<128).mean()<.999

@router.post("/object")
def object_new(topic:str=Form(""),keep:bool=Form(True),label:bool=Form(False),file:UploadFile=File(None)):
    """A 3D model of one object. file: a picture of it, made into 3D as it is, or with keep off drawn first as topic says. Without a file it is drawn from topic alone.
    label: there is print on it, so the sides that the picture does not show are cleaned of garbled letters."""
    topic=topic.strip()[:2000]; mine=bool(file and file.filename); keep=keep and mine; asked={"topic":topic,"files":mine,"label":label,**({"keep":keep} if mine else {})}
    if not M.has("solid"): raise HTTPException(400,"A 3D model needs TRELLIS.2. You can download it on the Models page.")
    if not (topic or keep): raise HTTPException(400,"Say what the object is, or choose a picture of it.")
    if mine and not keep and not M.has("references"): raise HTTPException(400,"Drawing your picture again needs FLUX.2 klein. You can download it on the Models page, or use your picture as it is.")
    if label and not M.has("references"): raise HTTPException(400,"Cleaning the other sides needs FLUX.2 klein. You can download it on the Models page.")
    if not keep and not (M.has("references") or P.image_models("")): raise HTTPException(400,"No picture model is installed yet. Download one on the Models page, or use your own picture.")
    jid=uuid.uuid4().hex[:12]; pic=picture_in(file,jid,"thing") if mine else None; title=topic or Path(file.filename).stem
    def work(j):
        src=pic
        if not keep:
            j["step"]="Drawing the object"; words=f"{topic.rstrip(' .')}. One single whole object, seen from slightly above and from the front at an angle, all of it in the picture, nothing cut off. Plain light grey background, soft even light, no shadow, nothing else"
            src=P.klein(words+(". The object is the one from image 1" if mine else ""),[pic] if mine else [],1024,1024) if M.has("references") else P.picture(words,planner.pick_model(words,P.image_models("")),1024,1024)
        if not (keep and stands(src)): j["step"]="Cutting it out"; src=P.cutout(src,OUTDIR/f"{jid}_cut.png")
        j["step"]="Making it solid"; glb,view=OUTDIR/f"{jid}_made.glb",OUTDIR/f"{jid}_made.png"; solid.make(src,glb); seen=solid.dress(src,glb,label,lambda s: j.update(step=s)); yaw=-25 if seen and seen[0]<0 else 25; solid.look(glb,view,yaw); P.check_stop()
        os.replace(view,OUTDIR/f"{jid}.view.png"); film.put(OUTDIR/f"{jid}.json",json.dumps({"title":title[:200],"kind":"object","yaw":yaw,"asked":asked}).encode()); os.replace(glb,OUTDIR/f"{jid}.glb"); return f"{jid}.glb"
    return start_job(jid,work,done=lambda: swept(jid),kind="object",title=film.called(title))

@router.post("/object/{id}/turn")
def object_turn(id:str, shape:str=Form("16:9"), seconds:int=Form(6), ground:str=Form("#e8e4dc"), yaw:float=Form(None), file:UploadFile=File(None)):
    """A video in which the model turns round once. ground: the colour behind it; file: a picture behind it instead. yaw: the side it begins with."""
    glb=inside(OUTDIR,id+".glb") if re.fullmatch("[0-9a-f]{12}",id) else None
    if not glb: raise HTTPException(404,"There is no such 3D model.")
    if shape not in TURNS or not 2<=seconds<=20 or not re.fullmatch("#[0-9a-fA-F]{6}",ground) or not -360<=(yaw or 0)<=360: raise HTTPException(400,"unknown choice")
    note=about(glb); jid=uuid.uuid4().hex[:12]; w,h=TURNS[shape]; pic=picture_in(file,jid,"ground") if file and file.filename else None; yaw=note.get("yaw",25) if yaw is None else yaw
    def work(j):
        if pic: P.ff("-i",pic,"-vf",P.fill(w,h),"-frames:v","1",back:=OUTDIR/f"{jid}_back.png"); behind=cv2.imdecode(np.fromfile(back,np.uint8),cv2.IMREAD_COLOR)
        else: behind=np.full((h,w,3),[int(ground[i:i+2],16) for i in (5,3,1)],np.uint8)
        made=OUTDIR/f"{jid}_made.mp4"; solid.turn(glb,made,seconds,w,h,behind,yaw,lambda s: j.update(step=s)); P.check_stop()
        film.put(OUTDIR/f"{jid}.json",json.dumps({"title":note["title"],"kind":"video"}).encode()); os.replace(made,OUTDIR/f"{jid}.mp4"); return f"{jid}.mp4"
    projects.follow(id,jid); return start_job(jid,work,done=lambda: swept(jid),kind="video",title=film.called(note["title"]))
