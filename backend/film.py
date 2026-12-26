"""Slate Studio — film projects. One JSON manifest per film on disk is the only source of truth: the UI edits it,
a render brings the film up to date with it, and nothing is lost when the server stops.
Every render of a scene is kept as a "take"; the scene's `take` index says which one is in the film."""
import copy, hashlib, json, os, re, shutil, threading, time, uuid
from pathlib import Path
import cv2
import numpy as np
import faces, finish, grade, models, motion, planner, props, reviewer, rig, stage, titles
import stills as sizes  # stills() here gives scenes their first picture
import pipeline as P
from config import *

DEFAULTS = {"fmt":"YouTube 16:9 (832×480)","cw":832,"ch":480,"imgmodel":"auto","vidmodel":"auto","lora":"","lora_weight":0.8,"upscale":"None","detail":False,"lang":"en",
    "fps":24,"consistent":True,"dialogue":False,"narrate":True,"voice":"","manner":"","told_by":"","reader":"","speed":1.0,"voice_effect":"","sfx":False,
    "music":True,"musicstyle":"","remix":0.0,"tempo":0,"key":"","beat":"4","lyrics":"","lyrics_lang":"en",
    "vol_voice":100,"vol_music":100,"vol_sfx":100,"fade":False,"match":True,"match_by":70,"match_tone":True,"finish":finish.BEST,
    "qc_check":True,"autofix":True,"qc_threshold":QC_REGEN_THRESHOLD,"qc_retries":1, **titles.DEFAULTS}
EDIT = {"narrate":False,"music":False,"qc_check":False,"match":False,"finish":"none","upscale":"1080p","fps":30}  # a film cut from the user's own files: nothing asks for a model
LARGE = {"1080p":1080,"4K":2160}  # lines on the short side
RATE = 3.2   # seconds per megapixel-frame (measured on an RTX 5070 Ti); replaced by the last real render
FOLLOWED = 35  # seconds for one second that follows a video, the same way
QUICK = 12     # seconds for one second with LTX-2, the same way: it draws at one size, whatever the frame
KEEP = 0.5   # a trimmed take keeps at least this many seconds
lock = threading.RLock()  # hold it around load -> change -> save

# ---------------- manifest ----------------
def manifest(fid):
    if not re.fullmatch("[0-9a-f]{12}", fid): raise ValueError("bad film id")
    return OUTDIR/f"{fid}.job.json"

def save(ctx):
    with lock: put(manifest(ctx["fid"]),json.dumps(ctx,ensure_ascii=False).encode("utf-8","replace"))  # see Answer in web/common.py

def beside(fid, **new):
    """What goes with a film where it is put online: post {title, words, tags} and cover, a file name; and review, what review.py keeps. new: what to change. It has a file of its own, because a running job saves the manifest as it was when it began."""
    p=manifest(fid).with_name(f"{fid}_post.json")
    with lock:
        got=read_own(p,{})
        if new and manifest(fid).is_file(): got.update(new); put(p,json.dumps(got).encode())
    return {"review":{"notes":[],"answer":None,"sent":[]},**got}

def load(fid):
    """The film's manifest, or None if there is no such film."""
    with lock:
        p=manifest(fid)
        if not p.is_file(): return None
        ctx=read_note(p,"fid","scenes")
        if "settings" not in ctx: ctx=migrate(ctx); save(ctx)
        return complete(ctx)

def begin(ctx, what, scene, again):
    """Note in the film which job works on it now, so that it is known after a crash. scene: the one scene (or cast member) it is about. again: [the last part of the address, the body] of the request that goes on with it.
    The job saves the film as it has it, so the note belongs in the job's own ctx."""
    ctx["began"]={"what":what,"scene":scene,"again":again,"takes":sum(len(s["takes"]) for s in ctx["scenes"])}; save(ctx)
def ended(fid):
    """The job came to an end that the user was told about: done, stopped or failed."""
    with lock:
        ctx=load(fid)
        if ctx and ctx.pop("began",None): save(ctx)

def complete(ctx):
    """Give a film from before some feature what it does not have yet, so that it stays as it was made."""
    for k,v in {**DEFAULTS,"fps":32,"match":False,"match_tone":False,"finish":"none"}.items(): ctx["settings"].setdefault(k,v)
    t,s=ctx.get("title",""),ctx.get("synopsis","")  # before 2026-12-24 a title from the synopsis was cut after 60 letters, also inside a word
    if len(t)==60 and (s:=" ".join(s.split())).startswith(t) and s[60:61].strip(): ctx["title"]=called(s)
    x=ctx.pop("export",None); ctx.setdefault("exports",[x] if x else [])  # before 2026-12-24 a film kept one
    ctx.setdefault("cast",[]); ctx.setdefault("tunes",[ctx["score"]] if ctx.get("score") else [])
    for c in ctx["cast"]: c.setdefault("manner","")
    for s in ctx["scenes"]+ctx.get("removed",[]):
        for k,v in new_scene().items(): s.setdefault(k,v)
        if s["motion"] not in MOTION_EN: s["motion"]="static"
    return ctx

def all_films():
    for p in sorted(OUTDIR.glob("*.job.json"), key=mtime, reverse=True):
        try: yield load(p.name[:12])
        except Exception as e: print("unreadable film:", p.name, repr(e)[:200])

def new_scene(sid=None, **fields):
    return {"id":sid or uuid.uuid4().hex[:6], **planner.normalize_scene({}), **fields,
            "takes":[], "take":None, "stale":False, "image":None, "own":False, "end":None, "end_own":False, "follow":None, "imgmodel":"", "vidmodel":""}  # the last two: "" is what the film says

SOUNDS_MAX = 60
def lay_sounds(ctx, want):
    """The pieces of sound the user lays anywhere under the film, matched by id like the scenes; a new one may be "like" one there is (split, copied). Their files are never named by the UI."""
    old={x["id"]:x for x in ctx.get("removed_sounds",[])+ctx.get("sounds",[])}; out=[]; used=set()
    for x in want[:SOUNDS_MAX]:
        sid=str(x.get("id","")); s=old.get(sid) or old.get(x.get("like"))
        if not s or sid in used or not re.fullmatch("[0-9a-f]{6}",sid): continue
        def num(k,lo,hi):
            v=float(x.get(k,s.get(k)))
            if v!=v: raise ValueError("not a number")
            return round(max(lo,min(hi,v)),3)
        used.add(sid); a=num("from",0,max(0,s["sec"]-.1))
        out.append({**s,"id":sid,"at":num("at",0,36000),"from":a,"len":num("len",min(.1,s["sec"]),s["sec"]-a),"vol":int(num("vol",0,200)),"talk":bool(x.get("talk",s["talk"])),"fade":bool(x.get("fade",s["fade"]))})
        for k in ("fade_in","fade_out"):  # seconds; fade is how older films say both
            out[-1].pop(k,None)
            if x.get(k,s.get(k)) is not None: out[-1][k]=num(k,0,30)
    ctx["sounds"]=out; ctx["removed_sounds"]=[x for i,x in old.items() if i not in used]

def ramps(x):
    """Seconds in which a sound of the user's comes and goes."""
    old=min(1,x["len"]/2) if x["fade"] else 0; a,b=(old if x.get(k) is None else x[k] for k in ("fade_in","fade_out")); k=min(1,x["len"]/max(a+b,.001)); return round(a*k,3),round(b*k,3)

CAST_MAX = 40
def new_member(cid=None, **fields):
    """Someone or something the film shows more than once. sample: the voice to copy when no saved voice is chosen. manner: how their voice sounds, for the first line when there is nothing to copy."""
    return {"id":cid or uuid.uuid4().hex[:6], "kind":"person", "name":"", "look":"", "manner":"", **fields, "image":None, "own":False, "voice":"", "sample":None, "speed":1.0}

def twin(s, sid):
    """A copy of a scene with its takes. A new recording replaces the old file, so the copy has sound files of its own."""
    s={**copy.deepcopy(s),"id":sid}; s.pop("before",None); s.pop("noises",None); s.pop("voices",None)  # its earlier versions stay with the first one
    for sound,k in [(n,k) for n in recorded(s) for k in ("wav","plain")]+[(s.get("sfx"),"wav")]:
        if sound and (f:=OUTDIR/(sound.get(k) or "?")).is_file(): sound[k]=shutil.copy(f,f.with_name(f"{f.name[:12]}_{sid}_{uuid.uuid4().hex[:6]}_{k}{f.suffix}")).name
    return s

def create(synopsis, mode, cta, settings, plan):
    ctx={"fid":uuid.uuid4().hex[:12],"title":plan.get("title") or called(synopsis) or "Untitled","synopsis":synopsis,"mode":mode,"cta":cta,
         "style":plan.get("style",""),"settings":dict(DEFAULTS),"cast":[new_member(**c) for c in plan.get("cast",[])],"tunes":[],"scenes":[new_scene(**s) for s in plan["scenes"]]}
    card={"card":True,"card_text":cta} if mode=="ad" and cta.strip() else {}  # an ad ends on what to do
    return edit(ctx, {"settings":{**(EDIT if mode=="edit" else {**card,"finish":finish.picked(plan.get("finish"),ctx["style"])}),"manner":plan.get("manner",""),**settings}})

# how the moves were written in the prompts of films from before film projects, to read them back
OLD_MOTION = {
    "dolly in":"the camera slowly dollies in toward the subject", "dolly out":"the camera slowly pulls back revealing the wider scene",
    "slow zoom":"slow subtle cinematic zoom in", "zoom out":"slow zoom out from the subject", "crash zoom":"sudden fast crash zoom onto the subject",
    "pan left":"the camera pans to the left", "pan right":"the camera pans to the right", "whip pan":"very fast whip pan with motion blur",
    "tilt up":"the camera tilts upward", "tilt down":"the camera tilts downward",
    "truck left":"the camera slides sideways to the left, parallax in the background", "truck right":"the camera slides sideways to the right, parallax in the background",
    "crane up":"the camera cranes upward in a rising reveal", "crane down":"the camera cranes down toward the ground",
    "orbit":"the camera smoothly orbits around the subject", "bullet time":"dramatic bullet-time rotation around the frozen subject",
    "tracking":"tracking shot, the camera follows the moving subject", "leading":"the camera moves backward in front of the subject as it comes toward us",
    "fpv":"fast first-person drone flight through the scene", "aerial":"aerial drone shot gliding high above the place",
    "handheld":"handheld camera, subtle natural shake", "rack focus":"rack focus, the sharpness shifts from the foreground to the background"}
def migrate(old):
    """Manifests from before film projects: keep the film, and bring back takes that only existed as files."""
    fid=old["fid"]; styles=[]; scenes=[]
    fmt=next((k for k,v in FORMATS.items() if v==(old["w"],old["h"])),"Custom")
    for i,s in enumerate(old["scenes"]):
        head,_,tail=s["prompt"].partition(s["visual"]); styles.append(head.strip(" ,"))
        sc=new_scene(visual=s["visual"], seconds=int(s.get("planned_sec") or 5), narration=s.get("narration",""), continues=i>0,
                     motion=next((k for k,v in OLD_MOTION.items() if v==tail.strip(" ,")),"static"))
        files=sorted(OUTDIR.glob(f"{fid}_scene{i}.mp4"))+sorted(OUTDIR.glob(f"{fid}_scene{i}[a-z]*.mp4"), key=lambda p:p.stat().st_mtime)
        for f in files:
            try: sec=P.ff_dur(f); th=P.frame_at(f, sec/2, f.with_suffix(".jpg"))
            except RuntimeError as e: print("migrate:", e); continue
            if s.get("clip") and f.name==Path(s["clip"]).name:
                sc["take"]=len(sc["takes"]); q=(old.get("qc") or [])[i:i+1]
            else: q=[]
            sc["takes"].append({"clip":f.name,"thumb":th.name,"image":None,"follows":None,"size":[old["w"],old["h"]],"sec":sec,
                "qc":{k:q[0].get(k) for k in ("match","depicts","issues")} if q and q[0].get("match") is not None else None})
        wav=s.get("narr_wav")
        if wav and (OUTDIR/Path(wav).name).is_file():
            sc["narr"]={"key":[s["narration"],old.get("lang","en"),""],"wav":Path(wav).name,"sec":P.ff_dur(OUTDIR/Path(wav).name)}
        scenes.append(sc)
    for a,b in zip(scenes,scenes[1:]):  # the old renderer always chained; do not report those seams as broken
        if a["take"] is not None and b["take"] is not None: b["takes"][b["take"]]["follows"]=a["takes"][a["take"]]["clip"]
    keep={k:old[k] for k in ("music","sfx","upscale","narrate","lang","qc_check","autofix","qc_threshold","qc_retries") if k in old}
    ctx={"fid":fid,"title":called(old["synopsis"]),"synopsis":old["synopsis"],"mode":"film","cta":"","style":styles[0] if styles else "",
         "settings":{**DEFAULTS,"fmt":fmt,"cw":old["w"],"ch":old["h"],"imgmodel":old.get("mdl","auto"),"musicstyle":old.get("music_prompt",""),**keep,"fps":32,"match":False,"match_tone":False,"finish":"none"},"cast":[],"scenes":scenes}
    f=OUTDIR/f"{fid}.mp4"
    if f.is_file():
        ctx["file"]=f.name  # a scene redone after the last mix never reached the film: then it is out of date
        newest=max(((OUTDIR/s["takes"][s["take"]]["clip"]).stat().st_mtime for s in scenes if s["take"] is not None), default=0)
        ctx["built"]=signature(ctx) if newest<=f.stat().st_mtime else None
    return ctx

DRAWN = ("visual","shot","angle","lens","light","blocking","cast","wears","stage","stage_end")  # what a scene's picture is made from
STILL = re.compile("style|shot|angle|visual|where|look_.*|light|lens")  # the parts of the words that a picture is drawn from, see prompt()
MOVED = ("motion","seconds","ending","photo","fit")                     # what its movement is made from, besides the picture
def outdate(s, picture=True):
    """What the scene shows was changed: its take is out of date, and so is its picture unless it is the user's own."""
    s["stale"]=s["stale"] or bool(s["takes"]) and not own_take(s)
    if picture and not s["own"]: s["image"]=None
    s.pop("before",None)
def told(ctx, s): return [ctx["style"],frame_size(ctx),*(s[k] for k in DRAWN+MOVED),motion.action(s),(s.get("follow") or {}).get("clip"),s["end_own"] and s["end"]]+[[s["imgmodel"],s["vidmodel"]]]*bool(s["imgmodel"] or s["vidmodel"])+[s.get("reworded")]*bool(s.get("reworded"))
def lay_by(ctx, what, name, value):
    """The user takes something of their own out of the film. The file stays, and undo asks for it by this name (a song: its title, else its file)."""
    ctx.setdefault("laid_by",{})[f"{what}:{name}"]=value
def put_back(ctx, what, name):
    """What was taken out under this name, or None when there is no such thing or its file is gone."""
    x=ctx.get("laid_by",{}).get(f"{what}:{name}") if isinstance(name,str) else None; f=x.get("clip") or x.get("image") or x.get("wav") if isinstance(x,dict) else x
    return x if f and (OUTDIR/f).is_file() else None
def taken_back(s, was, words, new):
    """Remembers what a scene had before its words, the look or the format changed, and gives it back when they return (undo): the take fits again. Anything else that happened to the scene ends that."""
    had=lambda x,*more: {k:x[k] for k in ("stale","image","end",*more)}; now=lambda x: had(x,"take","own")
    if words==new or s["take"]!=was["take"] or s["own"]!=was["own"]: return
    b=was.get("before"); b=b if b and b["now"]==now(was) else {"words":words,"had":had(was)}
    if b["words"]==new: s.update(b["had"]); s.pop("before",None)
    else: s["before"]={**b,"now":now(s)}

