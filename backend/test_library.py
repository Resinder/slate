"""Self-check for the library through the HTTP API, with the fake engines of test_film.py. Run: python test_library.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_film import *
import library

def form(data, fail=None, **files):
    """POST /library; files: field=(file name, bytes)"""
    head=lambda n,more="": f'--B\r\nContent-Disposition: form-data; name="{n}"{more}\r\n\r\n'.encode()
    body=b"".join(head(k)+str(x).encode()+b"\r\n" for k,x in data.items())+b"".join(head(k,f'; filename="{n}"')+x+b"\r\n" for k,(n,x) in files.items())+b"--B--\r\n"
    r=urllib.request.Request(f"http://127.0.0.1:{PORT}/library",data=body,headers={"Content-Type":"multipart/form-data; boundary=B"})
    try: d=json.loads(urllib.request.urlopen(r,timeout=30).read())
    except urllib.error.HTTPError as e: assert e.code==fail,(e.code,e.read()); return None
    assert not fail,d; return d
def fetch(path, code=200):
    try: r=urllib.request.urlopen(f"http://127.0.0.1:{PORT}{path}",timeout=30); assert r.status==code,path; return r.read()
    except urllib.error.HTTPError as e: assert e.code==code,(path,e.code)
def job(r,ok=True):
    while (j:=api("GET",f"/status/{r['job_id']}"))["status"]=="running": time.sleep(0.05)
    assert ok==(not j["error"]),j; return j["result"] if ok else j["error"]
def items(): return api("GET","/library")["items"]
def files(e): return list((config.DATA/"library"/e["id"]).iterdir())

def test_library():
    config.DATA=TMP/"data"; fake_engines(); nobody="0"*12
    photo=media("p.png","-f","lavfi","-i","testsrc=s=300x200","-frames:v","1"); voice=media("v.wav","-f","lavfi","-i","sine=d=4")
    short=media("s.wav","-f","lavfi","-i","sine=d=1"); silent=media("n.wav","-f","lavfi","-i","anullsrc","-t","4")
    threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
    for _ in range(50):
        try: assert items()==[]; break
        except OSError: time.sleep(0.2)

    # an entry: what cannot be used is refused and leaves nothing behind
    form({"name":" "},400); form({"name":"x","kind":"evil"},400); form({"name":"x"},400,photo=("a.png",b"nothing")); form({"name":"x"},400,photo=("a.wav",voice))
    form({"name":"x"},400,recording=("s.wav",short)); form({"name":"x"},400,recording=("n.wav",silent)); form({"name":"x","id":"../../etc"},404)
    assert items()==[] and not list(OUT.glob("lib_*"))
    a=form({"name":"Ayşe","look":"a woman, 30s"},photo=("a.png",photo),recording=("me.wav",voice)); lib="lib:"+a["id"]
    assert a["own"] and len(files(a))==3 and fetch(a["image"])[:4]==b"\x89PNG" and fetch(a["sample"]["wav"])[:4]==b"RIFF", a
    fetch(f"/library/{a['id']}/..%5C..%5C..%5Cp.png",404); fetch(f"/library/{nobody}/x",404); fetch("/library/nope/x",404)
    b=form({"id":a["id"],"name":"Ayşe","look":"a woman, 40s","speed":1.2}); assert b["image"]==a["image"] and b["sample"]==a["sample"] and b["speed"]==1.2 and items()==[b], b
    assert library.voices()==[{"id":lib,"name":"Ayşe"}]

    # it speaks wherever a voice can be chosen
    LIKE.clear(); job(api("POST","/voice/try",{"text":"Hello","voice":lib})); assert LIKE==[a["sample"]["wav"].split("/")[-1]], LIKE
    api("POST","/voice/try",{"text":"Hello","voice":"lib:"+nobody},fail=404)
    v=api("POST","/film",{"synopsis":"x","settings":{"fmt":"Custom","cw":64,"ch":64,"voice":lib}}); fid=v["fid"]
    assert v["narrator"]=="Ayşe" and v["settings"]["voice"]=="" and (OUT/film.load(fid)["narrator"]["wav"]).is_file(), v
    api("POST","/film",{"synopsis":"x","settings":{"voice":"lib:"+nobody}},fail=404); assert len(api("GET","/films")["items"])==1

    # into the cast, and in the place of somebody who keeps the name the scenes use
    bring=lambda fail=None,**b: api("POST",f"/film/{fid}/bring",b,fail); keep=lambda **b: api("POST",f"/film/{fid}/keep",b)
    v=bring(entry=a["id"]); m=v["cast"][-1]; assert (m["name"],m["look"],m["own"],m["speed"])==("Ayşe","a woman, 40s",True,1.2) and m["image"].startswith(fid) and (OUT/m["image"]).is_file(), m
    v=edit(v,cast=v["cast"]+[{"kind":"person","name":"Mara","look":"a girl"}]); mara=v["cast"][-1]["id"]
    v=bring(entry=a["id"],member=mara); c=v["cast"][-1]; assert (c["id"],c["name"],c["look"],c["sample"]["name"])==(mara,"Mara","a woman, 40s","Ayşe"), c
    bring(404,entry=nobody); bring(404,entry=a["id"],member="ffffff")

    # back: updates the entry it came from; when that was deleted, makes a new one. The film keeps its own copies
    v=edit(v,cast=[{**x,"look":"a queen"} if x["id"]==mara else x for x in v["cast"]]); keep(member=mara); assert [x["look"] for x in items()]==["a queen"]
    assert api("DELETE",f"/library/{a['id']}")["ok"] and items()==[] and not (config.DATA/"library"/a["id"]).exists() and (OUT/c["image"]).is_file()
    # what is deleted comes back with its photo and its voice; a copy has its own files
    x,=api("GET","/deleted")["items"]; assert (x["id"],x["kind"],x["title"])==(a["id"],"library","Mara") and x["size"]>1000,x
    api("POST",f"/deleted/{a['id']}/restore",{}); back,=items(); assert back["look"]=="a queen" and fetch(back["image"])[:4]==b"\x89PNG" and fetch(back["sample"]["wav"])[:4]==b"RIFF" and api("GET","/deleted")["items"]==[],back
    k=api("POST",f"/library/{a['id']}/copy",{}); assert k["name"]=="Mara copy" and k["id"]!=a["id"] and len(items())==2 and fetch(k["image"])==fetch(back["image"]) and fetch(k["sample"]["wav"]),k
    api("POST",f"/library/{nobody}/copy",{},fail=404); assert api("DELETE",f"/library/{nobody}")["ok"]
    if os.name=="nt":
        with open(files(back)[0],"rb"): api("DELETE",f"/library/{a['id']}",fail=409)  # another program has it open: all of it stays
        assert len(items())==2 and api("GET","/deleted")["items"]==[]
    api("DELETE",f"/library/{a['id']}"); assert fetch(k["image"]) and [x["id"] for x in items()]==[k["id"]]; api("DELETE",f"/library/{k['id']}"); assert len(api("GET","/deleted")["items"])==2 and api("DELETE","/deleted")["ok"] and api("GET","/deleted")["items"]==[]
    v=keep(member=mara); n,=items(); assert n["id"]!=a["id"] and v["cast"][-1]["saved"]==n["id"] and n["name"]=="Mara"

    # nobody chose Tom's voice: it is the one the film heard first
    v=edit(v,cast=v["cast"]+[{"kind":"person","name":"Tom","look":"a man"}]); tom=v["cast"][-1]["id"]; s=v["scenes"]
    s[1].update(narration="I am Tom.",cast=[tom],speaker=tom); v=run(edit(v,scenes=s),"voice",s[1]["id"])
    keep(member=tom); t=items()[0]; assert t["name"]=="Tom" and t["sample"]["sec"]==v["scenes"][1]["line"]["sec"], t

    # only a voice: from the narrator (again: the same entry), to a member, and to the narrator
    keep(name="My voice"); w=items()[0]; assert (w["kind"],w["name"],w["sample"]["name"])==("voice","My voice","Ayşe") and "saved" not in w["sample"], w
    keep(name="Mine"); assert len(items())==3 and items()[0]["id"]==w["id"]
    v=bring(entry=w["id"],member=tom); c=v["cast"][-1]; assert (c["look"],c["sample"]["name"])==("a man","Mine") and len(v["cast"])==3, c
    v=edit(v,settings={"voice":"p1"}); v=bring(entry=w["id"]); assert v["settings"]["voice"]=="" and v["narrator"]=="Mine"
    thing=form({"name":"Lamp","kind":"object"}); bring(400,entry=thing["id"],voice=True)

    # a new film about them: they are in its cast with their picture, voice and look, whatever the writer calls them
    real=planner.plan_film; got=[]; reviewer.describe=lambda f,kind: f"a {kind} in {f.suffix}"; cup=form({"name":"cup","kind":"object"},photo=("a.png",photo))
    def plan(*a,known,**k): got[:]=known; return planner._parse_plan('{"cast":[{"name":"Cup","look":"blue"},{"name":"Bo","look":"a dog"}],"scenes":[{"visual":"Bo sees the cup"}]}',known=known)
    planner.plan_film=plan; small={"fmt":"Custom","cw":64,"ch":64}; new=lambda fail=None,**b: api("POST","/film",{"synopsis":"x","settings":small,**b},fail)
    v=new(cast=[cup["id"],n["id"],cup["id"]]); c,mara,bo=v["cast"]; assert [e["look"] for e in got]==["a object in .png","a queen"] and items()[0]["look"]=="a object in .png", got  # it has words now, also for the next film
    assert (c["name"],c["look"],c["kind"],c["own"],c["saved"])==("Cup","a object in .png","object",True,cup["id"]) and (OUT/c["image"]).is_file() and v["scenes"][0]["cast"]==[c["id"]], v
    assert (mara["name"],mara["saved"],mara["sample"]["name"],mara["speed"])==("Mara",n["id"],"Mara",1.2) and (OUT/mara["sample"]["wav"]).is_file() and bo["image"] is None, mara
    v=new(cast=[cup["id"]],blank=True); assert [x["name"] for x in v["cast"]]==["cup"] and len(v["scenes"])==1, v
    films=len(api("GET","/films")["items"]); new(404,cast=[nobody]); new(400,cast=[w["id"]]); twin=form({"name":"CUP","kind":"object"}); new(400,cast=[cup["id"],twin["id"]]); new(400,cast=[f"{i:012x}" for i in range(9)])
    def down(*a): raise OSError("no Ollama")
    reviewer.describe=down; e=form({"name":"Box","kind":"object"},photo=("a.png",photo)); v=new(cast=[e["id"]]); assert v["cast"][0]["image"] and got[0]["look"]=="" and len(api("GET","/films")["items"])==films+1, v
    for x in (cup,twin,e): api("DELETE","/library/"+x["id"])
    # what is written about them goes to the writer after the user's own words, which decide the language, and stays with the film
    briefs=[]; tongue=planner.tongue; planner.tongue=lambda t: briefs.append(t) or "tr"; planner.plan_film=lambda asked,n,ln,*a,**k: briefs.append((asked,ln)) or plan(*a,**k)
    pen=form({"name":"Cup","kind":"object","about":" Keeps tea hot. \n Price: 9 EUR "}); assert pen["about"]=="Keeps tea hot. \n Price: 9 EUR"; facts="About Cup: "+pen["about"]
    w=new(cast=[pen["id"]],synopsis=" Çay saati "); assert briefs==["Çay saati",("Çay saati\n\n"+facts,"Turkish")] and w["synopsis"]=="Çay saati\n\n"+facts and w["settings"]["lang"]=="tr" and w["cast"][0]["look"]=="blue",(briefs,w)
    briefs.clear(); w=new(cast=[pen["id"]],synopsis=""); assert briefs==[(facts,planner.SAME)] and w["synopsis"]==facts,briefs
    new(400,cast=[thing["id"]],synopsis=" "); new(400,cast=[pen["id"]],synopsis="",exact=True); assert form({"id":pen["id"],"name":"Cup","kind":"object"})["about"]==""; api("DELETE","/library/"+pen["id"]); planner.tongue=tongue
    planner.plan_film=real; api("POST","/page",{"url":"http://127.0.0.1/"},fail=400)

    # a picture in words; one broken entry does not hide the others
    reviewer.describe=lambda f,kind: f"{kind} {f.name}"; e=form({"id":thing["id"],"name":"Lamp","kind":"object"},photo=("a.png",photo)); assert e["face"] is None
    assert job(api("POST","/describe",{"file":e["image"],"kind":"object"})).startswith("object ") and job(api("POST","/describe",{"file":v["cast"][0]["image"]}))
    reviewer.describe=lambda f,kind: ""; assert "sees no person" in job(api("POST","/describe",{"file":e["image"],"kind":"person"}),False)
    for f in ("/library/x/../../y","..\\p.png",f"/library/{nobody}/x"): api("POST","/describe",{"file":f},fail=404)
    (config.DATA/"library"/thing["id"]/"entry.json").write_text("{"); assert len(items())==3 and len(files(thing))==2

if __name__ == "__main__":
    test_library(); shutil.rmtree(TMP,ignore_errors=True); print("library self-check OK")
