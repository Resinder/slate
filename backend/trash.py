"""What the user deleted. It stays for a month in deleted/<id>/, beside the folder of the films or in data/, so that a wrong click takes nothing away for good."""
import errno, json, os, shutil, time
from config import DATA, OUTDIR, mtime

DIR=OUTDIR.with_name("deleted"); KEPT_DIR=DATA/"deleted"; KEEP=30*24*3600  # each on the disk of what it holds, so moving only changes a name
def at(id):
    """The folder of what was deleted under this id."""
    return next((d for x in (KEPT_DIR,DIR) if (d:=x/id).is_dir()),DIR/id)

def move(files, to):
    """All of them or none: half a film helps nobody. False when one is open in another program."""
    done=[]
    try:
        for f in files: os.replace(f,to/f.name); done.append(f)
    except OSError:
        for f in done: os.replace(to/f.name,f)
        return False
    return True

def put(id):
    files=list(OUTDIR.glob(f"{id}*")); d=DIR/id
    if not files: return True
    d.mkdir(parents=True,exist_ok=True); ok=move(files,d)
    if ok: os.utime(d)  # deleted now
    elif not any(d.iterdir()): d.rmdir()
    return ok
def back(id):
    d=at(id); ok=move(list(d.iterdir()),OUTDIR)
    if ok: d.rmdir()
    return ok

# What is kept (the library, brands, presets, workflows) has a note under one of these names; it tells what the folder was.
KEPT={"entry.json":"library","brand.json":"brand","preset.json":"preset","flow.json":"workflow"}
def take(d):
    """A whole folder, by its name. One rename, so it is there or here, never half. False when a file in it is open in another program."""
    KEPT_DIR.mkdir(parents=True,exist_ok=True); to=KEPT_DIR/d.name
    if not d.exists(): return True
    shutil.rmtree(to,ignore_errors=True)  # deleted before, and brought back by a backup since
    try: os.replace(d,to)
    except OSError: return False
    os.utime(to); return True
def give(id, to):
    """Such a folder back to where it was."""
    if to.exists(): raise ValueError("It is here already.")
    to.parent.mkdir(parents=True,exist_ok=True)
    try: os.replace(at(id),to)
    except OSError as e:
        if e.errno!=errno.EXDEV: return False
        shutil.move(at(id),to)  # deleted before KEPT_DIR was there, and the films are on another disk now
    return True
def hold(id, name, note):
    """What is only a note. The caller takes it out of its own place when this has not failed."""
    d=KEPT_DIR/id; d.mkdir(parents=True,exist_ok=True); (d/name).write_text(json.dumps(note),encoding="utf-8"); os.utime(d)
def held(id, name): return json.loads((at(id)/name).read_text(encoding="utf-8"))
def drop(id): shutil.rmtree(at(id),ignore_errors=True)
def kind(id): return next((k for n,k in KEPT.items() if (at(id)/n).is_file()),"")

def folders(): return [d for x in {DIR,KEPT_DIR} if x.is_dir() for d in x.iterdir() if d.is_dir()]  # one and the same while the disk with the films is away
def size(d):
    d.stat()  # rglob finds nothing in a folder that is gone, and does not say so
    return sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
def sized(d):
    """Its size; None when it was brought back or deleted for good a moment ago."""
    try: return size(d)
    except OSError: return None
def items():
    """The last deleted first."""
    out=[]
    for d in folders():
        note={}; what=""
        for name,k in ((d.name+".job.json","film"),(d.name+"_dub.json","dub"),(d.name+".json",""),*KEPT.items()):
            try: got=json.loads((d/name).read_text(encoding="utf-8"))
            except FileNotFoundError: continue
            except (OSError,ValueError): got={}  # damaged: it can still be brought back or deleted for good
            note=got if isinstance(got,dict) else {}; what=k or note.get("kind",""); break
        if (n:=sized(d)) is not None: out.append({"id":d.name,"title":note.get("title") or note.get("name",""),"kind":what,"mode":note.get("mode",""),"at":mtime(d),"size":n})
    return sorted(out,key=lambda x:-x["at"])
def empty(older=0):
    """Delete for good what was deleted longer ago than this, in seconds."""
    for d in folders():
        if (at:=mtime(d)) and time.time()-at>=older: shutil.rmtree(d,ignore_errors=True)
