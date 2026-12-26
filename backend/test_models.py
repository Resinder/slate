"""Self-check for models.py. A small local server plays Civitai and Hugging Face: python test_models.py"""
import hashlib, io, json, re, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent)); import config, scratch
TMP=scratch.folder(); config.DATA=TMP/"data"; config.MODELS=TMP/"models"; config.MODELS.mkdir()
import models as M
import finds

def tensors(*names, title="", size=1):
    head=json.dumps({"__metadata__":{"modelspec.title":title},**{n:{"dtype":"U8","shape":[size],"data_offsets":[i*size,i*size+size]} for i,n in enumerate(names)}}).encode()
    return len(head).to_bytes(8,"little")+head+b"\0"*len(names)*size
LORA=tensors("lora_unet_a.lora_down.weight",size=3_000_000); SHA=hashlib.sha256(LORA).hexdigest()
FILES={"lora":LORA,"bad":LORA,"page":b"<html>","pickle":b"\x80\x04"*50,"locked":LORA,**{f"wan2.2_own_{s}":tensors("model.diffusion_model.a",title=s) for s in ("high","low")}}
def wan(id, side): return version(id,"wan2.2_own_"+side,hashlib.sha256(FILES["wan2.2_own_"+side]).hexdigest(),name=side,modelId=20,baseModel=M.ANIMATES)
def version(id, file, sha=SHA, **more):
    return {"id":id,"name":"v1","modelId":7,"baseModel":"ZImageTurbo","trainedWords":["grainy film, "],"images":[{"url":"https://x/a.jpg","nsfwLevel":1},{"url":"https://x/b.jpg","nsfwLevel":8}],
        "files":[{"name":file+".safetensors","type":"Model","sizeKB":14e6 if file.startswith("wan") else max(len(FILES[file])/1024,2e3),"hashes":{"SHA256":sha.upper()},"downloadUrl":f"{M.CIVITAI}/api/download/{file}"}],**more}
