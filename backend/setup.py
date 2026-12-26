"""Slate Studio — setup: what this computer still needs to make films, and getting it. ComfyUI, the speech
engine and the writer's model go through the download list of models.py, like the models. Also where programs and models are kept,
and who may use the API from another computer."""
import functools, hashlib, hmac, json, os, platform, re, secrets, shutil, socket, subprocess, sys, tarfile, time, urllib.error, urllib.request, uuid, zipfile
from pathlib import Path
import animate, config, draw, dub, engines, pens, planner
import models as M
import remote
from config import *
import psutil

HOME = STATE  # ComfyUI comes here, where config.find_comfy looks
RELEASE = "https://api.github.com/repos/Comfy-Org/ComfyUI/releases/latest"
LLAMA = "https://github.com/ggml-org/llama.cpp/releases/download/b13642/"  # one version that was tried, for every graphics card with Vulkan
SPEECH_BUILDS = {  # (system, processor): file, bytes, SHA-256
    ("Windows","AMD64"):("llama-b13642-bin-win-vulkan-x64.zip",31e6,"bc28e0f0d391e16449a807cea6ff3ab49b036aaab85c621f5e629d81a30db3b8"),
    ("Windows","ARM64"):("llama-b13642-bin-win-vulkan-arm64.zip",20e6,"561f0c28623f736c405e1cbb3bd2ee2d87a55532c8a3cdb24515713319bdf48d"),
    ("Linux","x86_64"):("llama-b13642-bin-ubuntu-vulkan-x64.tar.gz",29e6,"67486149d89cde5212721e86f3fb8fa10a6f9355162f908f5e93db69fb76d1bc"),
    ("Darwin","arm64"):("llama-b13642-bin-macos-arm64.tar.gz",17904610,"cd5db71ee7df422755713c3d94a3efd8d4bc4c4f58b8ec16f9dc8df11273ebcc")}
FAST_BUILDS = {  # the same version for NVIDIA cards, which Drama 3 needs: 6 seconds a line instead of 40. (system, CUDA of the driver): the program, CUDA itself
    ("Windows",13):(("llama-b13642-bin-win-cuda-13.5-x64.zip",241009199,"2fa85fb5593f1daefea0840b6650944f652e2bca9d2496c9aaf0e24f5def2547"),("cudart-llama-bin-win-cuda-13.5-x64.zip",426314199,"c2bf4cc202bfbaaa7a0b75f5082457c3811326947bb216059b72839d844e9cba")),
    ("Windows",12):(("llama-b13642-bin-win-cuda-12.4-x64.zip",409743182,"0bd93a63cb6f7bdaf1e2d30bccce1588f92619a384e9ae48468dfacf44ab8087"),("cudart-llama-bin-win-cuda-12.4-x64.zip",391443627,"8c79a9b226de4b3cacfd1f83d24f962d0773be79f1e7b75c6af4ded7e32ae1d6")),
    ("Linux",13):(("llama-b13642-bin-ubuntu-cuda-13.5-x64.tar.gz",238999946,"5c0d6f223ecab5d46a79c13ada7d3f848c48f9ddb5276afb84a2ba3cfbfd7c4f"),("cudart-llama-b13642-bin-ubuntu-cuda-13.5-x64.tar.gz",444080023,"90ec1ecef455dd16e0f9e92dda338640f2fa99faf909dbb1511318e496aedca6")),
    ("Linux",12):(("llama-b13642-bin-ubuntu-cuda-12.8-x64.tar.gz",255008112,"2ade6d789400b144faccb10ebfdaf339ca1cc4c6a0e1366244377680ee0c3ec2"),("cudart-llama-b13642-bin-ubuntu-cuda-12.8-x64.tar.gz",594379551,"54fdc5128cff21c46949e8ce32947241d6024af218bf612b7c17e48149657f8c"))}
