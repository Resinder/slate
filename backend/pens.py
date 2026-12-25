"""Slate Studio — which model writes and checks the pictures: one in Ollama that suits this computer, or the one the user chooses."""
import functools, json, os, urllib.error, urllib.request
import planner, reviewer
import models as M
from config import SETTINGS

# name, bytes to download, bytes of the card it takes at work. The first three write whole storyboards and tell right from wrong pictures in Slate; the
# numbers of the last two are shortcut: the size plus 2 GB, measure them when somebody has a card for them
TRIED = [("gemma4:e2b",4.6e9,3.5e9),("gemma4:e4b",6.6e9,5.4e9),("gemma4:12b",8e9,9.8e9)]
LARGER = [("gemma4:26b",18e9,20e9),("gemma4:31b",20e9,22e9)]
base = lambda: planner.LLM_BASE.removesuffix("/v1")
fixed = lambda: bool(os.getenv("SLATE_LLM_MODEL")) or not base().endswith(":11434")  # by who started Slate: not to be chosen here

def use(name):
    planner.LLM_MODEL=name
    if not os.getenv("SLATE_VLM_MODEL"): reviewer.VLM_MODEL=name
if SETTINGS.get("writer") and not fixed(): use(SETTINGS["writer"])

@functools.cache
def advised():
    """The largest of the tried ones that leaves the desktop a gigabyte of the card. Without a card the processor writes, and every gigabyte takes its time."""
    hw=M.hardware()
    if not hw["vram"]: return TRIED[1 if hw["ram"]>15e9 else 0][0]
    return next((n for n,_,need in reversed(TRIED) if M.fit(need-M.GB,hw)=="fits"),TRIED[0][0])
def settle(have):
    """Nobody chose: what is there already, before a download. have: the names of Ollama's models."""
    if fixed() or SETTINGS.get("writer"): return
    use(next((n for n in ("gemma4:12b",advised(),TRIED[1][0],TRIED[0][0]) if n in have),advised()))

def ask(path, body=None, method=None, timeout=5):
    with urllib.request.urlopen(urllib.request.Request(base()+path,body and json.dumps(body).encode(),{"Content-Type":"application/json"},method=method),timeout=timeout) as r: return r.read()
def choices():
    """[{name, size, here, fit, advised, used}]: the known ones, then what else Ollama has here that can write and see. Models that Ollama only passes on to another computer do not count as here."""
    try: here={m["name"]:m for m in json.loads(ask("/api/tags"))["models"] if not m.get("remote_host")}
    except (OSError,ValueError,KeyError,TypeError): here={}
    hw=M.hardware(); known={n:(size,M.fit(need-M.GB,hw)) for n,size,need in TRIED+LARGER}
    others=[n for n,m in here.items() if n not in known and {"completion","vision"}<=set(m.get("capabilities") or [])]; now=planner.LLM_MODEL
    if now not in known and now not in others: others.append(now)
    row=lambda n,size,fit: {"name":n,"size":here[n]["size"] if n in here else size,"here":n in here,"fit":fit,"advised":n==advised(),"used":n==now}
    return [row(n,*x) for n,x in known.items()]+[row(n,0,M.fit(here[n]["size"],hw) if n in here else "unknown") for n in sorted(others)]

def checked(name):
    """May this one be used? A model that nobody tried has to say something first: Ollama lists some that it cannot run any more."""
    if fixed(): raise M.Problem("The model was set where Slate Studio was started (SLATE_LLM_MODEL or SLATE_LLM_BASE). Change it there.")
    c=next((c for c in choices() if c["name"]==name),None)
    if not c: raise M.Problem("Ollama does not have this model.")
    if not c["here"] or name in [n for n,_,_ in TRIED+LARGER]: return
    try: planner.ollama(base(),{"model":name,"think":False,"keep_alive":0,"messages":[{"role":"user","content":"Say yes."}]},240,8)
    except OSError as e: raise M.Problem(f"This model does not work here. {str(e).splitlines()[-1][:300]}")
def remove(name):
    c=next((c for c in choices() if c["name"]==name and c["here"]),None)
    if not c: raise M.Problem("Ollama does not have this model.")
    if name in (planner.LLM_MODEL,reviewer.VLM_MODEL): raise M.Problem("Slate Studio writes with this model. Choose another one first.")
    try: ask("/api/delete",{"model":name},"DELETE",60)
    except urllib.error.HTTPError as e: raise M.Problem("Ollama says: "+planner.why(e))
    except OSError: raise M.Problem("Ollama is not running. Open it, then try again.")
