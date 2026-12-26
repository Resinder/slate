"""Slate Studio — series: a project (projects.py) whose episodes have the same cast. In DATA/series.json, by the name of the project: {cast: [{id: an entry of the library, look, after}],
out: whom the user took out, preset, theme, order: the episodes}. The theme's file is in DATA/series/. A series stays when no episode is left.
Whoever is in an episode belongs to the series by itself. How somebody looks now is what they wore in the last scene that shows them; look is what the user said instead, after that episode; without after it is only what was so when the episodes were last seen."""
import json, os, re, shutil, threading, time, uuid
import config, film, library, presets, projects

THEME = r"[0-9a-f]{8}\.(wav|mp3|flac|ogg|m4a|opus)"  # sounds only: a backup may come from a stranger, and a browser would run a page
MOST = 200  # people, places and things in one series
lock = threading.RLock()  # taken after film.lock, before those of presets, library and projects

def new(): return {"cast":[],"out":[],"preset":"","theme":None,"order":[]}
def all_():
    with lock: return config.read_own(config.DATA/"series.json",{})
def folder(): return config.DATA/"series"
def write(all):
    config.DATA.mkdir(parents=True,exist_ok=True); config.put(config.DATA/"series.json",json.dumps(all,ensure_ascii=False).encode()); used={(s["theme"] or {}).get("wav") for s in all.values()}
    for f in folder().glob("*"):  # a day, so that Undo still finds it
        if f.name not in used and time.time()-config.mtime(f)>86400: f.unlink(missing_ok=True)
def get(name): return {**new(),**all_()[name]}
def put(name, **more):
    with lock:
        all=all_(); old=all[name] if name in all else new()
        if "theme" in more and old["theme"] and (f:=folder()/old["theme"]["wav"]).is_file(): os.utime(f)
        all[name]={**new(),**old,**more}; write(all)

def episodes(name, order=None):
    """The films of the series, the first one first. Ads, versions of an episode and other works in the project are none."""
    order=get(name)["order"] if order is None else order; ids=[i for i,n in projects.all_().items() if n==name and film.manifest(i).is_file()]; out=[]
    for i in sorted(ids,key=lambda i: (order.index(i) if i in order else len(order),config.mtime(film.manifest(i)))):
        try: ctx=film.load(i)
        except Exception as e: print("series:",i,repr(e)[:200]); continue  # one that is broken must not hide the others
        if ctx["mode"]!="ad" and not (ctx.get("root") or {}).get("film"): out.append(ctx)
    return out
def looks_now(told, films, eid):
    """The look that somebody has at the end of these episodes, "" for the usual one."""
    for ctx in reversed(films):
        if told.get("after")==ctx["fid"]: break
        c=next((c for c in ctx["cast"] if c.get("saved")==eid),None)
        if c and (s:=next((s for s in reversed(ctx["scenes"]) if c["id"] in s["cast"]),None)): return (s.get("wears") or {}).get(c["id"]) or ""
    return told.get("look") or ""
def cast(s, films):
    """Everybody and everything in it that is still in the library, as {id, look, after}. Only people keep a look from one episode to the next: the light of a place belongs to its scene."""
    told={c["id"]:c for c in s["cast"]}; ids=dict.fromkeys([*told,*(c["saved"] for ctx in films for c in ctx["cast"] if c.get("saved") and c["saved"] not in s["out"])]); out=[]
    for i in ids:
        try: e=library.get(i)
        except KeyError: continue
        if e["kind"]=="voice": continue
        look=looks_now(told.get(i,{}),films,i) if e["kind"]=="person" else ""
        out.append({"id":i,"look":look if any(l["id"]==look for l in e["looks"]) else "","after":told.get(i,{}).get("after") or ""})
    return out[:MOST]
def show(name):
    with lock: s=get(name); films=episodes(name,s["order"]); return {**s,"name":name,"cast":cast(s,films),"episodes":[ctx["fid"] for ctx in films],"last":[c["saved"] for c in films[-1]["cast"] if c.get("saved")] if films else [],"speaks":{k:films[-1]["settings"][k] for k in ("lang","dialogue")} if films else {}}  # a preset leaves these two to the film
def whole():
    """All of them, each with everybody who is in it, for the backup."""
    with lock: return [{**(s:=show(n)),"cast":[{**c,"after":""} for c in s["cast"]]} for n in all_()]

def keep(name, busy):
    """Whom the episodes made goes to the library, so that nobody has to save anything. busy(fid): it is rendering, so it waits for the next time. The caller holds film.lock."""
    films=episodes(name); known={e["id"]:e["name"].casefold() for e in library.entries()}; here={known[c["id"]] for c in cast(get(name),films) if c["id"] in known}
    for ctx in films:
        if busy(ctx["fid"]): continue
        new_=[c for c in ctx["cast"] if c["image"] and c["name"].strip() and not c.get("saved") and c["kind"]!="voice" and (film.OUTDIR/c["image"]).is_file()]
        for c in new_:
            if (n:=c["name"].strip().casefold()) in here: continue  # the same one, drawn once more for another episode
            library.from_film(ctx,c["id"]); here.add(n)
        if new_: film.save(ctx)
