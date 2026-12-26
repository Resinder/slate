"""Slate Studio — series: a project (projects.py) whose episodes have the same cast. In DATA/series.json, by the name of the project: {cast: [{id: an entry of the library, look, after}],
out: whom the user took out, preset, theme, order: the episodes, story: {episode: {title, text, by, of}}, older: {of, text}}. The theme's file is in DATA/series/. A series stays when no episode is left.
Whoever is in an episode belongs to the series by itself. How somebody looks now is what they wore in the last scene that shows them; look is what the user said instead, after that episode; without after it is only what was so when the episodes were last seen."""
import hashlib, json, os, re, shutil, threading, time, uuid
import config, film, library, planner, presets, projects

THEME = r"[0-9a-f]{8}\.(wav|mp3|flac|ogg|m4a|opus)"  # sounds only: a backup may come from a stranger, and a browser would run a page
WORDS = 400  # of the story so far for the writer: a local model loses the brief behind more
MOST = 200  # people, places and things in one series
lock = threading.RLock()  # taken after film.lock, before those of presets, library and projects

def new(): return {"cast":[],"out":[],"preset":"","theme":None,"order":[],"story":{},"older":None}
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
    with lock: s=get(name); films=episodes(name,s["order"]); return {**s,"name":name,"cast":cast(s,films),"told":told(s,films),"episodes":[ctx["fid"] for ctx in films],"newer":[c["name"] for c in films[-1]["cast"] if library.newer(films[-1],c)] if films else [],"last":[c["saved"] for c in films[-1]["cast"] if c.get("saved")] if films else [],"speaks":{k:films[-1]["settings"][k] for k in ("lang","dialogue")} if films else {}}  # a preset leaves these two to the film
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
def begin(ctx, name, looks, usual=()):
    """A new episode starts with the theme, and in the scenes that say nothing else everybody looks as at the end of the one before. looks: {entry: look}. usual: for each scene the ids of those who look as usual in it all the same."""
    s=get(name)
    if s["theme"] and (f:=folder()/s["theme"]["wav"]).is_file(): film.attach(ctx,"music","",{**s["theme"],"wav":film.keep_picture(ctx,"music",f)})
    for c in ctx["cast"]:
        l=looks.get(c.get("saved"))
        if l and c["kind"]=="person" and any(x["id"]==l for x in c.get("looks") or []):
            for n,x in enumerate(ctx["scenes"]):
                if c["id"] in x["cast"] and c["id"] not in (usual[n] if n<len(usual) else ()): x["wears"]={c["id"]:l,**(x.get("wears") or {})}
def add(name, fid, busy=lambda fid: False):
    with film.lock, lock:
        keep(name,busy); s=show(name); projects.put([fid],name); put(name,cast=s["cast"],order=list(dict.fromkeys([*s["order"],*s["episodes"],fid])))

# ---------------- what has happened so far ----------------
def told_by(ctx):
    """What the writer gets to read of an episode; [] while there is nothing in it."""
    who={c["id"]:c["name"] for c in ctx["cast"]}; return [(s["visual"],[(who.get(x["speaker"],""),x["narration"]) for x in film.turns(s)]) for s in ctx["scenes"] if s["visual"].strip() or film.turns(s)]
def mark(x): return hashlib.sha1(json.dumps(x,ensure_ascii=False).encode()).hexdigest()[:12]
def told(s, films):
    """The story of every episode, in their order: {fid, title, text, by, fresh, here}. fresh: nobody has to write it. An episode whose film is gone still has its story, until the user empties it."""
    here={ctx["fid"]:ctx for ctx in films}; out=[]
    for i in dict.fromkeys([*(i for i in s["order"] if i in here or i in s["story"]),*here,*s["story"]]):
        x=s["story"].get(i,{}); ctx=here.get(i); read=told_by(ctx) if ctx else []
        out.append({"fid":i,"title":ctx["title"] if ctx else x.get("title",""),"text":x.get("text",""),"by":x.get("by",""),"fresh":not read or x.get("by")=="user" or x.get("of")==mark(read),"here":bool(ctx)})
    return out
def tell(name, say=lambda text: None):
    """Let the writer tell every episode that has no story yet, or has changed since. The user's words are never written over. The writer works without the lock."""
    s=get(name); films={ctx["fid"]:ctx for ctx in episodes(name,s["order"])}
    for x in told(s,films.values()):
        if x["fresh"]: continue
        ctx=films[x["fid"]]; read=told_by(ctx); say(f"Reading “{ctx['title'][:60]}”"); text=planner.recap(ctx["title"],read,config.LANG_NAMES.get(ctx["settings"]["lang"],"English"))
        with lock:
            now=get(name)["story"]
            if now.get(x["fid"],{}).get("by")!="user": put(name,story={**now,x["fid"]:{"title":ctx["title"][:200],"text":text,"by":"writer","of":mark(read)}})
