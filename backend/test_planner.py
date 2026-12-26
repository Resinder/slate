"""Self-check of what the writer's answer is turned into; needs no model. Run: python test_planner.py"""
import json, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import planner

def test_parse():
    sample = '''Here is the plan:
```json
{"style":"gritty noir, a one-eyed detective",
 "scenes":[
  {"visual":"A cat on a roof","continues":true,"motion":"Dolly In","seconds":"7","narration":"Kedi","music_mood":"jazz"},
  {"visual":"","motion":"orbit","seconds":5},
  {"visual":"A dog running","continues":"True","seconds":99}
]}
```
hope this helps!'''
    out = planner._parse_plan(sample)
    assert out is not None, out
    assert out["style"] == "gritty noir, a one-eyed detective", out
    sc = out["scenes"]
    assert len(sc) == 2, sc                                   # a scene without a picture is dropped
    assert sc[0]["motion"] == "dolly in", sc[0]
    assert sc[0]["seconds"] == 7, sc[0]
    assert sc[1]["visual"] == "A dog running", sc[1]
    assert sc[1]["seconds"] == 30, sc[1]                      # 99 is too long
    assert sc[1]["motion"] == "static", sc[1]
    assert (sc[0]["continues"], sc[1]["continues"]) == (False, True), sc   # the first scene has nothing to continue from
    # the cast is known by id: names in any spelling lead to it, someone without a look does not
    plan = planner.normalize_plan({"cast":[{"name":"robot","look":"small, rusty.","kind":"thing"},{"name":"Pier","look":"old","kind":"place"},{"name":"Ghost"},"junk"],
        "scenes":[{"visual":"The sea.","cast":[],"shot":"Wide","angle":"sideways","light":None},{"visual":"It wakes up.","cast":["ROBOT","robot","Nobody"]},{"visual":"It talks.","cast":["Pier"],"speaker":"Robot","how":"ill, afraid"},{"visual":"The end.","speaker":"narrator","how":"sad"}]})
    robot, pier = plan["cast"]; sc = plan["scenes"]
    assert (robot["name"],robot["look"],robot["kind"],pier["kind"]) == ("Robot","small, rusty","person","place"), plan["cast"]
    assert [s["cast"] for s in sc] == [[],[robot["id"]],[robot["id"],pier["id"]],[]] and [s["speaker"] for s in sc] == ["","",robot["id"],""], sc
    assert [s["how"] for s in sc] == ["","","ill, afraid",""], sc       # what happens to a character is heard; the narrator stays the same
    assert (sc[0]["shot"],sc[0]["angle"],sc[0]["light"]) == ("wide","",""), sc[0]
    lang=lambda x: planner.normalize_plan({"lang":x,"scenes":[{"visual":"The sea."}]})["lang"]; assert [lang(x) for x in ("tr","Turkish ","Klingon","",None)]==["tr","tr","","",""]
    # one scene for each of the user's pictures, in their order; the picture decides how it looks
    seen=[("a red door",0),("a girl",0),("a cat",0)]; answer=lambda n: __import__("json").dumps({"scenes":[{"visual":f"scene {i}" if i!=1 else "","shot":"wide","angle":"low","light":"neon","continues":True} for i in range(n)]})
    def plan_of(*answers):
        left=list(answers); planner._llm_chat=lambda *a,**k: left.pop(0); p=planner._plan("s","u",seen); return p and [s["visual"] for s in p["scenes"]], p, left
    got,p,left=plan_of(answer(3),"unused"); assert got==["scene 0","a girl","scene 2"] and left==["unused"], got
    assert all((s["shot"],s["angle"],s["light"],s["continues"])==("","","",False) for s in p["scenes"]), p
    assert plan_of(answer(4),answer(3))[0]==got and plan_of("no",answer(2))[0]==["scene 0","a girl","a cat"] and plan_of(answer(2),answer(5))[0]==got and plan_of("no","no")[0] is None
    seen[1]=("a dog runs",6.4); got,p,_=plan_of(answer(3)); assert got==["scene 0","a dog runs","scene 2"] and p["scenes"][1]["seconds"]==6 and p["scenes"][0]["seconds"]==5, p  # a video is what it is
    assert "2. FINISHED VIDEO, 6 seconds, room for at most 14 spoken words: a dog runs\n" in planner._pictures(seen); seen[1]=("a girl",0); assert "FINISHED" not in planner._pictures(seen)
    # who and what the user chose: first in the cast under their names and looks, and in every scene that is about them
    known=[{"name":"ada","kind":"person","look":"a girl"},{"name":"Cup+","kind":"object","look":""}]
    p=planner._parse_plan(__import__("json").dumps({"cast":[{"name":"Ada","look":"an old man","kind":"place"},{"name":"Bo","look":"a dog"}],"scenes":[{"visual":"ADA's hands lift the cup+, Bo sleeps"},{"visual":"Adam runs","cast":["Bo"]},{"visual":"Ada waves","cast":["Ada"]}]}),known=known)
    assert [(c["name"],c["kind"],c["look"]) for c in p["cast"]]==[("Ada","person","a girl"),("Cup+","object","Cup+"),("Bo","person","a dog")],p["cast"]
    ada,cup,bo=[c["id"] for c in p["cast"]]; assert [s["cast"] for s in p["scenes"]]==[[ada,cup],[bo],[ada]],p["scenes"]
    # the writer shortens a name: "Elif" is the "Elif Arslan" of the library and no second person
    elif_={"name":"Elif Arslan","kind":"person","look":"a woman of 34"}; js=__import__("json").dumps
    def names(known,cast,scenes): p=planner._parse_plan(js({"cast":[{"name":n,"look":"x","kind":k} for n,k in cast],"scenes":scenes}),known=known); by={c["id"]:c["name"] for c in p["cast"]}; return [*by.values()],[[by[i] for i in s["cast"]] for s in p["scenes"]],[[by.get(x["speaker"],"") for x in (s,*s["replies"])] for s in p["scenes"]]
    P_="person"; sc=lambda *cast,**k: {"visual":"By the sea","cast":[*cast],**k}
    assert names([elif_],[("Elif Arslan",P_),("Elif",P_),("Neighbor",P_),("The Boat","object")],[sc("Elif"),sc("Elif","Neighbor"),sc("Elif"),sc("Elif","The Boat")])[:2]==(["Elif Arslan","Neighbor","The Boat"],[["Elif Arslan"],["Elif Arslan","Neighbor"],["Elif Arslan"],["Elif Arslan","The Boat"]])
    kaya={**elif_,"name":"Elif Kaya"}; assert names([elif_,kaya],[("Elif",P_)],[sc("Elif")])[:2]==(["Elif Arslan","Elif Kaya","Elif"],[["Elif"]]) and names([elif_],[("Elif",P_),("Elif Kaya",P_)],[sc("Elif")])[1]==[["Elif"]]
    assert names([elif_],[("Bo",P_),("Elif",P_)],[sc(speaker="Bo",narration="Hi.",replies=[{"speaker":"Elif","narration":"Yes."},{"speaker":"ARSLAN","narration":"No."}])])[2]==[["Bo","Elif Arslan","Elif Arslan"]]
    assert names([elif_],[("Elif Arslan Hanim",P_)],[sc("Elif Arslan Hanim")])[1]==[["Elif Arslan"]] and names([{**elif_,"name":"Cemal Amca"}],[("Cemal",P_)],[sc("Cemal")])[1]==[["Cemal Amca"]]
    for other in ("Elif's mother","Mother of Elif","Mr Aslan","Elifnur"): assert names([{**elif_,"name":"Elif"}],[(other,P_)],[sc(other)])[1]==[[other]],other
    boat={"name":"Fishing Boat","kind":"object","look":"old"}; assert names([boat],[("The Boat","object"),("Fishing",P_)],[sc("The Boat","Fishing")])[1]==[["The Boat","Fishing"]]
    shows=lambda text,*known,cast=(): names([*known],cast,[{"visual":text}])[1][0]; assert shows("Elif opens the door",elif_)==["Elif Arslan"] and shows("Elif opens",elif_,kaya)==[] and shows("An old man sleeps. Old nets",{**elif_,"name":"Old Fisherman"})==[] and shows("Elif opens",elif_,cast=[("Elif Demir",P_)])==[]
    script=[{"seen":"","lines":[{"speaker":"ELIF","narration":"Hello.","how":"","off":off}],"text":"","sound":"","music":"","seconds":4,"cut":False} for off in (True,False)]; old=planner._llm_chat; planner._llm_chat=lambda *a,**k: js({"lang":"en","title":"T","style":"s","cast":[],"scenes":[{"scene":1,"visual":"An empty room"},{"scene":2,"visual":"A room"}]})
    p=planner.plan_script(script,known=[elif_]); planner._llm_chat=old; assert [c["name"] for c in p["cast"]]==["Elif Arslan"] and [len(s["cast"]) for s in p["scenes"]]==[0,1] and all(s["speaker"] for s in p["scenes"]),p
    assert planner._parse_plan('{"scenes":[]}',known=known) is None and planner._chosen([])==""
    for write in (planner.plan_film, planner.plan_ad):  # both ways of asking can be put together
        for dialogue in (False, True):
            asked = []; planner._plan = lambda s,u,*more: asked.append(u); write("A tale", 3, "Turkish", dialogue=dialogue)
            assert ('"speaker"' in asked[0]) == ('"replies"' in asked[0]) == dialogue and "Turkish" in asked[0] and "over the shoulder" in asked[0] and "{" in asked[0] and "picture 1" not in asked[0], asked
        write("", 3, seen=seen); assert planner.NO_WORDS in asked[1] and "\n1. a red door\n2. a girl\n3. a cat\n" in asked[1], asked[1]
        write("A tale", 3, known=known); assert '\n- "ada", person: a girl\n- "Cup+", object\n' in asked[2] and "already chosen" not in asked[0], asked[2]
    print("planner self-check OK")

