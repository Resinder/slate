"""build_track + master_mix ffmpeg filtregraf'ları için self-check (model gerekmez, sadece ffmpeg).
pipeline.py'yi import eder (bu makinede ffmpeg/yollar hazır). Çalıştır: python test_audio.py"""
import sys, os, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pipeline as server
F, OUT = server.FFMPEG, server.OUTDIR

def _mk(args, out):
    subprocess.run([F,"-y",*args,str(out)], capture_output=True); return out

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

    # Ses yoksa video kopyalanır (sessiz)
    m2=server.master_mix(vid, None, None, None, OUT/"_t_m2.mp4")
    assert m2.exists(), "sessiz master başarısız"

    for p in (vid,w1,w2,mus,voice,mixed,OUT/"_t_m2.mp4"):
        try: p.unlink()
        except OSError: pass
    for n in (17,81,98,200,481):  # never shorter than asked for: a short clip cuts its narration off
        c=server.chunk_frames(n); got=sum(c)-len(c)+1
        assert n<=got<=n+4*len(c) and all(x%4==1 and x<=server.MAX_CLIP_FRAMES for x in c), (n,c)
    print("audio self-check OK")

if __name__=="__main__":
    test_audio()
