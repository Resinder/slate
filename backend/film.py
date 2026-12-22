"""Slate Studio — film projects. One JSON manifest per film on disk is the only source of truth: the UI edits it,
a render brings the film up to date with it, and nothing is lost when the server stops.
Every render of a scene is kept as a "take"; the scene's `take` index says which one is in the film."""
import json, os, re, shutil, threading, time, uuid
from pathlib import Path
import planner, reviewer
import pipeline as P
from config import *

DEFAULTS = {"fmt":"YouTube 16:9 (832×480)","cw":832,"ch":480,"imgmodel":"auto","lora":"","lora_weight":0.8,"upscale":"None","lang":"en",
    "narrate":True,"voice":"","music":True,"musicstyle":"","remix":0.0,"sfx":False,
    "qc_check":True,"autofix":True,"qc_threshold":QC_REGEN_THRESHOLD,"qc_retries":1}
RATE = 3.2   # seconds per megapixel-frame (measured on an RTX 5070 Ti); replaced by the last real render
lock = threading.RLock()  # hold it around load -> change -> save

# ---------------- manifest ----------------
def manifest(fid):
    if not re.fullmatch("[0-9a-f]{12}", fid): raise ValueError("bad film id")
    return OUTDIR/f"{fid}.job.json"

def save(ctx):
    p=manifest(ctx["fid"]); tmp=p.with_suffix(".tmp")
    with lock:
        tmp.write_text(json.dumps(ctx), encoding="utf-8")
        for n in range(5):  # Windows: an antivirus or indexer may hold the file for a moment
            try: os.replace(tmp,p); return
            except PermissionError:
                if n==4: raise
                time.sleep(0.2)

def load(fid):
    """The film's manifest, or None if there is no such film."""
    with lock:
        p=manifest(fid)
        if not p.is_file(): return None
        ctx=json.loads(p.read_text(encoding="utf-8"))
        if "settings" not in ctx: ctx=migrate(ctx); save(ctx)
        return ctx

def all_films():
    for p in sorted(OUTDIR.glob("*.job.json"), key=lambda x:x.stat().st_mtime, reverse=True):
        try: yield load(p.name[:12])
        except Exception as e: print("unreadable film:", p.name, repr(e)[:200])

def new_scene(sid=None, **fields):
    return {"id":sid or uuid.uuid4().hex[:6], **planner.normalize_scene({}), **fields,
            "takes":[], "take":None, "stale":False, "image":None, "own":False}

def create(synopsis, mode, cta, settings, plan):
    ctx={"fid":uuid.uuid4().hex[:12],"title":plan.get("title") or synopsis[:60] or "Untitled","synopsis":synopsis,"mode":mode,"cta":cta,
         "style":plan.get("style",""),"settings":dict(DEFAULTS),"scenes":[new_scene(**s) for s in plan["scenes"]]}
    return edit(ctx, {"settings":settings})

def migrate(old):
    """Manifests from before film projects: keep the film, and bring back takes that only existed as files."""
    fid=old["fid"]; styles=[]; scenes=[]
    fmt=next((k for k,v in FORMATS.items() if v==(old["w"],old["h"])),"Custom")
    for i,s in enumerate(old["scenes"]):
        head,_,tail=s["prompt"].partition(s["visual"]); styles.append(head.strip(" ,"))
        sc=new_scene(visual=s["visual"], seconds=int(s.get("planned_sec") or 5), narration=s.get("narration",""), continues=i>0,
                     motion=next((k for k,v in MOTION_EN.items() if v and v==tail.strip(" ,")),"static"))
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
    ctx={"fid":fid,"title":old["synopsis"][:60],"synopsis":old["synopsis"],"mode":"film","cta":"","style":styles[0] if styles else "",
         "settings":{**DEFAULTS,"fmt":fmt,"cw":old["w"],"ch":old["h"],"imgmodel":old.get("mdl","auto"),"musicstyle":old.get("music_prompt",""),**keep},"scenes":scenes}
    f=OUTDIR/f"{fid}.mp4"
    if f.is_file():
        ctx["file"]=f.name  # a scene redone after the last mix never reached the film: then it is out of date
        newest=max(((OUTDIR/s["takes"][s["take"]]["clip"]).stat().st_mtime for s in scenes if s["take"] is not None), default=0)
        ctx["built"]=signature(ctx) if newest<=f.stat().st_mtime else None
    return ctx

