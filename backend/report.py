"""Slate's own log, data/slate.log, and the report of a problem. The user reads it, copies it and sends it to whom they want: Slate sends it nowhere."""
import os, platform, re, sys, threading, time
from pathlib import Path
import psutil
import engines, models as M, planner, setup
from config import *

LOG=DATA/"slate.log"; MOST=1_000_000; lock=threading.Lock()
COLOUR=re.compile(r"\x1b\[[\d;]*m"); DULL=re.compile(r'INFO: .*HTTP/1\.\d" [23]\d\d')  # the pages ask every second

class Both:
    """The window of Slate and the log: a window that closes takes the reason with it."""
    def __init__(self, out): self.out=out; self.rest=""
    def write(self, text):
        n=self.out.write(text)
        with lock:
            *lines,self.rest=(self.rest+COLOUR.sub("",text)).split("\n")
            if lines:=[l.rstrip() for l in lines if l.strip() and not DULL.match(l)]:
                try:  # opened each time: a Slate that starts again and the one before it may both write
                    if LOG.is_file() and LOG.stat().st_size>MOST: os.replace(LOG,LOG.with_suffix(".old.log"))
                    with LOG.open("a",encoding="utf-8",errors="replace") as f: f.writelines(f"{time.strftime('%m-%d %H:%M:%S')} {l}\n" for l in lines)
                except OSError: pass
        return n
    def __getattr__(self, name): return getattr(self.out,name)
def keep():
    DATA.mkdir(exist_ok=True); sys.stdout,sys.stderr=Both(sys.stdout),Both(sys.stderr); print("Slate Studio starts")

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
    for name,f,n in (("slate.log",LOG,60),*((e.log.name,e.log,25) for e in engines.ALL.values())):
        if lines:=tail(f,n): out+=["",f"--- {name}",*lines]
    return clean("\n".join(out))
