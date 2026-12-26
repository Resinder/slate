"""Slate Studio — remote: engines that run on another computer (docs/docker.md). config.py reads their addresses; here is what differs when an engine is not beside Slate:
ComfyUI gets its files and gives its results over HTTP, says which models it has, and whisper listens by the API that OpenAI made common.
Everything else goes on as it does here: files still pass through COMFY_IN and COMFY_OUT, so only pipeline.run_graph knows of the way."""
import json, os, shutil, threading, time, urllib.error, urllib.parse, urllib.request, uuid
from pathlib import Path
import config

SPEAKERS = {"speech":"voice","steady":"steady","acting":"acting","natural":"natural"}  # model set -> the engine that has it
def speaks(sid): return SPEAKERS.get(sid) in config.AFAR
def far(): return "comfy" in config.AFAR
def listed():
    """Does only ComfyUI itself know its models? With SLATE_MODELS its folder is reachable from here, and everything works as on one computer."""
    return far() and not os.environ.get("SLATE_MODELS")
def get(path, timeout=5): return urllib.request.urlopen(config.COMFY+path,timeout=timeout)

# ---------------- its models ----------------
KEEP = 30  # seconds a list counts; a page asks for it many times
lists = {}; asked = {"at":None,"of":"","known":False}; lock = threading.Lock()
def names(folder):
    """The model files in this folder of the other ComfyUI, without those in folders of their own: a Windows there writes paths differently."""
    if not listed(): return []
    with lock:
        if asked["of"]!=config.COMFY or asked["at"] is None or time.monotonic()-asked["at"]>KEEP:
            if asked["of"]!=config.COMFY: lists.clear(); asked.update(of=config.COMFY,known=False)
            try:
                with get("/models") as r: new=[d for d in json.loads(r.read()) if isinstance(d,str)]
                found={}
                for d in new:
                    with get("/models/"+urllib.parse.quote(d,safe="")) as r: found[d]=sorted(n for n in json.loads(r.read()) if isinstance(n,str) and not {"/","\\"}&set(n))
                lists.clear(); lists.update(found); asked["known"]=True
            except (OSError,ValueError,TypeError) as e: print("remote: models:",repr(e)[:200])  # what it said last still counts
            asked["at"]=time.monotonic()
        return lists.get(folder,[])
def has(path):
    """Is this file, a path in MODELS, in the model folders of the other ComfyUI?"""
    if not listed(): return False
    try: folder,_,name=Path(path).relative_to(config.MODELS).as_posix().partition("/")
    except ValueError: return False
    return name in names(folder)
def unknown():
    """ComfyUI has not said yet what it has: then nothing is called missing."""
    names(""); return listed() and not asked["known"]
def ours(folder): return folder.split("/")[0] in ("faces","poses","speech","dub","natural")  # what Slate itself, and not ComfyUI, works with
def refusal(file, folder):
    """Why Slate cannot download this model, or ""."""
    return f"The ComfyUI that Slate Studio uses is on another computer ({config.COMFY}). Put {file or 'the file'} into its folder models/{folder or '…'} there. Slate Studio then finds it within a minute." if listed() and not ours(folder) else ""

# ---------------- its files ----------------
def form(fields, field, name, data):
    """(body, content type) of a form with a file in it."""
    mark=uuid.uuid4().hex; part=lambda head: f'--{mark}\r\nContent-Disposition: form-data; {head}\r\n'.encode()
    return b"".join([*(part(f'name="{k}"')+b"\r\n"+v.encode()+b"\r\n" for k,v in fields.items()),part(f'name="{field}"; filename="{name}"'),b"Content-Type: application/octet-stream\r\n\r\n",data,f"\r\n--{mark}--\r\n".encode()]),f"multipart/form-data; boundary={mark}"