def edit(ctx, e):
    """Apply an edit from the UI. Scenes come as the full list, matched by id: that covers edit, add, remove and reorder."""
    st=ctx["settings"]; style=ctx["style"]; size=frame_size(ctx)
    for k in ("title","style","synopsis"):
        if k in e: ctx[k]=str(e[k]).strip()[:4000]
    for k,v in (e.get("settings") or {}).items():
        if k in DEFAULTS: st[k]=type(DEFAULTS[k])(v)
    st["remix"]=max(0.0,min(0.9,st.get("remix",0.0))); st["lora_weight"]=max(0.1,min(1.5,st.get("lora_weight",0.8)))
    for k in ("song","narrator"):
        if e.get(k) is False: ctx.pop(k,None)
    st["qc_threshold"]=max(0,min(100,st["qc_threshold"])); st["qc_retries"]=max(1,min(QC_MAX_RETRIES,st["qc_retries"]))
    if "scenes" in e:
        old={s["id"]:s for s in ctx.get("removed",[])+ctx["scenes"]}; used=set(); scenes=[]
        for x in e["scenes"]:
            sid=str(x.get("id","")); sid=sid if re.fullmatch("[0-9a-f]{6}",sid) and sid not in used else uuid.uuid4().hex[:6]
            used.add(sid); s=old.pop(sid,None) or new_scene(sid)
            was=(s["visual"],s["motion"],s["seconds"]); s.update(planner.normalize_scene(x))
            if was!=(s["visual"],s["motion"],s["seconds"]): s["stale"]=s["stale"] or bool(s["takes"]) and not own_take(s)
            if was[0]!=s["visual"] and not s["own"]: s["image"]=None
            t=x.get("take")
            if t!=s["take"] and isinstance(t,int) and 0<=t<len(s["takes"]):
                s["take"]=t; s["stale"]=False
                if not s["own"]: s["image"]=s["takes"][t]["image"]
            if x.get("keep"): s["stale"]=False
            if x.get("own") is False and s["own"]: s["own"]=False; s["image"]=None
            if x.get("recording") is False and recording(s): s.pop("narr")
            if "mute" in x: s["mute"]=bool(x["mute"])
            scenes.append(s)
        ctx["scenes"]=scenes; ctx["removed"]=list(old.values())  # kept, so undo brings a scene back with its takes
    for s in ctx["scenes"]:
        if style!=ctx["style"]: s["stale"]=s["stale"] or bool(s["takes"]) and not own_take(s)
        if (style!=ctx["style"] or size!=frame_size(ctx)) and not s["own"]: s["image"]=None
    return ctx

# ---------------- what is current, what is missing ----------------
def frame_size(ctx): st=ctx["settings"]; return list(P.resolve_fmt(st["fmt"],st["cw"],st["ch"]))
def take(ctx, s):
    """The take that is in the film, or None when the scene still has to be rendered (in this format)."""
    t=s["takes"][s["take"]] if s["take"] is not None else None
    return t if t and t["size"]==frame_size(ctx) and (OUTDIR/t["clip"]).is_file() else None
def own_take(s):
    """The scene shows the user's own video: a description or look does not change it, and it is never redone by itself."""
    return s["take"] is not None and bool(s["takes"][s["take"]].get("source"))
def recording(s):
    """The user's own narration recording of this scene, or None."""
    n=s.get("narr"); return n if n and n.get("own") and (OUTDIR/n["wav"]).is_file() else None
def clip_sound(t, s): return t.get("sound") if t and not s.get("mute") else None
def voice_key(ctx): return ctx["settings"]["voice"] or (ctx.get("narrator") or {}).get("wav","")
def prev_clip(ctx, i):
    t=take(ctx, ctx["scenes"][i-1]) if i else None
    return t and t["clip"]
def prompt(ctx, s):
    return ", ".join(x for x in (ctx["style"].rstrip(" .,"), s["visual"].rstrip(" .,"), MOTION_EN.get(s["motion"],"")) if x)
def music_prompt(ctx):
    return ctx["settings"]["musicstyle"] or ", ".join(dict.fromkeys(s["music_mood"] for s in ctx["scenes"] if s["music_mood"])) or ctx["synopsis"] or "cinematic"
def music_key(ctx):
    """What the film's music is made from."""
    song=ctx.get("song"); change=ctx["settings"].get("remix",0)
    return f"{song['wav']}|{change}|{music_prompt(ctx) if change else ''}" if song else music_prompt(ctx)