_WHISPER="https://github.com/ggml-org/whisper.cpp/releases/download/b5907/whisper-bin-"; _SHERPA="https://github.com/k2-fsa/sherpa-onnx/releases/download/"
DUB_BUILDS = {  # what dub.TOOLS are in: address, bytes, SHA-256. MT: needs nothing else on Windows
    ("Windows","AMD64"):{"whisper":(_WHISPER+"x64.zip",9168428,"ecca07b277d943e9b9f4712856a144b857271a6b333104e511e1988e80db582b"),
        "sherpa":(_SHERPA+"v2.0.4/sherpa-onnx-v2.0.4-win-x64-shared-MT-Release-no-tts.tar.bz2",32427158,"156c0bc9d11c2e487988af145b1884e52b407930e4fbe5f0ff16fb65c7a639a8")},
    ("Windows","ARM64"):{"whisper":(_WHISPER+"win-cpu-arm64.zip",4379517,"4e522946827dcbc517d3cd7ee8d6cfe760e8143076924ac8513622694aa3ccfd"),
        "sherpa":(_SHERPA+"v2.0.4/sherpa-onnx-v2.0.4-win-arm64-shared-MT-Release-no-tts.tar.bz2",30531720,"ccf41308d53f7ffea7b17a8c41d8e0022b81be7500f80ed53b5bc01659414912")},
    ("Linux","x86_64"):{"whisper":(_WHISPER+"ubuntu-x64.tar.gz",10413708,"a6199027fe5b4239c84171d2bca4c0ff44ec86a515494d5a39b237b212d429bd"),
        "sherpa":(_SHERPA+"v2.0.4/sherpa-onnx-v2.0.4-linux-x64-shared-no-tts.tar.bz2",41877951,"cfcec5d93bf52bd3d4653fe766a6cf6018ca2986563a4245617b9353c1eb1327")}}
DUB_PARTS = {  # the same on every computer
    "segmentation":(_SHERPA+"speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2",6958444,"24615ee884c897d9d2ba09bb4d30da6bb1b15e685065962db5b02e76e4996488"),
    "embedding":(_SHERPA+"speaker-recongition-models/wespeaker_en_voxceleb_resnet34_LM.onnx",26530589,"ce2c5db3fb2c438f1d58de35577c951bc27ea0d41ef74968de4a480a1a59e39b")}
# one commit of its makers' code. It gives transformers `past_key_values`, which version 5.40 drops, and ComfyUI does not say which version it wants: before that one
# comes to people, take a newer commit here, with its sum, or cure it in natural.py. test_natural.py says when it is there
NATURAL_CODE = "https://github.com/FireRedTeam/FireRedTTS3/archive/7a1f3a7282ff184cc1c7f070556baaf5f08b5216.tar.gz"
NATURAL_SUM = "7f78abbfa7c950da2d5ba59e6feb001ebc3d58671c340559622d2b4f365d7e03"  # of its Python files, see unpack_natural
OLLAMA = planner.LLM_BASE.removesuffix("/v1")
NEWEST = "https://github.com/Comfy-Org/ComfyUI/releases/latest"  # leads to the page of the newest version. Not the API: it takes only a few questions an hour from one address
SOURCE = "https://github.com/Comfy-Org/ComfyUI/archive/refs/tags/{}.tar.gz"
TORCH = "https://download.pytorch.org/whl/"
UNPACKED = (9 if os.name=="nt" else 13)*M.GB  # what ComfyUI with its Python takes (7.3 GB on Linux), what pip keeps of it meanwhile, and some room
changed = lambda: None  # web/studio.py: start Slate again, so that it finds what is new

# ---------------- what is there ----------------
def writer():
    """Does the writer answer, and does it have the model Slate asks for?"""
    try:
        with urllib.request.urlopen(urllib.request.Request(planner.LLM_BASE+"/models",headers={"Authorization":"Bearer "+planner.LLM_KEY}),timeout=3) as r: have=[m["id"] for m in json.loads(r.read())["data"] or []]
    except urllib.error.HTTPError: return {"running":True,"has":True,"model":planner.LLM_MODEL}  # another service, which does not list its models
    except (OSError,ValueError,KeyError,TypeError): return {"running":False,"has":False,"model":planner.LLM_MODEL}
    pens.settle(have); return {"running":True,"has":planner.LLM_MODEL in have or planner.LLM_MODEL+":latest" in have,"model":planner.LLM_MODEL}
