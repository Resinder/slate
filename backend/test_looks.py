"""Self-check for looks.py: a look comes from the base picture, is measured, drawn again when it is somebody else or has not changed, and kept in the entry. Run: python test_looks.py"""
import copy, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_film import *
import faces, filmfile, library, looks, solid
import models as M, numpy as np
from fastapi import HTTPException, UploadFile
from web import films, kept, jobs

REAL=planner.plan_film  # fake_engines puts another one in its place
def test_looks():
    config.DATA=TMP/"looks"; fake_engines(); base=TMP/"base.png"; base.write_bytes(b"base"); scores=[]; asked=[]; made=iter(range(99))
    def klein(prompt,refs,w,h): asked.append((prompt,[Path(r).name for r in refs])); f=TMP/f"look{next(made)}.png"; f.write_bytes(f.name.encode()); return f
    P.klein=klein; faces.ready=lambda: True; faces.known=lambda p: (Path(p).name,(0,0,99,99)); faces.alike=lambda a,b: scores.pop(0); up=TMP/"up.png"; faces.close_up=lambda p: up; chat=planner._llm_chat
    e=library.put(image=base,name="Ayşe",kind="person",facts={"who":"young woman","age":"34","hair":"long"}); eid=e["id"]; assert e["look"].startswith("young woman, age 34")
    def go(*s,**k): scores[:]=s; asked.clear(); r=looks.make({"step":""},eid,**k); assert not scores,scores; return r["looks"][-1]
    says=lambda x: library.show(library.get(eid))["looks"][-1]["mark"]==x

    # good at once: one picture, drawn from the base with the close-up, and nothing in the words brings the old hair back
    x=go(.6,ideas=["Short hair"]); words,refs=asked[0]; assert (len(asked),refs,x["name"],x["changes"],x["alike"],x["of"])==(1,[e["image"],"up.png"],"Short hair",{"hair":"hair cut very short"},.6,e["image"]) and says("same"),x
    assert words.startswith("The young woman from image 1 seen from head to knees") and "the same clothes" in words and "long" not in words and "same hair" not in words and library.file(eid,x["file"]).is_file(),words
    # somebody else: again; of three that miss, the likest is kept and marked
    x=go(.1,.3,.25,ideas=["Ill"]); assert len(asked)==3 and x["alike"]==.3 and x["how"]=="weak and slow" and says("close"),x
    x=go(.1,.05,.15,ideas=["Ill"]); assert x["alike"]==.15 and says("other"); assert looks.keep(eid,x["id"],agreed=True) and says("agreed")
    # nothing has changed: the words get stronger, the close-up stays away; one that did change counts more than a higher number
    x=go(.95,.7,ideas=["Heavier"]); assert [len(r) for _,r in asked]==[1,1] and "easy to see" in asked[1][0] and "easy to see" not in asked[0][0] and x["alike"]==.7 and not x["still"],asked
    x=go(.95,.3,.94,ideas=["Thinner"]); assert x["alike"]==.3 and not x["still"]; x=go(.92,.88,.9,ideas=["Thinner"]); assert x["still"] and x["alike"]==.88 and says("still")  # the one that changed most
    x=go(.95,ideas=["Winter coat"]); assert says("same") and "the same hair" in asked[0][0] and "same clothes" not in asked[0][0]  # another coat may leave the whole face as it is
    go(.95,.4,ideas=["Ill"]); assert [len(r) for _,r in asked]==[2,1] and "easy to see" not in asked[1][0]  # stronger words make somebody who is ill look beaten up
    # older is asked by the age itself
    go(.4,ideas=["Older"]); assert "at 54, greying hair" in asked[0][0]; assert looks.older({"age":"70"}).startswith("at 90, white") and looks.older({}).startswith("about 20") and looks.older({"age":"6"}).startswith("about 20")
    # the user's own words go through the writer; without it they are taken as they are
    planner._llm_chat=lambda m,**k: json.dumps({"state":"pale skin","hair":"none","how":"kısık"}); x=go(.5,ideas=["Short hair"],words="hasta"); assert x["changes"]=={"hair":"hair cut very short","state":"pale skin"} and x["how"]=="kısık" and x["words"]=="Short hair, hasta",x
    def down(*a,**k): raise OSError("no Ollama")
    planner._llm_chat=down; x=go(.5,words="a scar on the cheek"); assert x["changes"]=={"state":"a scar on the cheek"},x
    # again: the same look, the same place in the list, no writer; a new base picture is told, and a look follows it when it is drawn again
    n=len(library.get(eid)["looks"]); first=library.get(eid)["looks"][0]; go(.5,lid=first["id"]); y=library.get(eid)["looks"][0]; assert (y["id"],y["changes"],y["name"])==(first["id"],first["changes"],"Short hair") and y["file"]!=first["file"] and len(library.get(eid)["looks"])==n
    new=TMP/"new.png"; new.write_bytes(b"other"); library.put(eid,new); assert library.show(library.get(eid))["looks"][0]["mark"]=="old"; go(.5,lid=first["id"]); assert library.show(library.get(eid))["looks"][0]["mark"]=="same"
    # without the face models nothing is claimed
    faces.ready=lambda: False; x=go(ideas=["Tired"]); assert x["alike"] is None and says(""),x

    # over HTTP
    def refused(code,do):
        try: do()
        except HTTPException as e: assert e.status_code==code,e
        else: raise AssertionError("not refused")
    cup=library.put(name="Cup",kind="object",image=base)["id"]; bare=library.put(name="Bo",kind="person")["id"]; voice=library.put(name="V",kind="voice")["id"]; draw=lambda i=eid,ideas=(),words="",look="": kept.look_draw(i,list(ideas),words,"",look,"")
    refused(400,lambda: draw()); refused(400,lambda: draw(ideas=["Evil"])); refused(400,lambda: draw(cup,["Ill"])); refused(400,lambda: draw(voice,["Ill"])); refused(400,lambda: draw(bare,["Ill"])); refused(404,lambda: draw("0"*12,["Ill"])); refused(404,lambda: draw(look="ffffff"))
    jid=draw(ideas=["Festive"])["job_id"]
    while jobs.JOBS[jid]["status"]=="running": time.sleep(.05)
    shown=jobs.JOBS[jid]["result"]; assert shown["looks"][-1]["name"]=="Festive" and shown["looks"][-1]["file"].startswith(f"/library/{eid}/more/"),jobs.JOBS[jid]
    lid=shown["looks"][-1]["id"]; mine=TMP/"mine.png"; P.ff("-f","lavfi","-i","color=red:s=64x64","-frames:v","1",mine)
    with mine.open("rb") as f: x=kept.look_photo(eid,lid,UploadFile(f,filename="mine.png"))["looks"][-1]; assert x["mark"]=="agreed" and x["id"]==lid and x["file"]!=shown["looks"][-1]["file"],x
    with (TMP/"up.txt").open("wb+") as f: refused(400,lambda: kept.look_photo(eid,lid,UploadFile(f,filename="up.txt")))
    assert kept.look_change(eid,lid,{"name":"Wedding","file":"entry.json","id":"x"})["looks"][-1]["name"]=="Wedding" and library.get(eid)["looks"][-1]["file"]
    refused(404,lambda: kept.look_change(eid,"ffffff",{"name":"x"})); refused(400,lambda: kept.look_change(eid,lid,{"name":5})); assert len(kept.look_drop(eid,lid)["looks"])==n+1; refused(404,lambda: kept.look_drop(eid,lid))
    planner._llm_chat=chat

