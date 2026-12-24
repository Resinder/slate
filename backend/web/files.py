"""Slate Studio — HTTP: everything that was made: the files, the list, deleting and bringing back."""
import json, os, re, time
import dub, film, trash
import pipeline as P
from config import OUTDIR
from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import JSONResponse, FileResponse, Response
from web.common import KINDS, about, inside
from web.jobs import running
from web.logos import logo_lock
from web.posters import poster_lock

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

@router.post("/item/{id}/name")
def name_item(id:str, title:str=Body(...,embed=True)):
    """Give a film, a dubbed video or anything else that was made a name of the user's own. It keeps its place in the lists, which go by the last change."""
    if not re.fullmatch("[0-9a-f]{12}",id): raise HTTPException(400,"bad id")
    title=" ".join(title.split())[:120]
    if not title: raise HTTPException(400,"Give it a name.")
    if running(id): raise HTTPException(409,"It is being worked on. Rename it when that is done.")
    def dated(f, write): at=f.stat(); write(); os.utime(f,ns=(at.st_atime_ns,at.st_mtime_ns))
    with film.lock:
        if (f:=film.manifest(id)).is_file(): dated(f,lambda: film.save({**film.load(id),"title":title})); return {"title":title}
    with dub.lock:
        if whole:=(f:=dub.manifest(id)).is_file(): dated(f,lambda: dub.change(id,lambda d: d.update(title=title)))
    made=next((f for f in OUTDIR.glob(f"{id}.*") if f.stem==id and f.suffix.lower()[1:] in KINDS),None)
    if made:
        with logo_lock, poster_lock:  # both write the same note when a design changes
            try: d=json.loads((note:=made.with_suffix(".json")).read_text(encoding="utf-8"))
            except (OSError,ValueError): d={}  # made before notes were kept
            if d.get("title") and not d.get("named"): d.setdefault("asked",{"topic":d["title"]})
            film.put(note,json.dumps({"kind":about(made)["kind"],**d,"title":title,"named":True}).encode())
    elif not whole: raise HTTPException(404,"This is not there any more.")
    return {"title":title}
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