def needs():
    """What no film can be made without, and is missing."""
    if remote.unknown(): return []
    return [k for k,there in (("comfyui",COMFY_APP or remote.far()),("picture",M.has("picture") or draw.usable()),("video",M.has("video") or animate.usable())) if not there]
def disk(folder):
    """The free space where this folder is, or will be."""
    folder=Path(folder)
    while not folder.is_dir() and folder!=folder.parent: folder=folder.parent
    try: return shutil.disk_usage(folder).free
    except OSError: return 0
def disks():
    if os.name!="nt": return [{"path":f,"free":disk(f)} for f in dict.fromkeys([str(Path.home()),*(p.mountpoint for p in psutil.disk_partitions() if p.fstype and os.path.isdir(p.mountpoint) and os.access(p.mountpoint,os.W_OK))])]  # not those of the system
    return [{"path":p.mountpoint,"free":disk(p.mountpoint)} for p in psutil.disk_partitions() if p.fstype and "cdrom" not in p.opts and "ro" not in p.opts.split(",")]
@functools.cache
def card():
    """(newest CUDA that the driver knows, what the card can do) of an NVIDIA card, or None. 0: the driver does not say."""
    say=lambda *a: subprocess.run(["nvidia-smi",*a],capture_output=True,text=True,timeout=10).stdout
    try: can=float(say("--query-gpu=compute_cap","--format=csv,noheader").split()[0]); cuda=re.search(r"CUDA[\w ]*Version: *(\d+)",say()); return int(cuda[1]) if cuda else 0,can
    except (OSError,ValueError,IndexError,subprocess.TimeoutExpired): return None
def windows():
    """What this Windows lacks for the engines, which neither they nor Slate bring along: [(what, where to get it)]."""
    if os.name!="nt": return []
    lacks=[]; arch="arm64" if platform.machine()=="ARM64" else "x64"
    if not (Path(os.environ["SYSTEMROOT"])/"System32/msvcp140.dll").is_file(): lacks.append(("runtime",f"https://aka.ms/vc14/vc_redist.{arch}.exe"))
    # the ComfyUI that Slate installs is made for CUDA 13; another one may be made for an older driver
    if (not COMFY_APP or COMFY_APP.parent==HOME/"ComfyUI_windows_portable") and card() and 0<card()[0]<13 and package()=="nvidia": lacks.append(("driver","https://www.nvidia.com/drivers"))
    return lacks
def shortcut(*to):
    """Slate Studio on the desktop and in the Start menu, with its icon. to: another folder."""
    if os.name!="nt": raise M.Problem("Slate Studio makes shortcuts on Windows only.")
    try: r=subprocess.run(["powershell","-NoProfile","-ExecutionPolicy","Bypass","-File",config.HERE.parent/"tools/make_shortcut.ps1",*to],stdin=subprocess.DEVNULL,capture_output=True,text=True,errors="replace",timeout=60)
    except (OSError,subprocess.TimeoutExpired) as e: raise M.Problem(f"The shortcut could not be made: {e}")
    if r.returncode: raise M.Problem("Windows did not let Slate Studio make the shortcut: "+r.stderr.strip()[:200])
def status():
    return {"lacks":[{"what":w,"get":g} for w,g in windows()],"windows":os.name=="nt","cannot":"" if COMFY_APP or remote.far() else cannot(),"home":str(HOME),"comfyui":COMFY if remote.far() else str(COMFY_APP or ""),"afar":sorted(AFAR),"models":str(MODELS),"writer":{**(w:=writer()),"ollama":OLLAMA.endswith(":11434"),"choices":pens.choices() if w["running"] and not pens.fixed() else []},
        "found":bool(not COMFY_APP and not remote.far() and config.find_comfy()),  # installed since Slate started
        "own":{k:SETTINGS.get(k,"") for k in ("comfyui","models")},"free":disk(MODELS),"disks":disks()}

# ---------------- where things are ----------------
def save(**values):
    M.store("settings.json",{k:v for k,v in {**SETTINGS,**values}.items() if v}); SETTINGS.update(values)  # in this order: what could not be saved does not count