def test_worn():
    """A scene says which look it shows: its picture, its words and its way of speaking are used there and nowhere else."""
    config.DATA=TMP/"worn"; pic=lambda n: (f:=TMP/f"{n}.png").write_bytes(n.encode()) and f; faces.ready=lambda: False
    look=lambda n,**k: {"name":n,"file":pic(n),"alike":.7,**k}
    e=library.put(image=pic("ada"),name="Ada",kind="person",facts={"who":"woman","hair":"long","clothes":"green coat"},looks=[look("Ill",changes={"state":"pale"},how="weak"),look("Short",changes={"hair":"very short"}),look("Odd",changes={"hair":"red"},alike=.1),look("Odd but fine",changes={"hair":"blue"},alike=.1,agreed=True)]); eid=e["id"]
    ill,short,odd,fine=(l["id"] for l in e["looks"])
    # the writer is offered every look that is still her, and names them by name
    asked=[]; chat=planner._llm_chat; planner.plan_film=REAL; plan={"title":"t","style":"s","cast":[{"name":"Tom","look":"a man","looks":"x"}],"scenes":[{"visual":"Ada wakes","cast":["Ada"]},{"visual":"Ada and Tom walk","cast":["Ada","Tom"],"wears":{"Ada":"Ill"}},{"visual":"Ada runs","cast":["Ada"]}]}
    worn=[{"1":{"ada":"ILL"},"2":{"Ada":"Odd","Tom":"Ill"},"3":"no","9":{"Ada":"Ill"}}]
    planner._llm_chat=lambda m,**k: asked.append(m[1]["content"]) or json.dumps(worn[0] if "other looks" in m[1]["content"] else plan)
    ctx=films.new_film("x","film","",3,{"lang":"en"},"",known=[library.get(eid)]); planner._llm_chat=chat
    said=next(a for a in asked if "other looks" in a); assert '"Ada": "Ill", "Short", "Odd but fine"\n' in said and "1. Ada wakes" in said and len(asked)==2,said
    ada=next(c for c in ctx["cast"] if c["name"]=="Ada"); cid=ada["id"]; one_,two,three=ctx["scenes"]; assert [s["wears"] for s in ctx["scenes"]]==[{cid:ill},{},{}] and len(ada["looks"])==4,ctx["scenes"]
    p=planner.normalize_plan(copy.deepcopy(plan)); planner._llm_chat=lambda *a,**k: "no idea"; planner.who_wears(p,[library.get(eid)]); assert [s["wears"] for s in p["scenes"]]==[{}]*3  # no answer: everybody as usual
    f=planner._by_scene; assert f('{"1":"a","":"b","":"c"}',3)=={1:"a",2:"b",3:"c"} and f('{"2":{"Ada":"Ill"}}',3)=={2:{"Ada":"Ill"}} and f('{"scenes":{"1":{"Ada":"Ill"},"2":{}}}',2)=={1:{"Ada":"Ill"},2:{}} and f('{"":"a","":"b"}',3)=={} and f("{}",2)=={}  # empty numbers count only when none is missing
    planner._llm_chat=lambda *a,**k: 1/0; planner.who_wears(p,[{"name":"Ada","looks":[]}]); planner._llm_chat=chat  # nobody has other looks: not asked
    # what a scene shows, says and is drawn from
    assert "pale" in film.describe(ctx,one_) and "pale" not in film.describe(ctx,two) and film.members(ctx,one_)[0]["image"]==ada["looks"][0]["file"]!=ada["image"]==film.members(ctx,three)[0]["image"]
    three["wears"]={cid:short}; assert "very short" in film.describe(ctx,three) and "long" not in film.describe(ctx,three) and "green coat" in film.describe(ctx,three)
    one_.update(speaker=cid,narration="Hello",how="whispering"); three.update(speaker=cid,narration="Hello"); assert film.voice_of(ctx,one_)[2]["how"]=="weak, whispering" and "how" not in film.voice_of(ctx,three)[2] and "(weak, whispering)" in film.spoken(ctx,one_)
    # choosing another look draws the scene again; who leaves the scene, or a look nobody has, is forgotten; a page from before does not change it
    one_.update(takes=[{"clip":"x.mp4","thumb":"x.jpg","image":None,"follows":None,"size":[64,64],"sec":1}],take=0); send=lambda **k: film.edit(ctx,{"scenes":[{**s,**(k if s["id"]==one_["id"] else {})} for s in map(dict,ctx["scenes"])]})["scenes"][0]
    assert not send()["stale"] and send(wears={cid:short})["stale"] and send(wears={cid:"ffffff"})["wears"]=={} and send(wears={cid:ill})["wears"]=={cid:ill}
    old={k:v for k,v in ctx["scenes"][0].items() if k!="wears"}; film.edit(ctx,{"scenes":[old,*ctx["scenes"][1:]]}); assert ctx["scenes"][0]["wears"]=={cid:ill}; assert send(cast=[],speaker="")["wears"]=={}; send(cast=[cid],wears={cid:ill})
    # whom the user took off a scene stays off, also when a page from before it sends the film
    assert send(off=[cid,cid,7,"gone"])["off"]==[cid,"gone"]; old={k:v for k,v in ctx["scenes"][0].items() if k!="off"}; assert film.edit(ctx,{"scenes":[old,*ctx["scenes"][1:]]})["scenes"][0]["off"]==[cid,"gone"] and send(off=[])["off"]==[]
    # the library has other looks now: what is new comes, what is the same stays the same file, what a scene still shows is not lost
    files={l["id"]:l["file"] for l in ada["looks"]}; ls=library.get(eid)["looks"]; library.put(eid,looks=[{**ls[1],"file":pic("short2")},ls[3],look("Coat")]); ada["saved"]=eid; ctx["scenes"][0]["stale"]=False
    library.looks_to_film(ctx,cid); now={l["id"]:l for l in ada["looks"]}; assert {ill,short,fine}<set(now) and odd not in now and len(now)==4 and now[ill]["file"]==files[ill] and now[fine]["file"]==files[fine] and now[short]["file"]!=files[short] and not ctx["scenes"][0]["stale"],now
    # a film file carries them; a name in it that is no file of the film is not believed
    film.save(ctx); f=TMP/"a.slate"; f.write_bytes(b"".join(filmfile.pack(ctx))); got=filmfile.unpack(f); c=next(c for c in got["cast"] if c["name"]=="Ada"); assert len(c["looks"])==4 and all((OUT/l["file"]).is_file() and l["file"].startswith(got["fid"]) for l in c["looks"]) and got["scenes"][0]["wears"]=={cid:ill}
    bad=copy.deepcopy(ctx); next(c for c in bad["cast"] if c["name"]=="Ada")["looks"][0]["file"]="../secret.png"; f.write_bytes(b"".join(filmfile.pack(bad))); assert len(next(c for c in filmfile.unpack(f)["cast"] if c["name"]=="Ada")["looks"])==3
    # somebody else in her place brings their own looks
    bo=library.put(image=pic("bo"),name="Bo",kind="person")["id"]; library.to_film(ctx,bo,cid); assert ada["looks"]==[] and ctx["scenes"][0]["wears"]=={}

