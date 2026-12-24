"""What the user deleted. It stays for a month in deleted/<id>/, beside the folder of the films, so that a wrong click takes nothing away for good."""
import json, os, shutil, time
from config import OUTDIR

DIR=OUTDIR.with_name("deleted"); KEEP=30*24*3600  # on the same disk, so moving only changes a name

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
    d=DIR/id; ok=move(list(d.iterdir()),OUTDIR)
    if ok: d.rmdir()
    return ok

def folders(): return [d for d in DIR.iterdir() if d.is_dir()] if DIR.is_dir() else []
def size(d): return sum(f.stat().st_size for f in d.iterdir())
def items():
    """The last deleted first."""
    out=[]
    for d in folders():
        note={}; kind=""
        for end,k in ((".job.json","film"),("_dub.json","dub"),(".json","")):
            try: note=json.loads((d/(d.name+end)).read_text(encoding="utf-8")); kind=k or note.get("kind",""); break
            except (OSError,ValueError): pass
        out.append({"id":d.name,"title":note.get("title",""),"kind":kind,"mode":note.get("mode",""),"at":d.stat().st_mtime,"size":size(d)})
    return sorted(out,key=lambda x:-x["at"])
def empty(older=0):
    """Delete for good what was deleted longer ago than this, in seconds."""
    for d in folders():
        if time.time()-d.stat().st_mtime>=older: shutil.rmtree(d,ignore_errors=True)
