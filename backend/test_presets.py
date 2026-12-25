"""Self-check for presets through the HTTP API, with the fake engines of test_film.py. Run: python test_presets.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_film import *
import library, presets

def test_presets():
    config.DATA=TMP/"data"; fake_engines(); lib=lambda: api("GET","/library")["items"]; get=lambda: api("GET","/presets")["items"]
    threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
    for _ in range(50):
        try: assert get()==[]; break
        except OSError: time.sleep(0.2)
    save=lambda v,name,fail=None: api("POST","/presets",{"fid":v["fid"],"name":name},fail)
    small={"fmt":"Custom","cw":64,"ch":64,"sfx":False,"music":False}; make=lambda **b: api("POST","/film",{"synopsis":"a robot","settings":small,**b})

    # what belongs to the film stays there; a setting that is added later is kept without a change here
    assert set(presets.MINE)<=set(film.DEFAULTS)
    v=edit(make(),settings={"musicstyle":"jazz","accent":"#ff0000","lyrics":"la","title_text":"My film","dialogue":True,"card":True,"card_text":"Buy"},style="oil")
    p,=save(v,"  Mine ")["items"]; assert p["name"]=="Mine" and p["style"]=="oil" and p["voice"]=="" and p["settings"]=={k:x for k,x in v["settings"].items() if k not in presets.MINE}, p
    assert p["settings"]["musicstyle"]=="jazz" and p["settings"]["cw"]==64 and "lyrics" not in p["settings"] and lib()==[]

    # the narrator's voice goes to the library once, and is not renamed by another preset
    ctx=film.load(v["fid"]); (OUT/"n.wav").write_bytes(media("n.wav","-f","lavfi","-i","sine=d=3")); film.attach(ctx,"voice","",{"wav":"n.wav","name":"mine","sec":3}); film.save(ctx)
    p,=save(v,"MINE")["items"]; e,=lib(); assert p["voice"]=="lib:"+e["id"] and p["name"]=="MINE" and e["name"]=="MINE"
    q=save(v,"Ads")["items"][0]; assert q["name"]=="Ads" and q["voice"]==p["voice"] and [x["name"] for x in lib()]==["MINE"]

    # a new film from it
    w=make(style=q["style"],settings={"lang":"tr",**q["settings"],"voice":q["voice"]}); s=w["settings"]
    assert w["style"]=="oil" and w["narrator"]=="MINE" and (s["musicstyle"],s["lang"],s["lyrics"],s["card"],s["cw"])==("jazz","tr","",False,64), w
    assert make(style=" ")["style"]=="ink" and make(blank=True,style="oil")["style"]=="oil"

    # in a film that is rendered, and undone: the older values and the narrator bring everything back
    v=run(make()); assert v["status"]=="done" and not v["narrator"]; old=[v["style"],v["settings"]]
    w=edit(v,style="oil",settings={**q["settings"],"fmt":"Custom","cw":96}); w=api("POST",f"/film/{v['fid']}/bring",{"entry":e["id"],"voice":True}); assert w["narrator"]=="MINE" and "ok" not in states(w), states(w)
    x=edit(v,style=old[0],settings=old[1],narrator=False); assert x["status"]=="done" and x["narrator_file"] is None and x["scenes"]==v["scenes"], x
    x=edit(v,narrator=w["narrator_file"]); assert x["narrator"]=="MINE"; x=edit(v,narrator="../../x.wav"); assert x["narrator"]=="MINE"

    # how names are said: only the line a name stands in counts as not spoken yet, and it is as before without the entry
    names=lambda *items,fail=None: api("POST","/names",{"items":list(items)},fail); fresh=lambda: [(x["line"] or {}).get("fresh") for x in api("GET",f"/film/{v['fid']}")["scenes"]]
    s=v["scenes"]; s[0]["narration"],s[1]["narration"],s[2]["narration"]="Slate opens.","A door.","Good night."; v=run(edit(v,scenes=s)); assert v["status"]=="done" and len(s)>1 and all(fresh()),fresh()
    assert names({"write":"Slate","say":"Slayt"})["items"]==api("GET","/names")["items"]==[{"write":"Slate","say":"Slayt","lang":""}]; assert fresh()==[False]+[True]*(len(s)-1),fresh()
    names({"write":"Slate"},fail=400); assert not fresh()[0]; names(); assert all(fresh()) and api("GET",f"/film/{v['fid']}")["status"]=="done"

    # names, a voice that is gone, and what is refused
    save(v,"  ",400); save({"fid":"0"*12},"x",404); api("POST","/presets",{"id":q["id"],"name":"mine"},400); api("POST","/presets",{"id":"../x","name":"y"},404); api("POST","/presets",{"id":q["id"],"name":""},400)
    assert [x["name"] for x in api("POST","/presets",{"id":q["id"],"name":"zoo"})["items"]]==["MINE","zoo"]
    api("DELETE","/library/"+e["id"]); assert [x["voice"] for x in get()]==["",""]
    api("POST",f"/deleted/{e['id']}/restore",{}); assert [x["voice"] for x in get()]==["lib:"+e["id"]]*2  # and the presets have their voice again
    api("DELETE","/library/"+e["id"])
    api("DELETE","/presets/"+p["id"]); api("DELETE","/presets/nope"); assert [x["name"] for x in get()]==["zoo"]
    b=next(x for x in api("GET","/deleted")["items"] if x["id"]==p["id"]); assert (b["kind"],b["title"])==("preset","MINE"),b
    api("POST","/presets",{"id":q["id"],"name":"mine"}); api("POST",f"/deleted/{p['id']}/restore",{}); assert sorted(x["name"] for x in get())==["MINE 2","mine"] and p["id"] in [x["id"] for x in get()]  # its name was taken since
    api("POST",f"/deleted/{p['id']}/restore",{},fail=404)
    (config.DATA/"presets.json").write_text("{",encoding="utf-8"); assert get()==[]; save(v,"x"); aside,=config.DATA.glob("presets.damaged-*.json"); assert aside.read_text()=="{" and len(get())==1 and str(aside) in api("GET","/health")["broken"]  # never written over, and told

if __name__ == "__main__":
    test_presets(); shutil.rmtree(TMP,ignore_errors=True); print("presets self-check OK")
