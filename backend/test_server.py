"""Self-check for request hardening (no engines needed). Run: python test_server.py"""
import sys, os, re, http.client, socket, subprocess, threading, time
from pathlib import Path
from urllib.error import HTTPError
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import api, config, engines, scratch, server, stage, trash, uvicorn
from fastapi import HTTPException
from web import common, files, jobs, studio

def test_hardening():
    with socket.socket() as free: free.bind(("127.0.0.1",0)); port=free.getsockname()[1]  # several copies may be tested at once
    files.OUTDIR=scratch.folder()/"out"; files.OUTDIR.mkdir()
    (files.OUTDIR/"ok.txt").write_text("x"); (files.OUTDIR.parent/"secret.txt").write_text("x")
    threading.Thread(target=lambda: uvicorn.run(server.app, host="127.0.0.1", port=port, log_level="error"), daemon=True).start()
    def req(method, path, body=None, **headers):
        c=http.client.HTTPConnection("127.0.0.1", port, timeout=10); c.request(method, path, body, headers); return c.getresponse().status
    for _ in range(50):
        try: req("GET", "/"); break
        except OSError: time.sleep(0.2)
    assert req("GET", "/outputs/ok.txt")==200
    assert req("GET", "/outputs/..%5Csecret.txt")==404          # traversal
    assert req("POST", "/generate", Origin="https://evil.example")==403
    assert req("POST", "/generate", Origin=f"http://127.0.0.1:{port}")==422  # own page gets through (missing form field)
    assert req("GET", "/", Host="evil.example")==400            # DNS rebinding
    for text,answer in (("NaN",422),("Infinity",422),(r'"half \ud83d"',200),(r'"whole \ud83e\udd8a"',200)): assert req("POST","/script",'{"text":%s}'%text,**{"Content-Type":"application/json"})==answer,text
    assert api.Answer({"title":"half \ud83d, whole \U0001f98a"}).body=='{"title":"half ?, whole \U0001f98a"}'.encode()
    # what a power cut leaves of a file: said and put aside, and never in the way of the rest
    d=scratch.folder(); f=d/"own.json"; assert config.read_own(f,{})=={} and config.read_own(f,[])==[]
    config.put(f,b'{"a":1}'); assert config.read_own(f,{})=={"a":1} and not list(d.glob("*.damaged-*"))
    for n,bad in enumerate((b"",b"\0\0\0",b'{"a":',b"null",b"[1]",b"\xff"),1):
        f.write_bytes(bad); assert config.read_own(f,{})=={} and not f.exists() and len(asides:=list(d.glob("own.damaged-*.json")))==n and bad in [x.read_bytes() for x in asides] and {str(x) for x in asides}<={*config.broken()},bad
        f.write_bytes(bad)
        try: config.read_note(f,"a"); assert False,bad
        except ValueError: assert str(f) in config.broken() and f.read_bytes()==bad
    config.put(f,b'{"a":1}'); assert config.read_note(f,"a")=={"a":1} and str(f) not in config.broken()
    print("server self-check OK")

def test_odd_answers():
    """A site that answers with something else, and files that go away while they are listed."""
    def answers(e):
        def fn(): raise e
        try: common.ask_site(fn)
        except HTTPException as x: return x.detail if isinstance(e,HTTPError) else x.status_code
    assert [answers(e) for e in (ValueError("no JSON"),KeyError("items"),TypeError("None"),http.client.IncompleteRead(b""),OSError("down"))]==[502]*5
    stored,common.M.stored=common.M.stored,lambda name: {"civitai":"k"}  # only a site that got a key can refuse it
    try: assert [re.search("API key|github.com takes no more|error [(]500",answers(HTTPError(u,c,"",{},None)))[0] for u,c in (("https://civitai.com/api/x",401),("https://api.github.com/x",403),("https://api.github.com/x",500))]==["API key","github.com takes no more","error (500"]
    finally: common.M.stored=stored
    gone=scratch.folder()/"gone"; assert config.mtime(gone)==0 and trash.sized(gone) is None
    was,engines.COMFY_APP=engines.COMFY_APP,None; assert engines.comfy_python() is None; engines.COMFY_APP=was
    print("odd answers OK")