def user_says(name, fid, text):
    """The user's own words about an episode. Without any, it is the writer's again."""
    with lock:
        s=get(name); text=text.strip()[:planner.STORY]; title=next((x["title"] for x in told(s,episodes(name,s["order"])) if x["fid"]==fid),None)
        if title is None: raise KeyError(fid)
        put(name,story={**{i:x for i,x in s["story"].items() if i!=fid},**({fid:{"title":title[:200],"text":text,"by":"user","of":""}} if text else {})})
def before(name):
    """The story so far for the writer, in at most WORDS words. The newest episodes stay as they are; those before them are pulled together, once."""
    s=get(name); all=[f"{x['title']}: {x['text']}" for x in told(s,episodes(name,s["order"])) if x["text"]]; n=len(all); left=WORDS
    if sum(len(x.split()) for x in all)>WORDS:
        left-=120
        while n and len(all[n-1].split())<=left: n-=1; left-=len(all[n].split())
        first,rest="\n".join(all[:n]),all[n:]; of=mark(first)
        if (s["older"] or {}).get("of")!=of:
            try: s["older"]={"of":of,"text":" ".join(planner.shorter(first,100).split()[:120])}
            except Exception as e: print("series: shorter:",repr(e)[:200]); s["older"]={"of":"","text":" ".join(first.split()[-120:])}  # the end of it, and asked again the next time
            with lock: put(name,older=s["older"])
        all=[s["older"]["text"],*rest]
    return "\n".join(all)
def writers(name, known, looks):
    """What the writer gets of a series beside the brief: (the story so far, [(who, how they look now)], known with these looks instead of the usual ones)."""
    try: tell(name)
    except Exception as e: print("series: tell:",repr(e)[:200])  # the episode is written all the same
    now=[]; out=[]
    for e in known:
        l=next((l for l in e["looks"] if l["id"]==looks.get(e["id"])),None) if e["kind"]=="person" else None
        if l: now.append((e["name"],l["words"] or l["name"]))
        out.append({**e,"look":library.worded(e,l)} if l else e)
    return before(name),now,out

def rename(was, name):
    """With the name of another series, that one stays as it is and gets the episodes and the cast."""
    with lock:
        all=all_(); s=all.pop(was,None)
        if not s: return
        if t:=all.get(name): t={**new(),**t}; ids={c["id"] for c in t["cast"]}; s={**t,"cast":(t["cast"]+[c for c in s["cast"] if c["id"] not in ids])[:MOST],"order":t["order"]+[i for i in s["order"] if i not in t["order"]],"story":{**s.get("story",{}),**t["story"]},"older":None}
        all[name]=s; write(all)
def drop(name):
    with lock:
        all=all_(); s=all.pop(name,None)
        if s:
            if s["theme"] and (f:=folder()/s["theme"]["wav"]).is_file(): os.utime(f)
            write(all)
        return s
def text(x):
    if not isinstance(x,str): raise ValueError(x)
    return x
def clean(s, there=lambda f: (folder()/f).is_file()):
    """A series from a page or a backup, every field read anew."""
    ids=lambda x: [i for i in x if re.fullmatch("[0-9a-f]{12}",i)][:1000]; t=s.get("theme")
    t=t and isinstance(t["wav"],str) and re.fullmatch(THEME,t["wav"]) and there(t["wav"]) and {"wav":t["wav"],"name":library.text(t["name"],120),"sec":max(0,min(36000,float(t["sec"])))}
    return {"cast":[{"id":c["id"],"look":library.text(c.get("look") or "",12),"after":library.text(c.get("after") or "",12)} for c in s["cast"] if re.fullmatch("[0-9a-f]{12}",c["id"])][:MOST],"out":ids(s.get("out") or []),
        "preset":p if re.fullmatch("[0-9a-f]{12}",p:=s.get("preset") or "") else "","theme":t or None,"order":ids(s.get("order") or []),"older":None,
        "story":{i:{"title":library.text(x.get("title") or "",200),"text":text(x["text"])[:planner.STORY],"by":"user" if x.get("by")=="user" else "writer","of":library.text(x.get("of") or "",12)} for i,x in list((s.get("story") or {}).items())[:1000] if re.fullmatch("[0-9a-f]{12}",i)}}
