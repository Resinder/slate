"""Self-check for engines.py with a small program in place of ComfyUI: start, crash, start again, give up, stop. Nothing real is started."""
import os, socket, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config; TMP=Path(tempfile.mkdtemp()); config.ENGINE=TMP/"engine"; config.COMFY_IN,config.COMFY_OUT=TMP/"in",TMP/"out"
import engines
with socket.socket() as s: s.bind(("127.0.0.1",0)); PORT=s.getsockname()[1]
GOOD=f"import http.server as h; h.HTTPServer(('127.0.0.1',{PORT}),h.SimpleHTTPRequestHandler).serve_forever()"; BAD="print('no room left'); raise SystemExit(1)"

def until(e, state, sec=20):
    t=time.time()
    while e.state!=state:
        e.look(); assert time.time()-t<sec,(e.state,e.error); time.sleep(0.1)

if __name__=="__main__":
    code=[GOOD]; e=engines.Engine("Fake",TMP,f"http://127.0.0.1:{PORT}/",lambda: [sys.executable,"-c",code[0]],TMP)
    engines.ready("comfy")  # start() was not called: nothing happens
    e.look(); assert e.state=="stopped" and not e.alive()  # nobody asked for it
    try:
        e.wake(); until(e,"ready"); first=e.proc.pid
        e.proc.kill(); e.proc.wait(); e.began=0; until(e,"starting"); until(e,"ready"); assert e.proc.pid!=first  # it comes back after a crash
        e.stop(); assert not e.alive() and not engines.answers(e.url); e.look(); assert e.state=="stopped"  # and stays away after a stop
        code[0]=BAD; e.wake()
        for _ in range(3): e.look(); e.proc.wait(); e.began=0
        e.look(); assert e.state=="failed" and "no room left" in e.error,(e.state,e.error)
        e.look(); assert e.state=="failed" and not e.alive()  # no endless restarts
        engines.ALL["comfy"]=e; engines.watching.set(); code[0]=GOOD
        import threading; done=threading.Event(); threading.Thread(target=lambda: [e.look() or time.sleep(0.1) for _ in iter(done.is_set,True)],daemon=True).start()
        engines.ready("comfy"); assert engines.states()["comfy"]["state"]=="ready"; done.set()  # a job starts it again
    finally: e.stop()
    e.app=None; e.wake(); e.look(); assert e.state=="missing"
    old,new=config.COMFY_IN/"old.png",config.COMFY_IN/"new.png"; config.COMFY_IN.mkdir()
    for f in (old,new): f.write_bytes(b"x")
    os.utime(old,(1,1)); engines.tidy(); assert new.exists() and not old.exists()
    print("ok: start, crash, give up, stop, wake for a job, tidy")
