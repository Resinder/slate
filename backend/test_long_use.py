"""What only days of real use bring: the port is taken, an engine hangs, the disk is full, a file is open elsewhere, Stop during a long step. Run: python test_long_use.py"""
import builtins, dis, errno, http.server, os, socket, subprocess, sys, threading, time
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config, scratch
TMP=scratch.folder(); config.DATA=TMP/"data"; config.ENGINE=TMP/"engine"; config.OUTDIR=TMP/"out"; config.COMFY_IN,config.COMFY_OUT=TMP/"in",TMP/"back"; config.OUTDIR.mkdir()
import engines, film, pipeline as P, server
from web import common, jobs, studio

def free():
    with socket.socket() as s: s.bind(("127.0.0.1",0)); return s.getsockname()[1]
def ended(id, sec=30):
    t=time.time()
    while jobs.JOBS[id]["status"]=="running": assert time.time()-t<sec,jobs.JOBS[id]; time.sleep(.02)
    return jobs.JOBS[id]

def test_names():
    """A name that a module uses and does not have shows only when that line runs, perhaps after an hour of rendering."""
    here=str(Path(__file__).parent); code=type(test_names.__code__); lost=[]
    def look(c, m, own):
        for i in dis.get_instructions(c):
            if i.opname=="LOAD_GLOBAL" and i.argval not in own and not hasattr(m,i.argval) and not hasattr(builtins,i.argval): lost.append((m.__name__,c.co_name,i.argval))
        for x in c.co_consts:
            if isinstance(x,code): look(x,m,own)
    for m in list(sys.modules.values()):
        f=getattr(m,"__file__",None) or ""
        if f.startswith(here) and f.endswith(".py") and m.__name__!="__main__": c=compile(Path(f).read_text(encoding="utf-8"),f,"exec"); look(c,m,{i.argval for i in dis.get_instructions(c) if i.opname=="STORE_NAME"})  # also what only a module run by itself sets
    assert not lost,lost

def test_port():
    """Another program has the port: Slate says which one, starts no engine, and goes on when the port is free. Slate has it: there is nothing to start."""
    class Answers(http.server.BaseHTTPRequestHandler):
        def log_message(self,*a): pass
        def do_GET(self): self.send_response(200); self.end_headers(); self.wfile.write(body)
    said=[]; say,server.report.say=server.report.say,said.append; server.PORT=free(); server.HOME=f"http://127.0.0.1:{server.PORT}"
    try:
        for body,slate in ((b'{"runs":"abc"}',True),(b"another program",False)):
            other=http.server.ThreadingHTTPServer(("127.0.0.1",server.PORT),Answers); threading.Thread(target=other.serve_forever,daemon=True).start(); got=[]
            t=threading.Thread(target=lambda: got.append(server.claim("127.0.0.1",.1)),daemon=True); t.start()
            if slate: t.join(20); assert got==[None] and not said,(got,said)
            else:
                end=time.time()+20
                while not said and time.time()<end: time.sleep(.05)
                time.sleep(.5); assert len(said)==1 and "already uses" in said[0] and "goes on by itself" in said[0] and not got,(said,got)
            other.shutdown(); other.server_close(); t.join(20)
        assert got[0].getsockname()[1]==server.PORT; got[0].close()
        assert "SLATE_PORT" in said[0],said
    finally: server.report.say=say

def test_another_port():
    """SLATE_PORT moves Slate; what cannot be a port, or is one of the engines, does not. Two ports do not make two Slates of one folder."""
    usable=server.setup.usable
    assert [usable(p) for p in ("","7980","65535")]==[7860,7980,65535] and {usable(p) for p in ("80","1023","65536","99999","7980x","-7980","17860","17863")}=={7860}
    env={**os.environ,"SLATE_PORT":"7980"}; r=subprocess.run([sys.executable,"-X","utf8","-c","import server; print(server.PORT,server.HOME)"],cwd=Path(__file__).parent,env=env,capture_output=True,text=True); assert r.stdout.split()[-2:]==["7980","http://127.0.0.1:7980"],r
    config.DATA.mkdir(exist_ok=True); said=[]; say,runs=server.report.say,server.running; server.report.say=said.append
    try:
        first=server.alone(); server.running=lambda: True; assert first and server.alone() is None and not said
        server.running=lambda: False; got=[]; t=threading.Thread(target=lambda: got.append(server.alone(.1)),daemon=True); t.start(); time.sleep(.5); assert not got and len(said)==1 and "another address" in said[0],(got,said)
        first.close(); t.join(20); assert got and got[0]; got[0].close()
    finally: server.report.say,server.running=say,runs

