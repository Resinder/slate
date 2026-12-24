"""Self-check for request hardening (no engines needed). Run: python test_server.py"""
import sys, os, re, http.client, socket, threading, time
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config, scratch, server, uvicorn

def test_hardening():
    with socket.socket() as free: free.bind(("127.0.0.1",0)); port=free.getsockname()[1]  # several copies may be tested at once
    server.OUTDIR=scratch.folder()/"out"; server.OUTDIR.mkdir()
    (server.OUTDIR/"ok.txt").write_text("x"); (server.OUTDIR.parent/"secret.txt").write_text("x")
    threading.Thread(target=lambda: uvicorn.run(server.app, host="127.0.0.1", port=port, log_level="error"), daemon=True).start()
    def req(method, path, **headers):
        c=http.client.HTTPConnection("127.0.0.1", port, timeout=10); c.request(method, path, headers=headers); return c.getresponse().status
    for _ in range(50):
        try: req("GET", "/"); break
        except OSError: time.sleep(0.2)
    assert req("GET", "/outputs/ok.txt")==200
    assert req("GET", "/outputs/..%5Csecret.txt")==404          # traversal
    assert req("POST", "/generate", Origin="https://evil.example")==403
    assert req("POST", "/generate", Origin=f"http://127.0.0.1:{port}")==422  # own page gets through (missing form field)
    assert req("GET", "/", Host="evil.example")==400            # DNS rebinding
    print("server self-check OK")

def test_examples():  # the choosers show one picture or clip per word; slug() is the one of craft.js
    slug=lambda s: re.sub("[^a-z0-9]+", "-", s.lower()).strip("-"); folder=Path(__file__).parent.parent/"frontend"/"examples"
    for kind, words, end in (("shots",config.SHOTS,"webp"), ("angles",config.ANGLES,"webp"), ("lenses",config.LENSES,"webp"), ("lights",config.LIGHTS,"webp"),
                             ("looks",config.LOOKS,"webp"), ("cameras",config.MOTION_EN,"mp4"), ("transitions",config.TRANSITIONS,"mp4"), ("manners",config.ACTING,"mp3"),
                             *((f"poses/{g}",[n for n,p in {**server.stage.POSES,**server.stage.ACTIONS}.items() if p["group"]==g],"webp") for g in {p["group"] for p in {**server.stage.POSES,**server.stage.ACTIONS}.values()})):
        lost=[w for w in words if not (folder/kind/f"{slug(w)}.{end}").is_file()]
        assert not lost, f"no example for {kind}: {lost}"
    print("examples self-check OK")

def test_memory_guard():
    server.P.release=lambda engine: None; told=[]; real=server.watch_memory; server.watch_memory=lambda j: real(j,0.01)
    def work(j):
        for _ in range(500): server.P.check_stop(); time.sleep(0.01)
    def run():
        server.start_job("m",work,failed=told.append)
        while server.JOBS["m"]["status"]=="running": time.sleep(0.02)
        return server.JOBS["m"]
    server.MIN_FREE_RAM=1<<60; j=run(); assert j["status"]=="error" and "memory" in j["error"] and told==[j["error"]], j
    # what can be started again gets one chance to make room, and the step comes back; a second time the job stops
    seen=[]
    def work(j):
        j["step"]="Animating"; server.P.YIELDS.set()
        while not server.P.LOW.is_set(): server.P.check_stop(); time.sleep(0.01)
        time.sleep(0.05); seen.append(j["step"]); server.MIN_FREE_RAM=0; time.sleep(0.05); server.P.LOW.clear(); time.sleep(0.1); seen.append(j["step"])
        if again: server.MIN_FREE_RAM=1<<60; [(server.P.check_stop(),time.sleep(0.01)) for _ in range(500)]
        return "made"
    for again in (False,True):
        server.MIN_FREE_RAM=1<<60; seen.clear(); j=run(); assert seen==[server.ROOM,"Animating"] and (("“Animating”" in j["error"]) if again else j["result"]=="made"), (seen,j)
    # who uses the memory: other programs, the biggest first, never Slate itself
    class Program:
        def __init__(self,pid,name,gb): self.pid=pid; self.info={"name":name,"memory_info":gb and type("m",(),{"rss":gb<<30})}
    real_iter=server.psutil.process_iter; server.psutil.process_iter=lambda a: [Program(-1,"opera.exe",2),Program(-2,"opera.exe",3),Program(-3,"blender",6),Program(-4,"editor.exe",4),Program(-5,"svchost.exe",9),Program(-6,None,0),Program(os.getpid(),"slate",9)]
    assert server.hungry()==" Most of the rest is used by Blender (6 GB) and Opera (5 GB)."; server.psutil.process_iter=lambda a: []; assert server.hungry()==""; server.psutil.process_iter=real_iter; server.hungry()
    server.MIN_FREE_RAM=0; work=lambda j: "made"; assert run()["result"]=="made"  # the next job is not touched by the last stop
    # a job shows its end only when its files are cleared away, and also when that fails
    for fails in (False,True):
        def clear():
            time.sleep(0.05); seen.append(server.JOBS["m"]["status"])
            if fails: raise SystemExit  # ends the thread without a word
        seen.clear(); server.start_job("m",work,done=clear)
        while server.JOBS["m"]["status"]=="running": time.sleep(0.01)
        assert seen==["running"] and server.JOBS["m"]["status"]=="done", seen
    print("memory guard OK")

if __name__ == "__main__":
    test_hardening()
    test_memory_guard()
    test_examples()
