"""Self-check for backup.py: what is kept goes into a file and comes back on another computer, and a damaged or made-up file changes nothing. Run: python test_backup.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_film import *
import io, json, zipfile
import cv2, numpy as np
import backup, brands, flow, library, presets, spoken
from fastapi import HTTPException, UploadFile
from web import kept

GRAPH={"1":{"class_type":"LoadImage","inputs":{"image":"x.png"},"_meta":{"title":"Photo"}}}
def fill():
    """One of everything, with the oddities a real one has."""
    pic,wav=TMP/"p.png",TMP/"v.wav"; pic.write_bytes(cv2.imencode(".png",np.full((40,60,3),(20,20,200),np.uint8))[1].tobytes()); wav.write_bytes(b"RIFF"+b"\1"*3_000_000)
    ada=library.put(image=pic,sample={"wav":wav,"name":"From “A <b>film</b>”","sec":3.5},name="Ada & Söhne",look="a <tall> woman",kind="person",own=True,speed=1.2); cup=library.put(name="Cup",kind="object",about="Keeps <tea> hot.")
    library.put(ada["id"],looks=[{"name":"Ill","words":"pale","file":pic,"alike":.4,"of":ada["image"]}],samples=[{"mood":"sad","wav":wav,"sec":3}],pictures=[{"role":"back","file":pic}],facts={"age":"34"},tags=["lead"],liked=True)
    sign=np.full((60,200,3),255,np.uint8); sign[10:50,20:180]=(20,150,30); b=brands.put(sign=sign,name="Kahve",line="Since 1921",about="a\nb",voice="lib:"+ada["id"]); brands.put(name="Bare")
    presets.write([{"id":"a"*12,"name":"Mine","at":5.0,"style":"oil"*1300,"voice":"lib:"+ada["id"],"settings":{"fmt":"Custom","cw":64,"musicstyle":"jazz & <soul>"}}])
    spoken.keep([{"write":"Nguyen","say":"win","lang":""},{"write":"Slate","say":"sleyt","lang":"tr"}]); flow.write({"id":"b"*12,"name":"Sky","at":1.0,"makes":["image"],"graph":GRAPH,"use":{"as":"picture","at":{"words":"1.text"},"values":{}}}); return ada,cup,b
def tree(): return {f.relative_to(config.DATA).as_posix():f.read_bytes() for f in config.DATA.rglob("*") if f.is_file()}
def saved(): return b"".join(backup.pack(backup.kept()))
def refused(raw, words=""):
    was=tree()
    try: backup.unpack(io.BytesIO(raw))
    except ValueError as e: assert words in str(e),e
    else: raise AssertionError("nobody refused it")
    assert tree()==was,"a refused backup changed something"
def with_json(raw, change, more=()):
    """The same backup with another kept.json."""
    out=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as a, zipfile.ZipFile(out,"w") as b:
        d=json.loads(a.read("kept.json")); d=change(d) or d; b.writestr("kept.json",json.dumps(d))
        for i in a.infolist():
            if i.filename!="kept.json": b.writestr(i.filename,a.read(i))
        for n,data in more: b.writestr(n,data)
    return out.getvalue()

def test_backup():
    here,there=TMP/"data",TMP/"other"; config.DATA=here; assert backup.kept()=={k:[] for k in ("library","brands","presets","names","flows","series")} and backup.unpack(io.BytesIO(saved()))["library"]==[0,0]
    ada,cup,b=fill(); (here/"keys.json").write_text('{"civitai":"secret"}'); was=tree(); raw=saved(); assert b"secret" not in raw and tree()==was
    assert kept.backup_counts()=={"library":2,"brands":2,"presets":1,"names":2,"flows":1,"series":0}

    # on another computer everything is as it was, under the same ids, and a second time nothing comes twice
    config.DATA=there; assert backup.unpack(io.BytesIO(raw))=={"library":[2,0],"brands":[2,0],"presets":[1,0],"flows":[1,0],"names":[2,0],"series":[0,0]}
    assert flow.get("b"*12)["use"]=={"as":"picture","at":{"words":"1.text"},"values":{}}  # to be tried again on this computer
    now=tree(); same=lambda x: {k:json.loads(v) if k.endswith(".json") else v for k,v in x.items() if k!="keys.json"}; assert same(now)==same(was),set(now)^set(was)
    assert library.get(ada["id"])["look"]=="age 34" and library.get(ada["id"])["facts"]=={"age":"34"} and library.file(ada["id"],library.get(ada["id"])["looks"][0]["file"]).is_file() and library.get(cup["id"])["about"]=="Keeps <tea> hot." and library.speaks(presets.entries()[0]["voice"])["like"].is_file() and brands.show(b)["palettes"] and spoken.as_said("Nguyen")=="win"
    assert backup.unpack(io.BytesIO(raw))=={"library":[0,2],"brands":[0,2],"presets":[0,1],"flows":[0,1],"names":[0,2],"series":[0,0]} and tree()==now

    # what is here stays as it is, also when it changed since; only what is missing comes
    library.put(cup["id"],name="My cup"); library.delete(ada["id"]); presets.write([{**presets.read()[0],"id":"c"*12,"style":"ink"}]); spoken.keep([{"write":"Nguyen","say":"nwin","lang":""}])
    assert backup.unpack(io.BytesIO(raw))=={"library":[1,1],"brands":[0,2],"presets":[0,1],"flows":[0,1],"names":[1,1],"series":[0,0]}
    assert library.get(cup["id"])["name"]=="My cup" and library.get(ada["id"])["name"]=="Ada & Söhne" and presets.read()[0]["style"]=="ink" and spoken.as_said("Nguyen")=="nwin"

    # damaged, made up, or from a newer Slate Studio
    config.DATA=TMP/"third"; config.DATA.mkdir(); refused(b"no","not a backup"); refused(raw[:-3000],"not a backup"); refused(raw.replace(b"\1"*999,b"\2"*999,1),"damaged"); refused(with_json(raw,lambda d: d.update(backup=99)),"newer")
    def turn(what, /, **new): return with_json(raw,lambda d: d[what][0].update(new))
    for bad in (turn("library",id="../../evil1"),turn("library",kind="robot"),turn("library",name=5),turn("library",at=float("nan")),turn("library",name="\ud800"),turn("brands",font="Comic"),turn("brands",ink="red;x"),turn("presets",settings={"cw":float("inf")}),
        turn("presets",settings={"fmt":[1],"cw":"many"}),turn("names",lang="xx"),turn("names",say=""),turn("flows",graph={"a":1}),with_json(raw,lambda d: [1]),with_json(raw,lambda d: {"backup":1})): refused(bad,"not a backup")
    many=[{"write":f"n{i}","say":"x","lang":""} for i in range(spoken.MOST+1)]; refused(with_json(raw,lambda d: d.update(names=many)),"holds 200")
    # a file outside its place, or of a kind a browser would run, is left out; an entry of an older Slate Studio is complete afterwards
    def odd(d): d["library"][0].update(image="../../../x.png"); d["library"][1].update(image="12345678.html"); [b.update(logo="00000000.png") for b in d["brands"]]; [e.pop("speed") for e in d["library"]]; d["library"][0]["evil"]=1; d["library"].append(d["library"][0])
    got=backup.unpack(io.BytesIO(with_json(raw,odd,[(f"library/{x['id']}/12345678.html","<script>") for x in (ada,cup)]+[("../evil.txt","x")])))
    assert got["library"]==[2,0] and all(e["image"] is None and e["speed"]==1 and "evil" not in e for e in library.entries()) and all(b["logo"] is None for b in brands.entries())
    assert not list(TMP.rglob("evil*")) and not list(TMP.rglob("*.html")) and not list(config.DATA.glob("restore_*"))

    # what a power cut damaged comes back, and the damaged ones stay beside it
    config.DATA=TMP/"hurt"; first=backup.unpack(io.BytesIO(raw)); assert first["library"]==[2,0] and first["flows"][0]
    hurt=[config.DATA/"library"/ada["id"]/"entry.json",next(config.DATA.glob("brands/*/brand.json")),next(config.DATA.glob("flows/*.json")),config.DATA/"presets.json",config.DATA/"names.json"]
    for f,bad in zip(hurt,(b"",b"\0"*200,b'{"id":',b"null",b"[")): f.write_bytes(bad)
    again=backup.unpack(io.BytesIO(raw)); assert again=={"library":[1,1],"brands":[1,first["brands"][0]-1],"flows":[1,first["flows"][0]-1],"presets":first["presets"],"names":first["names"],"series":[0,0]},(first,again)
    assert len(library.entries())==2 and all(config.read_note(f) for f in hurt[:3]) and len(list(config.DATA.glob("**/*.damaged-*")))==4 and backup.unpack(io.BytesIO(raw))["library"]==[0,2]
    config.DATA=TMP/"fourth"; assert kept.backup_open(UploadFile(io.BytesIO(raw)))["library"]==[2,0]

if __name__=="__main__":
    test_backup(); print("ok: test_backup",flush=True); P.STOP.set(); shutil.rmtree(TMP,ignore_errors=True); os._exit(0)
