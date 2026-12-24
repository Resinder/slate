"""Slate Studio — presets: the look, format, voice, music style, text and quality settings of a film under a name, to use them in others.
All of them are in one file, DATA/presets.json. A film copies the values, so changing or deleting a preset never changes a film."""
import json, os, threading, time, uuid
import config, film, library, trash

# What belongs to one film stays there, like its words, cast, uploaded song and logo. The voice is kept apart, as an entry of the library.
MINE = ("voice","lang","dialogue","title_text","lyrics","lyrics_lang","remix","card","card_text")
lock = threading.RLock()  # taken after film.lock and before library.lock

def read():
    try: return json.loads((config.DATA/"presets.json").read_text(encoding="utf-8"))
    except FileNotFoundError: return []
    except ValueError: raise ValueError(f"Slate Studio cannot read your presets. Repair or delete {config.DATA/'presets.json'}.")
def write(all):
    config.DATA.mkdir(parents=True,exist_ok=True); tmp=config.DATA/"presets.tmp"; tmp.write_text(json.dumps(all),encoding="utf-8"); os.replace(tmp,config.DATA/"presets.json")

def entries():
    """All of them by name, without voices that have left the library."""
    voices={v["id"] for v in library.voices()}
    return [{**p,"voice":p["voice"] if p["voice"] in voices else ""} for p in sorted(read(),key=lambda p:p["name"].casefold())]

def called(name):
    if not (name:=name.strip()[:60]): raise ValueError("Give it a name.")
    return name

def from_film(ctx, name):
    """Keep the settings of a film. A name that is there already is replaced. A narrator's voice that is not in the library yet goes there too."""
    name=called(name); voice=""
    with lock:
        all=read(); old=next((p for p in all if p["name"].casefold()==name.casefold()),None)
        if (n:=ctx.get("narrator")) and not ctx["settings"]["voice"]:
            try: voice=library.get(n.get("saved") or "")["id"]
            except KeyError: voice=library.from_film(ctx,"",name)["id"]
        p={"id":old["id"] if old else uuid.uuid4().hex[:12],"name":name,"at":time.time(),"style":ctx["style"],"voice":voice and "lib:"+voice,
           "settings":{k:v for k,v in ctx["settings"].items() if k in film.DEFAULTS and k not in MINE}}
        write([x for x in all if x is not old]+[p])

def rename(pid, name):
    name=called(name)
    with lock:
        all=read(); p=next((p for p in all if p["id"]==pid),None)
        if not p: raise KeyError(pid)
        if any(x is not p and x["name"].casefold()==name.casefold() for x in all): raise ValueError("Another preset has this name.")
        p["name"]=name; write(all)

def delete(pid):
    """To "Recently deleted"."""
    with lock:
        all=read(); p=next((p for p in all if p["id"]==pid),None)
        if p: trash.hold(pid,"preset.json",p); write([x for x in all if x is not p])
    return True
def restore(pid):
    """Its name may be another preset's by now."""
    with lock:
        p=trash.held(pid,"preset.json"); all=read(); taken={x["name"].casefold() for x in all}; name=p["name"]; n=2
        if any(x["id"]==pid for x in all): raise ValueError("It is here already.")
        while name.casefold() in taken: name=f"{p['name'][:55]} {n}"; n+=1
        write(all+[{**p,"name":name}]); trash.drop(pid)
    return True
