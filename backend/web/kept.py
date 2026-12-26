"""Slate Studio — HTTP: what is kept for every film: the library, brands, presets and how names are said, and all of it as one file."""
import json, re, time, uuid
import backup, brands, film, library, logo, looks, planner, poster, presets, reviewer, spoken, webpage
import models as M
import pipeline as P
from config import OUTDIR
import cv2, numpy as np
from fastapi import APIRouter, Form, Body, File, UploadFile, HTTPException
from fastapi.responses import FileResponse, Response, StreamingResponse
from web.common import from_library, inside, let_go, no_room, picture_at, picture_in, receive, swept
from web.films import get_film
from web.jobs import start_job
from web.logos import read_logo

router=APIRouter()

@router.get("/library")
def library_all(): return {"items":[library.show(e) for e in library.entries()]}

@router.post("/library")
def library_put(id:str=Form(""), kind:str=Form("person"), name:str=Form(""), look:str=Form(""), about:str=Form(""), speed:float=Form(1.0), photo:UploadFile=File(None),
    recording:UploadFile=File(None), without:list[str]=Form([]), more:str=Form("")):
    """Create or change an entry. about: what is true about it, for the writer. without: photo and/or voice, to remove them.
    more: facts, tags and liked as JSON; what is not in it stays as it is. Facts, unless empty, become the look."""
    try: said=json.loads(more or "{}"); extra={k:type(library.MORE[k])(said[k]) for k in ("facts","tags","liked") if k in said}
    except (ValueError,TypeError): raise HTTPException(400,"unknown choice")
    if not name.strip(): raise HTTPException(400,"Give it a name.")
    tag=f"lib_{uuid.uuid4().hex[:12]}"; new={}
    try:
        if photo and photo.filename:
            raw=receive(photo,tag)
            if P.probe(raw)[0]!="image": raise ValueError("There is no picture in this file.")
            new.update(image=P.own_photo(raw,OUTDIR/f"{tag}.png"),own=True)
        elif "photo" in without: new.update(image=False,own=False)
        if recording and recording.filename:
            raw=receive(recording,tag)
            if not P.probe(raw)[1]: raise ValueError("There is no sound in this file.")
            wav=P.own_voice(raw,OUTDIR/f"{tag}.wav"); new.update(voice="",sample={"wav":wav,"name":recording.filename[:120],"sec":P.ff_dur(wav)})
        elif "voice" in without: new.update(voice="",sample=False)
        return library.show(from_library(library.put,id,kind=kind,name=name.strip()[:60],look=look.strip()[:1000],about=about.strip()[:2000],speed=max(0.5,min(1.5,speed)),**extra,**new))
    except ValueError as e: raise HTTPException(400,str(e))
    except RuntimeError as e: print("library:",e); no_room(e); raise HTTPException(400,"Slate Studio cannot read this file. Save it as JPG, PNG, MP3 or WAV and try again.")
    finally:
        for f in OUTDIR.glob(f"{tag}*"): f.unlink(missing_ok=True)

@router.post("/library/sort")
def library_sort(look:str=Body(...), kind:str=Body("person")):
    """Sort one text about somebody or something into the fields of its kind, as a job. Nothing is kept: the user sees it first."""
    if kind not in library.FACTS or not look.strip(): raise HTTPException(400,"There is nothing to sort.")
    def work(j): j["step"]="Sorting"; P.release("comfy"); return library.facts(planner.sorted_out(look[:1000],kind,library.FACTS[kind]),kind)
    return start_job(uuid.uuid4().hex[:12],work)

@router.post("/library/{id}/looks")
def look_draw(id:str, ideas:list[str]=Body([]), words:str=Body(""), name:str=Body(""), look:str=Body(""), after:str=Body("")):
    """Draw a new look of a person, a place or a thing from ready ideas (GET /options: look_ideas, for each kind) and words, or draw one (look) again. after: of a place, the look with another side of it whose light this is.
    A job; its result is the entry."""
    words=" ".join(words.split())[:500]; from_library(looks.checked,id,look,ideas,after)
    if not (ideas or words or look): raise HTTPException(400,"Say first what is different.")
    def work(j):
        if words: P.release("comfy")  # the writer reads them first
        try: return library.show(looks.make(j,id,ideas,words,name.strip(),look,after))
        except KeyError: raise RuntimeError("This is not there any more.")
    return start_job(uuid.uuid4().hex[:12],work)
