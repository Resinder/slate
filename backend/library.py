"""Slate Studio — the library: people, places, things and voices that are used in more than one film.
One folder per entry under DATA/library, with entry.json, its picture and its voice; one that breaks never costs the others.
An entry is shaped like a cast member (film.new_member), with what is true about it (about) for the writer; kind "voice" is a voice without a person.
image, look and sample are the base. More of them (docs/library.md): facts, the look in fields; looks, the same one in other clothes or another state;
pictures of other sides; samples of the same voice in other moods; tags. Their files are in the folder more/ of the entry, which an older Slate Studio cannot
delete; small/ holds the picture for the lists, made when it is first asked for.
A film always gets copies, so changing or deleting an entry never changes a film."""
import copy as copying, filecmp, json, re, shutil, threading, time, uuid
from pathlib import Path
import cv2, numpy as np
import config, faces, film, planner, trash

KINDS = (*planner.KINDS,"voice")
FACTS = {"person":("who","age","face","eyes","skin","height","build","hair","marks","clothes","rest"), "place":("what","building","colours","light","around","rest"),
         "object":("what","material","colour","shape","size","marks","rest")}  # who, what: a noun, which the picture model needs first. rest: what fits nowhere else
MORE = {"facts":{},"said":None,"looks":[],"pictures":[],"samples":[],"tags":[],"liked":False,"from":None,"sight":None}  # what an older entry does not have. said: the look that the facts make; sight: what the writer saw in the picture of a place
LISTS = {"looks":("file",40),"pictures":("file",20),"samples":("wav",12)}  # where the name of their file is, and how many there can be
ROLES = ("","face","front","side","back","body")
SMALL = 400  # pixels
lock = threading.RLock()  # taken after film.lock, never before it

# ---------------- what may stand in an entry; it can come from a page or from a stranger's backup ----------------
def text(x, most):
    if not isinstance(x,str): raise ValueError("not a text")
    return " ".join(x.split())[:most]
def facts(given, kind, *more): return {k:v for k in (*FACTS.get(kind,()),*more) if (v:=text(given.get(k) or "",200))}
def said(facts):
    """The fields as the one text that films and older versions know."""
    return ", ".join((v if k in ("who","what","rest") else f"{k} {v}").strip(" .,") for k,v in facts.items())
def tags(given): return list({t.casefold():t for x in given if (t:=text(x,30))}.values())[:12]
def one(what, x, kind):
    """A look, a picture or a sample, with nothing but what belongs there. Its file is checked by the caller."""
    e={"id":x["id"] if re.fullmatch("[0-9a-f]{6}",x.get("id") or "") else uuid.uuid4().hex[:6]}
    if what=="pictures": return {**e,"role":x["role"] if x.get("role") in ROLES else "","name":text(x.get("name") or "",60)}
    if what=="samples": return {**e,"mood":text(x.get("mood") or "",60),"name":text(x.get("name") or "",200),"sec":max(0,min(1e5,float(x.get("sec") or 0)))}
    alike=x.get("alike")  # to the base picture; of: the base picture it was drawn from, so that a newer one can be told
    return {**e,"name":text(x["name"],60),"words":text(x.get("words") or "",500),"changes":facts(x.get("changes") or {},kind,"state","view"),"how":text(x.get("how") or "",120),"of":text(x.get("of") or "",40),
            "alike":None if alike is None else max(-1,min(1,float(alike))),"agreed":x.get("agreed") is True,"still":x.get("still") is True,
            "after":x["after"] if re.fullmatch("[0-9a-f]{6}",x.get("after") or "") else "","made":x.get("made") is True}  # after: the side of a place it is the light of; made: a side that nobody has seen
def sight(x): return x and {"of":text(x["of"],40),"inside":x["inside"] is True,**{k:text(x.get(k) or "",n) for k,n in (("light",60),("far",60),("seen",200),("opposite",160))}}
def extras(e): return [x[key] for k,(key,_) in LISTS.items() for x in e.get(k) or [] if x.get(key)]

def folder(eid):
    if not re.fullmatch("[0-9a-f]{12}",eid): raise KeyError(eid)
    return config.DATA/"library"/eid

def get(eid):
    try: e={"about":"",**copying.deepcopy(MORE),**config.read_note(folder(eid)/"entry.json","id","name","kind","at")}
    except (OSError,ValueError): raise KeyError(eid)
    return e if e["look"]==e.get("said") else {**e,"facts":{}}  # a film or an older version wrote another look: those words count
