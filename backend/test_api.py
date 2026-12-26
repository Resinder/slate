"""Self-check for the public API and for who gets in, with the fake engines of test_film.py. Run: python test_api.py"""
import sys, os, asyncio, http.server, inspect, json, re, threading, time, urllib.parse, urllib.request
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config, scratch
config.DATA=scratch.folder()/"data"; config.SETTINGS.clear()  # before the imports below copy it
from test_film import *
import api as A, export, library, phones, setup
from web import jobs, quick, store, studio
A.PAUSES=(.1,.1); HEARD=[]; V="/api/v1"; SMALL={"fmt":"Custom","cw":64,"ch":64}

def ask(method, target, body=None, peer="127.0.0.1", host="127.0.0.1:7860", raw=None, kind="http", **headers):
    """One request straight to the app, from any address: (status, answer). The target is what a client would send."""
    path,_,query=target.partition("?"); data=raw or [b"" if body is None else json.dumps(body).encode()]; ask.read=0; sent=[]
    parts=[{"type":"http.request","body":b,"more_body":i+1<len(data)} for i,b in enumerate(data)]
    names=[(k.replace("_","-").encode(),v.encode()) for k,v in {"content-type":"application/json",**headers}.items()]+[(b"host",h.encode()) for h in ([host] if isinstance(host,str) else host)]
    async def receive():
        ask.read+=1
        if parts: return parts.pop(0)
        await asyncio.sleep(3600)  # the client waits for its answer
    async def send(m): sent.append(m)
    scope={"type":kind,"asgi":{"version":"3.0"},"http_version":"1.1","method":method,"scheme":"http","path":urllib.parse.unquote(path),"raw_path":path.encode(),"query_string":query.encode(),"root_path":"","headers":names,"client":(peer,50000),"server":("0.0.0.0",7860)}
    asyncio.run(server.app(scope,receive,send)); text=b"".join(m.get("body",b"") for m in sent)
    try: text=json.loads(text)
    except ValueError: pass
    ask.cookie=dict(sent[0].get("headers",[])).get(b"set-cookie",b"").decode()
    return sent[0]["status"],text
def refused(status, code, answer):
    s,d=answer; assert s==status and list(d)==["error"] and set(d["error"])=={"code","message"} and d["error"]["code"]==code and d["error"]["message"],answer
def make(**job):
    r=api("POST",V+"/jobs",job); assert r["status"]=="queued" and r["url"]==f"http://127.0.0.1:{PORT}{V}/jobs/{r['id']}",r; return r["id"]
def end(jid):
    for _ in range(40):
        v=api("GET",f"{V}/jobs/{jid}?wait=5")
        if v["status"] not in ("queued","running"): return v
    raise AssertionError(v)
def load(url):
    with urllib.request.urlopen(url,timeout=30) as r: return r.read(),r.headers["content-type"]

class Tool(http.server.BaseHTTPRequestHandler):
    """The tool that is called back. /bad never works, /late works the second time, /moved leads to /secret."""
    def do_POST(self):
        HEARD.append((self.path,json.loads(self.rfile.read(int(self.headers["content-length"]))))); n=sum(p==self.path for p,_ in HEARD)
        self.send_response(302 if self.path=="/moved" else 500 if self.path=="/bad" or self.path=="/late" and n==1 else 200); self.send_header("Location","/secret"); self.end_headers()
    def do_GET(self): HEARD.append((self.path,None)); self.send_response(200); self.end_headers()
    def log_message(self,*a): pass
def heard(path, times):
    for _ in range(200):
        if sum(p==path for p,_ in HEARD)>=times: break
        time.sleep(.05)
    time.sleep(.4); got=[d for p,d in HEARD if p==path]; assert len(got)==times,(path,HEARD); return got[-1] if got else None