def signature(ctx):
    """Everything the finished file depends on; differs from ctx['built'] -> the file is out of date."""
    st=ctx["settings"]; nar=st["narrate"]
    def scene(s): t=take(ctx,s) or {}; return [t.get("clip"), (recording(s) or {"wav":s["narration"]})["wav"] if nar else ""]+(["mute"] if t.get("sound") and s.get("mute") else [])
    return [[scene(s) for s in ctx["scenes"]],
            [st["lang"],voice_key(ctx)] if nar else None, music_key(ctx) if st["music"] else None, st["sfx"], st["upscale"]]
def cost(ctx, s): w,h=frame_size(ctx); return s["seconds"]*16*w*h/1e6*RATE
def to_render(ctx, s): return s["stale"] or not take(ctx,s) and not own_take(s)
def narr_key(ctx, s): return [s["narration"],ctx["settings"]["lang"],voice_key(ctx)]
def estimate(ctx):
    """Seconds until the film is finished. Animating is calculated; the short steps are typical times on an RTX 5070 Ti.
    shortcut: a weak scene that has to be redone comes on top, because nobody knows that before."""
    st=ctx["settings"]; sec=0
    for i,s in enumerate(ctx["scenes"]):
        t=take(ctx,s); new=to_render(ctx,s)
        if new: sec+=cost(ctx,s)
        if new and not s["image"] and not (i and s["continues"]): sec+=13+6*(st["qc_check"] and st["autofix"])
        if st["narrate"] and s["narration"] and not recording(s) and (s.get("narr") or {}).get("key")!=narr_key(ctx,s): sec+=11
        if st["qc_check"] and (new and s["visual"] or unchecked(ctx,s)): sec+=7
        if st["sfx"] and (new or not clip_sound(t,s) and (s.get("sfx") or {}).get("clip")!=t["clip"]): sec+=12
    if st["music"] and (ctx.get("score") or {}).get("tags")!=music_key(ctx): sec+=15
    return sec

def view(ctx, job=None):
    """What the UI shows. The status is derived, never stored, so it cannot be wrong after a crash."""
    scenes=[]
    for i,s in enumerate(ctx["scenes"]):
        t=take(ctx,s)
        scenes.append({**{k:v for k,v in s.items() if k not in ("narr","sfx")}, "recording":(recording(s) or {}).get("own"),
            "state":"new" if not t else "stale" if s["stale"] else "ok",
            "broken":bool(s["continues"] and t and not t.get("source") and i and t["follows"]!=prev_clip(ctx,i))})
    states=[s["state"] for s in scenes]; f=ctx.get("file"); f=f if f and (OUTDIR/f).is_file() else None
    status=("running" if job else "done" if f and set(states)<={"ok"} and ctx.get("built")==signature(ctx)
            else "changed" if f else "partial" if set(states)-{"new"} else "draft")
    return {**{k:ctx.get(k) for k in ("fid","title","synopsis","mode","cta","style","settings","error")},**{k:(ctx.get(k) or {}).get("name") for k in ("song","narrator")},"file":f,"status":status,
            "size":frame_size(ctx),"estimate":round(estimate(ctx)),"scenes":scenes,
            "job":job and {"what":job.get("what"),"step":job["step"],"scene":job.get("scene"),"eta":left(ctx,job)}}
def left(ctx, job):
    """Seconds until the job is done. A film is saved after every step, so what is missing and the time of the last save tell it."""
    if job.get("what")!="film": return max(0,round(job.get("eta",0)-time.time()))
    return max(0,round(estimate(ctx)-(time.time()-manifest(ctx["fid"]).stat().st_mtime)))

def card(ctx, job=None):
    v=view(ctx,job); pics=[(s["takes"][s["take"]]["thumb"] if s["take"] is not None else s["image"]) for s in v["scenes"]]
    return {"fid":v["fid"],"title":v["title"],"status":v["status"],"mode":v["mode"],"file":v["file"],"size":v["size"],
            "thumb":next(filter(None,pics),None),"scenes":len(pics),"done":sum(s["state"]=="ok" for s in v["scenes"]),
            "seconds":round(sum(s["takes"][s["take"]]["sec"] if s["take"] is not None else s["seconds"] for s in v["scenes"])),
            "mtime":manifest(v["fid"]).stat().st_mtime}