def edit(ctx, e):
    """Apply an edit from the UI. Scenes and cast come as full lists, matched by id: that covers edit, add, remove and reorder. A new scene may be "like" one there is: a copy of it."""
    st=ctx["settings"]; style=ctx["style"]; size=frame_size(ctx); before={s["id"]:(dict(s),told(ctx,s)) for s in ctx.get("removed",[])+ctx["scenes"]}
    for k in ("title","style","synopsis"):
        if k in e: ctx[k]=str(e[k]).strip()[:4000]
    if "error" in e and not e["error"]: ctx["error"]=None; ctx.pop("began",None)  # read, and closed
    for k,v in (e.get("settings") or {}).items():
        if k in DEFAULTS: st[k]=type(DEFAULTS[k])(v)
    if st["fps"] not in FPS or st["key"] not in ("",*KEYS) or st["beat"] not in ("2","3","4","6"): raise ValueError("unknown choice")
    if st["voice_effect"] not in VOICE_EFFECTS: st["voice_effect"]=""
    if st["finish"] not in finish.LOOKS: st["finish"]="none"
    if st["reader"]!="steady": st["reader"]=""  # who reads the narrator: VoxCPM2, or ZONOS3-Mini for who picks it
    st["manner"]=" ".join(st["manner"].split())[:120]
    titles.bound(st)
    for k,lo,hi in (("vol_voice",0,200),("vol_music",0,200),("vol_sfx",0,200),("speed",0.5,1.5),("match_by",0,100)): st[k]=max(lo,min(hi,st[k]))
    st["tempo"]=st["tempo"] and max(40,min(220,st["tempo"])); st["lyrics"]=st["lyrics"][:4000]
    if "tune" in e: ctx["score"]={**next(t for t in ctx["tunes"] if t["wav"]==e["tune"]),"tags":music_key(ctx)}
    fresh=set()  # cast members that look different now
    if "cast" in e:
        old={c["id"]:c for c in ctx.get("removed_cast",[])+ctx["cast"]}; cast=[]
        for x in e["cast"][:CAST_MAX]:
            cid=str(x.get("id","")); cid=cid if re.fullmatch("[0-9a-f]{6}",cid) and all(c["id"]!=cid for c in cast) else uuid.uuid4().hex[:6]
            c=old.pop(cid,None) or new_member(cid); was=(c["kind"],c["look"],c["own"])
            c.update(kind=x["kind"] if x.get("kind") in planner.KINDS else "person", name=str(x.get("name") or "").strip()[:60], look=str(x.get("look") or "").strip()[:1000],
                     manner=" ".join(str(x.get("manner",c.get("manner")) or "").split())[:120], voice=str(x.get("voice") or ""), speed=max(0.5,min(1.5,float(x.get("speed") or 1))))
            if x.get("own") is False and c["own"]: lay_by(ctx,"cast",c["image"],c["image"]); c["own"]=False
            elif not c["own"] and (p:=put_back(ctx,"cast",x.get("own"))): c.update(own=True,image=p)
            if x.get("sample") is False and c["sample"]: lay_by(ctx,"sample",c["sample"]["wav"],c["sample"]); c["sample"]=None
            elif not c["sample"] and (p:=put_back(ctx,"sample",x.get("sample"))): c["sample"]=p
            if was!=(c["kind"],c["look"],c["own"]):
                fresh.add(cid)
                if not c["own"]: c["image"]=None
            cast.append(c)
        ctx["cast"]=cast; ctx["removed_cast"]=list(old.values())
    if "sounds" in e: lay_sounds(ctx,e["sounds"])
    known={c["id"] for c in ctx["cast"]}
    st["remix"]=max(0.0,min(0.9,st.get("remix",0.0))); st["lora_weight"]=max(0.1,min(1.5,st.get("lora_weight",0.8)))
    for k,name in (("song","name"),("logo","image")):
        if e.get(k) is False and ctx.get(k): p=ctx.pop(k); lay_by(ctx,k,p[name],p)
        elif not ctx.get(k) and (p:=put_back(ctx,k,e.get(k))): ctx[k]=p
    if e.get("narrator") is False: narrate(ctx,None)
    elif (n:=next((n for n in ctx.get("narrators",[]) if n["wav"]==e.get("narrator")),None)): narrate(ctx,n)
    st["qc_threshold"]=max(0,min(100,st["qc_threshold"])); st["qc_retries"]=max(1,min(QC_MAX_RETRIES,st["qc_retries"]))
    if "scenes" in e:
        old={s["id"]:s for s in ctx.get("removed",[])+ctx["scenes"]}; every=dict(old); used=set(); scenes=[]
        for x in e["scenes"]:
            sid=str(x.get("id","")); sid=sid if re.fullmatch("[0-9a-f]{6}",sid) and sid not in used else uuid.uuid4().hex[:6]
            used.add(sid); s=old.pop(sid,None) or (twin(every[x["like"]],sid) if x.get("like") in every else new_scene(sid))
            was={"wears":{},"reworded":{},"off":[],**s}; s.update(planner.normalize_scene({**x,**{k:x.get(k,was[k]) for k in ("wears","reworded","off")}})); s["cast"]=[c for c in s["cast"] if c in known]
            for p in s["stage"]+s["stage_end"]:  # who stands on the stage is in the scene
                if p["who"] in known and p["who"] not in s["cast"]: s["cast"].append(p["who"])
            s["wears"]=fitting(ctx,s)
            if any(was[k]!=s[k] for k in DRAWN) or begins(was)!=begins(s): outdate(s)
            motion.changed(was,s,x.get("fits") is True)
            anew=[k for k in {*was["reworded"],*s["reworded"]} if (was["reworded"].get(k) or {}).get("text")!=(s["reworded"].get(k) or {}).get("text")]
            if anew: outdate(s,picture=any(STILL.fullmatch(k) for k in anew))
            if "ending" in anew and not s["end_own"]: s["end"]=None
            if any(was[k]!=s[k] for k in MOVED) or motion.action(was)!=motion.action(s): outdate(s,picture=False)
            for k in ("imgmodel","vidmodel"):
                if k in x: s[k]=str(x[k] or "")[:300]
            if was["imgmodel"]!=s["imgmodel"] and not s["own"] and not (scenes and s["continues"]): outdate(s)  # the first one goes on from nothing, whatever it says
            if was["vidmodel"]!=s["vidmodel"] and not s["photo"]: outdate(s,picture=False)
            if x.get("follow") is False and s.get("follow"): lay_by(ctx,"follow",s["follow"]["clip"],s["follow"]); s["follow"]=None; outdate(s,picture=False)
            elif not s.get("follow") and (p:=put_back(ctx,"follow",x.get("follow"))): s["follow"]=p; outdate(s,picture=False)
            if x.get("end_own") is False and s["end_own"]: lay_by(ctx,"end",s["end"],s["end"]); s.update(end_own=False,end=None); outdate(s,picture=False)
            elif not s["end_own"] and (p:=put_back(ctx,"end",x.get("end_own"))): s.update(end_own=True,end=p); outdate(s,picture=False)
            if (was["ending"],was["stage_end"])!=(s["ending"],s["stage_end"]) and not s["end_own"]: s["end"]=None
            t=x.get("take")
            if t!=s["take"] and isinstance(t,int) and 0<=t<len(s["takes"]):
                s["take"]=t; s["stale"]=False
                if not s["own"]: s["image"]=s["takes"][t]["image"]
            if x.get("keep"):
                s["stale"]=False
                if s["take"] is not None: s["takes"][s["take"]]["kept"]=wanted(ctx,s)
            if x.get("fine") and s["take"] is not None: s["takes"][s["take"]]["fine"]=True  # it may look different here, see same()
            if x.get("own") is False and s["own"]: lay_by(ctx,"picture",s["image"],s["image"]); s["own"]=False; s["image"]=None
            elif not s["own"] and (p:=put_back(ctx,"picture",x.get("own"))): s.update(own=True,image=p)
            if x.get("recording") is False and recording(s): n=s.pop("narr"); lay_by(ctx,"recording",n["wav"],n)
            elif not recording(s) and (p:=put_back(ctx,"recording",x.get("recording"))): s["narr"]=p
            for k in ("mute","speech"):
                if k in x: s[k]=bool(x[k])
            if "closer" in x: s["closer"]=max(0,min(50,int(x["closer"] or 0)))
            for t,ends in zip(s["takes"],x.get("trims") or []): trim(t,ends)
            scenes.append(s)
        ctx["scenes"]=scenes; ctx["removed"]=list(old.values())  # kept, so undo brings a scene back with its takes
    chosen={s["id"]:x["noise"] for s,x in zip(ctx["scenes"],e.get("scenes") or []) if isinstance(x.get("noise"),str)}
    said={s["id"]:x["spoken"] for s,x in zip(ctx["scenes"],e.get("scenes") or []) if isinstance(x.get("spoken"),list)}
    for s in ctx["scenes"]:
        here=[c for c in s["cast"] if c in known]
        if style!=ctx["style"] or here!=s["cast"] or fresh&set(here): s["cast"]=here; outdate(s)
        for x in (s,*s["replies"]):
            if x["speaker"] not in known: x["speaker"]=""
        for p in s["stage"]+s["stage_end"]:
            if p["who"] not in known: p["who"]=""
        if size!=frame_size(ctx) and not s["own"]: s["image"]=None
        if wav:=chosen.get(s["id"]): choose_noise(s,wav)
        if wavs:=said.get(s["id"]): choose_voice(ctx,s,wavs)
        if s["id"] in before and not fresh&set(here): taken_back(s,*before[s["id"]],told(ctx,s))
    return ctx

UNDONE = ("style","settings","cast","removed_cast","scenes","removed","sounds","removed_sounds","song","logo","narrator","narrators","brand","score","laid_by")
def snapshot(ctx): return json.dumps({k:ctx[k] for k in UNDONE if k in ctx})
def mark(ctx):
    """Different as soon as something is different that an edit can change. An edit says with it which film it started from."""
    return hashlib.sha1(json.dumps([ctx.get(k) for k in ("title","synopsis",*UNDONE)],ensure_ascii=False,sort_keys=True).encode("utf-8","replace")).hexdigest()[:12]
def go_back(ctx, was):
    """The film as it was at this snapshot, for changes that the server makes (a file, a brand, a new take). What was made since then and does not stand against it stays: nobody renders twice because of undo."""
    x=json.loads(was); now={s["id"]:s for s in ctx.get("removed",[])+ctx["scenes"]}; people={c["id"]:c for c in ctx["cast"]}
    for s in x["scenes"]+x.get("removed",[]):
        if not (n:=now.get(s["id"])): continue
        have={t["clip"] for t in s["takes"]}; more=[t for t in n["takes"] if t["clip"] not in have and not t.get("source")]; s["takes"]+=more
        if s["take"] is None and s["own"]==n["own"] and not own_take(n):
            s.update(image=s["image"] or n["image"],end=s["end"] or n["end"])
            if n["take"] is not None: s.update(take=[t["clip"] for t in s["takes"]].index(n["takes"][n["take"]]["clip"]),stale=n["stale"])
        if n.get("voices"): s["voices"]=n["voices"]
        for k in ("narr","sfx"):  # a new recording replaces the old file
            if n.get(k) and not (n[k].get("own") or (s.get(k) or {}).get("own")) and not (k=="sfx" and any(x["wav"]==(s.get(k) or {}).get("wav") for x in noises(n))) and not (k=="narr" and still_there(ctx,s,n)): s[k]=n[k]  # a version that is still kept can come back
        if n.get("noises"): s["noises"]=n["noises"]
    for c in x["cast"]:
        n=people.get(c["id"])
        if n and not c["image"] and not n["own"] and n["look"]==c["look"]: c["image"]=n["image"]
    x["score"]=x.get("score") or ctx.get("score")
    for k in UNDONE: ctx.pop(k,None)
    ctx.update(x)

def narrate(ctx, voice):
    """The narrator speaks like this sample, or with None like nobody in particular. Earlier ones are remembered, so undo finds them."""
    ctx["narrators"]=list({n["wav"]:n for n in (*ctx.get("narrators",[]),ctx.get("narrator"),voice) if n}.values()); ctx["narrator"]=voice

# ---------------- what is current, what is missing ----------------
def frame_size(ctx): st=ctx["settings"]; return list(P.resolve_fmt(st["fmt"],st["cw"],st["ch"]))
def take(ctx, s):
    """The take that is in the film, or None when the scene still has to be rendered (in this format)."""
    t=s["takes"][s["take"]] if s["take"] is not None else None
    return t if t and t["size"]==frame_size(ctx) and (OUTDIR/t["clip"]).is_file() else None
def trim(t, ends):
    """Leave out seconds at the start and at the end of a take, in whole frames; None: show all of it. The clip itself stays as it is."""
    a,b=map(float,ends or (0,0)); fps=t.get("fps",32); t.pop("trim",None)
    if a!=a or b!=b: raise ValueError("not a number")
    most=max(0,int((t["sec"]-KEEP)*fps)); a=min(most,round(max(0,min(a,t["sec"]))*fps)); b=min(most-a,round(max(0,min(b,t["sec"]))*fps))
    if a or b: t["trim"]=[round(a/fps,4),round(b/fps,4)]
def ends(t): return t.get("trim") or [0,0]
called=planner.called
def length(t): return t["sec"]-sum(ends(t))
def shown_whole(ctx, want, shape):
    """Whether a photo or video of the user's own is seen whole, before a blurred copy of itself. want: fill, whole or "": whole in the Edit room, when more than a third would be cut away. shape: width / height."""
    w,h=frame_size(ctx); return want=="whole" if want else bool(ctx["mode"]=="edit" and shape and max(shape*h/w,w/h/shape)>1.5)
def whole(ctx, s):
    if own_take(s): t=s["takes"][s["take"]]; return shown_whole(ctx,t.get("fit"),t.get("shape"))
    return shown_whole(ctx,s["fit"],(s.get("shape") or {}).get(s["image"]))
def written(ctx):
    """The words on each scene's picture, as titles.py takes them."""
    return [[s["text"],s["text_at"],s["text_size"]] for s in ctx["scenes"]]
def own_take(s):
    """The scene shows the user's own video: a description or look does not change it, and it is never redone by itself."""
    return s["take"] is not None and bool(s["takes"][s["take"]].get("source"))
def recording(s):
    """The user's own narration recording of this scene, or None."""
    n=s.get("narr"); return n if n and n.get("own") and (OUTDIR/n["wav"]).is_file() else None
def turns(s):
    """What is said in a scene, in its order: each line as a scene that has only this one. Several when people answer each other."""
    return [x for x in ({**s,**r,"replies":[]} for r in ({},*(s.get("replies") or []))) if x["narration"]]
def recorded(s):
    """The scene's recording and, when several lines are in it, the recording of each."""
    n=s.get("narr"); return [n,*n.get("parts",[])] if n else []
def uttered(s):
    """[(second in the scene's recording, seconds, words)] of what is said, for the captions."""
    n=s["narr"]; return [(p["at"],p["sec"],p["key"][0]) for p in n.get("parts",[])] or [(0,n["sec"]," ".join(x["narration"] for x in turns(s)))]
def clip_sound(t, s): return t.get("sound") if t and not s.get("mute") else None
def speech(t, s):
    """The sound of the user's video when somebody speaks in it: it is mixed like narration, so the music goes down."""
    return clip_sound(t,s) if s.get("speech") else None
def heard(s): return s["sound"] or s["visual"]
AIR = .5  # how loud the sound of a place is beside the effects
def air(ctx, s):
    """The sound of the place that this scene shows, or None. A video that brings its own sound has that of its place in it."""
    if clip_sound(take(ctx,s),s): return None
    return next((x for i in s["cast"] for c in ctx["cast"] if c["id"]==i and c["kind"]=="place" and (x:=c["sample"] or {}).get("air") and (OUTDIR/x["wav"]).is_file()),None)
def sounds(ctx, s):
    """Does the scene need sound effects? Not when the user's video brings its own sound, or when nobody says what is heard. Where the place has a sound, none are guessed from the picture."""
    return bool(s["sound"] if air(ctx,s) else heard(s)) and not clip_sound(take(ctx,s),s)
def effect(ctx, s):
    """The sound effects made for this scene, if they still fit: made from the same words, and long enough."""
    x=s.get("sfx") or {}; return x if x.get("of")==heard(s) and x["sec"]>=(take(ctx,s) or {"sec":s["seconds"]})["sec"] and (OUTDIR/x["wav"]).is_file() else None
VERSIONS = 8  # of one sound that are kept, with the one in the film
def noises(s):
    """Every version of the scene's sound effects, the oldest first; one of them is in the film (s["sfx"])."""
    return s.get("noises") or ([s["sfx"]] if s.get("sfx") else [])
def choose_noise(s, wav):
    """Another version of the scene's effects goes into the film. A name that is not one of them, or was made from other words, changes nothing."""
    s["sfx"]=next((x for x in noises(s) if x["wav"]==wav and x.get("of")==heard(s) and (OUTDIR/wav).is_file()),s.get("sfx"))
def long_enough(ctx, have):
    """{number of a scene: the versions of its effects that last as long as they are heard}. have: recordings()"""
    need={}; long=[b-a for a,b in spans(ctx).values()]
    for i,x in enumerate(have):
        if x: need[x[2]]=max(need.get(x[2],0),x[1]+long[i],(take(ctx,ctx["scenes"][x[2]]) or {"sec":0})["sec"])
    fits=lambda s,sec: [{"wav":x["wav"],"sec":x["sec"]} for x in noises(s) if x.get("of")==heard(s) and x["sec"]>=sec and (OUTDIR/x["wav"]).is_file()]
    return {n:fits(ctx["scenes"][n],sec) for n,sec in need.items()}
JUMP = .02    # seconds: how long one recording crosses over to a later place of itself
SOFT = .04    # seconds: how a sound comes and goes at a cut, so that it does not click
CROSS = .8    # seconds in which the effects of a scene that goes on take the place of those before it
LONGEST = 60  # seconds: no more scenes share one recording
def goes_on(ctx, i):
    """The place is the same as in the scene before, so its sound goes on: the shot continues, or both are parts of one clip that was split."""
    s=ctx["scenes"][i]; t=take(ctx,s); p=take(ctx,ctx["scenes"][i-1]) if i else None
    return bool(i and (s["continues"] and not own_take(s) or p and t and p["clip"]==t["clip"] and abs(p["sec"]-ends(p)[1]-ends(t)[0])<SOFT))
def shares_sound(ctx, i):
    """Scene i goes on, and the same is heard in it as in the one before: one recording is enough for both."""
    a,s=ctx["scenes"][i-1],ctx["scenes"][i]; return goes_on(ctx,i) and heard(a)==heard(s) and sounds(ctx,a) and sounds(ctx,s)
def recordings(ctx):
    """The sound effects of each scene: (the recording, the second of it at which the scene begins, the number of the scene it was made for), or None when it has to be made."""
    out=[]; long=[b-a for a,b in spans(ctx).values()]
    for i,s in enumerate(ctx["scenes"]):
        x,at,n=out[-1] if i and out[-1] and shares_sound(ctx,i) else (None,0,0)
        if x and x["sec"]>=(at:=at+long[i-1])+long[i]: out.append((x,at,n))
        else: x=sounds(ctx,s) and effect(ctx,s); out.append((x,ends(take(ctx,s) or {})[0],i) if x else None)
    return out
def logo(ctx): return (ctx.get("logo") or {}).get("image")
STORYTELLER = "warm, experienced storyteller, natural and unhurried"
def tone(ctx): return [ctx["settings"]["manner"] or STORYTELLER,ctx["settings"]["lang"]]
def teller(ctx):
    """The voice that was made for this film, as long as its tone and language are the same, or None. Only heard when nobody chose a narrator."""
    return next((t for t in ctx.get("tellers",[]) if t["made"]==tone(ctx) and (OUTDIR/t["wav"]).is_file()),None)
def voice_key(ctx):  # "": a film from before, whose narrator goes on like its first recording; "new": the voice is still to be made
    return ctx["settings"]["voice"] or (ctx.get("narrator") or teller(ctx) or {}).get("wav") or ("new" if ctx["settings"]["manner"] else "")
def fitting(ctx, s):
    """Which look who wears in this scene, {cast id: look id}: only of those who are in it and have that look. Who is not named looks as usual."""
    return {c["id"]:l for c in ctx["cast"] if (l:=(s.get("wears") or {}).get(c["id"])) and c["id"] in s["cast"] and any(x["id"]==l for x in c.get("looks") or [])}
def worn(s, c): return next((l for l in c.get("looks") or [] if l["id"]==(s.get("wears") or {}).get(c["id"]) and (OUTDIR/l["file"]).is_file()),None)
def dressed(s, c):
    """The cast member as this scene shows it: with the picture and the words of the look it wears there. Do not change what comes back: it may be a copy."""
    l=worn(s,c); return {**c,"look":l["look"],"image":l["file"]} if l else c
def acted(ctx, s):
    """How the line is said: as somebody speaks who looks like this (ill: weak and slow), and what the scene says about it."""
    c=speaker(ctx,s); l=worn(s,c) if c else None; return ", ".join(x for x in ((l or {}).get("how"),s.get("how")) if x)
def members(ctx, s): return [dressed(s,c) for i in s["cast"] for c in ctx["cast"] if c["id"]==i]
def speaker(ctx, s): return next((c for c in ctx["cast"] if c["id"]==s["speaker"]),None)
def says(ctx, s):
    """Whose voice says the line: the cast member who speaks, or who tells the film. None: a narrator who is nobody in it."""
    return speaker(ctx,s) or next((c for c in ctx["cast"] if c["id"]==ctx["settings"]["told_by"]),None)
def led(s):
    """The user's video whose people show the people of this scene how to move, or None."""
    f=s.get("follow"); return f if f and not s["photo"] and (OUTDIR/f["clip"]).is_file() and models.has("follow") else None
def mouth(ctx, s):
    """What the scene's character is seen saying, or None when nobody's lips have to move.
    shortcut: they stand still when several people talk; LTX-2 has to show first that it keeps them apart (#114)."""
    if any(r["narration"] for r in s["replies"]) or not (speaker(ctx,s) and s["lips"] and not s["photo"] and not led(s) and ctx["settings"]["narrate"] and models.has("lips")): return None
    n=recording(s); return n["wav"] if n else narr_key(ctx,s) if s["narration"] else None
def wanted(ctx, s): return {"fps":ctx["settings"]["fps"],"said":mouth(ctx,s)}
def outdated(ctx, s):
    """The take in the film was made for another frame rate, or the lips say something else. The user may keep it all the same."""
    t=take(ctx,s)
    if not t or t.get("source"): return False
    want=wanted(ctx,s); made={"fps":t.get("fps",32),"said":t.get("said")}
    if not models.has("lips"): made["said"]=want["said"]  # it could not be made again
    return want not in (made,t.get("kept"))
def drawer(ctx, s): return s["imgmodel"] or ctx["settings"]["imgmodel"]
def mover(ctx, s): return s["vidmodel"] or ctx["settings"]["vidmodel"]
def addon(ctx, s):
    """The film's style add-on, or "" where the scene's picture model, or the workflow that draws, does not go with it. One that fits nothing in the whole film is said when it draws."""
    lora=ctx["settings"].get("lora",""); m=drawer(ctx,s)
    if not lora or m.startswith(rig.MARK): return lora if rig.takes(m,lora) else ""
    fits=P.draw.usable(lora) if s["imgmodel"] else []; return "" if s["imgmodel"] and (not fits or m!="auto" and m not in fits) else lora