def writable(folder):
    try: folder.mkdir(parents=True,exist_ok=True); test=folder/"slate_test.tmp"; test.write_bytes(b""); test.unlink()
    except OSError: raise M.Problem("Slate Studio cannot write in this folder. Choose another one.")
def set_folders(folders):
    """The user says where the programs are and where the models go; an empty folder lets Slate look for itself again."""
    folders={k:str(v).strip().strip('"') for k,v in folders.items() if k in ("comfyui","models")}
    if any(d["status"]=="running" for d in M.DOWNLOADS.values()): raise M.Problem("Something is being downloaded. Stop it, or wait until it is there, and then change the folder.")
    if any(f and not Path(f).is_absolute() for f in folders.values()): raise M.Problem("Give the whole path, for example D:\\AI\\models." if os.name=="nt" else "Give the whole path, for example /home/you/models.")
    if folders.get("comfyui") and not comfy_in(folders["comfyui"]): raise M.Problem("There is no ComfyUI in this folder. It is the folder that holds main.py, or the one above it.")
    if folders.get("models"): writable(Path(folders["models"]))
    save(**folders); changed()
def set_writer(name): pens.checked(name); save(writer=name); pens.use(name)

# ---------------- other computers: keys for the API, and phones (phones.py) ----------------
HOST=os.environ.get("SLATE_HOST","").strip()  # for a server without a screen: where to listen, whatever the settings say
def usable(port):
    """The port that was asked for, else 7860: below 1024 the system may refuse it, and four belong to the engines."""
    return int(port) if re.fullmatch("[0-9]{4,5}",port) and 1024<=int(port)<65536 and int(port) not in range(COMFY_PORT,COMFY_PORT+4) else 7860
ASKED=os.environ.get("SLATE_PORT","").strip(); PORT=usable(ASKED)  # not in the settings: the start scripts need it too, and nobody can open Setup while the port is taken
def listens():
    """The address the server listens on: this computer alone, or its networks as well."""
    return HOST or "0.0.0.0" if HOST or SETTINGS.get("api_open") or SETTINGS.get("phones_open") else "127.0.0.1"
def networks():
    """The addresses of this computer, each with the name of its network connection."""
    up={n for n,s in psutil.net_if_stats().items() if s.isup}; all=[(a.address,n) for n,some in psutil.net_if_addrs().items() if n in up for a in some if a.family==socket.AF_INET]
    return {ip:n for ip,n in all if not ip.startswith(("127.","169.254."))}
def keys_of(kind):
    """The keys in this list of the settings, without their hashes."""
    return [{k:x[k] for k in ("id","name","at")} for x in SETTINGS.get(kind,[])]
def api_status(): return {"on":bool(SETTINGS.get("api_open")),"keys":keys_of("api_keys"),"addresses":[*networks()]}
def digest(key): return hashlib.sha256(key.encode()).hexdigest()  # enough without salt: a key is 32 random bytes, not a password
def new_key(name, kind="api_keys", **more):
    key="slate_"+secrets.token_urlsafe(32)
    with M.lock: save(**{kind:[*SETTINGS.get(kind,[]),{"id":uuid.uuid4().hex[:12],"name":name.strip()[:60],"hash":digest(key),"at":time.time(),**more}]})
    return key
def remove_key(id, kind="api_keys"):
    with M.lock: save(**{kind:[x for x in SETTINGS.get(kind,[]) if x["id"]!=id]})
def key_fits(key, kind="api_keys"):
    is_it=digest(key); return any([hmac.compare_digest(x["hash"],is_it) for x in SETTINGS.get(kind,[])])  # a list: all are compared, whichever fits

# ---------------- getting what is missing ----------------
def package():
    """The portable ComfyUI for the graphics card in this computer, as its releases call them."""
    if platform.machine()=="ARM64": return "nvidia_arm64"
    if card(): return "nvidia" if card()[1]>=7.5 else "nvidia_cu126"  # GTX 10 series and older
    try: cards=subprocess.run(["powershell","-NoProfile","-Command","(Get-CimInstance Win32_VideoController).Name"],capture_output=True,text=True,timeout=30).stdout
    except (OSError,subprocess.TimeoutExpired): cards=""
    return "amd" if "Radeon" in cards else "intel" if "Arc" in cards else "nvidia"

