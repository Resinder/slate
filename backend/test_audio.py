"""Self-check for pipeline.py: sound, joining, moves and what the engines are asked for. Needs only ffmpeg. Run: python test_audio.py"""
import sys, os, re, shutil, subprocess
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config, scratch; config.OUTDIR=scratch.folder()  # before pipeline copies it: never the user's films
config.COMFY_IN,config.MODELS=config.OUTDIR/"in",config.OUTDIR/"models"; config.COMFY_IN.mkdir(); (config.MODELS/"frame_interpolation").mkdir(parents=True)
import pipeline as server, spoken
F, OUT = server.FFMPEG, server.OUTDIR

def _mk(args, out):
    subprocess.run([F,"-y",*args,str(out)], capture_output=True); return out

def test_effects():
    """Never shorter than wanted or than SFX_MIN, from the words in English, and refused at once without the model."""
    seen=[]; real=server.comfy_run,server.models.has,server.planner.in_english
    server.comfy_run=lambda g: seen.append((g["la"]["inputs"]["seconds"],g["p"]["inputs"]["text"])); server.models.has=lambda sid: True; server.planner.in_english=lambda x: "waves"
    try:
        server.g_sfx("wind over a field",1.5); server.g_sfx("dalgalar çarpıyor",14.2)
        assert seen==[(12.0,"wind over a field. Length: 12 seconds"),(16.0,"waves. Length: 16 seconds")],seen
        server.models.has=lambda sid: False
        try: server.g_sfx("wind",3); raise AssertionError("not refused")
        except RuntimeError as e: assert "Stable Audio 3" in str(e)
    finally: server.comfy_run,server.models.has,server.planner.in_english=real
    assert len(seen)==2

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
    test_voice_sample(); test_spoken(); test_names(); test_pieces(); test_comfy_run(); test_probe(); test_effects(); test_joining(); test_glide(); test_graphs()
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
    # held by hand between two clips: the first and the last picture are as they were, what is between sways
    def px(f,n): server.ff("-i",f,"-vf",f"select='eq(n,{n})',format=gray","-frames:v","1",OUT/"_t.pgm"); return (OUT/"_t.pgm").read_bytes()[-160*90:]
    off=lambda a,b: sum(abs(x-y) for x,y in zip(a,b))/len(a); long=lambda name: _mk(["-f","lavfi","-i","testsrc=s=160x90:r=24:d=2,select='eq(n,0)',loop=loop=47:size=1,setpts=N/24/TB","-pix_fmt","yuv420p","-crf","5"],OUT/name)
    was=px(long("_t_sway.mp4"),0)
    for ends in ((True,True),(True,False),(False,True),(False,False)):
        f=server.handheld(long("_t_sway.mp4"),*ends); d=[off(px(f,n),was) for n in (0,24,47)]; assert (d[0]<4)==ends[0] and (d[2]<4)==ends[1] and d[1]>6,(ends,d)
    f=server.concat_clips(clips,OUT/"_t_all.mp4",24,cuts=[(0,0.5),(0.25,0.25),(1,0)]); assert abs(server.ff_dur(f)-(0.5+1+1-2/24))<0.03 and colour(0.4)[0]>200 and colour(0.6)[1]>200 and colour(1.6)[2]>200
    f=server.concat_clips(clips[:1],OUT/"_t_all.mp4",24,cuts=[(0.25,0.25)]); assert abs(server.ff_dur(f)-0.5)<0.03
    for long in ((0,.3,3),(0,3,1.2)):
        f=server.concat_clips(clips,OUT/"_t_all.mp4",30,("","fade","wipeleft"),cuts=[(0,.4),(0,.5),(0,0)],long=long); assert abs(server.ff_dur(f)-(4.5-.9-2/30))<0.08,(long,server.ff_dur(f))
    # what was cut off the end goes on moving under the transition; without anything cut off, the last picture stays
    late=_mk(["-f","lavfi","-i","color=black:s=64x64:r=24:d=2,drawbox=c=white:t=fill:enable='gte(t,1)'","-pix_fmt","yuv420p"],OUT/"_t_late.mp4"); clips.append(late)
    f=server.concat_clips([late,clips[2]],OUT/"_t_all.mp4",24,("","fade"),cuts=[(0,1),(0,0)],long=(0,1)); assert abs(server.ff_dur(f)-(3-1/24))<.03 and colour(.9)[0]<30 and colour(1.25)[0]>150 and colour(2.2)[0]<30
    f=server.concat_clips([clips[0],clips[2]],OUT/"_t_all.mp4",24,("","fade"),long=(0,1)); assert colour(1.25)[0]>150 and colour(1.75)[0]<100
    # a long film is joined in parts: the same pictures at the same times as from one ffmpeg, black only at its two ends, and nothing left behind
    clips.append(_mk(["-f","lavfi","-i","testsrc2=s=64x64:r=24:d=1.5","-pix_fmt","yuv420p"],OUT/"_t_moving.mp4")); many=[clips[(0,4,2)[i%3]] for i in range(8)]; group,encode=server.GROUP,server.finish.encode; server.finish.encode=lambda *a: ["-c:v","libx264","-pix_fmt","yuv420p","-preset","ultrafast","-qp","0"]
    def seen(size,**more):  # brightness only: a transition rounds the colours of every picture that goes through it
        server.GROUP=size; f=server.concat_clips(many,OUT/"_t_all.mp4",24,**more); server.ff("-i",f,"-vf","extractplanes=y","-f","framemd5",OUT/"_t.md5"); assert not list(OUT.glob("_t_all_part*")); return (OUT/"_t.md5").read_text()
    try:
        for more in ({},{"enter":["","fade"]+["wipeleft"]*6,"fade":True},{"enter":["","","fade",""]*2,"cuts":[(.25,.125)]*8,"hold":1,"fade":True}): assert seen(99,**more)==seen(3,**more),more
    finally: server.GROUP,server.finish.encode=group,encode; (OUT/"_t.md5").unlink()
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
        real_pick=server.animate.pick
        for fast in (False,True):  # a model of the user; one with the speed-up built in does all four steps itself
            server.animate.pick=lambda model: {"high":"sub/h.safetensors","low":"l.safetensors","fast":fast} if model=="mine" else None
            server.comfy_i2v("a.png","p",33,64,64,24,None,"mine"); g=seen[-1]
            assert (g["mhi"]["inputs"]["unet_name"],g["mlo"]["inputs"]["unet_name"])==(os.path.join("sub","h.safetensors"),"l.safetensors") and ("lhi" in g)==("k0" in g)==(not fast)
            assert not fast or g["khi"]["inputs"]["start_at_step"]==0 and g["khi"]["inputs"]["add_noise"]=="enable" and g["khi"]["inputs"]["end_at_step"]==g["klo"]["inputs"]["start_at_step"]
        server.animate.pick=lambda model: server.animate.QUICK; seen.clear()
        for fps,(up,nth) in server.FPS.items():  # LTX-2 gives as many frames as Wan would
            clip=server.comfy_i2v("a.png","p",33,96,64,fps,"b.png" if fps==60 else None); g=seen[-1]; rate=g["cv"]["inputs"]["fps"]/(g["fi"]["inputs"]["multiplier"] if "fi" in g else 1); n=g["cut"]["inputs"]["length"]
            assert (n-1)*fps/rate==32*up/nth and rate<=32 and n<=g["l1"]["inputs"]["length"]<n+8 and g["l1"]["inputs"]["length"]%8==1,(fps,n)
            assert ("e1" in g)==("e2" in g)==(fps==60) and (fps!=60 or g["e2"]["inputs"]["frame_idx"]==n-1) and g["ims2"]["inputs"]["width"]%64==0 and server.ff_size(clip)==(96,64)
        assert seen[0]=="comfy" and "comfy" not in seen[1:]  # Wan left the memory once
        server.only("wan"); server.animate.pick=real_pick
        out=server.talk("a.png",wav,"p",2,64,64,OUT/"_t_talk.mp4",24); g=seen[-1]
        assert g["cam"]["inputs"]["lora_name"].endswith("-static.safetensors")
        assert "comfy" in seen and g["lv"]["inputs"]["length"]%8==1 and abs(server.ff_dur(out)-(3-17/24))<0.1 and not list(OUT.glob("*_said.wav"))  # Wan left the memory before LTX came
        def cuts(g,timeout=0): return _mk(["-f","lavfi","-i","color=blue:s=64x64:r=24:d=1","-f","lavfi","-i","testsrc=s=64x64:r=24:d=2","-filter_complex","[0:v][1:v]concat,format=yuv420p"],OUT/"_t_raw.mp4")
        server.comfy_run=cuts
        try: server.talk("a.png",wav,"p",2,64,64,out); assert False
        except server.Wandered: pass
        server.comfy_run=run
        assert server.ff_dur(server.talk("a.png",wav,"p",server.TALK_MAX+5,64,64,out,24)) and seen[-1]["lv"]["inputs"]["length"]<=(server.TALK_MAX+2)*24  # a long scene with a short line is as long as it can be
        long=_mk(["-f","lavfi","-i",f"sine=d={server.TALK_MAX+1}"],OUT/"_t_long.wav")
        try: server.talk("a.png",long,"p",2,64,64,out); assert False
        except RuntimeError as e: assert "Split" in str(e)
        server.klein("p",["a.png","b.png"],832,480); assert seen[-1]["g"]["inputs"]["positive"]==["rp1",0]
        server.comfy_run=lambda g: seen.append(g) or _mk(["-f","lavfi","-i","sine=d=7,apad=pad_dur=13"],OUT/"_t_tune.flac")
        for new in (True,False):
            server.models.has=lambda s: new
            server.g_music("sad piano",5,tempo=90,key="D minor",lyrics="la la"); t=seen[-1]["te"]["inputs"]
            assert t["lyrics"]=="la la" and (t["bpm"]==90 and t["keyscale"]=="D minor" if new else "90 bpm, D minor" in t["tags"])
        server.models.has=lambda s: True
        for want,how,plan,record,sec in ((10,{},40,25,10),(10,{"ends":True},15,15,7.3),(10,{"lyrics":"la la"},15,15,10),(10,{"song":wav},10,None,10)):  # the end of a piece is not silence
            f=server.g_music("calm piano",want,**how); g=seen[-1]
            assert g["te"]["inputs"]["duration"]==plan and g["la"]["inputs"].get("seconds")==record and abs(server.ff_dur(f)-sec)<0.1,(how,server.ff_dur(f))
        # music with a long pause is composed again, and of three the best is taken
        gaps=[]; server.comfy_run=lambda g: _mk(["-f","lavfi","-i",f"sine=d=20,volume=0:enable='between(t,3,{3+gaps.pop(0)})'"],OUT/f"_t_tune{len(gaps)}.flac")
        for tries,left,name in (([1,9,9],2,"2"),([5,1,9],1,"1"),([6,4,5],0,"1")): gaps[:]=tries; f=server.g_music("calm piano",10); assert len(gaps)==left and f.name==f"_t_tune{name}_cut.flac",(f,gaps)
        assert server.pause(_mk(["-f","lavfi","-i","sine=d=8,apad=pad_dur=2"],OUT/"_t_tune.flac"))==4  # silent at the end
        for f in OUT.glob("_t_tune*"): f.unlink()
        assert server.guess_tempo("techno, 140 bpm")==140 and server.guess_tempo("calm piano")<80 and server.guess_key("dark tense")=="A minor"
    finally: server.comfy_run,server.to_input,server.release,server.models.has=real
    for f in ("_t_say.wav","_t_raw.mp4","_t_raw_n.mp4","_t_talk.mp4"): (OUT/f).unlink()

