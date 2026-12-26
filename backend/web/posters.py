"""Slate Studio — HTTP: posters and social pictures."""
import json, re, uuid, threading
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote
import brands, film, logo, planner, poster, projects, titles, writer
import models as M
import pipeline as P
from config import LANG_NAMES, OUTDIR
import cv2, numpy as np
from fastapi import APIRouter, Form, Body, File, UploadFile, HTTPException
from fastapi.responses import Response
from web.common import from_library, note_of, picture_in, swept
from web.films import get_film, idle
from web.jobs import running, start_job

router=APIRouter()

# A poster is a design in the note <id>.json, laid out anew in every size when it is asked for; <id>.png is its portrait. What it is made of lies beside it: <id>.picture.png, <id>.cut.png and <id>.logo.png.
# A further picture of a post has a key; what is drawn for it is <id>.<key>.picture.png and .cut.png, and until then it has the picture of the first one. shortcut: these stay when it is taken out, so that Undo finds them, and go with the poster.
poster_lock=threading.Lock(); STUFF=("picture","cut","logo")
@lru_cache(9)
def loaded(f, at): return cv2.imdecode(np.fromfile(f,np.uint8),cv2.IMREAD_UNCHANGED)
def stuff(id, p=""):
    at=f"{id}.{p}" if p and (OUTDIR/f"{id}.{p}.picture.png").is_file() else id
    return [loaded(f,f.stat().st_mtime_ns) if (f:=OUTDIR/f"{id if k=='logo' else at}.{k}.png").is_file() else None for k in STUFF]
def poster_of(id, d): pic,cut,sign=stuff(id,d.get("p","")); return {**d,"mark":poster.mark(sign) if d["logo"] and sign is not None else None},pic,cut
def keep_poster(id, d, note):
    d=poster.bound(d); full,pic,cut=poster_of(id,d); film.put(OUTDIR/f"{id}.png",logo.coded(poster.draw(full,"portrait",pic,cut)))
    film.put(OUTDIR/f"{id}.json",json.dumps({**note,"title":note["title"] if note.get("named") else (" ".join(d["head"].split()) or note["asked"].get("topic") or "Poster")[:200],"kind":"poster","poster":d}).encode()); return d
def read_poster(id):
    note=note_of(id)
    if not note.get("poster"): raise HTTPException(404,"There is no such poster.")
    note["poster"]={**poster.DEFAULTS,**note["poster"]}; return note
def show_poster(id):
    d=read_poster(id)["poster"]; pic,cut,sign=stuff(id)
    def seen(p=""): got=stuff(id,p); a,b,c,e=poster.subject(got[1])[0] if got[1] is not None else (.25,.25,.75,.75); at=f"{id}.{p}.picture.png"; return {"has":[k for k,x in zip(STUFF,got) if x is not None],"pic":at if p and (OUTDIR/at).is_file() else f"{id}.picture.png","focus":[(a+c)/2,(b+e)/2]}
    return {"id":id,"v":(OUTDIR/f"{id}.png").stat().st_mtime,**d,**seen(),"pages":[{**p,**seen(p["p"])} for p in d["pages"]],"palettes":poster.palettes(cut if cut is not None else pic,sign)}
def poster_picture(j, id, words, src, keep, p=""):
    """The picture of a poster, or of the page p of a post, and its cut-out. src: the user's picture, taken as it is (keep) or put into a new one."""
    pic=src; at=f"{id}.{p}" if p else id
    if not (src and keep):
        j["step"]="Drawing the picture"; words=f"{words.rstrip(' .')}. One clear main subject, whole in the picture, with calm empty space around it. A clean picture without any writing"
        pic=P.klein(f"{words}. The product or person is the one from image 1, unchanged",[src],1216,1216) if src else P.picture(words,planner.pick_model(words,P.image_models("")),1216,1216)
    cut=None
    if M.has("cutout"): j["step"]="Finding the subject"; cut=P.cutout(pic,OUTDIR/f"{id}_cut.png")
    P.check_stop(); film.put(OUTDIR/f"{at}.picture.png",Path(P.own_photo(pic,OUTDIR/f"{id}_whole.png")).read_bytes())
    if cut: film.put(OUTDIR/f"{at}.cut.png",Path(cut).read_bytes())
    else: (OUTDIR/f"{at}.cut.png").unlink(missing_ok=True)
