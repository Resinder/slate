"""Slate Studio — HTTP: logos."""
import json, re, uuid, threading
from urllib.parse import quote
import film, logo, planner, titles
import models as M
import pipeline as P
from config import OUTDIR
import cv2, numpy as np
from fastapi import APIRouter, Form, Body, File, UploadFile, HTTPException
from fastapi.responses import FileResponse, Response
from web.common import inside, receive
from web.jobs import start_job

router=APIRouter()

# A logo is <id>.png and <id>.svg; the note beside them holds its shapes and its layout, so it can be changed as long as it is there.
logo_lock=threading.Lock()
def keep_logo(jid, l, note):
    """Draw a logo again and write its files, the note last: what cannot be drawn (ValueError) changes nothing."""
    pic,line=logo.coded(logo.png(l)),logo.svg(l); film.put(OUTDIR/f"{jid}.svg",line.encode()); film.put(OUTDIR/f"{jid}.png",pic)
    film.put(OUTDIR/f"{jid}.json",json.dumps({**note,"title":note["title"] if note.get("named") else (l["name"] or note["asked"].get("topic") or "Logo")[:200],"kind":"logo","logo":l}).encode())
def read_logo(id):
    f=inside(OUTDIR,f"{id}.json") if re.fullmatch("[0-9a-f]{12}",id) else None; note=json.loads(f.read_text(encoding="utf-8")) if f else {}
    if not note.get("logo"): raise HTTPException(404,"There is no such logo.")
    return note
def show_logo(id, l): return {"id":id,"at":(OUTDIR/f"{id}.png").stat().st_mtime,**{k:v for k,v in l.items() if k!="mark"},"mark":bool(l["mark"])}

@router.post("/logo")
def logo_new(topic:str=Form(""),name:str=Form(""),tagline:str=Form(""),mark:str=Form("Symbol"),colours:int=Form(2),hues:str=Form(""),font:str=Form("Modern"),layout:str=Form("beside"),keep:bool=Form(False),file:UploadFile=File(None)):
    """topic: what the mark shows; without it and without a file the logo is the name alone. file: the user's sketch, drawn again as a clean mark, or with keep a finished mark that is only traced."""
    asked={k:v for k,v in locals().items() if isinstance(v,(str,int)) and v}|{"files":bool(file and file.filename)}; drawn=bool(file and file.filename)
    if mark not in logo.MARKS or colours not in logo.COLOURS or font not in titles.LETTERING or layout not in logo.LAYOUTS: raise HTTPException(400,"unknown choice")
    if not (topic.strip() or name.strip() or drawn): raise HTTPException(400,"Say what the logo should show, or give a name.")
    if drawn and not keep and not M.has("references"): raise HTTPException(400,"Drawing your sketch again needs FLUX.2 klein. You can download it on the Models page, or keep your picture as it is.")
    try: logo.new(None,0,name,tagline,font) if name.strip() else None  # letters that the lettering lacks: now, not after the drawing
    except ValueError as e: raise HTTPException(400,str(e))
    jid=uuid.uuid4().hex[:12]; src=None
    if drawn:
        src=receive(file,jid)
        try: ok=P.probe(src)[0]=="image"
        except RuntimeError: ok=False
        if not ok: src.unlink(); raise HTTPException(400,"This file is not a picture Slate Studio can read.")
    def work(j):
        pic=src and P.own_photo(src,OUTDIR/f"{jid}_sketch.png",clear=keep); words=logo.ask(topic,mark,colours,hues.strip()[:100],bool(src))
        if not (src and keep) and (src or topic.strip()):
            j["step"]="Drawing the mark"; pic=P.klein(words,[pic] if pic else [],logo.SIDE,logo.SIDE) if M.has("references") else P.picture(words,planner.pick_model(words,P.image_models("")),logo.SIDE,logo.SIDE)
        j["step"]="Turning it into clean shapes" if pic else "Setting the letters"
        l=logo.new(pic and cv2.imdecode(np.fromfile(pic,np.uint8),cv2.IMREAD_UNCHANGED),colours,name,tagline,font,layout); keep_logo(jid,l,{"asked":asked}); return f"{jid}.png"
    def clean():
        for f in OUTDIR.glob(f"{jid}_*"): f.unlink(missing_ok=True)
    return start_job(jid,work,done=clean,kind="logo",title=film.called(name.strip() or topic.strip()))

@router.get("/logo/{id}.zip")
def logo_kit(id:str):
    note=read_logo(id); l=note["logo"]; name=re.sub(r"[^\w -]+","",note["title"])[:80].strip() or "Logo"
    return Response(logo.kit(l),media_type="application/zip",headers={"Content-Disposition":f"attachment; filename*=UTF-8''{quote(name)}.zip"})
@router.get("/logo/{id}")
def logo_show(id:str): return show_logo(id,read_logo(id)["logo"])
@router.post("/logo/{id}")
def logo_change(id:str, change:dict=Body(...)):
    """Change its words, lettering, layout or colours: whatever logo.DEFAULTS names."""
    with logo_lock:
        note=read_logo(id)
        try: l=logo.bound({**note["logo"],**{k:v for k,v in change.items() if k in logo.DEFAULTS}}); keep_logo(id,l,note)
        except (ValueError,TypeError,AttributeError) as e: raise HTTPException(400,str(e) if type(e) is ValueError else "unknown choice")
    return show_logo(id,l)
@router.get("/logo/{id}/{on}.{ext}")
def logo_file(id:str, on:str, ext:str):
    """on: colour, black or white on a clear ground; paper: in the middle of a white square (png)."""
    l=read_logo(id)["logo"]
    if ext=="svg" and on in logo.ON: return Response(logo.svg(l,on),media_type="image/svg+xml")
    if ext=="png" and on in (*logo.ON,"paper"): return Response(logo.coded(logo.paper(l) if on=="paper" else logo.png(l,on=on)),media_type="image/png")
    raise HTTPException(404,"There is no such file.")
@router.get("/lettering/{font}.svg")
def lettering(font:str, text:str=""):
    """A name in one lettering, for choosing."""
    if font not in titles.LETTERING: raise HTTPException(404,"There is no such lettering.")
    try: return Response(logo.sample(text,font),media_type="image/svg+xml",headers={"Cache-Control":"max-age=86400"})
    except ValueError as e: raise HTTPException(404,str(e))

@router.get("/lettering/{font}.ttf")
def lettering_font(font:str):
    """The font itself: the quick preview writes with it."""
    if font not in titles.LETTERING: raise HTTPException(404,"There is no such lettering.")
    return FileResponse(titles.FONTS/titles.LETTERING[font][2],media_type="font/ttf",headers={"Cache-Control":"max-age=86400"})