def test_words():
    """What the system says reaches the user as a sentence with what to do; what was written for the user stays as it is."""
    full=OSError(errno.ENOSPC,"No space left on device"); open_=PermissionError(errno.EACCES,"Access is denied",str(TMP/"film.mp4"))
    for e,words in ((full,"disk is full"),(RuntimeError("ffmpeg: "+P.FULL),"disk is full"),(MemoryError(),"out of memory"),(RuntimeError("ComfyUI stopped at UNETLoader: The paging file is too small for this operation to complete. (os error 1455)"),"out of memory"),
        (RuntimeError("ComfyUI stopped at UNETLoader: Error while deserializing header: incomplete metadata, file not fully covered"),"Models page"),(open_,"“film.mp4”"),(FileNotFoundError(errno.ENOENT,"No such file",str(TMP/"a.png")),"“a.png”"),
        (TimeoutError("timed out"),"did not answer"),(subprocess.TimeoutExpired(["cmd","/c"],1800),"did not come to its end"),(KeyError("wav"),"Make a report"),(TypeError("'NoneType' object is not subscriptable"),"Make a report"),(RuntimeError("Render this scene first."),"Render this scene first."),(TimeoutError("ComfyUI has shown no progress"),"ComfyUI has shown no progress")):
        text=jobs.told(e); assert words in text and not any(w in text for w in ("Errno","WinError","os error","deserializing","cmd",str(TMP))),(e,text)
    was,jobs.place.OUTDIR=jobs.place.OUTDIR,TMP/"pulled out"
    try: assert "not connected" in jobs.told(OSError(errno.ENOENT,"x")) and jobs.told(RuntimeError("Say more."))=="Say more."
    finally: jobs.place.OUTDIR=was; jobs.place.gone()
    # what a job fails with goes the same way
    def work(j): raise full
    jobs.start_job("w",work); assert "disk is full" in ended("w")["error"]

def test_stop():
    """Stop ends ffmpeg at once and leaves no half file, and what the stop broke off is no error. Outside the job ffmpeg goes on."""
    out=TMP/"long.mp4"; jobs.start_job("s",lambda j: P.ff("-re","-f","lavfi","-i","testsrc=s=64x64:d=60",out))
    for _ in range(1000):
        if out.exists(): break
        time.sleep(.02)
    assert out.exists(); t=time.time(); jobs.cancel("s"); j=ended("s",10); assert j["status"]=="cancelled" and not j["error"] and time.time()-t<8 and not out.exists(),j
    assert P.STOP.is_set(); P.ff("-f","lavfi","-i","testsrc=s=64x64:d=1",out); assert out.is_file()  # an upload, for example
    try: P.ff("-i",TMP/"nothing",TMP/"none.mp4"); assert False
    except RuntimeError as e: assert "nothing" in str(e)
    kept=out.read_bytes()
    try: P.ff("-i",TMP/"nothing",out); assert False
    except RuntimeError: assert out.read_bytes()==kept  # what was there before is not half a file
    def broken(j):
        while not P.STOP.is_set(): time.sleep(.01)
        raise ConnectionResetError("the engine was stopped")
    jobs.start_job("s",broken); time.sleep(.1); jobs.cancel("s"); j=ended("s"); assert j["status"]=="cancelled" and not j["error"],j

def test_crash():
    """When ffmpeg itself crashes, its last words are only its version: the user hears that it crashed."""
    assert [P.crash(c) for c in (0,1,234,-11,0xC0000005,0xFFFFFFFE,0xCFCFCB08)]==["","","","signal 11","0xC0000005","",""]  # the last two are ffmpeg's own numbers on Windows: no such file, HTTP 400
    if os.name=="nt": return
    fake=TMP/"ffmpeg"; fake.write_text("#!/bin/sh\necho 'ffmpeg version 7' >&2; kill -SEGV $$\n"); fake.chmod(0o755); was,P.FFMPEG=P.FFMPEG,str(fake)
    try: P.ff("-i","cam.mts","-"); assert False
    except RuntimeError as e: assert "crashed" in jobs.told(e) and "signal 11" in jobs.told(e) and "version" not in jobs.told(e),e
    finally: P.FFMPEG=was

