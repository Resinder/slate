"""Self-check for engines.py with a small program in place of ComfyUI: start, crash, start again, give up, stop. Nothing real is started."""
import os, socket, sys, threading, time
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config, scratch; TMP=scratch.folder(); config.ENGINE=TMP/"engine"; config.COMFY_IN,config.COMFY_OUT=TMP/"in",TMP/"out"
import engines
with socket.socket() as s: s.bind(("127.0.0.1",0)); PORT=s.getsockname()[1]
# not HTTPServer: it asks for its own name first, which takes a Mac longer than the test waits
GOOD=f"import http.server as h, socketserver as s; s.TCPServer.allow_reuse_address=True; s.TCPServer(('127.0.0.1',{PORT}),h.SimpleHTTPRequestHandler).serve_forever()"; BAD="print('no room left'); raise SystemExit(1)"

# speaks like llama-server; a request ends it without an answer when there is a file "falls" with how often that still happens
SPEAKS=f"""import http.server as h, os, socketserver as s
from pathlib import Path
class H(h.BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self): self.send_response(200); self.end_headers()
    def do_POST(self):
        left=int(Path('falls').read_text()); Path('falls').write_text(str(left-1))
        if left>0: print('no room on the card',flush=True); os._exit(3)
        self.rfile.read(int(self.headers['Content-Length'])); self.send_response(200); self.end_headers(); self.wfile.write(Path('said.wav').read_bytes())
s.TCPServer.allow_reuse_address=True; s.TCPServer(('127.0.0.1',{PORT}),H).serve_forever()"""

def until(e, state, sec=20):
    t=time.time()
    while e.state!=state:
        e.look(); assert time.time()-t<sec,(e.state,e.error); time.sleep(0.1)

def test_echo():
    """Something that only sends the question back is no engine."""
    with socket.create_server(("127.0.0.1",0)) as s:
        def echo():
            with s.accept()[0] as c: c.sendall(c.recv(9999))
        threading.Thread(target=echo,daemon=True).start(); assert not engines.answers(f"http://127.0.0.1:{s.getsockname()[1]}/")

def engine(code, idle=0): return engines.Engine("Fake",TMP,f"http://127.0.0.1:{PORT}/",lambda: [sys.executable,"-c",code[0]],TMP,idle=idle)

def test_not_ours():
    """An engine that another Slate started, and may be using, is not idle because this one does not use it. The user's click on Stop still ends it."""
    e,other=engine([GOOD]),engine([GOOD],idle=2)
    try:
        e.wake(); until(e,"ready"); other.look(); assert e.alive() and engines.answers(e.url) and other.state=="ready"
        other.stop(); e.proc.wait(20); assert not engines.answers(e.url)
    finally: e.stop()

def test_falls():
    """An engine that ends during a request is started again and gets the same line again. When that does not help, a sentence says what fell; its log stays."""
    import pipeline as P, report
    e=engine([SPEAKS]); was,url=engines.ALL["voice"],P.VOICE; engines.ALL["voice"]=e; P.VOICE=e.url[:-1]; engines.watching.set(); falls=TMP/"falls"; out=TMP/"out.wav"
    P.ff("-f","lavfi","-i","sine=d=1",TMP/"said.wav")
    try:
        falls.write_text("1"); P._say("Hello there.",12,None,1,out); assert out.read_bytes()==(TMP/"said.wav").read_bytes() and falls.read_text()=="-1" and e.alive()
        assert "no room on the card" in e.old.read_text() and not e.log.read_text()  # the log of the run that fell, beside that of the new one
        e.stop(); falls.write_text("9")
        try: P._say("Hello there.",12,None,1,out); raise AssertionError("it did not fall")
        except engines.Fell as x: assert falls.read_text()=="7" and all(w in str(x) for w in ("Fake","exit code 3","no room on the card","Make a report")) and "Errno" not in str(x),x
        e.stop(); before=e.old.read_text(); e.keep(); assert e.old.read_text()==before; e.command=lambda: [sys.executable,"-c",BAD]; e.wake()
        for _ in range(3): e.look(); e.proc.wait(); e.began=0
        e.look(); assert e.state=="failed" and e.old.read_text()==before  # one that does not even start does not push out the log of the one that fell at work
        text=report.text(("a"*40,"git"),[]); assert "Fake.old.log" in text and "no room on the card" in text,text
    finally: e.stop(); engines.watching.clear(); engines.ALL["voice"],P.VOICE=was,url

if __name__=="__main__":
    test_echo(); test_not_ours(); test_falls()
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
        engines.ready("comfy"); assert engines.states()["comfy"]["state"]=="ready"; e.stop()  # a job starts it again

        assert not set(engines.ALL["voice"].files)&set(engines.ALL["steady"].files) and engines.ALL["voice"].command()!=engines.ALL["steady"].command()
        v=engines.ALL["natural"]; c=[*map(str,v.command())]; assert c[1]=="-I" and c[2].endswith("natural.py") and c[3]=="17864" and all(f.name in ("model.safetensors","config.json","campplus_voxceleb.bin","tokenizer.json","tokenizer_config.json","fireredtts3_base.py") for f in v.files),c
        big=engines.models.hardware; ask=lambda gb: (setattr(engines.models,"hardware",lambda: {"vram":gb*engines.models.GB}),engines.ALL["acting"].command())[1]
        assert "-ngl" in ask(15.9) and "-ngl" not in ask(12); engines.models.hardware=big  # all of the model on the card, when it has the room
        # speech: only with a job, and it gives its memory back when nobody needs it any more
        v=engines.ALL["voice"]=e; e.idle,e.files=2,[TMP/"model"]; engines.wake(); assert not e.want and engines.states()["voice"]["state"]=="missing"
        try: engines.ready("voice"); raise AssertionError("ready without a model")
        except RuntimeError as x: assert "Setup" in str(x)
        (TMP/"model").write_bytes(b"x"); e.stop(); assert engines.states()["voice"]["state"]=="resting"
        engines.ready("voice"); e.look(); assert e.state=="ready"; e.used-=3; e.look(); assert not e.alive() and engines.states()["voice"]["state"]=="resting"
    finally: e.stop()
    e.app=None; e.wake(); e.look(); assert e.state=="missing"
    I,O=config.COMFY_IN,config.COMFY_OUT; engines.tidy()  # makes the folders
    ours=[I/"film_song_0a1b2c.wav",I/"film_0123456789abs1_0a1b2c.png",O/"slate_music_00001.flac",O/"slate_music_00001_cut.flac",O/"slate_sfx_00001.flac",*(O/f"{n}_00012_.{x}" for n,x in (("slate_music","flac"),("slate_sfx","flac"),("slate_still","png"),("slate_talk","mp4"),("film_clip","mp4"))),O/"film_clip_00012__n.mp4"]
    (O/"sub").mkdir(); theirs=[I/"film_noir.png",I/"mine.png",O/"ComfyUI_00001_.png",O/"slate_still.png",O/"sub"/"film_clip_00001_.mp4",TMP/"film_clip_00001_.mp4"]
    for f in ours+theirs: f.write_bytes(b"x"); os.utime(f,(1,1))
    new=O/"slate_still_00013_.png"; new.write_bytes(b"x"); engines.tidy(); assert new.exists() and not any(f.exists() for f in ours) and all(f.exists() for f in theirs)
    engines.tidy(0); assert not new.exists() and all(f.exists() for f in theirs)
    print("ok: another Slate's, a fall at work, start, crash, give up, stop, wake for a job, rest, tidy")
