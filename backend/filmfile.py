"""Slate Studio — a whole film as a copy beside it, or as one .slate file: a zip with the manifest (film.json) and the film's files.
Every file of a film begins with the film's id, and so does its name in the manifest: with another id in both, nothing has to be made again.
A .slate file may come from a stranger, so nothing in it is believed: see checked()."""
import datetime, json, re, shutil, uuid, zipfile
import captions, film, improve, projects, review
from config import *

KNOWN = 1  # raise it when an older Slate Studio could not work with the file
ENDS = "mp4|webm|wav|flac|mp3|png|jpe?g|webp"  # nothing that a browser would run
LEFT = ("laid_by","removed","removed_sounds","removed_cast","error","failed","began","export","exports","root")  # what only undo and the last job need, and what the film is a version of
# What people and the writer wrote. The page escapes these; nothing else can hold a sign that means something in a page or in a path.
WORDS = {"title","style","synopsis","cta","name","own","look","text","visual","narration","how","action","acted","blocking","ending","sound","music_mood","changed","depicts","issues","title_text","card_text",
         "lyrics","musicstyle","music","fmt","imgmodel","vidmodel","lora","auto_model","built","key","endkey","tags","of","said","words","translated","line","about","what","looks","noted","clash","by","manner","made"}
SAFE = re.compile(r"(?![A-Za-z]:)[^<>\"'`&/\\]*")
class Problem(ValueError):
    """What went wrong, in words for the user."""

def gb(n): return f"{n/1e9:.1f} GB"
def room(size, what="film", where=None):
    free=shutil.disk_usage(where or OUTDIR).free
    if size>free-1e9: raise Problem(f"Not enough disk space: the {what} needs {gb(size)}, and {gb(free)} are free. 1 GB should stay free.")

def strings(x):
    if isinstance(x,str): yield x
    elif isinstance(x,(dict,list)):
        for y in x.values() if isinstance(x,dict) else x: yield from strings(y)
def own(fid): return rf"(?a:{fid}(_[\w-]+)?(\.({ENDS})|_source))"  # _source: a video of the user's, as it was uploaded
def files(ctx):
    """Every file the film uses, with the large versions of its clips, which the manifest does not name."""
    names={x for x in strings(ctx) if re.fullmatch(own(ctx["fid"]),x)}
    names|={f"{n[:-4]}_{size}.mp4" for n in names if n.endswith(".mp4") for size in ("large",*film.LARGE.values())}
    return [f for n in sorted(names) if (f:=OUTDIR/n).is_file()]
def renamed(x, old, new):
    if isinstance(x,str): return x.replace(old,new)
    if isinstance(x,list): return [renamed(y,old,new) for y in x]
    return {k:renamed(v,old,new) for k,v in x.items()} if isinstance(x,dict) else x
def clear(fid):
    for f in OUTDIR.glob(f"{fid}*"): film.discard(f.name)

def beside(x, old, has):
    """What film.beside keeps, out of a file: only what is known, in its bounds. has: the names of the files that are there."""
    checked(x); out={}; words=lambda s,most: str(s or "")[:most]; at=lambda n: None if n is None else round(float(n),3)
    if p:=x.get("post"): out["post"]={k:words(p.get(k),n) for k,n in (("title",100),("words",2000),("tags",300))}
    if re.fullmatch(rf"{old}_cover[0-9a-f]{{8}}\.jpg",c:=x.get("cover") or "") and c in has: out["cover"]=c
    r=x.get("review") or {}; a=r.get("answer")
    out["review"]={"notes":[{"id":words(n["id"],8),"at":at(n["at"]),"text":words(n["text"],review.TEXT_MAX),"scene":words(n["scene"],40),"into":at(n["into"] or 0),"by":words(n["by"],60),"done":n["done"] is True} for n in r.get("notes",[])[:review.NOTES_MAX]],
        "answer":a and {"ok":a["ok"] is True,"by":words(a["by"],60),"on":datetime.date.fromisoformat(a["on"]).isoformat(),"film":words(a["film"],80),"no":a["no"] and int(a["no"])},
        "sent":[{"no":int(s["no"]),"film":words(s["film"],80),"sec":at(s["sec"]),"spans":[[words(k,40),at(b),at(e)] for k,b,e in s["spans"]]} for s in r.get("sent",[])[-review.SENT_MAX:]]}
    return out

def copy(ctx, name="", new=""):
    """A second film with files of its own. name: what makes it a version of this film ("German", "15 seconds"); without one it is a copy that goes its own way. new: its id. Returns its id."""
    old=ctx["fid"]; was=ctx.get("root") or {}; root={"root":{"film":was.get("film") or old,"as":", ".join(filter(None,(was.get("as"),name)))}} if name else {}; new=new or uuid.uuid4().hex[:12]; ctx={k:v for k,v in ctx.items() if k not in LEFT}
    more={} if name else {k:v for k,v in film.beside(old).items() if k!="review"}; all_=files({**ctx,"beside":more}); room(sum(f.stat().st_size for f in all_))  # a version needs other words, and what somebody said about the first film is not about the copy
    try:
        for f in all_: shutil.copy(f,OUTDIR/f.name.replace(old,new,1))
        film.save({**renamed(ctx,old,new),**root,"title":f"{ctx['title'][:100]} {f'({name})' if name else 'copy'}"})
        if more: film.beside(new,**renamed(more,old,new))
    except BaseException: clear(new); raise
    projects.follow(old,new); return new

