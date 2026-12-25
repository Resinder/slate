"""Slate Studio — phones: other devices in the same network that may open the pages. A phone scans a code on the Setup page
and gets a key of its own in a cookie; only its hash stays here, as with the keys of the API. Who gets in: Gate in api.py."""
import re, secrets, socket, time
import models as M, setup
from config import SETTINGS

COOKIE="slate_phone"; LASTS=600; KEEP=400*24*3600   # seconds a code can be scanned; a phone stays connected (browsers keep no cookie longer)
code={"is":"","until":0.}                           # the code on the Setup page, for one phone. In memory: a restart ends it

def on(): return bool(SETTINGS.get("phones_open"))
def knows(key): return setup.key_fits(key,"phones")
def home_only(method, path):
    """What concerns the computer itself, its programs, folders and keys, is done there: a phone sends all it says without encryption."""
    part=path.lstrip("/").split("/")[0]
    return part in ("quit","update") or part=="setup" and (method,path)!=("GET","/setup") or path.strip("/")=="models/keys" and method!="GET"

def named(agent):
    """What a browser calls the device it runs on."""
    known=(("iPhone","iPhone"),("iPad","iPad"),("Android.*Mobile","Android phone"),("Android","Android tablet"),("Windows","Windows computer"),("Mac","Mac or iPad"),("Linux","Linux computer"))
    return next((name for what,name in known if re.search(what,agent)),"A device")
def pair(said, agent):
    """The key for the phone that shows the code, or "". A code works once."""
    with M.lock:
        if not (on() and code["is"] and time.time()<code["until"] and secrets.compare_digest(said.encode(),code["is"].encode())): return ""
        code["is"]=""
    return setup.new_key(named(agent),"phones")

def drawn(text):
    """A QR code as [cells on a side, SVG path of the dark ones], with a quiet edge of four cells around it, as the standard asks."""
    import cv2  # slow to load, and only this needs it here
    m=(getattr(cv2,"QRCodeEncoder_create",None) or cv2.QRCodeEncoder.create)().encode(text); m=cv2.copyMakeBorder(m,2,2,2,2,cv2.BORDER_CONSTANT,value=255)  # OpenCV leaves two
    return [len(m),"".join(f"M{x} {y}h1v1h-1z" for y,row in enumerate(m) for x,cell in enumerate(row) if not cell)]
def ours():
    """The addresses of this computer with their names, first the one that leads to the internet: a phone is hardly in the network of a virtual machine."""
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
        try: s.connect(("192.0.2.1",9)); first=s.getsockname()[0]   # sends nothing
        except OSError: first=""
    return sorted(setup.networks().items(),key=lambda x: x[0]!=first)
def status(port, ready):
    """For the Setup page. ready: whether the server can be reached from outside already."""
    out={"on":on(),"ready":ready,"phones":setup.keys_of("phones"),"codes":[]}
    if on() and ready:
        with M.lock:
            if not code["is"] or time.time()>code["until"]-30: code.update({"is":secrets.token_urlsafe(12),"until":time.time()+LASTS})
            now=code["is"]
        # behind #, so that the code is never part of what a browser asks for
        out["codes"]=[{"name":name,"address":f"http://{a}:{port}","link":(link:=f"http://{a}:{port}/pair#{now}"),"drawn":drawn(link)} for a,name in ours()]
    return out