def wheels():
    """Where pip finds the PyTorch for this computer, when it is not Windows. Problem: ComfyUI would not run on it."""
    if platform.system()=="Darwin":
        if platform.machine()!="arm64": raise M.Problem("ComfyUI needs a Mac with an Apple chip, M1 or newer.")
        return "https://pypi.org/simple"
    if card(): return TORCH+("cu126" if card()[1]<7.5 or 0<card()[0]<13 else "cu130")  # an old card or an old driver
    makers={f.read_text().strip() for f in Path("/sys/class/drm").glob("card*/device/vendor")}
    if "0x10de" in makers: raise M.Problem("The driver of your NVIDIA card is missing. Install it with your system's own tools, restart the computer, then come back here.")
    if "0x1002" in makers: return TORCH+"rocm7.2"
    raise M.Problem("Slate Studio found no NVIDIA or AMD graphics card, and can only install ComfyUI for these. For another one, install it as its site describes.")
def cannot():
    """Why Slate cannot install ComfyUI here, or nothing."""
    try: os.name=="nt" or wheels(); return ""
    except M.Problem as e: return str(e)

@functools.cache
def fast():
    """The speech engine's files for this computer's NVIDIA card, or () when there is none that they run on."""
    if platform.machine() not in ("AMD64","x86_64") or not card(): return ()
    cuda,can=card(); return FAST_BUILDS.get((platform.system(),13 if cuda>=13 and can>=7.5 else 12),()) if cuda>=12 and can>=5 else ()
def fast_here(): return any(SPEECH.parent.glob("*ggml-cuda*"))

def get(what):
    """Put it on the download list."""
    if what=="comfyui":
        if COMFY_APP or remote.far(): raise M.Problem("ComfyUI is already here.")
        if cannot(): raise M.Problem(cannot())
        if disk(HOME)<UNPACKED: raise M.Problem(f"ComfyUI needs {UNPACKED//M.GB} GB on the disk that Slate Studio is on. Make room, or install it elsewhere and tell Slate Studio the folder.")
        if os.name!="nt": tag=newest(); return M.add("ComfyUI",SOURCE.format(tag),0,"","",None,tag,"comfyui")
        r,_=M.fetch_json(RELEASE); name=f"ComfyUI_windows_portable_{package()}.7z"; a=next((a for a in r["assets"] if a["name"]==name),None)
        if not a or not a["browser_download_url"].startswith("https://github.com/"): raise M.Problem("The newest ComfyUI has no download for this computer. Try again in a few hours.")
        M.add("ComfyUI",a["browser_download_url"],a["size"],(a.get("digest") or "").removeprefix("sha256:"),"",None,f"{r['tag_name']} for {name[25:-3].replace('_',' ')}","comfyui")
    elif what=="speech":
        file,size,sha=SPEECH_BUILDS.get((platform.system(),platform.machine()),("",0,""))
        if not file: raise M.Problem("There is no speech engine for this kind of computer yet. You can record the narration yourself.")
        M.add("Speech engine",LLAMA+file,int(size),sha,"",None,"llama.cpp","speech")
    elif what=="fast":
        for file,size,sha in fast(): M.add("Speech engine for NVIDIA cards",LLAMA+file,size,sha,"",None,file,"fast")
    elif what=="dub":
        parts=DUB_BUILDS.get((platform.system(),platform.machine()))
        if not parts: raise M.Problem("Slate Studio cannot dub on this kind of computer yet.")
        for part,(url,size,sha) in {**parts,**DUB_PARTS}.items():
            if not dub.tool(part): M.add("Dubbing",url,size,sha,"",None,part,"dub")
    elif what=="natural":
        if not card(): raise M.Problem("FireRedTTS3 needs an NVIDIA card.")
        M.add("FireRedTTS3",NATURAL_CODE,0,"","",None,"its program","natural")
    elif what=="writer":
        if not writer()["running"]: raise M.Problem("Ollama is not running. Install or open it, and try again.")
        if not pens.fixed(): save(writer=planner.LLM_MODEL)  # what was downloaded stays the choice, also when this computer gets another card
        M.add("The writer",f"{OLLAMA}/api/pull#{planner.LLM_MODEL}",0,"","",None,planner.LLM_MODEL,"writer")
    else: raise M.Problem("Unknown download.")