@router.post("/library/{id}/ambience")
def ambience_make(id:str, words:str=Body("",embed=True)):
    """Record the sound of a place, one that runs on under every scene there: what is heard, or without words what it looks like. A job; its result is the entry."""
    words=" ".join(words.split())[:200]; from_library(looks.heard,id)
    if not M.has("effects"): raise HTTPException(400,"The sound of a place needs Stable Audio 3. You can download it on the Models page, or use a recording.")
    def work(j):
        try: return library.show(looks.ambience(j,id,words))
        except KeyError: raise RuntimeError("This is not there any more.")
    return start_job(uuid.uuid4().hex[:12],work)
@router.post("/library/{id}/ambience/file")
def ambience_file(id:str, file:UploadFile=File(...)):
    """The user's own recording as the sound of a place."""
    from_library(looks.heard,id); tag=f"lib_{uuid.uuid4().hex[:12]}"
    try:
        raw=receive(file,tag)
        if not P.probe(raw)[1]: raise ValueError("There is no sound in this file.")
        return library.show(from_library(looks.sound,id,raw,file.filename or "Recording"))
    except ValueError as e: raise HTTPException(400,str(e))
    except RuntimeError as e: print("ambience:",e); no_room(e); raise HTTPException(400,"Slate Studio cannot read this file. Save it as MP3 or WAV and try again.")
    finally:
        for f in OUTDIR.glob(f"{tag}*"): f.unlink(missing_ok=True)
@router.delete("/library/{id}/ambience")
def ambience_drop(id:str): from_library(looks.heard,id); return library.show(from_library(library.put,id,sample=False))
@router.post("/library/{id}/looks/{look}")
def look_change(id:str, look:str, change:dict=Body(...)):
    """Its name, how the voice changes, or agreed: the user says that this is them."""
    from_library(lambda: looks.one(library.get(id),look)); return library.show(from_library(looks.keep,id,look,**{k:v for k,v in change.items() if k in ("name","how","agreed")}))
@router.post("/library/{id}/looks/{look}/photo")
def look_photo(id:str, look:str, file:UploadFile=File(...), painted:bool=Form(False)):
    """Another picture for a look. painted: it is the one from before with a part drawn anew, not a photo that the user vouches for."""
    tag=f"lib_{uuid.uuid4().hex[:12]}"; from_library(lambda: looks.one(library.get(id),look))
    try:
        raw=receive(file,tag)
        if P.probe(raw)[0]!="image": raise ValueError("There is no picture in this file.")
        return library.show(from_library(looks.photo,id,look,P.own_photo(raw,OUTDIR/f"{tag}.png"),painted is True))
    except ValueError as e: raise HTTPException(400,str(e))
    except RuntimeError as e: print("look:",e); no_room(e); raise HTTPException(400,"Slate Studio cannot read this file. Save it as JPG or PNG and try again.")
    finally:
        for f in OUTDIR.glob(f"{tag}*"): f.unlink(missing_ok=True)
@router.delete("/library/{id}/looks/{look}")
def look_drop(id:str, look:str): return library.show(from_library(looks.drop,id,look))

@router.get("/library/{id}/{name:path}")
def library_file(id:str, name:str, small:bool=False):
    """One of its files. small: the picture for a list."""
    f=from_library(library.small if small else library.file,id,name)
    if not f: raise HTTPException(404,"not found")
    return FileResponse(f,media_type="image/webp" if f.suffix==".webp" else None)

@router.delete("/library/{id}")
def library_delete(id:str): return let_go(lambda: from_library(library.delete,id))
@router.post("/library/{id}/copy")
def library_copy(id:str): return library.show(from_library(library.copy,id))

def with_sign(file, change):
    """What change makes of the logo in an uploaded file, or of None without one, as the page shows it."""
    tag=uuid.uuid4().hex[:12]
    try: return brands.show(from_library(change,cv2.imdecode(np.fromfile(picture_in(file,tag,"logo"),np.uint8),cv2.IMREAD_UNCHANGED) if file else None))
    except RuntimeError as e: raise HTTPException(400,str(e))
    finally: swept(tag)
@router.get("/brands")
def brands_all(): return {"items":[brands.show(b) for b in brands.entries()]}
@router.post("/brands")
def brand_new(name:str=Form(""), made:str=Form(""), line:str=Form(""), about:str=Form(""), hue:str=Form(""), file:UploadFile|None=File(None)):
    """A new brand, empty, or with the logo in file or (made) one of the Logo room, with its name, tagline and lettering; the tagline becomes the line under the logo. hue: #rrggbb, for a logo without a colour."""
    note=read_logo(made) if made else None; l=note["logo"] if note else {}
    return with_sign(file,lambda sign: brands.put("",logo.png({**l,"tagline":""},1000) if l else sign,hue,name=name or (l["name"] or note["title"] if l else ""),line=l.get("tagline") or line,about=about,font=l.get("font")))