def lettered(d, words):
    """The words in the chosen lettering, or in the first one that has all their letters."""
    for f in dict.fromkeys((d["font"],*titles.LETTERING)):
        try: return poster.bound({**d,**words,"font":f})
        except ValueError as e: last=e
    raise last
def laid_out(j, id, d, worn, asked):
    j["step"]="Laying it out"; pic,cut,s=stuff(id); d=brands.on_poster(d,worn) if worn else {**d,**poster.palettes(cut if cut is not None else pic,s)[0]}
    keep_poster(id,d,{"asked":asked}); return f"{id}.png"
def tidied(id):
    swept(id)
    if not (OUTDIR/f"{id}.json").is_file():  # stopped or failed: nothing that belongs to no poster stays
        for f in OUTDIR.glob(f"{id}.*"): f.unlink(missing_ok=True)
def keep_sign(id, src): film.put(OUTDIR/f"{id}.logo.png",logo.coded(poster.cleared(cv2.imdecode(np.fromfile(src,np.uint8),cv2.IMREAD_UNCHANGED))))

@router.post("/poster")
def poster_new(topic:str=Form(""),head:str=Form(""),text:str=Form(""),call:str=Form(""),small:str=Form(""),picture:str=Form(""),style:str=Form("photo"),font:str=Form("Heavy"),keep:bool=Form(True),brand:str=Form(""),pages:int=Form(1),file:UploadFile=File(None),logo:UploadFile=File(None)):
    """topic: what it is for; the writer makes the words and the picture of it, unless they are given: head, text, call, small are used as they are, picture says what it shows.
    file: the user's own picture, used as it is, or with keep off put into a new one. logo: a picture of a logo.
    brand: the id of a brand; its colours and lettering come before the others, its logo when there is none here. The writer knows what the brand says about itself.
    pages: how many pictures the post has. With more than one it is there to swipe through, and the writer makes the words of those after the first."""
    asked={k:v for k,v in locals().items() if isinstance(v,(str,int)) and v}|{"keep":keep,"files":bool(file and file.filename or logo and logo.filename)}
    own={k:v for k,v in (("head",head),("text",text),("call",call),("small",small)) if v.strip()}; topic,picture=topic.strip()[:2000],picture.strip()[:1000]; mine=bool(file and file.filename)
    if not (topic or own): raise HTTPException(400,"Say what it is for, or write the words yourself.")
    if not 1<=pages<=poster.PAGES: raise HTTPException(400,f"A post has 1 to {poster.PAGES} pictures.")
    worn=from_library(brands.get,brand) if brand else None; its=worn and brands.picture(worn)
    try: d=poster.bound({**own,"style":style,"font":font})
    except ValueError as e: raise HTTPException(400,str(e))
    if style=="cut" and not M.has("cutout"): raise HTTPException(400,"Cutting out the subject needs the Cut-out models. You can download them on the Models page, or choose another style.")
    if mine and not keep and not M.has("references"): raise HTTPException(400,"Putting your picture into a new one needs FLUX.2 klein. You can download it on the Models page, or use your picture as it is.")
    draws=style!="words" and not (mine and keep)
    if draws and not (M.has("references") if mine else P.image_models("")): raise HTTPException(400,"No picture model is installed yet. Download one on the Models page, or use your own picture.")
    jid=uuid.uuid4().hex[:12]
    try: src=picture_in(file,jid,"own") if mine else None; sign=picture_in(logo,jid,"logo") if logo and logo.filename else None
    except HTTPException: swept(jid); raise
    def work(j):
        words=dict(own)
        if not own or draws and not picture or pages>1:
            j["step"]="Writing the words"; P.release("comfy"); words="\n".join([topic,*own.values()]).strip(); ln=LANG_NAMES.get(planner.tongue(words) if worn and worn["about"] else "",planner.SAME); got=planner.poster(planner.for_brand(words,worn),ln,pages); asked["picture"]=picture or got["picture"]
            d.update(lettered(d,{**({} if own else {k:got[k] for k in poster.TEXTS}),"pages":[{"p":uuid.uuid4().hex[:6],**x} for x in got["pages"]]}))
        P.check_stop()
        if style!="words" or mine: poster_picture(j,jid,picture or asked.get("picture") or topic,src,keep)
        if sign: keep_sign(jid,sign)
        elif its is not None: film.put(OUTDIR/f"{jid}.logo.png",cv2.imencode(".png",its)[1].tobytes())
        return laid_out(j,jid,d,worn,asked)
    return start_job(jid,work,done=lambda: tidied(jid),kind="poster",title=film.called(head.strip() or topic))