def with_klein(ctx, s=None):
    """Draw with the cast's pictures as references? One model draws the whole film, so that its scenes belong together, except for a scene (s) that has a model of its own."""
    st=ctx["settings"]; return bool(ctx["cast"] and st["consistent"] and (drawer(ctx,s) if s else st["imgmodel"])=="auto" and not st.get("lora") and models.has("references"))
def prev_clip(ctx, i):
    t=take(ctx, ctx["scenes"][i-1]) if i else None
    return t and t["clip"]
def cut_before(ctx, i):
    """Seconds left out at the end of the previous scene: what continues it goes on from the last frame that is shown."""
    return ends(take(ctx, ctx["scenes"][i-1]) or {})[1] if i else 0
def last_picture(ctx, i, tag):
    """The last frame that is shown of the scene before i, in ComfyUI's input folder."""
    t=take(ctx,ctx["scenes"][i-1]); b=cut_before(ctx,i)
    return P.last_frame_to_input(OUTDIR/t["clip"], tag, round((t["sec"]-b)*t.get("fps",32))-1 if b else None)
def jumps(ctx, i):
    """The scene goes on from the one before it, but its take does not start where that one ends now. They meet when it was made from there, or when the other was made to end here."""
    s=ctx["scenes"][i]; t=take(ctx,s)
    if t and i and not cut_before(ctx,i) and (take(ctx,ctx["scenes"][i-1]) or {}).get("leads")==[t["clip"],ends(t)[0]]: return False
    return bool(s["continues"] and t and not t.get("source") and i and (t["follows"]!=prev_clip(ctx,i) or t.get("follows_cut",0)!=cut_before(ctx,i) or ends(t)[0]))
def arrives(ctx, i):
    """Where a new take of scene i has to end, when the next scene goes on from it and stays as it is: [its clip, the seconds left out at its start]. Else None."""
    n=ctx["scenes"][i+1] if i+1<len(ctx["scenes"]) else None; t=n and n["continues"] and take(ctx,n)
    return [t["clip"],ends(t)[0]] if t and not to_render(ctx,n) else None
def ending(s): return [s["ending"],s["stage_end"],s["end"]]
def ends_anew(s):
    """The user said how the scene ends after the take in the film was made: that goes before the next scene."""
    t=s["takes"][s["take"]] if s["take"] is not None else None
    if s["end_own"]: return not t or t.get("ending")!=ending(s)
    return bool(t and (s["ending"] or s["stage_end"]) and (t["ending"]!=ending(s) if "ending" in t else not s["end"]))
def meets(ctx, i):
    """A new take of scene i ends where the next one starts."""
    s=ctx["scenes"][i]; return bool(arrives(ctx,i) and rig.arrives(mover(ctx,s)) and not (s["photo"] or own_take(s) or ends_anew(s) or mouth(ctx,s) or led(s)))
def seen(ctx, s, end=False):
    """The cast in the picture. With a stage: who the camera sees on it, and the places and things nobody put on it."""
    if not (s["stage_end"] if end else stage.start(s)): return members(ctx,s)
    bodies,cam=stage.setting(s,*frame_size(ctx),end); there={b.who["who"] for b in bodies if stage.visible(b,cam)}; placed={p["who"] for p in stage.start(s)+s["stage_end"]}
    return [c for c in members(ctx,s) if c["id"] in there or c["kind"]!="person" and c["id"] not in placed]
def wording(s, part, text, log=None, said=None):
    """One part of what the models are told about a scene: text, or what the user wants to say instead ("" leaves it out). said: the text in English, when that is what is sent. log: where the page reads the parts from."""
    text=text or ""; said=said or text; mine=s.get("reworded",{}).get(part) if text else None  # what is not said cannot be said differently
    if log is not None: log.append({"part":part,"text":mine["text"] if mine else said,"slate":text,"mine":bool(mine),"moved":bool(mine) and mine["of"]!=text})
    return mine["text"].rstrip(" .,") if mine else said

# Words that hardly any other language has. A text without them is asked about, and one that is English already comes back as it is.
IN_ENGLISH = re.compile(r"\b(?:the|and|with|his|their|are|from|into|(?:in|on|of|at|by|to|has) an?)\b",re.I)
def english(ctx, text):
    """What a picture is drawn from instead of the user's words, or None when they are not in English yet: the picture models leave out much of what is said in another language.
    The film keeps it beside the words (`english`), so nothing is out of date by it. Names stay: the pictures of the cast are presented by them."""
    text=text.strip(" .,"); bare=text; here=planner.names_in(names(ctx).values(),text)
    for name in here: bare=bare.replace(name,"")
    if not re.search(r"[^\W\d_]",bare) or IN_ENGLISH.search(bare): return text
    new=ctx.get("english",{}).get(text); return new if new and all(n in new for n in here) else None
def drawn_words(ctx, s, end=False):
    """The user's words that the picture of this scene is drawn from, without those they said differently for the models. end: also those of its last picture."""
    parts=[("style",ctx["style"]),("visual",s["visual"]),("where","" if stage.start(s) or s["stage_end"] else s["blocking"]),*(("look_"+c["id"],c["look"]) for c in seen(ctx,s)),("ending",s["ending"] if end and not s["end_own"] else "")]
    return [x for k,x in parts if x and k not in s.get("reworded",{})]
def to_english(j, ctx, texts):
    """Have the writer put these words into English, all at once: it and ComfyUI do not fit into the memory together. What it did not answer is not asked again in this job, and is drawn from as it is."""
    tried=j.setdefault("tried",[]); new=[x for x in dict.fromkeys(t.strip(" .,") for t in texts) if english(ctx,x) is None and x not in tried]
    if not new: return
    P.check_stop(); j["step"]="Putting the words into English"; tried+=new; P.release("voice"); P.release("comfy")
    for n in range(0,len(new),20):
        P.check_stop(); some=new[n:n+20]; ctx.setdefault("english",{}).update(planner.seen_in_english(some,list(names(ctx).values()))); save(ctx)
        if not any(english(ctx,x) for x in some): break  # no writer, or none that can do it
def names(ctx): return {c["id"]:c["name"] for c in ctx["cast"] if c["name"]}
def where(ctx, s):
    """Where everyone is: what the stage shows, or else the user's words. Never both, they could disagree."""
    return stage.words(*stage.setting(s,*frame_size(ctx)),names(ctx)) if stage.start(s) else "" if s["stage_end"] else s["blocking"].rstrip(" .,")
def describe(ctx, s, still=False, log=None, say=lambda text: text):
    """What is to be seen in the scene, with the looks of the cast. say: puts the user's words into those that are sent."""
    here=seen(ctx,s); here=here+[c for c in seen(ctx,s,end=True) if c not in here] if s["stage_end"] and not still else here
    visual=s["visual"].rstrip(" .,"); at=where(ctx,s); looks=[(c,c["look"].rstrip(" .")) for c in here if c["look"]]
    return ". ".join(x for x in [wording(s,"visual",visual,log,say(visual)),wording(s,"where",at,log,at if stage.start(s) else say(at))]+[wording(s,"look_"+c["id"],f"{c['name']}: {look}",log,f"{c['name']}: {say(look)}") for c,look in looks] if x)
def begins(s):
    """The first picture's shot and angle in words, as the camera's move needs them. A stage has its own camera."""
    return (SHOTS.get(s["shot"],""),ANGLES.get(s["angle"],"")) if stage.start(s) or s["stage_end"] else motion.begins(s["motion"],s["shot"],s["angle"])
def prompt(ctx, s, still=False, before=False, log=None):
    """The scene in words: for its picture (still), its video, or the part of its video before what happens in the end. log: gets its parts, in this order, see wording().
    A picture is drawn from English words, as far as there are any, see english(). shortcut: a video gets the user's own; put them into English too when that is measured to move better."""
    put=(lambda text: english(ctx,text) or text) if still else lambda text: text
    ends_=lambda: ". ".join(x for x in (wording(s,"moves",stage.moves(s,names(ctx)),log),wording(s,"ending",s["ending"].rstrip(" .,"),log)) if x); say=lambda part,text: wording(s,part,text,log); angle="" if stage.start(s)+s["stage_end"] and s["angle"] in stage.ROUND else s["angle"]
    shot="" if len(stage.start(s))>1 and s["shot"]=="over the shoulder" else s["shot"]  # its words would add one more person
    camera="" if still else say("camera",MOTION_EN[s["motion"]]); camera+="."*bool(camera and camera[-1] not in ".!?"); act="" if still else motion.action(s) and say("action",motion.action(s))
    if act and not quick(ctx,s): return motion.words(camera,act,"" if before else ends_())
    seen_as=begins(s) if still and not (stage.start(s) or s["stage_end"]) else (SHOTS.get(shot),ANGLES.get(angle))
    style=ctx["style"].rstrip(" .,"); whole=", ".join(x for x in [wording(s,"style",style,log,put(style)), say("shot",seen_as[0]), say("angle",seen_as[1]), describe(ctx,s,still or before,log,put), say("light",LIGHTS.get(s["light"])), say("lens",LENSES.get(s["lens"]))] if x); end="" if still or before else ends_()
    if end and not act: whole=", ".join(x for x in (whole,f"in the end: {end}") if x)
    return motion.words(camera,act,end,whole) if act else camera+" "*bool(camera)+whole
def people(ctx, s): return [c for c in members(ctx,s) if c["kind"]=="person"]
def glides(s):
    """Can the camera make this move while somebody speaks? One that begins closer would jump when the scene goes on from the last picture."""
    return s["motion"] in TALK_MOVES and not (s["continues"] and TALK_MOVES[s["motion"]][0][0]>1)
def tail(ctx, s): return "" if motion.action(s) and wording(s,"action",motion.action(s)) and not quick(ctx,s) else motion.TAIL
def spoken(ctx, s, log=None):
    """The words for a clip in which somebody speaks: only the people. Somebody alone goes without a name: a "Lighthouse Keeper" made the camera look for a lighthouse."""
    who=dressed(s,speaker(ctx,s)); how=acted(ctx,s); all_=people(ctx,s); look=who["look"].rstrip(" ."); names=[c["name"]+(f": {c['look'].rstrip(' .')}" if c["look"] else "") for c in all_]
    return wording(s,"spoken",(f"{len(all_)} people stay together in the picture. {'. '.join(names)}. {who['name']} speaks" if len(all_)>1 else f"{look}. This person speaks" if look else "The person speaks")+(f" ({how})" if how else "")+(
        ", the lips clearly forming "+("the words: "+json.dumps(s["narration"],ensure_ascii=False) if s["narration"] else "every word"))+(f". In the end: {s['ending'].rstrip(' .,')}" if s["ending"].strip(" .,") else ""),log)
def music_prompt(ctx):
    return ctx["settings"]["musicstyle"] or ", ".join(dict.fromkeys(s["music_mood"] for s in ctx["scenes"] if s["music_mood"])) or ctx["synopsis"] or "cinematic"
def music_key(ctx):
    """What the film's music is made from."""
    song=ctx.get("song"); change=ctx["settings"].get("remix",0)
    more={} if song and not change else music_options(ctx)
    return (f"{song['wav']}|{change}|{music_prompt(ctx) if change else ''}" if song else music_prompt(ctx))+(json.dumps(more) if more else "")
def music_options(ctx):
    """What the user set about the music, as g_music takes it."""
    st=ctx["settings"]; more={k:st[k] for k in ("tempo","key","beat","lyrics") if st[k]!=DEFAULTS[k]}
    return {**more,"language":st["lyrics_lang"]} if st["lyrics"].strip() else more
def mixes(ctx):
    """How each scene begins: (transition, its seconds), or ("",0) for a cut and for a scene that goes on with the shot before."""
    return [(s["enter"],s["enter_sec"]) if i and s["enter"] and not s["continues"] else ("",0) for i,s in enumerate(ctx["scenes"])]
def signature(ctx):
    """Everything the finished file depends on; differs from ctx['built'] -> the file is out of date."""
    st=ctx["settings"]; nar=st["narrate"]
    def said(s): n=recording(s); k=narr_key(ctx,s); x=turns(s); return n["wav"] if n else k if x and (x[0]["speaker"] or len(k)>3) else x[0]["narration"] if x else ""
    def scene(s): t=take(ctx,s) or {}; return [t.get("clip"), said(s) if nar else ""]+(["mute"] if t.get("sound") and s.get("mute") else ["speech"] if speech(t,s) else [])+([t["trim"]] if t.get("trim") else [])+(["better",t.get("sound")] if t.get("better") else [])
    # only what differs from how films used to be, so that an older film is still up to date
    more={k:st[k] for k,old in (("fps",32),("fade",False),("vol_voice",100),("vol_music",100),("vol_sfx",100)) if st[k]!=old}
    if any(come:=["" if s["continues"] else s["enter"] for s in ctx["scenes"]]): more["enter"]=come
    if any(near:=[s.get("closer",0) for s in ctx["scenes"]]): more["closer"]=near
    if any(sec not in (0,P.BLEND) for _,sec in mixes(ctx)): more["enter_sec"]=[sec for _,sec in mixes(ctx)]
    if st["music"] and len(ctx.get("tunes",[]))>1: more["tune"]=ctx["score"]["wav"]
    if text:=titles.key(st,logo(ctx),written(ctx)): more["text"]=text
    if nar and any(again:=[(n:=s.get("narr") or {}).get("again") and ([p["wav"] for p in n.get("parts",[]) if p.get("again")] or n["wav"]) for s in ctx["scenes"]]): more["again"]=again  # the same words, another recording
    if any(s["vol"]!=100 for s in ctx["scenes"]): more["vol"]=[s["vol"] for s in ctx["scenes"]]
    if ctx.get("sounds"): more["sounds"]=[[x[k] for k in ("wav","at","from","len","vol","talk","fade")]+([list(ramps(x))] if ramps(x)!=ramps({**x,"fade_in":None,"fade_out":None}) else []) for x in ctx["sounds"]]
    if finer(ctx): more["detail"]=True
    if st["match"] and len(ctx["scenes"])>1: more["match"]=[st["match_by"],*alike(ctx)]+["tone"]*st["match_tone"]
    if st["finish"]!="none": more["finish"]=st["finish"]
    if st["sfx"] and any(s["sound"] or (s.get("sfx") or {}).get("of") for s in ctx["scenes"]): more["heard"]=[[heard(s),(s.get("sfx") or {}).get("wav")] if sounds(ctx,s) else None for s in ctx["scenes"]]
    if any(around:=[(air(ctx,s) or {}).get("wav") for s in ctx["scenes"]]): more["air"]=around
    # the only thing here that asks for a new mix of an older film: the sound of its scenes that go on was cut off
    if any(on:=[bool(i and s["continues"] and goes_on(ctx,i) and (st["sfx"] or clip_sound(take(ctx,ctx["scenes"][i-1]),ctx["scenes"][i-1]))) for i,s in enumerate(ctx["scenes"])]): more["goes_on"]=on
    return [[scene(s) for s in ctx["scenes"]],
            [st["lang"],voice_key(ctx)] if nar else None, music_key(ctx) if st["music"] else None, st["sfx"], st["upscale"]]+([more] if more else [])
def alike(ctx):
    """What matching the colours goes by besides the pictures: the light each scene names, and the scenes that go on from the one before."""
    def goes_on(i, s):
        t=take(ctx,s); p=take(ctx,ctx["scenes"][i-1]) if i else None; film=lambda x: x.get("source") or x["clip"]
        return bool(i and t and (s["continues"] and not t.get("source") and not jumps(ctx,i) or p and film(p)==film(t)))  # or two parts of one clip that was split
    return [s["light"] for s in ctx["scenes"]], [goes_on(i,s) for i,s in enumerate(ctx["scenes"])]
def finer(ctx):
    """Whether the clips are drawn again, larger. One that is large already is only scaled."""
    st=ctx["settings"]; return st["detail"] and st["upscale"] in LARGE and min(frame_size(ctx))<P.LARGE
def original(t):
    """The user's file or the picture that a take was made from; a take that was changed has none."""
    f=t.get("photo") or t.get("source"); return f if f!=t["clip"] else None
def lines(ctx):
    """How many lines the clips are made with for the finished film; 0: they are joined as they are, and the film is enlarged as a whole."""
    n=LARGE.get(ctx["settings"]["upscale"],0)
    return 0 if n<=min(frame_size(ctx)) else P.LARGE if finer(ctx) else n if any((t:=take(ctx,s)) and original(t) for s in ctx["scenes"]) else 0
def redraws(ctx, t): return finer(ctx) and not (original(t) and t.get("lines",0)>=.9*P.LARGE)  # an original that is large enough has the real detail
def large(ctx, t): return OUTDIR/f'{Path(t["clip"]).stem}_{"large" if redraws(ctx,t) else lines(ctx)}.mp4'  # made once, so a changed film draws only what is new
def films(ctx, s): return P.animate.films(mover(ctx,s),s["motion"],s["shot"] in WIDE or not s["shot"] and not s["own"] and not s["continues"])
def quick(ctx, s):
    """Is it LTX-2 that animates this scene? Also when nobody chose and it is the only one, see animate.pick."""
    m=films(ctx,s); return m==P.animate.QUICK or m in ("","auto") and not models.has("video") and P.animate.usable()[:1]==[P.animate.QUICK]
def filmed(ctx, s):
    """[the model that animates the scene, why], in words for the page, or None when nothing does."""
    m=mover(ctx,s)
    if s["photo"] or own_take(s): return None
    if led(s): return ["SCAIL-2","it follows your video"]
    if mouth(ctx,s): return ["LTX-2","it moves the lips with the voice"]
    sinks=". The camera hardly goes down with the models here"*(s["motion"]=="crane down")  # tried on a card, see docs/needs-analysis.md
    if m==P.animate.QUICK: return ["LTX-2","you chose it"+sinks]
    if m.startswith(rig.MARK): return [rig.title(m),"you chose this workflow"+(""if rig.arrives(m) or not (s["ending"] or s["end_own"] or s["stage_end"]) else ". It cannot be told the last picture, so only words say how the scene ends")]
    if m not in ("","auto"): return [P.animate.titles().get(m,m),"you chose it"]
    if not (models.has("video") or P.animate.usable()): return None
    if films(ctx,s)==P.animate.QUICK and (models.has("video") or len(P.animate.usable())>1): return ["LTX-2","it can take the camera up into the air, which Wan hardly does"]
    climbs=s["motion"] in P.animate.RISES and models.has("quick")
    return [P.animate.auto(),"it keeps people and places steady"+". The camera can climb from a wide shot"*climbs+sinks if not quick(ctx,s) else "it is the only video model here"+sinks]
