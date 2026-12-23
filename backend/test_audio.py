"""Self-check for pipeline.py: sound, joining, moves and what the engines are asked for. Needs only ffmpeg. Run: python test_audio.py"""
import sys, os, re, shutil, subprocess, tempfile
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config; config.OUTDIR=Path(tempfile.mkdtemp())  # before pipeline copies it: never the user's films
config.COMFY_IN,config.MODELS=config.OUTDIR/"in",config.OUTDIR/"models"; config.COMFY_IN.mkdir(); (config.MODELS/"frame_interpolation").mkdir(parents=True)
import pipeline as server
F, OUT = server.FFMPEG, server.OUTDIR

def _mk(args, out):
    subprocess.run([F,"-y",*args,str(out)], capture_output=True); return out

def test_short_sfx():
    """MMAudio must never see a clip under 5.9 s: it freezes the PC."""
    seen=[]; real=server.comfy_run
    server.comfy_run=lambda g: seen.append((g["samp"]["inputs"]["duration"],server.ff_dur(server.COMFY_IN/g["file"]["inputs"]["file"])))
    try:
        for sec in (1.5,5,8):
            clip=_mk(["-f","lavfi","-i",f"testsrc=size=64x64:rate=32:duration={sec}","-pix_fmt","yuv420p"], OUT/"_t_short.mp4"); server.g_sfx(clip,"wind",server.ff_dur(clip)); clip.unlink()
    finally: server.comfy_run=real
    assert [d for d,_ in seen]==[6.5,6.5,8.0] and all(have>=d for d,have in seen) and not list(server.COMFY_IN.iterdir()), seen

def test_audio():
    vid=_mk(["-f","lavfi","-i","testsrc=size=320x240:rate=32:duration=6","-pix_fmt","yuv420p"], OUT/"_t_vid.mp4")
    w1 =_mk(["-f","lavfi","-i","sine=frequency=440:duration=2"], OUT/"_t_v1.wav")
    w2 =_mk(["-f","lavfi","-i","sine=frequency=660:duration=1.5"], OUT/"_t_v2.wav")
    mus=_mk(["-f","lavfi","-i","sine=frequency=220:duration=6"], OUT/"_t_mus.wav")

    # İki sahne (3+3 sn); anlatımlar 0s ve 3s offset'te yerleşmeli, toplam 6s'e sığmalı
    voice=server.build_track([(w1,3),(w2,3)], 6.0, OUT/"_t_voice.wav")
    assert voice and 5.5 < server.ff_dur(voice) <= 6.2, ("voice dur", voice and server.ff_dur(voice))

    # Mastering: anlatım + duck'lanmış müzik -> video süresine kırpılı, ses akışı olmalı
    mixed=server.master_mix(vid, voice, mus, None, OUT/"_t_mixed.mp4")
    assert mixed.exists() and 5.5 < server.ff_dur(mixed) <= 6.2, ("mixed dur", server.ff_dur(mixed))
    r=subprocess.run([F,"-i",str(mixed)], capture_output=True, text=True)
    assert "Audio:" in r.stderr, "mixed çıktıda ses akışı yok"

    said=server.ff("-i",mixed,"-af","ebur128=peak=true","-f","null","-"); lufs,peak=(float(re.findall(x,said)[-1]) for x in (r"I:\s+(\S+) LUFS",r"Peak:\s+(\S+) dBFS"))
    assert abs(lufs+14)<1.5 and peak<-0.9 and "48000 Hz" in said, (lufs,peak)

    # Ses yoksa video kopyalanır (sessiz)
    m2=server.master_mix(vid, None, None, None, OUT/"_t_m2.mp4")
    assert m2.exists(), "sessiz master başarısız"

    for p in (vid,w1,w2,mus,voice,mixed,OUT/"_t_m2.mp4"):
        try: p.unlink()
        except OSError: pass
    for n in (17,81,98,200,481):  # never shorter than asked for: a short clip cuts its narration off
        c=server.chunk_frames(n); got=sum(c)-len(c)+1
        assert n<=got<=n+4*len(c) and all(x%4==1 and x<=server.MAX_CLIP_FRAMES for x in c), (n,c)
    test_voice_sample(); test_comfy_run(); test_probe(); test_short_sfx(); test_joining(); test_glide(); test_graphs()
    print("audio self-check OK")

