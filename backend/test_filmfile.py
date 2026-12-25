"""Self-check for copies of films and .slate files through the HTTP API, with the fake engines of test_film.py. Run: python test_filmfile.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_film import *
import io, zipfile
import filmfile
from web import jobs
from test_library import fetch

NAMES=lambda fid: sorted(f.name[12:] for f in OUT.glob(f"{fid}*"))
def again(data, change=lambda d:None, more={}, **files):
    """The .slate file with another manifest or other files in it."""
    src=zipfile.ZipFile(io.BytesIO(data)); d=json.loads(src.read("film.json")); change(d); out=io.BytesIO()
    with zipfile.ZipFile(out,"w") as z:
        z.writestr("film.json",json.dumps(d))
        for n in src.namelist():
            if n!="film.json": z.writestr(n,src.read(n))
        for n,x in more.items(): z.writestr(n.replace("ID",d["film"]["fid"]) if isinstance(d.get("film"),dict) else n,x)
    return out.getvalue()

def test_filmfile():
    fake_engines(); HAVE.update(("references","lips"))
    threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
    for _ in range(50):
        try: api("GET","/films"); break
        except OSError: time.sleep(0.2)
    title="Ayşe's <b>film</b> & \\ more"; v=api("POST","/film",{"synopsis":"x","settings":{"fmt":"Custom","cw":64,"ch":64,"qc_check":False}}); fid=v["fid"]
    s=v["scenes"]; s[0]["narration"]='She said: "C:\\x" <i>'; c=[{"kind":"person","name":"Tom & <Ann>","look":"a man"}]
    photo=media("p.png","-f","lavfi","-i","testsrc=s=300x200","-frames:v","1"); video=media("v.mp4","-f","lavfi","-i","testsrc=s=128x72:d=2","-f","lavfi","-i","sine=d=2","-shortest")
    v=edit(v,title=title,cast=c,scenes=s); v=send(f"/film/{fid}/upload",video,use="picture",scene=s[2]["id"]); send(f"/film/{fid}/upload",photo,use="logo"); v=run(v); assert v["status"]=="done", v
    v=edit(v,scenes=v["scenes"][:2]+[{**v["scenes"][2],"trims":[[.2,.2]]}]); v=run(v); assert v["status"]=="done", v
    # what the comparison of the scenes said goes along, with any characters in it
    odd='a "red" <b>coat</b>, C:\\x: not blue'; reviewer.notes=lambda pic,more=False: [{"kind":"person","what":"man","looks":odd,"clear":True}]
    reviewer.compare=lambda scenes,cast=(),more=False: [{"name":"Tom & <Ann>","kind":"person","look":odd,"scenes":[{"scene":0,"noted":odd,"clash":"","state":"same"},{"scene":2,"noted":odd,"clash":odd,"state":"other"}]}]
    v=run(v,"same"); assert v["same"]["things"][0]["scenes"][1]["clash"]==odd, v["same"]

    # what goes with the film online, its cover, and what a client said about it
    note={"id":"ab12cd34","at":.5,"text":'Make "this" <b>red</b> & C:\\x',"scene":v["scenes"][0]["id"],"into":.5,"by":"Ann <x>","done":True}; answer={"ok":False,"by":"Ann <x>","on":"2026-12-24","film":v["file"],"no":1}; sent={"no":1,"film":v["file"],"sec":2.0,"spans":[[v["scenes"][0]["id"],0.0,2.0]]}
    text={"title":'A "robot"',"words":"Look <here>\nand there","tags":"#robot"}; api("POST",f"/film/{fid}/post",{"post":text}); send(f"/film/{fid}/cover",photo); film.beside(fid,review={"notes":[note,{**note,"id":"ab12cd35","at":None}],"answer":answer,"sent":[sent]})

    # a copy is finished without an engine, and has files of its own
    CALLS.clear(); w=api("POST",f"/film/{fid}/copy"); new=w["fid"]; bare=lambda a,*no: json.dumps({**a,"title":"","rev":"","size":0,**dict.fromkeys(no,0)},sort_keys=True).replace(a["fid"],""); same=lambda a,b,*no: bare(a,*no)==bare(b,*no)
    v=api("GET",f"/film/{fid}"); assert w["same"]["fresh"] and w["same"]["things"]; assert new!=fid and w["status"]=="done" and w["title"]==title+" copy" and same(v,w,"review") and not CALLS, w
    assert v["built"] and w["post"]==text and (OUT/w["cover"]).read_bytes()==(OUT/v["cover"]).read_bytes() and w["cover"].startswith(new) and w["review"]=={"notes":[],"answer":None,"sent":[]} and v["review"]["notes"][0]==note, w
    assert fid not in film.manifest(new).read_text() and NAMES(new) and set(NAMES(new))<=set(NAMES(fid)), (NAMES(fid),NAMES(new))
    assert "root" not in film.load(new)  # a copy goes its own way
    # a copy in another language is made by a job: other words, and nothing of the picture is made again
    def abroad(lang):
        j=api("POST",f"/film/{fid}/copy",{"lang":lang})
        while (x:=api("GET",f"/status/{j['job_id']}"))["status"]=="running": time.sleep(.05)
        return x
    said=planner.dub; planner.dub=lambda lines,lang,shorter=False: [f"{lang} {i}" for i in range(len(lines))]; r=abroad("de"); d=api("GET",f"/film/{r['result']['fid']}")
    assert r["result"]["recordings"]==0 and d["title"]==title+" (German)" and d["settings"]["lang"]=="de" and d["status"]=="changed" and states(d)==states(v) and d["scenes"][0]["narration"]=="German 0" and not d.get("post") and not d.get("cover") and not d["scenes"][0]["line"]["fresh"] and not CALLS, d
    assert film.load(d["fid"])["root"]=={"film":fid,"as":"German"}; e=api("POST",f"/film/{d['fid']}/copy",{"name":"15 seconds"}); assert e["title"]==title+" (German) (15 seconds)" and film.load(e["fid"])["root"]=={"film":fid,"as":"German, 15 seconds"} and api("DELETE",f"/item/{e['fid']}")["ok"]
    assert same(v,api("GET",f"/film/{fid}")) and api("DELETE",f"/item/{d['fid']}")["ok"]
    def down(*a,**k): raise RuntimeError("The writer did not answer.")
    planner.dub=down; there=len(list(OUT.iterdir())); r=abroad("de"); planner.dub=said; assert r["status"]=="error" and "writer" in r["error"] and len(list(OUT.iterdir()))==there, r
    api("POST",f"/film/{fid}/copy",{"lang":"xx"},fail=400); w=api("POST",f"/film/{fid}/copy",{"lang":"en"}); assert w["title"]==title+" copy" and api("DELETE",f"/item/{w['fid']}")["ok"]; w=api("GET",f"/film/{new}")
    # a file, opened again
    r=urllib.request.urlopen(f"http://127.0.0.1:{PORT}/film/{fid}/file",timeout=30); data=r.read(); assert "Ay%C5%9Fes%20bfilmb" in r.headers["Content-Disposition"] and r.headers["Content-Disposition"].endswith(".slate"), r.headers["Content-Disposition"]
    assert zipfile.ZipFile(io.BytesIO(data)).testzip() is None
    x=send("/film/open",data); assert x["fid"] not in (fid,new) and x["title"]==title and x["status"]=="done" and same(v,x) and NAMES(x["fid"])==NAMES(new) and x["review"]["answer"]["film"]==x["file"] and x["review"]["notes"][0]["text"]==note["text"], x
    y=send("/film/open",again(data,lambda d:d.pop("beside"))); assert y["status"]=="done" and not y["post"] and not y["cover"]  # saved by an older Slate Studio
    y=send("/film/open",again(data,lambda d:d["beside"].update(cover=fid+"_film.mp4",evil="x"))); assert not y["cover"] and "evil" not in film.beside(y["fid"])
    # each lives on without the others
    kept=[f.read_bytes() for f in sorted(OUT.glob(f"{new}*"))]; assert api("DELETE",f"/item/{fid}")["ok"] and not NAMES(fid) and [f.read_bytes() for f in sorted(OUT.glob(f"{new}*"))]==kept
    s=w["scenes"]; s[0]["visual"]="a tin robot"; w=run(edit(w,scenes=s)); assert w["status"]=="done" and CALLS and api("GET",f"/film/{x['fid']}")["scenes"][0]["visual"]!="a tin robot"
    x=send("/film/open",data); assert x["status"]=="done"  # the first film is gone

    # what is refused leaves nothing behind
    before=sorted(f.name for f in OUT.iterdir()); film_=lambda **e: lambda d: d["film"].update(e); scene=lambda **e: lambda d: d["film"]["scenes"][0].update(e); take=lambda **e: lambda d: d["film"]["scenes"][0]["takes"][0].update(e)
    bad={"text":b"nothing","picture":photo,"half":data[:len(data)//2],"other zip":again(data,lambda d:d.clear()),"list":again(data,lambda d:d.update(film=[])),
         "html":again(data,more={"ID_x.html":"<script>"}),"svg":again(data,more={"ID_x.svg":"<svg>"}),"manifest":again(data,more={"ID.job.json":"{}"}),"up":again(data,more={"ID_/../../x.mp4":"x"}),"up2":again(data,more={"../ID_x.mp4":"x"}),"back":again(data,more={"ID_..\\x.mp4":"x"}),"other film":again(data,more={"0"*12+"_x.mp4":"x"}),"stream":again(data,more={"ID_x:y.mp4":"x"}),
         "id":again(data,film_(fid="../../../x")),"mode":again(data,film_(mode="evil")),"no scenes":again(data,film_(scenes=5)),"file":again(data,film_(file="../../x.mp4")),"drive":again(data,film_(file="C:x.mp4")),
         "take":again(data,take(clip="a/b.mp4")),"take sound":again(data,take(sound="<x>")),"thumb":again(data,take(thumb='x" onerror="y')),"key":again(data,scene(**{"a b":1})),"scene id":again(data,scene(id="<b>")),
         **{f"beside {n}":again(data,lambda d,e=e:d["beside"].update(e)) for n,e in enumerate(({"review":{"notes":[{**note,"id":'"><b>'}]}},{"review":{"notes":[{**note,"at":"x"}]}},{"review":{"answer":{**answer,"on":"<b>"}}},{"review":{"sent":[{**sent,"spans":5}]}},{"post":"x"},{"cover":5}))},
         "number":again(data,film_(size=float("nan"))),"setting":again(data,lambda d:d["film"]["settings"].update(fps=23))}
    for k,x in bad.items(): assert b"NaN" not in x or k=="number",k; send("/film/open",x,400); assert sorted(f.name for f in OUT.iterdir())==before,(k,set(f.name for f in OUT.iterdir())-set(before))
    send("/film/open",None,422); api("POST",f"/film/{'0'*12}/copy",fail=404); fetch(f"/film/{'0'*12}/file",404)
    tell=lambda x: problem(lambda: filmfile.unpack(io.BytesIO(x)))
    assert "newer" in tell(again(data,lambda d:d.update(slate=filmfile.KNOWN+1))) and "damaged" in tell(data[:-30]), tell(data[:-30])
    # no room on the disk
    real=shutil.disk_usage; shutil.disk_usage=lambda p: type("D",(),{"free":1e9})
    try: assert "disk space" in tell(data); api("POST",f"/film/{new}/copy",fail=400)
    finally: shutil.disk_usage=real
    assert sorted(f.name for f in OUT.iterdir())==before
    # not in the middle of a render
    jobs.JOBS[new]={"status":"running","step":"","kind":"film"}
    try: api("POST",f"/film/{new}/copy",fail=409); fetch(f"/film/{new}/file",409)
    finally: del jobs.JOBS[new]
    # an empty storyboard and a file of an older film without some fields
    v=api("POST","/film",{"synopsis":"x","settings":{"fmt":"Custom","cw":64,"ch":64}}); y=send("/film/open",again(fetch(f"/film/{v['fid']}/file"),lambda d:[d["film"]["scenes"][0].pop(k) for k in ("replies","fit")])); assert y["status"]=="draft" and len(y["scenes"])==3, y
def problem(fn):
    try: fn()
    except filmfile.Problem as e: return str(e)
    raise AssertionError("was not refused")

if __name__ == "__main__":
    try: test_filmfile()
    except BaseException:
        import traceback; traceback.print_exc(); sys.stderr.flush(); os._exit(1)
    print("ok: copies of films and .slate files",flush=True); P.STOP.set(); shutil.rmtree(TMP,ignore_errors=True); os._exit(0)