def test_examples():  # the choosers show one picture or clip per word; slug() is the one of craft.js
    slug=lambda s: re.sub("[^a-z0-9]+", "-", s.lower()).strip("-"); folder=Path(__file__).parent.parent/"frontend"/"examples"
    for kind, words, end in (("shots",config.SHOTS,"webp"), ("angles",config.ANGLES,"webp"), ("lenses",config.LENSES,"webp"), ("lights",config.LIGHTS,"webp"),
                             ("looks",config.LOOKS,"webp"), ("cameras",config.MOTION_EN,"mp4"), ("transitions",config.TRANSITIONS,"mp4"), ("manners",config.ACTING,"mp3"),
                             *((f"poses/{g}",[n for n,p in {**stage.POSES,**stage.ACTIONS}.items() if p["group"]==g],"webp") for g in {p["group"] for p in {**stage.POSES,**stage.ACTIONS}.values()})):
        lost=[w for w in words if not (folder/kind/f"{slug(w)}.{end}").is_file()]
        assert not lost, f"no example for {kind}: {lost}"
    print("examples self-check OK")

def test_memory_guard():
    jobs.P.release=lambda engine: None; told=[]; real=jobs.watch_memory; jobs.watch_memory=lambda j: real(j,0.01)
    def work(j):
        for _ in range(500): jobs.P.check_stop(); time.sleep(0.01)
    def run():
        jobs.start_job("m",work,failed=told.append)
        while jobs.JOBS["m"]["status"]=="running": time.sleep(0.02)
        return jobs.JOBS["m"]
    jobs.MIN_FREE_RAM=1<<60; j=run(); assert j["status"]=="error" and "memory" in j["error"] and told==[j["error"]], j
    # what can be started again gets one chance to make room, and the step comes back; a second time the job stops
    seen=[]
    def work(j):
        j["step"]="Animating"; jobs.P.YIELDS.set()
        while not jobs.P.LOW.is_set(): jobs.P.check_stop(); time.sleep(0.01)
        time.sleep(0.05); seen.append(j["step"]); jobs.MIN_FREE_RAM=0; time.sleep(0.05); jobs.P.LOW.clear(); time.sleep(0.1); seen.append(j["step"])
        if again: jobs.MIN_FREE_RAM=1<<60; [(jobs.P.check_stop(),time.sleep(0.01)) for _ in range(500)]
        return "made"
    for again in (False,True):
        jobs.MIN_FREE_RAM=1<<60; seen.clear(); j=run(); assert seen==[jobs.ROOM,"Animating"] and (("“Animating”" in j["error"]) if again else j["result"]=="made"), (seen,j)
    # who uses the memory: other programs, the biggest first, never Slate itself
    class Program:
        def __init__(self,pid,name,gb): self.pid=pid; self.info={"name":name,"memory_info":gb and type("m",(),{"rss":gb<<30})}
    real_iter=jobs.psutil.process_iter; jobs.psutil.process_iter=lambda a: [Program(-1,"opera.exe",2),Program(-2,"opera.exe",3),Program(-3,"blender",6),Program(-4,"editor.exe",4),Program(-5,"svchost.exe",9),Program(-6,None,0),Program(os.getpid(),"slate",9)]
    assert jobs.hungry()==" Most of the rest is used by Blender (6 GB) and Opera (5 GB)."; jobs.psutil.process_iter=lambda a: []; assert jobs.hungry()==""; jobs.psutil.process_iter=real_iter; jobs.hungry()
    jobs.MIN_FREE_RAM=0; work=lambda j: "made"; assert run()["result"]=="made"  # the next job is not touched by the last stop
    # a double click starts one job
    hold=threading.Event(); jobs.start_job("m",lambda j: hold.wait(5) and "first")
    try: jobs.start_job("m",work); assert False
    except jobs.HTTPException as e: assert e.status_code==409
    hold.set()
    while jobs.JOBS["m"]["status"]=="running": time.sleep(0.01)
    assert jobs.JOBS["m"]["result"]=="first"
    # a job shows its end only when its files are cleared away, and also when that fails
    for fails in (False,True):
        def clear():
            time.sleep(0.05); seen.append(jobs.JOBS["m"]["status"])
            if fails: raise SystemExit  # ends the thread without a word
        seen.clear(); jobs.start_job("m",work,done=clear)
        while jobs.JOBS["m"]["status"]=="running": time.sleep(0.01)
        assert seen==["running"] and jobs.JOBS["m"]["status"]=="done", seen
    print("memory guard OK")

