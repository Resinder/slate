"""Slate Studio — room: deleting models. What goes with a model, which files another model still needs, and what that frees.
The page (freeing.js) counts with the same rows and the same rule."""
from pathlib import Path
import animate, draw, engines, models
import pipeline as P
from config import *

AIDS=("text_encoders","vae","clip_vision","loras","frame_interpolation")  # what stands here helps a model, and may stay for another one when its own set is deleted
def _parts(m):
    """The text encoders and the VAE that a model of draw.all_models() works with, as paths in MODELS."""
    f=draw.FAMILIES[m["family"]]; return [] if m["whole"] else [w for p in (*f["text"],f["vae"]) if (w:=draw.where(p))]
def coming(): return {d["file"] for d in list(models.DOWNLOADS.values()) if d["status"] in ("waiting","running")}

def rows(r):
    """What can be deleted, from what the Models page shows (store.models_installed): [{id, files: {path: size}, needs: [path]}].
    A set of Slate's own ("set:" and its id), a model the user added (its path), and every other file that no set here brings (its path).
    The rule: what goes are the files of the chosen rows, without those that a row which is not chosen needs."""
    here=lambda p: (MODELS/p).stat().st_size if (MODELS/p).is_file() else None
    drawn={f"{m['folder']}/{m['file']}":m for m in draw.all_models().values()}; sets={s["id"]:[f["path"] for f in s["files"]] for s in r["sets"]}
    out=[]; brought=set(); way=coming()
    for id,files in sets.items():
        own=[p for p in files if p.split("/")[0] not in AIDS and not any(p in o for k,o in sets.items() if k!=id)]; have={p:n for p in files if (n:=here(p)) is not None}
        if not (any(p in have or Path(p).name in way for p in own) if own else len(have)==len(files)): continue
        brought|={*files}; out.append({"id":"set:"+id,"files":have,"needs":[*files,*(w for p in files if p in drawn for w in _parts(drawn[p]))]})
    for i in r["items"]:
        if i["path"] in brought: continue
        needs=[]
        if i["damaged"] or i["mine"] or i["kind"]=="part": files={i["path"]:i["size"]}  # mine: a file of a set that is not here any more
        else:
            files={h["path"]:h["size"] for h in i.get("halves") or [i]}; needs=[*files]
            if i["path"] in drawn: needs+=_parts(drawn[i["path"]])
            if i.get("pair"): needs+=[f"{f[2]}/{Path(f[1]).name}" for f in animate.SET["files"] if f[2] not in models.MAIN and not (f[2]=="loras" and i["fast"])]
        out.append({"id":i["path"],"files":files,"needs":needs})
    return out

def _gone(paths):
    """Delete files; those that a program holds are given back."""
    held=[]
    for p in paths:
        try: (MODELS/p).unlink(missing_ok=True)
        except OSError: held.append(p)
    return held
def clear(ids, r):
    """Delete what these rows bring. r: as for rows(). Not while a job runs: the caller sees to that."""
    all_=rows(r); chosen=[x for x in all_ if x["id"] in ids]; kept={p for x in all_ if x["id"] not in ids for p in x["needs"]}
    if not chosen or len(chosen)<len(set(ids)): raise models.Problem("This model is not here any more. Look for new files on the Models page.")
    paths=[*dict.fromkeys(p for x in chosen for p in x["files"] if p not in kept)]
    if on:=coming()&{Path(p).name for x in chosen for p in (*x["files"],*x["needs"]) if p not in kept}: raise models.Problem(f"{sorted(on)[0]} is still being downloaded. Stop the download first.")
    if not paths: raise models.Problem("Another model still needs these files. Delete it with them.")
    held=_gone(paths)
    if held:  # an engine has them open: it lets them go when its memory is emptied
        P.release("voice" if all(p.startswith("speech/") for p in held) else "comfy"); held=_gone(held)
    if held:
        P.release("voice"); e=engines.ALL["comfy"]; was=e.want; e.stop(); held=_gone(held)
        if was: e.wake()
    gone={*paths}-{*held}; models.forget(gone)
    if held: raise models.Problem(f"{Path(held[0]).name} is open in another program. Close that program, then delete it again.{' The other files are deleted.' if gone else ''}")