def test_jobs():
    photo=media("a.jpg","-f","lavfi","-i","testsrc=s=128x96","-frames:v","1"); song=media("a.wav","-f","lavfi","-i","sine=d=3")
    movie=media("a.mp4","-f","lavfi","-i","testsrc=s=64x64:d=2:r=24","-f","lavfi","-i","sine=d=2","-pix_fmt","yuv420p","-shortest")
    # everything the page can ask for can be asked for here
    assert set(inspect.signature(quick.generate).parameters)-{"topic","file","musicseconds","take"}==set(A.Clip.model_fields)-{"prompt","start","callback"}

    up=send(V+"/files",movie); assert up["kind"]=="video" and 1.9<up["seconds"]<2.2,up
    pic=send(V+"/files",photo); assert set(pic)=={"id","kind"} and pic["kind"]=="image",pic
    tune=send(V+"/files",song); assert tune["kind"]=="audio",tune
    send(V+"/files",b"not a file",400); assert len(list(OUT.glob("api_*")))==3

    v=end(make(kind="image",prompt="a cup",look=next(iter(config.LOOKS)),**SMALL)); f=v["files"][0]
    assert (v["kind"],v["status"],v["error"],f["type"],f["name"])==("image","done",None,"image",v["id"]+".png"),v
    data,kind=load(f["url"]); assert data[:4]==b"\x89PNG" and kind=="image/png" and data==load(f"http://127.0.0.1:{PORT}{V}/files/{v['id']}")[0]
    assert end(make(kind="image",prompt="a cup",start=pic["id"],**SMALL))["status"]=="done"
    refused(400,"bad_request",ask("POST",V+"/jobs",{"kind":"image","start":pic["id"],"cutout":True}))   # its model is missing; words are not
    HAVE.add("references"); ASKED.clear(); end(make(kind="image",prompt="image 1 and image 2",refs=[pic["id"],pic["id"]],**SMALL)); assert len(ASKED[0][1])==2,ASKED
    m=end(make(kind="music",prompt="lo-fi",seconds=6,start=tune["id"])); assert (m["kind"],m["files"][0]["type"],MUSIC[-1])==("music","audio",(6,.5)),(m,MUSIC)
    w=end(make(kind="voice",prompt="Hello.",how="whispering")); assert w["kind"]=="voice" and w["files"][0]["type"]=="audio" and ASKED[-1][0]=="Hello.",(w,ASKED)
    x=end(make(kind="video",prompt="a fox",seconds=1,**SMALL)); assert x["files"][0]["type"]=="video",x
    assert end(make(kind="video",prompt="a fox",start=up["id"],voicetext="Hello there.",music=True,**SMALL))["status"]=="done"
    assert len(list(OUT.glob("api_*")))==3   # the uploads stay for the next job

    # a dub: listened to, translated and spoken in one go; the page finds it too
    import test_dub as D
    D.fakes(); HAVE.discard("dub"); talk=send(V+"/files",D.video()); job={"kind":"dub","start":talk["id"],"to":"tr","sure":True}; refused(400,"bad_request",ask("POST",V+"/jobs",job)); HAVE.add("dub")
    for bad in ({"sure":False},{"to":""},{"people":99},{"prompt":"x"}): refused(422,"invalid",ask("POST",V+"/jobs",{**job,**bad}))
    refused(400,"bad_request",ask("POST",V+"/jobs",{**job,"to":"xx"})); refused(400,"bad_request",ask("POST",V+"/jobs",{**job,"start":pic["id"]})); refused(404,"not_found",ask("POST",V+"/jobs",{**job,"start":"000000000000"}))
    y=end(make(**job,title="Harbour")); assert (y["kind"],y["status"],y["files"][0]["name"])==("dub","done",y["id"]+".mp4") and [(d["title"],d["ready"],d["lines"]) for d in api("GET","/dubs")["items"]]==[("Harbour",True,3)],y
    radio=send(V+"/files",D.media("radio.wav","-i",TMP/"talk.mov","-vn")); y=end(make(**{**job,"start":radio["id"]})); assert (y["status"],[(f["name"],f["type"]) for f in y["files"]])==("done",[(y["id"]+".wav","audio")]) and api("GET","/dubs")["items"][0]["title"]=="Recording",y; next(OUT.glob(f"api_{radio['id']}*")).unlink()
    D.DOWN.append(1); assert end(make(**job))["error"]=="The writer did not answer."; D.DOWN.clear(); assert sum(f.name.startswith("api_"+talk["id"]) for f in OUT.glob("api_*"))==1; next(OUT.glob(f"api_{talk['id']}*")).unlink()

    # what cannot be made is refused at once
    for bad in ({"look":"nice"},{"motion":"jump"},{"fmt":"huge"},{"voice":"lib:000000000000"},{"imgmodel":"gone"},{"vidmodel":"gone"},{"refs":[pic["id"]]},{"callback":"ftp://x"},{"callback":"x"},{"callback":"http://x:y"}):
        refused(400,"bad_request",ask("POST",V+"/jobs",{"kind":"video","prompt":"x",**bad}))
    for bad in ({},{"kind":"video"},{"kind":"video","prompt":" "},{"kind":"cake","prompt":"x"},{"kind":"video","prompt":"x","colour":"red"},{"kind":"film","prompt":"x","scenes":99},{"kind":"film","prompt":"x","start":pic["id"]}):
        refused(422,"invalid",ask("POST",V+"/jobs",bad))
    refused(422,"invalid",ask("POST",V+"/jobs",raw=[b"{"])); refused(422,"invalid",ask("GET",V+"/jobs/000000000000?wait=61"))
    refused(404,"not_found",ask("POST",V+"/jobs",{"kind":"image","prompt":"x","start":"000000000000"})); refused(404,"not_found",ask("GET",V+"/jobs/000000000000"))
    refused(404,"not_found",ask("DELETE",V+"/jobs/x")); refused(404,"not_found",ask("GET",V+"/nothing")); refused(405,"method_not_allowed",ask("PUT",V+"/jobs"))
    assert "detail" in ask("GET","/film/000000000000")[1]   # the page still gets the shape it knows
    real=store.models; store.models=lambda: 1/0
    try: urllib.request.urlopen(f"http://127.0.0.1:{PORT}{V}/options"); assert False
    except urllib.error.HTTPError as e: refused(500,"internal",(e.code,json.loads(e.read())))
    store.models=real
    o=api("GET",V+"/options"); gone=[m["id"] for m in o["missing"]]; assert o["shots"] and o["defaults"]["fps"]==24 and "picture" in gone and "references" not in gone,o
    d=api("GET",V+"/openapi.json"); assert all(p.startswith(V) for p in d["paths"]) and V+"/jobs" in d["paths"] and b"openapi.json" in ask("GET",V+"/docs")[1]

    # one job at a time: asking with wait answers when the time is over or the job ends, and both can be stopped
    HOLD.clear(); a=make(kind="video",prompt="a",**SMALL); b=make(kind="video",prompt="b",**SMALL); t=time.time(); v=api("GET",f"{V}/jobs/{a}?wait=1"); assert v["status"]=="running" and v["step"] and .9<time.time()-t<4,v
    assert api("GET",f"{V}/jobs/{b}")["status"]=="queued"; api("DELETE",f"{V}/jobs/{b}"); assert api("DELETE",f"{V}/jobs/{a}")["id"]==a
    assert [end(i)["status"] for i in (a,b)]==["cancelled"]*2; HOLD.set(); assert api("DELETE",f"{V}/jobs/{a}")["status"]=="cancelled" and [j["id"] for j in api("GET",V+"/jobs?limit=2")["jobs"]]==[b,a]
    def broken(*a,**k): raise RuntimeError("no luck")
    good=P.comfy_i2v; P.comfy_i2v=broken; v=end(make(kind="video",prompt="a",**SMALL)); P.comfy_i2v=good; assert (v["status"],v["error"],v["files"])==("failed","no luck",[]),v

    # after a restart what is finished is found on the disk
    done=[j for j in api("GET",V+"/jobs?limit=200")["jobs"] if j["status"]=="done"]; assert {j["kind"] for j in done}=={"image","music","voice","video","dub"}
    old=dict(jobs.JOBS); jobs.JOBS.clear(); by=lambda j: j["id"]; assert sorted(api("GET",V+"/jobs?limit=200")["jobs"],key=by)==sorted(done,key=by) and end(m["id"])==m; jobs.JOBS.update(old)

    # an upload goes a day after it was last used
    for i in (up,pic): os.utime(next(OUT.glob(f"api_{i['id']}*")),(0,time.time()-A.DAY-60))
    end(make(kind="image",prompt="a cup",start=pic["id"],**SMALL)); A.sweep(); assert sorted(f.name[4:16] for f in OUT.glob("api_*"))==sorted([pic["id"],tune["id"]])
    for name in ("..%5Csecret.txt","test.json",f"api_{pic['id']}",next(OUT.glob("api_*")).name,x["id"]+".json",x["id"]+"_raw.mp4"): refused(404,"not_found",ask("GET",f"{V}/files/{name}"))
    print("api jobs OK")