def test_pieces():
    for n in (1,5,30,49,50,94,169,1000):
        for size in (13,49,97):
            p=server.pieces(n,size); seen=[x for i,(a,b) in enumerate(p) for x in range(a+4*bool(i),b)]
            assert seen==list(range(n)) and all(b-a<=size for a,b in p) and all((b-a)%4==1 for a,b in p[:-1]), (n,size,p)

def test_comfy_run():
    """The file a graph saved is found among what its nodes show; an engine that dies ends the wait."""
    real=server.jpost,server.jget; server.jpost=lambda *a,**k: {"prompt_id":"p"}
    try:
        server.jget=lambda *a: {"p":{"status":{"completed":True},"outputs":{"1":{"images":[{"filename":"in.mp4","type":"input"}]},"2":{"audio":[{"filename":"a.flac","subfolder":"","type":"output"}]}}}}
        assert server.comfy_run({})==server.COMFY_OUT/"a.flac"
        server.jget=lambda *a: {"p":{"status":{"completed":True},"outputs":{"1":{"3d":[{"filename":"a.glb","type":"output"}]},"2":{"images":[{"filename":"a.png","type":"output"}]}}}}
        assert [f.name for f in server.comfy_run({},every=True)]==["a.glb","a.png"]
        def dead(*a): raise ConnectionRefusedError()
        server.jget=dead
        try: server.comfy_run({}); assert False
        except RuntimeError as e: assert "stopped" in str(e)
        # it ends while it is asked: the same graph once more, and no more than that
        done=lambda *a: {"p":{"status":{"completed":True},"outputs":{"1":{"images":[{"filename":"a.png","type":"output"}]}}}}; server.jget=done
        for falls,want in ((1,2),(9,2)):
            tries=[]
            def falling(url,body,**k):
                if url.endswith("/free"): return {}
                tries.append(body)
                if len(tries)<=falls: raise ConnectionResetError(10054,"closed by the remote host")
                return {"prompt_id":"p"}
            server.jpost=falling
            try: assert server.comfy_run({"1":"x"}).name=="a.png" and falls==1
            except server.engines.Fell as e: assert falls==9 and "ComfyUI" in str(e) and "10054" not in str(e),e
            assert len(tries)==want and tries==[{"prompt":{"1":"x"}}]*want,tries
        # it lost the graphics card but still answers: it is stopped, and a new one gets the same graph once more, and no more than that
        E=server.engines; e=E.ALL["comfy"]; was=E.ready,e.stop,e.proc,e.fell
        class Program:
            def poll(self): return None
        def ready(*a): e.proc=e.proc or Program()
        def stop(): stops.append(e.proc); e.proc=None
        E.ready,e.stop=ready,stop
        try:
            for falls,want in ((1,2),(9,2)):
                e.proc=None; stops=[]; tries=[]; server.jpost=lambda url,body,**k: {} if url.endswith("/free") else tries.append(body) or {"prompt_id":"p"}
                server.jget=lambda *a: done() if len(tries)>falls else {"p":{"status":{"status_str":"error","messages":[["execution_error",{"node_type":"KSampler","exception_type":"RuntimeError","exception_message":"CUDA error: unknown error\n"}]]}}}
                try: assert server.comfy_run({"1":"x"}).name=="a.png" and falls==1
                except E.Fell as x: assert falls==9 and "lost the graphics card" in str(x) and "unknown error" in str(x),x
                assert tries==[{"prompt":{"1":"x"}}]*want and len(set(stops))==len(stops)==min(falls,want),(tries,stops)
            e.proc=Program(); stops=[]; E.lost("comfy",None,""); E.lost("comfy",Program(),""); assert not stops  # not the one that was asked, or not ours
        finally: E.ready,e.stop,e.proc,e.fell=was
        # the memory runs out: the graph is interrupted, ComfyUI gives its memory back, and the same graph runs once more; the second time it stays
        asked=[]; graph={"1":"the same"}; room=server.MIN_FREE_RAM; free=server.release; server.MIN_FREE_RAM=0; server.release=lambda e: asked.append(e)
        def post(url,body,**k): asked.append(url.rsplit("/",1)[1]); asked[-1]=="prompt" and (runs.append(body["prompt"]),len(runs)==1 and (server.LOW.set() if low else server.STOP.set())); return {"prompt_id":"p"}
        server.jpost=post; server.jget=lambda *a: {"p":{"status":{"completed":True},"outputs":{"1":{"images":[{"filename":"a.png","type":"output"}]}}}}
        try:
            low,runs=True,[]; assert server.comfy_run(graph).name=="a.png" and runs==[graph]*2 and asked==["voice","prompt","queue","interrupt","comfy","prompt"] and not server.LOW.is_set() and not server.YIELDS.is_set(), asked
            low,runs=False,[]
            try: server.comfy_run(graph); assert False
            except server.Cancelled: assert len(runs)==1
            # it may take hours as long as something moves, also hours asleep; without a sign it is stopped, and says so
            low=False; server.STOP.clear(); clock,sleep,engine=server.time.monotonic,server.time.sleep,server.engines.ALL["comfy"]; was,engine.log=engine.log,OUT/"_t_comfy.log"; engine.log.write_text(""); now=[0]; steps=[]
            server.time.monotonic=lambda: now[0]; server.jget=lambda *a: {} if len(steps)<want else {"p":{"status":{"completed":True},"outputs":{"1":{"images":[{"filename":"a.png","type":"output"}]}}}}
            def wait(s):
                steps.append(s); now[0]+=pace
                if moves: engine.log.write_text("x"*len(steps))
            server.time.sleep=wait
            try:
                for pace,moves,want in ((9,True,900),(30000,False,50)): runs,steps[:]=[1],[]; assert server.comfy_run(graph).name=="a.png" and len(steps)==want
                pace,moves,want=9,False,9999; runs,steps[:],asked[:]=[1],[],[]
                try: server.comfy_run(graph); assert False
                except TimeoutError as e: assert "20 minutes" in str(e) and asked[-2:]==["queue","interrupt"] and 130<len(steps)<140,(asked,len(steps))
            finally: server.time.monotonic,server.time.sleep,engine.log=clock,sleep,was
        finally: server.STOP.clear(); server.MIN_FREE_RAM,server.release=room,free
    finally: server.jpost,server.jget=real