def move(folder, to):
    """Windows' virus scanner still holds files that have just been written."""
    for n in range(10):
        try: return os.rename(folder,to)
        except PermissionError:
            if n==9: raise
            time.sleep(2)

def unpack_comfy(part, d):
    if os.name!="nt": return build_comfy(part,d)
    d["step"]="Unpacking. This takes a few minutes"; to=HOME/"ComfyUI_windows_portable"; new=HOME/"ComfyUI.new"; shutil.rmtree(new,ignore_errors=True)
    if to.exists(): raise M.Problem(f"There is already a folder {to}, but no working ComfyUI in it. Rename or delete it, then try again.")
    new.mkdir()
    r=subprocess.run([Path(os.environ["SYSTEMROOT"])/"System32/tar.exe","-xf",part,"-C",new],capture_output=True,text=True,errors="replace")
    app=comfy_in(new)
    if r.returncode or not app:
        print("unpack:",r.stderr[-600:]); shutil.rmtree(new,ignore_errors=True)
        raise M.Problem(f"This Windows cannot unpack ComfyUI. Unpack {part} into {HOME} with 7-Zip (7-zip.org); Slate Studio finds it there.")
    comfy_is(app.parent,to,part)
def build_comfy(part, d):
    """Linux and macOS have no package that is ready to run: ComfyUI's source, with a Python of its own beside it. False: stopped."""
    to=HOME/"ComfyUI"; new=HOME/"ComfyUI.new"
    if to.exists(): raise M.Problem(f"There is already a folder {to}, but no working ComfyUI in it. Rename or delete it, then try again.")
    app=source(part,new,d)
    # everything beside it, and moved when it is complete: half an installation would be taken for a ComfyUI. The Python can be moved, only programs like bin/pip know their old place
    pip=pip_of(app)
    try:
        for step,command in (*(("Preparing its Python",c) for c in python_of(app,new/"tmp"/"uv")),("PyTorch",[*pip,"--index-url",wheels(),"torch","torchvision"]),("What else it needs",[*pip,"-r",app/"requirements.txt"])):
            if not worked(command,step,d,new/"tmp"): return False
        comfy_is(app,to,part)
    finally: shutil.rmtree(new,ignore_errors=True)
def newest():
    with M.ask(NEWEST) as r: tag=r.url.rsplit("/",1)[1]
    if not re.fullmatch("v[0-9.]+",tag): raise M.Problem("GitHub did not say which ComfyUI is the newest. Try again in an hour.")
    return tag
def source(part, new, d):
    d["step"]="Unpacking"; unpack(part,new); app=next((f.parent for f in new.glob("*/main.py")),None)
    return app or damaged(part,new)
def python_of(app, uv, version=sys.version_info):
    """The commands that make its Python: like Slate's own, or, when ComfyUI's packages do not support that one (3.12 to 3.14 as its README says), a 3.13 that uv gets."""
    if (3,12)<=version[:2]<=(3,14): return [[sys.executable,"-I","-m","venv",app/".venv"]]
    return [[sys.executable,"-I","-m","pip","install","--no-input","--disable-pip-version-check","--progress-bar","off","--target",uv,"uv"],
        [uv/"bin/uv","venv","--no-config","--managed-python","--python","3.13","--seed",app/".venv"]]
def pip_of(app): return [app/".venv/bin/python","-I","-m","pip","install","--no-input","--disable-pip-version-check","--progress-bar","off"]
def built():
    """Is the ComfyUI here one that build_comfy made?"""
    return COMFY_APP==HOME/"ComfyUI" and (COMFY_APP/".venv/bin/python").exists() and not (COMFY_APP/".git").exists()