def versions(broken):
    """A film with versions for platforms in the same job, more of them later, and the film in another language as a film of its own."""
    kinds=lambda v: [(f.get("platform"),f["type"]) for f in v["files"]]; order=lambda **job: ask("POST",V+"/jobs",job)
    v=end(make(kind="film",prompt="a robot",settings={**SMALL,"lang":"en"},platforms=["square","square"],frame="fit")); jid=v["id"]; assert v["status"]=="done" and kinds(v)==[(None,"video"),("square","video")] and film.load(jid)["exports"][0]["look"]=="fit",v
    assert make(kind="versions",start=jid,platforms=["tiktok","editor"])==jid; v=end(jid); assert v["status"]=="done" and kinds(v)==[(None,"video"),("square","video"),("tiktok","video"),("editor","archive")],v
    assert load(v["files"][2]["url"])[1]=="video/mp4" and load(v["files"][3]["url"])[0][:2]==b"PK" and P.ff_size(OUT/v["files"][2]["name"])==(1080,1920); jobs.JOBS.clear(); assert end(jid)==v

    was=export.version; at=threading.Event()
    def waits(j,ctx,to,look): j["step"]="Framing"; at.set(); HOLD.wait(20); P.check_stop()
    HOLD.clear(); export.version=waits; make(kind="versions",start=jid,platforms=["reels","feed"]); assert at.wait(20); now=api("GET",f"{V}/jobs/{jid}"); assert (now["status"],now["step"],now["files"])==("running","Reels (1 of 2): Framing",[]),now
    refused(409,"conflict",order(kind="versions",start=jid,platforms=["reels"])); refused(409,"conflict",order(kind="translation",start=jid,to="de"))
    api("DELETE",f"{V}/jobs/{jid}"); HOLD.set(); w=end(jid); export.version=was; assert w["status"]=="cancelled" and w["files"]==v["files"],w   # what was there stays

    said=planner.dub; planner.dub=lambda lines,lang,shorter=False: [f"{lang} {i}" for i in range(len(lines))]; w=end(make(kind="translation",start=jid,to="de",platforms=["square"])); c=film.load(w["id"])
    assert (w["kind"],w["status"],kinds(w))==("film","done",[(None,"video"),("square","video")]) and w["id"]!=jid and c["settings"]["lang"]=="de" and c["scenes"][0]["narration"]=="German 0" and c["title"].endswith("(German)") and end(jid)["files"]==v["files"],w
    planner.dub=broken; w=end(make(kind="translation",start=jid,to="tr")); planner.dub=said; assert (w["status"],w["error"],w["files"])==("failed","no luck",[]) and not list(OUT.glob(w["id"]+"*")),w

    refused(400,"bad_request",order(kind="film",prompt="x",platforms=["vhs"]))
    for bad in ({"kind":"versions","platforms":["vhs"]},{"kind":"translation","to":"xx"},{"kind":"translation","to":"en"},{"kind":"translation","to":"de","platforms":["vhs"]}): refused(400,"bad_request",order(start=jid,**bad))
    for bad in ({"kind":"versions"},{"kind":"versions","platforms":[]},{"kind":"versions","platforms":["tiktok"],"frame":"bend"},{"kind":"translation"}): refused(422,"invalid",order(start=jid,**bad))
    good=({"kind":"versions","platforms":["tiktok"]},{"kind":"translation","to":"de"})
    for job in good: refused(404,"not_found",order(start="0"*12,**job))
    c=film.load(jid); c["scenes"][0]["narration"]+=" More."; film.save(c)   # changed since it was made
    for job in good: refused(400,"bad_request",order(start=jid,**job))