# ---------------- the user's own pictures, videos, music and voice ----------------
def prepare(ctx, use, raw, name):
    """Turn an uploaded file into what the film needs; slow, so it runs before attach() and without the lock.
    use: picture (or video; for a scene), recording (a scene's narration), music, voice (a sample of the narrator)."""
    fid=ctx["fid"]; tag=f"{fid}_{uuid.uuid4().hex[:6]}"; name=(name or "your file")[:120]; kind,sound=P.probe(raw)
    if use!="picture":
        if not sound: raise ValueError("There is no sound in this file.")
        wav=P.own_sound(raw, OUTDIR/f"{tag}_{use}.wav", 60 if use=="voice" else None)
        return {"wav":wav.name,"name":name,"sec":P.ff_dur(wav)}
    if kind=="image": return {"image":P.own_photo(raw, OUTDIR/f"{tag}.png").name}
    if kind!="video": raise ValueError("There is no picture in this file.")
    snd=P.own_sound(raw, OUTDIR/f"{tag}_sound.wav") if sound else None
    t={"source":f"{tag}_source","sound":snd and snd.name,"follows":None,"qc":None}
    fit(ctx,t,raw); t["length"]=t["sec"]; first=P.frame_at(OUTDIR/t["clip"], 0, OUTDIR/f"{tag}.png"); t["image"]=first.name
    os.replace(raw, OUTDIR/t["source"])  # kept: another film format is cut from the original again
    return {"image":first.name,"take":t}

def fit(ctx, t, src, sec=0):
    """(Re)make the clip of an uploaded video in the film's format, at least sec long."""
    w,h=frame_size(ctx); name=f"{ctx['fid']}_{uuid.uuid4().hex[:6]}_own"
    clip=P.own_clip(src, w, h, OUTDIR/f"{name}.mp4", sec); d=P.ff_dur(clip)
    old=t.get("clip"); t.update(clip=clip.name, thumb=P.frame_at(clip, d/2, OUTDIR/f"{name}.jpg").name, size=[w,h], sec=d)
    for s in ctx["scenes"]:  # the same picture under a new name: what continues it still does
        for x in s["takes"]:
            if old and x["follows"]==old: x["follows"]=clip.name

def attach(ctx, use, sid, new):
    """Put a prepared upload in the film. A picture or video without a scene goes to the first empty scene, or a new one."""
    if use=="music": ctx["song"]=new; ctx["settings"]["music"]=True; return
    if use=="voice": ctx["narrator"]=new; ctx["settings"]["voice"]=""; return
    s=next((s for s in ctx["scenes"] if (s["id"]==sid if sid else not (s["visual"] or s["image"] or s["takes"]))),None)
    if not s:
        if sid or use=="recording": raise KeyError(sid)
        s=new_scene(); ctx["scenes"].append(s)
    if use=="recording": s["narr"]={"own":new["name"],"key":None,"wav":new["wav"],"sec":new["sec"]}; ctx["settings"]["narrate"]=True; return
    s["image"]=new["image"]; s["own"]=True; image_changed(s)
    if "take" in new: s["takes"].append(new["take"]); s["take"]=len(s["takes"])-1; s["stale"]=False

# ---------------- rendering (j = the job the UI follows: step, scene, eta) ----------------
def _retry(fn, n=2):
    for a in range(n):
        try: return fn()
        except Exception as e:
            if a==n-1: raise
            print("retrying after:", repr(e)[:300]); time.sleep(2)

def narration(j, ctx, s):
    """(wav, seconds) of a scene's narration, made once per text, language and voice; (None, 0) if it has none."""
    st=ctx["settings"]; n=recording(s)
    if not st["narrate"] or not (n or s["narration"]): return None,0
    if n: return OUTDIR/n["wav"], n["sec"]
    key=narr_key(ctx,s); n=s.get("narr"); sample=ctx.get("narrator")
    if not n or n["key"]!=key or not (OUTDIR/n["wav"]).is_file():
        P.check_stop(); j["step"]="Recording narration"
        # no voice chosen: speak like the user's sample, or keep the narrator of the film's first recording
        like=None if st["voice"] else (OUTDIR/sample["wav"],"") if sample else next(((OUTDIR/x["wav"],x["key"][0]) for x in (y.get("narr") for y in ctx["scenes"])
            if x and not x.get("own") and x["key"][1:]==key[1:] and (OUTDIR/x["wav"]).is_file()),None)
        wav=OUTDIR/f"{ctx['fid']}_{s['id']}_voice.wav"; os.replace(_retry(lambda: P.g_voice(s["narration"],st["lang"],st["voice"],like)), wav)
        n=s["narr"]={"key":key,"wav":wav.name,"sec":P.ff_dur(wav)}; save(ctx)
    return OUTDIR/n["wav"], n["sec"]

