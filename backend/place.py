"""Where the films are kept: the folder "outputs" with "deleted" beside it, in Slate's own folder or in one that the user chose.
They are copied while Slate runs, and what has changed since once more when it has ended (server.py calls finish); only then the new
folder counts. The old copy stays until the user deletes it. When the disk is not connected, nothing is written anywhere else."""
import os, re, shutil
from pathlib import Path
import config, filmfile, setup
import models as M
import pipeline as P
from config import OUTDIR, SETTINGS

PARTS=("outputs","deleted"); OWN=config.FILMS; HOME=config.AWAY or OUTDIR.parent
HALF=".moving"         # a file that is not complete yet
to=None; job=""        # the folder that counts after the next start; the id of the job that copies
sent={}; added=set()   # what the source was like when a file was copied; the files that the new folder did not have before
lost=bool(config.AWAY) # as gone() last saw it

def gone():
    """The folder of the films when its disk is not there, else ""."""
    global lost
    lost=bool(config.AWAY) or not OUTDIR.is_dir(); return str(HOME) if lost else ""
def back():
    """The disk was missing when Slate started, and is there now."""
    return bool(config.AWAY) and (HOME/"outputs").is_dir()

def same(a, b):
    try: return os.path.samefile(a,b)  # also by another name: a junction, a mapped drive
    except OSError: return Path(a)==Path(b)
def files(home):
    """{name inside the folder: (size, time)}"""
    out={}
    for part in PARTS:
        for d,_,names in os.walk(home/part):
            for n in names:
                if n.endswith(HALF): continue
                try: s=os.stat(f:=os.path.join(d,n)); out[os.path.relpath(f,home)]=(s.st_size,s.st_mtime_ns)
                except OSError: pass  # removed a moment ago
    return out
def total(home): return sum(s for s,_ in files(home).values())
def mine():
    """The files of the folder in use. A disk that was pulled out must not look like an empty one."""
    out=files(HOME)
    if gone(): raise M.Problem("The disk with your films is not connected any more. Nothing was changed there.")
    return out
def old(but=None): return [p for p in SETTINGS.get("old_films",[]) if not same(p,HOME) and not (but and same(p,but))]

def wish(folder):
    """The folder that the user typed; without one Slate's own."""
    folder=str(folder).strip().strip('"'); where=Path(os.path.abspath(folder)) if folder else OWN
    if folder and not Path(folder).is_absolute(): raise M.Problem("Give the whole path, for example D:\\Slate films." if os.name=="nt" else "Give the whole path, for example /home/you/slate-films.")
    if same(where,HOME): raise M.Problem("This is the folder that your films are in already.")
    if where!=OWN and config.HERE.parent in (where,*where.parents): raise M.Problem("This is inside the folder of Slate Studio itself. Choose another one, or leave the field empty.")
    if any(HOME/p in (where,*where.parents) for p in PARTS): raise M.Problem("This is inside the folder that your films are in now. Choose another one.")
    if not gone() and any(same(where,p) for p in old()): raise M.Problem("Your films were in this folder before, and the old copy is still there. Delete that copy first.")  # what was deleted since would come back
    for p in PARTS:
        there=os.listdir(where/p) if (where/p).is_dir() else []
        if there and not any(re.match("[0-9a-f]{12}",n) for n in there): raise M.Problem(f"This folder has a folder “{p}” with something else in it. Choose another one.")
    setup.writable(where); return where
def switch(where, olds=None):
    """The other folder counts from the next start on. Nothing is copied: the disk with the films is not there."""
    (where/"outputs").mkdir(parents=True,exist_ok=True)
    setup.save(films="" if where==OWN else str(where),old_films=old(where) if olds is None else olds,films_failed="")

def bring(where, say=lambda done,of: None, stop=lambda: None):
    """Copy what the other folder does not have yet. A newer file that it has of the same name stays."""
    here=mine(); there=files(where)
    def needed(n):
        if n in sent: return sent[n]!=here[n]
        s,t=here[n]; s2,t2=there.get(n,(-1,0)); return t>t2+2e9 or s!=s2 and t>t2-2e9  # some disks keep the time in steps of two seconds
    list_=[n for n in here if needed(n)]; of=sum(here[n][0] for n in list_); filmfile.room(of,"folder",where); done=0
    for n in list_:
        half=where/(n+HALF); half.parent.mkdir(parents=True,exist_ok=True)
        try:
            with open(HOME/n,"rb") as r, open(half,"wb") as w:
                while part:=r.read(2**23): stop(); w.write(part); done+=len(part); say(done,of)
            os.utime(half,ns=(here[n][1],)*2); os.replace(half,where/n)
        except FileNotFoundError:
            if (HOME/n).exists(): raise
            continue  # deleted a moment ago
        finally: half.unlink(missing_ok=True)
        sent[n]=here[n]
        if n not in there: added.add(n)
    mine(); stop()
def undo(where):
    """Take away what was copied. What the folder had before stays."""
    for n in added:
        try: (where/n).unlink(missing_ok=True)
        except OSError: pass
    tidy(where); sent.clear(); added.clear()
def tidy(where):
    """Remove the folders that are empty."""
    for p in PARTS:
        for d,_,_ in os.walk(where/p,topdown=False):
            try: os.rmdir(d)
            except OSError: pass
    if where!=OWN:
        try: where.rmdir()
        except OSError: pass

def move(where, j):
    """The job: copy, while Slate goes on answering. finish() does the rest."""
    global to
    setup.save(films_failed=""); sent.clear(); added.clear(); j["step"]="Looking at your films"
    def say(done,of): j.update(step=f"{filmfile.gb(done)} of {filmfile.gb(of)}",share=done/of if of else 1)
    try: bring(where,say,P.check_stop)
    except BaseException: undo(where); raise
    to=where
def finish():
    """Slate has ended, so nothing changes any more: the rest is copied, and the new folder counts."""
    if not to: return
    try:
        print("Your films move to",to); bring(to); here=mine()
        for n in added-set(here): (to/n).unlink(missing_ok=True)  # deleted since it was copied
        switch(to,[*old(to),*([str(HOME)] if here else [])])  # in one go: a new folder that counts is never undone
    except Exception as e:
        undo(to)
        try: setup.save(films_failed=str(e)[:300] or repr(e))
        except OSError as f: print("settings:",f)  # Slate starts again all the same

def forget():
    """Delete the old copies. What another program holds open stays, and stays in the list."""
    if gone(): raise M.Problem("The disk with your films is not connected. Until it is, the old copy stays.")
    left=[]
    for p in old():
        for part in PARTS: shutil.rmtree(Path(p)/part,ignore_errors=True)
        tidy(Path(p))
        if files(Path(p)): left.append(p)
    setup.save(old_films=left)
    if left: raise M.Problem("Some files of the old copy are still there: another program has them open.")
def status(running):
    """What the Setup page shows. elsewhere: the same folder on another disk, because a disk can come back with another letter."""
    away=gone(); more=[Path(d["path"])/HOME.relative_to(HOME.anchor) for d in setup.disks()] if away else []
    return {"at":str(HOME),"base":str(OWN),"own":HOME==OWN,"away":bool(away),"size":0 if away else total(HOME),"old":[{"path":p,"size":n} for p in old() if (n:=total(Path(p)))],
            "failed":SETTINGS.get("films_failed",""),"job":job if running(job) else "","elsewhere":[str(p) for p in more if not same(p,HOME) and (p/"outputs").is_dir()]}