def test_film_in_one():
    jid=make(kind="film",synopsis="a robot",style="oil",settings=SMALL); v=end(jid); f=v["files"][0]
    assert (v["kind"],v["status"],len(v["files"]))==("film","done",1) and re.fullmatch(jid+"_film[0-9a-f]{8}.mp4",f["name"]) and v in api("GET",V+"/jobs")["jobs"],v
    c=api("GET","/film/"+jid); assert c["style"]=="oil" and load(f["url"])==load(f"http://127.0.0.1:{PORT}{V}/files/{jid}") and load(f["url"])[1]=="video/mp4"
    for part in OUT.glob(jid+"*"):   # the film itself, not what it is made of
        if part.name!=f["name"]: refused(404,"not_found",ask("GET",f"{V}/files/{part.name}"))
    old=dict(jobs.JOBS); jobs.JOBS.clear(); assert end(jid)==v
    def broken(*a,**k): raise RuntimeError("no luck")
    good=P.comfy_i2v; P.comfy_i2v=broken; v=end(make(kind="film",prompt="a robot",settings=SMALL)); P.comfy_i2v=good; assert (v["status"],v["error"],v["files"])==("failed","no luck",[]),v
    jobs.JOBS.clear(); assert end(v["id"])["error"]=="no luck"
    e=library.put(name="Ada",kind="person",look="a girl"); library.put(name="Voice",kind="voice"); assert api("GET",V+"/options")["library"]==[{"id":e["id"],"name":"Ada","kind":"person","look":"a girl","about":""}]
    v=end(make(kind="film",prompt="a robot",cast=[e["id"]],settings=SMALL)); assert v["status"]=="done" and "Ada" in [c["name"] for c in api("GET","/film/"+v["id"])["cast"]],v; refused(404,"not_found",ask("POST",V+"/jobs",{"kind":"film","prompt":"x","cast":["0"*12]}))
    # a finished script: what cannot be read is refused at once, and its words are the film's
    says="Ada: Tea?\nBo: Please.\n\n[An empty cup]"; assert [len(s["lines"]) for s in api("POST","/script",{"text":says})["scenes"]]==[2,0]; api("POST","/script",{"text":"FADE IN:"},fail=400)
    long=api("POST","/script",{"text":"Title: Tea\n"+"".join(f"\nINT. ROOM {i}\n" for i in range(60))}); assert long["title"]=="Tea" and long["scenes"]==[] and [p["scenes"] for p in long["parts"]]==[48,12],long
    assert send("/script/file",says.encode())=={"text":says}; send("/script/file",b"%PDF-1.7",fail=400)
    refused(400,"bad_request",ask("POST",V+"/jobs",{"kind":"film","prompt":"FADE IN:","exact":True}))
    chat=planner._llm_chat; planner._llm_chat=lambda *a,**k: json.dumps({"lang":"English","title":"Tea","style":"warm","cast":[],"scenes":[{"scene":1,"visual":"Ada and Bo at a table","narration":"invented"}]})
    v=end(make(kind="film",prompt=says,exact=True,settings=SMALL)); planner._llm_chat=chat; c=api("GET","/film/"+v["id"]); a,b=c["scenes"]
    assert v["status"]=="done" and (a["narration"],[x["narration"] for x in a["replies"]],b["visual"],b["narration"])==("Tea?",["Please."],"An empty cup","") and [x["name"] for x in c["cast"]]==["Ada","Bo"],(v,c)
    plan=planner.plan_film; planner.plan_film=broken; v=end(make(kind="film",prompt="a robot")); planner.plan_film=plan; assert v["status"]=="failed" and v["error"] and not film.manifest(v["id"]).exists(),v
    HOLD.clear(); jid=make(kind="film",prompt="a robot",settings=SMALL)
    for _ in range(300):
        if film.load(jid): break
        time.sleep(.05)
    api("DELETE",f"{V}/jobs/{jid}"); assert end(jid)["status"]=="cancelled"; HOLD.set(); jobs.JOBS.clear(); v=end(jid); assert v["status"]=="failed" and "not finished" in v["error"],v
    jobs.JOBS.update(old); versions(broken)
    has=models.has; models.has=lambda sid: False
    for bad in ({"sfx":True},{"detail":True,"upscale":"1080p"},{"colour":"red"},{"fmt":"huge"},{"cw":"x"},{"voice":"lib:000000000000"},{"lang":"xx"},{"fmt":["x"]}): refused(400,"bad_request",ask("POST",V+"/jobs",{"kind":"film","prompt":"x","settings":bad}))
    models.has=has; print("api film OK")