def renew_comfy(j):
    """The newest ComfyUI over the one that build_comfy made; models and add-ons in its folder stay. Its packages come first: without them the old one goes on working."""
    e=engines.ALL["comfy"]; new=HOME/"ComfyUI.new"; part=ENGINE/"source.tar.gz"; tag=newest(); ENGINE.mkdir(parents=True,exist_ok=True)
    e.stop()
    try:
        with M.ask(SOURCE.format(tag)) as r, part.open("wb") as f: shutil.copyfileobj(r,f)
        app=source(part,new,j); worked([*pip_of(COMFY_APP),"-r",app/"requirements.txt"],f"ComfyUI {tag}",j,new/"tmp") and shutil.copytree(app,COMFY_APP,dirs_exist_ok=True)
    finally: shutil.rmtree(new,ignore_errors=True); part.unlink(missing_ok=True); e.wake()
def worked(command, step, d, tmp):
    """Run one step of the installation and say how far it is. tmp: for what pip unpacks, as the system's own may be small. False when the user stops it."""
    tmp.mkdir(exist_ok=True); ENGINE.mkdir(parents=True,exist_ok=True); log=ENGINE/"install.log"; d["step"]=step
    with log.open("wb") as out: p=subprocess.Popen([*map(str,command)],cwd=tmp,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,env={**os.environ,"TMPDIR":str(tmp),"UV_CACHE_DIR":str(tmp/"uvcache"),"UV_PYTHON_INSTALL_DIR":str(ENGINE/"python")})
    while p.poll() is None:
        if d.get("stop"): p.kill(); p.wait(); return False
        time.sleep(0.5); said=log.read_text(encoding="utf-8",errors="replace"); now=re.findall(r"Downloading (?:\S*/)?([\w.]+)-\d\S* \((.+?)\)",said)
        d["step"]=f"{step}: putting it in its place" if "\nInstalling collected" in said else f"{step}: getting {now[-1][0]}, {now[-1][1]}" if now else step
    if p.returncode:
        said=log.read_text(encoding="utf-8",errors="replace").strip().splitlines(); why=next((x for x in said if x.startswith("ERROR:")),said[-1] if said else "")
        raise M.Problem(f"ComfyUI could not be installed. {why[:300]} Try again: what has arrived is not fetched twice. {log} has the details.")
    return True
def comfy_is(app, to, part):
    """The new ComfyUI goes to its place, and Slate starts again to find it."""
    move(app,to); shutil.rmtree(HOME/"ComfyUI.new",ignore_errors=True)
    ours=DATA/"models"  # what was downloaded before there was a ComfyUI: stay with that folder
    save(comfyui="",models=SETTINGS.get("models") or (str(ours) if ours.is_dir() and any(f!=part for f in ours.rglob("*") if f.is_file()) else ""))
    changed()

def unpack(part, new):
    """Unpack a download into a new folder. ValueError when it is damaged."""
    shutil.rmtree(new,ignore_errors=True)
    try:
        if zipfile.is_zipfile(part):
            with zipfile.ZipFile(part) as z: z.extractall(new)
        else:
            with tarfile.open(part) as t: t.extractall(new,filter="data")
    except (zipfile.BadZipFile,tarfile.TarError): damaged(part,new)
def damaged(part, new): part.unlink(); shutil.rmtree(new,ignore_errors=True); raise M.Problem("The file arrived damaged and was deleted. Try again.")
def voices_off(d):
    """The speech engines end, so that their files can be replaced; not while somebody speaks in a film."""
    while SPEECH.is_file() and M.busy():
        if d["stop"]: raise M.Problem("Stopped before it was put in its place. Try again when nothing is being made.")
        d["step"]="Waiting for the render to finish"; time.sleep(1)
    for v in engines.VOICES: engines.ALL[v].stop()

def unpack_speech(part, d):
    d["step"]="Unpacking"; new=DATA/"speech.new"; unpack(part,new); found=next((f.parent for f in new.rglob(SPEECH.name)),None)
    if not found: damaged(part,new)
    voices_off(d); shutil.rmtree(SPEECH.parent,ignore_errors=True); move(found,SPEECH.parent); shutil.rmtree(new,ignore_errors=True)

