"""Self-check for dubbing, with the fake engines of test_film.py: who speaks, what is heard and the translation are made up, the sound is real. Run: python test_dub.py"""
import sys, os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from test_film import *
import numpy as np, dub
RATE=dub.RATE; WHO=[(1.0,3.6,0),(4.2,6.9,1),(7.1,10.0,0)]; SAID=[("Good",1.4),("morning",2.2),("to",2.5),("you.",3.5),("Is",4.6),("it",5.0),("late?",6.7),("Nearly",7.8),("noon.",9.8)]
GO=threading.Event(); GO.set(); MIXES=[]; WRITER=[]; DOWN=[]

def test_words():
    raw=lambda *t: [(x if isinstance(x,str) else x.decode("latin-1"),i+1.0) for i,x in enumerate(t)]
    assert dub.words(raw(" G",b"\xc3",b"\xbc","n"," ayd",b"\xc4\xb1n."),"tr")==[("Gün",0,4.0),("aydın.",4.0,6.0)]   # a letter may come in two tokens
    assert dub.words(raw(b"\xe6\x97",b"\xa5",b"\xe6\x9c\xac"),"ja")==[("日",0,2.0),("本",2.0,3.0)] and dub.words([],"en")==[]
def test_lines():
    heard=[(w,([0]+[e for _,e in SAID])[i],e) for i,(w,e) in enumerate(SAID)]
    assert dub.lines(heard,WHO)==[(0,1.0,3.6,"Good morning to you."),(1,4.2,6.9,"Is it late?"),(0,7.1,10.0,"Nearly noon.")]
    assert dub.lines(heard+[("Thanks",20,21)],WHO)==dub.lines(heard,WHO) and dub.lines(heard,[])==[]      # words where nobody speaks are made up
    assert [l[3] for l in dub.lines([("One",0,1),("two.",1,2.6),("Three",2.6,4),("four.",4,5.5)],[(0,5.5,0)])]==["One two.","Three four."]
    assert [l[3] for l in dub.lines([("No.",0,1),("Three",1,3),("four.",3,4.5)],[(0,4.5,0)])]==["No. Three four."]   # one word alone is hard to say
    d={"to":"en","seconds":12,"lines":[{"start":1,"end":3},{"start":5,"end":6},{"start":5.5,"end":7}]}; assert [round(dub.room(d,l),2) for l in d["lines"]]==[3.88,1,6.38]

def fakes():
    fake_engines(); HAVE.update({"dub","speech"}); engines.comfy_python=lambda: Path("python")
    def separate(src,out,tell):  # the voices are what is on the left side only: see video()
        x=np.fromfile(src,np.float32).reshape(-1,2); v=x-x[:,1:]; v.tofile(out); tell(.5)
    def speakers(wav,people,tell):
        while not GO.is_set(): P.check_stop(); time.sleep(.02)
        return WHO
    def writer(lines,lang,shorter=False):
        WRITER.append((lang,shorter,lines))
        if DOWN: raise RuntimeError("The writer did not answer.")
        return [(t[:max(4,n)] if shorter else "x"*min(20,n)) for _,t,n in lines]
    dub.separate=separate; dub.speakers=speakers; dub.listen=lambda wav,lang,tell: (lang or "en",[(w,([0]+[e for _,e in SAID])[i],e) for i,(w,e) in enumerate(SAID)]); planner.dub=writer
    lay=dub.lay
    def spy(d,sound,mix): lay(d,sound,mix); MIXES.append((sound[0].copy(),sound[1].copy(),np.fromfile(mix,np.float32).reshape(-1,2)))
    dub.lay=spy
def video():
    """12 seconds: a hum on both sides, and on the left a voice where WHO says so."""
    talk="+".join(f"between(t,{a},{b})" for a,b,_ in WHO)
    return media("talk.mov","-f","lavfi","-i","testsrc=s=64x64:d=12:r=12","-f","lavfi","-i",f"aevalsrc='.05*sin(1200*t)+.2*sin(3000*t)*({talk})|.05*sin(1200*t)':d=12:s={RATE}","-c:v","libx264","-pix_fmt","yuv420p","-c:a","pcm_s16le")
def done(did, ok=True):
    for _ in range(600):
        v=api("GET",f"/dub/{did}")
        if v["step"] is None: assert bool(v["error"])!=ok,v; return v
        time.sleep(.05)
    raise AssertionError("the dub hangs")
def make(v, ok=True, **body): LIKE.clear(); ASKED.clear(); WRITER.clear(); api("POST",f"/dub/{v['id']}/make",body); return done(v["id"],ok)
def parts(did): return sorted(f.name[13:] for f in OUT.glob(did+"*"))
def rows(v): return [(l["who"],l["start"],l["end"],l["text"]) for l in v["lines"]]