def test_poster():
    """A post of several pictures: all of them are wanted, and the second answer may lack one."""
    import json
    old=planner._llm_chat; page={"head":"A  reason","text":"It is so.","call":None}; answer=lambda n: json.dumps({"head":"Three reasons","picture":"a cup","pages":[page]*n})
    def ask(pages, *answers):
        left,asked=list(answers),[]; planner._llm_chat=lambda m,**k: asked.append(m[1]["content"]) or left.pop(0)
        try: return planner.poster("a cup",pages=pages),left,asked[0]
        except RuntimeError: return None,left,asked[0]
    try:
        got,left,text=ask(1,answer(3),"unused"); assert got["pages"]==[] and left and "swipe" not in text and "{" in text,got
        got,left,text=ask(4,answer(3),"unused"); assert got["pages"]==[{"head":"A reason","text":"It is so.","call":""}]*3 and left and "4 pictures" in text and "other 3" in text,got
        assert len(ask(4,answer(2),answer(5))[0]["pages"])==3 and len(ask(4,"no",answer(2))[0]["pages"])==2 and ask(4,answer(0),answer(0))[0] is None
        assert ask(3,json.dumps({"head":"a","picture":"b","pages":"none"}),json.dumps({"head":"a","picture":"b","pages":["x",{},page]}))[0]["pages"]==[{"head":"A reason","text":"It is so.","call":""}]
    finally: planner._llm_chat=old