def test_awake():
    """The computer stays awake during a job and a download, and not longer."""
    import ctypes, subprocess, awake, models as M
    now=[]; P=subprocess.Popen
    if sys.platform=="darwin":  # the system itself says who keeps it awake
        with awake.awake("x"): time.sleep(1); said=subprocess.run(["pmset","-g","assertions"],capture_output=True,text=True).stdout; assert "caffeinate" in said, said
    if os.name=="nt": see=lambda: now.append(ctypes.windll.kernel32.SetThreadExecutionState(ctypes.c_uint32(0x80000001))&1)  # it answers with what was wished before
    else:
        runs=[]; awake.keeper=lambda why: ["sleep","60"]; awake.subprocess.Popen=lambda *a,**k: (runs.append(P(*a,**k)),runs[-1])[1]; see=lambda: now.append(int(runs[-1].poll() is None))
    try:
        jobs.start_job("m",lambda j: see())
        while jobs.JOBS["m"]["status"]=="running": time.sleep(0.01)
        assert now==[1], now
        keep,M.keep=M.keep,lambda: None; M.GET["see"]=lambda d: (see(),True)[1]; M.DOWNLOADS["x"]={"id":"x","status":"waiting","how":"see","stop":False,"error":"","step":""}; M.begin()
        while M.begin.working: time.sleep(0.01)
        assert now==[1,1] and M.DOWNLOADS["x"]["status"]=="done", (now,M.DOWNLOADS); M.keep=keep; del M.GET["see"],M.DOWNLOADS["x"]
        with awake.awake("x"): see()
        if os.name=="nt": see(); assert now==[1,1,1,0], now
        else: assert len(runs)==3 and runs[-1].poll() is not None; awake.keeper=lambda why: ["no such program"]; awake.awake("x").__enter__()
    finally: subprocess.Popen=P
    print("staying awake OK")

def test_report():
    """The log keeps what matters, not every request; the window shows less; and the report holds neither keys nor the user's name."""
    import io, report; tmp=scratch.folder(); report.LOG=tmp/"slate.log"; out=io.StringIO(); w=report.Both(out)
    print('INFO:     127.0.0.1:1 - "GET /health HTTP/1.1" 200 OK',file=w); print('\x1b[31mINFO\x1b[0m:     127.0.0.1:1 - "GET /x HTTP/1.1" 500 Internal Server Error',file=w); w.write("half "); w.write("a line\nnot ended")
    lines=report.LOG.read_text(encoding="utf-8").splitlines(); assert len(lines)==2 and "/x" in lines[0] and "\x1b" not in lines[0] and lines[1].endswith(" half a line") and not out.getvalue(), lines
    print(file=w); print("ERROR:    Exception in ASGI application\nTraceback",file=w); assert out.getvalue()=="ERROR:    Exception in ASGI application\n", out.getvalue()
    print("ERROR:    Cancel 0 running task(s), timeout graceful shutdown exceeded",file=w); assert "Cancel" not in out.getvalue()
    real_out=sys.stdout; sys.stdout=w
    try: report.say("Film:\n finished")
    finally: sys.stdout=real_out
    assert out.getvalue().endswith("  Film: finished\n") and report.LOG.read_text(encoding="utf-8").endswith(" Film: finished\n"), out.getvalue()
    log,report.LOG=report.LOG,tmp/"no folder"/"slate.log"; print("not lost",file=w); assert out.getvalue().endswith("\nnot lost\n"); report.LOG=log
    # a browser that hangs up is no error; everything else asyncio reports is
    rec=lambda e,text="Exception in callback _ProactorBasePipeTransport._call_connection_lost()": report.logging.LogRecord("asyncio",40,"",1,text,(),e and (type(e),e,None))
    assert report.hung_up(rec(ConnectionResetError())) and not report.hung_up(rec(OSError())) and not report.hung_up(rec(ConnectionResetError(),"Task exception was never retrieved")) and not report.hung_up(rec(None))
    report.MOST=10; print("new",file=w); assert (tmp/"slate.old.log").is_file() and len(report.LOG.read_text().splitlines())==1
    stored,report.M.stored=report.M.stored,lambda name: {"civitai":"k3y-of-the-user"}; home=str(Path.home())
    text=report.clean(f"{home}{os.sep}x {home.replace(os.sep,'/')}/y {home.replace(os.sep,os.sep*2)} k3y-of-the-user ?token=abcdefgh123 Authorization: Bearer qwertyuiop"); report.M.stored=stored
    assert not any(s in text for s in (home,home.replace(os.sep,"/"),"k3y","abcdefgh","qwerty")) and text.startswith("~"), text
    text=report.text(("a"*40,"git"),[{"kind":"film","what":"film","step":"Animating","error":"no luck"}]); assert "aaaaaaa git" in text and "Failed: film film at “Animating”: no luck" in text and "new" in text, text
    # a page hears of long jobs that ended a moment ago, and of no others
    now=time.time(); job=lambda **k: {"status":"done","error":None,"at":now-60,"ended":now,"kind":"video",**k}; JOBS=jobs.JOBS; real=dict(JOBS); JOBS.clear()
    for k,j in dict(a=job(),b=job(at=now-5),c=job(at=now-900,ended=now-700),d=job(status="cancelled"),e=job(kind=None),f=job(status="error"),g={"status":"running","at":now-60}).items(): JOBS[k.rjust(12,"0")]=j
    assert [(x["id"][-1],x["status"]) for x in studio.lately()]==[("a","done"),("f","error")], studio.lately()
    JOBS.clear(); JOBS.update({f"{i:012x}":{"status":"running","step":s,"active":a,"at":now-t,"kind":k,"title":n} for i,(s,a,t,k,n) in enumerate([("Waiting",False,5,"image","A fox"),("Waiting",False,9,None,""),("Drawing",True,2,"logo","Kahve")])})
    assert [(x["title"],x["kind"],x["active"]) for x in studio.at_work()]==[("Kahve","logo",True),("",None,False),("A fox","image",False)], studio.at_work()
    JOBS.clear(); JOBS.update(real); print("report OK")