HANGS="""import http.server as h, socketserver as s, sys, time
from pathlib import Path
class H(h.BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self): self.send_response(200); self.end_headers()
    def do_POST(self):
        n=int(Path('hangs').read_text()); Path('hangs').write_text(str(n-1))
        if n>0: time.sleep(120)
        self.rfile.read(int(self.headers['Content-Length'])); self.send_response(200); self.end_headers(); self.wfile.write(Path('said.wav').read_bytes())
class S(s.ThreadingMixIn,s.TCPServer): allow_reuse_address=True; daemon_threads=True
S(('127.0.0.1',int(sys.argv[1])),H).serve_forever()"""
def test_hangs():
    """A voice that does not answer is started again and gets its line once more; Stop does not wait for it."""
    port=free(); e=engines.Engine("Fake",TMP,f"http://127.0.0.1:{port}/",lambda: [sys.executable,"-c",HANGS,port],TMP); hangs=TMP/"hangs"; out=TMP/"line.wav"
    was,url,say=engines.ALL["voice"],P.VOICE,P.SAY; engines.ALL["voice"]=e; P.VOICE=e.url[:-1]; P.SAY=3; engines.watching.set(); P.STOP.clear(); P.ff("-f","lavfi","-i","sine=d=1",TMP/"said.wav")
    try:
        hangs.write_text("1"); P._say("Hello there.",12,None,1,out); assert out.read_bytes()==(TMP/"said.wav").read_bytes() and hangs.read_text()=="-1"
        hangs.write_text("9")
        try: P._say("Hello there.",12,None,1,out); assert False
        except engines.Fell as x: assert "did not answer" in str(x) and "timed out" not in str(x),x
        hangs.write_text("9"); P.SAY=100; jobs.start_job("h",lambda j: P._say("Hello there.",12,None,1,out))
        for _ in range(1000):
            if hangs.read_text()=="8": break
            time.sleep(.02)
        time.sleep(.3); jobs.cancel("h"); j=ended("h",15); assert j["status"]=="cancelled" and not j["error"],j
    finally: e.stop(); engines.watching.clear(); P.STOP.clear(); engines.ALL["voice"],P.VOICE,P.SAY=was,url,say

def test_open_elsewhere():
    """On Windows a file that a player, the page or a virus scanner has open can neither be deleted nor replaced: no reason to lose what was just made."""
    f=config.OUTDIR/"0123456789ab_c0.mp4"; f.write_bytes(b"x"); unlink,replace=Path.unlink,os.replace; tries=[]
    def held(self,missing_ok=False): raise PermissionError(errno.EACCES,"in use",str(self))
    def busy(a,b): tries.append(1); return replace(a,b) if len(tries)>2 else held(a)
    Path.unlink=held
    try: film.discard(f.name); common.swept("0123456789ab"); assert f.exists()
    finally: Path.unlink=unlink
    os.replace=busy
    try: config.swap(f,f.with_name("new.mp4")); assert f.with_name("new.mp4").exists() and len(tries)==3
    finally: os.replace=replace
    # the clips of a scene are still open when it is joined: the scene is not filmed again
    made=[]; clip,shut=P.comfy_i2v,P.last_frame_to_input; src=TMP/"part.mp4"; P.ff("-f","lavfi","-i","testsrc=s=64x64:r=24:d=1",src); P.comfy_i2v=lambda *a: made.append(1) or src; P.last_frame_to_input=lambda *a: "x.png"; Path.unlink=held
    try: assert P.render_one_scene("a fox",100,"x.png",64,64,"scene",fps=24).is_file() and len(made)==len(P.chunk_frames(100))
    finally: Path.unlink=unlink; P.comfy_i2v,P.last_frame_to_input=clip,shut

def test_leaving():
    """Slate starts again after the jobs that run, and takes no new one in the last seconds, where it would be lost without a word."""
    go=threading.Event(); server.report.no_marking(); jobs.start_job("a",lambda j: go.wait(20)); real=studio.SERVER; studio.SERVER=type("S",(),{"should_exit":False}); studio.restart()
    try:
        time.sleep(.7); jobs.start_job("b",lambda j: "made"); assert not studio.SERVER.should_exit  # there is still time
        go.set(); assert ended("b")["result"]=="made"; t=time.time()
        while not jobs.M.leaving: assert time.time()-t<10; time.sleep(.02)
        try: jobs.start_job("c",lambda j: "lost"); assert False
        except jobs.HTTPException as e: assert e.status_code==409 and "start again" in e.detail
        while not studio.SERVER.should_exit: assert time.time()-t<20; time.sleep(.02)
    finally: jobs.M.leaving=jobs.M.hold=studio.restart.on=False; studio.SERVER=real

if __name__=="__main__":
    for t in (test_names,test_leaving,test_port,test_words,test_stop,test_crash,test_hangs,test_open_elsewhere): t(); print(t.__name__,"OK",flush=True)
