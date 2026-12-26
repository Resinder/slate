"""Self-check for the Edit room: own clips and photos, put together without any model. Run: python test_edit.py"""
from test_film import *

def picture(name, colour, size="1920x1080"): return media(name,"-f","lavfi","-i",f"color={colour}:s={size}:d=1","-frames:v","1")
def video(name, sec, size, *more): return media(name,"-f","lavfi","-i",f"testsrc=s={size}:r=30:d={sec},noise=alls=60",*more,"-pix_fmt","yuv420p")
def pixel(name, at, x=.5): f=TMP/"pixel.png"; P.frame_at(OUT/name,at,f); import cv2; im=cv2.imread(str(f)); return [int(x) for x in im[im.shape[0]//2,int(im.shape[1]*x)]][::-1]
def words(s): return {k:s[k] for k in ("id","visual","motion","seconds","narration","photo","continues","take","enter","enter_sec","vol","fit","text","text_at","text_size")}

def test_edit():
    fake_engines(); threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
    for _ in range(50):
        try: api("GET","/films"); break
        except OSError: time.sleep(0.2)
    v=api("POST","/film",{"blank":True,"mode":"edit","settings":{"fmt":"Custom","cw":256,"ch":144}}); at=f"/film/{v['fid']}/upload"
    assert (v["mode"],v["settings"]["music"],v["settings"]["upscale"],v["settings"]["fps"],len(v["scenes"]))==("edit",False,"1080p",30,1), v
    o=api("GET","/options"); assert o["glides"]["dolly in"] and o["max_sounds"] and o["text_sizes"].keys()==set(o["lettering"]), o["text_sizes"]
    assert urllib.request.urlopen(f"http://127.0.0.1:{PORT}/lettering/Elegant.ttf").read(4)==b"\0\1\0\0"  # the quick preview writes with it

    # the first file fills the empty scene, the next ones go where they are dropped
    v=send(at,picture("red.png","red"),at=0); assert len(v["scenes"])==1 and v["scenes"][0]["photo"], v
    v=send(at,video("clip.mp4",3,"1920x1080","-f","lavfi","-i","sine=frequency=500:duration=3")); v=send(at,picture("blue.png","blue"),at=1)
    a,b,c=v["scenes"]; assert (b["photo"],c["photo"],c["takes"][0]["lines"],states(v))==(True,False,1080,["new","new","ok"]), v

    # a photo needs no model: it stands still or the camera moves over it, for any time
    v=edit(v,scenes=[{**words(a),"seconds":1.5},{**words(b),"seconds":.7,"motion":"dolly in"},words(c)]); assert [s["seconds"] for s in v["scenes"]]==[1.5,.7,5] and v["estimate"]<10, v
    v=run(v); assert v["status"]=="done" and not CALLS and v["estimate"]==0, (CALLS,v)
    assert P.ff_size(OUT/v["file"])==(1920,1080) and abs(P.ff_dur(OUT/v["file"])-5.2)<.1, P.ff_dur(OUT/v["file"])
    assert pixel(v["file"],.7)[0]>200 and pixel(v["file"],1.8)[2]>200 and loud(v["file"],2.5,5)>-40>loud(v["file"],0,2)

    # own files keep their detail in a larger film: the fine grain of the original is still there, which a clip of 144 lines cannot have
    lines=lambda f,at: float(subprocess.run([P.FFMPEG,"-ss",str(at),"-i",str(f),"-frames:v","1","-vf","sobel,signalstats,metadata=print:file=-","-f","null","-"],capture_output=True,text=True).stdout.split("YAVG=")[1].split()[0])
    whole=TMP/"scaled.mp4"; P.upscale_video(OUT/v["scenes"][2]["takes"][0]["clip"],whole,1080); assert lines(OUT/v["file"],4)>1.3*lines(whole,2), (lines(OUT/v["file"],4),lines(whole,2))

    # split at the play head: two parts of one clip, without a new render and without a lost or doubled picture
    a,b,c=v["scenes"]; two=[{**words(c),"trims":[[0,c["takes"][0]["sec"]-1]]},{**words(c),"id":"aaaaaa","like":c["id"],"trims":[[1-1/30,0]]}]
    v=edit(v,scenes=[words(a),words(b),*two]); d=v["scenes"][3]; assert states(v)==["ok"]*4 and d["takes"][0]["clip"]==c["takes"][0]["clip"] and d["takes"][0]["trim"]!=v["scenes"][2]["takes"][0]["trim"], v
    long=P.ff_dur(OUT/v["file"]); v=run(v); assert not CALLS and v["status"]=="done" and abs(P.ff_dur(OUT/v["file"])-long)<.02, (long,P.ff_dur(OUT/v["file"]))
    assert film.alike(film.load(v["fid"]))[1]==[False,False,False,True]
    v=edit(v,scenes=[words(s) for s in v["scenes"][:3]]); v=edit(v,scenes=[*map(words,v["scenes"]),{**words(c),"id":"aaaaaa","like":a["id"]}])  # undo and redo: it is still the same scene
    assert v["scenes"][3]["takes"][0]["source"]==c["takes"][0]["source"], v

    # a copy has a voice file of its own, because a new recording takes the old file away
    s=words(v["scenes"][0]); v=edit(v,settings={"narrate":True},scenes=[{**s,"narration":"Look at this."},*map(words,v["scenes"][1:])]); v=run(v,"voice",s["id"]); s=v["scenes"][0]
    v=edit(v,scenes=[*map(words,v["scenes"]),{**words(s),"id":"bbbbbb","like":s["id"]}]); one,two=v["scenes"][0],v["scenes"][-1]
    assert one["line"]["wav"]!=two["line"]["wav"] and two["line"]["fresh"], v
    v=edit(v,scenes=[{**words(one),"narration":"Something else."},*map(words,v["scenes"][1:])]); v=run(v); assert CALLS.count("voice")==1 and (OUT/two["line"]["wav"]).is_file() and v["status"]=="done", CALLS

    # brought to life: the same photo goes to the video model, and undo finds the still take again
    s=v["scenes"][1]; v=edit(v,scenes=[words(x) if x is not s else {**words(x),"photo":False,"seconds":2} for x in v["scenes"]]); assert states(v)[1]=="stale", v
    v=run(v); assert len(clips())==1 and v["status"]=="done", CALLS
    # with fine detail only what has no large original is drawn again
    HAVE.add("detail"); v=edit(v,settings={"detail":True}); CALLS.clear(); v=run(v); assert CALLS.count("large")==1 and v["estimate"]==0 and P.ff_size(OUT/v["file"])==(1920,1080), (CALLS,v["estimate"])

    # in another format nothing fits any more: the film still opens, and is made again from the same files
    v=edit(v,settings={"cw":144,"ch":256}); assert v["estimate"]>0 and v["status"]=="changed" and any(x["fid"]==v["fid"] for x in api("GET","/films")["items"]), v
    v=run(v); assert v["status"]=="done" and P.ff_size(OUT/v["file"])==(1080,1920), v
    real=film.card  # a film that cannot be shown does not hide the others
    def torn(c,*a):
        if c["fid"]==v["fid"]: raise KeyError("x")
        return real(c,*a)
    n=len(api("GET","/films")["items"]); film.card=torn; assert len(api("GET","/films")["items"])==n-1; film.card=real

    # a picture dropped in a film that a writer planned still comes to life
    v=api("POST","/film",{"synopsis":"a robot","settings":{"fmt":"Custom","cw":64,"ch":64}}); v=send(f"/film/{v['fid']}/upload",picture("green.png","green"),at=1)
    assert len(v["scenes"])==4 and v["scenes"][1]["own"] and not v["scenes"][1]["photo"], v
    send(f"/film/{v['fid']}/upload",picture("green.png","green"),404,scene="ffffff",at=1)

def test_studio():
    """Speed, volume, words and frame of a clip, and sounds laid anywhere under the film."""
    v=api("POST","/film",{"blank":True,"mode":"edit","settings":{"fmt":"Custom","cw":256,"ch":144,"upscale":"None"}}); at=f"/film/{v['fid']}/upload"; todo=f"/film/{v['fid']}/render"; CALLS.clear()

    # an upright photo or video is seen whole in a wide film, unless the user wants it to fill the frame
    media("wide.mp4","-f","lavfi","-i","color=white:s=640x360:r=30:d=1","-pix_fmt","yuv420p"); P.ff("-display_rotation","90","-i",TMP/"wide.mp4","-c","copy",TMP/"phone.mp4"); assert P.ff_size(TMP/"phone.mp4")==(360,640)
    v=send(at,picture("tall.png","white","360x640")); v=send(at,(TMP/"phone.mp4").read_bytes()); assert [s["whole"] for s in v["scenes"]]==[True,True], v
    v=edit(v,scenes=[{**words(v["scenes"][0]),"seconds":1},words(v["scenes"][1])]); v=run(v); assert all(min(pixel(v["file"],t))>240>max(pixel(v["file"],t,.02)) for t in (.5,1.5)), v
    a,b=v["scenes"]; v=edit(v,scenes=[{**words(a),"fit":"fill"},words(b)]); assert states(v)==["stale","ok"]; v=run(v,"fit",b["id"],"fill"); v=run(v)
    assert all(min(pixel(v["file"],t,.02))>240 for t in (.5,1.5)) and v["status"]=="done" and not CALLS, v

    # twice as fast: half as long, with its sound and what was trimmed off; the take from before is still there
    v=send(at,video("tone.mp4",4,"256x144","-f","lavfi","-i","sine=frequency=500:duration=4")); c=v["scenes"][2]; long=c["takes"][0]["sec"]
    v=edit(v,scenes=[words(a),words(b),{**words(c),"trims":[[1,0]]}]); v=run(v,"speed",c["id"],"2"); c=v["scenes"][2]; t=c["takes"][1]
    assert (c["take"],t["speed"])==(1,2) and abs(t["sec"]-long/2)<.05 and abs(P.ff_dur(OUT/t["sound"])-2)<.05 and abs(t["trim"][0]-.5)<.02 and v["status"]=="changed", v
    v=run(v,"speed",c["id"],"1"); assert v["scenes"][2]["take"]==0 and len(v["scenes"][2]["takes"])==2, v
    v=run(v,"speed",c["id"],"0.25"); assert abs(P.ff_dur(OUT/v["scenes"][2]["takes"][2]["sound"])-16)<.1; v=run(v,"speed",c["id"],"2")
    for what,text in (("speed","0"),("speed","nan"),("speed","9"),("fit","x")): api("POST",todo,{"what":what,"scene":c["id"],"text":text},400)
    api("POST",todo,{"what":"speed","scene":a["id"],"text":"2"},400)

    # how loud a clip is, and words on it
    v=run(v); before=loud(v["file"],2.2,3); s=[words(x) for x in v["scenes"]]; v=edit(v,scenes=[*s[:2],{**s[2],"vol":0}]); assert v["status"]=="changed"; v=run(v); assert before>-40>loud(v["file"],2.2,3), before
    dark=lambda x: {**words(x),"text":"MM MM","text_at":"middle","text_size":"large"}; one=words(v["scenes"][0]); v=edit(v,settings={"lettering":"Heavy"},scenes=[one,dark(v["scenes"][1]),words(v["scenes"][2])]); f=v["file"]; assert v["status"]=="changed"; v=run(v)
    grey=lambda f,at: float(subprocess.run([P.FFMPEG,"-ss",str(at),"-i",str(OUT/f),"-frames:v","1","-vf","sobel,signalstats,metadata=print:file=-","-f","null","-"],capture_output=True,text=True).stdout.split("YAVG=")[1].split()[0])
    assert grey(v["file"],1.5)>grey(v["file"],.5)+2 and max(abs(a-b) for a,b in zip(film.load(v["fid"])["words"][0],[v["scenes"][0]["takes"][-1]["sec"],v["scenes"][1]["takes"][-1]["sec"]-1/30]))<.01, (grey(v["file"],1.5),grey(v["file"],.5),film.load(v["fid"])["words"])

    # a sound lies anywhere under the film; it can be cut, moved, made louder, taken away and brought back
    beep=media("beep.wav","-f","lavfi","-i","sine=frequency=800:duration=2"); v=send(at,beep,use="sound",at=1.5); [x]=v["sounds"]; assert (x["name"],x["at"],x["len"],x["vol"],x["talk"])==("mine",1.5,2,100,False), x
    v=run(v); assert loud(v["file"],1.6,2.9)>-40>loud(v["file"],0,1.4), v["sounds"]
    v=edit(v,sounds=[{**x,"at":0,"len":.5,"wav":"other.wav"},{"id":"abcdef","like":x["id"],"at":2,"from":.5,"len":9,"talk":True,"fade":True}]); p,q=v["sounds"]; assert (p["wav"],q["wav"],q["from"],q["len"],q["fade"])==(x["wav"],x["wav"],.5,1.5,True) and v["status"]=="changed", v["sounds"]
    v=run(v); assert loud(v["file"],0,.5)>-40>loud(v["file"],.6,1.9) and loud(v["file"],2.3,2.9)>-40 and v["status"]=="done"
    v=edit(v,sounds=[]); v=edit(v,sounds=[p]); assert v["sounds"]==[p] and v["fid"]; v=edit(v,sounds=[{**p,"vol":0}]); v=run(v); assert loud(v["file"],0,.5)<-40 and not CALLS, CALLS
    send(at,picture("no.png","red"),400,use="sound",at=0)

    # it lasts longer than its file, comes and goes slowly, plays slower, and undo knows the way back
    v=edit(v,sounds=[{**p,"at":0,"from":0,"len":2,"vol":100}]); url=f"/film/{v['fid']}/sound/{p['id']}"; w=api("POST",url,{"upto":2.8}); [x]=w["sounds"]; assert x["len"]==2.8 and x["base"]["wav"]==p["wav"]!=x["wav"] and 0<w["seam"]<2 and abs(P.ff_dur(OUT/x["wav"])-2.8)<.01, w
    w=run(w); assert loud(w["file"],2.2,2.7)>-40 and w["status"]=="done"; w=edit(w,sounds=[{**x,"fade_in":1.5,"fade_out":0}]); assert w["status"]=="changed" and w["sounds"][0]["fade_in"]==1.5, w["sounds"]
    w=run(w); assert loud(w["file"],0,.3)<loud(w["file"],1.6,2.7)-6, (loud(w["file"],0,.3),loud(w["file"],1.6,2.7))
    old=edit(w,sounds=[{**w["sounds"][0],"fade_in":None,"fade_out":None}]); assert "fade_in" not in old["sounds"][0], old["sounds"]; w=edit(old,sounds=[{**x,"fade_in":1.5,"fade_out":0}])  # undo
    w=api("POST",url,{"speed":.8}); assert (w["sounds"][0]["speed"],w["sounds"][0]["len"])==(.8,2.8), w["sounds"]; w=api("POST",url,{"speed":1}); assert w["sounds"][0]["len"]==2.8
    v=edit(w,sounds=[{**p,"id":"abcde1","like":p["id"],"at":0,"from":0,"len":1}]); v=api("POST",f"/film/{v['fid']}/sound/abcde1",{"speed":1.25}); assert abs(v["sounds"][0]["len"]-.8)<.01, v["sounds"]
    api("POST",f"/film/{v['fid']}/sound/ffffff",{"upto":3},404); api("POST",url,{"upto":-1},400)

    # the picture under the play head stands still for a moment: exactly that picture, at the size of the user's own video
    v=api("POST","/film",{"blank":True,"mode":"edit","settings":{"fmt":"Custom","cw":256,"ch":144,"upscale":"None"}}); at=f"/film/{v['fid']}/upload"
    v=send(at,media("steps.mp4","-f","lavfi","-i","color=black:s=640x360:r=30:d=2,geq=lum='16+3*N':cb=128:cr=128","-pix_fmt","yuv420p","-crf","1")); a=v["scenes"][0]; grey=lambda f,t=0: pixel(f,t)[0]; level=lambda n: 3*n*255/219
    for n in (0,1,31,59):
        w=send(at,None,of=a["id"],frame=n/30+.01,at=1); [x]=[s for s in w["scenes"] if s["id"] not in [y["id"] for y in v["scenes"]]]; v=w; f=film.load(v["fid"])["scenes"][1]
        assert (x["photo"],x["seconds"],w["scenes"][1]["id"])==(True,2,x["id"]) and P.ff_size(OUT/f["image"])==(640,360) and abs(grey(f["image"])-level(n))<2,(n,grey(f["image"]),level(n))
    v=run(edit(v,scenes=[words(a)])); v=run(v,"speed",a["id"],"2"); v=send(at,None,of=a["id"],frame=.5,at=1); f=film.load(v["fid"])["scenes"][1]; assert abs(grey(f["image"])-level(30))<5,(grey(f["image"]),level(30))
    a,b=v["scenes"]; v=edit(v,scenes=[words(b),{**words(a),"enter":"dissolve"}]); v=send(at,None,of=a["id"],frame=0,at=1); assert [s["enter"] for s in v["scenes"]]==["","dissolve",""]  # before the clip: what it starts with is where the still picture starts
    v=run(v); assert v["status"]=="done" and not CALLS, v
    send(at,None,404,of="nobody",at=0); send(at,None,422,at=0); send(at,None,422,of=a["id"],use="music"); send(at,None,400,of=a["id"],frame="nan")

    # a transition takes as long as the user wants; the clip before it is heard on under it, and the film stays as long as it was
    v=api("POST","/film",{"blank":True,"mode":"edit","settings":{"fmt":"Custom","cw":256,"ch":144,"upscale":"None"}}); at=f"/film/{v['fid']}/upload"
    v=send(at,video("tone.mp4",4,"256x144","-f","lavfi","-i","sine=frequency=500:duration=4")); v=send(at,picture("blue.png","blue")); a,b=map(words,v["scenes"]); assert b["enter_sec"]==.6
    a["trims"]=[[0,2]]; b["seconds"]=2; v=run(edit(v,scenes=[a,{**b,"enter":"dissolve"}])); assert loud(v["file"],2,2.3)>-40>loud(v["file"],2.7,3.9), v
    assert "enter_sec" not in film.load(v["fid"])["built"][-1]
    for sec,kept in ((99,3),(.01,.2),(1.234,1.23)): v=edit(v,scenes=[a,{**b,"enter":"dissolve","enter_sec":sec}]); assert v["scenes"][1]["enter_sec"]==kept and v["status"]=="changed", v
    v=run(v); assert abs(P.ff_dur(OUT/v["file"])-4)<.1 and loud(v["file"],2.6,2.9)>-40>loud(v["file"],3.3,3.9) and not CALLS, P.ff_dur(OUT/v["file"])
    v=edit(v,scenes=[a,{**b,"enter":"","enter_sec":2}]); v=run(v); assert loud(v["file"],2.1,3.9)<-40; v=edit(v,scenes=[a,b]); assert v["status"]=="done", "the length of no transition changes nothing"

if __name__=="__main__":
    try: test_edit(); test_studio(); print("edit self-check OK")
    finally: shutil.rmtree(TMP,ignore_errors=True)