def cost(ctx, s): w,h=frame_size(ctx); return 2 if s["photo"] else 25+s["seconds"]*FOLLOWED if led(s) else 15+s["seconds"]*12 if mouth(ctx,s) else s["seconds"]*rig.pace(mover(ctx,s)) if rig.tried(mover(ctx,s)) else s["seconds"]*QUICK if quick(ctx,s) else s["seconds"]*base_rate(ctx["settings"]["fps"])*w*h/1e6*RATE
def change_time(ctx): w,h=frame_size(ctx); return base_rate(ctx["settings"]["fps"])*min(w*h,P.CHANGE_AREA)/1e6*P.CHANGE_RATE  # seconds for one second of video
def to_render(ctx, s): return s["stale"] or not take(ctx,s) and not own_take(s) or outdated(ctx,s)
def voice_of(ctx, s):
    """Who says the scene's line: (sample to copy, what stands for this voice, engine options). "voice" of a film or a cast member
    is a voice of an engine from before: it has no sample, so it goes on like its first recording in the film."""
    st=ctx["settings"]; c=says(ctx,s); more={k:v for k,v in (("speed",round(st["speed"]*(c["speed"] if c else 1),2)),("effect_preset",st["voice_effect"]),("how",acted(ctx,s))) if v not in (1,"",None)}
    if not c: return None if st["voice"] else ctx.get("narrator") or teller(ctx), voice_key(ctx), more
    x=None if (c["sample"] or {}).get("air") else c["sample"]  # the sound of a place is no voice
    return None if c["voice"] else x, c["voice"] or (x or {}).get("wav") or ":".join(["cast",c["id"],*filter(None,[c.get("manner")])]), more  # a voice described in other words is another voice
def narr_key(ctx, s):
    said=turns(s); lang=ctx["settings"]["lang"]
    if len(said)>1: return ["",lang,"",{"turns":[narr_key(ctx,x) for x in said]}]
    s=said[0] if said else s; _,voice,more=voice_of(ctx,s); aloud=P.as_said(s["narration"],lang)
    if aloud!=s["narration"]: more={**more,"said":aloud}  # a line is spoken again when a name in it sounds different now
    if ctx["settings"]["reader"] and not says(ctx,s): more={**more,"reader":ctx["settings"]["reader"]}
    return [s["narration"],lang,voice]+([more] if more else [])
def first_voice(look):
    """A fitting voice for a character nobody chose one for."""
    has=lambda words: re.search(rf"\b({words})\b",look,re.I)
    sex="female" if has(r"\w*woman|girl|lady|female|mother|grandmother|queen|princess|actress|she|her") else "male" if has(r"(?!human|german|roman|norman|ottoman|talisman)\w*man|boy|gentleman|male|father|grandfather|king|prince|actor|he|his|beard|bearded|moustache|mustache") else ""
    years=has(r"(\d{1,3})[ -]years?[ -]old"); n=int(years[2]) if years else 40
    age="child" if n<13 or has("child|boy|girl|kid|toddler") else "teenager" if n<20 or has("teenager|teenage|teen") else "elderly" if n>=60 or has(r"old (?:\w*man|\w*woman|lady|gentleman)|elderly|grandmother|grandfather|wrinkled|(?:his|her|their)(?: early| mid| late)?[ -][6-9]0s|(?<!the )[6-9]0s(?=[,.;)]|$)") else ""
    robot=has("robot|android|machine"); beast=robot or has("animal|creature|monster|dragon|bear|wolf|lion|horse|dog|cat|fox|rabbit|mouse|bird|owl")
    if beast and not sex and not age: return ", ".join(filter(None,("a robot, clear and even" if robot else "","small and bright" if has("small|little|tiny") else "large and deep" if has("big|large|huge|giant") else "")))
    return ", ".join(x for x in (sex,age) if x)
def estimate(ctx):
    """Seconds until the film is finished. Animating is calculated; the short steps are typical times on an RTX 5070 Ti.
    shortcut: a weak scene that has to be redone comes on top, because nobody knows that before."""
    st=ctx["settings"]; sec=0; have=recordings(ctx); mute=[i for i,s in enumerate(ctx["scenes"]) if sounds(ctx,s) and not have[i] and not (i and not have[i-1] and shares_sound(ctx,i))]; still=sizes.seconds(8 if with_klein(ctx) else 13)
    if with_klein(ctx): sec+=still*len({c["id"] for s in ctx["scenes"] if to_render(ctx,s) and not s["image"] for c in members(ctx,s) if not c["image"]})
    for i,s in enumerate(ctx["scenes"]):
        t=take(ctx,s); new=to_render(ctx,s)
        if new: sec+=cost(ctx,s)
        if finer(ctx) and (new or not t or redraws(ctx,t) and not large(ctx,t).is_file()): w,h=P.larger(*frame_size(ctx)); sec+=(t["sec"] if t and not new else s["seconds"])*st["fps"]*w*h/1e6*P.DETAIL_RATE
        if new and not s["image"] and not (i and s["continues"]): sec+=still+6*(st["qc_check"] and st["autofix"])
        if st["narrate"] and not recording(s): had=[n["key"] for n in recorded(s)]; sec+=11*sum(narr_key(ctx,x) not in had for x in turns(s))
        if st["qc_check"] and (new and s["visual"] and not s["photo"] or unchecked(ctx,s)): sec+=7+6*bool(handled(ctx,s))
        if st["sfx"] and i in mute: sec+=2+8*(i==mute[0])  # the first one loads the model
    if (n:=sum(to_render(ctx,s) for s in ctx["scenes"])) and st["qc_check"] and ctx["mode"]!="edit" and len(ctx["scenes"])>1: sec+=10+2*n
    if st["music"] and (ctx.get("score") or {}).get("tags")!=music_key(ctx): sec+=15
    return sec

def strangers(ctx, s):
    """Who in the scene's picture does not look like their own picture. Known only of pictures drawn from the cast."""
    l=s.get("likeness") or {}; return [c["name"] for c in ctx["cast"] if s["image"] and l.get("image")==s["image"] and l["who"].get(c["id"],1)<faces.STRANGER]
# ---------------- do people, things and places look the same in every scene? ----------------
def same_key(ctx): return [[t["clip"],describe(ctx,s)] for s in ctx["scenes"] if (t:=take(ctx,s))]+[[c["name"],c["kind"],c["look"]] for c in ctx["cast"]]
def compares(ctx):
    """Is there something new to compare after a render?"""
    return ctx["settings"]["qc_check"] and ctx["mode"]!="edit" and sum(bool(take(ctx,s)) for s in ctx["scenes"])>1 and (ctx.get("same") or {}).get("key")!=same_key(ctx)
def same(j, ctx, asked=False):
    """Compare who and what is seen in several scenes; view() shows the answer, and nothing is redone by itself. asked: by the user, who hears it when nobody answers; after a render the old answer simply stays."""
    if not (asked or compares(ctx)): return
    P.check_stop(); j["scene"]=None; j["step"]="Checking who and what looks the same"; P.release("comfy")
    here=[(s,t) for s in ctx["scenes"] if (t:=take(ctx,s))]; every={t["thumb"] for s in ctx["scenes"]+ctx.get("removed",[]) for t in s["takes"]}
    seen={n["of"]:n["things"] for n in ctx.get("notes",[]) if n["of"] in every}; got=None
    try:
        for s,t in here:
            if t["thumb"] in seen: continue
            P.check_stop(); things=reviewer.notes(str(OUTDIR/t["thumb"]),more=True)
            if things is None: break
            seen[t["thumb"]]=things; ctx["notes"]=[{"of":k,"things":v} for k,v in seen.items()]; save(ctx)
        else:
            P.check_stop(); got=reviewer.compare([(describe(ctx,s),seen[t["thumb"]],str(OUTDIR/t["thumb"])) for s,t in here],[(c["name"],c["kind"],c["look"]) for c in ctx["cast"] if c["name"] and c["look"]],more=True)
    finally: reviewer.unload()
    if got is None:
        if asked: raise RuntimeError("The scene checker (Ollama) did not answer. Check that it is running.")
        return
    ids={(c["name"],c["kind"]):c["id"] for c in reversed(ctx["cast"])}
    ctx["same"]={"key":same_key(ctx),"things":[{**x,"id":ids.get((x["name"],x["kind"]),""),"scenes":[{**{k:q[k] for k in ("state","noted","clash")},"id":here[q["scene"]][0]["id"],"clip":here[q["scene"]][1]["clip"]} for q in x["scenes"]]} for x in got]}; save(ctx)
def compared(ctx):
    """The answer of same(), as far as it is still about the takes in the film, or None. fresh: nothing has changed since."""
    if not (got:=ctx.get("same")): return None
    now={s["id"]:t for s in ctx["scenes"] if (t:=take(ctx,s))}; things=[]
    other={c["id"]:{s["id"] for s in ctx["scenes"] if worn(s,c)} for c in ctx["cast"]}  # there they are meant to look different
    for x in got["things"]:
        there=[{**{k:q[k] for k in ("id","noted","clash")},"state":"fine" if q["state"]=="other" and now[q["id"]].get("fine") else q["state"]} for q in x["scenes"] if (now.get(q["id"]) or {}).get("clip")==q["clip"] and q["id"] not in other.get(x["id"],())]
        if len(there)>1: things.append({**{k:x[k] for k in ("name","kind","look")},"id":x["id"] if any(c["id"]==x["id"] for c in ctx["cast"]) else "","scenes":there})
    return {"fresh":got["key"]==same_key(ctx),"things":things}
def one_look(j, ctx, name, sid):
    """Give what looks different in some scenes one look, that of the scene sid: it joins the cast with a picture made from that scene, and the scenes where it differs are drawn again from it. A member of the cast keeps its look."""
    x=next(x for x in compared(ctx)["things"] if x["name"]==name); c=next((c for c in ctx["cast"] if c["id"]==x["id"]),None)
    if not c:
        if len(ctx["cast"])>=CAST_MAX: raise RuntimeError(f"A film can have a cast of {CAST_MAX}.")
        P.check_stop(); j["step"]=f"Drawing {name}"; right=next(q for q in x["scenes"] if q["id"]==sid); s=next(s for s in ctx["scenes"] if s["id"]==sid)
        c=new_member(kind=x["kind"],name=name,look=right["noted"].split(": ",1)[-1]); pose,w,h=POSES[c["kind"]]
        c["image"]=keep_picture(ctx,c["id"],drawn(lambda w,h: P.klein(f"{name} from image 1, exactly as in image 1: the same "+("face, hair and clothes" if c["kind"]=="person" else "colours, shape and material")+". "+pose.format(c["look"].rstrip(" .")),[OUTDIR/take(ctx,s)["thumb"]],w,h),w,h)); ctx["cast"].append(c)
        for y in ctx["same"]["things"]:
            if y["name"]==name: y["id"]=c["id"]
    ctx["settings"]["consistent"]=True; there={q["id"]:q["state"] for q in x["scenes"]}
    for s in ctx["scenes"]:
        if s["id"] in there and c["id"] not in s["cast"]: s["cast"].append(c["id"])
        if there.get(s["id"])=="other": outdate(s)

def view(ctx, job=None, brief=False):
    """What the UI shows. The status is derived, never stored, so it cannot be wrong after a crash. brief: without the times, which take longest to find out."""
    scenes=[]; have=recordings(ctx); kept_=long_enough(ctx,have) if not brief else {}
    for i,s in enumerate(ctx["scenes"]):
        t=take(ctx,s); n=s.get("narr"); x=have[i]
        scenes.append({**{k:v for k,v in s.items() if k not in ("narr","sfx","noises","voices","endkey","likeness","before")}, "recording":(recording(s) or {}).get("own"),
            "line":n and {"wav":n["wav"],"sec":n["sec"],"fresh":bool(recording(s)) or n["key"]==narr_key(ctx,s),"parts":[{"at":p["at"],"sec":p["sec"],"wav":p["wav"]} for p in n.get("parts",[])],"versions":[] if brief else line_versions(ctx,s)}, "on":goes_on(ctx,i), "effect":{"wav":x[0]["wav"],"at":x[1],"sec":x[0]["sec"],"fresh":True,"from":ctx["scenes"][x[2]]["id"],"versions":kept_.get(x[2],[])} if x else {"wav":s["sfx"]["wav"],"fresh":False} if (s.get("sfx") or {}).get("of") else None, "air":(x:=air(ctx,s)) and {k:x[k] for k in ("wav","sec","name")}, "talks":bool(mouth(ctx,s)) and not own_take(s), "still":not glides(s) and s["motion"] not in ("static","handheld"), "strangers":strangers(ctx,s),
            "state":"new" if not t else "stale" if s["stale"] or outdated(ctx,s) else "ok",
            "broken":jumps(ctx,i), "meets":meets(ctx,i), "lost":lost(ctx,i), "whole":whole(ctx,s), "films":None if brief else filmed(ctx,s)})
    states=[s["state"] for s in scenes]; f=ctx.get("file"); f=f if f and (OUTDIR/f).is_file() else None
    kept=beside(ctx["fid"])
    built=bool(f and set(states)<={"ok"} and ctx.get("built")==signature(ctx))  # the file has every change in it, also while a job makes something from it
    status=("running" if job else "done" if built else "changed" if f else "partial" if set(states)-{"new"} else "draft")
    return {**{k:ctx.get(k) for k in ("fid","title","synopsis","mode","cta","style","settings","error","failed","brand")},"sounds":ctx.get("sounds",[]),**{k:(ctx.get(k) or {}).get("name") for k in ("song","narrator")},"narrator_file":(ctx.get("narrator") or {}).get("wav"),"teller":None if ctx["settings"]["voice"] or ctx.get("narrator") else (teller(ctx) or {}).get("wav"),"logo":ctx.get("logo"),"music":(m if (m:=ctx.get("score")) and m["tags"]==music_key(ctx) else None) or ctx.get("song"),"subtitles":list(subtitles(ctx)) if f else [],**{k:kept.get(k) for k in ("post","cover","review")},"file":f,"built":built,"exports":[x for x in ctx.get("exports",[]) if x["film"]==f],"status":status,"interrupted":None if job else interrupted(ctx,status,states),
            "cast":[{**c,"fits":first_voice(c["look"])} for c in ctx["cast"]],"tunes":[{"wav":t["wav"],"sec":t["sec"],"used":t["wav"]==(ctx.get("score") or {}).get("wav")} for t in ctx["tunes"]],"references":with_klein(ctx),"same":compared(ctx),
            "size":frame_size(ctx),**({} if brief else {"change_time":round(change_time(ctx)),"estimate":round(estimate(ctx)),"rev":mark(ctx)}),"scenes":scenes,
            "job":job and {"what":job.get("what"),"part":job.get("part"),"step":job["step"],"scene":job.get("scene"),"eta":left(ctx,job)}}
def interrupted(ctx, status, states):
    """What a crash or a power cut broke off, see begin(): {what, scene: where it goes on, again}, or None when nothing of it is missing. Nothing goes on by itself."""
    if not (b:=ctx.get("began")): return None
    what,sid,again=b["what"],b["scene"],b["again"]; ids=[s["id"] for s in ctx["scenes"]]
    if sid and sid not in ids+[c["id"] for c in ctx["cast"]]: return None  # deleted since then
    if what in ("take","animate","rest","change"):  # each of its scenes gets one take; those that have it are not made again
        i=ids.index(sid); end=i+1
        while what=="rest" and end<len(ids) and ctx["scenes"][end]["continues"]: end+=1
        i+=max(0,sum(len(s["takes"]) for s in ctx["scenes"])-b["takes"])
        if i<end: sid=ids[i]; again=[again[0],{**again[1],"scene":sid}]
        elif not ctx.get("file"): return None
        else: what,sid,again="film",None,["render",{"what":"film","scene":"","text":"","who":[]}]  # only the film is still to be put together
    if what=="export": return {"what":what,"scene":None,"again":again} if status=="done" else None  # changed since then: it has to be updated first
    if what=="film":
        if status=="done": return None
        sid=next((s["id"] for s,state in zip(ctx["scenes"],states) if state!="ok"),None)
    return {"what":what,"scene":sid,"again":again}
def left(ctx, job):
    """Seconds until the job is done. A film is saved after every step, so what is missing and the time of the last save tell it."""
    if job.get("what")!="film": return max(0,round(job.get("eta",0)-time.time()))
    return max(0,round(estimate(ctx)-(time.time()-manifest(ctx["fid"]).stat().st_mtime)))

def card(ctx, job=None):
    v=view(ctx,job,brief=True); pics=[(s["takes"][s["take"]]["thumb"] if s["take"] is not None else s["image"]) for s in v["scenes"]]
    return {"fid":v["fid"],"title":v["title"],"status":v["status"],"mode":v["mode"],"file":v["file"],"size":v["size"],"brand":(v["brand"] or {}).get("id",""),"about":(v["synopsis"] or "")[:300],
            "thumb":next(filter(None,pics),None),"scenes":len(pics),"done":sum(s["state"]=="ok" for s in v["scenes"]),
            "seconds":round(sum(length(s["takes"][s["take"]]) if s["take"] is not None else s["seconds"] for s in v["scenes"])),
            "mtime":mtime(manifest(v["fid"]))}

# ---------------- the user's own pictures, videos, music and voice ----------------
def prepare(ctx, use, raw, name):
    """Turn an uploaded file into what the film needs; slow, so it runs before attach() and without the lock.
    use: picture (or video; for a scene), end (picture a scene arrives at), cast (picture of a cast member), recording (a scene's
    narration), follow (a video that shows a scene's people how to move), music, logo, voice (a sample of the narrator, or of a cast member), sound (a piece anywhere under the film)."""
    fid=ctx["fid"]; tag=f"{fid}_{uuid.uuid4().hex[:6]}"; name=(name or "your file")[:120]; kind,sound=P.probe(raw)
    if use=="follow":
        if kind!="video": raise ValueError("There is no video in this file.")
        clip=OUTDIR/f"{tag}_follow.mp4"; P.ff("-i",raw,"-t","30","-an","-vf",P.even(raw)+"scale='trunc(min(1280,iw)/2)*2':-2,setsar=1,"+(P.sdr(raw) or "null"),"-c:v","libx264","-pix_fmt","yuv420p","-preset","fast","-crf","18",clip)  # no scene is longer
        sec=P.ff_dur(clip); return {"clip":clip.name,"name":name,"sec":sec,"thumb":P.frame_at(clip,sec/2,OUTDIR/f"{tag}_follow.jpg").name}
    if use not in ("picture","end","cast","logo"):
        if not sound: raise ValueError("There is no sound in this file.")
        wav=(P.own_voice if use=="voice" else P.own_sound)(raw, OUTDIR/f"{tag}_{use}.wav")
        return {"wav":wav.name,"name":name,"sec":P.ff_dur(wav)}
    size=P.ff_size(raw) if kind in ("image","video") else (1,1)
    if kind=="image": return {"image":P.own_photo(raw, OUTDIR/f"{tag}.png",clear=use=="logo").name,"shape":size[0]/size[1],**({"name":name} if use=="logo" else {})}
    if kind!="video" or use!="picture": raise ValueError("There is no picture in this file." if kind!="video" else "Choose a picture here, not a video.")
    snd=P.own_sound(raw, OUTDIR/f"{tag}_sound.wav") if sound else None
    t={"source":f"{tag}_source","sound":snd and snd.name,"follows":None,"qc":None,"lines":min(size),"shape":size[0]/size[1]}
    fit(ctx,t,raw); t["length"]=t["sec"]; first=P.frame_at(OUTDIR/t["clip"], 0, OUTDIR/f"{tag}.png"); t["image"]=first.name
    os.replace(raw, OUTDIR/t["source"])  # kept: another film format is cut from the original again
    return {"image":first.name,"take":t}

