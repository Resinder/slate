"""Slate Studio — phones: other devices in the same network that may open the pages. A device scans a code on the Setup page, or types it,
and gets a key of its own in a cookie; only its hash stays here, as with the keys of the API. Who gets in: Gate in api.py."""
import contextvars, hmac, os, re, secrets, socket, sys, threading, time
import psutil
import models as M, report, setup
from config import SETTINGS

COOKIE="slate_phone"; LASTS=600; KEEP=400*24*3600   # seconds a code can be scanned; a phone stays connected (browsers keep no cookie longer)
LETTERS="ABCDEFGHJKMNPQRSTUVWXYZ23456789"; TRIES=5    # of the code to type: nothing that looks like something else, and how many wrong ones end it
# the code on the Setup page, for one device: is: in the link, typed: the short one, own: whether that device may delete. In memory: a restart ends it
code={"is":"","typed":"","until":0.,"own":False,"wrong":0,"guessed":False}

HERE="the computer with Slate Studio"
asks=contextvars.ContextVar("asks",default=None)  # the connected device that a request comes from; None: this computer, or an app with a key
def asking(): d=asks.get(); return d and {"id":d["id"],"name":d["name"]}
def other(by):
    """The name of the device that ordered something, by what asking() said then; "" when it is the one that asks now."""
    if (by or {}).get("id")==(asking() or {}).get("id"): return ""
    return next((x["name"] for x in SETTINGS.get("phones",[]) if x["id"]==by["id"]),by["name"]) if by else HERE
def on(): return bool(SETTINGS.get("phones_open") or setup.HOST)
def who(key):
    """The connected device that has this key, or None."""
    is_it=setup.digest(key); return next(iter([x for x in SETTINGS.get("phones",[]) if hmac.compare_digest(x["hash"],is_it)]),None)  # a list: all are compared, whichever fits
def deletes(device): return device.get("own",True)  # those from before there was a choice go on as they were
def devices(): return [{**{k:x[k] for k in ("id","name","at")},"own":deletes(x)} for x in SETTINGS.get("phones",[])]
def change(id, name=None, own=None):
    new={**({"name":name.strip()[:60]} if name and name.strip() else {}),**({} if own is None else {"own":own})}
    with M.lock: setup.save(phones=[{**x,**new} if x["id"]==id else x for x in SETTINGS.get("phones",[])])
def is_delete(method, path):
    """What a device may do only when it may delete. A note on a film is no work that is lost."""
    path=path.strip("/"); return method=="DELETE" and not re.fullmatch(r"film/[^/]+/notes/[^/]+",path) or path=="models/delete"
def home_only(method, path):
    """What concerns the computer itself, its programs, folders and keys, is done there: a phone sends all it says without encryption."""
    part=path.lstrip("/").split("/")[0]
    return part in ("quit","update") or part=="setup" and (method,path)!=("GET","/setup") or path.strip("/")=="models/keys" and method!="GET"

def named(agent):
    """What a browser calls the device it runs on."""
    known=(("iPhone","iPhone"),("iPad","iPad"),("Android.*Mobile","Android phone"),("Android","Android tablet"),("Windows","Windows computer"),("Mac","Mac or iPad"),("Linux","Linux computer"))
    return next((name for what,name in known if re.search(what,agent)),"A device")
def _new(lasts=LASTS, own=False): code.update({"is":secrets.token_urlsafe(12),"until":time.time()+lasts,"own":own}); _new_typed(False)
def _new_typed(guessed): code.update(typed="".join(secrets.choice(LETTERS) for _ in range(8)),wrong=0,guessed=guessed)
def pair(said, agent):
    """The key for the device that shows the code, or "". A code works once. Wrong ones count for the whole computer, not for an address, and end the one to type; that in the link is too long to guess, so nobody can shut out a phone that scans."""
    same=lambda a,b: bool(b) and secrets.compare_digest(a.encode(),b.encode())
    with M.lock:
        if not on() or time.time()>=code["until"]: return ""
        fits=same(said,code["is"]) or same(re.sub(r"[\s-]","",said).upper(),code["typed"]); own=code["own"]
        if fits: code.update({"is":"","typed":"","until":0.,"own":False})
        else:
            code["wrong"]+=1
            if code["wrong"]>=TRIES: code["typed"]=""
        ended=not code["typed"]
    key=setup.new_key(named(agent),"phones",own=own) if fits else ""
    if ended and setup.HOST: announce()
    return key
