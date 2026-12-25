"""Self-check for captions, title, logo and end card, with the fake engines of test_film.py. Run: python test_titles.py"""
import re, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_film import *
import titles as T

def grey(f, at, crop="iw:ih"):
    """Average brightness (0-255) of a part of a video or picture."""
    return subprocess.run([P.FFMPEG,"-v","error","-ss",str(at),"-i",str(f),"-vf",f"crop={crop},scale=1:1:flags=area,format=gray","-frames:v","1","-f","rawvideo","-"],capture_output=True).stdout[0]
def get(path, code=200):
    try: r=urllib.request.urlopen(f"http://127.0.0.1:{PORT}{path}",timeout=30); assert r.status==code,path; return r.read()
    except urllib.error.HTTPError as e: assert e.code==code,(path,e.code)

def test_words():
    text="Hello there, my friend. This is a much longer sentence that does not fit in one piece, so it is cut."
    for letters,most in ((40,0),(17,3),(80,0)):
        cues=T.timed(text,2,6,letters,most); flat=[t for q in cues for t in q]
        assert "".join(w for w,_,_ in flat).strip()==text and flat[0][1]==2 and abs(flat[-1][2]-8)<1e-6 and all(abs(a[2]-b[1])<1e-6 for a,b in zip(flat,flat[1:])), cues
        assert all(q and (not most or len(q)<=most) and sum(len(t[0]) for t in q)<=letters*1.3 for q in cues), cues
    assert T.timed(" ",0,1,40)==[] and len(T.words("明日の朝、海は"))==6 and T.words("สวัสดี")[0]=="ส" and T.timed("Hi.",0,1,40)==[[("Hi. ",0,1)]]
    assert T.srt([(61.5,2,"Hello.")])=="1\n00:01:01,500 --> 00:01:03,800\nHello.\n" and T.srt([])==""
    assert re.findall("--> 00:00:(.*)",T.srt([(0,1,"A."),(1.1,1,"B."),(5,1,"C.")]))==["01,100","02,400","06,300"]  # until the next words, at most
    assert T.capitals("ışık iyi","tr")=="IŞIK İYİ" and T.capitals("hi","en")=="HI"
    st={**T.DEFAULTS,"captions":"Pop","title_text":r"{\b1}x"}; s=T.script(640,360,9,st,"en",[(1,2,r"a {\fs99} b")])
    assert r"(/b1)x" in s and r"(/FS99)" in s and r"{\fs99}" not in s, s   # what is written is text, never a command
    assert T.key(T.DEFAULTS,"logo.png") is None

