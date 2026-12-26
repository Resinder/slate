"""Slate Studio — HTTP: what several pages need: files that come in, files that are there, and errors in words."""
import http.client, json, re, shutil, time, uuid, urllib.error
from urllib.parse import urlsplit
import film, library
import models as M
import pipeline as P
from config import OUTDIR, read_note, rid
from fastapi import HTTPException
from fastapi.responses import JSONResponse
from web.jobs import full, told

class Answer(JSONResponse):
    """All that the app says in JSON. Half a character (an emoji that was cut) becomes "?": one in a title would else keep the whole list from being shown."""
    def render(self, content): return json.dumps(content,ensure_ascii=False,allow_nan=False,separators=(",",":")).encode("utf-8","replace")

def no_room(e):
    """A full disk is not the file's fault: raise that (507) before a route says it cannot read the file."""
    if full(e): raise HTTPException(507,told(e))
def receive(file, tag):
    raw=OUTDIR/f"{tag}_{uuid.uuid4().hex[:6]}_upload"
    try:
        with raw.open("wb") as f: shutil.copyfileobj(file.file,f)
    except OSError as e: raw.unlink(missing_ok=True); no_room(e); raise HTTPException(507,f"This file could not be saved: {e.strerror or 'the disk may be full'}.")
    return P.open_heic(raw)
PLAIN={".opus":".mp3",".mov":".mp4"}  # what not every browser plays -> what it becomes
def picture_in(file, jid, tag):
    """An uploaded picture, upright, as a file of the job."""
    raw=receive(file,jid)
    try:
        if P.probe(raw)[0]=="image": return P.own_photo(raw,OUTDIR/f"{jid}_{tag}.png",clear=tag in ("logo","thing"))
    except RuntimeError as e: no_room(e)
    finally: raw.unlink(missing_ok=True)
    raise HTTPException(400,"This file is not a picture Slate Studio can read.")
def swept(id):
    for f in OUTDIR.glob(f"{id}_*"): rid(f)

KINDS = {"mp4":"video","webm":"video","wav":"audio","flac":"audio","mp3":"audio","png":"image","jpg":"image","jpeg":"image","webp":"image","glb":"model"}

def inside(folder, name):
    """The file, when it is right in this folder (on Windows a backslash in the name escapes it), or None."""
    f=(folder/name).resolve(); return f if f.parent==folder.resolve() and f.is_file() else None

def picture_at(name):
    """A picture as the page knows it: a name in outputs, or /library/<entry>/<name>."""
    m=re.fullmatch("/library/([0-9a-f]{12})/(.+)",name); f=library.file(m[1],m[2]) if m else inside(OUTDIR,name)
    if not f: raise HTTPException(404,"This picture is not there any more.")
    return f

def note_of(id):
    """The note of a logo or a poster; {} when there is none, or none that can be read."""
    try: return read_note(OUTDIR/f"{id}.json") if re.fullmatch("[0-9a-f]{12}",id) else {}
    except (OSError,ValueError): return {}
def about(f):
    """What was asked for, from the note beside a result: title, kind, the brand it wears now and, for newer ones, the fields of the form. The title is the name the user gave (named), or the first words of the request."""
    try: d=read_note(f.with_suffix(".json"))
    except (OSError,ValueError): d={}  # made before notes were kept
    title=d.get("title") or ""; named=bool(d.get("named")); asked=d.get("asked") or ({"topic":title} if title and not named else None)
    return {"title":title if named else film.called(title)+(f" ({d['take']})" if title and d.get("take") else ""),"named":named,"kind":d.get("kind") or {"audio":"voice" if f.suffix==".wav" else "music"}.get(t:=KINDS[f.suffix[1:].lower()],t),"asked":asked,"brand":d.get("brand") or (asked or {}).get("brand",""),**{k:d[k] for k in ("yaw","made") if k in d}}

def from_library(fn, *args, **more):
    try: return fn(*args,**more)
    except KeyError: raise HTTPException(404,"This is not there any more.")
    except ValueError as e: raise HTTPException(400,str(e))

def let_go(take):
    """Delete something with take(), which says False while a file is open: the browser needs a moment to let go of what it was playing."""
    for n in range(15):
        if take(): return {"ok":True}
        time.sleep(.2)
    raise HTTPException(409,"It was not deleted: a file of it is open in another program.")

def ask_site(fn, *args):
    """Call a function that asks Civitai or Hugging Face; what goes wrong there reaches the user in words."""
    try: return fn(*args)
    except M.Problem as e: raise HTTPException(400,str(e))
    except urllib.error.HTTPError as e:
        if e.code in (401,403) and M.stored("keys.json").get(M.site_of(e.filename)): raise HTTPException(502,"The site refused your API key. Check it, or clear it to go on without one.")
        if e.code in (403,429): raise HTTPException(502,f"{urlsplit(e.filename).hostname} takes no more questions from your internet address for now. Try again in an hour.")  # GitHub counts them per address, also those of your neighbours
        raise HTTPException(502,f"The site answered with an error ({e.code}). Try again in a minute.")
    except OSError: raise HTTPException(502,"The site did not answer. Check your internet connection.")
    except (ValueError,LookupError,TypeError,AttributeError,http.client.HTTPException) as e:  # the page of a hotel's network, half an answer, or the site has changed
        print("site:",repr(e)[:300]); raise HTTPException(502,"The site answered with something that Slate Studio does not understand. Try again in a minute.")