def test_dub():
    clip=video(); fakes(); threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
    for _ in range(50):
        try: api("GET","/dubs"); break
        except OSError: time.sleep(.2)
    # what cannot be done is refused before any work
    ok={"to":"tr","sure":"true"}
    for bad in ({"to":"tr"},{**ok,"sure":"false"},{**ok,"to":"xx"},{**ok,"lang":"xx"}): send("/dub",clip,400,**bad)
    send("/dub",clip,422,**ok,people=99); send("/dub",b"no video",400,**ok); send("/dub",media("still.mp4","-f","lavfi","-i","testsrc=s=64x64:d=1"),400,**ok)
    for need in ("dub","speech"): HAVE.discard(need); send("/dub",clip,400,**ok); HAVE.add(need)
    api("GET","/dub/000000000000",fail=404); api("GET","/dub/..%5Csecret",fail=404); assert not api("GET","/dubs")["items"] and not list(OUT.glob("*_source*"))

    # listening: the lines with speakers and times, translated with the room each has. Nobody can change them meanwhile
    GO.clear(); v=send("/dub",clip,**ok); did=v["id"]; assert v["step"] is not None and v["title"]=="mine" and not v["lines"],v
    api("POST",f"/dub/{did}",{"names":{}},409); api("POST",f"/dub/{did}/make",{},409); GO.set(); v=done(did)
    assert rows(v)==[("s1",1.0,3.6,"Good morning to you."),("s2",4.2,6.9,"Is it late?"),("s1",7.1,10.0,"Nearly noon.")] and v["lang"]=="en" and not v["ready"] and v["file"] is None,v
    lang,shorter,asked=WRITER[0]; assert lang==config.LANG_NAMES["tr"] and not shorter and [a[2] for a in asked]==[43,39,48],asked
    assert parts(did)==["dub.json","source.mp4","voices.flac"],parts(did)

    # the video: each line in the voice of its speaker. Outside the lines every sample is the original's; in them the old voice is gone and the hum stays
    v=make(v); assert v["ready"] and len(LIKE)==3 and LIKE[0]==LIKE[2]!=LIKE[1] and all(l["fresh"] for l in v["lines"]) and v["speakers"][0]["sample"]==LIKE[0],(v,LIKE)
    voice,old,new=MIXES[-1]; quiet=np.ones(len(old),bool)
    for l in v["lines"]: quiet[int((l["start"]-.1)*RATE):int((l["end"]+.6)*RATE)]=False
    assert quiet.sum()>2*RATE and (new[quiet]==old[quiet]).all()
    at=int(2.6*RATE); assert abs(new[at:at+RATE//2]-(old-voice)[at:at+RATE//2]).max()<1e-3 and abs(voice[at:at+RATE//2]).max()>.15   # 20 letters are said in 1.3 seconds: then only the hum
    a,b=(dub.rms(x[int(1.2*RATE):int(2.1*RATE)]) for x in (voice[:,0],(new-old+voice)[:,0])); assert .7<b/a<1.4 and dub.rms((new-old+voice)[int(1.2*RATE):int(2.1*RATE),1])<1e-3,(a,b)  # as loud as before, from the same side
    f=v["file"]; assert f==did+".mp4" and abs(P.ff_dur(OUT/f)-12)<.1; mine=[x for x in api("GET","/gallery")["items"] if x["id"].startswith(did)]; assert len(mine)==1 and mine[0]["title"]==f"mine ({config.LANG_NAMES['tr']})",mine
    v=make(v); assert not LIKE and not WRITER and v["ready"]      # nothing changed: nothing is said again

    # the user's corrections
    s=v["lines"]; e=lambda fail=None,**x: api("POST",f"/dub/{did}",x,fail); one=lambda i,**x: {"lines":[{"id":s[i]["id"],**x}]}
    for bad in ({"start":3.7},{"end":99},{"start":-1},{"who":"s9"},{"start":"x"}): e(400,**one(0,**bad))
    e(400,lines=[{"id":"zzzzzz"}]); assert rows(api("GET",f"/dub/{did}"))==rows(v)
    v=e(names={"s1":" Ayşe ","s2":""}); assert [x["name"] for x in v["speakers"]]==["Ayşe","Speaker 2"] and v["ready"],v
    v=e(**one(1,text="Is it <b>late</b>?")); assert v["ready"] and v["lines"][1]["text"]=="Is it <b>late</b>?"
    v=e(**one(1,said="Geç mi?")); assert not v["ready"] and [l["fresh"] for l in v["lines"]]==[True,False,True] and v["file"]; v=make(v); assert ASKED[0][0]=="Geç mi?" and len(LIKE)==1 and v["ready"]
    old=v["lines"][0]["wav"]; v=make(v,what="say",line=s[0]["id"]); assert len(LIKE)==1 and v["lines"][0]["wav"]!=old and not (OUT/old).exists() and not v["ready"]
    v=make(v,what="translate",line=s[1]["id"]); assert v["lines"][1]["said"]=="x"*20 and len(WRITER[0][2])==1 and not v["lines"][1]["own"]
    v=e(**one(2,who="s2")); assert [x["sample"] for x in v["speakers"]]==[None,None]; v=make(v); assert v["ready"] and LIKE==[v["speakers"][1]["sample"]]*2
    v=e(**one(1,said="")); v=make(v); voice,old,new=MIXES[-1]; a,b=int(4.2*RATE),int(6.9*RATE); assert v["ready"] and not LIKE and (new[a:b]==old[a:b]).all()   # without a translation the original voice stays
    api("POST",f"/dub/{did}/make",{"what":"say","line":s[1]["id"]},400); api("POST",f"/dub/{did}/make",{"what":"dance"},400)

    # too long: the writer's words are shortened; the user's own are spoken faster, and the line says when that is not enough
    d=dub.load(did); d["lines"][0]["said"]="y"*90; dub.save(d); v=e(**one(1,said="z"*90)); v=make(v); a,b=v["lines"][:2]
    assert [w[1] for w in WRITER][:1]==[True] and all(len(w[2])==1 for w in WRITER) and len(a["said"])<60 and a["sec"]/3.08<=dub.FAST+.05 and b["said"]=="z"*90 and "too long" in b["note"] and v["ready"],(WRITER,v["lines"])
    assert abs(P.ff_dur(OUT/v["file"])-12)<.1

    # the writer does not answer: what was heard is kept
    DOWN.append(1); v=make(v,False,what="listen",to="de",people=2); assert v["error"]=="The writer did not answer." and len(v["lines"])==3 and not v["lines"][0]["said"] and v["to"]=="de",v
    api("POST",f"/dub/{did}/make",{"what":"all"},400); DOWN.clear(); v=make(v,what="translate"); assert all(l["said"] for l in v["lines"]) and WRITER[0][0]==config.LANG_NAMES["de"]
    # the same language: the words as they are
    v=make(v,what="translate",to="en"); assert not WRITER and [l["said"] for l in v["lines"]]==[l["text"] for l in v["lines"]]

    # a recording of a browser does not say how long it is
    live=media("live.webm","-i",TMP/"talk.mov","-c:v","libvpx","-c:a","libopus","-live","1"); w=send("/dub",live,**ok); assert 11.9<w["seconds"]<12.1 and len(done(w["id"])["lines"])==3 and api("DELETE",f"/item/{w['id']}")["ok"] and not parts(w["id"]),w
    try: P.ff_dur(TMP/"live.webm"); assert False
    except ValueError: pass

    # stopped, and deleted: nothing stays behind
    GO.clear(); w=send("/dub",clip,**ok); assert [x["id"] for x in api("GET","/dubs")["items"]]==[w["id"],did]; api("POST",f"/cancel/{w['id']}",{}); w=done(w["id"]); GO.set(); assert parts(w["id"])==["dub.json","source.mp4","voices.flac"] and not w["lines"],w
    for i in (did,w["id"]): assert api("DELETE",f"/item/{i}")["ok"] and not parts(i)
    assert not api("GET","/dubs")["items"]

def test_writer():
    """The writer answers in more than one shape."""
    said=[]; planner._llm_chat=lambda m,as_json: said.append(m[1]["content"]) or ANSWERS.pop(0); ask=lambda: REAL([("s1","Good morning.",20),("s2","Yes.",9)],"Turkish")
    ANSWERS=['{"0":"Günaydın.","1":{"speaker":"s2","text":"Evet."}}']; assert ask()==["Günaydın.","Evet."] and '"most_letters": 9' in said[0]
    ANSWERS=['{"0":"Günaydın."}','{"0":" Günaydın.\\n","1":"Evet."}']; assert ask()==["Günaydın.","Evet."]
    ANSWERS=['no','{"0":"","1":"Evet."}']
    try: ask(); assert False
    except RuntimeError as e: assert "Ollama" in str(e)

REAL=planner.dub
if __name__ == "__main__":
    test_words(); test_lines(); test_writer(); test_dub(); shutil.rmtree(TMP,ignore_errors=True); print("dub self-check OK")