def still(ctx, sid, at, out):
    """The picture that a scene's take shows at this second, as the file out. Returns what the photo of it takes over from the scene; attach() sets it. A video of the user's own gives it at its own size."""
    s=next((s for s in ctx["scenes"] if s["id"]==sid),None)
    if not s: raise KeyError(sid)
    if not (t:=take(ctx,s)): raise ValueError("Render this scene first.")
    fps=t.get("fps",32); at=(int(max(0,min(at,t["sec"]-1/fps))*fps+.01)-.5)/fps  # ffmpeg takes the first picture after it
    for src,sec in ([(t["source"],at*t.get("speed",1))] if t.get("source") else [])+[(t["clip"],at)]:
        P.ff("-ss",f"{max(0,sec):.5f}","-i",OUTDIR/src,"-map","0:v:0","-vf",P.even(OUTDIR/src)+(P.sdr(OUTDIR/src) or "null"),"-frames:v","1",out)
        if out.is_file(): break  # the user's video can be shorter than its clip, which holds the last picture
    return {"of":sid,"fit":t.get("fit","")}

def fit(ctx, t, src, sec=0):
    """(Re)make the clip of an uploaded video in the film's format, at its speed, at least sec long."""
    w,h=frame_size(ctx); t["blur"]=shown_whole(ctx,t.get("fit"),t.get("shape")); name=f"{ctx['fid']}_{uuid.uuid4().hex[:6]}_own"
    fps=ctx["settings"]["fps"]; clip=P.own_clip(src, w, h, OUTDIR/f"{name}.mp4", sec, fps, t.get("speed",1), t["blur"], t.get("aim",(.5,.5))); d=P.ff_dur(clip)
    old=t.get("clip"); t.update(clip=clip.name, thumb=P.frame_at(clip, d/2, OUTDIR/f"{name}.jpg").name, size=[w,h], sec=d, fps=fps); trim(t,t.get("trim"))
    if old: renamed(ctx,old,clip.name)
def renamed(ctx, old, new):
    """The same picture under a new name: what continues it still does."""
    for s in ctx["scenes"]:
        for x in s["takes"]:
            if x["follows"]==old: x["follows"]=new
            if x.get("leads",[0])[0]==old: x["leads"][0]=new

def recut(j, ctx, s, what, value):
    """Another take of the user's video: faster or slower (speed), or seen whole or filling the frame (fit). One that was made before is used again. What is trimmed off stays off."""
    t=s["takes"][s["take"]]; new={**t,what:value}; made=lambda x: [x.get("source"),x.get("better"),x.get("speed",1),x.get("fit",""),x["size"],x.get("fps",32)]; k=t.get("speed",1)/new.get("speed",1)
    n=next((n for n,x in enumerate(s["takes"]) if made(x)==made(new) and x["size"]==frame_size(ctx) and (OUTDIR/x["clip"]).is_file()),None)
    if n is None:
        P.check_stop(); j["step"]="Fitting your video"
        if what=="speed":
            for x in ("lead","said","small"): new.pop(x,None)
            if t.get("sound"): new["sound0"]=t.get("sound0") or t["sound"]; new["sound"]=new["sound0"] if value==1 else P.paced(OUTDIR/new["sound0"],value,OUTDIR/f"{ctx['fid']}_{uuid.uuid4().hex[:6]}_sound.wav").name
        new.pop("trim",None); fit(ctx,new,OUTDIR/new["source"]); new["length"]=new["sec"]; n=len(s["takes"]); s["takes"].append(new)
    trim(s["takes"][n],[x*k for x in ends(t)]); s["take"]=n; s["stale"]=False

def attach(ctx, use, sid, new, at=-1):
    """Put a prepared upload in the film. A picture or video without a scene goes to the first empty scene, or a new one; with at: to a new one at this place."""
    if use=="music": ctx["song"]=new; ctx["settings"]["music"]=True; return
    if use=="sound":
        if len(ctx.setdefault("sounds",[]))>=SOUNDS_MAX: raise ValueError(f"A film can have {SOUNDS_MAX} sounds of your own.")
        ctx["sounds"].append({"id":uuid.uuid4().hex[:6],**new,"at":round(max(0,min(36000,at)),3),"from":0,"len":new["sec"],"vol":100,"talk":False,"fade":False}); return
    if use=="voice" and not sid: narrate(ctx,new); ctx["settings"]["voice"]=""; return
    if use=="logo":
        ctx["logo"]=new
        if not ctx["settings"]["card"]: ctx["settings"]["logo_at"]=ctx["settings"]["logo_at"] or "top right"  # it should be seen somewhere
        return
    if use in ("voice","cast"):
        c=member(ctx,sid)
        if use=="voice": c.update(sample=new,voice="")
        else: c.update(image=new["image"],own=True); redrawn(ctx,c)
        return
    empty=[s for s in ctx["scenes"] if not (s["visual"] or s["image"] or s["takes"])]; at=int(at) if 0<=at<len(ctx["scenes"]) else len(ctx["scenes"])
    s=next((s for s in ctx["scenes"] if s["id"]==sid),None) if sid else empty[0] if empty and "still" not in new and (at==len(ctx["scenes"]) or len(ctx["scenes"])==1) else None
    if not s:
        if sid or use!="picture": raise KeyError(sid)
        s=new_scene(); ctx["scenes"].insert(at,s)
    if use=="recording": s["narr"]={"own":new["name"],"key":None,"wav":new["wav"],"sec":new["sec"]}; ctx["settings"]["narrate"]=True; return
    if use=="follow": s.update(follow=new,photo=False,seconds=max(2,min(30,round(new["sec"])))); outdate(s,picture=False); return
    if use=="end": s.update(end=new["image"],end_own=True); outdate(s,picture=False); return
    s["image"]=new["image"]; s["own"]=True; image_changed(s)
    if "shape" in new: s["shape"]={new["image"]:new["shape"]}
    if not sid and "take" not in new: s["photo"]=ctx["mode"]=="edit"
    if x:=new.get("still"):
        s.update(photo=True,seconds=2,fit=x["fit"])
        for y in ctx["scenes"][at+1:at+2]:  # it goes on from the still picture now
            y["continues"]=False
            if y["id"]==x["of"]: s["enter"],s["enter_sec"],y["enter"]=y["enter"],y["enter_sec"],""
    if "take" in new: s["takes"].append(new["take"]); s["take"]=len(s["takes"])-1; s["stale"]=False

# ---------------- the disk ----------------
DENSE = {"take":.04,"large":.05,"step":.2,"film":.05}  # bytes for a pixel of a frame, measured with x264 on a generated film: a take, one made larger, the joined film on its way (nearly without loss, with film grain), the finished film
def need(ctx, again=()):
    """About how many bytes a render writes, all that is there at the same time. again: ids of scenes that are made once more although they fit."""
    st=ctx["settings"]; w,h=frame_size(ctx); W,H=P.larger(w,h,n) if (n:=lines(ctx)) else (w,h); short=LARGE.get(st["upscale"],0); area=max(w*h,short*short*max(w,h)/min(w,h)); size=long=0
    twice=2 if st["qc_check"] and st["autofix"] else 1  # a weak scene is made again
    for s in ctx["scenes"]:
        t=take(ctx,s); new=to_render(ctx,s) or s["id"] in again; sec=s["seconds"] if new or not t else t["sec"]; long+=sec
        if new and not own_take(s): size+=sec*w*h*DENSE["take"]*twice
        if n and (new or not t or not large(ctx,t).is_file()): size+=sec*W*H*DENSE["large"]
    long+=titles.card_sec(st); size+=long*(2*W*H*DENSE["step"]+area*DENSE["film"])
    return round(size*st["fps"]+long*1e6)  # and a megabyte of sound for each second

ONLY_NAMED = ("follows","leads","built","notes","same","before")  # here a file is only named, to compare it: it need not be there
def shows(x):
    """The names of all files that something in the manifest needs."""
    if isinstance(x,str): return {x}
    return set().union(*(shows(y) for y in ([v for k,v in x.items() if k not in ONLY_NAMED] if isinstance(x,dict) else x))) if isinstance(x,(dict,list)) else set()
def unused(ctx):
    """(the film without the takes that it does not show, the files that only those needed, how many takes that are). With them go removed scenes, which only undo knows, and larger versions of clips that the film as it is set now is not made from."""
    kept=copy.deepcopy(ctx); gone=kept.pop("removed",[]); lost=sum(len(s["takes"]) for s in gone)
    for s in kept["scenes"]:
        s["numbered"]=number(s); s.pop("before",None); n=s["take"]; drop=[t for i,t in enumerate(s["takes"]) if i!=n]; gone=gone+drop; lost+=len(drop)
        if n is not None: s.update(takes=[s["takes"][n]],take=0)
        else: s["takes"]=[]
    stay=shows(kept)|shows(beside(ctx["fid"])); made={large(kept,t).name for s in kept["scenes"] if lines(kept) and (t:=take(kept,s))}
    every={c for c in shows(gone)|stay if c.endswith(".mp4")}; big={f"{c[:-4]}_{size}.mp4" for c in every for size in ("large",*LARGE.values())}
    return kept,[f for n in sorted((shows(gone)|big)-stay-made) if re.fullmatch(rf"{ctx['fid']}_[\w.-]+",n) and (f:=OUTDIR/n).is_file()],lost
def clear_out(ctx):
    """Delete for good what unused() finds. Returns (the film, the bytes that are free now); a file that is open in another program stays."""
    kept,files,_=unused(ctx); save(kept); size=0  # first the film that does not name them any more
    for f in files:
        n=f.stat().st_size; rid(f); size+=n*(not f.exists())
    return kept,size

# ---------------- rendering (j = the job the UI follows: step, scene, eta) ----------------
def _retry(fn, n=2):
    for a in range(n):
        try: return fn()
        except Exception as e:
            if a==n-1 or isinstance(e,(P.Wandered,P.engines.Fell)): raise
            print("retrying after:", repr(e)[:300]); time.sleep(2)

def first_said(ctx, key, just=()):
    """The film's first recording in the voice and language of this narr_key, or None. A normal one if there is one: a copy of a whisper whispers. just: recordings that are not in the film yet."""
    said=[{**x,"wav":x.get("plain") or x["wav"]} for x in [n for s in ctx["scenes"] for n in recorded(s)]+list(just) if not (x.get("own") or x.get("parts")) and x["key"][1:3]==key[1:3]]
    return min((x for x in said if (OUTDIR/x["wav"]).is_file()),key=lambda x: "how" in (x["key"][3:] or [{}])[0],default=None)

def words_in(ctx, s, like):
    """What is said in the recording that this line's voice is copied from, for g_voice; nothing when nobody knows, or when the user chose ZONOS3-Mini for the narrator."""
    words=like and (like.get("said") or "how" not in (like.get("key",[])[3:] or [{}])[0] and like.get("key",[""])[0])
    return {"words":words} if words and (says(ctx,s) or not steady(ctx)) else {}
def voice_file(ctx, s): return OUTDIR/f"{ctx['fid']}_{s['id']}_{uuid.uuid4().hex[:6]}_voice.wav"
def lines_of(n):
    """A scene's recording as the recordings of its lines."""
    return [{k:v for k,v in p.items() if k!="at"} for p in n.get("parts") or [n]] if n and not n.get("own") else []
def voices(s):
    """Every version of every line in the scene, the oldest first; one of each is in the film (s["narr"])."""
    return s.get("voices") or lines_of(s.get("narr"))
def together(ctx, s, parts):
    """The recordings of a scene's lines as what is said in it: one after the other, in one file."""
    if len(parts)==1: return parts[0]
    at=0; laid=[]
    for p in parts: laid.append({**p,"at":round(at,3)}); at+=p["sec"]+ANSWER
    wav=voice_file(ctx,s); P.build_track([x for p in parts for x in ((OUTDIR/p["wav"],p["sec"]),(None,ANSWER))], at-ANSWER, wav)
    return {"key":narr_key(ctx,s),"wav":wav.name,"sec":P.ff_dur(wav),"parts":laid,**({"again":True} if any(p.get("again") for p in parts) else {})}
def room(ctx, s):
    """Seconds that may be said in the scene without another take."""
    t=take(ctx,s); return max(s["narr"]["sec"],t["sec"]-(t.get("lead") or 0)) if t else float("inf")
def line_versions(ctx, s):
    """The versions of each line that can go into the film as it is, in the order in which they are said."""
    if recording(s) or not current(ctx,s): return []
    now=lines_of(s["narr"]); free=room(ctx,s)-s["narr"]["sec"]
    return [[{"wav":x["wav"],"sec":x["sec"]} for x in voices(s) if x["key"]==n["key"] and x["sec"]<=n["sec"]+free+.01 and (OUTDIR/x["wav"]).is_file()] for n in now]
def choose_voice(ctx, s, wavs):
    """Other versions of the scene's lines go into the film, one name for each line. A name that is no version of its line changes nothing, nor do lines that are too long together."""
    can=line_versions(ctx,s); now=lines_of(s.get("narr"))
    if len(wavs)!=len(can) or wavs==[n["wav"] for n in now] or any(w not in [x["wav"] for x in c] for w,c in zip(wavs,can)): return
    parts=[next(x for x in voices(s) if x["wav"]==w) for w in wavs]
    if sum(p["sec"] for p in parts)+ANSWER*(len(parts)-1)<=room(ctx,s)+.05: put_voice(ctx,s,together(ctx,s,parts))
def still_there(ctx, s, now):
    """Whether undo can bring back what was said at s: its lines are still among the versions."""
    kept={x["wav"] for x in voices(now)}; parts=lines_of(s.get("narr"))
    if not parts or not all(p["wav"] in kept and (OUTDIR/p["wav"]).is_file() for p in parts): return False
    if not (OUTDIR/s["narr"]["wav"]).is_file(): s["narr"]={**together(ctx,s,parts),"key":s["narr"]["key"]}
    return True
def put_voice(ctx, s, n):
    """What is said in the scene has this recording now. The last versions of each line stay; the files of the others go."""
    had=voices(s); old=[] if (s.get("narr") or {}).get("own") else recorded(s); now=lines_of(n); every=had+[x for x in now if x["wav"] not in {o["wav"] for o in had}]
    keep={x["wav"] for x in now}|{x["wav"] for k in now for x in [x for x in every if x["key"]==k["key"]][-VERSIONS:]}
    s["narr"]=n; s["voices"]=[x for x in every if x["wav"] in keep]; save(ctx); files=lambda these: {o[k] for o in these for k in ("wav","plain") if o.get(k)}
    for f in files(old+had)-files(recorded(s)+s["voices"]): discard(f)
def current(ctx, s):
    n=s.get("narr"); return bool(n and n["key"]==narr_key(ctx,s) and (OUTDIR/n["wav"]).is_file())
def steady(ctx): return ctx["settings"]["reader"]=="steady"
def tell(j, ctx, s):
    """Make the voice of a narrator whom nobody chose, from a description of how this film is told. It says the first lines of the
    film, or a longer sentence where those are short: a voice copied from one word has no melody."""
    said=" ".join(x["narration"] for s in ctx["scenes"] for x in turns(s) if not x["speaker"]); words=said if len(said)<=240 else said[:240].rsplit(" ",1)[0]
    if len(words)<80: words=SAMPLE.get(ctx["settings"]["lang"],words)
    P.check_stop(); j["scene"]=s["id"]; j["step"]="Finding the narrator's voice"; wav=OUTDIR/f"{ctx['fid']}_{uuid.uuid4().hex[:6]}_teller.wav"
    os.replace(_retry(lambda: P.g_voice(words,instruct=tone(ctx)[0],steady=False,lang=ctx["settings"]["lang"])),wav)
    ctx.setdefault("tellers",[]).append({"wav":wav.name,"sec":P.ff_dur(wav),"made":tone(ctx),"said":words}); save(ctx)  # the earlier ones stay: undo asks for them
BREATH = 300  # letters that are spoken at once: with more the engine loses its way
def breaths(ctx, scenes):
    """The narrator's lines that are still to be said and can be said in one breath with those beside them: [(all of them, the ones to be said)]."""
    row=ctx["scenes"]; st=ctx["settings"]
    def plain(s): x=turns(s); return len(x)==1 and not x[0]["speaker"] and not x[0].get("how") and not recording(s)
    def fits(a, b): return sum(len(turns(s)[0]["narration"])+1 for s in row[a:b])<=BREATH
    new=[any(s is x for x in scenes) and plain(s) and not current(ctx,s) for s in row]; i=0
    if not st["narrate"] or st["voice_effect"]: return  # an effect fills the rests that the lines are cut at
    while i<len(row):
        j=i+1
        if new[i]:
            while j<len(row) and new[j] and fits(i,j+1): j+=1
            a=i-1 if i and plain(row[i-1]) and fits(i-1,j) else i; b=j+1 if j<len(row) and plain(row[j]) and not new[j] and fits(a,j+1) else j
            if b-a>1: yield row[a:b],row[i:j]
        i=j
def in_one_breath(j, ctx, all_, new):
    """Say these lines together and keep the new ones. Nothing happens when they cannot be told apart: then each is said alone."""
    key=narr_key(ctx,new[0]); sample,_,more=voice_of(ctx,new[0]); like=sample or first_said(ctx,key)
    if not like: return
    P.check_stop(); j["scene"]=new[0]["id"]; j["step"]="Recording narration"
    for s,f in zip(all_,_retry(lambda: P.g_lines([turns(s)[0]["narration"] for s in all_],OUTDIR/like["wav"],**more,**words_in(ctx,new[0],like),steady=steady(ctx) or bool(says(ctx,new[0])),lang=ctx["settings"]["lang"])) or ()):
        if not any(s is x for x in new): discard(f.name); continue
        wav=voice_file(ctx,s); os.replace(f,wav); put_voice(ctx,s,{"key":narr_key(ctx,s),"wav":wav.name,"sec":P.ff_dur(wav)})
def record(j, ctx, s, just):
    """One line, spoken. just: the lines of the same scene that were recorded before it."""
    P.check_stop(); j["step"]="Recording narration"; key=narr_key(ctx,s); sample,_,more=voice_of(ctx,s)
    # speak like the sample, or keep the voice of the film's first recording of this person
    like=(x:=sample or first_said(ctx,key,just)) and OUTDIR/x["wav"]; more={**more,**words_in(ctx,s,x)}
    if not (c:=says(ctx,s)): more={**more,"steady":steady(ctx)}
    elif not like and (new:=c.get("manner") or first_voice(c["look"])): more={**more,"instruct":new}
    wav=voice_file(ctx,s); plain={}
    if "effect_preset" in more or "how" in more: plain={"plain":wav.with_suffix(".plain.wav")}
    os.replace(_retry(lambda: P.g_voice(s["narration"],like,**more,**plain,lang=ctx["settings"]["lang"])), wav)
    return {"key":key,"wav":wav.name,"sec":P.ff_dur(wav),**{k:f.name for k,f in plain.items()}}

ANSWER = 0.35  # seconds between two lines of a scene
def shorter(made, most):
    """Recordings that together are longer than most seconds are said a little faster: the picture they belong to stays."""
    rest=ANSWER*(len(made)-1); sec=sum(n["sec"] for n in made)
    if sec+rest<=most: return
    for n in made: f=OUTDIR/n["wav"]; fast=f.with_name(f"{f.stem}_fast.wav"); P.ff("-i",f,"-af",f"atempo={sec/max(.5,most-rest)+.01:.4f}",fast); os.replace(fast,f); n["sec"]=P.ff_dur(f)