def start(name, busy=lambda fid: False):
    """Make a series of a project: the preset and the theme come from its last episode."""
    with film.lock, lock:
        if name in all_(): return
        if name not in projects.all_().values(): raise KeyError(name)
        put(name); keep(name,busy); films=episodes(name); more={}
        if films:
            called=name; n=2; taken={p["name"].casefold() for p in presets.read()}
            while called.casefold() in taken: called=f"{name[:55]} {n}"; n+=1  # from_film would write over it
            more["preset"]=presets.from_film(films[-1],called)
            if not busy(films[-1]["fid"]): film.save(films[-1])  # it knows now where its narrator is kept
            if (song:=films[-1].get("song")) and (film.OUTDIR/song["wav"]).is_file(): more["theme"]=theme(film.OUTDIR/song["wav"],song["name"],song["sec"])
        put(name,cast=cast(get(name),films),order=[ctx["fid"] for ctx in films],**more)
def theme(src, name, sec):
    folder().mkdir(parents=True,exist_ok=True); f=folder()/f"{uuid.uuid4().hex[:8]}{src.suffix}"; shutil.copyfile(src,f); return {"wav":f.name,"name":name,"sec":sec}
def change(name, looks=None, add=(), out=(), preset=None):
    """What the user says about it. looks: {entry: look} of now."""
    with lock:
        s=show(name); have={c["id"]:c for c in s["cast"]}
        for i in add:
            if library.get(i)["kind"]=="voice": raise ValueError("This is only a voice. Choose a person, a place or a thing.")
            if len(have)>=MOST: raise ValueError(f"A series holds {MOST} people, places and things.")
            have.setdefault(i,{"id":i,"look":"","after":""})
        for i,l in (looks or {}).items():
            if l and not any(x["id"]==l for x in library.get(i)["looks"]): raise KeyError(l)
            have[i].update(look=l,after=s["episodes"][-1] if s["episodes"] else "")
        if preset and not any(p["id"]==preset for p in presets.read()): raise KeyError(preset)
        put(name,cast=[c for i,c in have.items() if i not in out],out=[i for i in dict.fromkeys([*s["out"],*out]) if i not in add],**({} if preset is None else {"preset":preset}))
def begin(ctx, name, looks):
    """A new episode starts with the theme, and in the scenes that say nothing else everybody looks as at the end of the one before. looks: {entry: look}."""
    s=get(name)
    if s["theme"] and (f:=folder()/s["theme"]["wav"]).is_file(): film.attach(ctx,"music","",{**s["theme"],"wav":film.keep_picture(ctx,"music",f)})
    for c in ctx["cast"]:
        l=looks.get(c.get("saved"))
        if l and c["kind"]=="person" and any(x["id"]==l for x in c.get("looks") or []):
            for x in ctx["scenes"]:
                if c["id"] in x["cast"]: x["wears"]={c["id"]:l,**(x.get("wears") or {})}
def add(name, fid, busy=lambda fid: False):
    with film.lock, lock:
        keep(name,busy); s=show(name); projects.put([fid],name); put(name,cast=s["cast"],order=[*s["episodes"],fid])

def rename(was, name):
    """With the name of another series, that one stays as it is and gets the episodes and the cast."""
    with lock:
        all=all_(); s=all.pop(was,None)
        if not s: return
        if t:=all.get(name): t={**new(),**t}; ids={c["id"] for c in t["cast"]}; s={**t,"cast":(t["cast"]+[c for c in s["cast"] if c["id"] not in ids])[:MOST],"order":t["order"]+[i for i in s["order"] if i not in t["order"]]}
        all[name]=s; write(all)
def drop(name):
    with lock:
        all=all_(); s=all.pop(name,None)
        if s:
            if s["theme"] and (f:=folder()/s["theme"]["wav"]).is_file(): os.utime(f)
            write(all)
        return s
def clean(s, there=lambda f: (folder()/f).is_file()):
    """A series from a page or a backup, every field read anew."""
    ids=lambda x: [i for i in x if re.fullmatch("[0-9a-f]{12}",i)][:1000]; t=s.get("theme")
    t=t and isinstance(t["wav"],str) and re.fullmatch(THEME,t["wav"]) and there(t["wav"]) and {"wav":t["wav"],"name":library.text(t["name"],120),"sec":max(0,min(36000,float(t["sec"])))}
    return {"cast":[{"id":c["id"],"look":library.text(c.get("look") or "",12),"after":library.text(c.get("after") or "",12)} for c in s["cast"] if re.fullmatch("[0-9a-f]{12}",c["id"])][:MOST],"out":ids(s.get("out") or []),
        "preset":p if re.fullmatch("[0-9a-f]{12}",p:=s.get("preset") or "") else "","theme":t or None,"order":ids(s.get("order") or [])}
