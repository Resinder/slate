"""Self-check for captions that follow every spoken word, without whisper: what it would hear is made up here. Run: python test_captions.py"""
import re
from test_film import *
import captions as C, dub, enhance, filmfile, titles as T

def near(a, b, by=.02): return len(a)==len(b) and all(abs(x-y)<by for p,q in zip(a,b) for x,y in zip(p,q))
def heard(text, at=0, each=.5, long=.4): return [[w,round(at+n*each,3),round(at+n*each+long,3)] for n,w in enumerate(text.split())]

def test_align():
    h=heard("hello there my friend"); own=[(a,b) for _,a,b in h]
    assert C.align("Hello, there my friend!",h)==own, "case and punctuation"
    assert C.align("Hello there my fiend.",h)==own, "one word misheard keeps its time"
    got=C.align("Hello there my dear old friend.",h); assert len(got)==6 and got[0]==own[0] and got[-1]==own[-1] and all(a<b for a,b in got) and all(p[1]<=q[0]+1e-6 for p,q in zip(got,got[1:])), got
    assert len(C.align("Hello friend",h))==2 and C.align("Something else entirely was said",h) is None and C.align("x",[]) is None and C.align("",h) is None
    assert len(C.align("Quite another line",h,True))==3, "a correction may say anything"
    # languages: Turkish capitals, and scripts without spaces, where every letter is a word
    assert near(C.align("IŞIK İyi",heard("ışık iyi")),[(0,.4),(.5,.9)])
    for text in ("明日の朝、海は","今天天气很好。"): bare=[c for c in text if c not in "、。"]; assert len(C.align(text,[[c,n*.2,n*.2+.2] for n,c in enumerate(bare)]))==len(T.words(text)), text
    assert len(C.align("नमस्ते दुनिया",heard("नमस्ते दुनिया")))==2 and len(C.align("مرحبا بالعالم",heard("مرحبا بالعالم")))==2

def test_mend():
    assert C.mend([["a",0,2],["b",2,2.5],["ghost",9,9.4]],[(1.5,2),(2,2.6)])==[["a",1.5,2],["b",2,2.5]], "a rest is not a part of the next word, and nobody speaks at 9"
    assert C.mend([["friend",1.6,1.96],["the",1.96,3.02],["rain",3.02,3.26]],[(1.17,2.10),(2.92,4.46)])==[["friend",1.6,1.96],["the",2.92,3.02],["rain",3.02,3.26]], "the first word after a rest begins after it, also when it holds more of the sound before"
    assert C.mend([["a",0,1]],[])==[]

def test_drawn():
    """The script lights a word up when it is said, and the colour of Sing-along waits in a rest."""
    times=[(1,1.2),(2.5,2.9),(3,3.4)]; said=[(1,2.4,"One two three",times)]; st={**T.DEFAULTS,"captions":"Pop"}
    at=lambda s: re.findall(r"Dialogue: 0,0:00:0([\d.]+),0:00:0([\d.]+),Caption",s)
    assert at(T.script(1080,1920,9,st,"en",said))==[("1.00","2.50"),("2.50","3.00"),("3.00","3.70")], T.script(1080,1920,9,st,"en",said)
    s=T.script(1920,1080,9,{**st,"captions":"Sing-along"},"en",said); assert r"{\kf20}One {\k130}{\kf40}two {\k10}{\kf40}three" in s, s
    assert T.srt(said).startswith("1\n00:00:01,000 --> 00:00:03,700") and len(T.timed("One two three",1,2,80,0,[(1,2)])[0])==3, "times that do not fit are not used"

def test_zones():
    """Captions stay out of what each app covers of an upright film. The page draws the same numbers."""
    js=(Path(__file__).parents[1]/"frontend/captions.js").read_text(encoding="utf-8"); zones=re.findall(r"(\w+):\[([\d.,]+)\]",re.search(r"const ZONES=(.*)",js)[1]); assert [z for z,_ in zones]==["TikTok","Reels","Shorts"], zones
    for name,z in zones:
        t,r,b,l=map(float,z.split(",")); assert T.SAFE["top"]>t and T.SAFE["bottom"]>b and T.SAFE["side"]>max(r,l), name
    for w,h in ((480,832),(1080,1920)):
        for at in T.PLACES: side,low=T.room(w,h,at); assert side==T.SAFE["side"] and (at=="middle" or low==T.SAFE[at])
    assert T.room(1920,1080,"bottom")==(.07,.07)