def narrations(j, ctx, scenes):
    """narration() of several scenes; the voice engine leaves the memory once they are recorded."""
    old=[s.get("narr") for s in scenes]; out=[]
    for s in scenes: j["scene"]=s["id"]; out.append(narration(j,ctx,s))
    if any(s.get("narr") is not o for s,o in zip(scenes,old)): P.release("voice")
    return out

def look(j, ctx, s, name, step, more=False):
    """The checker's verdict on a picture of this scene, or None. more: other pictures follow it."""
    P.check_stop(); j["scene"]=s["id"]; j["step"]=step; P.release("comfy")
    return reviewer.verify_scene(str(OUTDIR/name), s["visual"], s["narration"], more)

def stills(j, ctx, scenes, vet=False):
    """Give each of these scenes a start image: the user's own, the one already made, or a new one.
    vet: check the new ones and redraw the weak, because drawing takes seconds and animating takes minutes.
    All are drawn before any is checked: loading the two models in turn takes longer than using them."""
    st=ctx["settings"]; new=[s for s in scenes if not (s["image"] and (OUTDIR/s["image"]).is_file())]; score={}
    for s in new: s["image"]=draw(j,ctx,s); s["own"]=False; save(ctx)
    if not (vet and st["qc_check"] and st["autofix"]): return
    new=[s for s in new if s["visual"]]; pics=[s["image"] for s in new]
    for n in range(1+st["qc_retries"]):
        if n:
            try: pics=[draw(j,ctx,s) for s in new]
            except Exception as e: print("redraw:", repr(e)[:300]); return  # the first pictures are still there
        for s,name in zip(new,pics):
            q=look(j,ctx,s,name,"Checking the picture before animating it",more=s is not new[-1]); m=q["match"] if q else -1 if n else 100
            drop=name
            if not n or m>score[s["id"]]: drop=s["image"]; s["image"]=name; score[s["id"]]=m; save(ctx)
            if drop!=s["image"]: (OUTDIR/drop).unlink(missing_ok=True)
        new=[s for s in new if score[s["id"]]<st["qc_threshold"]]

def draw(j, ctx, s):
    """Draw a new start image for the scene; returns its file name."""
    P.check_stop(); j["scene"]=s["id"]
    st=ctx["settings"]; mdl=st["imgmodel"]; lora=st.get("lora",""); fits=P.image_models(lora) if lora or not ctx.get("auto_model") else [ctx["auto_model"]]
    if mdl=="auto":
        if ctx.get("auto_model") not in fits:
            j["step"]="Choosing an image model"; P.release("comfy"); ctx["auto_model"]=planner.pick_model(ctx["style"] or ctx["synopsis"], fits)
        mdl=ctx["auto_model"]
    elif lora and mdl not in fits: raise RuntimeError(f"The style add-on “{lora}” does not work with the picture model “{mdl}”. Set the picture model to Auto, or choose another add-on.")
    j["step"]="Drawing the first image"
    src=COMFY_IN/_retry(lambda: P.swarm_first_frame(prompt(ctx,s), mdl, *frame_size(ctx), f"{ctx['fid']}{s['id']}", lora, st.get("lora_weight",0.8)))
    img=OUTDIR/f"{ctx['fid']}_{s['id']}_{uuid.uuid4().hex[:6]}{src.suffix}"; shutil.copy(src,img)
    return img.name

def image_changed(s):
    """The scene has a new start image: it no longer continues the previous scene, and its take is out of date."""
    s["continues"]=False; s["stale"]=bool(s["takes"])