def test_sorted_out():
    old=planner._llm_chat; planner._llm_chat=lambda *a,**k: json.dumps({"who":"old man","height":"short","hair":"short white beard","marks":"old man"})
    try:
        assert planner.sorted_out("x","person",("who","height","hair","marks","rest"))=={"who":"old man","hair":"short white beard"}  # what is made of the words of another field is dropped
        both={"who":"old fisherman","rest":"an old fisherman who limps"}; planner._llm_chat=lambda *a,**k: json.dumps(both); assert planner.sorted_out("x","person",("who","hair","rest"))==both  # but never who it is
    finally: planner._llm_chat=old
def test_mood():
    assert [planner.normalize_scene({"music_mood":m})["music_mood"] for m in ("None","no music.","N/A",None," quiet, no music at first ")]==["","","","","quiet, no music at first"]

def test_ask():
    """Ollama is asked with a context size and gives the memory back; any other service gets the usual form."""
    import io, json, threading, time
    sent=[]; quiet=planner.meanwhile; base,real=planner.LLM_BASE,planner.urllib.request.urlopen
    say=lambda *lines: io.BytesIO(b"".join(json.dumps(x).encode()+b"\n" for x in lines)); part=lambda t,**more: {"message":{"content":t},"done":False,**more}; first=part("a "); last=part("b",done=True)
    def answer(r, timeout): sent.append((r.full_url,json.loads(r.data))); return say(first,last) if "11434" in r.full_url else say({"choices":[{"message":{"content":"b"}}]})
    planner.urllib.request.urlopen=answer
    try:
        assert planner._llm_chat([],as_json=True)=="a b"; planner.LLM_BASE="https://example.com/v1"; assert planner._llm_chat([],as_json=True)=="b"
        # what breaks off is no answer
        for lines,why in (((first,{"error":"out of memory"}),"out of memory"),((first,),"in the middle")):
            planner.urllib.request.urlopen=lambda r,timeout: say(*lines)
            try: planner.ollama("x:",{}); assert False
            except OSError as e: assert why in str(e), e
        def reset(r, timeout): raise ConnectionResetError(10054,"closed by the remote host")
        planner.urllib.request.urlopen=reset
        try: planner.ollama("x:",{}); assert False
        except OSError as e: assert "writer" in str(e) and "10054" not in str(e), e
        # it can be stopped while the model is still loading, and hears how much is written
        heard=[]; planner.meanwhile=lambda words=0: heard.append(words); planner.urllib.request.urlopen=lambda r,timeout: say(part("one two "),last); planner.ollama("x:",{}); assert max(heard)==2, heard
        class Stop(BaseException): pass
        def stop(words=0): heard.append(words); assert len(heard)<3; raise Stop
        hold=threading.Event(); planner.urllib.request.urlopen=lambda r,timeout: hold.wait(20) and say(last); heard.clear(); planner.meanwhile=stop; t=time.time()
        try: planner.ollama("x:",{}); assert False
        except Stop: assert time.time()-t<5
        hold.set()
    finally: planner.LLM_BASE,planner.urllib.request.urlopen,planner.meanwhile=base,real,quiet
    (u,o),(v,s)=sent; assert u.endswith(":11434/api/chat") and o["options"]["num_ctx"]==planner.LLM_CONTEXT and (o["keep_alive"],o["format"],o["think"])==(0,"json",False) and o["stream"] and o["options"]["num_predict"]>0, o
    assert v=="https://example.com/v1/chat/completions" and s["response_format"] and not {"options","think","format"}&set(s), s

if __name__ == "__main__":
    test_ask(); test_mood(); test_sorted_out(); test_poster(); test_parse()
