"""Self-check for looks.py: a look comes from the base picture, is measured, drawn again when it is somebody else or has not changed, and kept in the entry. Run: python test_looks.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_film import *
import faces, library, looks
from fastapi import HTTPException, UploadFile
from web import kept, jobs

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
    x=go(.95,.3,.94,ideas=["Thinner"]); assert x["alike"]==.3 and not x["still"]; x=go(.95,.95,.95,ideas=["Thinner"]); assert x["still"] and says("still")
    x=go(.95,ideas=["Winter coat"]); assert says("same") and "the same hair" in asked[0][0] and "same clothes" not in asked[0][0]  # another coat may leave the whole face as it is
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
    cup=library.put(name="Cup",kind="object",image=base)["id"]; bare=library.put(name="Bo",kind="person")["id"]; draw=lambda i=eid,ideas=(),words="",look="": kept.look_draw(i,list(ideas),words,"",look)
    refused(400,lambda: draw()); refused(400,lambda: draw(ideas=["Evil"])); refused(400,lambda: draw(cup,["Ill"])); refused(400,lambda: draw(bare,["Ill"])); refused(404,lambda: draw("0"*12,["Ill"])); refused(404,lambda: draw(look="ffffff"))
    jid=draw(ideas=["Festive"])["job_id"]
    while jobs.JOBS[jid]["status"]=="running": time.sleep(.05)
    shown=jobs.JOBS[jid]["result"]; assert shown["looks"][-1]["name"]=="Festive" and shown["looks"][-1]["file"].startswith(f"/library/{eid}/more/"),jobs.JOBS[jid]
    lid=shown["looks"][-1]["id"]; assert kept.look_change(eid,lid,{"name":"Wedding","file":"entry.json","id":"x"})["looks"][-1]["name"]=="Wedding" and library.get(eid)["looks"][-1]["file"]
    refused(404,lambda: kept.look_change(eid,"ffffff",{"name":"x"})); refused(400,lambda: kept.look_change(eid,lid,{"name":5})); assert len(kept.look_drop(eid,lid)["looks"])==n+1; refused(404,lambda: kept.look_drop(eid,lid))
    planner._llm_chat=chat

if __name__=="__main__": test_looks(); shutil.rmtree(TMP,ignore_errors=True); print("looks self-check OK")