def test_callback():
    tool=http.server.ThreadingHTTPServer(("127.0.0.1",0),Tool); threading.Thread(target=tool.serve_forever,daemon=True).start(); at=f"http://127.0.0.1:{tool.server_port}"; hi={"kind":"voice","prompt":"Hi."}
    jid=make(**hi,callback=at+"/good"); assert heard("/good",1)==end(jid)
    make(**hi,callback=at+"/late"); heard("/late",2)
    jid=make(**hi,callback=at+"/bad"); heard("/bad",3); assert end(jid)["status"]=="done"   # a tool that is away does not hurt the job
    make(**hi,callback=at+"/moved"); heard("/moved",3); heard("/secret",0)
    HOLD.clear(); jid=make(kind="video",prompt="a",**SMALL,callback=at+"/stopped"); api("DELETE",f"{V}/jobs/{jid}"); assert heard("/stopped",1)["status"]=="cancelled"; HOLD.set()
    jid=make(**hi); end(jid); A.call_back(at+"/far",jid,"",True); heard("/far",0)   # from another computer: looked at again when it is sent
    print("api callback OK")

def test_access():
    studio.restart=lambda: None; stored=lambda: json.loads((config.DATA/"settings.json").read_text()); job={"kind":"voice","prompt":"Hi."}; far={"peer":"192.168.1.7","host":"192.168.1.5:7860"}
    def no(*a,**k): refused(403,"forbidden",ask(*a,**k));
    def yes(*a,status=200,**k): s,d=ask(*a,**k); assert s==status,(a,k,s,d); return d
    key=yes("POST","/setup/api/keys",{"name":" n8n "})["key"]; bearer={"authorization":"Bearer "+key}; hashed=stored()["api_keys"][0]["hash"]
    assert len(key)>40 and key not in json.dumps(stored()) and stored()["api_keys"][0]["name"]=="n8n"; kept=json.dumps(yes("GET","/setup/api")); assert key not in kept and hashed not in kept; yes("POST","/setup/api/keys",{"name":" "},status=400)

    # off, as it comes: only this computer, and a key helps nobody else
    for me in ({},{"host":"localhost:7860"},{"peer":"::1"},{"peer":"::ffff:127.0.0.1"}): yes("GET","/",**me); yes("GET",V+"/jobs",**me)
    for path in ("/",V+"/jobs"): assert ask("GET",path,host="evil.example")==(400,b"Invalid host header"); no("GET",path,**far,**bearer); no("GET",path,peer="192.168.1.7",**bearer)
    no("POST",V+"/jobs",job,origin="https://evil.example"); assert ask("POST","/film",{},origin="https://evil.example")==(403,{"error":"cross-site request refused"})

    # on: from elsewhere the API with a key, from here everything as before
    assert yes("POST","/setup/api",{"on":True})["on"] and stored()["api_open"] is True
    for me in ({},{"host":"localhost"},{"peer":"::1"},{"peer":"::ffff:127.0.0.1"}): yes("GET","/",**me); yes("GET","/setup/api",**me); yes("GET",V+"/jobs",**me)
    yes("POST",V+"/jobs",job,status=202); no("POST",V+"/jobs",job,origin="https://evil.example"); no("POST",V+"/jobs",job,origin="null")
    d=yes("POST",V+"/jobs",job,status=202,**far,**bearer); assert d["url"].startswith("http://192.168.1.5:7860/"),d; yes("GET",V+"/files/"+end(d["id"])["files"][0]["name"],**far,**bearer)
    for wrong in ({},{"authorization":key},{"authorization":"Basic "+key},{"authorization":"Bearer"},{"authorization":"Bearer "+key[:-1]},{"authorization":"Bearer "+hashed},{"x_api_key":key}):
        no("POST",V+"/jobs",job,**far,**wrong); assert ask.read==0   # refused before the body is read
    no("GET",f"{V}/jobs?key={key}&token={key}&authorization=Bearer%20{key}",**far)
    for path in ("/","/films","/setup/api","/outputs/x.png","/static/app.js","/docs","/openapi.json","/health","/api/v1","/api/v1/","/api/v11/jobs","/api/v1/../../film","/api/v1/../setup/api","/api/v1/%2e%2e/setup/api",
        "/api/v1/jobs/..%2f..%2fsetup","/api/v1/files/..%5Cx","/api/v1%2fjobs","//api/v1/jobs","/API/v1/jobs","/api/v1/%6aobs","/api/v1/jobs%00","/api/v1/jobs%0a"): no("GET",path,**far,**bearer)
    no("POST","/setup/api/keys",{"name":"mine"},**far,**bearer); no("DELETE","/setup/api/keys/x",**far,**bearer); no("GET",V+"/jobs",kind="websocket",**far,**bearer)
    # this computer in the name of another: a page after DNS rebinding, a container, a proxy, two hosts or none
    for other in ({"host":"evil.example"},{"host":"host.docker.internal:7860"},{"host":["127.0.0.1","evil.example"]},{"host":[]},{"x_forwarded_for":"203.0.113.9"},{"forwarded":"for=203.0.113.9"},{"x_real_ip":"203.0.113.9"}): no("GET",V+"/jobs",**other); no("GET","/setup/api",**other,**bearer)
    yes("GET",V+"/jobs",host="host.docker.internal:7860",**bearer)
    # another computer that says it is this one
    for claim in ({},{"host":"localhost:7860"},{"x_forwarded_for":"127.0.0.1"},{"forwarded":"for=127.0.0.1"},{"x_real_ip":"127.0.0.1"}): no("GET",V+"/jobs",peer="192.168.1.7",**claim); no("GET","/",peer="fe80::1%3",**claim)

    # size: what a client says, and what it sends without saying
    limits=A.MAX_FILE,A.MAX_JSON; A.MAX_JSON=1000; A.MAX_FILE=3000; part=b'--B\r\nContent-Disposition: form-data; name="file"; filename="x"\r\n\r\n'; form={"content-type":"multipart/form-data; boundary=B"}
    refused(413,"too_large",ask("POST",V+"/jobs",job,content_length="1001")); assert ask.read==0; refused(413,"too_large",ask("POST",V+"/jobs",raw=[b" "*600]*2))
    refused(413,"too_large",ask("POST",V+"/files",raw=[part,*[b"x"*1000]*9],**form)); assert ask.read<6; refused(400,"bad_request",ask("POST",V+"/files",raw=[part,b"x"*2000,b"\r\n--B--\r\n"],**form)); A.MAX_FILE,A.MAX_JSON=limits

    # a callback from elsewhere cannot reach the services that trust this computer
    for url in ("http://127.0.0.1:7860/setup/restart","http://localhost:11434/","http://[::1]/","http://2130706433/","http://169.254.169.254/","http://0.0.0.0:7860/","http://[::ffff:127.0.0.1]/"): refused(400,"bad_request",ask("POST",V+"/jobs",{**job,"callback":url},**far,**bearer)); refused(400,"bad_request",ask("POST",V+"/jobs",{**job,"callback":url},peer="192.168.1.7",host="localhost",**bearer))

    # switched off, or its key removed: that counts at once
    yes("POST","/setup/api",{"on":False}); no("GET",V+"/jobs",**far,**bearer); assert "api_open" not in stored(); yes("POST","/setup/api",{"on":True}); yes("GET",V+"/jobs",**far,**bearer)
    two=yes("POST","/setup/api/keys",{"name":"two"})["key"]; first=yes("GET","/setup/api")["keys"][0]["id"]; assert [k["name"] for k in yes("DELETE","/setup/api/keys/"+first)["keys"]]==["two"]
    no("GET",V+"/jobs",**far,**bearer); yes("GET",V+"/jobs",**far,authorization="bearer "+two); print("api access OK")