def file(eid, name):
    """One of its files by the name the entry has for it, or None."""
    d=folder(eid); d=d/"more" if name.startswith("more/") else d; f=(d/name.removeprefix("more/")).resolve()
    return f if f.parent==d.resolve() and f.is_file() else None

def entries():
    """All of them, the last changed first."""
    out=[]
    with lock:
        for d in (config.DATA/"library").glob("*"):
            if not (d/"entry.json").exists(): shutil.rmtree(d,ignore_errors=True); continue  # deleted while its sound was playing
            try: out.append(get(d.name))
            except KeyError: print("library: cannot read",d)
    return sorted(out,key=lambda e:-e["at"])

def put(eid="", image=None, sample=None, **more):
    """Create an entry (without eid), or change one. image: a file; sample: {wav: a file, name, sec}. Both are copied; False removes.
    looks, pictures and samples are the whole list; the file in one is a Path that is copied, or the name it has here already. facts, unless empty, become the look."""
    if more.get("kind","person") not in KINDS: raise ValueError("unknown kind")
    with lock:
        e=get(eid) if eid else {**film.new_member(uuid.uuid4().hex[:12]),"face":None,"about":"",**copying.deepcopy(MORE)}
        d=folder(e["id"]); d.mkdir(parents=True,exist_ok=True)
        def keep(src,was=None,at=""):  # a new name, so that no browser shows the old one
            if was and (d/was).is_file() and filecmp.cmp(src,d/was,shallow=False): return was  # the same picture again: its looks still fit it
            f=d/at/f"{uuid.uuid4().hex[:8]}{src.suffix}"; f.parent.mkdir(exist_ok=True); shutil.copy(src,f); return at+f.name
        if "facts" in more:
            more["facts"]=facts(more["facts"],more.get("kind",e["kind"])); more["said"]=None
            if more["facts"]: more["look"]=more["said"]=said(more["facts"])
            if len(more.get("look") or "")>1000: raise ValueError("The fields hold 1000 characters together. Make some of them shorter.")
        if "sight" in more: more["sight"]=sight(more["sight"])
        if "tags" in more: more["tags"]=tags(more["tags"])
        here=set(extras(e))
        for k,(key,most) in LISTS.items():
            if k not in more: continue
            if len(more[k])>most: raise ValueError(f"There is room for {most} {k}.")
            fresh=[]
            for x in more[k]:
                f=x.get(key)
                if f and not isinstance(f,Path) and f not in here: raise ValueError("There is no such file in this entry.")
                fresh.append({**one(k,x,more.get("kind",e["kind"])),key:keep(f,at="more/") if isinstance(f,Path) else f or None})
            more[k]=fresh
        if image is not None: e["image"]=keep(image,e["image"]) if image else None
        if sample is not None: e["sample"]={**sample,"wav":keep(sample["wav"])} if sample else None
        e.update(more,at=time.time())
        e["face"]=faces.known(d/e["image"]) is not None if e["image"] and e["kind"]=="person" and faces.ready() else None
        config.put(d/"entry.json",json.dumps(e).encode())
        used={"entry.json",e["image"],(e["sample"] or {}).get("wav"),*extras(e),*("small/"+Path(n).stem+".webp" for n in (e["image"],*extras(e)) if n),*([f"small/{Path(e['image']).stem}.glb"] if e["image"] else [])}
        for f in (*d.iterdir(),*d.glob("more/*"),*d.glob("small/*")):
            if f.is_file() and f.relative_to(d).as_posix() not in used:
                try: f.unlink()
                except OSError: pass  # still open in a player; gone with the next change
        return e

def delete(eid):
    """To "Recently deleted". False while a file of it is open."""
    with lock: return trash.take(folder(eid))
def restore(eid):
    with lock: return trash.give(eid,folder(eid))
def twin(d, name, e):
    """A second folder like d, with e as its note, which is written last: without it the folder is swept away."""
    e={**e,"id":uuid.uuid4().hex[:12],"name":e["name"][:55]+" copy","at":time.time()}; to=d.with_name(e["id"]); shutil.copytree(d,to,ignore=shutil.ignore_patterns(name,"*.tmp"))
    (to/name).write_text(json.dumps(e),encoding="utf-8"); return e
def copy(eid):
    with lock: return twin(folder(eid),"entry.json",get(eid))