@router.post("/brands/page")
def brand_page(url:str=Body(...,embed=True)):
    """Whose page on the internet this is: name, line, about, hue and what could be the logo, as the text of an SVG or a data address. Nothing is kept."""
    try: return webpage.owner(url)
    except ValueError as e: raise HTTPException(400,str(e))
@router.post("/brands/{id}")
def brand_change(id:str, change:dict=Body(...)):
    """Change its name, line, colours, lettering, music or about, what the writer should know; {"logo": false} takes the logo away. voice: an entry of the library, or "" for none."""
    try: return brands.show(from_library(brands.put,id,False if change.get("logo") is False else None,**{k:v for k,v in change.items() if k in ("font","voice",*brands.FIELDS,*poster.COLOURS)}))
    except (TypeError,AttributeError): raise HTTPException(400,"unknown choice")
@router.post("/brands/{id}/logo")
def brand_logo(id:str, file:UploadFile=File(...)): return with_sign(file,lambda sign: brands.put(id,sign))
@router.get("/brands/{id}/{name}")
def brand_file(id:str, name:str, w:int=720):
    """Its logo or its voice, or how it looks: sign.png (the logo on its ground), poster.jpg or card.jpg (the end card of an ad), w pixels wide."""
    b=from_library(brands.get,id); w=max(120,min(1920,w))&~1; more={"headers":{"Cache-Control":"max-age=3600"}}
    if name=="sign.png" and (sign:=brands.worn(b)) is not None: return Response(logo.coded(sign),media_type="image/png",**more)
    if name=="poster.jpg": return Response(cv2.imencode(".jpg",brands.poster_sample(b,w),[cv2.IMWRITE_JPEG_QUALITY,90])[1].tobytes(),media_type="image/jpeg",**more)
    if name=="card.jpg": return Response(brands.card_sample(b,w,round(w*9/32)*2),media_type="image/jpeg",**more)
    if not (f:=inside(brands.folder(id),name)): raise HTTPException(404,"not found")
    return FileResponse(f)
@router.delete("/brands/{id}")
def brand_delete(id:str): return let_go(lambda: from_library(brands.delete,id))
@router.post("/brands/{id}/copy")
def brand_copy(id:str): return brands.show(from_library(brands.copy,id))

@router.get("/presets")
def presets_all(): return {"items":from_library(presets.entries)}

@router.post("/presets")
def presets_put(id:str=Body(""), fid:str=Body(""), name:str=Body("")):
    """Rename a preset (id), or make one from a film (fid)."""
    if id: from_library(presets.rename,id,name)
    else:
        with film.lock: ctx=get_film(fid); from_library(presets.from_film,ctx,name); film.save(ctx)
    return presets_all()

@router.delete("/presets/{id}")
def presets_delete(id:str): from_library(presets.delete,id); return {"ok":True}

@router.get("/names")
def names_all(): return {"items":from_library(spoken.names)}
@router.post("/names")
def names_keep(items:list[dict]=Body(...,embed=True)):
    """How names are said, the whole list: [{write, say, lang}]. Lines with a name that sounds different now count as not spoken yet."""
    from_library(spoken.keep,items); return names_all()

@router.get("/backup")
def backup_counts():
    """How many of each a backup would hold."""
    return {k:len(v) for k,v in from_library(backup.kept).items()}
@router.get("/backup/file")
def backup_file():
    """What is kept, as one file. Films are saved one by one, see /film/{fid}/file."""
    return StreamingResponse(backup.pack(from_library(backup.kept)),media_type="application/octet-stream",headers={"Content-Disposition":f'attachment; filename="Slate Studio {time.strftime("%Y-%m-%d")}.slatebackup"'})
@router.post("/backup")
def backup_open(file:UploadFile=File(...)):
    """Bring back what is not here yet: {what: [how many came, how many were here]}."""
    return from_library(backup.unpack,file.file)

@router.post("/describe")
def describe(file:str=Body(...), kind:str=Body("person")):
    """Put a picture into words. file: as the UI knows it, a name in outputs or /library/<entry>/<name>."""
    if kind not in reviewer.LOOK: raise HTTPException(400,"unknown kind")
    f=picture_at(file)
    def work(j):
        j["step"]="Looking at the picture"; P.release("comfy")
        try: words=reviewer.describe(f,kind)
        except OSError as e: print("describe:",e); raise RuntimeError("The scene checker (Ollama) did not answer. Check that it is running.")
        if not words: raise RuntimeError({"person":"Slate Studio sees no person in this picture.","place":"Slate Studio sees no place in this picture."}.get(kind,"Slate Studio cannot tell what this picture shows.")+" Write a few words yourself, or take another one.")
        return words
    return start_job(uuid.uuid4().hex[:12],work)