def test_voice_sample():
    """What the speech engine is asked for, and what is done with its answer."""
    import base64, http.server, json, threading
    got=[]; lengths=[]; installed=set(); has=server.models.has; server.models.has=lambda sid: sid in installed  # whatever this computer has
    TUNED={"flow_steps":25,"cfg_scale":1.8}
    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            got.append(json.loads(self.rfile.read(int(self.headers["Content-Length"])))); self.path!="/tts" and got[-1].update({self.path.split("/")[1]:True}); sec=lengths.pop(0) if lengths else len(got[-1]["input"])/14
            self.send_response(200); self.end_headers(); self.wfile.write(_mk(["-f","lavfi","-i",f"sine=f=400:d={abs(sec)}:r=48000","-af","volume="+("0.3" if sec>0 else "0.0005")],OUT/"_t_said.wav").read_bytes())
        def log_message(self,*a): pass
    s=http.server.HTTPServer(("127.0.0.1",0),H); threading.Thread(target=s.serve_forever,daemon=True).start()
    real=server.release,server.VOICE,server.STEADY,server.ACTED,server.NATURAL; server.release=lambda e: None; server.VOICE=f"http://127.0.0.1:{s.server_port}"; server.STEADY=server.VOICE+"/steady"; server.ACTED=server.VOICE+"/acting"; server.NATURAL=server.VOICE+"/natural"; files=[]
    def say(*a,**k): got.clear(); files.append(server.g_voice(*a,**k)); return server.ff_dur(files[-1])
    def loud(f): return float(re.findall(r"I:\s+(\S+) LUFS",server.ff("-i",f,"-af","ebur128","-f","null","-"))[-1])
    ref=_mk(["-f","lavfi","-i","sine=duration=2"],OUT/"_t_ref.wav"); line="Good morning to all of you, my friends."
    say("Günaydın",like=ref,how="tired but relieved"); assert got[0]["input"]=="(tired but relieved)Günaydın" and base64.b64decode(got[0]["speaker_ref_b64"])==ref.read_bytes() and len(got)==1
    normal=say(line,instruct="male, elderly",how="slow",seed=7); assert got==[{"input":"(male, elderly, slow)"+line,**TUNED,"seed":7}],got
    assert abs(loud(files[-1])+18)<1.5,loud(files[-1])  # every line is about as loud
    real_names=spoken.names; spoken.names=lambda: [{"write":"Slate","say":"Sleyt","lang":"tr"}]; say("Slate 2 film yaptı.",lang="tr"); assert got[0]["input"]=="Sleyt iki film yaptı.",got; spoken.names=real_names
    say("(laughs) Hello there."); assert got[0]["input"]=="laughs Hello there."  # the user's own brackets do not turn into directions
    fast=say(line,instruct="male, elderly",how="slow",speed=1.5); assert abs(normal/fast-1.5)<0.1,(normal,fast)
    lengths[:]=[40,0.2,3]; assert abs(say(line,seed=1)-3)<0.3 and [g["seed"] for g in got]==[1,2,3]  # it rambled, then said nothing
    lengths[:]=[40,30,50]; assert abs(say(line)-30)<0.3 and len(got)==3  # never right: the best one
    lengths[:]=[-3,3]; say(line,seed=1); assert [g["seed"] for g in got]==[1,2] and abs(loud(files[-1])+18)<1.5  # a mute answer does not count
    lengths[:]=[-3,-3,-3]
    try: say(line); raise AssertionError("silence was taken for speech")
    except RuntimeError as e: assert "silence" in str(e) and len(got)==3
    text=" ".join(f"This is sentence number {i} of a rather long story." for i in range(20)); say(text)
    assert len(got)>2 and " ".join(g["input"] for g in got)==text and all(len(g["input"])<=300 for g in got) and ["speaker_ref_b64" in g for g in got]==[False]+[True]*(len(got)-1)  # one voice all the way
    plain=say(line)
    for e in server.VOICE_EFFECTS: assert abs(say(line,effect_preset=e)-plain)<1,e  # ffmpeg knows each of them
    clean=OUT/"_t_plain.wav"; say(line,effect_preset="telephone",plain=clean); assert clean.is_file() and clean.read_bytes()!=files[-1].read_bytes(); clean.unlink()
    say(line,instruct="a tall (very) man (",how="(sad)"); assert got[0]["input"]=="(a tall  very  man, sad)"+line,got
    asked=[]; real_writer=server.planner.in_english; server.planner.in_english=lambda x: asked.append(x) or {"küçük bir kız":"a little (girl)"}.get(x)
    for _ in range(2): say(line,instruct="küçük bir kız",how="Ill"); assert got[0]["input"]==f"(a little  girl, {config.VOICE_HOW['body']['ill']})"+line,got
    say(line,how="neseli"); assert got[0]["input"]=="(neseli)"+line and asked==["küçük bir kız","neseli"]; server.planner.in_english=real_writer  # no answer: the user's own words
    # known states have a direction that was tried, in any order and without the writer; what else is said about it stays
    body,mood=config.VOICE_HOW["body"],config.VOICE_HOW["mood"]; assert server.acted("ill, afraid")==f"{body['ill']}, {mood['afraid']}" and server.acted(" very slow, Crying,")==f"{body['crying']}, very slow" and server.acted("")==""
    assert not set(body)&set(mood) and all(re.sub("[()（）]","",v)==v and k==k.lower() and "," not in k for g in (body,mood) for k,v in g.items())
    say(line,effect_preset="raw")  # an effect of an old film
    # a whisper loses its pitch afterwards; the recording to copy the voice from does not
    say(line,how="whispering",seed=3,plain=clean); quiet=files[-1].read_bytes(); assert clean.read_bytes()!=quiet; clean.unlink()
    # the calm model, once it is installed: it copies a voice, and VoxCPM2 makes one up for it
    installed.add("steady"); say(line,like=ref,seed=4,lang="en"); assert len(got)==1 and got[0].pop("speaker_ref_b64") and got==[{"input":line,"lang":"en","seed":4,"steady":True}],got
    say(line,instruct="male, elderly",seed=5); made,copy=got; assert made=={"input":"(male, elderly)"+line,**TUNED,"seed":5} and copy["input"]==line and copy["steady"] and "speaker_ref_b64" in copy and copy["lang"]=="en",got
    for more in ({"how":"afraid"},{"acted_only":True}): say(line,like=ref,**more); assert len(got)==1 and "steady" not in got[0],more
    say("Gemi 1923 yılında battı.",like=ref); assert got[0]["steady"] and got[0]["input"]=="Gemi bin dokuz yüz yirmi üç yılında battı." and "lang" not in got[0],got
    say("In 1923 gebeurde het.",like=ref); assert "steady" not in got[0]  # numbers of a language it does not read
    # the model that acts, once it is installed, gets every line that is not calm, with the sounds of the body
    assert set(config.ACTING)=={*body,*mood}  # it knows each word
    sad,cry=config.ACTING["sad"][0],config.ACTING["crying"][0]
    assert server.script("Gitti. Dönmedi! Bitti.","Crying")==f"[{cry}] [crying] Gitti. [sobbing] Dönmedi! [sniffles] Bitti. [sobs]" and server.script("Evet, gitti","drunk").endswith("] Evet, [hiccups] gitti [burps]")
    assert server.script("a [laughs] <b>","sad, very slow")==f"[{sad}, very slow] [sighs] a laughs b" and server.script("Sus.","whispering").endswith("<whisper>Sus.</whisper>")  # no controls from the text
    installed.add("acting"); say(line,like=ref,how="sad",seed=6,lang="tr",plain=clean); a=got[0]; assert len(got)==1 and a["acting"] and a["input"]==server.script(line,"sad") and a["lang"]=="tr" and base64.b64decode(a["speaker_ref_b64"])==ref.read_bytes(),got
    assert abs(server.ff_dur(clean)-2)<0.1; clean.unlink()  # a voice is copied from the calm recording, not from the sobs
    say(line,instruct="male, elderly",how="crying",seed=5,plain=clean); made,copy=got; assert made=={"input":"(male, elderly)"+line,**TUNED,"seed":5} and copy["acting"] and "speaker_ref_b64" in copy and clean.is_file(),got; clean.unlink()
    lengths[:]=[25,4]; assert abs(say(line,like=ref,how="sad")-4)<0.3 and len(got)==2  # beyond some seconds it only makes noises
    say(line,like=ref); assert got[0]["steady"]
    say(line,like=ref,how="sad",acted_only=True); assert not {"acting","steady"}&set(got[0])
    # the most natural one, once it is installed, says what nobody has to act, when the words of the recording to copy are known
    installed.add("natural"); say(line,like=ref,words="Slate 2.",seed=8,lang="tr"); assert len(got)==1 and got[0].pop("speaker_ref_b64") and got==[{"input":line,"lang":"tr","speaker_ref_text":"Slate iki.","seed":8,"natural":True}],got
    say(line,like=ref,words="Hi.",steady=False); assert got[0]["natural"] and got[0]["lang"]=="en"  # a narrator too
    say(line,instruct="male, elderly",seed=5); made,copy=got; assert made=={"input":"(male, elderly)"+line,**TUNED,"seed":5} and copy["natural"] and copy["speaker_ref_text"]==line,got
    say(text,like=ref,words="Hi.",lang="en"); assert len(got)>2 and all(g["natural"] and g["speaker_ref_text"]=="Hi." for g in got)
    say(line,like=ref); assert got[0]["steady"]; say(line,instruct="calm",steady=False); assert got==[{"input":"(calm)"+line,**TUNED,"seed":got[0]["seed"]}],got  # a narrator's voice is made up as before
    say("Hallo Welt",like=ref,words="Hi."); assert "natural" not in got[0]  # it has to be told the language
    say("In 1923",like=ref,words="Hi.",lang="ru"); assert "natural" not in got[0]
    say(line,like=ref,words="Hi.",how="sad"); assert got[0]["acting"]; say(line,like=ref,words="Hi.",acted_only=True); assert "natural" not in got[0]
    for f in (*files,ref,OUT/"_t_said.wav"): f.unlink()
    assert not list(OUT.glob("voice_*")); s.shutdown(); server.release,server.VOICE,server.STEADY,server.ACTED,server.NATURAL=real; server.models.has=has

