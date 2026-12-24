"""Slate Studio — HTTP: several things in one zip, in folders with names people understand: everything that belongs to a finished film, for a client or an archive (its versions, subtitles, the text for the post, the cover and the posters), or whatever was chosen in Your work."""
import json, re, zipfile
from pathlib import Path
from urllib.parse import quote
import dub, film, filmfile, logo, poster, titles
from config import LANG_NAMES, OUTDIR, PLATFORMS, mtime
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from web.common import KINDS, about
from web.films import get_film, show
from web.logos import read_logo
from web.posters import poster_of, read_poster

router=APIRouter()

def called(text, taken, other="Film"):
    """A name for a file or a folder that every system takes and that is not taken yet."""
    name=n=re.sub(r"[^\w ,&'!()-]+","",text)[:60].strip() or other; i=1
    while n.casefold() in taken: i+=1; n=f"{name} {i}"
    taken.add(n.casefold()); return n

def family(ctx):
    """The film, and all films that are versions of it or that it is a version of: this one, then the first one, then the others as they were made last."""
    of=lambda c: (c.get("root") or {}).get("film") or c["fid"]
    return [ctx,*sorted((c for c in film.all_films() if c["fid"]!=ctx["fid"] and of(c)==of(ctx)),key=lambda c:c["fid"]!=of(ctx))]
def posters_of(fids):
    """[(id, note)] of the posters made of these films, the newest first."""
    out=[]
    for f in sorted(OUTDIR.glob("[0-9a-f]"*12+".json"),key=mtime,reverse=True):
        try: note=json.loads(f.read_text(encoding="utf-8"))
        except (OSError,ValueError): continue
        if note.get("kind")=="poster" and (note.get("asked") or {}).get("film") in fids: out.append((f.stem,note))
    return out

def parts(ctx, v, name):
    """What there is of one film: [(name in its folder, file or text)]. v: what film.view says of it."""
    post=v["post"] or {}; text="\n\n".join(x for k in ("title","words","tags") if (x:=(post.get(k) or "").strip())); made={x["to"]:OUTDIR/x["file"] for x in v["exports"]}
    out=[(f"{name}.mp4",OUTDIR/v["file"])]
    out+=[(f"Platforms/{p['name']} {p['w']}x{p['h']}.mp4",made[k]) for k,p in PLATFORMS.items() if k in made]
    out+=[(f"Subtitles/{LANG_NAMES[k]}.srt",titles.srt(said)) for k,said in film.subtitles(ctx).items()]
    if text: out.append(("Text for the post.txt",text))
    if v["cover"]: out.append(("Cover.jpg",OUTDIR/v["cover"]))
    if "editor" in made: out.append(("Video editor.zip",made["editor"]))
    return [(n,x) for n,x in out if isinstance(x,str) or x.is_file()]
def weight(x): return len(x.encode()) if isinstance(x,str) else x.stat().st_size

@router.get("/film/{fid}/package")
def package_show(fid:str):
    """What can go into the zip: this film with its versions, each with what there is of it, and the posters made of them."""
    all_=family(get_film(fid)); films=[]
    for c in all_:
        v=show(c); done=v["status"]=="done"; got=parts(c,v,"film") if done else []; editor=sum(weight(x) for n,x in got if n=="Video editor.zip")
        films.append({"fid":c["fid"],"title":c["title"],"done":done,"platforms":[PLATFORMS[x["to"]]["name"] for x in v["exports"] if x["to"] in PLATFORMS],"subtitles":v["subtitles"],"post":bool(v["post"]),"cover":bool(v["cover"]),"editor":editor,"size":sum(weight(x) for _,x in got)-editor})
    return {"films":films,"posters":[{"id":i,"title":n["title"],"pictures":len(n["poster"].get("pages",[]))+1} for i,n in posters_of([c["fid"] for c in all_])]}