def model(**more): return {"id":7,"name":"Film Grain","type":"LORA","creator":{"username":"ann"},"description":"<p>Old <b>film</b>.</p><script>x()</script>","allowCommercialUse":["Image"],"tags":[],"modelVersions":[version(1,"lora")],**more}
seen=[]; cut=[True]  # requests as (path, Range, Authorization); cut: break the first download off
class Site(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def send(self, body, status=200, **head):
        self.send_response(status)
        for k,v in {"Content-Length":len(body),**head}.items(): self.send_header(k.replace("_","-"),str(v))
        self.end_headers(); return body
    def do_GET(self):
        p,_,q=self.path.partition("?"); rng=self.headers.get("Range"); key=self.headers.get("Authorization"); seen.append((p,rng,key))
        if p in M.WHO.values() or p=="/api/download/locked":
            if key!="Bearer secret": self.send(b"",401); return
            if p in M.WHO.values(): self.send(b""); return
        if p.startswith("/api/download/"):
            if p.endswith("page"): return self.wfile.write(self.send(b"<html>",Content_Type="text/html"))
            return self.send(b"",302,Location=f"http://localhost:{PORT}/store/"+p.rsplit("/",1)[1])
        if p.startswith("/store/"):
            b=FILES[p[7:]]; at=int(rng[6:-1]) if rng else 0; b=self.send(b[at:],206 if rng else 200)
            if p.endswith("lora") and cut[0]: cut[0]=False; b=b[:1_500_000]; self.close_connection=True
            return self.wfile.write(b)
        d={"/api/v1/models":{"items":[model(),model(id=8,nsfw=True),model(id=9,tags=["hentai"]),model(id=10,modelVersions=[version(2,"lora",availability="EarlyAccess")])],"metadata":{"nextCursor":"2|x"}},
           "/api/v1/models/20":model(id=20,name="Own",type="Checkpoint",modelVersions=[wan(21,"high"),wan(22,"low")]),"/api/v1/model-versions/21":wan(21,"high"),
           "/api/models/a/pair/tree/main":[{"type":"file","path":f"Wan2.2/{d}_noise/own.safetensors","size":5,"lfs":{"oid":"s"}} for d in ("high","low")],
           "/api/v1/models/7":model(),"/api/v1/models/8":model(id=8,nsfw=True),"/api/v1/model-versions/1":version(1,"lora"),"/api/v1/model-versions/3":version(3,"bad","0"*64),"/api/v1/model-versions/4":version(4,"page"),"/api/v1/model-versions/6":version(6,"locked"),
           "/api/v1/model-versions/5":version(5,"pickle",hashlib.sha256(FILES["pickle"]).hexdigest()),
           "/api/models/a/b/tree/main":[{"type":"file","path":"split/x.safetensors","size":5,"lfs":{"oid":"s"}},{"type":"file","path":"m-00001-of-00002.safetensors","size":5},{"type":"file","path":"x.ckpt","size":5},*({"type":"file","path":n,"size":4,"lfs":{"oid":hashlib.sha256(b"onnx").hexdigest()}} for n in ("y.onnx","y.gguf","y.ckpt","y.bin"))],
           }.get(p)
        self.wfile.write(self.send(json.dumps(d or {}).encode(),200 if d else 404))
web=ThreadingHTTPServer(("127.0.0.1",0),Site); PORT=web.server_port; threading.Thread(target=web.serve_forever,daemon=True).start()
M.CIVITAI=M.HUGGING=f"http://127.0.0.1:{PORT}"; M.SITES={"civitai":M.CIVITAI,"huggingface":M.HUGGING}; M.hardware=lambda: {"gpu":"card","vram":16*M.GB,"ram":32*M.GB}

def get(id, file):
    M.DOWNLOADS.clear(); M.download("civitai",id,file+".safetensors")
    for _ in range(300):
        d=M.downloads()["items"][0]
        if d["status"] not in ("waiting","running"): return d
        time.sleep(0.05)
    raise AssertionError("the download hangs")

def main():
    # a video shows its first picture; adult ones and other kinds are left out
    v=lambda t,level,name: {"type":t,"nsfwLevel":level,"url":f"https://x/k/original=true/{name}"}
    assert M.pictures({"images":[v("video",1,"a.mp4"),v("video",4,"b.mp4"),v("audio",1,"c.mp3"),v("image",1,"d.png")]})==["https://x/k/anim=false,width=450/a.mp4","https://x/k/width=450/d.png"]
    assert all(isinstance(n,str) and size>0 for n,size in M.cards())

    # what fits: nothing is hidden, only labelled
    hw=M.hardware(); assert [M.fit(n*M.GB,hw) for n in (6,14,20,60)]==["fits","fits","slow","large"] and M.fit(1,{"vram":0,"ram":0})=="unknown"
    assert M.fit(20*M.GB,{**hw,"shared":True})=="large"  # a Mac has no second memory to put the rest in

    # search: adult models, early access and explicit pictures are left out; descriptions become text
    r=M.search("civitai","grain","lora"); c,=r["items"]
    assert r["next"]=="2|x" and c["about"]=="Old film." and c["images"]==["https://x/a.jpg"] and c["ads"] and c["versions"][0]["files"][0]["fit"]=="fits"
    # the address of a page leads to that model, whatever else is chosen
    for url in ("https://civitai.com/models/7/old-film","civitai.com/models/7","https://civitai.com/models/7?modelVersionId=1"): c,=M.search("huggingface",url,"video")["items"]; assert (c["id"],c["kind"],c["versions"][0]["files"][0]["fit"])==(7,"lora","fits"),c
    pair={"high":21,"low":22}; pages=[M.search("civitai",f"https://civitai.com/models/20/own?modelVersionId={n}")["items"][0] for n in pair.values()]; assert [c["versions"][c["pick"]]["id"] for c in pages]==[21,22] and all(c["works"] for c in pages)
    for url in ("https://civitai.com/models/404","https://huggingface.co/no/such"):
        try: M.search("civitai",url); assert False
        except M.Problem as e: assert "no model at this address" in str(e)
    try: M.search("civitai","https://civitai.com/models/8"); assert False
    except M.Problem as e: assert "for adults" in str(e)
    ask,M.hugging_info=M.hugging_info,lambda repo: M.hugging_card({"id":repo,"tags":["lora"]}); c,=M.search("civitai","https://huggingface.co/a/b/tree/main")["items"]; M.hugging_info=ask; assert (c["id"],c["kind"],c["size"])==("a/b","lora",5),c
    more=version(1,"lora"); more["files"]=[{"name":"vae.safetensors","type":"VAE","sizeKB":9e3},{"name":"NoUse.safetensors","type":"Model","sizeKB":1},{"name":"m.safetensors","type":"Model","sizeKB":9e3}]
    assert [(f["name"],f["part"]) for f in M.civitai_card(model(modelVersions=[more]))["versions"][0]["files"]]==[("m.safetensors",""),("vae.safetensors","VAE")]  # the model first, no placeholders
    # what a maker sells is not the choice, and said; so is what comes in a kind of file that the engine does not read
    sold,kept=version(3,"lora",name="v3",paidAccess={"permanent":True,"endsAt":None}),version(1,"lora"); c=M.civitai_card(model(modelVersions=[sold,kept])); assert (c["pick"],c["paid"])==(1,"") and "not free" in c["picked"] and [v["paid"] for v in c["versions"]]==["always",""],c
    c=M.civitai_card(model(modelVersions=[sold,kept]),want="3"); assert (c["pick"],c["paid"],c["picked"])==(0,"always","")  # asked for by its address
    only=lambda name,**more: model(type="Checkpoint",modelVersions=[version(1,"lora",files=[{"name":name,"type":"Model","sizeKB":6e6,"metadata":{},**more}])])
    assert M.civitai_card(only("zit-Q8.gguf")) is None and M.unread([("a.gguf","Model"),("svdq-int4.safetensors","UNet"),("a-nf4.safetensors","Model"),("a.gguf","Text Encoder"),("a.safetensors","Model")])==["GGUF","NF4","Nunchaku"]
    f=M.civitai_card(only("zit.safetensors",type="UNet"))["versions"][0]["files"][0]; assert f["grade"]=="fp8" and not f["whole"] and f["why"],f
    c=only("sdxl.safetensors",type="UNet"); c["modelVersions"][0]["baseModel"]="SDXL 1.0"; assert M.civitai_card(c) is None  # of no use without the rest of it
    assert [f["name"] for f in M.hugging_files("a/b")]==["split/x.safetensors"]
    try: M.hugging_files("../../etc"); assert False
    except M.Problem: pass
    card=M.hugging_card({"id":"a/z-image-turbo-x","cardData":{"license":"cc-by-nc-4.0"},"tags":["lora"]},"---\nx: y\n---\n# T\n\n[A](u) | [B](u)\n\n![p](img/1.png)\n\nThis add-on gives **pictures** the look of old film, with grain and faded colours everywhere.\n")
    assert card["ads"] is False and card["base"]=="ZImageTurbo" and card["about"].startswith("This add-on gives pictures") and card["images"]==[f"{M.HUGGING}/a/z-image-turbo-x/resolve/main/img/1.png"]

    # the folder comes from the tensors
    for keys,folder in ((["lora_unet_x.lora_down.weight"],"loras"),(["model.diffusion_model.a","first_stage_model.b"],"checkpoints"),(["model.diffusion_model.a"],"diffusion_models"),
        (["double_blocks.0"],"diffusion_models"),(["model.layers.0.a"],"text_encoders"),(["encoder.a","decoder.b"],"vae"),([*(f"decoder.{n}" for n in range(30)),"latents_mean","latents_std"],"vae")): assert M.folder_of(keys)==folder,(keys,M.folder_of(keys))
    assert M.safe_name("..\\..\\a,b:c.safetensors")=="a_b_c.safetensors"
    try: M.safe_name("run.exe"); assert False
    except M.Problem: pass

    # a download that breaks off goes on from there, is checked, and lands in the right folder with what is known about it
    M.set_keys({"civitai":" secret ","other":"x"}); assert M.has_keys()=={"civitai":True,"huggingface":False}
    M.time.sleep,nap=lambda s: nap(min(s,0.05)),time.sleep
    d=get(1,"lora"); assert d["status"]=="done",d
    f=config.MODELS/"loras/lora.safetensors"; assert f.read_bytes()==LORA and M.known("lora",("loras",))["words"]==["grainy film, "]
    store=[s for s in seen if s[0]=="/store/lora"]; assert len(store)==2 and store[1][1].startswith("bytes=") and all(s[2] is None for s in store),store  # the key stays with its site
    assert any(s[0]=="/api/download/lora" and s[2]=="Bearer secret" for s in seen)
    assert get(1,"lora")["file"]!="lora.safetensors" and f.read_bytes()==LORA  # the same name again does not overwrite

    # Slate starts again in the middle of a download: it lets go of the file, and the next Slate goes on. Two that write into one file spoil it, whatever each of them counted
    f.unlink(); real_ask=M.ask; part=lambda: next(config.MODELS.glob("slate_*.part"))
    def restarts(url,*a,**k):
        if "Range" in (a[0] if a else {}): M.hold=True
        return real_ask(url,*a,**k)
    cut[0]=True; M.ask=restarts; M.DOWNLOADS.clear(); M.download("civitai",1,"lora.safetensors")
    for _ in range(100):
        if M.hold and not M.begin.working: break
        nap(0.05)
    assert [d["status"] for d in M.stored("downloads.json")]==["waiting"] and 0<part().stat().st_size<len(LORA) and not f.exists()
    def finish():
        M.DOWNLOADS.clear(); M.hold=False; M.resume()
        for _ in range(100):
            if (d:=M.downloads()["items"][0])["status"] in ("done","error"): return d
            nap(0.05)
    M.ask=real_ask; assert finish()["status"]=="done" and f.read_bytes()==LORA
    def second(url,*a,**k):
        if "Range" in (a[0] if a else {}): part().open("ab").write(b"x")
        return real_ask(url,*a,**k)
    cut[0]=True; M.ask=second; d=get(1,"lora"); assert "damaged" in d["error"] and len(list(config.MODELS.rglob("*.safetensors")))==2,d; M.ask=real_ask
    # a virus scanner that reads the new file
    held=[1,1]; move=M.os.replace
    def locked(a,b):
        if str(a).endswith(".part") and held: held.pop(); raise PermissionError(13,"in use")
        move(a,b)
    M.os.replace=locked; assert get(1,"lora")["status"]=="done" and not held; M.os.replace=move

    # damaged, not a model, and a login page instead of the file: words for the user and nothing left behind
    for id,file,word in ((3,"bad","damaged"),(5,"pickle","valid safetensors"),(4,"page","your key")):
        d=get(id,file); assert d["status"]=="error" and word in d["error"],d
    assert not list(config.MODELS.rglob("*.part")) and len(list(config.MODELS.rglob("*.safetensors")))==2
    M.stop(M.downloads()["items"][0]["id"]); assert not M.downloads()["items"]

    # a full disk: the model that is there counts, and the queue goes on. A part goes when its download is taken off the list. A file that is held for a moment is saved all the same
    kept_=M.store
    def full(*a):
        if threading.current_thread() is not threading.main_thread(): raise OSError(28,"No space left on device")
        kept_(*a)
    M.store=full; assert get(1,"lora")["status"]=="done" and get(1,"lora")["status"]=="done"; M.store=kept_
    left=config.MODELS/"slate_abc.part"; left.write_bytes(b"x"); M.DOWNLOADS.clear(); M.DOWNLOADS["abc"]={"id":"abc","status":"stopped"}; M.stop("abc"); assert not M.DOWNLOADS and not left.exists()
    held+=[1,1]
    def busy_file(a,b):
        if held: held.pop(); raise PermissionError(13,"in use")
        move(a,b)
    M.os.replace=busy_file; M.store("try.json",{"a":1}); M.os.replace=move; assert not held and M.stored("try.json")=={"a":1}

    # a file for people with an account waits for the key; a wrong key is refused at once, the right one starts it
    M.set_keys({"civitai":""}); d=get(6,"locked"); assert d["status"]=="error" and d["needs"]=="civitai" and d["page"].startswith(M.CIVITAI+"/models/7"),d
    # what its maker sells is not the key's fault, and has nothing to do with one
    for body,word in ((b'{"error":"Early Access","deadline":"2099-01-01T06:29:02.348Z"}',"free from 1 January 2099"),(b'{"error":"Early Access"}',"another version"),(b"<html>","Add your Civitai API key")):
        d={"url":M.CIVITAI+"/x","info":{}}; e=str(M.closed(d,io.BytesIO(body))); assert word in e and bool(d.get("shut"))==("key" not in e),e
    for wrong in ("wrong","ş"):
        try: M.set_keys({"civitai":wrong}); assert False
        except M.Problem as e: assert "Copy it again" in str(e)
    assert not M.has_keys()["civitai"] and M.downloads()["items"][0]["needs"]
    M.set_keys({"civitai":"secret"})
    for _ in range(100):
        if M.downloads()["items"][0]["status"]=="done": break
        nap(0.05)
    assert M.downloads()["items"][0]["status"]=="done",M.downloads(); (config.MODELS/"loras/locked.safetensors").unlink()

    # Wan 2.2 comes in two halves: which belong together is only in their names. Asking for one gets both, and a lost one is found again
    for name,want in (("wan2.2_i2v_H_nvfp4.safetensors",("high","wan2.2_i2v_L_nvfp4.safetensors")),("smoothMixWan22I2V_i2vLOW.safetensors",("low","smoothMixWan22I2V_i2vHIGH.safetensors")),
        ("Wan2.2_LowVRAM_HighNoise.safetensors",("high","Wan2.2_LowVRAM_LowNoise.safetensors")),("wan2.2_slow_flow.safetensors",None),("wan2.1_high.safetensors",None),("other_high.safetensors",None)): assert M.half(name)==want,(name,M.half(name))
    assert [f["mate"]["name"] for f in M.hugging_files("a/pair")]==["Wan2.2/low_noise/own.safetensors","Wan2.2/high_noise/own.safetensors"] and M.called("a/pair","Wan2.2/low_noise/own.safetensors")!=M.called("a/pair","Wan2.2/high_noise/own.safetensors")
    def both():
        for _ in range(100):
            if all(d["status"] in ("done","error") for d in M.downloads()["items"]): break
            nap(0.05)
        return {d["file"]:d["status"] for d in M.downloads()["items"]}
    high,low=(config.MODELS/f"diffusion_models/wan2.2_own_{s}.safetensors" for s in ("high","low"))
    M.DOWNLOADS.clear(); M.download("civitai",21,high.name); assert both()=={high.name:"done",low.name:"done"} and high.is_file()
    low.unlink(); M.DOWNLOADS.clear(); M.other_half(f"diffusion_models/{high.name}"); assert both()=={low.name:"done"} and low.is_file()
    low.unlink(); high.unlink(); M.DOWNLOADS.clear()
    tiny=M.fetch_json; M.fetch_json=lambda url: ({"modelId":7,"files":[{"name":"NoUse.safetensors","sizeKB":24,"downloadUrl":M.CIVITAI+"/api/download/x"}]},{})
    try: M.download("civitai",1,"NoUse.safetensors"); assert False
    except M.Problem as e: assert "placeholder" in str(e)
    urls=[]; M.fetch_json=lambda url: (urls.append(url) or [],{}); M.search("huggingface","","video",M.ANIMATES); assert "search=Wan2.2+I2V+A14B" in urls[0],urls  # its own name for the family
    # the order: the site sorts. With words Civitai is asked about all times, because it finds next to nothing in a month
    from urllib.parse import parse_qs, urlsplit
    def asks(site,q,order): urls.clear(); M.fetch_json=lambda url: (urls.append(url) or ({"items":[]} if site=="civitai" else []),{}); M.search(site,q,"lora",order=order); p=parse_qs(urlsplit(urls[0]).query); return p["sort"][0],p.get("period",[""])[0]
    assert [asks("civitai","",o) for o in M.ORDERS]==[("Most Downloaded","Month"),("Most Downloaded","AllTime"),("Highest Rated","AllTime"),("Newest","AllTime")] and asks("civitai","grain","popular")==("Most Downloaded","AllTime")
    assert [asks("huggingface","",o)[0] for o in M.ORDERS]==["downloads","downloads","likes","createdAt"]
    try: M.search("civitai",order="odd"); assert False
    except M.Problem: pass
    # a card from Hugging Face says how large the model is that suits this computer, with the other half of a pair
    M.fetch_json=lambda url: ([{"type":"file","path":f"wan2.2_{s}.safetensors","size":n,"lfs":{}} for s,n in (("high",5),("low",6),("text_encoder",1))],{}) if "/tree/" in url else ([{"id":"a/wan","siblings":[{"rfilename":"wan2.2_high.safetensors"}],"tags":["lora"],"likes":4,"downloads":9,"createdAt":"2026-01-02"}],{})
    readme,M.hugging_readme=M.hugging_readme,lambda repo: ""; c,=M.search("huggingface","","lora")["items"]; M.hugging_readme=readme
    assert (c["size"],c["fit"],c["likes"],c["downloads"],c["at"])==(11,"fits",4,9,"2026-01-02"),c
    M.fetch_json=lambda url: 1/0 if "/tree/" not in url else (_ for _ in ()).throw(OSError("down")); assert M.suited("a/b","lora")=={"fit":None,"size":0,"works":True}  # nothing is known, so nothing is said against it
    parts=[{"type":"file","path":p,"size":5,"lfs":{}} for p in ("vae/flux2-vae.safetensors","ae.safetensors","split_files/text_encoders/qwen.safetensors","x_lora.safetensors")]; M.fetch_json=lambda url: (parts,{})
    assert M.suited("a/b","picture")["none"] and M.suited("a/b","lora")["size"]==5  # parts are not a model to suggest
    parts.append({"type":"file","path":"eclipse.safetensors","size":6*10**9,"lfs":{}}); assert M.suited("a/b","picture")["size"]==6*10**9
    # a repository with models for many jobs: of the pairs that start from a picture the one that fits
    sizes=(("ti2v_5B",10),("t2v_high_noise",14),("t2v_low_noise",14),("i2v_high_noise_fp16",28),("i2v_low_noise_fp16",28),("i2v_high_noise_fp8",14),("i2v_low_noise_fp8",14)); parts[:]=[{"type":"file","path":f"wan2.2_{n}.safetensors","size":s*10**9,"lfs":{}} for n,s in sizes]
    r=M.hugging_models("a/wan2.2","video"); f=r["files"][0]; assert (f["name"],r["works"],r["size"],r["fit"])==("wan2.2_i2v_high_noise_fp8.safetensors",True,28*10**9,"fits") and "too large" in f["why"],r
    parts[:]=parts[:3]; assert not M.hugging_models("a/wan2.2","video")["works"]
    # nothing that the engine reads: the reason has a name, and a search counts it instead of showing it
    parts[:]=[{"type":"file","path":p,"size":5*10**9,"lfs":{}} for p in ("svdq-int4-x.safetensors","x-nf4.safetensors","x.gguf")]; r=M.hugging_models("a/z-image-turbo","picture"); assert not r["size"] and r["left"]==["GGUF","NF4","Nunchaku"],r
    parts[:]=[{"type":"file","path":"taef1.safetensors","size":9*10**6,"lfs":{}}]; listing=[{"id":"a/"+n,"siblings":[{"rfilename":"taef1.safetensors"}],"tags":t} for n,t in (("z-turbo",[]),("add-on",["lora"]),("mac",["mlx"]),("wan-animate",[]))]
    M.fetch_json=lambda url: (parts if "/tree/" in url else listing if "/api/models?" in url else listing[0],{}); M.hugging_readme=lambda repo: ""; r=M.search("huggingface"); assert not r["items"] and r["left"]==1,r
    parts.append({"type":"file","path":"z.safetensors","size":6*10**9,"lfs":{}}); r=M.search("huggingface"); assert [c["id"] for c in r["items"]]==["a/z-turbo"] and not r["left"],r
    c,=M.search("huggingface","a/z-turbo")["items"]; assert (c["id"],c["size"],c["fit"])==("a/z-turbo",6*10**9,"fits"); M.hugging_readme=readme  # its name there is an address too
    assert M.usable("a/z.safetensors") and not M.usable("transformer/0.safetensors")  # one piece of many
    M.fetch_json=tiny

    # ONNX, GGUF and other files of a set of Slate's: no safetensors, but checked against the site
    FILES["onnx"]=b"onnx"; ask,M.ask=M.ask,lambda url,*a,**k: ask(re.sub("/a/b/resolve/main/y.*","/store/onnx",url),*a,**k)
    config.MODEL_SETS.append({"id":"tiny","name":"Tiny","job":"","about":"","files":[("a/b","y.onnx","faces",4),("a/b","y.gguf","speech",4),("a/b","y.ckpt","dub",4),("a/b","y.bin","dub",4)]}); M.download("set","tiny")
    for _ in range(100):
        if M.has("tiny"): break
        nap(0.05)
    assert M.has("tiny") and M.downloads()["items"][0]["error"]==""
    files=[M.MODELS/s[2]/Path(s[1]).name for s in M.MODEL_SETS[-1]["files"]]; was=files[0].read_bytes()
    with M.once(): assert M.has("tiny"); files[0].unlink(); assert M.has("tiny"),"looked for once"
    assert not M.has("tiny"),"afterwards every look counts again"; files[0].write_bytes(was); assert M.has("tiny")
    config.MODEL_SETS.pop(); M.ask=ask

    # installed: a file copied in by hand is looked up; one that Civitai does not know keeps its own title
    (config.MODELS/"checkpoints").mkdir(); (config.MODELS/"checkpoints/mine.safetensors").write_bytes(tensors("model.diffusion_model.a","vae.b",title="My model",size=1_000_000))
    for s in config.MODEL_SETS: M.remember("set:"+s["id"],{"name":"","about":"","ads":True})
    M.installed()
    for _ in range(100):
        if not M.scan.now: break
        nap(0.05)
    i=M.installed(); mine={x["file"]:x for x in i["items"]}
    assert mine["mine.safetensors"]["name"]=="My model" and mine["mine.safetensors"]["kind"]=="picture" and mine["lora.safetensors"]["kind"]=="lora" and not i["scanning"]
    assert all(s["missing"]==s["size"] for s in i["sets"]) and all(s["ads"] for s in i["sets"])
    # what to get: more on a larger card, never more than it can run, and always enough for a film
    real=M.hardware; advice=[]
    for n in (6,8,12,16,24):
        M.hardware=lambda: {"gpu":"card","vram":n*M.GB,"ram":32*M.GB}
        sets={s["id"]:s for s in M.installed()["sets"]}; good={i for i,s in sets.items() if s["advised"]}; advice.append(good)
        assert {i for i,s in sets.items() if s["needed"]}=={"video","picture" if n>=12 else "references"}<=good and all(bool(s["why"])!=s["advised"] for s in sets.values()),(n,good)
        assert not any(sets[i]["fit"]=="large" for i in good)
    M.hardware=real; assert all(a<=b for a,b in zip(advice,advice[1:])) and "change" not in advice[0] and "lips" in advice[-1], advice
    assert "picture" not in advice[1]

    # a model whose pictures were not taken before is asked for again, without reading its file
    hashes,M.hashes=M.hashes,None; key=next(k for k in M.stored("models.json") if k.endswith("/lora.safetensors")); M.remember(key,{**M.stored("models.json")[key],"images":[]}); M.installed()
    for _ in range(100):
        if not M.scan.now: break
        nap(0.05)
    M.hashes=hashes; assert M.stored("models.json")[key]["images"]==["https://x/a.jpg"]
    # newer versions: the same base model, later, and the file most like ours; one that is here too is said to be here. One site that is down does not spoil the rest
    old,ours=M.fetch_json,M.stored("models.json")[key]; assert ours["file"]=="lora.safetensors" and ours["sha"]==SHA
    v1,v2=version(1,"lora",publishedAt="2026-01-01"),version(12,"lora",publishedAt="2026-03-01",name="v2",description="<p>Less <b>noise</b>.</p>")
    page=model(modelVersions=[version(14,"lora",publishedAt="2026-05-01",baseModel="Pony"),version(13,"lora",publishedAt="2026-04-01",availability="EarlyAccess"),version(15,"lora",publishedAt="2026-04-02",paidAccess={"permanent":True,"endsAt":None}),v2,v1]); hug=[{"type":"file","path":"split/x.safetensors","size":5,"lfs":{"oid":"new"}}]
    asked=[]; large=lambda id,**more: version(id,"lora",files=[{"name":"m.safetensors","type":"Model","sizeKB":6.7e6}],**more)
    def answer(url):
        if "/api/v1/models?ids=" in url: asked.append(url); return {"items":[page,{**page,"id":8}]},{}  # all in one request; 9 was taken away
        if "/api/models/a/b/tree" in url: return hug,{}
        if "/api/v1/models?" in url: return {"items":[model(id=n,name=f"M{n}",type="Checkpoint",modelVersions=[large(n,baseModel=b)]) for n,b in ((7,"Pony"),(31,"Pony"),(32,"Pony"),(33,"SDXL 1.0"),(34,"Other"))]+[model(id=35,name="Sexy film",type="Checkpoint",modelVersions=[large(35,baseModel="Pony")]),model(id=36,name="Sold",type="Checkpoint",modelVersions=[large(36,baseModel="Pony",paidAccess={"permanent":True,"endsAt":None})])]},{}
        raise OSError("down")
    M.fetch_json=answer; n=finds.found([])["newer"][key]; assert (n["version"],n["name"],n["about"],n["file"],n["here"])==(12,"v2","Less noise.","lora.safetensors",False) and n["fit"] in M.FITS,n
    first=finds.found([]); assert [c["id"] for c in first["items"] if c["kind"]=="picture"]==[7,33,31,32] and first["part"] and "civitai:7" in finds.here() and "civitai:31" not in finds.here()  # the page marks the installed one; nothing Slate cannot draw with, and not one family after the other
    (config.MODELS/"loras/lora2.safetensors").write_bytes(LORA); M.remember("loras/lora2.safetensors",M.civitai_info(page,v2)); n=finds.found([])["newer"]; assert n[key]["here"] and "loras/lora2.safetensors" not in n
    (config.MODELS/"loras/x.safetensors").write_bytes(LORA); info={"site":"huggingface","id":"a/b","url":"https://h/a/b","file":"x.safetensors","sha":"old"}
    M.remember("loras/x.safetensors",info); n=finds.found([],True)["newer"]["loras/x.safetensors"]; assert n["file"]=="split/x.safetensors" and not n["here"]
    M.remember("loras/x.safetensors",{**info,"sha":"new"}); assert "loras/x.safetensors" not in finds.found([])["newer"] and "loras/x.safetensors" not in finds.newer()
    for n in (8,9): (config.MODELS/f"loras/m{n}.safetensors").write_bytes(LORA); M.remember(f"loras/m{n}.safetensors",{**ours,"id":n})
    asked.clear(); n=finds.newer(); assert len(asked)==1 and all(f"ids={i}" in asked[0] for i in (7,8,9)) and n["loras/m8.safetensors"]["model"]==8 and key in n and "loras/m9.safetensors" not in n
    def delete(path): (config.MODELS/path).unlink(); M.forget([path])
    for n in (8,9): delete(f"loras/m{n}.safetensors")
    M.fetch_json=lambda url: 1/0; assert finds.found([])["items"]  # for a day nobody is asked again
    def down(url): raise OSError("down")
    M.fetch_json=down
    try: finds.found([],True); assert False
    except OSError: assert finds.found([])["items"]  # what was found before stays
    M.fetch_json=old
    for f in ("lora2","x"): delete(f"loras/{f}.safetensors")
    M.set_keys({"huggingface":""}); assert M.check_keys()=={"civitai":"works","huggingface":""}; M.store("keys.json",{"civitai":"old"}); assert M.check_keys()["civitai"]=="refused"; M.store("keys.json",{"civitai":"secret"})

    # what is known of a file goes with it (test_room.py deletes)
    (config.MODELS/"vae").mkdir(); delete("checkpoints/mine.safetensors"); assert "checkpoints/mine.safetensors" not in M.stored("models.json") and "loras/lora.safetensors" in M.stored("models.json")

    # damaged: longer or shorter than the file says. It is said, not looked up, and the new download takes its place
    f=config.MODELS/"loras/lora.safetensors"; item=lambda: next(i for i in M.installed()["items"] if i["path"]=="loras/lora.safetensors")
    def refused(path):
        try: M.renew(path); assert False,path
        except M.Problem as e: return str(e)
    assert not item()["damaged"] and M.here("lora.safetensors") and "not damaged" in refused("loras/lora.safetensors"); M.DOWNLOADS.clear()
    for raw in (LORA+b"\0"*500_000,LORA[:-500_000]):
        f.write_bytes(raw); assert item()["damaged"] and not M.here("lora.safetensors") and M.unknown({"loras/lora.safetensors":1},(),{})==[]
        M.renew("loras/lora.safetensors")
        for _ in range(300):
            if M.downloads()["items"][0]["status"] not in ("waiting","running"): break
            nap(0.05)
        assert M.downloads()["items"][0]["status"]=="done" and f.read_bytes()==LORA and not item()["damaged"] and item()["words"]==["grainy film, "],M.downloads()
    (config.MODELS/"vae/part.safetensors").write_bytes(b"\0"*2_000_000); assert "does not find" in refused("vae/part.safetensors"); delete("vae/part.safetensors")
    FILES["bad"]=LORA+b"\0"; v=version(3,"bad",hashlib.sha256(FILES["bad"]).hexdigest()); M.DOWNLOADS.clear(); M.add("Bad",v["files"][0]["downloadUrl"],len(FILES["bad"]),"","",None,"bad.safetensors")
    for _ in range(300):
        if M.downloads()["items"][0]["status"] not in ("waiting","running"): break
        nap(0.05)
    assert "not a valid" in M.downloads()["items"][0]["error"] and not M.here("bad.safetensors")  # damaged on the site itself
    print("ok: fit, search, folders, resumed and refused downloads, keys, lookup, finds")
main()
