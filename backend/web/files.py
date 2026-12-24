"""Slate Studio — HTTP: everything that was made: the files, the list, deleting and bringing back."""
import re, time
import dub, film, trash
import pipeline as P
from config import OUTDIR
from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse, FileResponse, Response
from web.common import KINDS, about, inside
from web.jobs import running

router=APIRouter()

@router.get("/outputs/{name}")
def out(name:str):
    f=inside(OUTDIR,name); return FileResponse(f) if f else JSONResponse({"error":"not found"},status_code=404)

@router.get("/wave/{name}")
def wave(name:str):
    """A sound as a picture: how loud it is from beginning to end."""
    f=inside(OUTDIR,name)
    if not f or KINDS.get(f.suffix[1:])!="audio": raise HTTPException(404,"There is no such sound.")
    lines="".join(f"M{i+.5} {50-48*max(p,.03):.1f}V{50+48*max(p,.03):.1f}" for i,p in enumerate(P.peaks(f)))
    return Response(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 90 100" preserveAspectRatio="none"><path d="{lines}" fill="none" stroke="#ffcb3d" stroke-width="3" stroke-linecap="round" vector-effect="non-scaling-stroke"/></svg>',
                    media_type="image/svg+xml",headers={"Cache-Control":"max-age=31536000, immutable"})  # a result never changes under its name

@router.get("/gallery")
def gallery():
    """Everything made outside a film (id.ext), newest first. Films have their own list."""
    items=[]
    for f in sorted(OUTDIR.glob("*.*"), key=lambda p:p.stat().st_mtime, reverse=True):
        t=KINDS.get(f.suffix.lower()[1:])
        if t and re.fullmatch("[0-9a-f]{12}",f.stem) and not film.manifest(f.stem).exists():
            items.append({"id":f.stem,"file":f.name,"type":t,"at":f.stat().st_mtime,**about(f)})
    return {"items":items}

@router.delete("/item/{id}")
def delete_item(id:str):
    """Delete a film or a quick-create output with every file made for it. For a month it can be brought back."""
    if not re.fullmatch("[0-9a-f]{12}",id): raise HTTPException(400,"bad id")
    if running(id): raise HTTPException(409,"Stop the render first.")
    for n in range(15):  # the browser needs a moment to let go of what it was playing
        with film.lock, dub.lock:
            if trash.put(id): return {"ok":True}
        time.sleep(.2)
    raise HTTPException(409,"It was not deleted: a file of it is open in another program.")
@router.get("/deleted")
def deleted(): return {"items":trash.items()}
@router.post("/deleted/{id}/restore")
def restore(id:str):
    if not re.fullmatch("[0-9a-f]{12}",id) or not (trash.DIR/id).is_dir(): raise HTTPException(404,"This is not there any more.")
    with film.lock, dub.lock:
        if not trash.back(id): raise HTTPException(409,"It was not restored: a file of it is open in another program.")
    return {"ok":True}
@router.delete("/deleted")
def empty(): trash.empty(); return {"ok":not trash.items()}
