"""Self-check for the Edit room: own clips and photos, put together without any model. Run: python test_edit.py"""
from test_film import *

def picture(name, colour, size="1920x1080"): return media(name,"-f","lavfi","-i",f"color={colour}:s={size}:d=1","-frames:v","1")
def video(name, sec, size, *more): return media(name,"-f","lavfi","-i",f"testsrc=s={size}:r=30:d={sec},noise=alls=60",*more,"-pix_fmt","yuv420p")
def pixel(name, at): f=TMP/"pixel.png"; P.frame_at(OUT/name,at,f); import cv2; im=cv2.imread(str(f)); return [int(x) for x in im[im.shape[0]//2,im.shape[1]//2]][::-1]
def words(s): return {k:s[k] for k in ("id","visual","motion","seconds","narration","photo","continues","take","enter")}

def test_edit():
    fake_engines(); threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
    for _ in range(50):
        try: api("GET","/films"); break
        except OSError: time.sleep(0.2)
    v=api("POST","/film",{"blank":True,"mode":"edit","settings":{"fmt":"Custom","cw":256,"ch":144}}); at=f"/film/{v['fid']}/upload"
    assert (v["mode"],v["settings"]["music"],v["settings"]["upscale"],v["settings"]["fps"],len(v["scenes"]))==("edit",False,"1080p",30,1), v
    assert api("GET","/options")["glides"]["dolly in"]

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

    # a picture dropped in a film that a writer planned still comes to life
    v=api("POST","/film",{"synopsis":"a robot","settings":{"fmt":"Custom","cw":64,"ch":64}}); v=send(f"/film/{v['fid']}/upload",picture("green.png","green"),at=1)
    assert len(v["scenes"])==4 and v["scenes"][1]["own"] and not v["scenes"][1]["photo"], v
    send(f"/film/{v['fid']}/upload",picture("green.png","green"),404,scene="ffffff",at=1)

if __name__=="__main__":
    try: test_edit(); print("edit self-check OK")
    finally: shutil.rmtree(TMP,ignore_errors=True)