def small(eid, name):
    """The picture as the lists need it, made once. The picture itself when that fails."""
    src=file(eid,name)
    if not src or src.stat().st_size<30000: return src
    to=folder(eid)/"small"/(src.stem+".webp")
    if to.is_file(): return to
    try:
        im=cv2.imdecode(np.fromfile(src,np.uint8),cv2.IMREAD_UNCHANGED); k=SMALL/min(im.shape[:2])
        data=cv2.imencode(".webp",cv2.resize(im,None,fx=k,fy=k,interpolation=cv2.INTER_AREA) if k<1 else im,[cv2.IMWRITE_WEBP_QUALITY,85])[1].tobytes()
        to.parent.mkdir(exist_ok=True); tmp=to.with_name(uuid.uuid4().hex+".tmp"); tmp.write_bytes(data); config.swap(tmp,to); return to  # two lists may ask at once
    except Exception as ex: print("library: no small picture",repr(ex)[:200]); return src

def mark(look, e):
    """What to say about the picture of a look of this entry: made (a side that Slate made up), old (drawn from an earlier base picture), agreed (the user said it is them), still (hardly anything changed), same, close, other (somebody else), or "" when nobody can tell."""
    if not look["file"]: return "none"
    before=next((l["file"] for l in e["looks"] if l["id"]==look["after"]),look["of"]) if look.get("after") else e["image"]  # a side that was deleted takes nothing from its light
    if look["of"] and look["of"]!=before: return "old"
    if look["agreed"]: return "agreed"
    if look["still"]: return "still"
    if look.get("made"): return "made"
    return "" if (n:=look["alike"]) is None else "same" if n>=faces.SAME else "close" if n>=faces.STRANGER else "other"

def worded(e, l):
    """The person, place or thing with this look in words. What is different takes the place of the usual: with both, the picture model would draw either."""
    side=next((x["changes"] for x in e["looks"] if l.get("after") and x["id"]==l["after"]),{})
    new={**side,**(l["changes"] or {"state":l["words"] or l["name"]})}; gone={*new,*(("hair",) if "age" in new else ()),*(("face",) if "build" in new else ()),*(("light",) if e["kind"]=="place" and "state" in new else ())}
    return ". ".join(x for x in (said({k:v for k,v in e["facts"].items() if k not in gone}) or e["look"].rstrip(" ."),("" if e["facts"] else "Now different: ")+"; ".join(new.values())) if x)[:1000]
def dress(ctx, c, e, again=True):
    """Give a cast member copies of the looks its entry has. again: it came from this entry before. A copy that is there stays as long as its picture does; one that the library has no more stays while a scene shows it."""
    old={l["id"]:l for l in c.get("looks") or []}; new={}
    for l in e["looks"]:
        if not l["file"] or not (f:=file(e["id"],l["file"])): continue
        was=old.get(l["id"]); same=was and was["of"]==f.name and (film.OUTDIR/was["file"]).is_file()
        new[l["id"]]={"id":l["id"],"name":l["name"],"look":worded(e,l),"how":l["how"],"of":f.name,"file":was["file"] if same else film.keep_picture(ctx,c["id"],f)}
    for s in ctx["scenes"]:
        i=(s.get("wears") or {}).get(c["id"])
        if i in old and i not in new and again: new[i]=old[i]
        elif i in old and i in new and any(old[i][k]!=new[i][k] for k in ("look","file")): film.outdate(s)
    c["looks"]=list(new.values())
    for s in ctx["scenes"]: s["wears"]=film.fitting(ctx,s)
def air_to_film(ctx, c, e):
    """The sound of a place, copied when it is another one than the film has. None: it is quiet."""
    s=e["sample"]; f=s and folder(e["id"])/s["wav"]; was=c["sample"] or {}
    if not (s and was.get("of")==f.name and (film.OUTDIR/was["wav"]).is_file()): c["sample"]=s and {**s,"of":f.name,"wav":film.keep_picture(ctx,"air",f)}
def looks_to_film(ctx, cid):
    """The looks that somebody from the library has there now, and the sound of a place; nothing else about them changes."""
    c=film.member(ctx,cid)
    with lock:
        e=get(c.get("saved") or ""); dress(ctx,c,e)
        if e["kind"]==c["kind"]=="place": air_to_film(ctx,c,e)