def test_restart():
    """The program is started again when it asks for it, without a second browser page, and its last exit code goes on to the start script."""
    d=scratch.folder(); (d/"p.py").write_text("import sys,pathlib; f=pathlib.Path(sys.argv[1]); f.write_text((f.read_text() if f.exists() else '')+' '.join(sys.argv[2:])+';'); sys.exit(75 if f.read_text().count(';')<3 else 4)")
    # a process of its own: serve() takes over the signals
    code=subprocess.run([sys.executable,"-c",f"import sys; sys.path.insert(0,{str(Path(server.__file__).parent)!r}); import server; sys.exit(server.serve(sys.argv[1:]))",d/"p.py",d/"log","--open"],stdin=subprocess.DEVNULL).returncode
    assert code==4 and (d/"log").read_text()=="--open --served;--served;--served;", (code,(d/"log").read_text())

def test_beside():
    """What only writes does not wait for the graphics card, and stopping one of the two does not stop the other."""
    until=lambda id,end: [time.sleep(0.01) for _ in range(500) if jobs.JOBS[id]["status"]=="running"] and None or jobs.JOBS[id]["status"]==end; hold,go=threading.Event(),threading.Event(); ask=jobs.planner.meanwhile
    def render(j):
        while not hold.is_set(): jobs.P.check_stop(); time.sleep(0.01)
        return "made"
    def write(j):
        j["step"]="Writing"; ask(99); a=j["step"]; ask(100); ask(250); steps.append((a,j["step"]))
        while not go.is_set(): ask(); time.sleep(0.01)
        return "written"
    steps=[]; ask(500)  # not in a job: nothing happens
    jobs.start_job("r",render); jobs.start_job("w",write,beside=True)
    for _ in range(2000):  # each has a thread of its own, and either may be the first
        if steps and jobs.JOBS["r"]["active"]: break
        time.sleep(0.01)
    assert jobs.JOBS["r"]["active"] and steps==[("Writing","Writing, 250 words so far")], steps
    jobs.cancel("w"); assert until("w","cancelled") and jobs.JOBS["r"]["status"]=="running" and not jobs.P.STOP.is_set()
    jobs.start_job("w",write,beside=True); time.sleep(0.05); jobs.cancel("r"); assert until("r","cancelled"); go.set(); assert until("w","done")
    go.clear(); jobs.start_job("w",write); time.sleep(0.05); jobs.cancel("w"); assert until("w","cancelled")
    print("beside OK")

if __name__ == "__main__":
    test_beside()
    test_restart()
    test_awake()
    test_report()
    test_hardening()
    test_memory_guard()
    test_odd_answers()
    test_examples()