@router.get("/film/{fid}/package.zip")
def package_get(fid:str, films:str="", posters:str="", editor:bool=False):
    """The zip. films, posters: ids with commas between them, out of those that package_show names. editor: also what was made for a video editor."""
    ctx=get_film(fid); all_=family(ctx); wanted=[x for x in films.split(",") if x]; pictures=[x for x in posters.split(",") if x]
    if not wanted and not pictures: raise HTTPException(400,"Choose what goes in.")
    if not {*wanted}<={c["fid"] for c in all_} or not {*pictures}<={i for i,_ in posters_of([c["fid"] for c in all_])}: raise HTTPException(400,"This does not belong to the film any more.")
    todo=[]; taken={"posters","platforms","subtitles"}  # the folders beside the opened film
    for c in all_:
        if c["fid"] not in wanted: continue
        v=show(c)
        if v["status"]!="done": raise HTTPException(400,f"“{c['title']}” is not up to date. Update it first.")
        folder="" if c is ctx else called((c.get("root") or {}).get("as") or c["title"],taken)+"/"
        todo+=[(folder+n,x) for n,x in parts(c,v,called(c["title"],set())) if editor or n!="Video editor.zip"]
    notes=[(i,read_poster(i)) for i in dict.fromkeys(pictures)]
    def pieces():
        out=filmfile.Out(); names=set()
        with zipfile.ZipFile(out,"w") as z:
            for n,x in todo:
                if isinstance(x,Path): yield from filmfile.pour(z,out,x,n)
                else: z.writestr(n,x)
            for i,note in notes:
                d=note["poster"]; folder=f"Posters/{called(note['title'],names,'Poster')}/"
                for n,data in poster.files([poster_of(i,poster.page(d,k)) for k in range(len(d["pages"])+1)]): z.writestr(folder+n,data); yield out.take()
        yield out.take()
    return StreamingResponse(pieces(),media_type="application/zip",headers={"Content-Disposition":f"attachment; filename*=UTF-8''{quote(called(ctx['title'],set()))}.zip"})

def result_of(id):
    """(kind, title, file) of anything that was made; the file is None when there is none yet."""
    if film.manifest(id).is_file(): c=film.load(id); f=film.view(c)["file"]; return "film",c["title"],f and OUTDIR/f
    if dub.manifest(id).is_file(): d=dub.load(id); f=dub.view(d)["file"]; return "dub",d["title"],f and OUTDIR/f
    f=next((f for f in OUTDIR.glob(f"{id}.*") if f.stem==id and f.suffix[1:].lower() in KINDS),None); a=about(f) if f else {}
    return a.get("kind",""),a.get("title",""),f
@router.get("/works.zip")
def works(ids:str):
    """ids: with commas between them. A logo and a poster are a folder with all their files; what is not finished is left out."""
    ids=list(dict.fromkeys(ids.split(",")))
    if not all(re.fullmatch("[0-9a-f]{12}",i) for i in ids): raise HTTPException(400,"bad id")
    taken=set(); todo=[(i,kind,called(title,taken,kind.capitalize()),f) for i in ids for kind,title,f in (result_of(i),) if f and f.is_file()]
    if not todo: raise HTTPException(404,"None of these has a file yet.")
    def pieces():
        out=filmfile.Out()
        with zipfile.ZipFile(out,"w") as z:
            for i,kind,name,f in todo:
                if kind=="logo": files=logo.files(read_logo(i)["logo"])
                elif kind=="poster": d=read_poster(i)["poster"]; files=poster.files([poster_of(i,poster.page(d,k)) for k in range(len(d["pages"])+1)])
                else: yield from filmfile.pour(z,out,f,name+f.suffix); continue
                for n,data in files: z.writestr(f"{name}/{n}",data); yield out.take()
        yield out.take()
    return StreamingResponse(pieces(),media_type="application/zip",headers={"Content-Disposition":"attachment; filename*=UTF-8''Slate%20Studio.zip"})
