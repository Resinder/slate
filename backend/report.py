"""Slate's own log, data/slate.log, and the report of a problem. The user reads it, copies it and sends it to whom they want: Slate sends it nowhere."""
import ctypes, logging, os, platform, re, sys, threading, time
from pathlib import Path
import psutil
import engines, models as M, planner, setup
from config import *

LOG=DATA/"slate.log"; MOST=1_000_000; lock=threading.Lock()
COLOUR=re.compile(r"\x1b\[[\d;]*m"); DULL=re.compile(r'INFO: .*HTTP/1\.\d" [23]\d\d')  # the pages ask every second
BROKEN=re.compile(r"(ERROR|CRITICAL)(?!: +Cancel \d)")  # how uvicorn begins a line about a problem; to cancel what still runs at the end is none

class Both:
    """What is printed goes to the log. The window, out, shows only what say() tells, and problems."""
    def __init__(self, out): self.out=out; self.rest=""
    def write(self, text):
        show=[]
        with lock:
            *lines,self.rest=(self.rest+COLOUR.sub("",text)).split("\n")
            if lines:=[l.rstrip() for l in lines if l.strip() and not DULL.match(l)]:
                show=[l for l in lines if BROKEN.match(l)]
                try:  # opened each time: a Slate that starts again and the one before it may both write
                    if LOG.is_file() and LOG.stat().st_size>MOST: os.replace(LOG,LOG.with_suffix(".old.log"))
                    with LOG.open("a",encoding="utf-8",errors="replace") as f: f.writelines(f"{time.strftime('%m-%d %H:%M:%S')} {l}\n" for l in lines)
                except OSError: show=lines  # nothing gets lost when the log cannot be written
        for l in show: print(l,file=self.out,flush=True)  # not under the lock: a window in which text is selected makes its writer wait
        return len(text)
    def __getattr__(self, name): return getattr(self.out,name)
def say(text):
    """Tell the user something in the window, in one line; the log keeps it too."""
    text=" ".join(text.split())
    if isinstance(sys.stdout,Both): print(f"  {time.strftime('%H:%M')}  {text}",file=sys.stdout.out,flush=True)
    print(text)

def hung_up(r):
    """A browser that ends a connection early, for example of a video it no longer shows. asyncio on Windows reports that as an error."""
    return bool(r.exc_info) and isinstance(r.exc_info[1],ConnectionResetError) and "_call_connection_lost" in r.getMessage()

def no_marking():
    """A click into Windows' console window marks text there, and until a key is pressed everything waits that wants to write in it: the whole of Slate. So a click does nothing."""
    if os.name!="nt": return
    k=ctypes.windll.kernel32; window=ctypes.c_void_p(k.GetStdHandle(-10)); mode=ctypes.c_ulong()
    if k.GetConsoleMode(window,ctypes.byref(mode)): k.SetConsoleMode(window,mode.value&~0x40|0x80)  # without quick edit; 0x80: this counts
def keep():
    no_marking(); DATA.mkdir(exist_ok=True); sys.stdout,sys.stderr=Both(sys.stdout),Both(sys.stderr); logging.getLogger("asyncio").addFilter(lambda r: not hung_up(r))
    print(f"\n  SLATE STUDIO\n\n  Open it   http://127.0.0.1:{setup.PORT}\n  End it    close this window\n  Details   {LOG}\n",file=sys.stdout.out,flush=True); say("Slate Studio starts")
    if setup.ASKED and setup.ASKED!=str(setup.PORT): say(f"SLATE_PORT is “{setup.ASKED}”, which Slate Studio cannot use: it takes {setup.PORT}. Choose a number from 1024 to 65535, but not {COMFY_PORT} to {COMFY_PORT+3}.")

def tail(f, n):
    try:
        with f.open("rb") as x: x.seek(max(0,f.stat().st_size-40_000)); return COLOUR.sub("",x.read().decode("utf-8","replace")).strip().splitlines()[-n:]
    except OSError: return []
def clean(text):
    """Without keys, and without the name of the user, which stands in most paths on Windows."""
    for key in (*M.stored("keys.json").values(),planner.LLM_KEY):
        if isinstance(key,str) and len(key)>7: text=text.replace(key,"***")
    text=re.sub(r"(?i)(bearer |(?:token|key|secret|password)[\"']?\s*[=:]\s*[\"']?)[\w.~+/-]{8,}",r"\1***",text)
    home=r"[\\/]+".join(map(re.escape,re.split(r"[\\/]+",str(Path.home())))); return re.sub(home,"~",text,flags=re.I if os.name=="nt" else 0)

def text(version, failed):
    gb=lambda b: f"{b/2**30:.1f} GB"; hw=M.hardware(); ram=psutil.virtual_memory(); w=setup.writer(); card=setup.card()
    out=[f"Slate Studio {version[0][:7] or 'of an unknown version'} {version[1]}".strip(),f"{platform.platform()}, Python {platform.python_version()}",
         f"Graphics card: {hw['gpu'] or 'not known'}, {gb(hw['vram'])}"+(f", driver for CUDA {card[0]}" if card else ""),
         f"Memory: {gb(ram.available)} of {gb(ram.total)} free. Disk: {gb(setup.disk(OUTDIR))} free for films, {gb(setup.disk(MODELS))} for models"]
    out+=[f"{e['name']}: {e['state']}" for e in engines.states().values()]
    out.append(f"Writer: {w['model']}, "+("not running" if not w["running"] else "ready" if w["has"] else "its model is missing"))
    if missing:=setup.needs()+[what for what,_ in setup.windows()]: out.append("Missing: "+", ".join(missing))
    for j in failed: out.append(f"Failed: {' '.join(filter(None,(j.get('kind') or 'job',j.get('what'))))} at “{j['step']}”: {j['error']}")
    for name,f,n in (("slate.log",LOG,60),*((f.name,f,25) for e in engines.ALL.values() for f in (e.log,e.old))):  # old: of the last run that fell
        if lines:=tail(f,n): out+=["",f"--- {name}, until {time.strftime('%m-%d %H:%M',time.localtime(f.stat().st_mtime))}",*lines]
    return clean("\n".join(out))
