"""Self-check for setup.py and the download list it uses. A small local server plays GitHub and Ollama: python test_setup.py"""
import hashlib, io, json, os, platform, shutil, sys, tarfile, threading, time, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent)); import config, scratch
TMP=scratch.folder(); HOME=TMP/"slate"; HOME.mkdir()
config.HERE=HOME/"backend"; config.STATE=HOME; config.DATA=HOME/"data"; config.ENGINE=config.DATA/"engine"; config.MODELS=config.DATA/"models"; config.COMFY_APP=None; config.SPEECH=config.DATA/"speech/llama-server.exe"; config.DUB=config.DATA/"dub"; config.NATURAL_HOME=config.DATA/"natural"; config.SETTINGS.clear()
import dub, engines, pens, planner, reviewer, setup
import models as M

def packed(kind, files):
    b=io.BytesIO()
    if kind=="zip":
        with zipfile.ZipFile(b,"w") as z:
            for n,t in files.items(): z.writestr(n,t)
    else:
        with tarfile.open(fileobj=b,mode="w") as t:
            for n,x in files.items(): i=tarfile.TarInfo(n); i.size=len(x); t.addfile(i,io.BytesIO(x))
    return b.getvalue()
COMFY=packed("tar",{"ComfyUI_windows_portable/ComfyUI/main.py":b"","ComfyUI_windows_portable/ComfyUI/comfy/x.py":b"","ComfyUI_windows_portable/ComfyUI/nodes.py":b"","ComfyUI_windows_portable/python_embeded/python.exe":b""})
TALKS=[packed("zip",{"llama-server.exe":"","ggml.dll":""}),packed("tar",{"build/llama-server.exe":b"2","build/ggml.so":b""})]
SOURCE=packed("tar",{"ComfyUI-9/main.py":b"","ComfyUI-9/comfy/x.py":b"","ComfyUI-9/requirements.txt":b""})  # ComfyUI for Linux and macOS
FILES={"/comfy":COMFY,"/speech":TALKS[0],"/Comfy-Org/ComfyUI/archive/refs/tags/v9.tar.gz":SOURCE}
have=[]; pulls=[]  # Ollama's models, and what was asked of it
class Site(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        if self.path.endswith("/releases/latest"): self.send_response(302); self.send_header("Location",URL+"/Comfy-Org/ComfyUI/releases/tag/v9"); self.send_header("Content-Length","0"); return self.end_headers()
        b=FILES.get(self.path) or json.dumps({"models":TAGS} if self.path=="/api/tags" else {"tag_name":"v9","assets":[{"name":"ComfyUI_windows_portable_nvidia.7z","size":len(COMFY),"digest":"sha256:"+hashlib.sha256(COMFY).hexdigest(),"browser_download_url":"https://github.com/comfy"}]} if self.path=="/release" else {"data":[{"id":m} for m in have]}).encode()
        self.send_response(200); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        name=json.loads(self.rfile.read(int(self.headers["Content-Length"])))["model"]
        if self.path=="/api/chat":
            b=json.dumps({"error":"unknown model architecture: 'old'"} if name=="old" else {"message":{"content":"yes"},"done":True}).encode(); self.send_response(500 if name=="old" else 200); self.send_header("Content-Length",str(len(b))); self.end_headers(); return self.wfile.write(b)
        pulls.append(name); len(pulls)>1 and have.append(name); self.send_response(200); self.end_headers()  # before the last line is sent, as Slate asks at once
        for x in ({"status":"pulling manifest"},{"digest":"a","total":10,"completed":4},{"digest":"b","total":5},{"digest":"a","total":10,"completed":10},*([{"error":"no such model"}] if len(pulls)==1 else [{"status":"success"}])): self.wfile.write(json.dumps(x).encode()+b"\n")
    def do_DELETE(self):
        name=json.loads(self.rfile.read(int(self.headers["Content-Length"])))["model"]; TAGS[:]=[m for m in TAGS if m["name"]!=name]; self.send_response(200); self.send_header("Content-Length","0"); self.end_headers()
TAGS=[{"name":n,"size":s,"capabilities":c,**more} for n,s,c,more in (("gemma4:e4b",6e9,["completion","vision"],{}),("mine",5e9,["completion","vision"],{}),("old",5e9,["completion","vision"],{}),("blind",5e9,["completion"],{}),("far",1,["completion","vision"],{"remote_host":"https://ollama.com"}))]
web=ThreadingHTTPServer(("127.0.0.1",0),Site); threading.Thread(target=web.serve_forever,daemon=True).start(); URL=f"http://127.0.0.1:{web.server_port}"
setup.RELEASE=URL+"/release"; setup.OLLAMA=URL; planner.LLM_BASE=URL+"/v1"; setup.package=lambda: "nvidia"; setup.UNPACKED=0; setup.fast=lambda: (); setup.LLAMA=URL+"/"
ask=M.ask; M.ask=lambda url,*a,**k: ask(url.replace("https://github.com",URL),*a,**k)

def finished(n=0):
    for _ in range(400):
        d=M.downloads()["items"][n]
        if d["status"] not in ("waiting","running") and not M.begin.working: return d  # and the list is on the disk
        time.sleep(0.05)
    raise AssertionError("the download hangs")
def refused(fn,*a):
    try: fn(*a)
    except M.Problem as e: return str(e)
    raise AssertionError("not refused")

def main():
    # nothing is here yet
    s=setup.status(); assert setup.needs()==["comfyui","picture","video"] and not s["comfyui"] and s["free"]>0 and s["disks"] and s["writer"]["running"] and not s["writer"]["has"]
    assert "Unknown" in refused(setup.get,"x")
    starts=[]; setup.changed=lambda: starts.append(1)

    # the writer's model: what Ollama says is shown, and trying again works
    setup.get("writer"); d=finished(); assert d["status"]=="error" and "no such model" in d["error"] and (d["done"],d["size"])==(10,15),d
    assert [x["how"] for x in M.stored("downloads.json")]==["writer"]
    M.again(d["id"]); d=finished(); assert d["status"]=="done" and setup.writer()["has"] and pulls==[planner.LLM_MODEL]*2 and not M.stored("downloads.json"),d
    M.DOWNLOADS.clear()

    # ComfyUI, on Windows: unpacked next to backend/, where config finds it; the models that were here before stay in use
    (config.MODELS/"vae").mkdir(parents=True); (config.MODELS/"vae/x.safetensors").write_bytes(b"x")
    if os.name=="nt":
        setup.get("comfyui"); d=finished(); assert d["status"]=="done",d
        assert config.comfy_in(HOME)==HOME/"ComfyUI_windows_portable/ComfyUI" and not (HOME/"ComfyUI.new").exists() and starts==[1] and not list(config.MODELS.glob("*.part"))
        assert M.stored("settings.json")=={"models":str(config.MODELS)}
        M.DOWNLOADS.clear(); setup.get("comfyui"); assert "already a folder" in finished()["error"]; M.DOWNLOADS.clear()  # never over something that is there
    # elsewhere: its source and a Python of its own, only in place when all of it is there
    worked,wheels=setup.worked,setup.wheels; ran=[]; setup.wheels=lambda: "https://wheels"; stop=[1]
    def fake(command,step,d,tmp): ran.append([*map(str,command)]); assert not (HOME/"ComfyUI").exists(); d["stop"]=bool(stop) and len(ran)==2; return not d["stop"]  # stopped in its second step
    setup.worked=fake
    if os.name=="nt": part=TMP/"source.tar"; part.write_bytes(SOURCE); go=lambda: setup.build_comfy(part,{"stop":False,"step":""})
    else:
        def go(): setup.get("comfyui"); d=finished(); M.DOWNLOADS.clear(); return {"done":None,"stopped":False}.get(d["status"],d)
        assert setup.status()["cannot"]==""
    assert go() is False and len(ran)==2 and not (HOME/"ComfyUI").exists() and not (HOME/"ComfyUI.new").exists()  # stopped
    ran.clear(); stop.clear(); starts.clear(); assert go() is None and config.comfy_in(HOME)==HOME/"ComfyUI" and starts==[1] and not (HOME/"ComfyUI.new").exists() and M.stored("settings.json")=={"models":str(config.MODELS)}
    assert [r[2:4] for r in ran]==[["-m","venv"],["-m","pip"],["-m","pip"]] and ran[1][-4:]==["--index-url","https://wheels","torch","torchvision"] and ran[2][-1].endswith("requirements.txt"),ran
    if os.name=="nt": assert "already a folder" in refused(go)
    else: assert "already a folder" in go()["error"]
    # updating it: its packages first, then the files; what else is in the folder stays. The engine is a stand-in: the real one may belong to a Slate that runs here
    class Engine: stop=lambda self: did.append("stop"); wake=lambda self: did.append("wake")
    app=HOME/"ComfyUI"; did=[]; engine,engines.ALL["comfy"]=engines.ALL["comfy"],Engine(); setup.COMFY_APP=app; assert not setup.built()
    (app/".venv/bin").mkdir(parents=True); (app/".venv/bin/python").write_bytes(b""); (app/"models").mkdir(); (app/"models/mine").write_bytes(b"x"); assert setup.built()
    FILES["/Comfy-Org/ComfyUI/archive/refs/tags/v9.tar.gz"]=packed("tar",{"ComfyUI-9/main.py":b"new","ComfyUI-9/comfy/x.py":b"","ComfyUI-9/requirements.txt":b""})
    def no(*a): raise M.Problem("no internet")
    setup.worked=no; assert "no internet" in refused(setup.renew_comfy,{}) and (app/"main.py").read_bytes()==b"" and did==["stop","wake"]
    ran.clear(); setup.worked=lambda command,*a: ran.append([*map(str,command)]) or True; setup.renew_comfy({}); assert (app/"main.py").read_bytes()==b"new" and (app/"models/mine").is_file() and ran[0][0]==str(app/".venv/bin/python") and did==["stop","wake"]*2
    assert not (HOME/"ComfyUI.new").exists() and not [*config.ENGINE.glob("source*")]; engines.ALL["comfy"]=engine; setup.COMFY_APP=None
    shutil.rmtree(app); setup.worked,setup.wheels=worked,wheels
    # one step of it for real: how far it is, why it went wrong, and stopping it
    d={"stop":False,"step":""}; seen=set(); say=lambda code: worked([sys.executable,"-I","-c",code],"PyTorch",d,TMP/"tmp")
    watch=threading.Thread(target=lambda: [(seen.add(d["step"]),time.sleep(0.05)) for _ in range(60)]); watch.start()
    assert say("import time; print('Collecting x\\n  Downloading https://a.b/whl/torch-2.14.1%2Bcu130-cp313-linux.whl (900.5 MB)',flush=True); time.sleep(2)"); watch.join(); assert "PyTorch: getting torch, 900.5 MB" in seen,seen
    assert "ERROR: no room" in (e:=refused(say,"print('x\\nERROR: no room\\ny'); raise SystemExit(1)")) and "install.log" in e
    d["stop"]=True; t=time.time(); assert say("import time; time.sleep(30)") is False and time.time()-t<10
    # a Python that ComfyUI's packages do not support is not used for it
    own=lambda *v: [str(c[-1]) for c in setup.python_of(TMP/"app",TMP/"uv",v)]; assert own(3,12,1)==own(3,14,0)==[str(TMP/"app/.venv")] and own(3,11,9)==own(3,15,0)==["uv",str(TMP/"app/.venv")]
    # which PyTorch
    system,machine,card=platform.system,platform.machine,setup.card
    def of(s,m,c): platform.system,platform.machine,setup.card=lambda: s,lambda: m,lambda: c; return setup.wheels().rsplit("/",1)[1]
    try:
        assert [of("Linux","x86_64",c) for c in ((13,8.9),(0,8.9),(12,8.9),(13,6.1))]==["cu130","cu130","cu126","cu126"] and of("Darwin","arm64",None)=="simple" and "Apple chip" in refused(of,"Darwin","x86_64",None)
    finally: platform.system,platform.machine,setup.card=system,machine,card

    # the voice: its model brings the program along; a newer one takes the place of the old one
    pc=(platform.system(),platform.machine()); setup.SPEECH_BUILDS={}; assert "no speech engine" in refused(setup.get,"speech")
    M.fetch=lambda name,files: None
    for n,b in enumerate(TALKS):
        FILES["/speech"]=b; setup.SPEECH_BUILDS={pc:("speech",len(b),hashlib.sha256(b).hexdigest())}
        assert M.program("speech")==bool(n); M.download("set","speech") if not n else setup.get("speech"); d=finished(); assert d["status"]=="done",d
        assert M.program("speech") and config.SPEECH.read_bytes()==(b"2" if n else b"") and not (config.DATA/"speech.new").exists(); M.DOWNLOADS.clear()
    assert not M.has("speech")  # it still lacks its model
    FILES["/speech"]=b"<html>"; setup.SPEECH_BUILDS={pc:("speech",6,"")}; setup.get("speech"); assert "damaged" in finished()["error"] and M.program("speech"); M.DOWNLOADS.clear()

    # while a film is made its voices are not replaced; the wait can be stopped, and what was downloaded is used the next time
    FILES["/speech"]=TALKS[0]; setup.SPEECH_BUILDS={pc:("speech",len(TALKS[0]),hashlib.sha256(TALKS[0]).hexdigest())}; was=config.SPEECH.read_bytes(); idle,M.busy=M.busy,lambda: True; setup.get("speech")
    for _ in range(200):
        if (d:=M.downloads()["items"][0])["step"].startswith("Waiting for the render"): break
        time.sleep(.05)
    assert d["step"] and config.SPEECH.read_bytes()==was,d; M.stop(d["id"]); assert "Try again" in finished()["error"] and config.SPEECH.read_bytes()==was
    M.busy=idle; M.again(d["id"]); assert finished()["status"]=="done" and M.program("speech"); M.DOWNLOADS.clear(); FILES["/speech"]=b"<html>"; setup.SPEECH_BUILDS={pc:("speech",6,"")}

    # the faster program for NVIDIA cards comes in two files, in any order, and takes the place of the other one when both are there
    for order in (1,-1):
        two=[(n,len(b),hashlib.sha256(b).hexdigest()) for n,b in (("prog",packed("zip",{"llama-server.exe":f"fast{order}","ggml-cuda.dll":""})),("cuda",packed("tar",{"x/cudart64_13.dll":b""}))) if not FILES.update({"/"+n:b})][::order]
        shutil.rmtree(config.SPEECH.parent); config.SPEECH.parent.mkdir(); config.SPEECH.write_bytes(b"slow"); setup.fast=lambda: two
        assert M.program("speech") and not M.program("acting"); M.WITH["acting"][1](); assert all(finished(i)["status"]=="done" for i in (0,1)),M.DOWNLOADS
        assert M.program("acting") and config.SPEECH.read_text()==f"fast{order}" and (config.SPEECH.parent/"cudart64_13.dll").is_file() and not (config.DATA/"speech.fast").exists(); M.DOWNLOADS.clear()
    setup.fast=lambda: (); config.SPEECH.with_name("ggml-cuda.dll").unlink(); assert M.program("acting")  # other cards use what there is

    # the most natural voice: its makers' own code, at one commit, whose files are checked and not the package, which GitHub may pack anew
    code={"F-1/fireredtts3/llm/a.py":b"x=1","F-1/fireredtts3/b.py":b"y=2","F-1/README.md":b"r"}; FILES["/natural"]=packed("tar",code); setup.NATURAL_CODE=URL+"/natural"; card,setup.card=setup.card,lambda: None
    assert "NVIDIA" in refused(M.download,"set","natural") and not M.DOWNLOADS; setup.card=lambda: (13,8.9); M.download("set","natural"); assert "damaged" in finished()["error"] and not M.program("natural"); M.DOWNLOADS.clear()
    setup.NATURAL_SUM=hashlib.sha256(b"fireredtts3/b.py\0y=2fireredtts3/llm/a.py\0x=1").hexdigest(); M.download("set","natural"); assert finished()["status"]=="done" and M.program("natural")
    assert sorted(f.relative_to(config.NATURAL_HOME).as_posix() for f in config.NATURAL_HOME.rglob("*") if f.is_file())==["README.md","fireredtts3/b.py","fireredtts3/llm/a.py"] and not M.has("natural"); M.DOWNLOADS.clear(); setup.card=card

    # dubbing: two programs and two small models, each in its folder; only what is missing is fetched
    def part(path,b): FILES[path]=b; return (URL+path,len(b),hashlib.sha256(b).hexdigest())
    setup.DUB_BUILDS={}; assert "cannot dub" in refused(setup.get,"dub")
    setup.DUB_BUILDS={pc:{"whisper":part("/w",packed("zip",{f"Release/{dub.TOOLS['whisper']}":"w","Release/whisper.dll":""})),"sherpa":part("/s",packed("tar",{f"x/bin/{dub.TOOLS['sherpa']}":b"s","x/lib/a.dll":b""}))}}
    setup.DUB_PARTS={"segmentation":part("/g",packed("tar",{"g/model.onnx":b"g"})),"embedding":part("/e.onnx",b"voice")}
    def dubs(n): setup.get("dub"); assert len(M.DOWNLOADS)==n,M.DOWNLOADS; got=[finished(i) for i in range(n)]; M.DOWNLOADS.clear(); return got
    assert not M.program("dub") and all(d["status"]=="done" for d in dubs(4)) and M.program("dub") and not M.has("dub")  # its models are still missing
    assert [dub.tool(t).read_bytes() for t in dub.TOOLS]==[b"w",b"s",b"g",b"voice"] and not list((config.DATA/"dub.new").iterdir()) and not dubs(0)
    dub.tool("whisper").unlink(); setup.DUB_BUILDS[pc]["whisper"]=part("/w",packed("zip",{"other.exe":""})); assert "damaged" in dubs(1)[0]["error"] and not M.program("dub") and dub.tool("sherpa")

    app=TMP/"other/ComfyUI"
    for f in ("main.py","nodes.py","comfy/x.py","custom_nodes/x"): (app/f).parent.mkdir(parents=True,exist_ok=True); (app/f).write_text("")

    # folders: checked before anything is saved
    n=len(starts); assert "whole path" in refused(setup.set_folders,{"models":"models"}) and "no ComfyUI" in refused(setup.set_folders,{"models":str(TMP/"new"),"comfyui":str(TMP)}) and len(starts)==n
    setup.set_folders({"models":f' "{TMP/"new"}" ',"comfyui":str(app),"x":"y"}); assert (TMP/"new").is_dir() and M.stored("settings.json")=={"models":str(TMP/"new"),"comfyui":str(app)} and len(starts)==n+1
    setup.set_folders({"comfyui":""}); assert "comfyui" not in M.stored("settings.json")

    # what only Windows can lack: Microsoft's runtime, and a driver that is new enough for the ComfyUI that Slate installs
    if os.name=="nt":
        real=os.environ["SYSTEMROOT"]; lacks=lambda: [x["what"] for x in setup.status()["lacks"]]; mine,setup.COMFY_APP=setup.COMFY_APP,None; setup.card=lambda: (13,8.9)
        (TMP/"System32").mkdir(); os.environ["SYSTEMROOT"]=str(TMP); assert lacks()==["runtime"]
        (TMP/"System32/msvcp140.dll").write_bytes(b""); assert lacks()==[]
        for card,want in (((12,8.9),["driver"]),((0,8.9),[]),(None,[])): setup.card=lambda: card; assert lacks()==want,(card,lacks())
        setup.card=lambda: (12,8.9); setup.COMFY_APP=app; assert lacks()==[]  # somebody's own ComfyUI may be made for that driver
        os.environ["SYSTEMROOT"]=real; setup.COMFY_APP=mine
        # a shortcut, also in folders with spaces and letters of other languages
        root=Path(__file__).parent.parent; (HOME/"tools").mkdir(); shutil.copy(root/"tools/make_shortcut.ps1",HOME/"tools"); desk=TMP/"Masaüstü 1"; desk.mkdir()
        setup.shortcut("-To",desk); link=(desk/"Slate Studio.lnk").read_bytes(); assert "start-slate.bat".encode("utf-16-le") in link and "slate.ico".encode("utf-16-le") in link
        assert "did not let" in refused(setup.shortcut,"-To",TMP/"nowhere")
    else: assert setup.status()["lacks"]==[] and "on Windows only" in refused(setup.shortcut)

    # Slate starts again: the list waits, is kept, and goes on, without what only an older Slate needed
    M.hold=True; setup.get("speech"); time.sleep(0.2); assert M.downloads()["items"][0]["status"]=="waiting"
    M.store("downloads.json",[{**M.stored("downloads.json")[0],"id":"old","how":"nodes"},*M.stored("downloads.json")])
    M.DOWNLOADS.clear(); M.hold=False; M.resume(); assert "damaged" in finished()["error"] and len(M.DOWNLOADS)==1
    print("ok: what is missing, ComfyUI, speech engine, writer, folders, the list after a restart")

def test_pens():
    """Which model writes: what suits the card, what the user chooses, and only what runs."""
    def advised(vram,ram=32): M.hardware=lambda: {"vram":vram*M.GB,"ram":ram*M.GB}; pens.advised.cache_clear(); return pens.advised()
    hardware,fixed,env=M.hardware,pens.fixed,os.environ.pop("SLATE_LLM_MODEL",None)
    try:
        assert [advised(n) for n in (2,4,6,8,10,12,16,24)]==["gemma4:"+x for x in ("e2b","e2b","e2b","e4b","e4b","12b","12b","12b")]
        assert advised(0,8)=="gemma4:e2b" and advised(0,32)=="gemma4:e4b" and advised(8)=="gemma4:e4b"
        # another service, or a model from outside: nothing to choose
        assert pens.fixed() and "started" in refused(setup.set_writer,"mine") and not setup.status()["writer"]["choices"]
        planner.LLM_BASE="http://x:11434/v1"; assert not pens.fixed(); os.environ["SLATE_LLM_MODEL"]="x"; assert pens.fixed(); del os.environ["SLATE_LLM_MODEL"]; planner.LLM_BASE=URL+"/v1"; pens.fixed=lambda: False
        # nobody chose: what is there, and else what suits
        for there,name in (([],"e4b"),(["gemma4:e2b"],"e2b"),(["gemma4:e2b","gemma4:e4b"],"e4b"),(["gemma4:e4b","gemma4:12b"],"12b")): pens.settle(there); assert planner.LLM_MODEL==reviewer.VLM_MODEL=="gemma4:"+name,(there,planner.LLM_MODEL)
        have[:]=["gemma4:e4b"]; w=setup.status()["writer"]; c={x["name"]:x for x in w["choices"]}; assert w["model"]=="gemma4:e4b" and w["has"]
        assert list(c)==["gemma4:e2b","gemma4:e4b","gemma4:12b","gemma4:26b","gemma4:31b","mine","old"] and [n for n in c if c[n]["here"]]==["gemma4:e4b","mine","old"], c
        assert c["gemma4:e4b"]["used"] and c["gemma4:e4b"]["advised"] and c["gemma4:e4b"]["fit"]=="fits" and c["gemma4:31b"]["fit"]!="fits"
        # what cannot run is refused with the reason, and nothing changes
        assert "unknown model architecture: 'old' (500)" in refused(setup.set_writer,"old") and "does not have" in refused(setup.set_writer,"blind") and planner.LLM_MODEL=="gemma4:e4b" and "writer" not in M.stored("settings.json")
        setup.set_writer("mine"); assert planner.LLM_MODEL==reviewer.VLM_MODEL=="mine" and M.stored("settings.json")["writer"]=="mine"; setup.writer(); assert planner.LLM_MODEL=="mine"
        assert "writes with" in refused(pens.remove,"mine") and "does not have" in refused(pens.remove,"gemma4:12b"); pens.remove("old"); assert "old" not in [x["name"] for x in pens.choices()]
        # chosen, and then downloaded; a chosen one that is gone stays in the list
        setup.set_writer("gemma4:12b"); assert not setup.writer()["has"]; M.DOWNLOADS.clear(); setup.get("writer"); assert finished()["status"]=="done" and pulls[-1]=="gemma4:12b" and setup.writer()["has"]; M.DOWNLOADS.clear()
        pens.use("gone"); assert [x for x in pens.choices() if x["used"]]==[{"name":"gone","size":0,"here":False,"fit":"unknown","advised":False,"used":True}]
    finally:
        M.hardware,pens.fixed=hardware,fixed; pens.advised.cache_clear()
        if env: os.environ["SLATE_LLM_MODEL"]=env
    print("pens OK")

main(); test_pens()
