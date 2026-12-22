"""build_track + master_mix ffmpeg filtregraf'ları için self-check (model gerekmez, sadece ffmpeg).
pipeline.py'yi import eder (bu makinede ffmpeg/yollar hazır). Çalıştır: python test_audio.py"""
import sys, os, re, shutil, subprocess, tempfile
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config; config.OUTDIR=Path(tempfile.mkdtemp())  # before pipeline copies it: never the user's films
import pipeline as server
F, OUT = server.FFMPEG, server.OUTDIR

def _mk(args, out):
    subprocess.run([F,"-y",*args,str(out)], capture_output=True); return out

def test_short_sfx():
    """MMAudio must never see a clip under 5.9 s: it freezes the PC."""
    seen=[]; real=server.comfy_run
    server.comfy_run=lambda g: seen.append((g["samp"]["inputs"]["duration"],server.ff_dur(g["load"]["inputs"]["video"])))
    try:
        for sec in (1.5,5,8):
            clip=_mk(["-f","lavfi","-i",f"testsrc=size=64x64:rate=32:duration={sec}","-pix_fmt","yuv420p"], OUT/"_t_short.mp4"); server.g_sfx(clip,"wind",server.ff_dur(clip)); clip.unlink()
    finally: server.comfy_run=real
    assert [d for d,_ in seen]==[6.5,6.5,8.0] and all(have>=d for d,have in seen) and not list(OUT.glob("*_loop.mp4")), seen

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
    test_voice_sample(); test_probe(); test_short_sfx()
    print("audio self-check OK")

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
