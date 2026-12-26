"""Self-check for series through the HTTP API, with the fake engines of test_film.py. Run: python test_series.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_film import *
import io, re, urllib.parse
import backup, filmfile, library, planner, presets, projects, series
from fastapi import UploadFile
from web import serials

def nobody(*a,**k): raise OSError("no writer")  # also where a real one runs
def test_series():
    config.DATA=TMP/"data"; fake_engines(); planner._llm_chat=nobody; one=lambda n="Ferry / 1": api("GET","/series/one?name="+urllib.parse.quote(n,safe="")); names=lambda: api("GET","/series")["names"]
    threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
    for _ in range(50):
        try: assert names()==[]; break
        except OSError: time.sleep(0.2)
    small={"fmt":"Custom","cw":64,"ch":64,"sfx":False,"music":False,"musicstyle":"jazz"}; N="Ferry / 1"
    def person(ctx,name,**more): c={**film.new_member(name=name,look="a woman"),"image":film.keep_picture(ctx,"x",pic),**more}; ctx["cast"].append(c); return c
    pic=TMP/"p.png"; pic.write_bytes(media("p.png","-f","lavfi","-i","color=red:s=64x64","-frames:v","1"))

    # the first episode: nobody was saved by hand
    v=api("POST","/film",{"synopsis":"a robot","settings":small}); fid=v["fid"]; ctx=film.load(fid); ada=person(ctx,"Ada"); ctx["scenes"][0]["cast"].append(ada["id"]); ctx["scenes"][-1]["cast"].append(ada["id"])
    song=OUT/f"{fid}_song0.wav"; song.write_bytes(media("s.wav","-f","lavfi","-i","sine=d=2")); ctx["song"]={"wav":song.name,"name":"Theme","sec":2}; film.save(ctx)
    api("POST","/series",{"name":N},404); api("POST","/projects",{"ids":[fid],"name":N}); presets.from_film(ctx,N); mine=presets.read()[0]
    s=api("POST","/series",{"name":N}); eid=next(e["id"] for e in library.entries() if e["name"]=="Ada"); assert [c["id"] for c in s["cast"]].count(eid)==1 and s["episodes"]==[fid] and s["theme"]["name"]=="Theme" and names()==[N] and s["speaks"]=={"lang":"en","dialogue":False},s
    assert mine in presets.read() and len(presets.read())==2 and s["preset"]!=mine["id"]; n=len(library.entries()); assert api("POST","/series",{"name":N})==s and len(library.entries())==n

    # her hair is cut in the last scene: the next episode starts like that, says so in every scene that shows her, and has the theme
    cut=library.put(eid,looks=[{"id":"cut1","name":"Short hair","words":"short hair","file":pic}])["looks"][0]["id"]
    ctx=film.load(fid); ada=next(c for c in ctx["cast"] if c["saved"]==eid); library.looks_to_film(ctx,ada["id"]); ctx["scenes"][-1]["wears"]={ada["id"]:cut}; film.save(ctx); assert [c["look"] for c in one()["cast"] if c["id"]==eid]==[cut]
    planner.plan_film,old=lambda *a,**k: planner.normalize_plan({"scenes":[{"visual":"Ada walks","cast":["Ada"]},{"visual":"A boat"}],"cast":[{"name":"Ada","kind":"person","look":"a woman"}]}),planner.plan_film
    make=lambda fail=None,**b: api("POST","/film",{"synopsis":"on","settings":small,"cast":[eid],"series":N,"looks":{eid:cut},**b},fail)
    w=make(); c=next(c for c in w["cast"] if c["saved"]==eid); assert [x["wears"] for x in w["scenes"]]==[{c["id"]:cut},{}] and w["song"]=="Theme" and one()["episodes"]==[fid,w["fid"]] and projects.all_()[w["fid"]]==N,([(x["cast"],x["wears"]) for x in w["scenes"]],w["cast"],w["song"],one())
    make(404,series="nobody"); make(looks={eid:"gone"},series=N)

    # the story so far: told once, told again when the episode changed, never over the user's words
    asked=[]; talk=planner._llm_chat; planner._llm_chat=lambda m,**k: (asked.append(m[1]["content"]),json.dumps({"text":f"Told {len(asked)}."}))[1]; tell=lambda: series.tell(N); text=lambda i=0: one()["told"][i]["text"]
    assert [x["fresh"] for x in one()["told"]][0] is False; tell(); assert text()=="Told 1." and all(x["fresh"] for x in one()["told"]) and "in English" in asked[0]; n=len(asked); tell(); assert len(asked)==n
    ctx=film.load(fid); ctx["scenes"][0]["visual"]="Ada burns the letter"; film.save(ctx); assert not one()["told"][0]["fresh"]; tell(); assert len(asked)==n+1 and "burns the letter" in asked[-1]
    say=lambda t,fail=None,f=fid: api("POST","/series/story",{"name":N,"fid":f,"text":t},fail); say(" My words "); ctx["scenes"][0]["visual"]="Something else"; film.save(ctx); tell(); assert text()=="My words" and len(asked)==n+1; say("x",404,"0"*12)
    job=api("POST","/series/tell",{"name":N}); assert re.fullmatch("[0-9a-f]{12}",job["job_id"])
    # the writer of a new episode knows it, and how she looks now; the film's own synopsis does not have it
    got={}; plans=planner.plan_film; planner.plan_film=lambda a,*x,**k: (got.update(asked=a,known=k["known"]),plans())[1]; y=make(); planner.plan_film=plans
    assert "My words" in got["asked"] and "Ada: short hair" in got["asked"] and got["asked"].endswith("What happens in it: on") and "short hair" in got["known"][0]["look"] and y["synopsis"]=="on",got
    assert "short hair" not in library.get(eid)["look"]
    # a flashback: the usual look, and the starting look in the others. Without a starting look nobody is told about one
    two=lambda *a,**k: planner.normalize_plan({"scenes":[{"visual":"Two years ago, Ada","cast":["Ada"]},{"visual":"Ada today","cast":["Ada"]}],"cast":[{"name":"Ada","kind":"person","look":"a woman"}]}); plans,planner.plan_film=planner.plan_film,two; tells=planner._llm_chat
    planner._llm_chat=lambda m,**k: (asked.append(m[1]["content"]),'{"1":"Before (a woman)","":"Short hair (short hair)"}')[1]; z=make(); assert [[*x["wears"].values()] for x in z["scenes"]]==[[],[cut]] and "- Short hair (short hair): how they look now" in "\n".join(asked) and "- Before (a woman): how they looked in earlier times" in asked[-1],z["scenes"]
    x2=make(looks={}); assert [x["wears"] for x in x2["scenes"]]==[{},{}] and "earlier times" not in asked[-1]; planner.plan_film,planner._llm_chat=plans,tells; [api("DELETE","/item/"+f["fid"]) for f in (z,x2)]
    # at most 400 words, the newest whole; pulled together once; a silent writer costs nothing
    api("DELETE","/item/"+y["fid"]); assert one()["told"][-1]["fid"]!=y["fid"]; f2=w["fid"]; say("past "*300); say("new "*200,f=f2); n=len(asked); b=series.before(N); assert len(asked)==n+1 and b.count("new")==200 and "past" not in b and "Told" in b and series.before(N)==b and len(asked)==n+1
    def silent(*a,**k): raise OSError("no writer")
    planner._llm_chat=silent; say("other "*300); b=series.before(N); assert len(b.split())<=400 and "other" in b and "new" in b; ctx=film.load(f2); say("",f=f2); assert series.writers(N,[],{})[0] and api("POST","/series/tell",{"name":N}); planner._llm_chat=talk; say("My words")

    # newer in the library: said, never done by itself; also for somebody who was born in an episode. Left as it is, it is quiet until the next change
    nw=lambda f=fid: api("GET",f"/film/{f}/newer")["items"]; do=lambda take,m,f=fid: api("POST",f"/film/{f}/newer",{"member":m,"take":take}); assert nw()==[] and nw(w["fid"])==[] and one()["newer"]==[]
    def paint(name,col): f=TMP/f"{name}.png"; f.write_bytes(media(f.name,"-f","lavfi","-i",f"color={col}:s=64x64","-frames:v","1")); return f
    before_=film.load(fid); library.put(eid,paint("blue","blue")); g,=nw(); me=g["id"]; assert g["what"]==["picture"] and g["scenes"]==2 and g["sec"]>0 and g["image"].startswith("/library/") and film.load(fid)==before_ and one()["newer"]==["Ada"],g
    do(False,me); assert nw()==[] and nw(w["fid"]); library.put(eid,looks=[{**library.get(eid)["looks"][0],"file":paint("green","green")}]); g,=nw(); assert g["what"]==["picture","looks"] and [l["name"] for l in g["looks"]]==["Short hair"]
    v=do(True,me); c=next(c for c in film.load(fid)["cast"] if c["id"]==me); assert nw()==[] and (OUT/c["image"]).read_bytes()==(TMP/"blue.png").read_bytes() and (OUT/c["looks"][0]["file"]).read_bytes()==(TMP/"green.png").read_bytes() and v["was"]
    # a picture that only the film changed is not older than the library
    ctx=film.load(fid); film.member(ctx,me)["image"]=film.keep_picture(ctx,"x",paint("pink","pink")); film.save(ctx); assert nw()==[]
    for n in (300,500): (TMP/f"{n}.wav").write_bytes(media(f"{n}.wav","-f","lavfi","-i",f"sine={n}:d=2"))
    voice=lambda n: library.put(eid,sample={"wav":TMP/f"{n}.wav","name":"v","sec":2}); voice(300); y=make(); assert nw(y["fid"])==[]; voice(500); g,=nw(y["fid"]); assert g["what"]==["voice"] and g["scenes"]==0; do(True,g["id"],y["fid"]); assert nw(y["fid"])==[]
    # a voice that the user took from another entry is a choice, not an old copy; and on the narrator "of" would say that a brand brought it
    b=library.put(sample={"wav":TMP/"300.wav","name":"v","sec":2},name="Bo",kind="voice")["id"]; ctx=film.load(y["fid"]); library.to_film(ctx,b,g["id"],voice=True); library.to_film(ctx,b,voice=True); film.save(ctx); assert nw(y["fid"])==[] and not ctx["narrator"].get("of"),ctx["narrator"]
    api("DELETE","/library/"+b); api("DELETE","/item/"+y["fid"])

    # what the user says counts until an episode shows something else; whom they take out stays out
    say=lambda fail=None,**b: api("POST","/series/change",{"name":N,**b},fail); look=lambda: next((c["look"] for c in one()["cast"] if c["id"]==eid),None)
    say(looks={eid:cut}); assert look()==cut; say(looks={eid:""}); assert look()==""; x=make(); assert look()==cut and x["fid"]==one()["episodes"][-1]
    say(404,looks={eid:"gone"}); say(404,add=["0"*12]); say(404,preset="0"*12); say(out=[eid]); assert look() is None; say(add=[eid]); assert look()==cut and one()["out"]==[]
    # an ad and a version of an episode are no episodes
    ctx=film.load(x["fid"]); filmfile.copy(ctx,"German"); ad=film.load(fid); ad.update(fid="ab"*6,mode="ad"); film.save(ad); projects.put(["ab"*6],N); assert len(one()["episodes"])==4

    # another name, and Undo of "Remove the project"; a series stays without an episode
    api("POST","/projects/name",{"was":N,"name":"Ferry"}); assert names()==["Ferry"]; was=one("Ferry"); gone=api("DELETE","/projects?name=Ferry"); assert names()==[]
    api("POST","/projects",{"ids":gone["ids"],"name":"Ferry","was":gone["was"]}); assert one("Ferry")=={**was,"older":None}; api("POST","/projects",{"ids":gone["ids"][:1],"name":"Other","was":{"cast":5}},400)
    projects.drop("Other"); assert serials.series_theme_file(was["theme"]["wav"]).status_code==200; api("GET","/series/theme/..%2Fseries.json",fail=404)
    # the backup has it whole, also the theme; an older backup has none
    raw=b"".join(backup.pack(backup.kept())); config.DATA=TMP/"second"; assert backup.unpack(io.BytesIO(raw))["series"]==[1,0]; s=series.get("Ferry"); assert (series.folder()/s["theme"]["wav"]).is_file() and eid in [c["id"] for c in s["cast"]] and backup.unpack(io.BytesIO(raw))["series"]==[0,1]
    (series.folder()/"0000aaaa.html").write_text("<script>"); api("GET","/series/theme/0000aaaa.html",fail=404); assert series.clean({**s,"theme":{"wav":"0000aaaa.html","name":"x","sec":1}})["theme"] is None
    projects.save({}); assert one("Ferry")["episodes"]==[] and one("Ferry")["told"][0]["text"]=="My words" and not one("Ferry")["told"][0]["here"] and next(c["look"] for c in one("Ferry")["cast"] if c["id"]==eid)==cut
    got=serials.series_theme("Ferry",None); assert got["theme"] is None; planner.plan_film=old

if __name__=="__main__":
    test_series(); print("ok: series",flush=True); P.STOP.set(); shutil.rmtree(TMP,ignore_errors=True); os._exit(0)
