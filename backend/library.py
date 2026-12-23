"""Slate Studio — the library: people, places, things and voices that are used in more than one film.
One folder per entry under DATA/library, with entry.json, its picture and its voice; one that breaks never costs the others.
An entry is shaped like a cast member (film.new_member); kind "voice" is a voice without a person.
A film always gets copies, so changing or deleting an entry never changes a film."""
import json, os, re, shutil, threading, time, uuid
import config, faces, film, planner

KINDS = (*planner.KINDS,"voice")
lock = threading.RLock()  # taken after film.lock, never before it

def folder(eid):
    if not re.fullmatch("[0-9a-f]{12}",eid): raise KeyError(eid)
    return config.DATA/"library"/eid

def get(eid):
    try: return json.loads((folder(eid)/"entry.json").read_text(encoding="utf-8"))
    except (OSError,ValueError): raise KeyError(eid)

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
    """Create an entry (without eid), or change one. image: a file; sample: {wav: a file, name, sec, text}. Both are copied; False removes."""
    if more.get("kind","person") not in KINDS: raise ValueError("unknown kind")
    with lock:
        e=get(eid) if eid else {**film.new_member(uuid.uuid4().hex[:12]),"face":None}
        d=folder(e["id"]); d.mkdir(parents=True,exist_ok=True)
        def keep(src): f=d/f"{uuid.uuid4().hex[:8]}{src.suffix}"; shutil.copy(src,f); return f.name  # a new name, so that no browser shows the old one
        if image is not None: e["image"]=keep(image) if image else None
        if sample is not None: e["sample"]={**sample,"wav":keep(sample["wav"])} if sample else None
        e.update(more,at=time.time())
        e["face"]=faces.known(d/e["image"]) is not None if e["image"] and e["kind"]=="person" and faces.ready() else None
        tmp=d/"entry.tmp"; tmp.write_text(json.dumps(e),encoding="utf-8"); os.replace(tmp,d/"entry.json")
        for f in d.iterdir():
            if f.name not in ("entry.json",e["image"],(e["sample"] or {}).get("wav")):
                try: f.unlink()
                except OSError: pass  # still open in a player; gone with the next change
        return e

def delete(eid):
    with lock: (folder(eid)/"entry.json").unlink(missing_ok=True); entries()

def show(e):
    at=lambda name: f"/library/{e['id']}/{name}"
    return {**e,"image":e["image"] and at(e["image"]),"sample":e["sample"] and {**e["sample"],"wav":at(e["sample"]["wav"])}}

def voices(): return [{"id":"lib:"+e["id"],"name":e["name"]} for e in entries() if e["sample"] or e["voice"]]

def speaks(voice):
    """A voice id of the UI, as g_voice takes it: lib:<entry>, or a profile of the voice engine."""
    if not voice.startswith("lib:"): return {"profile":voice}
    e=get(voice[4:]); s=e["sample"]
    return {"like":(folder(e["id"])/s["wav"],s.get("text",""))} if s else {"profile":e["voice"]}

def from_film(ctx, cid="", name=""):
    """Keep a cast member, or without cid the narrator's voice, for other films. Done again, it updates the same entry."""
    if cid: c=film.member(ctx,cid); link=c
    else:
        voice=ctx["settings"]["voice"]; link=None if voice else ctx.get("narrator")
        c={**film.new_member(kind="voice",name=name),"voice":voice,"sample":link,"saved":(link or {}).get("saved")}
    voice=c["voice"]; sample=None if voice else c["sample"]
    if c["kind"] in ("person","voice") and not (voice or sample) and (n:=film.first_said(ctx,film.narr_key(ctx,{"narration":"","speaker":cid}))):
        sample={"wav":n["wav"],"name":f"From “{ctx['title']}”","text":n["key"][0],"sec":n["sec"]}  # nobody chose this voice, but it is the one people heard
    if c["kind"]=="voice" and not (voice or sample): raise ValueError("The narrator has not said anything yet.")
    with lock:
        try: eid=get(c.get("saved") or "")["id"]
        except KeyError: eid=""
        img=c["image"] and film.OUTDIR/c["image"]
        if sample: sample={**{k:v for k,v in sample.items() if k!="saved"},"wav":film.OUTDIR/sample["wav"]}
        e=put(eid, img if img and img.is_file() else False, sample or False, voice=voice, name=(name.strip() or c["name"] or "Someone")[:60], **{k:c[k] for k in ("kind","look","speed","own")})
    if link: link["saved"]=e["id"]
    return e

def to_film(ctx, eid, cid="", voice=False):
    """Put an entry in a film: as a new cast member, in the place of one (cid; the name in the film stays), or only its voice (without cid the narrator's)."""
    with lock:
        e=get(eid); s=e["sample"]; voice=voice or e["kind"]=="voice"
        if voice and not (s or e["voice"]): raise ValueError("There is no voice in this entry.")
        if not (cid or voice) and len(ctx["cast"])>=film.CAST_MAX: raise ValueError("There are too many people and things in this film already.")
        c=film.member(ctx,cid) if cid else None
        if s: s={**s,"name":e["name"],"wav":film.keep_picture(ctx,"voice",folder(eid)/s["wav"])}
        if voice:
            if s: film.attach(ctx,"voice",cid,s if c else {**s,"saved":eid})
            elif c: c.update(voice=e["voice"],sample=None)
            else: ctx["settings"]["voice"]=e["voice"]
            return
        if not c: c=film.new_member(name=e["name"]); ctx["cast"].append(c)
        c.update({k:e[k] for k in ("kind","look","own")},name=c["name"] or e["name"],image=e["image"] and film.keep_picture(ctx,c["id"],folder(eid)/e["image"]),saved=eid)
        if s or e["voice"]: c.update(sample=s,voice=e["voice"],speed=e["speed"])
        film.redrawn(ctx,c)