def test_places():
    """Light comes from the picture of a place, another side is made up once and has its own light; a thing is turned in 3D when it can be."""
    config.DATA=TMP/"places"; fake_engines(); asked=[]; n=iter(range(99)); faces.ready=lambda: True; faces.known=lambda p: 1/0  # nobody looks for a face in a room
    def klein(prompt,refs,w,h): asked.append((prompt,Path(refs[0]).name,w,h)); f=TMP/f"room{next(n)}.png"; f.write_bytes(f.name.encode()); return f
    was=library.faces.known; library.faces.known=lambda p: None; P.klein=klein; size,P.ff_size=P.ff_size,lambda p:(1000,500); base=TMP/"room.png"; base.write_bytes(b"room"); chat=planner._llm_chat
    e=library.put(image=base,name="Kiosk",kind="place",facts={"what":"wooden kiosk","light":"morning sun"}); eid=e["id"]; j={"step":""}; go=lambda **k: looks.make(j,eid,**k)["looks"][-1]; marks=lambda: [l["mark"] for l in library.show(library.get(eid))["looks"]]
    looked=[]; place,reviewer.place=reviewer.place,lambda pic,words: looked.append(1) or {"inside":False,"far":"the shutter","seen":"the counter","opposite":"a plain wall, a bench"}; library.put(eid,facts={"what":"wooden kiosk","around":"harbour","light":"morning sun"})
    night=go(ideas=["Night","Rain"]); words,ref,w,h=asked[-1]; assert "nothing moved" in words and "wooden kiosk" not in words and "it rains" in words and "room" not in words and "It is in the open air. Only the light and the weather are different" in words and "walls" not in words and "floor" not in words and ref==e["image"] and abs(w/h-2)<.1 and not night["made"] and night["alike"] is None and marks()==[""],(asked,night)
    side=go(ideas=["The other side"]); assert side["made"] and marks()[-1]=="made" and "wooden kiosk" in asked[-1][0] and asked[-1][1]==e["image"] and looked==[1]
    dark=go(ideas=["Night"],after=side["id"]); assert asked[-1][1]==Path(side["file"]).name and "nothing moved" in asked[-1][0] and dark["name"]=="The other side, Night" and dark["of"]==side["file"] and marks()==["","made",""]
    e=library.get(eid); said=library.worded(e,dark); assert "opposite side" in said and "a plain wall" in said and "night" in said and "morning sun" not in said and "morning sun" not in library.worded(e,night) and "morning sun" in library.worded(e,side),said
    for k in ({"ideas":["The other side","Night"]},{"ideas":["The other side"],"after":side["id"]},{"ideas":["Night"],"after":night["id"]},{"ideas":["Ill"]}):
        try: go(**k); assert 0,k
        except ValueError: pass
    go(lid=side["id"]); assert marks()==["","made","old"]; go(lid=dark["id"]); assert marks()==["","made",""]  # the side was made anew: its light no longer fits, until it is drawn again
    looks.drop(eid,side["id"]); assert marks()==["",""]
    try: go(lid=dark["id"]); assert 0
    except ValueError as x: assert "not there" in str(x)
    planner._llm_chat=lambda m,**k: json.dumps({"light":"neon light","state":"none","view":"behind the counter"}) if "ONLY JSON" in m[1]["content"] else 1/0
    own=go(words="tezgahın arkası"); assert own["changes"]=={"light":"neon light","view":"behind the counter"} and own["made"]; planner._llm_chat=chat
    # a room: it rains behind the panes. The writer looks once at a picture; without it, or when the words leave no doubt, it goes on without
    assert looked==[1] and library.get(eid)["sight"]["of"]==library.get(eid)["image"]; reviewer.place=lambda *a: looked.append(2); cafe=library.put(image=base,name="Cafe",kind="place",look="ein Kaffeehaus")["id"]; do=lambda i,**k: looks.make(j,i,**k)["looks"][-1]
    do(cafe,ideas=["The other side"]); assert "camera turned round" in asked[-1][0] and looked==[1,2]; do(cafe,ideas=["Rain"]); assert "behind" not in asked[-1][0] and looked==[1,2,2]  # not known: asked again the next time
    reviewer.place=lambda *a: looked.append(3) or {"inside":True,"far":"the windows","seen":"the windows, the door and the counter","opposite":"A plain back wall, a stove"}
    x=do(cafe,ideas=["Rain"]); assert "behind the window panes is different: it rains outside" in asked[-1][0] and "dry floor" in asked[-1][0] and "same floor pattern" in asked[-1][0] and x["changes"]["state"].startswith("it rains outside"),asked[-1]
    do(cafe,ideas=["Evening"]); assert "lamps are on" in asked[-1][0] and "lamps" not in looks.place_words(library.get(eid),looks.IDEAS["place"]["Evening"],{"inside":False}) and "Only the light is different now: low warm evening sun" in looks.place_words(library.get(eid),looks.IDEAS["place"]["Evening"],{"inside":False})
    do(cafe,ideas=["Night"]); assert "a clear dry night" in asked[-1][0] and "rain" not in asked[-1][0]; x=do(cafe,ideas=["The other side"]); assert "stands at the windows of image 1" in asked[-1][0] and "door and the counter. A plain back wall" in asked[-1][0] and x["changes"]["view"].endswith("a stove") and looked[3:]==[3],asked[-1]
    do(cafe,ideas=["Snow"],after=x["id"]); assert "No window is added" in asked[-1][0]; other=TMP/"cafe2.png"; other.write_bytes(b"cafe2"); library.put(cafe,other); do(cafe,ideas=["Night"]); assert looked[3:]==[3,3]
    kitchen=library.put(image=base,name="K",kind="place",facts={"what":"old kitchen"})["id"]; do(kitchen,ideas=["Rain"]); assert "dry floor" in asked[-1][0] and looked[3:]==[3,3]; reviewer.place=place
    # the ambience
    def hum(words,sec): asked.append(words); f=TMP/f"hum{next(n)}.wav"; P.ff("-f","lavfi","-i",f"sine={300+next(n)}:d={sec+2}",f); return f
    P.g_sfx=hum; looks.ambience(j,eid,"fridge hum"); s=library.get(eid)["sample"]; assert s["air"] and s["name"]=="fridge hum" and "fridge hum" in asked[-1] and s["sec"]>40 and not any(v["id"]=="lib:"+eid for v in library.voices()) and library.speaks("lib:"+eid)=={}
    ctx=film.create("x","film","",{},{"scenes":[{"visual":"a"},{"visual":"b"}]}); library.to_film(ctx,eid); c=ctx["cast"][0]; wav=c["sample"]["wav"]; assert c["sample"]["air"] and c["voice"]=="" and (OUT/wav).is_file() and len(c["looks"])==3 and c["base"]==c["image"]
    library.looks_to_film(ctx,c["id"]); assert c["sample"]["wav"]==wav; looks.ambience(j,eid); library.looks_to_film(ctx,c["id"]); assert c["sample"]["wav"]!=wav
    keep=library.from_film(ctx,c["id"]); assert keep["id"]==eid and keep["sample"]["air"]; c["sample"]=None; assert library.from_film(ctx,c["id"])["sample"]  # a film without it does not take it from the library
    kept.ambience_drop(eid); assert library.get(eid)["sample"] is None
    try: looks.heard(library.put(name="Bo",kind="person")["id"]); assert 0
    except ValueError: pass
    # the picture in the library counts: only when the film has another one are its scenes drawn again
    one_=ctx["scenes"][0]; one_.update(cast=[c["id"]],image="x.png"); library.base_to_film(ctx,c["id"]); assert one_["image"]=="x.png"; (OUT/c["image"]).write_bytes(b"retouched"); library.base_to_film(ctx,c["id"]); assert one_["image"] is None and (OUT/c["image"]).read_bytes()==b"room" and c["base"]==c["image"]
    # a thing: drawn, or turned on the one model that is kept beside it
    cup=library.put(image=base,name="Cup",kind="object")["id"]; x=looks.make(j,cup,["Back"])["looks"][-1]; assert x["made"] and "from behind" in asked[-1][0]
    has,M.has=M.has,lambda k: True; mine=(P.cutout,solid.make,solid.dress,solid.look,solid.read,solid.write,solid.outline); did=[]; good=[(0,0),None]
    P.cutout=lambda a,b: b; solid.make=lambda a,b: did.append("made") or b.write_bytes(b"glb"); solid.dress=lambda *a,**k: good[0]; solid.look=lambda g,f,yaw,zoom: did.append((yaw,round(zoom,2))) or f.write_bytes(b"x") and None; solid.read=lambda f: f.is_file() and np.zeros((100,100,4),np.uint8); solid.outline=lambda i: (20,40,80,60); solid.write=lambda f,i: f.write_bytes(bytes(i)) and f
    a=looks.make(j,cup,["Back"])["looks"][-1]; library.put(cup,name="Mug"); b=looks.make(j,cup,["Side"])["looks"][-1]; assert did==["made",(155,.5),(155,.7),(90,.5),(90,.7)] and not a["made"] and not b["made"],did
    assert looks.make(j,cup,["Opened"])["looks"][-1]["made"] and len(did)==5; good[:]=[None]; new=TMP/"new2.png"; new.write_bytes(b"cup2"); library.put(cup,new); assert not list(library.folder(cup).glob("small/*.glb")); assert looks.make(j,cup,["Side"])["looks"][-1]["made"] and did[5:]==["made"]  # a model that is not like the picture is not used
    P.cutout,solid.make,solid.dress,solid.look,solid.read,solid.write,solid.outline=mine; M.has=has
    # the writer is asked for places and things apart from people
    ada=library.put(name="Ada",kind="person",image=base,looks=[{"name":"Ill","file":base}]); plan=planner.normalize_plan({"title":"t","style":"s","cast":[{"name":"Ada","look":"a"},{"name":"Kiosk","look":"b","kind":"place"}],"scenes":[{"visual":"Ada in the Kiosk at night","cast":["Ada","Kiosk"]},{"visual":"The next noon","cast":["Kiosk"]}]}); asked.clear()
    planner._llm_chat=lambda m,**k: asked.append(m[1]["content"]) or json.dumps({"1":{"Ada":"Ill"},"2":{}} if "people" in m[1]["content"] else {"1":{"kiosk":"night, rain (dark, wet)","Ada":None},"2":{"Kiosk":"as it is"}}); planner.who_wears(plan,[ada,library.get(eid)]); planner._llm_chat=chat
    assert plan["scenes"][1]["wears"]=={} and "- as it is (morning sun)\n- Night, Rain" in asked[1] and '{"1":{"Kiosk":"name of the picture"},"2":{"Kiosk":"name of the picture"}}' in asked[1],asked[1]
    assert len(asked)==2 and '"Kiosk"' not in asked[0] and '"Ada"' not in asked[1] and sorted(plan["scenes"][0]["wears"].values())==sorted([ada["looks"][0]["id"],night["id"]]),plan["scenes"]
    P.ff_size=size; library.faces.known=was

if __name__=="__main__": test_looks(); test_worn(); test_places(); shutil.rmtree(TMP,ignore_errors=True); print("looks self-check OK")
