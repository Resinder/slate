"""Slate Studio — HTTP: everything that was made: the files, the list, deleting and bringing back."""
import json, os, re, shutil, uuid
import brands, dub, film, flow, library, presets, projects, series, stars, trash
import pipeline as P
from config import OUTDIR, mtime, read_note
from fastapi import APIRouter, Body, HTTPException, Query
from fastapi.responses import FileResponse, Response
from web.common import KINDS, Answer, about, from_library, inside, let_go
from web.jobs import running
from web.logos import logo_lock
from web.posters import poster_lock

router=APIRouter()

@router.get("/outputs/{name}")
def out(name:str):
    f=inside(OUTDIR,name); return FileResponse(f) if f else Answer({"error":"not found"},status_code=404)

@router.get("/wave/{name}")
def wave(name:str, n:int=Query(90,ge=8,le=1500), c:str=Query("ffcb3d",pattern="^[0-9a-f]{6}$")):
    """A sound as a picture: how loud it is from beginning to end, in n lines of the colour c."""
    f=inside(OUTDIR,name)
    if not f or KINDS.get(f.suffix[1:])!="audio": raise HTTPException(404,"There is no such sound.")
    lines="".join(f"M{i+.5} {50-48*max(p,.03):.1f}V{50+48*max(p,.03):.1f}" for i,p in enumerate(P.peaks(f,n)))
    return Response(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {n} 100" preserveAspectRatio="none"><path d="{lines}" fill="none" stroke="#{c}" stroke-width="3" stroke-linecap="round" vector-effect="non-scaling-stroke"/></svg>',
                    media_type="image/svg+xml",headers={"Cache-Control":"max-age=31536000, immutable"})  # a result never changes under its name

def results():
    """Everything made outside a film (id.ext), newest first. Films have their own list."""
    items=[]; fav=stars.all_(); of=projects.all_(); names=set(os.listdir(OUTDIR)); made=[]
    for name in sorted(names):  # most files are parts of films: only the results are looked at any closer
        m=re.fullmatch(r"([0-9a-f]{12})\.(\w+)",name); t=m and KINDS.get(m[2].lower())
        if t and film.manifest(m[1]).name not in names and (at:=mtime(OUTDIR/name)): made.append((at,name,m[1],t))
    for at,name,id,t in sorted(made,key=lambda x:x[0],reverse=True): items.append({"id":id,"file":name,"type":t,"at":at,"starred":id in fav,"project":of.get(id,""),**about(OUTDIR/name)})
    return items
@router.get("/gallery")
def gallery(): return Answer({"items":results()})  # it is plain already: FastAPI would go through all of it once more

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
            try: d=read_note(note:=made.with_suffix(".json"))
            except (OSError,ValueError): d={}  # made before notes were kept
            if d.get("title") and not d.get("named"): d.setdefault("asked",{"topic":d["title"]})
            film.put(note,json.dumps({"kind":about(made)["kind"],**d,"title":title,"named":True}).encode())
    elif not whole: raise HTTPException(404,"This is not there any more.")
    return {"title":title}
@router.post("/item/{id}/copy")
def copy_item(id:str):
    """A second logo or poster with everything it is made of, to change without touching the first. Films have /film/{fid}/copy."""
    if not re.fullmatch("[0-9a-f]{12}",id): raise HTTPException(400,"bad id")
    if running(id): raise HTTPException(409,"It is being worked on. Copy it when that is done.")
    new=uuid.uuid4().hex[:12]
    with logo_lock, poster_lock:
        try: d=read_note(OUTDIR/f"{id}.json")
        except (OSError,ValueError): raise HTTPException(404,"This is not there any more.")
        if d.get("kind") not in ("logo","poster"): raise HTTPException(400,"Only films, logos and posters can be copied.")
        title=d["title"][:115]+" copy"
        try:
            for f in OUTDIR.glob(f"{id}*"):
                if f.suffix!=".json": shutil.copyfile(f,OUTDIR/f.name.replace(id,new))
            film.put(OUTDIR/f"{new}.json",json.dumps({**d,"title":title,"named":True}).replace(id,new).encode())  # last: only now it is in the list
        except OSError as e:
            for f in OUTDIR.glob(f"{new}*"): f.unlink(missing_ok=True)
            raise HTTPException(409,f"It was not copied: {e.strerror or 'a file could not be written'}.")
    projects.follow(id,new); return {"id":new,"title":title}
@router.post("/favourites")
def favourites(ids:list[str]=Body(...), on:bool=Body(True)):
    if not all(re.fullmatch("[0-9a-f]{12}",i) for i in ids): raise HTTPException(400,"bad id")
    stars.put(ids,on); return {"ok":True}
@router.post("/projects")
def into_project(ids:list[str]=Body(...), name:str=Body(""), was:dict|None=Body(None)):
    """Put these into a project; "" takes them out of theirs. Returns the project's name as it was written first. was: the series that DELETE took away."""
    if not all(re.fullmatch("[0-9a-f]{12}",i) for i in ids): raise HTTPException(400,"bad id")
    name=projects.put(ids," ".join(name.split())[:60])
    if was and name and name not in series.all_():
        try: series.put(name,**series.clean(was))
        except (KeyError,TypeError,ValueError,AttributeError): raise HTTPException(400,"unknown series")
    return {"name":name}
@router.post("/projects/name")
def name_project(was:str=Body(...), name:str=Body(...)):
    """Another name for a project. With the name of another one, the two become one."""
    if not (name:=" ".join(name.split())[:60]): raise HTTPException(400,"Give it a name.")
    projects.rename(was,name); series.rename(was,name); return {"name":name}
@router.delete("/projects")
def drop_project(name:str):
    """The project goes, and the series that it was; what was in it stays. Returns the ids of that and the series: POST /projects with them brings the project back."""
    return {"ids":projects.drop(name),"was":series.drop(name)}
@router.delete("/item/{id}")
def delete_item(id:str):
    """Delete a film or a quick-create output with every file made for it. For a month it can be brought back."""
    if not re.fullmatch("[0-9a-f]{12}",id): raise HTTPException(400,"bad id")
    if running(id): raise HTTPException(409,"Stop the render first.")
    def take():
        with film.lock, dub.lock: return trash.put(id)
    return let_go(take)
@router.get("/deleted")
def deleted(): return {"items":trash.items()}
@router.post("/deleted/{id}/restore")
def restore(id:str):
    if not re.fullmatch("[0-9a-f]{12}",id) or not trash.at(id).is_dir(): raise HTTPException(404,"This is not there any more.")
    back={"library":library.restore,"brand":brands.restore,"preset":presets.restore,"workflow":flow.restore}.get(trash.kind(id))
    with film.lock, dub.lock:
        if not (from_library(back,id) if back else trash.back(id)): raise HTTPException(409,"It was not restored: a file of it is open in another program.")
    return {"ok":True}
@router.delete("/deleted/{id}")
def delete_for_good(id:str):
    if not re.fullmatch("[0-9a-f]{12}",id) or not trash.at(id).is_dir(): raise HTTPException(404,"This is not there any more.")
    with film.lock, dub.lock: trash.drop(id)
    if trash.at(id).is_dir(): raise HTTPException(409,"A file of it is open in another program. Close that, then try again.")
    return {"ok":True}
@router.delete("/deleted")
def empty(): trash.empty(); return {"ok":not trash.items()}