def base_to_film(ctx, cid):
    """The picture in the library counts: when the film has another one, it takes that, and every scene that shows it is drawn again."""
    c=film.member(ctx,cid)
    with lock:
        e=get(c.get("saved") or ""); f=e["image"] and folder(e["id"])/e["image"]
        if not f: raise ValueError("It has no picture in the library.")
        if c["image"] and (film.OUTDIR/c["image"]).is_file() and filecmp.cmp(f,film.OUTDIR/c["image"],shallow=False): c["base"]=c["image"]; return
        c["image"]=c["base"]=film.keep_picture(ctx,c["id"],f); c.update(look=e["look"] or c["look"],own=e["own"]); dress(ctx,c,e); film.redrawn(ctx,c)

def stand(e): return [e["image"],(e["sample"] or {}).get("wav"),sorted([l["id"],l["file"]] for l in e["looks"] if l["file"])]
def newer(ctx, c):
    """What the library has newer than the film's copy: any of picture, looks, sound, voice. A picture that only the film changed is not older, and what the user left as it is is not said again. An old film that does not know what it copied says nothing."""
    try: e=get(c.get("saved") or "")
    except KeyError: return []
    if c.get("left")==stand(e): return []
    same=lambda a,name: bool(name) and (film.OUTDIR/name).is_file() and filecmp.cmp(a,film.OUTDIR/name,shallow=False)
    now=e["image"] and folder(e["id"])/e["image"]; of={l["id"]:l["file"] and Path(l["file"]).name for l in e["looks"]}; s=c["sample"] or {}; out=[]
    if now and now.is_file() and c.get("base") and (film.OUTDIR/c["base"]).is_file() and not same(now,c["base"]) and not same(now,c["image"]): out.append("picture")
    if any(of.get(l["id"]) and of[l["id"]]!=l["of"] for l in c.get("looks") or []): out.append("looks")
    if s.get("of") and e["sample"] and not c["voice"] and Path(e["sample"]["wav"]).name!=Path(s["of"]).name and bool(s.get("air"))==bool(e["sample"].get("air")): out.append("sound" if s.get("air") else "voice")
    return out
def all_newer(ctx):
    """For the page: {id, what, scenes: how many are drawn again, lines: how many are spoken again, sec: about how long the videos take, image, sample: of the library, looks: [{name, was, image}]}."""
    out=[]
    for c in ctx["cast"]:
        if not (what:=newer(ctx,c)): continue
        e=get(c["saved"]); at=lambda n: n and f"/library/{e['id']}/{n}?small=1"; mine={l["id"]:l for l in c.get("looks") or []}
        looks=[{"id":l["id"],"name":l["name"],"was":mine[l["id"]]["file"],"image":at(l["file"])} for l in e["looks"] if l["file"] and l["id"] in mine and Path(l["file"]).name!=mine[l["id"]]["of"]] if "looks" in what else []
        again=[s for s in ctx["scenes"] if c["id"] in s["cast"] and not film.own_take(s) and ("picture" in what or (s.get("wears") or {}).get(c["id"]) in [l["id"] for l in looks])]
        out.append({"id":c["id"],"what":what,"scenes":len(again),"lines":sum(x["speaker"]==c["id"] for s in ctx["scenes"] for x in film.turns(s)) if "voice" in what else 0,"sec":round(sum(film.cost(ctx,s) for s in again)),"image":at(e["image"]),"sample":e["sample"] and f"/library/{e['id']}/{e['sample']['wav']}","looks":looks})
    return out
def take_newer(ctx, cid):
    c=film.member(ctx,cid)
    with lock:
        what=newer(ctx,c); e=get(c.get("saved") or "")
        if "picture" in what: base_to_film(ctx,cid)
        if {"looks","sound"}&{*what}: looks_to_film(ctx,cid)
        if "voice" in what: s=e["sample"]; c.update(sample={**s,"name":e["name"],"of":s["wav"],"wav":film.keep_picture(ctx,"voice",folder(e["id"])/s["wav"])},speed=e["speed"])
def leave_newer(ctx, cid): c=film.member(ctx,cid); c["left"]=stand(get(c.get("saved") or ""))

def show(e):
    at=lambda name: name and f"/library/{e['id']}/{name}"
    return {**e,"image":at(e["image"]),"small":e["image"] and at(e["image"])+"?small=1","sample":e["sample"] and {**e["sample"],"wav":at(e["sample"]["wav"])},**{k:[{**x,key:at(x[key]),**({"mark":mark(x,e),"small":x[key] and at(x[key])+"?small=1"} if k=="looks" else {})} for x in e[k]] for k,(key,_) in LISTS.items()}}