def narration(j, ctx, s, again=()):
    """(wav, seconds) of what is said in a scene, each line made once per text, language and voice; (None, 0) if nothing is. again: the numbers of the lines to say once more, although they fit."""
    n=recording(s); said=turns(s)
    if not ctx["settings"]["narrate"] or not (n or said): return None,0
    if n: return OUTDIR/n["wav"], n["sec"]
    n=s.get("narr"); fits=current(ctx,s)
    if again or not fits:
        old=lines_of(n); made={}; just=[]
        for i,x in sorted(enumerate(said),key=lambda x: bool(acted(ctx,x[1]))):  # acted lines last, see narrations
            k=narr_key(ctx,x); made[i]=None if i in again else next((o for o in old if o["key"]==k and (OUTDIR/o["wav"]).is_file()),None)
            if made[i]: continue
            o=made[i]=record(j,ctx,x,just); just.append(o)
            if i not in again: continue
            o["again"]=True; a=None if voice_of(ctx,x)[0] else first_said(ctx,k)
            calm=lambda x: "how" not in (x["key"][3:] or [{}])[0]
            if a and (calm(a) or not calm(o)) and a["wav"] in {p[f] for p in recorded(s) for f in ("wav","plain") if p.get(f)}:  # who has no sample speaks like their first recording: it stays, or each time would be a copy of a copy
                if o.get("plain"): discard(o["plain"])
                o["plain"]=a["wav"]
                if words:=a.get("said") or calm(a) and a["key"][0]: o["said"]=words  # what is said in that file, which may be another line's; nobody knows it for an acted one
        parts=[made[i] for i in range(len(said))]; stay=[p for p in parts if p not in just]
        if fits: shorter(just,room(ctx,s)-sum(p["sec"]+ANSWER for p in stay))
        n=together(ctx,s,parts); put_voice(ctx,s,n)
    return OUTDIR/n["wav"], n["sec"]

def discard(name):
    rid(OUTDIR/name)  # still open in a player: removed with the film

def narrations(j, ctx, scenes, again=()):
    """narration() of several scenes; the voice engine leaves the memory once they are recorded."""
    old=[s.get("narr") for s in scenes]; out={}; st=ctx["settings"]
    for s in scenes if st["narrate"] else []:  # who speaks for the first time, and whose look does not say what voice fits: the writer says it, once and before any line
        for x in turns(s) if not recording(s) and not current(ctx,s) else []:
            c=says(ctx,x)
            if not c or c.get("manner") or c["voice"] or voice_of(ctx,x)[0] or first_said(ctx,narr_key(ctx,x)) or re.search("male",first_voice(c["look"])): continue
            P.check_stop(); j["scene"]=s["id"]; j["step"]="Finding a voice that fits"; P.release("voice"); P.release("comfy")
            if new:=planner.voice_for(c["name"],c["look"],x["narration"]): c["manner"]=new; save(ctx)
    first=next((s for s in scenes if st["narrate"] and not recording(s) and not current(ctx,s) and any(not x["speaker"] for x in turns(s))),None)
    if first and not (says(ctx,{"speaker":""}) or st["voice"] or ctx.get("narrator") or teller(ctx) or first_said(ctx,narr_key(ctx,{**first,"speaker":"","replies":[]}))): tell(j,ctx,first)
    for all_,new in list(breaths(ctx,scenes)): in_one_breath(j,ctx,all_,new)
    for s in sorted(scenes,key=lambda s: any(acted(ctx,x) for x in turns(s))): j["scene"]=s["id"]; out[s["id"]]=narration(j,ctx,s,again)  # the acted lines last: they may need the other voice engine, and copy the calm ones
    if any(s.get("narr") is not o for s,o in zip(scenes,old)): P.release("voice")
    return [out[s["id"]] for s in scenes]

def look(j, ctx, s, name, step, more=False, still=False):
    """The checker's verdict on a picture of this scene, or None. more: other pictures follow it. still: the scene's first picture, not one from its middle."""
    P.check_stop(); j["scene"]=s["id"]; j["step"]=step; P.release("comfy")
    goes="" if still else stage.moves(s,names(ctx))
    return reviewer.verify_scene(str(OUTDIR/name), describe(ctx,s,still)+(f". During the scene: {goes}. The picture may show any moment before, during or after that" if goes else ""), " ".join(x["narration"] for x in turns(s)), more)

def stills(j, ctx, scenes, vet=False):
    """Give each of these scenes a start image: the user's own, the one already made, or a new one.
    vet: check the new ones and redraw the weak, because drawing takes seconds and animating takes minutes.
    All are drawn before any is checked: loading the two models in turn takes longer than using them."""
    st=ctx["settings"]; new=[s for s in scenes if not (s["image"] and (OUTDIR/s["image"]).is_file())]; score={}
    to_english(j,ctx,[x for s in new for x in drawn_words(ctx,s,models.has("references"))])  # all words first, see there
    for s in new: s["image"]=draw(j,ctx,s); s["own"]=False; save(ctx)
    if not (vet and st["qc_check"] and st["autofix"]): return
    new=[s for s in new if s["visual"]]; pics=[s["image"] for s in new]
    for n in range(1+st["qc_retries"]):
        if n:
            try: pics=[draw(j,ctx,s) for s in new]
            except Exception as e: print("redraw:", repr(e)[:300]); return  # the first pictures are still there
        for s,name in zip(new,pics):
            q=look(j,ctx,s,name,"Checking the picture before animating it",more=s is not new[-1],still=True); m=q["match"] if q else -1 if n else 100
            drop=name
            if not n or m>score[s["id"]]: drop=s["image"]; s["image"]=name; score[s["id"]]=m; save(ctx)
            if drop!=s["image"]: discard(drop)  # the page may be showing it
        new=[s for s in new if score[s["id"]]<st["qc_threshold"]]

def member(ctx, cid):
    c=next((c for c in ctx["cast"] if c["id"]==cid),None)
    if not c: raise KeyError(cid)
    return c
def redrawn(ctx, c):
    """A cast member looks different now: the scenes that show it have to be drawn again."""
    for s in ctx["scenes"]:
        if c["id"] in s["cast"]: outdate(s)

POSES = {"person":("{} seen from head to knees, standing, facing the camera, relaxed neutral expression, plain light grey background, even light",768,1024),
         "place":("{}, wide view of the whole place, empty, no people",1216,704), "object":("{}, the whole object in the middle, plain light grey background, even light",1024,1024)}
def drawn(draw, w, h): return _retry(lambda: sizes.large(draw,w,h))
def portrait(j, ctx, c):
    """The picture every scene that shows this cast member is drawn from."""
    to_english(j,ctx,[ctx["style"],c["look"]]); say=lambda text: english(ctx,text) or text
    P.check_stop(); j["step"]=f"Drawing {c['name'] or 'the cast'}"; pose,w,h=POSES[c["kind"]]
    c["image"]=keep_picture(ctx,c["id"],drawn(lambda w,h: P.klein(", ".join(x for x in (say(ctx["style"].rstrip(" .,")),pose.format(say(c["look"].rstrip(" .")) or c["name"])) if x),[],w,h),w,h)); save(ctx)
def keep_picture(ctx, owner, src):
    img=OUTDIR/f"{ctx['fid']}_{owner}_{uuid.uuid4().hex[:6]}{src.suffix}"; shutil.copy(src,img); return img.name

def figures(ctx, s, here, first, end=False):
    """The words that say who the mannequins of the stage are. here: see sketch()."""
    bodies,cam=stage.setting(s,*frame_size(ctx),end); said=[]
    for (colour,_),b in zip(stage.COLOURS,bodies):
        if not stage.visible(b,cam): continue
        n,c=next(((n,c) for n,c in enumerate(here,first) if c["id"]==b.who["who"]),(0,None)); what="block" if b.box else "figure"
        said.append(f"Replace the {colour} {what} in image 1 with "+(f"{c['name']}, the {c['kind']} from image {n}"+(", seen from behind: only the hair and the clothes, no face" if not b.box and stage.away(b,cam,bodies) else "") if c else "something that fits the scene" if b.box else "somebody else who fits the scene"+(", with another face, other hair and other clothes than "+" and ".join(c["name"] for c in here if c["kind"]=="person") if any(c["kind"]=="person" for c in here) else "")))
    return ". ".join(said)+". Keep exactly the pose, the place in the frame, the direction of the gaze, the camera angle and the framing of image 1. No mannequin, no grid, no bare grey floor. "

def sketch(ctx, s, here, first, end=False):
    """The stage as the picture model gets it: (a picture of the mannequins, the words that say who they are). here: the cast whose pictures follow from image number `first` on."""
    bodies,cam=stage.setting(s,*frame_size(ctx),end); f=OUTDIR/f"{ctx['fid']}_{s['id']}_{uuid.uuid4().hex[:6]}_stage.png"; f.write_bytes(stage.encoded(bodies,cam,".png"))
    return f,figures(ctx,s,here,first,end)

def shown(ctx, s):
    """(does it follow the mannequins, the ids of those who stand among them, the cast whose pictures the scene is drawn from). None for the cast: only the words say how they look."""
    staged=bool(stage.start(s)) and models.has("references")  # only that model can follow the mannequins
    if not (staged or with_klein(ctx,s)): return staged,(),None
    placed={p["who"] for p in s["stage"]} if staged else (); return staged,placed,sorted(seen(ctx,s),key=lambda c:(c["id"] not in placed,planner.KINDS.index(c["kind"])))[:4]  # more references than that blur into each other
def presented(here, placed, first): return "".join(f"{c['name']} is the {c['kind']} from image {n}. " for n,c in enumerate(here,first) if c["id"] not in placed)
def tells(ctx, i):
    """What the models are told about scene i, for the page: {picture, movement}, each {parts: see wording(), before, after: what Slate Studio itself adds} or {none: why nothing is told}.
    shortcut: without the pictures of faces that go along with a close shot, those are looked for when it is drawn."""
    s=ctx["scenes"][i]; out={}
    def put(k, words, before="", after=""): log=[]; words(log); out[k]={"parts":log,"before":before.strip(),"after":after.strip(" ,")}
    if own_take(s): return {k:{"none":"video"} for k in ("picture","movement")}
    if s["continues"] and i: out["picture"]={"none":"before"}
    elif s["own"]: out["picture"]={"none":"own"}
    else:
        staged,placed,here=shown(ctx,s); drawn_from=here is not None
        put("picture",lambda log: prompt(ctx,s,still=True,log=log),(figures(ctx,s,here,2) if staged else "")+presented(here,placed,2 if staged else 1) if drawn_from else "","" if drawn_from else P.FINE)
        out["picture"]["later"]=any(english(ctx,x) is None for x in drawn_words(ctx,s))  # the writer puts them into English before it is drawn
    if s["photo"]: out["movement"]={"none":"photo"}
    elif mouth(ctx,s): put("movement",lambda log: spoken(ctx,s,log))
    elif led(s): put("movement",lambda log: prompt(ctx,s,still=True,log=log))
    else: put("movement",lambda log: prompt(ctx,s,log=log),"",tail(ctx,s))
    return out

def draw(j, ctx, s):
    """Draw a new start image for the scene; returns its file name."""
    P.check_stop(); j["scene"]=s["id"]; staged,placed,here=shown(ctx,s)
    if here is not None:
        for c in here:
            if not (c["image"] and (OUTDIR/c["image"]).is_file()): portrait(j,ctx,c)
        turned={b.who["who"] for v in [stage.setting(s,*frame_size(ctx))] for b in v[0] if not b.box and stage.away(b,v[1],v[0])} if staged else ()
        P.check_stop(); j["step"]="Drawing the first image"; refs=[OUTDIR/c["image"] for c in here]; plan,who=sketch(ctx,s,here,2) if staged else (None,"")
        who+=presented(here,placed,2 if plan else 1); refs=[plan]*bool(plan)+refs
        people={c["id"]:OUTDIR/c["image"] for c in here if c["kind"]=="person"} if faces.ready() else {}
        for c in here if s["shot"] not in ("extreme wide","wide","full") else []:  # there a close-up makes the person appear twice
            if len(refs)<5 and c["id"] in people and c["id"] not in turned and (up:=faces.close_up(people[c["id"]])): refs.append(up); who+=f"Image {len(refs)} shows the face of {c['name']} up close. "
        try: pic,like=faces.likest(lambda: drawn(lambda w,h: P.klein(who+prompt(ctx,s,still=True),refs,w,h),*frame_size(ctx)),people)
        finally: plan and rid(plan)
        img=keep_picture(ctx,s["id"],pic); s["likeness"]={"image":img,"who":like}; return img
    st=ctx["settings"]; mdl=drawer(ctx,s); lora=addon(ctx,s)
    if mdl!="auto" and (not lora or mdl.startswith(rig.MARK)):
        j["step"]="Drawing the first image"; return keep_picture(ctx,s["id"],COMFY_IN/_retry(lambda: P.first_frame(prompt(ctx,s,still=True),mdl,*frame_size(ctx),f"{ctx['fid']}{s['id']}",lora,st.get("lora_weight",0.8))))
    fits=P.image_models(lora) if lora or not ctx.get("auto_model") else [ctx["auto_model"]]
    if mdl=="auto":
        if ctx.get("auto_model") not in fits:
            j["step"]="Choosing an image model"; P.release("comfy"); ctx["auto_model"]=planner.pick_model(ctx["style"] or ctx["synopsis"], fits)
        mdl=ctx["auto_model"]
    elif lora and mdl not in fits: raise RuntimeError(f"The style add-on “{lora}” does not work with the picture model “{mdl}”. Set the picture model to Auto, or choose another add-on.")
    j["step"]="Drawing the first image"
    src=COMFY_IN/_retry(lambda: P.first_frame(prompt(ctx,s,still=True), mdl, *frame_size(ctx), f"{ctx['fid']}{s['id']}", lora, st.get("lora_weight",0.8)))
    return keep_picture(ctx,s["id"],src)

def one_by_one(ctx, s, start, there, here):
    """The last picture of a scene with several people, in layers: the place is emptied, everybody who moves is drawn alone in it, and those who stay come from the first picture.
    Drawn together they keep their old pose or swap faces and clothes."""
    stay,come,before,cam=there; w,h=frame_size(ctx); first=faces.read(start); H,W=first.shape[:2]; bodies,_=stage.setting(s,w,h,end=True); cast={c["id"]:c for c in here}; files=[]
    outline=lambda who,room: stage.outline(who,cam,W,H,room); known=names(ctx); told=stage.each(bodies,cam,known)
    def keep(im): f=OUTDIR/f"{ctx['fid']}_{s['id']}_{uuid.uuid4().hex[:6]}_stage.png"; f.write_bytes(cv2.imencode(".png",im)[1].tobytes()); files.append(f); return f
    def layer(text, refs, like, but):
        """A new picture in the colours of the old one: the model shifts them all a little. but: 1 where something else is meant to be."""
        new=faces.read(drawn(lambda w,h: P.klein(text,refs,w,h),w,h)); new=cv2.resize(new,(W,H),interpolation=cv2.INTER_AREA if new.shape[1]>W else cv2.INTER_LANCZOS4); k=but<.5
        if k.mean()<.1: return new
        a,b=new[k].astype(np.float32),like[k].astype(np.float32); return np.rint(np.clip((new-a.mean(0))*np.clip(b.std(0)/np.maximum(a.std(0),1),.8,1.25)+b.mean(0),0,255)).astype(np.uint8)
    try:
        empty=layer("Remove all people from image 1. Show the empty place: the same camera, light and style, everything else exactly as it is. ",[start],first,outline([b for b in before if not b.box],.06)); place=keep(empty)
        gone=outline([b for b in before if not b.box and b.who["id"] not in {x.who["id"] for x in stay}],.06)[...,None]; layers=[(b,empty*gone+first*(1-gone)) for b in stay]
        for b in come:
            c=cast.get(b.who["who"]); was=next((x for x in before if x.who["id"]==b.who["id"]),None); refs=[keep(stage.picture([b],cam)),place]; own=None; best=None
            if c: refs.append(OUTDIR/c["image"]); own=refs[2] if c["kind"]=="person" and faces.ready() and not stage.away(b,cam,bodies) else None
            elif was and len((spot:=np.argwhere(outline([was],.04)>.5))): (y0,x0),(y1,x1)=spot.min(0),spot.max(0)+1; refs.append(keep(first[y0:y1,x0:x1]))
            text=(f"Put {known.get(b.who['who'],'the person')}"+(", the person from image 3," if len(refs)>2 else " who fits the scene")+" into image 2, in place of the blue figure of image 1: exactly the pose, size, place in the frame and direction of the gaze of the blue figure. "
                  +told[b.who["id"]]+". Everything else in image 2 stays exactly as it is: the place, light, camera and style. No other people, no mannequin, no grid. ")
            x,y,_=stage.project(cam,b.J["head"])
            for _ in range(3):
                P.check_stop(); new=layer(text,refs,empty,outline([b],.06)); like=faces.at(new,(x*W/w,y*H/h),W*.1,own) if own else 1
                if best is None or like>best[0]: best=(like,new)
                if like>=faces.LIKELY: break
            layers.append((b,best[1]))
        # every part of the frame comes from the picture of the person nearest to it, so the seams lie in the background between them; where two overlap, the one in front counts
        layers.sort(key=lambda l:stage.project(cam,l[0].J["head"])[2]); whose=np.argmin([cv2.distanceTransform((outline([b],0)<.5).astype(np.uint8),cv2.DIST_L2,5) for b,_ in layers],axis=0)
        share=[cv2.GaussianBlur((whose==n).astype(np.float32),(0,0),W*.008)[...,None] for n in range(len(layers))]; whole=sum(im*m for (_,im),m in zip(layers,share))/sum(share)
        return keep_picture(ctx,s["id"],keep(np.rint(whole).astype(np.uint8)))
    finally:
        for f in files: rid(f)

def end_picture(j, ctx, s, start, new=False):
    """The picture the scene arrives at (its file), or None. Drawn from the actual first picture, so that it is the same place and people."""
    if s["end_own"]: return OUTDIR/s["end"]
    there=s["stage_end"] if s["motion"]!="orbit" else []  # shortcut: the picture model cannot draw a place from its other side; there the words alone tell the end
    if not (s["ending"] or there) or not models.has("references"): return None
    done=wording(s,"ending",s["ending"].rstrip(" ."))  # with the words of the user, when they say it differently to the models
    key=[done if s.get("reworded") else s["ending"],s["image"] if not s["continues"] else None,frame_size(ctx)]+([s[k] for k in ("stage_end","stage","shot","angle","lens","motion")] if there else [])
    if new or s["continues"] or s.get("endkey")!=key or not (s["end"] and (OUTDIR/s["end"]).is_file()):
        if "ending" not in s.get("reworded",{}): to_english(j,ctx,[s["ending"]]); done=english(ctx,done) or done  # not in the key: the picture stays when only the English is new
        P.check_stop(); j["step"]="Drawing the last image"
        now=f"The same scene a moment later, same people, clothes, place, light and style as image {2 if there else 1}. "; refs=[start]; plan=None
        if there:
            placed={p["who"] for p in there}; here=[c for c in seen(ctx,s,end=True) if c["id"] in placed and c["image"] and (OUTDIR/c["image"]).is_file()]; steps=stage.alone(s,*frame_size(ctx))
            if steps:
                s["end"]=one_by_one(ctx,s,start,steps,here); s["endkey"]=key; save(ctx); return OUTDIR/s["end"]
            plan,who=sketch(ctx,s,here,3,end=True)
            now=who+now+stage.words(*stage.setting(s,*frame_size(ctx),end=True),names(ctx))+". "; refs=[plan,start]+[OUTDIR/c["image"] for c in here]
        try: s["end"]=keep_picture(ctx,s["id"],drawn(lambda w,h: P.klein(now+(f"Now: {done}." if done else ""),refs,w,h),*frame_size(ctx)))
        finally: plan and rid(plan)
        s["endkey"]=key; save(ctx)
    return OUTDIR/s["end"]

