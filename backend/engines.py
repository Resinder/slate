"""Slate Studio — engines: finds, starts, watches and stops the programs that do the work: ComfyUI (pictures, video, music,
effects) and llama.cpp's server (speech), which only runs while it is needed. server.py calls start(); until then, as in the
tests, nothing here starts or stops anything."""
import contextlib, http.client, os, re, shutil, subprocess, sys, threading, time, urllib.request
from pathlib import Path
from config import *
import models, psutil

WAIT = 300  # seconds an engine may take until it answers

def answers(url, timeout=3):
    try: urllib.request.urlopen(url,timeout=timeout).close(); return True
    except (OSError,ValueError,http.client.HTTPException): return False  # the last: on a free port the system can connect the question to itself

def comfy_python():
    """The Python that ComfyUI was installed with; Slate's own when there is no other; None without ComfyUI."""
    if not COMFY_APP: return None
    there=(COMFY_APP.parent/"python_embeded/python.exe",*(COMFY_APP/v/p for v in (".venv","venv") for p in ("Scripts/python.exe","bin/python")))
    return next((p for p in there if p.is_file()),Path(sys.executable))

def comfy_command():
    """Slate's own ComfyUI: with its own port and folders, and without add-ons. So it neither disturbs a ComfyUI the user has
    open, nor breaks on an add-on they installed."""
    (ENGINE/"user").mkdir(parents=True,exist_ok=True)
    return [comfy_python(),"-s","main.py","--port",COMFY_PORT,"--disable-auto-launch","--input-directory",COMFY_IN,"--output-directory",COMFY_OUT,"--temp-directory",ENGINE,
        "--user-directory",ENGINE/"user","--database-url",f"sqlite:///{(ENGINE/'comfy.db').as_posix()}","--disable-metadata","--fast","fp16_accumulation","cublas_ops",
        *(["--models-directory",MODELS] if MODELS!=COMFY_APP/"models" else []),"--disable-all-custom-nodes"]

def speech(name, url, sid, more=lambda: ()):
    """llama.cpp's server with the two files of a model set. It rests until somebody speaks. more: arguments that depend on this computer."""
    files=[MODELS/folder/name for s in MODEL_SETS if s["id"]==sid for _,name,folder,_ in s["files"]]
    return Engine(name,SPEECH,url+"/health",lambda: [SPEECH,"-m",files[0],"-mm",files[1],"--host","127.0.0.1","--port",url.rsplit(":",1)[1],"-np",1,"-c",4096,"--no-webui",*more()],SPEECH.parent,files,300)

def natural():
    """FireRedTTS3, in ComfyUI's Python, see natural.py."""
    files=[MODELS/folder/Path(name).name for s in MODEL_SETS if s["id"]=="natural" for _,name,folder,_ in s["files"]]
    return Engine("Natural speech",comfy_python(),NATURAL+"/health",lambda: [comfy_python(),"-I",HERE/"natural.py",NATURAL.rsplit(":",1)[1],NATURAL_HOME,MODELS/"natural"],NATURAL_HOME,[NATURAL_HOME/"fireredtts3/llm/fireredtts3_base.py",*files],300)

# the names Slate gives to what it sends to ComfyUI (pipeline.py), and those ComfyUI makes from Slate's prefixes
OURS = re.compile(r"film_.+_[0-9a-f]{6}(\.\w+)?|(slate_(music|sfx|still|talk|solid|view|way|done|depth|skin|flow[0-9a-f]{6})|film_clip)_\d{5,}(_(_n)?|_cut)?\.\w+")  # sound has no _ after its number
def tidy(age=86400):
    """What went to ComfyUI and came back is copied where it belongs; the rest can go. Only files with Slate's own names, and only
    in these two folders. age: seconds; at the start a day, in case another Slate is at work, and 0 when a job has ended."""
    for d in (COMFY_IN,COMFY_OUT):
        d.mkdir(parents=True,exist_ok=True)
        for f in d.iterdir():
            try:
                if OURS.fullmatch(f.name) and f.is_file() and (not age or time.time()-f.stat().st_mtime>age): f.unlink()
            except OSError: pass  # still open; the next time