def test_joining():
    """Every frame rate and transition gives a film exactly as long as its scenes: the sound is laid out by their lengths."""
    clips=[_mk(["-f","lavfi","-i",f"color={c}:s=64x64:r={r}:d={d}","-pix_fmt","yuv420p"],OUT/f"_t_{c}.mp4") for c,r,d in (("red",32,1),("lime",24,1.5),("blue",24,2))]
    for fps in server.FPS_ABOUT:
        want=4.5-2/fps
        for enter in ((),("","fade",""),("","fadeblack","smoothleft")):
            f=server.concat_clips(clips,OUT/"_t_all.mp4",fps,enter,fade=len(enter)>0); said=server.ff("-i",f,"-f","null","-")
            assert abs(server.ff_dur(f)-want)<0.08 and f"{fps} fps" in said,(fps,enter,server.ff_dur(f),want)
    def colour(t): server.frame_at(f,t,OUT/"_t.ppm"); return list((OUT/"_t.ppm").read_bytes()[-3:])
    assert colour(0.9)[0]>200 and colour(2.2)[1]>200 and colour(3.3)[2]>200 and max(colour(4.42))<60,"each scene in its place, black at the end"
    f=server.concat_clips(clips[:1],OUT/"_t_all.mp4",24,fade=True); assert abs(server.ff_dur(f)-1)<0.08
    server.handheld(f); assert abs(server.ff_dur(f)-1)<0.08 and " 64x64" in server.ff("-i",f,"-f","null","-") and not list(OUT.glob("*_h.mp4"))
    for x in clips+[f,OUT/"_t.ppm"]: x.unlink()
    assert server.FPS.keys()>=server.FPS_ABOUT.keys() and [server.base_rate(n) for n in (24,25,30,60)]==[16,25*2/3,15,15]

def test_glide():
    """A pan to the left shows the right side first; every move keeps length, size and sound."""
    def left_edge(f,t): return server.frame_at(f,t,OUT/"_t.ppm").read_bytes()[-64*3*20:][0]
    assert set(server.TALK_MOVES)<=set(server.MOTION_EN)
    for move in server.TALK_MOVES:
        f=_mk(["-f","lavfi","-i","color=black:s=64x64:r=24:d=1,drawbox=w=6:h=64:color=white:t=fill","-f","lavfi","-i","sine=d=1","-pix_fmt","yuv420p"],OUT/"_t_glide.mp4")
        server.glide(f,move); said=server.ff("-i",f,"-f","null","-"); assert abs(server.ff_dur(f)-1)<0.08 and " 64x64" in said and "Audio" in said,(move,said)
        a,b=left_edge(f,0),left_edge(f,.95); assert {"pan left":a<60<200<b,"pan right":b<60<200<a,"dolly out":a<150<200<b}.get(move,True),(move,a,b)
    server.glide(f,"orbit"); assert not list(OUT.glob("*_g.mp4"))
    f.unlink(); (OUT/"_t.ppm").unlink()

def test_graphs():
    """What the engines are asked for: the frame rate, an end picture, references, a voice."""
    seen=[]; real=server.comfy_run,server.to_input,server.release,server.models.has
    server.release=lambda e: seen.append(e); server.to_input=lambda f,tag: str(f); wav=_mk(["-f","lavfi","-i","sine=d=2"],OUT/"_t_say.wav")
    def run(g,timeout=0):
        for k,n in g.items():  # every link must lead to a node of the graph
            for v in n["inputs"].values(): assert not(isinstance(v,list) and len(v)==2 and isinstance(v[1],int)) or v[0] in g,(k,v)
        seen.append(g); return _mk(["-f","lavfi","-i","testsrc=s=64x64:r=24:d=3","-pix_fmt","yuv420p"],OUT/"_t_raw.mp4")
    server.comfy_run=run
    try:
        try: server.comfy_i2v("a.png","p",33,64,64,24); assert False
        except RuntimeError as e: assert "Models page" in str(e)  # the file that draws frames in between is missing
        (server.MODELS/"frame_interpolation"/server.SMOOTH).write_bytes(b"x")
        for fps,(up,nth) in server.FPS.items():
            clip=server.comfy_i2v("a.png","p",33,64,64,fps,"b.png" if fps==24 else None); g=seen[-1]
            assert g["fi"]["inputs"]["multiplier"]==up and g["cv"]["inputs"]["fps"]==fps*nth and ("last" in g)==(fps==24)
            assert f"{24//nth} fps" in server.ff("-i",clip,"-f","null","-") and abs(server.ff_dur(clip)-3)<0.1,(fps,clip)  # every nth of the 24 frames the fake engine gives
        out=server.talk("a.png",wav,"p",2,64,64,OUT/"_t_talk.mp4",24); g=seen[-1]
        assert g["cam"]["inputs"]["lora_name"].endswith("-static.safetensors")
        assert "comfy" in seen and g["lv"]["inputs"]["length"]%8==1 and abs(server.ff_dur(out)-(3-17/24))<0.1 and not list(OUT.glob("*_said.wav"))  # Wan left the memory before LTX came
        def cuts(g,timeout=0): return _mk(["-f","lavfi","-i","color=blue:s=64x64:r=24:d=1","-f","lavfi","-i","testsrc=s=64x64:r=24:d=2","-filter_complex","[0:v][1:v]concat,format=yuv420p"],OUT/"_t_raw.mp4")
        server.comfy_run=cuts
        try: server.talk("a.png",wav,"p",2,64,64,out); assert False
        except server.Wandered: pass
        server.comfy_run=run
        try: server.talk("a.png",wav,"p",13,64,64,out); assert False
        except RuntimeError as e: assert "Split" in str(e)
        server.klein("p",["a.png","b.png"],832,480); assert seen[-1]["g"]["inputs"]["positive"]==["rp1",0]
        for new in (True,False):
            server.models.has=lambda s: new
            server.g_music("sad piano",5,tempo=90,key="D minor",lyrics="la la"); t=seen[-1]["te"]["inputs"]
            assert t["lyrics"]=="la la" and (t["bpm"]==90 and t["keyscale"]=="D minor" if new else "90 bpm, D minor" in t["tags"])
        assert server.guess_tempo("techno, 140 bpm")==140 and server.guess_tempo("calm piano")<80 and server.guess_key("dark tense")=="A minor"
    finally: server.comfy_run,server.to_input,server.release,server.models.has=real
    for f in ("_t_say.wav","_t_raw.mp4","_t_raw_n.mp4","_t_talk.mp4"): (OUT/f).unlink()