def voices(): return [{"id":"lib:"+e["id"],"name":e["name"]} for e in entries() if e["sample"] and not e["sample"].get("air")]

def speaks(voice):
    """A voice id of the UI, lib:<entry>, as g_voice takes it. Anything else is Slate's own voice."""
    if not voice.startswith("lib:"): return {}
    e=get(voice[4:]); return {"like":folder(e["id"])/e["sample"]["wav"]} if e["sample"] and not e["sample"].get("air") else {}

def from_film(ctx, cid="", name=""):
    """Keep a cast member, or without cid the narrator's voice, for other films. Done again, it updates the same entry."""
    if cid: c=film.member(ctx,cid); link=c
    else:
        link=None if ctx["settings"]["voice"] else ctx.get("narrator")
        c={**film.new_member(kind="voice",name=name),"sample":link,"saved":(link or {}).get("saved")}
    sample=None if c["voice"] or bool((c["sample"] or {}).get("air"))!=(c["kind"]=="place") else c["sample"]  # its kind was changed: a voice is no sound of a place
    if not cid and not sample and not ctx["settings"]["voice"] and (t:=film.teller(ctx)): sample={"wav":t["wav"],"name":f"From “{ctx['title']}”","sec":t["sec"]}
    if c["kind"] in ("person","voice") and not sample and (n:=film.first_said(ctx,film.narr_key(ctx,{"narration":"","speaker":cid}))):
        sample={"wav":n["wav"],"name":f"From “{ctx['title']}”","sec":n["sec"]}  # nobody chose this voice, but it is the one people heard
    if c["kind"]=="voice" and not sample: raise ValueError("The narrator has not said anything yet.")
    with lock:
        try: eid=get(c.get("saved") or "")["id"]
        except KeyError: eid=""
        img=c["image"] and film.OUTDIR/c["image"]
        if sample: sample={**{k:v for k,v in sample.items() if k not in ("saved","of")},"wav":film.OUTDIR/sample["wav"]}
        e=put(eid, img if img and img.is_file() else False, sample or (None if c["kind"]=="place" else False), name=(name.strip() or c["name"] or "Someone")[:60], **{k:c[k] for k in ("kind","look","speed","own")})
    if link: link["saved"]=e["id"]
    if cid:  # what the library has now is what this film shows
        c["base"]=c["image"]; c.pop("left",None)
        if c["sample"] and e["sample"]: c["sample"]={**c["sample"],"of":e["sample"]["wav"]}
    return e

def to_film(ctx, eid, cid="", voice=False):
    """Put an entry in a film: as a new cast member, in the place of one (cid; the name in the film stays), or only its voice (without cid the narrator's)."""
    with lock:
        e=get(eid); s=None if e["kind"]=="place" else e["sample"]; voice=voice or e["kind"]=="voice"
        if voice and not s: raise ValueError("There is no voice in this entry.")
        if not (cid or voice) and len(ctx["cast"])>=film.CAST_MAX: raise ValueError("There are too many people and things in this film already.")
        c=film.member(ctx,cid) if cid else None
        if s: was=s["wav"]; s={**s,"name":e["name"],"wav":film.keep_picture(ctx,"voice",folder(eid)/was)}
        if s and (not voice or c and c.get("saved")==eid): s["of"]=was  # the copy may grow old. A voice from another entry is a choice, and on the narrator "of" says that a brand brought it
        if voice: film.attach(ctx,"voice",cid,s if c else {**s,"saved":eid}); return
        if not c: c=film.new_member(name=e["name"]); ctx["cast"].append(c)
        again=c.get("saved")==eid
        c.update(kind=e["kind"],own=e["own"],look=e["look"] or ("" if e["image"] else c["look"]),name=c["name"] or e["name"],image=e["image"] and film.keep_picture(ctx,c["id"],folder(eid)/e["image"]),saved=eid)
        c["base"]=c["image"]  # as long as these two are the same, the film shows what the library has
        if s: c.update(sample=s,voice="",speed=e["speed"])
        if e["kind"]=="place": air_to_film(ctx,c,e)
        dress(ctx,c,e,again)
        film.redrawn(ctx,c)