def children(p):
    try: return p.children(recursive=True)
    except psutil.Error: return []

class Engine:
    def __init__(self, name, app, url, command, home, files=(), idle=0):
        """files: what it cannot start without. idle: seconds after its last job until it is stopped; such an engine starts with a job, not with Slate."""
        self.name,self.app,self.url,self.command,self.home,self.files,self.idle=name,app,url,command,home,files,idle; self.used=0
        self.proc=None; self.want=False; self.state="stopped"; self.error=""; self.began=self.seen=0; self.falls=0; self.lock=threading.RLock(); self.log=ENGINE/f"{name}.log"
        self.worked=self.busy=False; self.old=self.log.with_suffix(".old.log"); self.fell=(None,"")  # fell: the last run that ended by itself, and its last words
    def there(self): return bool(self.app) and all(f.exists() for f in (self.app,*self.files))
    def alive(self): return bool(self.proc) and self.proc.poll() is None
    def launch(self):
        # it shares the server's console window: closing that ends both. A window of its own opens minimized (7)
        ENGINE.mkdir(parents=True,exist_ok=True); extra={}
        if os.name=="nt": extra["startupinfo"]=subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW,wShowWindow=7)
        self.began=time.time(); self.state="starting"; self.worked=False
        with self.log.open("wb") as out: self.proc=subprocess.Popen([*map(str,self.command())],cwd=self.home,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,env={**os.environ,"PYTHONUTF8":"1"},**extra)
    def look(self):
        """What is it doing now, and does it have to be started (again)?"""
        up=answers(self.url); now=time.time()
        with self.lock:
            if up:
                self.state,self.error,self.seen="ready","",now; self.worked=True
                if now-self.began>120: self.falls=0
                if self.idle and self.alive() and now-self.used>self.idle: self.stop()  # only its own: another Slate may be using the one it started
            elif not self.want: self.state="stopped"
            elif not self.there(): self.state="missing"
            elif self.state=="failed" or self.alive() or not self.proc and now-self.seen<30: pass  # it is starting, or too busy to answer
            elif self.proc and now-self.began<20*self.falls: self.state="starting"  # it ended soon after its start: not at once again
            else:
                self.falls+=bool(self.proc); self.keep()
                if self.falls>=3: self.state="failed"; self.error=self.last_words(); return
                try: self.launch()
                except OSError as e: self.state="failed"; self.error=str(e)[:300]
    def keep(self):
        """Its program ended by itself: the next start begins a new log, so the one of a run that had worked stays beside it. One that did not even start pushes nothing out."""
        with self.lock:
            if self.proc in (None,self.fell[0]): return
            self.fell=(self.proc,self.last_words())
            try: self.worked and shutil.copyfile(self.log,self.old)
            except OSError as e: print("engines:",self.name,repr(e)[:200])
    def last_words(self):
        try: return "\n".join(re.sub(r"\x1b\[[\d;]*m","",self.log.read_text(encoding="utf-8",errors="replace")).strip().splitlines()[-6:])[-600:]
        except OSError: return ""
    def wake(self):
        with self.lock:
            if self.state in ("failed","stopped"): self.falls=0; self.proc=self.proc if self.alive() else None
            self.want=True; self.error=""
            if not self.alive(): self.state="starting"
    def stop(self):
        with self.lock:
            self.want=False; tree=[]
            for p in [psutil.Process(self.proc.pid)] if self.alive() else self.others(): tree+=[*children(p),p]
            for p in tree:
                try: p.kill()
                except psutil.Error: pass
            psutil.wait_procs(tree,timeout=15); self.proc=None; self.seen=0; self.state="stopped"; self.error=""
    def others(self):
        """Its processes when this server did not start it: an earlier one did, or the user."""
        port=int(self.url.split(":")[2].split("/")[0])
        if self.app and self.app.suffix==".exe": return [p for p in psutil.process_iter(["exe","cmdline"]) if p.info["exe"] and Path(p.info["exe"])==self.app and str(port) in (p.info["cmdline"] or [])]  # both voices run in the same program
        if not answers(self.url): return []  # another program may have this port
        def listens(p):
            try: return any(c.status==psutil.CONN_LISTEN and c.laddr.port==port for c in p.net_connections("tcp"))
            except psutil.Error: return False
        try: return [psutil.Process(c.pid) for c in psutil.net_connections("tcp") if c.pid and c.status==psutil.CONN_LISTEN and c.laddr.port==port]
        except psutil.AccessDenied: return [p for p in psutil.process_iter() if listens(p)]  # macOS tells only about our own programs, one by one