def new_take(j, ctx, i, chain=True):
    """Render scene i once more and put that take in the film. It starts from the previous scene's last frame
    when the scene continues it, else from the scene's own start image."""
    global RATE
    s=ctx["scenes"][i]; n=len(s["takes"]); w,h=frame_size(ctx); name=f"{ctx['fid']}_{s['id']}_t{n}"; follows=image=None
    j["scene"]=s["id"]; j["eta"]=time.time()+cost(ctx,s)+sum(cost(ctx,x) for x in j.get("rest",[]) if x is not s)
    [(_,wsec)]=narrations(j,ctx,[s])
    frames=max(s["seconds"]*16+1, int((wsec+0.5)*16)+2)  # the picture must cover the narration
    if chain and s["continues"] and prev_clip(ctx,i):
        follows=prev_clip(ctx,i); start=P.last_frame_to_input(OUTDIR/follows, name)
    else: stills(j,ctx,[s],vet=True); image=s["image"]; start=P.to_input(OUTDIR/image, name)
    t0=time.time(); step=lambda part: j.__setitem__("step","Animating"+(f", {part}" if part else ""))
    clip=_retry(lambda: P.render_one_scene(prompt(ctx,s), frames, start, w, h, name, step))
    RATE=(time.time()-t0)/(frames*w*h/1e6); sec=P.ff_dur(clip); thumb=P.frame_at(clip, sec/2, OUTDIR/f"{name}.jpg")
    s["takes"].append({"clip":clip.name,"thumb":thumb.name,"image":image,"follows":follows,"size":[w,h],"sec":sec,"qc":None})
    s["take"]=n; s["stale"]=False; save(ctx)

def unchecked(ctx, s):
    t=take(ctx,s); return ctx["settings"]["qc_check"] and t and not t["qc"] and not t.get("source") and s["visual"]

def check(j, ctx, i, fix, more=False):
    """QC a scene's take unless that is done; with fix, redo a low score from a new image and keep the best take."""
    s=ctx["scenes"][i]; t=take(ctx,s); st=ctx["settings"]
    if not unchecked(ctx,s): return
    def verdict(t, more=False): t["qc"]=look(j,ctx,s,t["thumb"],"Checking the picture against the script",more); save(ctx); return t["qc"]
    q=verdict(t,more)
    if not (q and fix and st["autofix"]) or q["match"]>=st["qc_threshold"]: return
    if more: reviewer.unload()
    first=s["take"]
    def attempt(n):
        if not s["own"]: s["image"]=None
        new_take(j,ctx,i,chain=False)
        return s["take"], verdict(s["takes"][s["take"]])
    try: reviewer.improve(q, st["qc_threshold"], st["qc_retries"], attempt)
    finally:  # also when the user stops it half-way: the film keeps the best take, not the last one
        s["take"]=max(range(first,len(s["takes"])), key=lambda k:(s["takes"][k]["qc"] or {"match":-1})["match"])
        if not s["own"]: s["image"]=s["takes"][s["take"]]["image"]
        if s["take"]!=first: s["continues"]=False  # it has a first image of its own now
        save(ctx)

def render(j, ctx, what="film", sid=None):
    """film: render what is missing or edited, check, mix. take (new image) / animate (same image) / image: one scene.
    rest: this scene and those that continue its shot. stills: preview images."""
    scenes=ctx["scenes"]
    if what=="film":  # each kind of work for all scenes at once, as far as the scenes allow: every change of engine reloads gigabytes
        said=narrations(j,ctx,scenes)
        stills(j,ctx,[s for i,s in enumerate(scenes) if not (i and s["continues"]) and (to_render(ctx,s) or not own_take(s) and said[i][1]>take(ctx,s)["sec"])],vet=True)
        for i,s in enumerate(scenes):
            t=take(ctx,s)
            if own_take(s) and not s["stale"]:  # another format, or narration that is longer than the video
                own=s["takes"][s["take"]]; sec=narration(j,ctx,s)[1]; sec=sec+0.5 if sec>own["length"] else own["length"]
                if not t or abs(sec-t["sec"])>0.1: j["scene"]=s["id"]; j["step"]="Fitting your video"; P.check_stop(); fit(ctx,own,OUTDIR/own["source"],sec); save(ctx)
            elif not t or s["stale"] or narration(j,ctx,s)[1]>t["sec"]: new_take(j,ctx,i)
            if i+1<len(scenes) and scenes[i+1]["continues"]: check(j,ctx,i,fix=True)  # settle it before the next one starts from it
        todo=[i for i,s in enumerate(scenes) if unchecked(ctx,s)]
        for i in todo: check(j,ctx,i,fix=True,more=i!=todo[-1])
    elif what=="stills":
        stills(j,ctx,[s for i,s in enumerate(scenes) if not take(ctx,s) and not (i and s["continues"])]); return
    else:
        i=next(k for k,s in enumerate(scenes) if s["id"]==sid); s=scenes[i]; j["scene"]=sid
        if what=="image": s["image"]=None; stills(j,ctx,[s]); image_changed(s); save(ctx); return
        if what=="take" and not s["own"]: s["image"]=None
        end=i+1
        while what=="rest" and end<len(scenes) and scenes[end]["continues"]: end+=1
        for k in range(i,end): j["rest"]=scenes[k:end]; new_take(j,ctx,k); check(j,ctx,k,fix=False)
        if not ctx.get("file") or not all(take(ctx,x) for x in scenes): return  # no film yet to put it in
    mix(j,ctx)