def test_names():
    """Names are said as the user wrote down, wherever something is spoken."""
    was=config.DATA; config.DATA=scratch.folder()/"data"; say=spoken.as_said
    def refused(items,words):
        try: spoken.keep(items)
        except ValueError as e: assert words in str(e),e
        else: raise AssertionError(items)
    try:
        assert spoken.names()==[] and say("Slate")=="Slate"
        spoken.keep([{"write":" Slate ","say":"Sleyt","lang":"tr"},{"write":"Slate Studio","say":"Sleyt Stüdyo","lang":"tr"},{"write":"Slate","say":"Slayt"},{"write":"Ada","say":"Eyda"},{"write":"nginx","say":"engine x"},{"write":"İpek","say":"Slate"},{"write":"小米","say":"xiǎo mǐ"},{"write":"C++","say":"si plus plus"},{"write":"","say":" "}])
        assert len(spoken.names())==8 and spoken.names()[0]=={"write":"Slate","say":"Sleyt","lang":"tr"}
        for text,lang,want in (("Slate'in yeni filmi, SLATE!","tr","Sleyt'in yeni filmi, Sleyt!"),("Slate  Studio açıldı","tr","Sleyt Stüdyo açıldı"),("Slate opens","en","Slayt opens"),("Slate","","Slayt"),
            ("Slates, translate, Slate2","en","Slates, translate, Slate2"),("Ada adada, ADA","tr","Eyda adada, Eyda"),("NGINX and Nginx","en","engine x and engine x"),("İpek","tr","Slate"),("我用小米手机","zh","我用xiǎo mǐ手机"),("C++, C+","en","si plus plus, C+")):
            assert say(text,lang)==want,(text,say(text,lang))
        old=spoken.names(); refused([{"write":"x"}],"sounds"); refused([{"say":"x"}],"Which"); refused([{"write":"x","say":"y","lang":"xx"}],"language"); refused([{"write":"x","say":"y"}]*2,"twice"); refused([{"write":str(i),"say":"y"} for i in range(201)],"200"); assert spoken.names()==old
        spoken.keep([]); assert say("Slate")=="Slate"
        f=config.DATA/"names.json"; at=f.stat().st_mtime_ns; f.write_text("{ ",encoding="utf-8"); os.utime(f,ns=(at,at))  # as long and as old as the good one
        assert say("Slate")=="Slate"; spoken.keep([{"write":"x","say":"y"}]); assert say("x")=="y" and [x.read_text() for x in config.DATA.glob("names.damaged-*.json")]==["{ "]  # put aside, never written over
    finally: config.DATA=was

def test_spoken():
    """Turkish numbers as they are said."""
    for text,want in {"Kimse yoktu.":"Kimse yoktu.","%15 indirim":"yüzde on beş indirim","Fiyatı 1.250,50 TL.":"Fiyatı bin iki yüz elli virgül elli lira.","$20":"yirmi dolar","Saat 15:30'da":"Saat on beş otuz'da","15:00":"on beş",
            "19. yüzyıl":"on dokuzuncu yüzyıl","2. Bölüm":"ikinci Bölüm","Saat 9. Sonra gitti.":"Saat dokuz. Sonra gitti.","10-15 kişi":"on on beş kişi","-5 derece":"eksi beş derece","12.5.2024":"on iki mayıs iki bin yirmi dört",
            "0212 555":"sıfır iki bir iki beş yüz elli beş","1000 yıl, 1.000.000 yıldız":"bin yıl, bir milyon yıldız","0":"sıfır"}.items(): assert spoken.turkish(text)==want,(text,spoken.turkish(text))
    assert [server.language(x) for x in ("Işıklar söndü.","A very old man","Hallo 3")]==["tr","en",""]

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