class Away(Engine):
    """One on another computer, or one that the user starts: Slate asks whether it answers, and never starts or stops it."""
    def __init__(self, name, url): super().__init__(name,None,url,None,None); self.state="starting"  # until the first look
    def there(self): return True
    def look(self):
        if answers(self.url): self.state,self.error,self.seen="ready","",time.time()
        elif time.time()-self.seen>30: self.state="failed"; self.error=f"{self.name} does not answer at {self.url}. Start it on that computer, or check the address: Slate Studio notices by itself."  # sooner: it is only busy
    def wake(self): pass
    def stop(self): pass

ALL = {"comfy":Engine("ComfyUI",COMFY_APP,COMFY+"/system_stats",comfy_command,COMFY_APP),
       "voice":speech("Speech",VOICE,"speech"), "steady":speech("Steady speech",STEADY,"steady"),
       "acting":speech("Acted speech",ACTED,"acting",lambda: ("-fit","off","-ngl",99) if models.hardware()["vram"]>=15*models.GB else ()), "natural":natural()}  # it needs 12.5 GB, and would leave some of it out to be careful
ALL|={id:Away(ALL[id].name,at+ALL[id].url.removeprefix(at)) for id,at in AFAR.items()}
VOICES = ("voice","steady","acting","natural")  # voice (VoxCPM2) can say everything and make up a voice; when they are installed, natural (FireRedTTS3) or steady (ZONOS3-Mini) says what is calm and acting (Drama 3) what is not
MISSING = {"comfy":"Slate Studio needs ComfyUI for pictures, video, music and effects, and did not find it on this computer.",
           "voice":"Slate Studio has no voice yet. Get it on the Setup page.",
           "steady":"ZONOS3-Mini is missing. Get it on the Models page.", "acting":"Drama 3 is missing. Get it on the Models page.",
           "natural":"FireRedTTS3 is missing. Get it on the Models page."}
watching = threading.Event()

def start():
    """Start ComfyUI, and keep what is started running until it is stopped."""
    def watch(e):
        while True:
            try: e.look()
            except Exception as x: print("engines:",e.name,repr(x)[:300])
            time.sleep(3)
    tidy(); wake(); watching.set()
    for e in ALL.values(): threading.Thread(target=watch,args=(e,),daemon=True).start()
def wake():
    for e in ALL.values():
        if not e.idle: e.wake()
def stop():
    """Free their memory. The next job starts what it needs."""
    for e in ALL.values(): e.stop()
def end():
    """The server ends, and with it what it started. An engine that was already there stays."""
    for e in ALL.values():
        if e.alive(): e.stop()

def ready(id, check=lambda: None):
    """Wait until an engine answers; start it when it is stopped. Raises when that does not work out. check: may raise to stop waiting."""
    e=ALL[id]; e.used=time.time()
    if not watching.is_set() or answers(e.url): return
    if isinstance(e,Away):
        for _ in range(60):  # it may be busy for a moment, or start again
            time.sleep(.5); check()
            if answers(e.url): return
        raise RuntimeError(f"{e.name} does not answer at {e.url}. Start it on that computer, then try again.")
    e.wake(); until=time.time()+WAIT
    while time.time()<until:
        check(); e.used=time.time(); e.look()
        if e.state=="ready": return
        if e.state=="missing": raise RuntimeError(MISSING[id])
        if e.state=="failed": raise RuntimeError(f"{e.name} does not start. Its last words: {e.error or 'none'}")
        time.sleep(0.5)
    raise RuntimeError(f"{e.name} did not answer within {WAIT//60} minutes. Click the engine lights (Picture, Voice, Writer), stop the engines and start them again. If that does not help, look in {e.log}.")