def test_film_text():
    fake_engines(); threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
    for _ in range(50):
        try: api("GET","/films"); break
        except OSError: time.sleep(0.2)
    logo=media("logo.png","-f","lavfi","-i","color=c=white@0.0:s=80x40,format=rgba,drawbox=x=0:y=0:w=40:h=40:color=white:t=fill:replace=1","-frames:v","1")
    v=api("POST","/film",{"synopsis":"x","settings":{"fmt":"Custom","cw":320,"ch":192,"sfx":False}}); fid=v["fid"]; v=run(v); plain=P.ff_dur(OUT/v["file"])
    assert v["status"]=="done" and v["subtitles"] and get(f"/film/{fid}/subtitles.srt").startswith(b"1\n00:00:0")
    for bad in ({"captions":"Loud"},{"accent":"red"},{"logo_at":"left"},{"card_color":"#12345;"}): api("POST",f"/film/{fid}",{"settings":bad},fail=400)

    # captions: only a new mix; the picture changes where they are, while something is said
    old=OUT/v["file"]; keep=TMP/"plain.mp4"; shutil.copy(old,keep); at=film.load(fid)["said"][0][0]+.3
    v=edit(v,settings={"captions":"Box"}); assert v["status"]=="changed"; v=run(v); assert not clips() and "image" not in CALLS and v["status"]=="done", CALLS
    low="iw*0.4:ih*0.12:iw*0.3:ih*0.8"; assert abs(grey(keep,at,low)-grey(OUT/v["file"],at,low))>12 and abs(P.ff_dur(OUT/v["file"])-plain)<.1
    # in another language, once
    asked=[]; planner.translate=lambda lines,lang: asked.append((lines,lang)) or {x:"Merhaba." for x in lines}
    v=run(edit(v,settings={"captions_lang":"tr"})); assert asked==[(["Hello there."],"Turkish")] and b"Merhaba." in get(f"/film/{fid}/subtitles.srt"), asked
    v=run(v); assert len(asked)==1
    # subtitles as files: what is spoken, whatever the captions say, and any other language without a new mix
    def more(langs, ok=True): api("POST",f"/film/{fid}/subtitles",{"langs":langs}); return wait(fid,ok=ok)
    srt=lambda lang,code=None: get(f"/film/{fid}/subtitles.srt?lang={lang}",*[code]*bool(code)); f=v["file"]; assert v["subtitles"]==["en","tr"] and b"Hello there." in srt("en") and b"Merhaba." in srt("tr"),v["subtitles"]
    srt("de",404); planner.translate=lambda lines,lang: asked.append((lines,lang)) or {x:f"{lang}." for x in lines}; CALLS.clear()
    v=more(["de","tr","fr","de"]); assert [a[1] for a in asked[1:]]==["German","French"] and asked[1][0]==["Hello there."] and v["subtitles"]==["en","tr","de","fr"] and v["status"]=="done" and v["file"]==f and not CALLS,(asked,v["subtitles"],CALLS)
    assert b"German." in srt("de") and srt("de").split(b"\n")[1]==srt("en").split(b"\n")[1] and b"Merhaba." in get(f"/film/{fid}/subtitles.srt")
    for bad in ([],["xx"],["de","<b>"]): api("POST",f"/film/{fid}/subtitles",{"langs":bad},400)
    planner.translate=lambda *a: None; v=more(["es"],False); assert "translate" in v["error"] and v["failed"]["what"]=="export" and "es" not in v["subtitles"] and v["status"]=="done",v
    old_=film.load(fid); old_.pop("spoke"); assert list(film.subtitles(old_))==["tr"]  # a film from before
    old_=film.load(fid); old_["spoke"]["words"]=["Other words."]; assert list(film.subtitles(old_))==["en"]
    v=edit(v,settings={"captions_lang":"it"}); planner.translate=lambda *a: None; CALLS.clear(); api("POST",f"/film/{fid}/render",{"what":"film"}); v=wait(fid,ok=False); assert "translate" in v["error"], v
    api("POST",f"/film/{api('POST','/film',{'blank':True})['fid']}/subtitles",{"langs":["de"]},400)
    v=edit(v,settings={"captions_lang":"","captions":""})

    # the logo: in a corner until the end card, which has it large; the music goes on under the card
    v=send(f"/film/{fid}/upload",logo,use="logo"); assert v["logo"]["name"]=="mine" and v["settings"]["logo_at"]=="top right" and v["status"]=="changed", v
    send(f"/film/{fid}/upload",media("t.wav","-f","lavfi","-i","sine=d=1"),fail=400,use="logo")
    MUSIC.clear(); v=run(edit(v,settings={"card":True,"card_sec":2,"card_text":"The end","fade":True,"upscale":"1080p"})); f=OUT/v["file"]; d=P.ff_dur(f)
    assert abs(d-plain-2)<.15 and P.ff_size(f)==(1800,1080) and MUSIC, (d,plain,P.ff_size(f))
    corner="iw*0.03:ih*0.08:iw*0.855:ih*0.09"; assert grey(f,2,corner)>225 and grey(f,d-1.1,corner)<30, (grey(f,2,corner),grey(f,d-1.1,corner))
    assert grey(f,d-1.1,"iw*0.1:ih*0.1:iw*0.35:ih*0.32")>150 and grey(f,d-.05)<12, grey(f,d-1.1,"iw*0.1:ih*0.1:iw*0.35:ih*0.32")
    v=edit(v,logo=False); assert v["logo"] is None and v["status"]=="changed" and v["settings"]["card"]

    # how it looks, before anything is rendered and without a picture
    for part in ("caption","title","card"): assert get(f"/film/{fid}/text/{part}.jpg")[:2]==b"\xff\xd8"
    get(f"/film/{fid}/text/evil.jpg",404); new=api("POST","/film",{"blank":True,"settings":{"captions":"Pop","fmt":"Shorts 9:16 (480×832)"}}); assert get(f"/film/{new['fid']}/text/caption.jpg")[:2]==b"\xff\xd8"
    assert not list(OUT.glob("*_sample*")) and not list(OUT.glob("*.ass"))
    # an ad ends on what to do, unless its settings say otherwise
    planner.plan_ad=lambda *a,**k: planner.normalize_plan({"scenes":[{"visual":"a shoe"}]})
    v=api("POST","/film",{"synopsis":"x","mode":"ad","cta":"Buy now"}); assert v["settings"]["card"] and v["settings"]["card_text"]=="Buy now"
    assert not api("POST","/film",{"synopsis":"x","mode":"ad","cta":"Buy now","settings":{"card":False}})["settings"]["card"]
    media("tall.mp4","-f","lavfi","-i","testsrc=s=108x192:d=0.2"); P.upscale_video(TMP/"tall.mp4",TMP/"big.mp4",1080); assert P.ff_size(TMP/"big.mp4")==(1080,1920)

if __name__ == "__main__":
    test_words(); test_film_text(); shutil.rmtree(TMP,ignore_errors=True); print("titles self-check OK")