def unpack_fast(part, d):
    """The program and CUDA's libraries come in two files. They wait in a folder until both are there, then take the place of the speech engine."""
    d["step"]="Unpacking"; new=DATA/"speech.new"; ready=DATA/"speech.fast"; unpack(part,new); got=[f for f in new.rglob("*") if f.is_file()]
    if not any(f.name==SPEECH.name or "cudart" in f.name for f in got): damaged(part,new)
    ready.mkdir(exist_ok=True); [os.replace(f,ready/f.name) for f in got]; shutil.rmtree(new,ignore_errors=True)
    if (ready/SPEECH.name).is_file() and any(ready.glob("*cudart*")): voices_off(d); shutil.rmtree(SPEECH.parent,ignore_errors=True); move(ready,SPEECH.parent)

def unpack_dub(part, d):
    """One of dub.TOOLS: a program with its libraries, or a small model."""
    d["step"]="Unpacking"; what=d["file"]; new=config.DATA/"dub.new"/what; to=config.DUB/what
    if d["url"].endswith(".onnx"): shutil.rmtree(new,ignore_errors=True); new.mkdir(parents=True); shutil.copy(part,new/dub.TOOLS[what])
    else: unpack(part,new)
    if not dub.tool(what,new.parent): damaged(part,new)
    shutil.rmtree(to,ignore_errors=True); to.parent.mkdir(parents=True,exist_ok=True); move(new,to)

def unpack_natural(part, d):
    """The code of the natural voice. Its files are checked, not the package: GitHub may pack the same files anew."""
    d["step"]="Unpacking"; new=DATA/"natural.new"; unpack(part,new); at=next(new.glob("*/fireredtts3"),new).parent; h=hashlib.sha256()
    for n,f in sorted((f.relative_to(at).as_posix(),f) for f in at.glob("fireredtts3/**/*.py")): h.update(n.encode()+b"\0"+f.read_bytes())
    if h.hexdigest()!=NATURAL_SUM: damaged(part,new)
    voices_off(d); shutil.rmtree(config.NATURAL_HOME,ignore_errors=True); config.NATURAL_HOME.parent.mkdir(parents=True,exist_ok=True); move(at,config.NATURAL_HOME); shutil.rmtree(new,ignore_errors=True)

def pull(d):
    """Ollama downloads its model itself, and goes on from where it was stopped."""
    parts={}; ask=urllib.request.Request(OLLAMA+"/api/pull",json.dumps({"model":d["file"]}).encode(),{"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(ask,timeout=600) as r:
            for line in r:
                if d["stop"]: return False
                x=json.loads(line)
                if x.get("error"): raise M.Problem("Ollama says: "+str(x["error"])[:300])
                if x.get("total"): parts[x["digest"]]=(x["total"],x.get("completed") or 0); d["size"],d["done"]=map(sum,zip(*parts.values()))
                if x.get("status")=="success": return True
    except urllib.error.HTTPError as e: raise M.Problem("Ollama says: "+e.read(300).decode(errors="replace"))
    except urllib.error.URLError: raise M.Problem("Ollama is not running. Open it, then try again.")
    raise M.Problem("Ollama stopped in the middle. Try again: it goes on from there.")

M.GET.update(comfyui=lambda d: M.transfer(d,unpack_comfy), speech=lambda d: M.transfer(d,unpack_speech), fast=lambda d: M.transfer(d,unpack_fast), dub=lambda d: M.transfer(d,unpack_dub), natural=lambda d: M.transfer(d,unpack_natural), writer=pull)
M.WITH.update({s:(lambda: SPEECH.is_file(),lambda: get("speech")) for s in ("speech","steady")},
    acting=(lambda: SPEECH.is_file() and (fast_here() or not fast()),lambda: get("fast" if fast() else "speech")), dub=(lambda: all(map(dub.tool,dub.TOOLS)),lambda: get("dub")),
    natural=(lambda: (config.NATURAL_HOME/"fireredtts3").is_dir(),lambda: get("natural")))