@router.post("/film/{fid}/poster")
def poster_film(fid:str, scene:str=Body(...,embed=True), anew:bool=Body(False,embed=True)):
    """A poster of a film: what one of its scenes shows, the words from its script, and its logo, lettering and brand. anew: the scene is drawn again for the poster instead of being taken as it is."""
    idle(fid); ctx=get_film(fid); s=next((s for s in ctx["scenes"] if s["id"]==scene),None)
    if not s: raise HTTPException(404,"There is no such scene.")
    t=s["takes"][s["take"]] if s["take"] is not None else None; name=t["thumb"] if t else s["image"]
    if t and not t.get("source") and not t.get("photo") and t["image"] and (OUTDIR/t["image"]).is_file(): name=t["image"]  # the picture the clip was made from is larger than the clip
    src=name and OUTDIR/name
    if not src or not src.is_file(): raise HTTPException(400,"This scene has no picture yet.")
    if anew and not M.has("references"): raise HTTPException(400,"Drawing the scene again needs FLUX.2 klein. You can download it on the Models page, or take the picture as it is.")
    try: worn=brands.get((ctx.get("brand") or {}).get("id",""))
    except KeyError: worn=None  # deleted since
    sign=film.logo(ctx); st=ctx["settings"]; jid=uuid.uuid4().hex[:12]
    asked={"topic":ctx["synopsis"][:2000],"picture":s["visual"][:1000],"brand":worn["id"] if worn else "","film":fid}; projects.follow(fid,jid)
    def work(j):
        j["step"]="Writing the words"; P.release("comfy"); words=writer.poster(ctx,s); P.check_stop()
        card=[l.strip() for l in st["card_text"].splitlines() if l.strip() and l.strip() not in (ctx["cta"].strip(),words["call"])]  # the end card of an ad often is the call itself
        d=lettered({**poster.DEFAULTS,"font":st["lettering"]},{**words,"small":" · ".join(card) if ctx["mode"]=="ad" else ""})
        poster_picture(j,jid,f"{s['visual'] or 'The scene from image 1'}. {ctx['style']}",src,not anew)
        if sign and (OUTDIR/sign).is_file():
            try: keep_sign(jid,OUTDIR/sign)
            except RuntimeError: pass  # nothing is left of it without its ground: the poster goes without a logo
        return laid_out(j,jid,d,worn,asked)
    return start_job(jid,work,done=lambda: tidied(jid),kind="poster",title=ctx["title"])

@router.post("/poster/{id}/picture")
def poster_redraw(id:str, picture:str=Form(""), keep:bool=Form(True), page:str=Form(""), placed:bool=Form(False), file:UploadFile=File(None)):
    """Give a poster another picture: from words, the user's own, or the user's own put into a new one. placed: it is the same picture with a change, so it stays where the old one sits. page: the key of a further picture of a post; it gets one of its own."""
    note=read_poster(id); mine=bool(file and file.filename)
    if page and page not in [p["p"] for p in note["poster"]["pages"]]: raise HTTPException(404,"This picture is not in the post any more.")
    if running(id): raise HTTPException(409,"This poster is being worked on.")
    if not mine and not picture.strip(): raise HTTPException(400,"Say what the picture should show, or choose one.")
    if mine and not keep and not M.has("references"): raise HTTPException(400,"Putting your picture into a new one needs FLUX.2 klein. You can download it on the Models page, or use your picture as it is.")
    try: src=picture_in(file,id,"own") if mine else None
    except HTTPException: swept(id); raise
    def work(j):
        poster_picture(j,id,picture.strip()[:1000] or note["asked"].get("picture") or " ".join(note["poster"]["head"].split()) or note["asked"].get("topic") or note["title"],src,keep,page); j["step"]="Laying it out"
        with poster_lock:
            n=read_poster(id); d=n["poster"]; n["asked"]|={"picture":picture.strip()[:1000]} if picture.strip() and not page else {}
            for x in [] if placed else d["pages"] if page else [d]:
                if not page or x["p"]==page: x.update(at=None,zoom=1,style="photo" if x["style"]=="words" else x["style"])
            keep_poster(id,d,n)
        return f"{id}.png"
    return start_job(id,work,done=lambda: swept(id),kind="poster")