def test_comfy_run():
    """The file a graph saved is found among what its nodes show; an engine that dies ends the wait."""
    real=server.jpost,server.jget; server.jpost=lambda *a,**k: {"prompt_id":"p"}
    try:
        server.jget=lambda *a: {"p":{"status":{"completed":True},"outputs":{"1":{"images":[{"filename":"in.mp4","type":"input"}]},"2":{"audio":[{"filename":"a.flac","subfolder":"","type":"output"}]}}}}
        assert server.comfy_run({})==server.COMFY_OUT/"a.flac"
        def dead(*a): raise ConnectionRefusedError()
        server.jget=dead
        try: server.comfy_run({}); assert False
        except RuntimeError as e: assert "stopped" in str(e)
    finally: server.jpost,server.jget=real

def test_voice_sample():
    """The narrator sample must reach VoiceStudio as a form file; its text only when the sample is short enough."""
    import http.server, threading
    from email.parser import BytesParser
    got=[]
    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            body=self.rfile.read(int(self.headers["Content-Length"]))
            m=BytesParser().parsebytes(b"Content-Type: "+self.headers["Content-Type"].encode()+b"\r\n\r\n"+body)
            got.append({p.get_param("name",header="content-disposition"):p.get_payload(decode=True) for p in m.get_payload()})
            self.send_response(200); self.end_headers(); self.wfile.write(b"wav")
        def log_message(self,*a): pass
    s=http.server.HTTPServer(("127.0.0.1",0),H); threading.Thread(target=s.serve_forever,daemon=True).start()
    server.VOICE=f"http://127.0.0.1:{s.server_port}"; files=[]
    for sec in (2,16):
        w=_mk(["-f","lavfi","-i",f"sine=duration={sec}"], OUT/f"_t_ref{sec}.wav"); files+=[w,server.g_voice("Günaydın",like=(w,"Merhaba"),lang="tr")]
        assert len(got[-1]["ref_audio"])==w.stat().st_size and got[-1]["text"].decode()=="Günaydın", got[-1].keys()
        assert ("ref_text" in got[-1])==(sec==2), sec
    files.append(server.g_voice("Hi",like=(OUT/"_t_ref2.wav",""))); assert "ref_audio" in got[-1] and "ref_text" not in got[-1], got[-1].keys()  # the user's own sample
    files.append(server.g_voice("Hi",instruct="male, elderly",speed=1.2,effect_preset="")); assert got[-1]["instruct"]==b"male, elderly" and got[-1]["speed"]==b"1.2" and "effect_preset" not in got[-1]
    files.append(server.g_voice("Hi",profile="p1")); assert set(got[-1])=={"text","language","engine","profile_id"}, got[-1]
    for f in files: f.unlink()
    s.shutdown()

def test_probe():
    """What a user's file is does not depend on its name: a song with a cover is not a video."""
    f=OUT/"_t_probe"; tone=["-f","lavfi","-i","sine=d=1"]; pic=["-f","lavfi","-i","testsrc=s=64x48:d=1"]
    jpg=_mk([*pic,"-frames:v","1"],OUT/"_t_cover.jpg")
    for args,want in (([*pic,"-frames:v","1","-f","image2","-c:v","png"],("image",False)),([*pic,"-frames:v","1","-f","image2","-c:v","mjpeg"],("image",False)),([*pic,*tone,"-f","mp4","-pix_fmt","yuv420p"],("video",True)),
            ([*pic,"-f","webm"],("video",False)),([*tone,"-f","mp3"],("audio",True)),([*tone,"-i",str(jpg),"-map","0","-map","1","-c:v","copy","-disposition:v","attached_pic","-f","mp3"],("audio",True))):
        _mk(args,f); assert server.probe(f)==want,(args,server.probe(f))
    r=subprocess.run([F,*pic,"-f","webm","-"],capture_output=True).stdout; f.write_bytes(r); assert server.probe(f)==("video",False)  # a stream, as browsers record it: no duration
    f.write_text("hello"); assert server.probe(f)==(None,False); f.unlink(); jpg.unlink()

if __name__=="__main__":
    test_audio(); shutil.rmtree(OUT,ignore_errors=True)