def guest_and_typed(is_, far, ask):
    show=lambda: is_(200,"GET","/setup/phones"); try_=lambda said,status=403,peer="192.168.1.7": is_(status,"POST","/pair",{"code":said},peer=peer,host=far["host"],user_agent="Windows NT")
    # typed: small letters and spaces are fine. Five wrong ones, from anywhere, end it, and the page says so; the one in the link goes on
    d=show(); typed=d["typed"]; link=phones.code["is"]; assert re.fullmatch(r"[A-Z2-9]{4}-[A-Z2-9]{4}",typed) and not d["guessed"] and d["own"] is False
    for n in range(5): try_("AAAA-AAAA",peer=f"192.168.1.{20+n}")
    try_(typed); d=show(); assert d["guessed"] and d["typed"]!=typed and phones.code["is"]==link
    try_(d["typed"].lower().replace("-"," "),200); guest={**far,"cookie":ask.cookie.split(";")[0]}; try_(d["typed"]); try_(link)
    # it works, but does not delete, whatever the address looks like; a note is not a deletion
    assert is_(200,"GET","/device",**guest)=={"name":"Windows computer","own":False} and is_(200,"GET","/device")=={"name":"","own":True}; is_(200,"GET","/films",**guest)
    for how,path in (("DELETE","/item/000000000000"),("DELETE","//item/000000000000"),("DELETE","/deleted"),("DELETE","/%64eleted"),("DELETE","/library/x"),("DELETE","/film/x/notes/../../item/x"),("POST","/models/delete"),("POST","/models/delete/")): assert "may not delete" in is_(403,how,path,{},**guest)["error"],path
    for how,path in (("POST","/models/delete%0A"),("POST","/models/keys%0A"),("DELETE","/film/x/notes/y%0A"),("GET","/films%00")): assert "no address" in is_(400,how,path,{} if how!="GET" else None,**guest)["error"],path  # some servers end a path before a new line
    assert "may not delete" not in str(ask("DELETE","/film/000000000000/notes/x",**guest))
    # the computer allows it, or takes it back, and that counts at once; it can also give it a name
    id=show()["phones"][-1]["id"]; d=is_(200,"POST","/setup/phones/"+id,{"own":True,"name":" Desk "}); assert d["phones"][-1]["own"] and d["phones"][-1]["name"]=="Desk"
    assert "may not delete" not in str(ask("DELETE","/item/000000000000",**guest)); is_(403,"POST","/setup/phones/"+id,{"own":True},**guest); is_(403,"POST","/setup/phones/code",{"own":True},**guest)
    is_(200,"POST","/setup/phones/"+id,{"own":False}); is_(403,"DELETE","/item/000000000000",**guest)
    # "my own device" is said where the code is, and holds for one device
    is_(200,"POST","/setup/phones/code",{"own":True}); try_(show()["typed"],200); d=show(); assert d["phones"][-1]["own"] and d["own"] is False
    # devices from before there was the choice go on as they were
    assert phones.deletes({"id":"x"})
    # a server without a screen: always open, always with a code, which its log says
    said=[]; real=phones.report.say; phones.report.say=said.append; setup.HOST="0.0.0.0"; setup.save(phones_open=False)
    try:
        assert setup.listens()=="0.0.0.0" and phones.on(); is_(403,"GET","/films",**far); phones.announce(); now=lambda: said[-1].split(": ")[-1]; first=now(); try_(first,200); assert len(said)==2 and now()!=first and show()["fixed"]
        for _ in range(5): try_("x")
        assert len(said)==3
    finally: setup.HOST=""; phones.report.say=real; phones.code["until"]=0; setup.save(phones_open=True)