def image_changed(s):
    """The scene has a new start image: it no longer continues the previous scene, and its take is out of date."""
    s["continues"]=False; s["stale"]=bool(s["takes"])

def number(s):
    """The number in the file name of the scene's next take: never that of an earlier one, also when that one was deleted (see clear_out)."""
    return max(len(s["takes"]),s.get("numbered",0),*(int(m[1])+1 for t in s["takes"] if (m:=re.search(r"_t(\d+)\.mp4$",t["clip"]))))

def new_take(j, ctx, i, chain=True, meet=True):
    """Render scene i once more and put that take in the film. It starts from the previous scene's last frame
    when the scene continues it, else from the scene's own start image. It ends at the first picture of the next scene
    when that one continues it and is not made again; meet=False: it is, after this one.
    shortcut: clips with moving lips or a led movement end where they end; LTX-2 could take a last picture there too, the way pipeline.quick_i2v does it."""
    global RATE, FOLLOWED, QUICK
    s=ctx["scenes"][i]; n=len(s["takes"]); w,h=frame_size(ctx); name=f"{ctx['fid']}_{s['id']}_t{number(s)}"; follows=image=leads=None; left_out=0
    j["scene"]=s["id"]; j["eta"]=time.time()+cost(ctx,s)+sum(cost(ctx,x) for x in j.get("rest",[]) if x is not s)
    [(wav,wsec)]=narrations(j,ctx,[s]); said=mouth(ctx,s); fps=ctx["settings"]["fps"]; rate=base_rate(fps)
    frames=max(int(s["seconds"]*rate)+1, int((wsec+0.5)*rate)+2)  # the picture must cover the narration
    if chain and s["continues"] and prev_clip(ctx,i):
        follows=prev_clip(ctx,i); left_out=cut_before(ctx,i); start=last_picture(ctx,i,name)
    else: stills(j,ctx,[s],vet=True); image=s["image"]; start=s["photo"] or P.to_input(OUTDIR/image, name)
    step=lambda part: j.__setitem__("step","Animating"+(f", {part}" if part else ""))
    clip=None; still={}; brought={}
    if s["photo"]:
        j["step"]="Preparing your photo"; P.check_stop(); src=OUTDIR/image if image else COMFY_IN/start; still={"photo":image,"move":s["motion"],"lines":min(P.ff_size(src)),"blur":whole(ctx,s)}
        clip=P.photo(src,OUTDIR/f"{name}.mp4",w,h,max(s["seconds"],wsec+0.5 if wsec else 0),fps,s["motion"],still["blur"])
    if said:
        step("the lips follow the voice"); line=spoken(ctx,s)
        try:
            clip=_retry(lambda: P.talk(start, wav, line, s["seconds"], w, h, OUTDIR/f"{name}.mp4", fps))
            if glides(s): P.glide(clip,s["motion"])
        except P.Wandered: pass  # nobody sees lips that small: they speak in a clip like any other
    lead,small=P.LEAD if clip else 0,bool(said and not clip)
    if not clip and led(s):
        step("the movement follows your video"); sec=max(s["seconds"],wsec+0.5 if wsec else 0); t0=time.time()
        clip=_retry(lambda: P.follow(start, OUTDIR/s["follow"]["clip"], prompt(ctx,s,still=True), sec, w, h, OUTDIR/f"{name}.mp4", fps)); FOLLOWED=(time.time()-t0)/sec
        if glides(s): P.glide(clip,s["motion"])
    if not clip:
        led_to=rig.arrives(mover(ctx,s)); goal=arrives(ctx,i) if led_to and meet and not ends_anew(s) else None; end=None if goal or not led_to else end_picture(j,ctx,s,COMFY_IN/start); end=end and P.to_input(end,name)
        if goal: leads=goal; end=P.last_frame_to_input(OUTDIR/goal[0],name,round(goal[1]*take(ctx,ctx["scenes"][i+1]).get("fps",32)))
        t0=time.time()
        clip=_retry(lambda: P.render_one_scene(prompt(ctx,s), frames, start, w, h, name, step, fps, end, prompt(ctx,s,before=True), films(ctx,s), tail(ctx,s)))
        if mover(ctx,s).startswith(rig.MARK): brought={"sound":f"{name}_sound.wav"} if (OUTDIR/f"{name}_sound.wav").is_file() else {}  # a workflow can make sound too
        elif quick(ctx,s): QUICK=(time.time()-t0)/s["seconds"]
        else: RATE=(time.time()-t0)/(frames*w*h/1e6)
    if s["motion"]=="handheld" and not still: P.handheld(clip,bool(follows),bool(leads))
    sec=P.ff_dur(clip); thumb=P.frame_at(clip, sec/2, OUTDIR/f"{name}.jpg")
    s["takes"].append({"clip":clip.name,"thumb":thumb.name,"image":image,"follows":follows,"size":[w,h],"sec":sec,"qc":None,"fps":fps,"said":said,"lead":lead,"small":small,"ending":ending(s),**still,**brought,**({"follows_cut":left_out} if left_out else {}),**({"leads":leads} if leads else {})})
    s["take"]=n; s["stale"]=False; save(ctx)

TAKES_PLACE = {"person":"the main person","place":"the place around them","object":"the main object"}
def alter(j, ctx, s, text, who):
    """A new take: what the film shows of this one, changed as the text says. who: ids of the cast to put in it. Like the user's own video it is never redone by itself."""
    t=take(ctx,s); a,b=ends(t); fps=ctx["settings"]["fps"]; w,h=t["size"]; sec=length(t); name=f"{ctx['fid']}_{s['id']}_{uuid.uuid4().hex[:6]}"
    j["scene"]=s["id"]; j["step"]="Changing the video"; j["eta"]=time.time()+60+sec*change_time(ctx); cast=[dressed(s,member(ctx,c)) for c in who]
    for n,c in enumerate(cast,1): text=re.sub(rf"\b{re.escape(c['name'])}\b",f"image {n}",text) if c["name"] else text  # a name must not be translated
    words=[P.in_english(text).rstrip(" .")] if text else []
    words+=[f"Replace {TAKES_PLACE[c['kind']]} with image {n}" for n,c in enumerate(cast,1) if f"image {n}" not in " ".join(words[:1]).lower()]
    words=". ".join(words+[f"Image {n} shows a {c['kind']}{': '+c['look'].rstrip(' .') if c['look'] else ''}" for n,c in enumerate(cast,1)])
    P.check_stop(); cut=OUTDIR/f"{name}_cut.mp4"; part=["-ss",f"{a:.4f}","-i",OUTDIR/t["clip"],"-t",f"{sec:.4f}"]
    P.ff(*part,"-an","-vf",f"fps={fps}","-c:v","libx264","-pix_fmt","yuv420p","-crf","12",cut)
    try: clip=P.change(cut,words,OUTDIR/f"{name}.mp4",fps,[OUTDIR/c["image"] for c in cast],lambda part: j.__setitem__("step","Changing the video"+(f", {part}" if part else "")))
    finally: rid(cut)
    new={k:t.get(k) for k in ("image","said","small")}|{"clip":clip.name,"source":clip.name,"changed":text or words,"follows":None,"qc":None,"size":[w,h],"sec":P.ff_dur(clip),"fps":fps,"lead":round((t.get("lead") or 0)-a,3) if t.get("lead") else 0,"sound":None}
    new["length"]=new["sec"]; new["thumb"]=P.frame_at(clip,new["sec"]/2,OUTDIR/f"{name}.jpg").name
    if t.get("sound"): P.ff("-ss",f"{a:.4f}","-i",OUTDIR/t["sound"],"-t",f"{sec:.4f}",OUTDIR/f"{name}_sound.wav"); new["sound"]=f"{name}_sound.wav"
    s["takes"].append(new); s["take"]=len(s["takes"])-1; s["stale"]=False; save(ctx)

def unchecked(ctx, s):
    t=take(ctx,s); return ctx["settings"]["qc_check"] and t and not t["qc"] and not t.get("source") and s["visual"] and not s["photo"]

def handled(ctx, s): return [c["name"] for c in seen(ctx,s) if c["kind"]=="object" and c["name"]]  # the things in the scene that must stay as they are

def check(j, ctx, i, fix, more=False):
    """QC a scene's take unless that is done; with fix, redo a low score from a new image and keep the best take. Between two scenes that stay it is only animated again, so that it still fits there."""
    s=ctx["scenes"][i]; t=take(ctx,s); st=ctx["settings"]
    if not unchecked(ctx,s): return
    things=handled(ctx,s); good=st["qc_threshold"]; steady=[]  # steady: takes with a good picture, in which only a thing changes
    def verdict(t, more=False):
        q=look(j,ctx,s,t["thumb"],"Checking the picture against the script",more or bool(things))
        if things:
            j["step"]="Checking that things stay the same"; odd=props.look(OUTDIR/t["clip"],t["sec"],things,". ".join(x for x in (motion.action(s) or s["visual"],s["ending"]) if x),more)
            if q and odd:
                if q["match"]>=good: steady.append(t); q["match"]=max(0,good-1)
                q["issues"]=odd if re.match(r"none\b|$",q["issues"],re.I) else f"{odd}. {q['issues']}"
        t["qc"]=q; save(ctx); return q
    q=verdict(t,more)
    if not (q and fix and st["autofix"]) or q["match"]>=st["qc_threshold"]: return
    if more: reviewer.unload()
    first=s["take"]
    def attempt(n):
        if not s["own"] and take(ctx,s) not in steady: s["image"]=None  # the picture was fine when only a thing changed
        new_take(j,ctx,i,chain=meets(ctx,i))
        return s["take"], verdict(s["takes"][s["take"]])
    try: reviewer.improve(q, st["qc_threshold"], st["qc_retries"], attempt)
    finally:  # also when the user stops it half-way: the film keeps the best take, not the last one
        s["take"]=max(range(first,len(s["takes"])), key=lambda k:(s["takes"][k]["qc"] or {"match":-1})["match"])
        if not s["own"]: s["image"]=s["takes"][s["take"]]["image"]
        if s["take"]!=first and not s["takes"][s["take"]]["follows"]: s["continues"]=False  # it has a first image of its own now
        save(ctx)

def workflows_ready(j, ctx, what, sid):
    """The workflows that a job will draw and animate with, asked before its first picture: hours later is too late to hear that a file is missing."""
    asks={}; one=next((i for i,s in enumerate(ctx["scenes"]) if s["id"]==sid),None); last=one
    while what=="rest" and last+1<len(ctx["scenes"]) and ctx["scenes"][last+1]["continues"]: last+=1
    for i,s in enumerate(ctx["scenes"]):
        if not (to_render(ctx,s) and not s["photo"] if what=="film" else not take(ctx,s) if what=="stills" else one is not None and one<=i<=last): continue
        goes=i and s["continues"] and what!="image"; has=s["own"] or s["image"] and (OUTDIR/s["image"]).is_file() and what not in ("take","image")
        if not (goes or has or with_klein(ctx,s) or stage.start(s) and models.has("references")): asks.setdefault((drawer(ctx,s),"picture"),[]).append(i+1)
        if what in ("film","take","animate","rest") and not (s["photo"] or led(s) or mouth(ctx,s)): asks.setdefault((mover(ctx,s),"video"),[]).append(i+1)
    for (model,as_),where in asks.items():
        if not model.startswith(rig.MARK): continue
        P.check_stop(); j["step"]="Checking your workflows"
        try: rig.ready(model,as_,l if as_=="picture" and rig.takes(model,l:=ctx["settings"].get("lora","")) else "")
        except RuntimeError as e: raise RuntimeError(f"Scene {', '.join(map(str,where))}: {e}")

def render(j, ctx, what="film", sid=None, text="", who=()):
    """film: render what is missing or edited, check, mix. take (new image) / animate (same image) / image: one scene.
    rest: this scene and those that continue its shot. stills: preview images. end: the picture a scene arrives at.
    voice: record one scene's line, or say it again when there is a recording that fits (text: the number of the line that is said again, when there are several). sound: other sound effects for one scene. score: compose another version of the music. cast: draw a cast member anew, or all that have no
    picture. same: compare who and what is seen in several scenes. alike: see one_look(), text is the name and sid the scene. retouch: change the picture of a scene or cast member as the text says. change: change a scene's take, see alter(). speed, fit: see recut()."""
    scenes=ctx["scenes"]
    if what in ("cast","retouch","end","voice","sound","score","speed","fit","same","alike"):
        j["eta"]=time.time()+15; s=next((s for s in scenes if s["id"]==sid),None); j["scene"]=s and sid
        if what=="score": compose(j,ctx,sum(length(take(ctx,x) or {"sec":x["seconds"]}) for x in scenes)+1+titles.card_sec(ctx["settings"]))
        elif what=="voice": narrations(j,ctx,[s],again=[int(text)] if text else range(len(turns(s))) if current(ctx,s) else ())
        elif what=="same": j["eta"]=time.time()+10+2*len(scenes); same(j,ctx,asked=True)
        elif what=="alike": one_look(j,ctx,text,sid)
        elif what in ("speed","fit"): recut(j,ctx,s,what,float(text) if what=="speed" else text)
        elif what=="sound": effects(j,ctx,s)
        elif what=="cast":
            these=[member(ctx,sid)] if sid else [c for c in ctx["cast"] if not c["image"]]; to_english(j,ctx,[ctx["style"],*(c["look"] for c in these)])
            for c in these: c["own"]=False; portrait(j,ctx,c); sid and redrawn(ctx,c)
        elif what=="retouch":
            x=s or member(ctx,sid); j["step"]="Changing the picture"
            pic=keep_picture(ctx,sid,drawn(lambda w,h: P.klein(f"{text.rstrip(' .')}. Keep everything else exactly as it is in image 1.",[OUTDIR/x["image"]],w,h),*(frame_size(ctx) if s else POSES[x["kind"]][1:])))
            x["image"]=pic; image_changed(s) if s else redrawn(ctx,x)
        else:
            i=scenes.index(s)
            if s["continues"] and prev_clip(ctx,i): start=COMFY_IN/last_picture(ctx,i,sid)
            else: stills(j,ctx,[s]); start=OUTDIR/s["image"]
            end_picture(j,ctx,s,start,new=True); outdate(s,picture=False)
        save(ctx); return
    if what!="change": workflows_ready(j,ctx,what,sid)
    if what=="film":  # each kind of work for all scenes at once, as far as the scenes allow: every change of engine reloads gigabytes
        said=narrations(j,ctx,scenes)
        to_english(j,ctx,[x for s in scenes if to_render(ctx,s) and not own_take(s) for x in drawn_words(ctx,s,models.has("references"))])  # also the last pictures, which are drawn between the clips
        stills(j,ctx,[s for i,s in enumerate(scenes) if not (i and s["continues"]) and (to_render(ctx,s) or not own_take(s) and said[i][1]>take(ctx,s)["sec"])],vet=True)
        for i,s in enumerate(scenes):
            t=take(ctx,s)
            if own_take(s) and not s["stale"]:  # another format or frame rate, or narration that is longer than the video
                own=s["takes"][s["take"]]; sec=narration(j,ctx,s)[1]; sec=sec+0.5 if sec>own["length"] else own["length"]
                if not t or abs(sec-t["sec"])>0.1 or t.get("fps",32)!=ctx["settings"]["fps"] or bool(t.get("blur"))!=whole(ctx,s): j["scene"]=s["id"]; j["step"]="Fitting your video"; P.check_stop(); fit(ctx,own,OUTDIR/own["source"],sec); save(ctx)
            elif to_render(ctx,s) or narration(j,ctx,s)[1]>t["sec"]: new_take(j,ctx,i)
            if i+1<len(scenes) and scenes[i+1]["continues"]: check(j,ctx,i,fix=True)  # settle it before the next one starts from it
        todo=[i for i,s in enumerate(scenes) if unchecked(ctx,s)]
        for i in todo: check(j,ctx,i,fix=True,more=i!=todo[-1])
        same(j,ctx)
    elif what=="stills":
        stills(j,ctx,[s for i,s in enumerate(scenes) if not take(ctx,s) and not (i and s["continues"])]); return
    else:
        i=next(k for k,s in enumerate(scenes) if s["id"]==sid); s=scenes[i]; j["scene"]=sid
        had=s["image"]
        if what=="image": s["image"]=None; keeping(ctx,s,had,lambda: stills(j,ctx,[s])); image_changed(s); save(ctx); return
        if what=="take" and not s["own"]: s["image"]=None
        end=i+1
        while what=="rest" and end<len(scenes) and scenes[end]["continues"]: end+=1
        if what=="change": alter(j,ctx,s,text,who); end=i
        for k in range(i,end): j["rest"]=scenes[k:end]; keeping(ctx,s,had,lambda: new_take(j,ctx,k,meet=what!="rest")); check(j,ctx,k,fix=False)
        same(j,ctx)
        if not ctx.get("file") or not all(take(ctx,x) for x in scenes): return  # no film yet to put it in
    mix(j,ctx)

def keeping(ctx, s, had, work):
    """Work that draws the scene's picture anew. When it is stopped or fails before there is one, the scene has the one from before."""
    try: work()
    except BaseException:
        if had and not s["image"]: s["image"]=had; save(ctx)
        raise

def effects(j, ctx, again=None):
    """Sound effects for the scenes that have none, or another version of those in the scene again. Scenes that share a recording get one that is long enough for all."""
    scenes=ctx["scenes"]; full=[(take(ctx,s) or {"sec":s["seconds"]})["sec"] for s in scenes]; have=recordings(ctx)
    if again:
        i=scenes.index(again)
        if have[i]: i=have[i][2]
        else:  # it is heard from the first scene that shares it
            n=i
            while i and not have[i-1] and shares_sound(ctx,i) and sum(full[i-1:n+1])<=LONGEST: i-=1
        todo=[i]
    else: todo=[i for i,s in enumerate(scenes) if sounds(ctx,s) and not have[i]]
    for i in todo: P.in_english(heard(scenes[i]))  # all words first: the writer and ComfyUI do not fit into the memory together
    for i in todo:
        if not again and recordings(ctx)[i]: continue  # the one before it was made for both
        s=scenes[i]; sec=full[i]
        for n in range(i+1,len(scenes)):
            if not shares_sound(ctx,n) or sec+full[n]>LONGEST: break
            sec+=full[n]
        P.check_stop(); j["scene"]=s["id"]; j["step"]="Making sound effects"; old=noises(s)
        src=P.g_sfx(heard(s),sec); dst=OUTDIR/f"{ctx['fid']}_{s['id']}_{uuid.uuid4().hex[:6]}_sfx{src.suffix}"; shutil.copy(src,dst)
        s["sfx"]={"of":heard(s),"wav":dst.name,"sec":P.ff_dur(dst)}; s["noises"]=[x for x in [*old,s["sfx"]] if x.get("of")==heard(s)][-VERSIONS:]; save(ctx)  # those made from other words go
        for x in old:
            if x not in s["noises"]: discard(x["wav"])
    j["scene"]=None

def compose(j, ctx, dur):
    """Another version of the film's music, dur seconds long; it is the one in the film from now on."""
    P.check_stop(); song=ctx.get("song"); change=ctx["settings"].get("remix",0); cut=None
    j["step"]="Composing music" if not song else "Remixing your music" if change else "Fitting your music"
    try:
        src=cut=P.own_sound(OUTDIR/song["wav"], OUTDIR/f"{ctx['fid']}_song.wav", dur, loop=True) if song else None
        if not song or change: src=P.g_music(music_prompt(ctx), dur, *([src,change] if song else []), **music_options(ctx))
        dst=OUTDIR/f"{ctx['fid']}_{uuid.uuid4().hex[:6]}_score{src.suffix}"; shutil.copy(src,dst)
    finally:
        if cut: rid(cut)
    m=ctx["score"]={"tags":music_key(ctx),"wav":dst.name,"sec":P.ff_dur(dst)}; ctx["tunes"].append(m)
    while len(ctx["tunes"])>8: discard(ctx["tunes"].pop(0)["wav"])
    save(ctx); return m