def test_own():
    """A video of the user's own: heard, corrected, trimmed, slower, undone, and in the film."""
    fake_engines(); HAVE.add("dub"); threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
    for _ in range(50):
        try: api("GET","/films"); break
        except OSError: time.sleep(0.2)
    asked=[]; words="This is a tset of words. And here is more."
    def listen(wav,lang,tell,before=""): asked.append(lang); return lang or "en",[tuple(x) for x in heard(words,.2,.4,.3)]
    dub.listen=listen; enhance.hear=lambda a: ([(0,len(a)/enhance.RATE)],[],[])
    v=api("POST","/film",{"blank":True,"mode":"edit","settings":{"fmt":"Custom","cw":144,"ch":256,"upscale":"None"}}); fid=v["fid"]
    file=media("own.mp4","-f","lavfi","-i","testsrc=s=144x256:r=30:d=5","-f","lavfi","-i","sine=frequency=300:duration=5","-pix_fmt","yuv420p"); v=send(f"/film/{fid}/upload",file); s=v["scenes"][0]; sid=s["id"]
    hear=lambda **b: api("POST",f"/film/{fid}/render",{"what":"hear","scene":sid,**b}); get=lambda: api("GET",f"/film/{fid}/heard/{sid}")
    assert not s["written"]; api("GET",f"/film/{fid}/heard/{sid}",fail=404); api("POST",f"/film/{fid}/render",{"what":"hear","scene":sid,"text":"xx"},400)
    was=hear(text="tr")["was"]; v=wait(fid); assert asked==["tr"] and v["scenes"][0]["written"] and v["settings"]["captions"]=="Pop" and get()["language"]=="tr", v
    hear(scene=""); v=wait(fid,ok=False); assert asked==["tr"] and "nobody" in v["error"], "what was heard is not heard again"
    lines=get()["lines"]; assert [l["text"] for l in lines]==["This is a tset of words.","And here is more."] and lines[0]["from"]==0 and lines[1]["to"]==10, lines
    # corrected by hand: the other words keep their times; an answer to an older state is refused; undo brings the words back
    first=lines[0]; fix=lambda text,fail=None,**l: api("POST",f"/film/{fid}/heard/{sid}",{"lines":[{"from":first["from"],"to":first["to"],"was":first["text"],"text":text,**l}]},fail)
    v=fix("This is a test of all words."); got=film.load(fid)["heard"][0]["words"]; assert [w for w,_,_ in got[:7]]=="This is a test of all words.".split() and got[3][1:]==[1.4,1.7] and got[7][0]=="And" and got[7][1]==2.6, got
    fix("Too late",409); back=api("POST",f"/film/{fid}/back",{"to":v["was"]}); assert get()["lines"]==lines and back["scenes"][0]["written"]; v=api("POST",f"/film/{fid}/back",{"to":back["was"]})
    # in the film: each word at its second, also when the start is cut off and the clip runs slower
    v=run(v); said=film.load(fid)["said"]; assert v["status"]=="done" and said[0][2]=="This is a test of all words." and near(said[0][3][:4],[(.2,.5),(.6,.9),(1,1.3),(1.4,1.7)],.05), said
    assert "This is a test" in urllib.request.urlopen(f"http://127.0.0.1:{PORT}/film/{fid}/subtitles.srt").read().decode()
    v=edit(v,scenes=[{"id":sid,"visual":"","seconds":5,"narration":"","trims":[[1.3,0]]}]); assert v["status"]=="changed" and get()["lines"][0]["text"].startswith("test"), get()
    v=run(v); said=film.load(fid)["said"]; assert said[0][2].startswith("test") and abs(said[0][3][0][0]-.1)<.06, said
    v=run(v,"speed",sid,"0.5"); assert v["scenes"][0]["written"]; v=run(v); said=film.load(fid)["said"]; k=film.load(fid)["scenes"][0]; begin=film.ends(film.take(film.load(fid),k))[0]; at=next(x for l in said for w,x in zip(T.words(l[2]),l[3]) if w.strip()=="And"); assert abs(at[0]-(2.6/.5-begin))<.08, (at,begin,said)
    # nothing to say: an empty line goes; muted: no captions
    one=get()["lines"][-1]; api("POST",f"/film/{fid}/heard/{sid}",{"lines":[{"from":one["from"],"to":one["to"],"was":one["text"],"text":""}]}); assert "And here is more." not in [l["text"] for l in get()["lines"]]
    ctx=film.load(fid); ctx["scenes"][0]["mute"]=True; assert C.entry(ctx,ctx["scenes"][0]) is None and C.mark(ctx) is None
    # a sound that was mended is as long as before, so its words stay
    ctx=film.load(fid); t=film.take(ctx,ctx["scenes"][0]); wav=C.source(t); t["better"]={"of":{"source":t["source"],"sound":wav}}; t["sound0"]=t["sound"]="other.wav"; assert C.entry(ctx,ctx["scenes"][0])["wav"]==wav
    assert C.checked([{"wav":"a.wav","lang":"<b>","words":[["x"*999,0,1]]}])==[{"wav":"a.wav","lang":"","words":[["x"*200,0.,1.]]}]
    HAVE.discard("dub"); hear_=api("POST",f"/film/{fid}/render",{"what":"hear","scene":sid},400); assert hear_ is None

def test_spoken():
    """The narrator's own words, with the times that were heard in the recording; and a guess where something else was heard."""
    HAVE.add("dub"); asked=[]
    def listen(wav,lang,tell,before=""): asked.append(P.ff_dur(wav)); return "en",[("Hello",.1,.3),("there",.5,.7)]
    dub.listen=listen; v=api("POST","/film",{"synopsis":"x","settings":{"fmt":"Custom","cw":64,"ch":64,"sfx":False,"captions":"Pop"}}); v=run(v); ctx=film.load(v["fid"]); row=ctx["said"][0]
    assert len(asked)==1 and row[2]=="Hello there." and len(row[3])==2 and abs(row[3][1][0]-row[3][0][0]-.4)<.01, (asked,row)
    v=run(edit(v,settings={"captions":"Sing-along"})); assert len(asked)==1, "a recording is listened to once"
    dub.listen=lambda *a: ("en",[("Nonsense",.1,.3)]); v=api("POST","/film",{"synopsis":"x","settings":{"fmt":"Custom","cw":64,"ch":64,"sfx":False,"captions":"Pop"}}); v=run(v); assert len(film.load(v["fid"])["said"][0])==3
    def broken(*a): raise RuntimeError("no whisper")
    dub.listen=broken; v=api("POST","/film",{"synopsis":"x","settings":{"fmt":"Custom","cw":64,"ch":64,"sfx":False,"captions":"Pop"}}); assert run(v)["status"]=="done", "a film without exact times is better than none"

if __name__ == "__main__":
    test_align(); test_mend(); test_drawn(); test_zones(); test_own(); test_spoken(); shutil.rmtree(TMP,ignore_errors=True); print("captions self-check OK")