def whose(is_, me):
    """Every page says on which other device a job was ordered, and a job of another one is only stopped when somebody is sure."""
    seen=lambda **k: next((j["from"] for j in is_(200,"GET","/health",**k)["jobs"] if j["id"]==fid),None)
    for theirs,others,name in ((me,{},"iPhone"),({},me,phones.HERE)):
        HOLD.clear(); fid=is_(200,"POST","/film",{"blank":True},**theirs)["fid"]; v=is_(200,"GET","/film/"+fid,**theirs); is_(200,"POST","/film/"+fid,{"rev":v["rev"],"scenes":[{"visual":"a dog","seconds":2}]},**theirs)
        is_(200,"POST",f"/film/{fid}/render",{},**theirs); assert (seen(**theirs),seen(**others))==("",name)
        assert is_(200,"POST","/cancel/"+fid,{},**others)=={"ok":False,"from":name} and not jobs.JOBS[fid]["cancel"]
        if theirs: phones.change(setup.keys_of("phones")[0]["id"],name="Deniz"); assert seen(**others)=="Deniz"; phones.change(setup.keys_of("phones")[0]["id"],name="iPhone")
        assert is_(200,"POST","/cancel/"+fid,{"sure":True} if theirs else {},**(others if theirs else theirs))=={"ok":True,"from":""}; HOLD.set()
        for _ in range(500):
            if jobs.JOBS[fid]["status"]!="running": break
            time.sleep(.02)
        assert jobs.JOBS[fid]["status"]=="cancelled",jobs.JOBS[fid]