def translated(j, ctx, lines, lang):
    """The lines in another language. What was translated once is kept."""
    known=ctx.setdefault("translated",{}).setdefault(lang,{}); new=[x for x in dict.fromkeys(lines) if x and x not in known]
    if new:
        j["step"]=f"Translating into {LANG_NAMES[lang]}"; P.release("comfy"); done=planner.translate(new,LANG_NAMES[lang])
        if not done: raise RuntimeError("The writer (Ollama) did not translate the subtitles. Check that it is running. Captions in the language that is spoken do not need it.")
        known.update(done); save(ctx)
    return [known.get(x,x) for x in lines]
def spoken_words(ctx):
    """(language, the lines of the finished film in it), as they were spoken when it was mixed."""
    st=ctx["settings"]; x=ctx.get("spoke") or {"lang":st["captions"] and st["captions_lang"] or st["lang"],"words":[x[2] for x in ctx.get("said") or []]}  # before 2026-12-24 a film kept only what its captions say
    return x["lang"],x["words"]
def subtitles(ctx):
    """{language: [(start, seconds, text)]} of the finished film, for every language there is: the spoken one first, then those its words were translated into."""
    said=ctx.get("said") or []; own,words=spoken_words(ctx); have={own:words}
    for lang,known in ctx.get("translated",{}).items():
        if lang in LANG_NAMES and all(w in known for w in words): have.setdefault(lang,[known[w] for w in words])
    return {lang:[(at,sec,w) for (at,sec,_),w in zip(said,ws)] for lang,ws in have.items()} if said else {}

def sample(ctx, part):
    """A small picture (JPEG) of how the captions, the title or the end card look in this film."""
    st=ctx["settings"]; w,h=frame_size(ctx); k=min(1,800/max(w,h)); w,h=(round(x*k/2)*2 for x in (w,h)); lang=st["captions_lang"] or st["lang"]
    s=next((s for s in ctx["scenes"] if turns(s)),ctx["scenes"][0]); pics=[(take(ctx,x) or {}).get("thumb") or x["image"] for x in [s,*ctx["scenes"]]]
    pic=next((OUTDIR/p for p in pics if p and (OUTDIR/p).is_file()),None); own=logo(ctx); text=next((x["narration"] for x in turns(s)),"")
    f=OUTDIR/f"{ctx['fid']}_{uuid.uuid4().hex[:6]}_sample.jpg"
    try: return titles.sample(part,pic,f,w,h,st,lang,ctx.get("translated",{}).get(lang,{}).get(text,text),own and OUTDIR/own).read_bytes()
    finally: rid(f)

def voice_start(said, room, blend):
    """Seconds into the scene at which a voice from off starts: a moment after the cut, or after the transition, if there is room."""
    return round(max(0,min(0.3+(P.BLEND if blend else 0), room-said-0.2)),3) if said else 0

def placed(t, said, room, blend):
    """Seconds into the scene at which its voice starts, and the seconds of the voice that a trimmed start takes away: moving lips keep their voice."""
    if not t.get("lead"): return voice_start(said,room,blend), 0
    at=round(t["lead"]-ends(t)[0],3); return max(0,at), max(0,-at)
def saying(ctx, s, pace=14):
    """Seconds of what is said in a scene. Not spoken yet: as long as such a line usually is, at pace letters a second."""
    n=s.get("narr"); own=recording(s); said=turns(s)
    if not ctx["settings"]["narrate"] or not (own or said): return 0
    return n["sec"] if n and (own or n["key"]==narr_key(ctx,s)) else sum(len(x["narration"]) for x in said)/pace+ANSWER*(len(said)-1)
def lost(ctx, i):
    """Seconds of the scene's line that its trimmed take has no room for."""
    s=ctx["scenes"][i]; t=take(ctx,s)
    if not (t and t.get("trim") and (sec:=saying(ctx,s))): return 0
    room=length(t)-(1/t.get("fps",32) if i else 0); at,skip=placed(t,sec,room,bool(mixes(ctx)[i][0])); return round(max(skip,sec-room+at),1)

# ---------------- a shorter version of a finished film ----------------
SHORTEST = 1.2  # seconds: what a scene without words needs to be understood
def said_for_good(ctx, s):
    """The scene's words cannot become others: lips move with them, the user spoke them, or people answer each other."""
    t=take(ctx,s) or {}; return bool(recording(s) or mouth(ctx,s) or t.get("said") or speech(t,s) or len(turns(s))>1)
def least(ctx, i, said):
    """Seconds that scene i needs when said seconds are spoken in it."""
    s=ctx["scenes"][i]; t=take(ctx,s); long=length(t)
    if speech(t,s): return long
    need=(t["lead"]-ends(t)[0]+said+.2 if t.get("lead") else said+.5+(P.BLEND if mixes(ctx)[i][0] else 0)) if said else 0
    return min(long,max(SHORTEST,need))
def spans(ctx):
    """{scene id: (its first second in the film, the second after it)}"""
    out={}; at=0
    for i,s in enumerate(ctx["scenes"]): t=take(ctx,s); sec=(length(t) if t else s["seconds"])-(1/ctx["settings"]["fps"] if i else 0); out[s["id"]]=(at,at+sec); at+=sec
    return out
def carry(ctx, was):
    """The sounds the user laid under the film go with the scenes they are heard in. was: spans() from before."""
    now=spans(ctx); end=max((b for _,b in now.values()),default=0); out=[]
    for x in ctx.get("sounds",[]):
        for id,(a,b) in was.items():
            if id not in now or not (x["at"]<b and x["at"]+x["len"]>a): continue
            off=max(0,x["at"]-a); c,d=now[id]
            if off<d-c: at=round(c+off,3); out.append({**x,"at":at,"len":round(max(.1,min(x["len"],end-at)),3)}); break
    if "sounds" in ctx: ctx["sounds"]=out
def shorten(ctx, want):
    """Make the film a shorter version of itself, see writer.shorter: only these scenes, with these words. Its takes stay; how much of each is seen is settled by into(), once the new words are spoken."""
    sec=int(want["sec"]); place={s["id"]:i for i,s in enumerate(ctx["scenes"])}; kept=[]; last=None; was=spans(ctx)
    if not 3<=sec<=600: raise ValueError("unknown length")
    for x in want["scenes"]:
        i=place.pop(x["id"]); s=dict(ctx["scenes"][i])
        if "narration" in x and not said_for_good(ctx,s): s["narration"]=str(x["narration"]).strip()[:1000]
        s["continues"]=bool(s["continues"] and i and last==i-1); last=i; kept.append(s)
    if not kept: raise ValueError("no scene")
    edit(ctx,{"scenes":kept}); st=ctx["settings"]; st["card_sec"]=min(st["card_sec"],max(1,sec//5)); carry(ctx,was); ctx["into"]=sec; return ctx
def shares(ctx, said, sec):
    """How long each scene is seen in a film of sec seconds: what it needs for its words, and its part of what is left."""
    long=[length(take(ctx,s)) for s in ctx["scenes"]]; need=[least(ctx,i,x) for i,x in enumerate(said)]
    more=sum(long)-sum(need); k=max(0,min(1,(sec-titles.card_sec(ctx["settings"])-sum(need))/more)) if more>0 else 0
    return [n+(l-n)*k for l,n in zip(long,need)]
def into(j, ctx):
    """Trim the takes so that the film is ctx["into"] seconds long. Only once: after that it is a film like any other."""
    st=ctx["settings"]; voices=lambda: [sec for _,sec in narrations(j,ctx,ctx["scenes"])]; said=voices(); long=shares(ctx,said,ctx["into"])
    over=sum(long)+titles.card_sec(st)-ctx["into"]
    if over>.05 and sum(said)>over and not any(mouth(ctx,s) for s in ctx["scenes"]):  # the voice took longer than expected: it speaks a little faster
        st["speed"]=min(1.5,round(st["speed"]*min(1.2,sum(said)/(sum(said)-over))+.005,2)); long=shares(ctx,voices(),ctx["into"])
    was=spans(ctx); cut=False
    for s,sec in zip(ctx["scenes"],long):
        t=take(ctx,s); a,b=ends(t); off=length(t)-sec
        if cut: s["continues"]=False  # it went on from a picture that is not seen any more
        if cut:=off>.02: trim(t,(a,b+off))
    carry(ctx,was); ctx.pop("into"); save(ctx)

def lay(j, ctx):
    """How the film lies in time: its takes, how long each scene lasts in it, the scenes' [(narration, seconds)], and when each of these starts in its scene with the seconds of it that a trim takes away."""
    takes=[take(ctx,s) for s in ctx["scenes"]]; secs=[length(t)-(1/ctx["settings"]["fps"] if i else 0) for i,t in enumerate(takes)]  # join drops the shared first frame
    voices=narrations(j,ctx,ctx["scenes"]); j["scene"]=None
    return takes,secs,voices,[placed(t,sec,d,bool(m)) for (m,_),t,d,(_,sec) in zip(mixes(ctx),takes,secs,voices)]
def even(j, ctx, takes):
    """What the red, green and blue of each take are multiplied with, so that the scenes match."""
    by=ctx["settings"]["match"] and ctx["settings"]["match_by"]
    if not by or len(takes)<2: return [(1,1,1)]*len(takes)
    j["step"]="Matching the colours"; long=[length(t) for t in takes]
    return grade.gains([grade.measure(OUTDIR/t["clip"],ends(t)[0],d) for t,d in zip(takes,long)], long, *alike(ctx), by/100, [grade.levels(OUTDIR/t["clip"],ends(t)[0],d) for t,d in zip(takes,long)] if ctx["settings"]["match_tone"] and finish.ON else None)
def enlarge(j, ctx, takes):
    """The clips the film is joined from: the takes, or in a larger film the takes made once more from the user's own files or drawn again with more detail."""
    if not (tall:=lines(ctx)): return [OUTDIR/t["clip"] for t in takes]
    w,h=P.larger(*frame_size(ctx),tall)
    for n,t in enumerate(takes,1):
        if (dst:=large(ctx,t)).is_file(): continue
        P.check_stop(); step=f"{'Fine detail' if redraws(ctx,t) else 'Enlarging'}, scene {n}"; j["step"]=step; part=dst.with_name(dst.stem+"_part.mp4"); fps=t.get("fps",32); src=original(t)
        if redraws(ctx,t): P.detail(OUTDIR/t["clip"],part,fps,lambda more:j.__setitem__("step",step+(f", {more}" if more else "")))
        elif src and t.get("photo"): P.photo(OUTDIR/src,part,w,h,t["sec"]-1/fps,fps,t["move"],t.get("blur",False))
        else: P.own_clip(OUTDIR/(src or t["clip"]),w,h,part,t["sec"],fps,*((t.get("speed",1),t.get("blur",False),t.get("aim",(.5,.5))) if src else ()))
        os.replace(part,dst); save(ctx)  # save: the time that is left counts from it
    return [large(ctx,t) for t in takes]
def join(ctx, takes, clips, gains, out, last=False):
    """clips: the pictures of the takes, whole; what is trimmed off is left out here. last: no text and no larger size comes after it."""
    st=ctx["settings"]; return P.concat_clips(clips, out, st["fps"], [TRANSITIONS.get(m,"") for m,_ in mixes(ctx)], st["fade"], titles.card_sec(st), [ends(t) for t in takes], gains, [sec for _,sec in mixes(ctx)], st["finish"], last, [s.get("closer",0) for s in ctx["scenes"]])
def tracks(ctx, takes, secs, voices, starts, dur, out):
    """The voice and the effects of the whole film, each as one wav or None. out: name -> file."""
    back=(None,-sum(secs)); loud=[s["vol"]/100 for s in ctx["scenes"]]
    laid=lambda talk: [back]+[y for x in ctx.get("sounds",[]) if x["talk"]==talk for y in ((None,x["at"]),(OUTDIR/x["wav"],x["len"],x["from"],x["vol"]/100,any(ramps(x)) and tuple((max(SOFT/4,sec),"tri") for sec in ramps(x))),(None,-x["at"]-x["len"]))]
    def scenes(found, level=1):
        """found: of each scene its sound, the second of it at which the scene begins and the seconds left of it after the scene, or None. What goes on
        crosses over, one recording that runs on is not heard to change, the old sound dies away under a transition, and at a cut both only stay clear of a click."""
        came=(SOFT,"tri")
        for i,(x,d) in enumerate(zip(found,secs)):
            on=0; how="tri"; now,came=came,(SOFT,"tri"); y=found[i+1] if i+1<len(secs) else None
            if not x: yield None,d; continue
            if y and y[0]==x[0] and abs(x[1]+d-y[1])<=1/ctx["settings"]["fps"]+.001: on=SOFT; came=(on,how)
            elif y and y[0]==x[0] and not mixes(ctx)[i+1][1] and x[2]>JUMP: on=JUMP; how="qsin"; came=(on,how)  # something was cut out of one recording: what is behind the voice must not stop for a moment
            elif i+1<len(secs) and (sec:=mixes(ctx)[i+1][1]): on=max(0,min(sec,secs[i+1],x[2]))
            elif i+1<len(secs) and goes_on(ctx,i+1) and found is not says and (sec:=min(CROSS,d/2,secs[i+1]/2,x[2]))>SOFT: on=sec; how="qsin"; came=(on,how)
            yield OUTDIR/x[0],d+on,x[1],loud[i]*level,(now,(on or SOFT,how)); yield None,-on
    late=[(1/ctx["settings"]["fps"]) if i else 0 for i in range(len(takes))]  # the join leaves out the first picture of a clip, so its sound begins there too
    own=lambda x,t,o: x and (x,ends(t)[0]+o,ends(t)[1]); says=[own(speech(t,s),t,o) for s,t,o in zip(ctx["scenes"],takes,late)]
    voice=P.build_track([x for (wav,_),d,(at,skip) in zip(voices,secs,starts) for x in ((None,at),(wav,d-at,skip))]+[back,*scenes(says)]+laid(True), dur, out("voice.wav"))  # back to the start: both may speak in one scene
    made=recordings(ctx) if ctx["settings"]["sfx"] else [None]*len(takes)
    heard_in=[not speech(t,s) and own(clip_sound(t,s),t,o) or x and (x[0]["wav"],x[1],x[0]["sec"]-x[1]-d) for s,t,x,d,o in zip(ctx["scenes"],takes,made,secs,late)]
    # each place has one recording that runs on: where the film comes back to it, it goes on from where it stopped
    places=[air(ctx,s) for s in ctx["scenes"]]; under=[None]*len(takes); long={}
    for i,(x,d) in enumerate(zip(places,secs)):
        if x: under[i]=[x["wav"],long.get(x["wav"],0),0]; long[x["wav"]]=long.get(x["wav"],0)+d
    more=max([CROSS,*(sec for _,sec in mixes(ctx))]); files={}
    for n,(wav,d) in enumerate(long.items()): files[wav]=out(f"air{n}.wav"); P.ff("-stream_loop","-1","-i",OUTDIR/wav,"-t",f"{d+more:.3f}",files[wav])
    under=[x and (files[x[0]],x[1],long[x[0]]+more-x[1]-d) for x,d in zip(under,secs)]
    return voice, P.build_track([*scenes(heard_in),*([back,*scenes(under,AIR)] if files else []),*laid(False)], dur, out("sfx.wav"))

def mix(j, ctx):
    """Stitch the takes in the film and master narration, effects and music. Sound that still fits is reused."""
    fid=ctx["fid"]; st=ctx["settings"]; tmp=[]; j["scene"]=None; j["eta"]=0
    def out(name): tmp.append(OUTDIR/f"{fid}_{name}"); return tmp[-1]
    if ctx.get("into"): into(j,ctx)
    takes,secs,voices,starts=lay(j,ctx); music=None; gains=even(j,ctx,takes)
    clips=enlarge(j,ctx,takes); short=LARGE.get(st["upscale"],0); text=titles.key(st,logo(ctx),written(ctx)); grows=short and min(P.ff_size(clips[0]))!=short
    j["step"]="Joining the scenes"; silent=join(ctx, takes, clips, gains, out("silent.mp4"), last=not (text or grows)); dur=P.ff_dur(silent)
    lines=[(i,*x) for i,(s,(_,sec)) in enumerate(zip(ctx["scenes"],voices)) if sec for x in uttered(s)]; lang=st["captions"] and st["captions_lang"] or st["lang"]; aloud=[x[-1] for x in lines]
    if lang!=st["lang"]: lines=[(*x,text) for (*x,_),text in zip(lines,translated(j,ctx,aloud,lang))]; j["step"]="Joining the scenes"
    # shortcut: the captions of a line that a trim cuts off show all its words in the time that is left; cut them too when lines get word times
    said=[]; spoke=[]
    for (i,a,sec,text),own in zip(lines,aloud):  # a: when the line begins in the scene's recording
        b,e=P.voiced(voices[i][0],a,sec); a,sec=b,e-b  # the words come with the voice, not with the silence before it
        at,skip=starts[i]; at+=max(0,a-skip); sec-=max(0,skip-a)
        if ends(takes[i])!=[0,0]: sec=min(sec,secs[i]-at)
        if text and sec>0: said.append((round(sum(secs[:i])+at,3),round(sec,3),text)); spoke.append(own)
    words=[(round(sum(secs[:i]),3),secs[i],*w) for i,w in enumerate(written(ctx)) if w[0]]
    if st["sfx"]: effects(j,ctx)
    voice,sfx=tracks(ctx,takes,secs,voices,starts,dur,out)
    if st["music"]:
        m=ctx.get("score") or {}
        if m.get("tags")!=music_key(ctx) or m["sec"]<dur-1 or not (OUTDIR/m["wav"]).is_file(): m=compose(j,ctx,dur)
        music=OUTDIR/m["wav"]
    P.check_stop(); j["step"]="Mixing the sound"; mixed=P.master_mix(silent, voice, music, sfx, out("mixed.mp4"), [st[k]/100 for k in ("vol_voice","vol_music","vol_sfx")], any(map(speech,takes,ctx["scenes"])) or any(x["talk"] for x in ctx.get("sounds",[])))
    final=OUTDIR/f"{fid}_film{uuid.uuid4().hex[:8]}.mp4"  # a new name each time: the browser may still be playing the old file
    pic=logo(ctx); pic=pic and OUTDIR/pic
    if text: j["step"]="Adding the text"; titles.finish(mixed, final, short, st, lang, said, pic, st["fps"], st["fade"], words)
    elif grows: j["step"]=f"Upscaling to {st['upscale']}"; P.upscale_video(mixed, final, short)
    else: shutil.copy(mixed, final)
    old=[ctx.get("file"),*(x["file"] for x in ctx.get("exports",[]))]; ctx["file"]=final.name; ctx["exports"]=[]; ctx["said"]=said; ctx["spoke"]={"lang":st["lang"],"words":spoke}; ctx["words"]=words; ctx["built"]=signature(ctx); save(ctx)
    for f in tmp+[OUTDIR/x for x in old if x]:
        try: f.unlink(missing_ok=True)
        except OSError: pass  # still open in a player; removed with the film
