"""Self-check for engines.py with a small program in place of ComfyUI: start, crash, start again, give up, stop. Nothing real is started."""
import os, socket, sys, threading, time
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config, scratch; TMP=scratch.folder(); config.ENGINE=TMP/"engine"; config.COMFY_IN,config.COMFY_OUT=TMP/"in",TMP/"out"
import engines
with socket.socket() as s: s.bind(("127.0.0.1",0)); PORT=s.getsockname()[1]
# not HTTPServer: it asks for its own name first, which takes a Mac longer than the test waits
GOOD=f"import http.server as h, socketserver as s; s.TCPServer.allow_reuse_address=True; s.TCPServer(('127.0.0.1',{PORT}),h.SimpleHTTPRequestHandler).serve_forever()"; BAD="print('no room left'); raise SystemExit(1)"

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

if __name__=="__main__":
    test_echo()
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
    print("ok: start, crash, give up, stop, wake for a job, rest, tidy")