class Fell(RuntimeError):
    """An engine ended while it was working. Whoever asked has already tried once more."""
def fell(id, p):
    """The Fell to raise. p: the program that was asked; None when this Slate did not start it, then nobody knows its last words."""
    e=ALL[id]; code=None; said=""
    if p:
        try: code=p.wait(3)  # the connection breaks a moment before the program has ended
        except subprocess.TimeoutExpired: e.proc is p and (e.keep(),e.stop())  # it hangs: only a new start helps
        with e.lock:
            if code is not None and e.proc is p: e.keep()
            said=e.fell[1] if e.fell[0] is p else ""
    return Fell(f"{e.name} {'did not answer any more' if p and code is None else 'stopped while it was working'}{'' if code is None else f' (exit code {code})'}. Close other programs that use the graphics card, then try again. If it happens again, click the engine lights, then “Make a report”: it holds the engine's log."+(f" Its last words: {said[-250:]}" if said else ""))
def lost(id, p, why):
    """The Fell to raise when an engine still answers but has lost the graphics card: only a new program gets it back. p as in fell; one that this Slate did not start is left alone."""
    e=ALL[id]
    with e.lock:
        if p and e.proc is p and e.alive(): e.keep(); e.stop()
    return Fell(f"{e.name} lost the graphics card, as happens after sleep or when its driver starts again. Try again. If it happens again, click the engine lights and stop the engines; if that does not help, restart the computer. What is finished is kept. {e.name} said: {why[:200]}")
@contextlib.contextmanager
def asked(id):
    """Around a request to an engine: Fell when it breaks off, or when no answer comes."""
    p=ALL[id].proc; ALL[id].busy=True
    try: yield
    except (OSError,http.client.HTTPException) as x:
        if not isinstance(getattr(x,"reason",x),(ConnectionError,TimeoutError,http.client.HTTPException)): raise
        print("engines:",ALL[id].name,repr(x)[:200]); raise fell(id,p) from x
    finally: ALL[id].busy=False
def hush():
    """The user stopped the job: a voice that is speaking ends, instead of the user waiting for the end of its line. It is back within seconds."""
    for v in VOICES:
        if ALL[v].busy and ALL[v].alive(): ALL[v].stop()

def states():
    """{engine: {name, state, error}}. state: ready, starting, stopped, resting (it starts with the next job), missing or failed."""
    def state(e): return e.state if not e.idle or e.state!="stopped" else "resting" if e.there() else "missing"
    if not watching.is_set(): return {id:{"name":e.name,"state":"ready" if answers(e.url) else "stopped","error":""} for id,e in ALL.items()}
    return {id:{"name":e.name,"state":(now:=state(e)),"error":MISSING[id] if now=="missing" else e.error} for id,e in ALL.items()}

def updater():
    """ComfyUI's own program to update itself, which only its portable version has."""
    f=COMFY_APP and COMFY_APP.parent/"update"/"update_comfyui_stable.bat"; return f if f and f.is_file() else None
def update():
    """Update ComfyUI and start it again."""
    e=ALL["comfy"]; e.stop(); ENGINE.mkdir(parents=True,exist_ok=True); log=ENGINE/"update.log"
    try:
        with log.open("wb") as out:  # the argument: do not wait for a key at the end
            r=subprocess.run(["cmd","/c",updater().name,"x"],cwd=updater().parent,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,timeout=1800)
    finally: e.wake()
    if r.returncode: raise RuntimeError(f"ComfyUI's updater ended with an error. See {log}.")