def mix(j, ctx):
    """Stitch the takes in the film and master narration, effects and music. Sound that still fits is reused."""
    fid=ctx["fid"]; st=ctx["settings"]; tmp=[]; j["scene"]=None; j["eta"]=0
    takes=[take(ctx,s) for s in ctx["scenes"]]; clips=[OUTDIR/t["clip"] for t in takes]
    secs=[t["sec"]-(1/32 if i else 0) for i,t in enumerate(takes)]  # concat drops the shared first frame
    def out(name): tmp.append(OUTDIR/f"{fid}_{name}"); return tmp[-1]
    voices=[wav for wav,_ in narrations(j,ctx,ctx["scenes"])]; j["scene"]=None
    j["step"]="Joining the scenes"; silent=P.concat_clips(clips, out("silent.mp4")); dur=P.ff_dur(silent)
    voice=P.build_track(list(zip(voices,secs)), dur, out("voice.wav")); music=None
    if st["sfx"]:
        for s,t in zip(ctx["scenes"],takes):
            if clip_sound(t,s): continue  # the user's video brings its own
            if (s.get("sfx") or {}).get("clip")!=t["clip"] or not (OUTDIR/s["sfx"]["wav"]).is_file():
                j["scene"]=s["id"]; j["step"]="Making sound effects"
                src=P.g_sfx(OUTDIR/t["clip"], s["visual"], t["sec"]); dst=OUTDIR/f"{fid}_{s['id']}_sfx{src.suffix}"; shutil.copy(src,dst)
                s["sfx"]={"clip":t["clip"],"wav":dst.name}; save(ctx)
        j["scene"]=None
    sounds=[clip_sound(t,s) or (s["sfx"]["wav"] if st["sfx"] else None) for s,t in zip(ctx["scenes"],takes)]
    sfx=P.build_track([(x and OUTDIR/x,d) for x,d in zip(sounds,secs)], dur, out("sfx.wav"))
    if st["music"]:
        m=ctx.get("score") or {}; tags=music_key(ctx); song=ctx.get("song"); change=st.get("remix",0)
        if m.get("tags")!=tags or m["sec"]<dur-1 or not (OUTDIR/m["wav"]).is_file():
            j["step"]="Composing music" if not song else "Remixing your music" if change else "Fitting your music"
            src=P.own_sound(OUTDIR/song["wav"], out("song.wav"), dur, loop=True) if song else None
            if not song or change: src=P.g_music(music_prompt(ctx), dur, *([src,change] if song else []))
            dst=OUTDIR/f"{fid}_score{src.suffix}"; shutil.copy(src,dst)
            m=ctx["score"]={"tags":tags,"wav":dst.name,"sec":P.ff_dur(dst)}; save(ctx)
        music=OUTDIR/m["wav"]
    P.check_stop(); j["step"]="Mixing the sound"; mixed=P.master_mix(silent, voice, music, sfx, out("mixed.mp4"))
    final=OUTDIR/f"{fid}_film{uuid.uuid4().hex[:8]}.mp4"  # a new name each time: the browser may still be playing the old file
    if st["upscale"]!="None": j["step"]=f"Upscaling to {st['upscale']}"; P.upscale_video(mixed, final, 2160 if st["upscale"]=="4K" else 1080)
    else: shutil.copy(mixed, final)
    old=ctx.get("file"); ctx["file"]=final.name; ctx["built"]=signature(ctx); save(ctx)
    for f in tmp+([OUTDIR/old] if old else []):
        try: f.unlink(missing_ok=True)
        except OSError: pass  # still open in a player; removed with the film