def test_phones():
    far={"peer":"192.168.1.7","host":"192.168.1.5:7860"}; stored=lambda: json.loads((config.DATA/"settings.json").read_text()); started=[]; studio.restart=lambda: started.append(1); studio.restart.on=False
    def is_(status,*a,**k): s,d=ask(*a,**k); assert s==status,(a,k,s,d); return d
    def scanned():  # what the camera reads: the squares of the page, seen as a picture
        d=is_(200,"GET","/setup/phones"); n,path=d["codes"][0]["drawn"]; m=np.full((n,n),255,np.uint8)
        for x,y in re.findall(r"M(\d+) (\d+)h1v1h-1z",path): m[int(y),int(x)]=0
        said=cv2.QRCodeDetectorAruco().detectAndDecode(cv2.resize(m,None,fx=8,fy=8,interpolation=cv2.INTER_NEAREST))[0]; assert said==d["codes"][0]["link"] and said.startswith(d["codes"][0]["address"]+"/pair#"),(said,d); return said.split("#")[1]
    real=setup.networks; setup.networks=lambda: {"172.16.0.2":"CloudflareWARP","172.17.0.1":"Docker","192.168.1.5":"WLAN"}
    is_(200,"POST","/setup/api",{"on":False}); setup.save(phones_open=False,phones=[])
    # off, as it comes: no code, no page, no pairing
    assert is_(200,"GET","/setup/phones")=={"on":False,"ready":True,"phones":[],"fixed":False,"codes":[]} and phones.pair("","")==""
    for path in ("/","/pair","/films"): refused(403,"forbidden",ask("GET",path,**far))
    # on: a device that is not connected sees how to connect, and nothing else
    d=is_(200,"POST","/setup/phones",{"on":True}); assert d["on"] and [(c["name"],c["kind"],c["address"]) for c in d["codes"]]==[("WLAN","","http://192.168.1.5:7860"),("Docker","virtual","http://172.17.0.1:7860"),("CloudflareWARP","vpn","http://172.16.0.2:7860")] and started
    assert b"Connect this device" in is_(403,"GET","/",**far) and b"Connect this device" in is_(200,"GET","/pair",**far)
    for path in ("/films","/health","/setup/phones","/outputs/x.png","/static/app.js","/docs","//pair"): assert "Scan the code" in is_(403,"GET",path,**far)["error"]
    is_(200,"GET","/"); assert ask("GET","/",host="evil.example")[0]==403   # another name for this computer is another computer
    # the code: read by a camera, good for one device, on its own page only, not for ever
    code=scanned(); assert code==scanned() and code not in json.dumps(stored())
    for wrong in ("",code[:-1],code+"x","ü"): is_(403,"POST","/pair",{"code":wrong},**far)
    is_(403,"POST","/pair",{"code":code},origin="http://evil.example",**far)
    is_(200,"POST","/pair",{"code":code},origin="http://192.168.1.5:7860",user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 19_0)",**far); said=ask.cookie; key=said.split(";")[0]
    assert all(x in said.lower() for x in ("httponly","samesite=lax","path=/")),said
    is_(403,"POST","/pair",{"code":code},**far); assert scanned()!=code
    phones.code["until"]=0; old=phones.code["is"]; is_(403,"POST","/pair",{"code":old},**far); assert scanned()!=old
    guest_and_typed(is_,far,ask); setup.save(phones=[x for x in config.SETTINGS["phones"] if x["name"]=="iPhone"])
    # connected: the pages and what they do, but not what belongs to the computer, and not from another site
    me={**far,"cookie":key}; assert [p["name"] for p in is_(200,"GET","/setup/phones")["phones"]]==["iPhone"] and key.split("=")[1] not in json.dumps(stored())
    for path in ("/","/films","/health","/setup","/static/app.js"): is_(200,"GET",path,**me)
    is_(200,"POST","/pair",{"code":""},**me); assert len(setup.keys_of("phones"))==1
    is_(200,"POST","/cancel/000000000000",{},**me); is_(403,"POST","/cancel/000000000000",{},origin="http://evil.example",**me)
    whose(is_,me)
    for how,path in (("GET","/setup/phones"),("POST","/setup/phones"),("DELETE","/setup/phones/x"),("GET","/setup/api"),("POST","/setup/api/keys"),("POST","/setup/folders"),("POST","/setup/restart"),("POST","/setup/version"),("POST","/setup/"),("POST","//setup/api"),
        ("POST","/%73etup/api"),("HEAD","/setup/phones"),("POST","/quit"),("POST","/update"),("POST","/models/keys"),("POST","/models/keys/")): is_(403,how,path,{},**me)
    refused(403,"forbidden",ask("GET",V+"/jobs",**me)); refused(403,"forbidden",ask("GET","/",kind="websocket",**me))   # the API wants its own key
    for wrong in (key[:-1],key.replace("slate_phone","x"),"slate_phone=","slate_phone="+setup.keys_of("phones")[0]["id"]): is_(403,"GET","/films",**far,cookie=wrong)
    # the two switches and their keys stay apart
    api_key=is_(200,"POST","/setup/api/keys",{"name":"n8n"})["key"]; is_(403,"GET","/films",**far,cookie="slate_phone="+api_key); refused(403,"forbidden",ask("GET",V+"/jobs",**far,authorization="Bearer "+api_key))
    is_(200,"POST","/setup/api",{"on":True}); refused(403,"forbidden",ask("GET",V+"/jobs",**far,authorization="Bearer "+key.split("=")[1])); is_(200,"GET",V+"/jobs",**far,authorization="Bearer "+api_key); is_(200,"POST","/setup/api",{"on":False})
    # disconnected or switched off: that counts at once. Switched on again, a phone need not scan again
    is_(200,"POST","/setup/phones",{"on":False}); refused(403,"forbidden",ask("GET","/films",**me)); is_(200,"POST","/setup/phones",{"on":True}); is_(200,"GET","/films",**me)
    assert is_(200,"DELETE","/setup/phones/"+setup.keys_of("phones")[0]["id"])["phones"]==[]; is_(403,"GET","/films",**me); is_(200,"POST","/setup/phones",{"on":False}); setup.networks=real
    # started again only when the server has to listen elsewhere
    class There: host="127.0.0.1"
    studio.SERVER=type("",(),{"config":There}); started.clear(); is_(200,"POST","/setup/phones",{"on":True}); assert len(started)==1 and not is_(200,"GET","/setup/phones")["ready"]
    There.host="0.0.0.0"; is_(200,"POST","/setup/api",{"on":True}); is_(200,"POST","/setup/phones",{"on":False}); assert len(started)==1; is_(200,"POST","/setup/api",{"on":False}); assert len(started)==2; studio.SERVER=None
    assert [phones.named(a) for a in ("Mozilla/5.0 (Linux; Android 16; Pixel) Chrome Mobile Safari","Mozilla/5.0 (Linux; Android 16; SM-X) Safari","curl")]==["Android phone","Android tablet","A device"]; print("phones OK")

if __name__ == "__main__":
    fake_engines(); planner.LLM_BASE="http://127.0.0.1:9/v1"; P.picture=lambda *a,**k: TMP/"in"/P.first_frame(a[0],*a[1:4],"pic")  # nobody listens on port 9
    threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="critical"),daemon=True).start()
    for _ in range(50):
        try: api("GET","/films"); break
        except OSError: time.sleep(0.2)
    try: test_jobs(); test_film_in_one(); test_callback(); test_access(); test_phones()
    finally: shutil.rmtree(TMP,ignore_errors=True); shutil.rmtree(config.DATA.parent,ignore_errors=True)