class Out:
    """Where the zip is written: what is in it goes to the browser at once, so a film of many GB needs no second place on the disk."""
    def __init__(self): self.got=[]
    def write(self, data): self.got.append(bytes(data)); return len(data)
    def flush(self): pass
    def take(self): got,self.got=self.got,[]; return b"".join(got)
def pour(z, out, f, name):
    """A file into the zip z, piece by piece."""
    with f.open("rb") as src, z.open(zipfile.ZipInfo(name),"w",force_zip64=True) as dst:
        while data:=src.read(1<<20): dst.write(data); yield out.take()
def pack(ctx):
    """The .slate file, piece by piece."""
    ctx={k:v for k,v in ctx.items() if k not in LEFT}; more=film.beside(ctx["fid"]); out=Out()
    with zipfile.ZipFile(out,"w") as z:
        z.writestr("film.json",json.dumps({"slate":KNOWN,"film":ctx,"beside":more},ensure_ascii=False).encode("utf-8","replace"))
        for f in files({**ctx,"beside":more}): yield from pour(z,out,f,f.name)
    yield out.take()

def checked(x, key="", take=False):
    """Refuse a manifest that Slate Studio did not write. take: inside a take, where "sound" is a file and not a description."""
    if key in WORDS and not (take and key=="sound"): return
    if isinstance(x,dict):
        for k,v in x.items():
            if not re.fullmatch(r"\w{1,40}",k): raise ValueError(k)
            checked(v,k,take or key=="takes")
    elif isinstance(x,list):
        for y in x: checked(y,key,take or key=="takes")
    elif isinstance(x,str) and not SAFE.fullmatch(x): raise ValueError(key)
def no_number(x): raise ValueError(x)
def mended(t, fid):
    """What improve.py left in a take, out of a file: only what it writes there. Its names become paths, and "aim" goes to ffmpeg."""
    if "aim" in t:
        x,y=t["aim"]
        if not all(type(k) in (int,float) and 0<=k<=1 for k in (x,y)): raise ValueError("aim")
    if "better" not in t: return
    b=t["better"]; of=b["of"]; named=lambda n: isinstance(n,str) and re.fullmatch(own(fid),n)
    if not (named(of["source"]) and (of["sound"] is None or named(of["sound"])) and {*b["kinds"]}<={*improve.SOUND,*improve.PICTURE} and type(b["strength"]) in (int,float) and 0<=b["strength"]<=1
            and {*b.get("fit",())}<={"","fill","whole"} and {*of}=={"source","sound"} and {*b}<={"of","kinds","strength","fit"}): raise ValueError("better")
def unpack(src):
    """A .slate file as a new film, or a Problem. Returns the film."""
    new=uuid.uuid4().hex[:12]
    try:
        with zipfile.ZipFile(src) as z:
            top=z.getinfo("film.json")
            if top.file_size>50e6: raise ValueError("film.json")
            d=json.loads(z.read(top),parse_constant=no_number)
            if isinstance(d.get("slate"),int) and d["slate"]>KNOWN: raise Problem("This film was saved by a newer Slate Studio. Update yours, then open it again.")
            ctx=d["film"]; old=ctx["fid"]; film.manifest(old); all_=[i for i in z.infolist() if i is not top]
            if ctx["mode"] not in ("film","ad","edit"): raise ValueError(ctx["mode"])
            for i in all_:
                if not re.fullmatch(own(old),i.filename): raise ValueError(i.filename)
            room(sum(i.file_size for i in all_)); checked(ctx); more=beside(d.get("beside") or {},old,{i.filename for i in all_})  # a file from before has none
            for i in all_:
                with z.open(i) as a, (OUTDIR/i.filename.replace(old,new,1)).open("wb") as b: shutil.copyfileobj(a,b,1<<20)
        ctx=film.complete({k:v for k,v in renamed(ctx,old,new).items() if k not in LEFT})
        for s in ctx["scenes"]:
            for t in s["takes"]: mended(t,new)
        for c in ctx["cast"]:  # their files are named by whoever wrote this one
            if "looks" in c: c["looks"]=[{"id":l["id"],"file":l["file"],**{k:str(l.get(k) or "")[:n] for k,n in (("name",60),("look",1000),("how",120),("of",40))}} for l in c["looks"][:40] if re.fullmatch("[0-9a-f]{6}",l["id"]) and re.fullmatch(own(new),l["file"])]
        film.edit(ctx,{k:ctx[k] for k in ("title","style","synopsis","settings","cast","scenes","sounds") if k in ctx})  # the same bounds as for what the page sends
        if "heard" in ctx: ctx["heard"]=captions.checked(ctx["heard"])
        film.save(ctx); film.beside(new,**renamed(more,old,new)); film.card(ctx)  # what cannot be shown must not get into the list of films
    except Problem: clear(new); raise
    except Exception as e: clear(new); print("film file:",repr(e)[:300]); raise Problem("This is not a film file of Slate Studio, or it is damaged.")
    return ctx