@router.post("/poster/{id}/logo")
def poster_logo(id:str, file:UploadFile=File(...)):
    read_poster(id)
    try: src=picture_in(file,id,"logo"); keep_sign(id,src)
    except RuntimeError as e: raise HTTPException(400,str(e))
    finally:
        if not running(id): swept(id)
    with poster_lock: note=read_poster(id); keep_poster(id,{**note["poster"],"logo":True},note)
    return show_poster(id)

@router.post("/poster/{id}/brand")
def poster_brand(id:str, brand:str=Body(...,embed=True)):
    """Dress a poster in a brand: its colours, lettering and logo, and its line where the small print is empty."""
    with poster_lock:
        note=read_poster(id); b=from_library(brands.get,brand); sign=brands.picture(b)
        if sign is not None: film.put(OUTDIR/f"{id}.logo.png",logo.coded(sign))
        keep_poster(id,brands.on_poster(note["poster"],b),{**note,"brand":brand})
    return show_poster(id)

@router.get("/poster/{id}.zip")
def poster_kit(id:str):
    note=read_poster(id); name=re.sub(r"[^\w -]+","",note["title"])[:80].strip() or "Poster"
    d=note["poster"]; return Response(poster.kit([poster_of(id,poster.page(d,n)) for n in range(len(d["pages"])+1)]),media_type="application/zip",headers={"Content-Disposition":f"attachment; filename*=UTF-8''{quote(name)}.zip"})
@router.get("/poster/{id}")
def poster_show(id:str): return show_poster(id)
@router.post("/poster/{id}")
def poster_change(id:str, change:dict=Body(...)):
    """Change its words, style, lettering, colours or where the picture sits: whatever poster.DEFAULTS names."""
    with poster_lock:
        note=read_poster(id)
        try: keep_poster(id,{**note["poster"],**{k:v for k,v in change.items() if k in poster.DEFAULTS}},note)
        except (ValueError,TypeError,AttributeError) as e: raise HTTPException(400,str(e) if type(e) is ValueError else "unknown choice")
    return show_poster(id)
@router.get("/poster/{id}/{size}.{ext}")
def poster_file(id:str, size:str, ext:str, w:int=0, draft:str="", page:str=""):
    """One size as png, as jpg, small with w (its width), or print and portrait as a PDF with every picture of the post. page: the key or the number (from 1) of a picture of the post, else the first.
    draft: a changed design of that picture as JSON, which is not kept."""
    d=read_poster(id)["poster"]; keys=["",*(p["p"] for p in d["pages"])]; n=keys.index(page) if page in keys else int(page)-1 if re.fullmatch("[1-9][0-9]?",page) else len(keys)
    if size not in poster.SIZES or ext not in ("png","jpg","pdf") or ext=="pdf" and size not in poster.PAPER or not draft and n>=len(keys): raise HTTPException(404,"There is no such file.")
    if ext=="pdf": return Response(poster.pdf(size,[poster.jpg(poster.draw(full,size,pic,cut)) for i in range(len(keys)) for full,pic,cut in [poster_of(id,poster.page(d,i))]]),media_type="application/pdf")
    if draft:  # of a picture that may not be saved yet: then it has no key here
        try: d={**poster.bound({**d,"pages":[],**{k:v for k,v in json.loads(draft).items() if k in poster.DEFAULTS}}),"p":keys[n] if n<len(keys) else ""}
        except (ValueError,TypeError,AttributeError): raise HTTPException(400,"unknown choice")
    else: d=poster.page(d,n)
    full,pic,cut=poster_of(id,d); img=poster.draw(full,size,pic,cut,scale=min(1,max(64,w)/poster.SIZES[size][1]) if w else 1)
    return Response(logo.coded(img) if ext=="png" else cv2.imencode(".jpg",img,[cv2.IMWRITE_JPEG_QUALITY,90])[1].tobytes(),media_type=f"image/{'png' if ext=='png' else 'jpeg'}",headers={"Cache-Control":"max-age=3600"} if w else {})