def send(graph):
    """Give the other ComfyUI the files that a graph reads."""
    if not far(): return
    here={f.name for f in config.COMFY_IN.iterdir()} if config.COMFY_IN.is_dir() else set()
    for name in sorted({v for n in graph.values() for v in n.get("inputs",{}).values() if isinstance(v,str)}&here):
        body,kind=form({"type":"input","overwrite":"true"},"image",name,(config.COMFY_IN/name).read_bytes())
        try:
            with urllib.request.urlopen(urllib.request.Request(config.COMFY+"/upload/image",body,{"Content-Type":kind}),timeout=600) as r: told=json.loads(r.read())
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"ComfyUI on the other computer did not take a file of {len(body)/2**20:.0f} MB ({e.code})."+(" Start it with --max-upload-size 2000." if e.code==413 else "")) from e
        if told.get("name")!=name: raise RuntimeError("ComfyUI on the other computer saved a file under another name.")
def fetch(item):
    """The file that ComfyUI names in its history, in COMFY_OUT."""
    to=config.COMFY_OUT/item.get("subfolder","")/item["filename"]
    if not far(): return to
    if not to.resolve().is_relative_to(config.COMFY_OUT.resolve()): raise RuntimeError("ComfyUI on the other computer named a file outside its folder.")
    to.parent.mkdir(parents=True,exist_ok=True); half=to.with_name(f"{to.name}.{uuid.uuid4().hex[:6]}.part")
    try:
        with get("/view?"+urllib.parse.urlencode({"filename":item["filename"],"subfolder":item.get("subfolder",""),"type":"output"}),600) as r, half.open("wb") as f:
            shutil.copyfileobj(r,f,1<<20)
            if r.length: raise ConnectionError("the file broke off")  # copyfileobj does not tell
        os.replace(half,to)
    finally: half.unlink(missing_ok=True)
    return to
# ---------------- its ears ----------------
def listen(wav, lang, before=""):
    """What dub.listen takes from whisper.cpp: (language, [(a word or a part of one as latin-1, second at which it ends)]). shortcut: Stop waits for the answer; send the sound in parts when that takes too long."""
    say={"model":os.environ.get("SLATE_WHISPER_MODEL","whisper-1"),"response_format":"verbose_json","timestamp_granularities[]":"word","language":lang,"prompt":before}
    body,kind=form({k:v for k,v in say.items() if v},"file",wav.name,wav.read_bytes())
    try:
        with urllib.request.urlopen(urllib.request.Request(config.WHISPER+"/audio/transcriptions",body,{"Content-Type":kind}),timeout=1800) as r: d=json.loads(r.read())
    except urllib.error.HTTPError as e: raise RuntimeError(f"The whisper server at {config.WHISPER} says {e.code}: {e.read(300).decode('utf-8','replace')}") from e
    except (OSError,ValueError) as e: raise RuntimeError(f"The whisper server at {config.WHISPER} does not answer. Start it on that computer, then try again.") from e
    parts=[w for w in d.get("words") or [w for s in d.get("segments") or [] for w in s.get("words") or []] if (w.get("word") or "").strip()]
    if not parts and (d.get("text") or "").strip(): raise RuntimeError("The whisper server does not say when the words are spoken. Use one that knows timestamp_granularities, such as speaches or whisper.cpp's.")
    said=str(d.get("language") or lang).lower(); lang=next((c for c,n in config.LANG_NAMES.items() if n.lower()==said),said)
    gap="" if lang in ("ja","zh") or any(w["word"].startswith(" ") for w in parts) else " "  # some give words, others parts of words, where a space begins the next one
    return lang,[((gap+w["word"]).encode().decode("latin-1"),float(w["end"])) for w in parts]

def pulse(log):
    """Something that changes while ComfyUI works: how long its log is."""
    if not far(): return log.stat().st_size
    try:
        with get("/internal/logs/raw") as r: return hash(r.read())
    except (OSError,ValueError): return time.monotonic()  # shortcut: one that does not show its log counts as at work until it stops answering; use its websocket when somebody meets one that hangs
