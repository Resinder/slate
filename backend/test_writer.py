"""Self-check of what the writer may do to a storyboard, with a made-up writer and the fake engines of test_film.py. Run: python test_writer.py"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_film import *
import writer

def story():
    ctx=film.create("A tale","film","",{"lang":"tr"},planner.normalize_plan({"style":"ink","cast":[{"name":"Rıza","look":"old man"},{"name":"Ada","look":"a girl"}],"scenes":[
        {"visual":"Morning. Rıza opens a door.","cast":["Rıza"],"speaker":"Rıza","narration":"Kim o?","light":"golden hour","shot":"wide"},
        {"visual":"Ada waits.","cast":["Ada"],"continues":True},{"visual":"They walk.","cast":["Ada","Rıza"],"continues":True}]}))
    return ctx,[s["id"] for s in ctx["scenes"]],{c["name"]:c["id"] for c in ctx["cast"]}

def answers(*texts):
    asked=[]; texts=list(texts)
    def chat(messages,**k):
        asked.append(messages[1]["content"]); x=texts.pop(0)
        if isinstance(x,Exception): raise x
        return x if isinstance(x,str) else json.dumps(x)
    planner._llm_chat=chat; return asked
def refused(words, *a, **k):
    try: writer.rewrite(*a,**k)
    except RuntimeError as e: assert words in str(e),e; return
    raise AssertionError("not refused")

def test_scene():
    ctx,ids,who=story(); before=json.dumps(ctx)
    # only what is different counts: not a repeated field, an unknown choice or a value of the wrong kind
    asked=answers({"visual":"Night. Rıza opens a door.","light":"Moonlight","shot":"gigantic","angle":None,"blocking":{"a":1},"cast":["rıza"],"narration":"Kim o?","id":"x","takes":[1]})
    got=writer.rewrite(ctx,"gece olsun",ids[0])
    assert got==[{"id":ids[0],"set":{"visual":"Night. Rıza opens a door.","light":"moonlight"}},*({"id":i,"set":{}} for i in ids[1:])], got
    assert all(x in asked[0] for x in ("gece olsun","Turkish","Rıza (person): old man","Ada waits.","ink")) and who["Ada"] not in asked[0] and "They walk" not in asked[0], asked
    answers({"visual":" morning, Rıza opens a door","seconds":"9"}); assert writer.rewrite(ctx,"longer",ids[0])[0]["set"]=={"seconds":9}
    # who speaks is seen; nobody from the cast is the narrator
    answers({"speaker":"Rıza"}); assert writer.rewrite(ctx,"x",ids[1])[1]["set"]=={"cast":[who["Rıza"],who["Ada"]],"speaker":who["Rıza"]}
    answers({"speaker":"narrator"}); assert writer.rewrite(ctx,"x",ids[0])[0]["set"]=={"speaker":""}
    # the answers of others: names lead to the cast, who answers is seen, empty ones are none
    asked=answers({"replies":[{"speaker":"ada","narration":"Benim.","how":"afraid"},{"speaker":"Tom","narration":"Ben de."},{"speaker":"Ada","narration":""},"junk"]}); got=writer.rewrite(ctx,"Ada answers",ids[0])[0]["set"]
    assert sorted(got.pop("cast"))==sorted(who.values()) and got=={"replies":[{"speaker":who["Ada"],"narration":"Benim.","how":"afraid"},{"speaker":"","narration":"Ben de.","how":""}]}, got
    ctx["scenes"][0]["replies"]=got["replies"]; asked=answers({"replies":[]}); assert writer.rewrite(ctx,"x",ids[0])[0]["set"]=={"replies":[]} and '"speaker": "Ada"' in asked[0], asked; ctx["scenes"][0]["replies"]=[]
    # one more try, then a plain message
    asked=answers("no JSON",'```json\n{"how":"angry"}\n```'); assert writer.rewrite(ctx,"x",ids[0])[0]["set"]=={"how":"angry"} and len(asked)==2
    asked=answers({"shot":"wide","visual":""},{"seconds":"soon"}); refused("other words",ctx,"x",ids[0]); assert len(asked)==2
    asked=answers(OSError("refused")); refused("Ollama",ctx,"x",ids[0]); assert len(asked)==1 and json.dumps(ctx)==before

def test_add():
    ctx,ids,who=story(); new={"visual":"A cat looks up.","cast":["Ada","Tom"],"narration":"Bir kedi.","continues":"true","motion":"orbit"}
    asked=answers({"visual":""},new); got=writer.rewrite(ctx,"a cat",ids[0],add=True); made=got[1]["set"]; assert len(asked)==2 and "a cat" in asked[1]
    assert [g.get("id") for g in got]==[ids[0],None,*ids[1:]] and (made["visual"],made["cast"],made["continues"],made["motion"],made["seconds"])==("A cat looks up.",[who["Ada"]],True,"orbit",5), got
    assert [g["set"] for g in got[2:]]==[{"continues":False},{}], got  # it went on from a scene that is not before it any more
    answers(new); assert "id" not in writer.rewrite(ctx,"",ids[2],add=True)[3]

def test_script():
    ctx,ids,who=story(); n=lambda got: [ids.index(g["id"])+1 if "id" in g else "new" for g in got]
    answers({"scenes":[{"scene":1,"speaker":"","narration":"Kapı açıldı."},{"scene":"2"},{"scene":3,"visual":"They walk"}],"removed":[]})
    got=writer.rewrite(ctx,"Rıza should not speak"); assert n(got)==[1,2,3] and [g["set"] for g in got]==[{"speaker":"","narration":"Kapı açıldı."},{},{}], got
    # a scene the writer forgot stays in its place; only "removed" removes
    asked=answers({"scenes":[{"scene":2},{"visual":"Ada waits."}]},{"scenes":[{"scene":2,"how":"sad"},{"scene":"new","visual":"Rain."}]}); assert n(writer.rewrite(ctx,"x"))==[1,2,"new",3]
    answers({"scenes":[{"scene":1}],"removed":[2]}); assert n(writer.rewrite(ctx,"x"))==[1,3]
    answers({"scenes":[{"scene":3},{"scene":3},{"scene":1},"junk"],"removed":[2]}); got=writer.rewrite(ctx,"x"); assert n(got)==[3,1] and got[0]["set"]=={"continues":False}, got
    answers({"scenes":[],"removed":[1,2,3]},{"scenes":[{"scene":1},{"scene":2},{"scene":3}]}); refused("other words",ctx,"x")
    answers({"scenes":[{"scene":1},{"visual":""}]},{"scenes":None}); refused("other words",ctx,"x")

def test_translate():
    ctx,ids,who=story(); a,b,c=ctx["scenes"]; b["replies"]=[{"speaker":who["Ada"],"narration":"Benim, "*12,"how":"sad"},{"speaker":"","narration":"","how":""}]; c["text"]="Son"; ctx["settings"].update(card_text="Son",captions_lang="de")
    before=json.loads(json.dumps(ctx)); lines=lambda: [x["narration"] for s in ctx["scenes"] for x in (s,*s["replies"])]
    # the line that is too long is asked for once more, in fewer words, and the shorter one is taken; words on the picture that are the same are asked for once
    asked=answers({"0":"Wer ist da?","1":"Ich bin es. "*20},{"0":"Ich bin es, Ada."},{"0":"Ende"}); writer.translate(ctx,"de"); st=ctx["settings"]
    assert lines()==["Wer ist da?","","Ich bin es, Ada.","",""] and (c["text"],st["card_text"],st["title_text"],st["lang"],st["captions_lang"])==("Ende","Ende","","de",""), ctx
    assert len(asked)==3 and "German" in asked[0] and "Kim o?" in asked[0] and "Kim o?" not in asked[1] and "Son" in asked[2], asked
    for x in (ctx,before):
        for s in x["scenes"]: [y.pop("narration") for y in (s,*s["replies"])]; s.pop("text")
        for k in ("lang","captions_lang","card_text"): x["settings"].pop(k)
    assert ctx==before   # nothing else is touched
    # a recording of the user's own stays, and a film without words needs no writer
    ctx,ids,who=story(); (OUT/"own.wav").write_bytes(b"x"); ctx["scenes"][0]["narr"]={"own":"me.wav","wav":"own.wav","sec":1,"key":0}; asked=answers(); writer.translate(ctx,"de"); assert not asked and lines()[0]=="Kim o?"
    ctx,ids,who=story(); answers("no","no")
    try: writer.translate(ctx,"de"); raise SystemExit("translated without an answer")
    except RuntimeError as e: assert "Ollama" in str(e)

def test_openings():
    ctx,ids,who=story(); before=json.dumps(ctx); new=lambda way,visual,**k: {"way":way,"visual":visual,**k}
    # nothing that is there already, nothing twice, nothing without a picture; at least two to choose from
    asked=answers({"openings":[new("A question","morning, rıza opens a door",narration="Kim o?"),new("Rain","Rain.")]},
                  {"openings":[new(" A question. ","A closed door",cast=["Ada","Tom"],continues=True),"junk",new("x",""),new("Again","a closed door!"),new("Same words","Rıza is seen from above.",narration="kim o"),new("","Rain."),new("Late","Night."),new("More","Snow.")]})
    got=writer.openings(ctx); assert [(g["name"],g["set"]["visual"]) for g in got]==[("A question","A closed door"),("Opening 3","Rain."),("Late","Night.")] and len(asked)==2, got
    assert got[0]["set"]["cast"]==[who["Ada"]] and not got[0]["set"]["continues"] and "They walk." in asked[0] and "Turkish" in asked[0] and json.dumps(ctx)==before, got

def test_post():
    ctx,ids,who=story(); ctx["settings"]["card_text"]="Son\n rıza.com"; ctx["cta"]="Abone ol"; before=json.dumps(ctx)
    asked=answers({"title":" ","words":"x"},{"title":' "Kapıda\n kim var?" ',"words":"Kapı çaldı.\n\n\n\nSonra?","tags":["#Kısa Film","kısafilm","2026","हिन्दी","a-b","x!","y","z"]})
    got=writer.post(ctx); assert got=={"title":"Kapıda kim var?","words":"Kapı çaldı.\n\nSonra?","tags":"#KısaFilm #हिन्दी #ab #x #y"}, got
    assert len(asked)==2 and json.dumps(ctx)==before and all(x in asked[0] for x in ("Turkish","Kim o?","They walk.","Son rıza.com","Abone ol","the ending away")), asked[0]
    ctx["mode"]="ad"; asked=answers({"title":"t"*200,"words":"w","tags":"#one #Two, two"}); got=writer.post(ctx); assert len(got["title"])==100 and got["tags"]=="#one #Two" and "the product" in asked[0], got
    answers({"title":"t","words":"w","tags":None}); assert writer.post(ctx)["tags"]==""

def test_poster():
    ctx,ids,who=story(); s=ctx["scenes"][1]; ctx["title"]="  Kapı  "; before=json.dumps(ctx)
    asked=answers({"head":"x","text":" "},{"head":"Something else","text":' "Kim  çaldı?" ',"call":"Buy"}); assert writer.poster(ctx,s)=={"head":"Kapı","text":"Kim çaldı?","call":""},"a film has its title on it"
    assert len(asked)==2 and json.dumps(ctx)==before and all(x in asked[0] for x in ("Turkish","Kim o?","this: Ada waits.","the ending away")) and '"call"' not in asked[0],asked[0]
    ctx.update(mode="ad",cta="Sipariş ver"); asked=answers({"head":"","text":"t"},{"head":"Taze","text":"Her sabah.","call":"Sipariş ver"}); assert writer.poster(ctx,s)=={"head":"Taze","text":"Her sabah.","call":"Sipariş ver"} and '"call":"..."}' in asked[0] and "Sipariş ver" in asked[0],asked[0]
    ctx.update(mode="film",title="t"*80); answers({"head":"Kapı","text":"t"}); assert writer.poster(ctx,s)["head"]=="Kapı","too long for a title"
    ctx.update(title="Somebody knocks at",synopsis="Somebody knocks at night."); answers({"head":"Kapı","text":"t"}); assert writer.poster(ctx,s)["head"]=="Kapı","half a synopsis is no title"

def test_api():
    """What the UI does with the answer: only a scene whose picture or movement changed is rendered again, and an older list brings everything back."""
    fake_engines(); threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
    for _ in range(50):
        try: api("GET","/films"); break
        except OSError: time.sleep(0.2)
    def asks(v, fail=None, **body):
        r=api("POST",f"/film/{v['fid']}/rewrite",body,fail)
        while r and (j:=api("GET",f"/status/{r['job_id']}"))["status"]=="running": time.sleep(0.05)
        return r and j
    def put(v, got): old={s["id"]:s for s in v["scenes"]}; return edit(v,scenes=[{**old.get(g.get("id"),{"id":"abc123"}),**g["set"]} for g in got])
    v=run(api("POST","/film",{"synopsis":"a robot","settings":{"fmt":"Custom","cw":64,"ch":64,"sfx":False,"music":False}})); a,b,c=v["scenes"]; assert v["status"]=="done"
    answers({"scenes":[{"scene":1,"narration":"Good evening.","how":"sad"},{"scene":2},{"scene":3,"visual":"a dead flower"}]})
    got=asks(v,wish="sadder")["result"]["scenes"]; assert api("GET",f"/film/{v['fid']}")["scenes"]==v["scenes"]
    w=put(v,got); assert states(w)==["ok","ok","stale"] and w["scenes"][0]["how"]=="sad" and w["scenes"][2]["takes"]==c["takes"], w
    w=edit(v,scenes=v["scenes"]); assert states(w)==["ok"]*3 and w["status"]=="done", w
    answers({"visual":"rain"}); w=put(v,asks(v,scene=a["id"],add=True)["result"]["scenes"]); assert states(w)==["ok","new","ok","ok"] and not w["scenes"][2]["continues"], w
    answers("no","no"); j=asks(v,wish="x",scene=a["id"]); assert j["status"]=="error" and "other words" in j["error"], j
    # another opening is a film of its own: only its first scene has to be made, and this film stays
    v=edit(v,scenes=v["scenes"])
    answers({"openings":[{"way":"A question","visual":"a closed door","narration":"Who is there?"},{"way":"Rain","visual":"rain"}]})
    r=api("POST",f"/film/{v['fid']}/openings",{})
    while (j:=api("GET",f"/status/{r['job_id']}"))["status"]=="running": time.sleep(0.05)
    one,two=j["result"]["openings"]; w=api("POST",f"/film/{v['fid']}/copy",{"opening":one["set"],"name":one["name"]}); assert w["title"]==f"{v['title']} (A question)" and states(w)==["new","ok","ok"], w
    assert w["scenes"][0]["narration"]=="Who is there?" and not w["scenes"][1]["continues"] and w["scenes"][2]["continues"]==c["continues"] and api("GET",f"/film/{v['fid']}")["scenes"]==v["scenes"], w
    CALLS.clear(); w=run(w); assert w["status"]=="done" and states(w)==["ok"]*3 and sum(x[0]=="clip" for x in CALLS)==1, CALLS
    api("POST",f"/film/{v['fid']}/copy",{"opening":{"seconds":"soon"}},fail=400); api("POST",f"/film/{'0'*12}/openings",{},fail=404)
    answers({"title":"Look","words":"A door.","tags":["door"]}); r=api("POST",f"/film/{v['fid']}/post",{})
    while (j:=api("GET",f"/status/{r['job_id']}"))["status"]=="running": time.sleep(0.05)
    assert j["result"]["post"]=={"title":"Look","words":"A door.","tags":"#door"}, j
    # it is kept with the film, also as the user changed it, and the film stays finished
    kept=lambda: api("GET",f"/film/{v['fid']}"); assert kept()["post"]==j["result"]["post"] and w["post"] is None
    api("POST",f"/film/{v['fid']}/post",{"post":{"title":"t"*200,"words":"Kapı","more":"x"}}); assert kept()["post"]=={"title":"t"*100,"words":"Kapı","tags":""} and kept()["status"]==w["status"]
    api("POST",f"/film/{v['fid']}/post",{"post":{"title":" "}}); assert kept()["post"] is None; api("POST",f"/film/{'0'*12}/post",{"post":{"title":"x"}},fail=404)
    asks(v,400,wish=" "); asks(v,404,wish="x",scene="../x"); asks(v,404,add=True)

def test_shorter():
    """After test_api: its server and its engines. A finished film as shorter ones: its takes stay, only the words and the lengths are new."""
    def asks(v, lengths, fail=None):
        r=api("POST",f"/film/{v['fid']}/shorter",{"lengths":lengths},fail)
        while r and (j:=api("GET",f"/status/{r['job_id']}"))["status"]=="running": time.sleep(0.05)
        return r and j
    said=["Hello there, my friend.","It walks all through the night and nobody sees it.","A flower stands in the snow."]
    v=api("POST","/film",{"synopsis":"a robot","settings":{"fmt":"Custom","cw":64,"ch":64,"sfx":False,"music":False}}); asks(v,[8],400)
    v=run(edit(v,scenes=[{**s,"seconds":6,"narration":t} for s,t in zip(v["scenes"],said)],settings={"card":True,"card_sec":3})); a,b,c=v["scenes"]; assert P.ff_dur(OUT/v["file"])>20
    for bad in ([],[2],[1000]): asks(v,bad,400)
    # the scenes stay in their order, whatever the answer does; one that is not there is no answer
    asked=answers({"scenes":[{"scene":9}]},{"scenes":[{"scene":3,"narration":" A  flower. "},{"scene":1,"narration":"Hello."},{"scene":3,"narration":"Again"}]},"no","no")
    r=asks(v,[10,6])["result"]; assert r["failed"]==[10] or r["failed"]==[6],r
    one,=r["versions"]; assert one=={"sec":6,"scenes":[{"id":a["id"],"narration":"Hello."},{"id":c["id"],"narration":"A flower."}]} and r["failed"]==[10] and "only 6 seconds" in asked[0] and "English" in asked[0],(r,asked[0])
    w=api("POST",f"/film/{v['fid']}/copy",{"shorter":one,"name":"6 seconds"}); assert w["title"]==f"{v['title']} (6 seconds)" and states(w)==["ok","ok"] and not w["scenes"][1]["continues"] and w["settings"]["card_sec"]==1,w
    w=run(w); assert not clips() and w["status"]=="done" and abs(P.ff_dur(OUT/w["file"])-6)<.15 and not any(s["lost"] for s in w["scenes"]),(CALLS,P.ff_dur(OUT/w["file"]))
    w=run(edit(w,scenes=[{**s,"trims":[[0,0]]*len(s["takes"])} for s in w["scenes"]])); assert P.ff_dur(OUT/w["file"])>12,"after that it is a film like any other"
    assert api("GET",f"/film/{v['fid']}")["scenes"]==v["scenes"]
    # too many words: each line gets its part of the room; and no version when that does not help
    long=lambda t: {"scenes":[{"scene":1,"narration":t},{"scene":3,"narration":"A flower."}]}
    asked=answers(long("Hello there, my friend, how good to see you again after this very long night. "),{"0":"Hello there, how good to see you.","1":"A flower."}); one,=asks(v,[6])["result"]["versions"]
    assert one["scenes"][0]["narration"]=="Hello there, how good to see you." and "fewer words" in asked[1],(one,asked[1:])
    answers(long("Hello. "*60),long("Hello. "*60)); j=asks(v,[6]); assert j["status"]=="error",j
    # the voice took longer than expected: it speaks faster instead of being cut off
    w=run(api("POST",f"/film/{v['fid']}/copy",{"shorter":{"sec":5,"scenes":[{"id":a["id"],"narration":"Hello there, my friend, how good to see you again after this night."}]}})); assert w["settings"]["speed"]>1 and not w["scenes"][0]["lost"],w
    for bad in ({"sec":6,"scenes":[]},{"sec":1,"scenes":one["scenes"]},{"sec":6,"scenes":[{"id":"nobody"}]},{"sec":6,"scenes":one["scenes"][:1]*2}): api("POST",f"/film/{v['fid']}/copy",{"shorter":bad},400)

def test_shorter_parts():
    """The sounds go with their scenes, and words that lips or a recording say stay as they are."""
    ctx,ids,who=story(); st=ctx["settings"]; st["narrate"]=True; (OUT/"t.mp4").touch(); (OUT/"r.wav").touch()
    for s in ctx["scenes"]: s.update(takes=[{"clip":"t.mp4","thumb":"t.png","image":None,"size":film.frame_size(ctx),"sec":10,"fps":st["fps"],"follows":None}],take=0)
    ctx["scenes"][0]["narr"]={"own":True,"wav":"r.wav","sec":3}; sound=lambda id,at,len: {"id":id,"wav":"r.wav","sec":60,"at":at,"from":0,"len":len,"vol":100,"talk":False,"fade":False}
    ctx["sounds"]=[sound("a",1,2),sound("b",12,2),sound("c",22,2),sound("d",0,30),sound("e",11,15)]
    film.shorten(ctx,{"sec":12,"scenes":[{"id":ids[0],"narration":"New"},{"id":ids[2],"narration":"Yürürler."}]})
    assert [s["narration"] for s in ctx["scenes"]]==["Kim o?","Yürürler."] and ctx["into"]==12
    assert [(x["id"],round(x["at"]),round(x["len"])) for x in ctx["sounds"]]==[("a",1,2),("c",12,2),("d",0,20),("e",10,10)],ctx["sounds"]
    long=film.shares(ctx,[3,1],12); assert abs(sum(long)-12)<.01 and long[0]>=3.5 and long[1]>=1.5,long
    assert film.shares(ctx,[3,1],2)==[film.least(ctx,0,3),film.least(ctx,1,1)] and film.shares(ctx,[3,1],100)==[10,10]

if __name__ == "__main__":
    test_scene(); test_add(); test_script(); test_translate(); test_openings(); test_post(); test_poster(); test_shorter_parts(); test_api(); test_shorter(); shutil.rmtree(TMP,ignore_errors=True); print("writer self-check OK")