def announce():
    """With SLATE_HOST there may be no screen, and so no Setup page: the window and the log say the code, always one, for whoever can read them."""
    with M.lock: _new(KEEP,own=True); now=spelled()
    report.say(f"To connect a device, open the address of this computer on it and type this code, which works once: {now}")
def spelled(): return f"{code['typed'][:4]}-{code['typed'][4:]}"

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
    return sorted(((a,name,kind(a,name)) for a,name in setup.networks().items()),key=lambda x: (KINDS.index(x[2]),x[0]!=first))
KINDS=("","virtual","vpn")
def kind(address, name):
    """What only looks like a network card: another device does not reach this computer there. A VPN often leads to the internet, so the way there does not tell."""
    if re.search(r"vpn|warp|tailscale|zerotier|hamachi|wireguard|nordlynx|mullvad|^(tun|tap|wg|ppp|utun|zt)",name,re.I) or any(a.address==address and a.netmask=="255.255.255.255" for some in psutil.net_if_addrs().values() for a in some): return "vpn"
    return "virtual" if re.search(r"docker|vethernet|vmware|vmnet|virtualbox|hyper-v|wsl|^(br-|veth|virbr|podman|cni|lxc)",name,re.I) else ""
mine={}  # name: how this computer is called in its network, when that leads here
def local():
    """name.local, or "" as long as it is not known to lead here. Looking it up can take seconds, so it happens beside."""
    def look():
        name=socket.gethostname().split(".")[0].lower()+".local"
        try: mine["name"]=name if {x[4][0] for x in socket.getaddrinfo(name,None,socket.AF_INET)}&{*setup.networks()} else ""
        except (OSError,UnicodeError): pass
    if "name" not in mine: mine["name"]=""; threading.Thread(target=look,daemon=True).start()
    return mine["name"]
def firewall(port):
    """What lets others in when the firewall of Windows does not. A rule that blocks, which "Cancel" in its question makes, counts more than one that allows. The user runs it: it needs an administrator."""
    if os.name!="nt": return ""
    program=sys.executable.replace("'","''")
    return (f"Get-NetFirewallApplicationFilter -Program '{program}' -ErrorAction SilentlyContinue | Get-NetFirewallRule | Where-Object Action -eq Block | Disable-NetFirewallRule; "
        f"New-NetFirewallRule -DisplayName 'Slate Studio' -Direction Inbound -Action Allow -Protocol TCP -LocalPort {port} -Profile Private")
def for_own(own):
    with M.lock: code["own"]=own
def status(port, ready):
    """For the Setup page. ready: whether the server can be reached from outside already."""
    out={"on":on(),"ready":ready,"phones":devices(),"fixed":bool(setup.HOST),"codes":[]}
    if on() and ready:
        with M.lock:
            if not code["is"] or time.time()>code["until"]-30: _new(own=code["own"])
            if not code["typed"]: _new_typed(True)
            now=code["is"]; out.update(typed=spelled(),own=code["own"],guessed=code["guessed"])
        # behind #, so that the code is never part of what a browser asks for
        out.update(local=(name:=local()) and f"http://{name}:{port}",firewall=firewall(port))
        out["codes"]=[{"name":name,"kind":what,"address":f"http://{a}:{port}","link":(link:=f"http://{a}:{port}/pair#{now}"),"drawn":drawn(link)} for a,name,what in ours()]
    return out
