"""Self-check for the disk through the HTTP API, with the fake engines of test_film.py: a render that would not fit, and the takes that a film does not show. Run: python test_space.py [room] [unused] [scenes]"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_film import *
from web import jobs

HERE=lambda fid: {f.name for f in OUT.glob(f"{fid}*")}
def start():
    fake_engines(); stills.MP=0
    threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
    for _ in range(50):
        try: api("GET","/films"); break
        except OSError: time.sleep(0.2)
def small(**more): return api("POST","/film",{"synopsis":"x","settings":{"fmt":"Custom","cw":64,"ch":64,"qc_check":False,"music":False,"narrate":False,**more}})

def test_room():
    v=small(); fid=v["fid"]; ctx=film.load(fid); st=ctx["settings"]; n=film.need(ctx); assert n>0
    st.update(cw=1280,ch=720); hd=film.need(ctx); st["upscale"]="4K"; big=film.need(ctx); assert n<hd<big and 3e7<hd<3e9, (n,hd,big)
    st["qc_check"]=st["autofix"]=True; assert film.need(ctx)>big  # a weak scene is made again
    before=HERE(fid); real=shutil.disk_usage; shutil.disk_usage=lambda p: type("D",(),{"free":1e9})
    try:
        for what in ("film","take"): api("POST",f"/film/{fid}/render",{"what":what,"scene":v["scenes"][0]["id"]},507)
        assert HERE(fid)==before and api("GET",f"/film/{fid}")["status"]=="draft"; api("POST",f"/film/{fid}/render",{"what":"stills"}); wait(fid)  # pictures are small
    finally: shutil.disk_usage=real
    v=run(v); assert v["status"]=="done"; ctx=film.load(fid)
    for s in ctx["scenes"]: s["seconds"]=s["takes"][0]["sec"]
    rest=film.need(ctx); assert rest<film.need(ctx,[ctx["scenes"][0]["id"]])<film.need(ctx,[s["id"] for s in ctx["scenes"]])  # what is there is not made again

def test_unused():
    v=small(); fid=v["fid"]; at=f"/film/{fid}/unused"; video=media("own.mp4","-f","lavfi","-i","testsrc=s=128x72:d=2","-f","lavfi","-i","sine=d=2","-shortest")
    s=v["scenes"]; v=send(f"/film/{fid}/upload",video,use="picture",scene=s[2]["id"]); a,b,c=(x["id"] for x in s); v=run(v); assert api("GET",at)=={"takes":0,"own":0,"size":0}
    ctx=film.load(fid)
    for i,n,k in ((0,1,1),(0,2,1),(1,1,1)):  # more takes, as renders would have left them; k: the one in the film
        x=ctx["scenes"][i]; t=x["takes"][0]; new={**t,**{y:f"{fid}_{x['id']}_t{n}{e}" for y,e in (("clip",".mp4"),("thumb",".jpg"))}}; [shutil.copy(OUT/t[y],OUT/new[y]) for y in ("clip","thumb")]; x["takes"].append(new); x["take"]=k
    film.save(ctx); v=run(api("GET",f"/film/{fid}")); assert v["status"]=="done" and [len(x["takes"]) for x in v["scenes"]]==[3,2,1], v
    clip=lambda v,i,n=None: (t:=v["scenes"][i])["takes"][t["take"] if n is None else n]["clip"]
    # larger clips: of a take that is not in the film, and of one that is, but in a size that the film does not have now
    big=[f"{x[:-4]}_{size}.mp4" for x,size in ((clip(v,0,0),"large"),(clip(v,0),"large"),(clip(v,0),"1080"))]; [(OUT/n).write_bytes(b"x"*1000) for n in big]
    shown=v["file"]; now=[clip(v,i) for i in range(3)]
    old=[clip(v,0,0),clip(v,0,2),clip(v,1,0)]; was=api("POST",f"/film/{fid}/render",{"what":"image","scene":b})["was"]; wait(fid); v=api("GET",f"/film/{fid}")
    x=api("GET",at); all_=HERE(fid); assert x["takes"]==3 and x["size"]>3000 and {*old,*big}<=all_
    jobs.JOBS[fid]={"status":"running","step":"","kind":"film"}
    try: api("DELETE",at,fail=409); assert HERE(fid)==all_
    finally: del jobs.JOBS[fid]
    v=api("DELETE",at); left=HERE(fid); assert v["freed"]==x["size"] and not {*old,*big}&left and {shown,*now}<=left and api("GET",at)=={"takes":0,"own":0,"size":0}, (v["freed"],x,left)
    kept=[t[k] for y in v["scenes"] for t in y["takes"] for k in ("clip","thumb","image","source","sound") if t.get(k)]+[y["image"] for y in v["scenes"] if y["image"]]; assert {*kept}<=left and v["scenes"][2]["takes"][0]["source"] in kept and [clip(v,i) for i in range(3)]==now and v["file"]==shown and all(len(y["takes"])==1 for y in v["scenes"]), {*kept}-left
    api("POST",f"/film/{fid}/back",{"to":was},410)  # undo would ask for takes that are gone
    # a new take never gets the name of one that was deleted, nor of the one in the film
    v=run(v,"animate",a); assert clip(v,0) not in {*old,*now} and {*now}<=HERE(fid), clip(v,0); assert film.number(film.load(fid)["scenes"][0])==4

def test_scenes():
    """Scenes that were taken out, larger clips that the film is made from, and two scenes with one clip."""
    v=small(); fid=v["fid"]; at=f"/film/{fid}/unused"; video=media("own2.mp4","-f","lavfi","-i","testsrc=s=128x72:d=2")
    s=v["scenes"]; v=run(send(f"/film/{fid}/upload",video,use="picture",scene=s[2]["id"])); s=v["scenes"]; gone=s[1]["takes"][0]
    v=edit(v,scenes=[s[0],s[2]],settings={"upscale":"1080p"}); ctx=film.load(fid); tall=[film.large(ctx,film.take(ctx,x)) for x in ctx["scenes"]]; assert film.lines(ctx)==1080
    for f in tall: f.write_bytes(b"x")
    other=OUT/tall[0].name.replace("_1080","_large"); other.write_bytes(b"x"); assert (OUT/gone["clip"]).is_file() and api("GET",at)["takes"]==1
    v=api("DELETE",at); assert not any((OUT/n).exists() for n in (gone["clip"],gone["thumb"],other.name)) and all(f.is_file() for f in tall) and all((OUT/t[k]).is_file() for y in v["scenes"] for t in y["takes"] for k in ("clip","thumb")), HERE(fid)
    x=api("POST",f"/film/{fid}/copy",{}); at2=f"/film/{x['fid']}/unused"; x=edit(x,scenes=x["scenes"][:1]); assert api("GET",at2)["own"]==1; api("DELETE",at2); assert not any(n.endswith("_source") for n in HERE(x["fid"])) and any(n.endswith("_source") for n in HERE(fid))  # a video of the user's goes with its scene, and only in this film
    # two parts of one clip show the same file: it stays for the one that still shows it
    s=v["scenes"]; v=edit(v,scenes=[s[0],{**s[0],"id":"abcdef","like":s[0]["id"]},s[1]],settings={"upscale":"None"}); both=v["scenes"][1]["takes"][0]["clip"]; assert both==v["scenes"][0]["takes"][0]["clip"]
    ctx=film.load(fid); x=ctx["scenes"][0]; f=OUT/f"{fid}_{x['id']}_t9.mp4"; shutil.copy(OUT/both,f); x["takes"].append({**x["takes"][0],"clip":f.name}); x["take"]=1; said=OUT/f"{fid}_{x['id']}_voice.wav"; said.write_bytes(b"x"); x["voices"]=[{"key":["Hi","en",""],"wav":said.name,"sec":1}]; film.save(ctx)  # voices: earlier versions of a line, which the page still offers
    assert api("GET",at)["takes"]==1; v=api("DELETE",at); assert said.is_file() and (OUT/both).is_file() and f.is_file() and [y["takes"][0]["clip"] for y in v["scenes"][:2]]==[f.name,both] and film.number(film.load(fid)["scenes"][0])==10

if __name__ == "__main__":
    try: start(); [globals()["test_"+n]() for n in sys.argv[1:] or ("room","unused","scenes")]
    except BaseException:
        import traceback; traceback.print_exc(); sys.stderr.flush(); os._exit(1)
    print("ok: room on the disk",flush=True); P.STOP.set(); shutil.rmtree(TMP,ignore_errors=True); os._exit(0)
