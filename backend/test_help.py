"""The help: docs/help.md against the pages, and "Ask Slate" with a pretended writer. Run: python test_help.py"""
import json, re, shutil, threading, time
from pathlib import Path
from test_film import PORT, TMP, api, fake_engines  # first: it gives the films a folder of their own
import uvicorn, help, planner, server, setup
import pipeline as P
from web import jobs

WEB=Path(__file__).parent.parent/"frontend"
code="\n".join(f.read_text(encoding="utf-8") for f in [*WEB.glob("*.js"),WEB/"index.html"] if f.name!="help.js")

# ---- the text: every page has a part, and every step points at something the pages really have ----
ps=help.parts(); by={p["id"]:p for p in ps}
assert len(by)==len(ps), "two parts have the same id"
rooms=re.findall(r'\{id:"(\w+)",name:',(WEB/"home.js").read_text(encoding="utf-8"))
assert len(rooms)==12, rooms
pages=[*rooms,"home","storyboard","timeline","lines","form","work","library","brands","models","setup"]
for p in pages: assert by.get(p,{}).get("steps"), f"no guide for {p}"
places={"","#/","#/work","#/library","#/brands","#/models","#/setup",*("#/make/"+r for r in rooms)}
def there(at):
    for word in re.findall(r"#[\w-]+|\.[\w-]+|\[[^\]]+\]",at):
        name=word[1:]; attr=re.fullmatch(r"\[([\w-]+)=(\w+)\]",word)
        if word[0]=="#": ok=re.search(rf'id="{name}"',code)
        elif word[0]==".": ok=re.search(rf'class="[^"]*\b{name}\b',code)
        elif attr[1]=="data-act": ok=f'data-act="{attr[2]}"' in code
        elif attr[1]=="data-d": ok=re.search(rf'data-d="{attr[2]}"|data-d="\$\{{|\b{attr[2]}\b',code)
        else: ok=re.search(rf'name="{attr[2]}"|["\']{attr[2]}["\']',code)
        if not ok: return False
    return True
for p in ps:
    assert p["title"] and p["text"] and "<!--" not in p["text"] and "**" not in p["text"], p["id"]
    assert p["to"] in places, (p["id"],p["to"])
    ats=[s["at"] for s in p["steps"]]; assert len(set(ats))==len(ats), f"two steps of {p['id']} point at the same element"  # help.js knows a step by its element
    for s in p["steps"]: assert there(s["at"]), f"{p['id']}: nothing on the pages is {s['at']}"
assert not there("#nothinglikeit") and not there("[data-act=nothinglikeit]")
assert sum(len(p["text"]) for p in ps)<32000, "too long for the writer to read at once"  # about 8000 tokens, half of planner.LLM_CONTEXT

# ---- the parts that fit a question ----
assert help.matching("How do I put my logo on something?")[0]=="logo"
assert "export" in help.matching("Can I export for TikTok?")
assert help.matching("Is this private?")[0]=="private"
assert help.matching("xyzzy")==[]

# ---- the answer of the writer, which is not trusted ----
said=[]; heard=[]
def writer(messages,**k):
    heard.append(messages); a=said.pop(0)
    if isinstance(a,Exception): raise a
    return a
planner._llm_chat=writer
said[:]=[json.dumps({"answer":" Müzik odasını aç. ","known":True,"part":"music"})]
assert help.answer("Nasıl müzik yaparım?","home")=={"answer":"Müzik odasını aç.","known":True,"id":"music"}
assert "[music] Music" in heard[0][0]["content"] and heard[0][1]["content"].endswith("Nasıl müzik yaparım?") and "[home]" in heard[0][1]["content"]
said[:]=["no idea",'Sure: {"answer":"Yes.","known":"yes","part":"javascript:alert(1)"}']
assert help.answer("Hm?","<b>")=={"answer":"Yes.","known":False,"id":""} and "<b>" not in heard[-1][1]["content"]  # an unknown page and part do not count
said[:]=['{"answer":""}','[1]']
assert help.answer("Hm?") is None

# ---- the server: never beside a render, and with an answer in every case ----
fake_engines(); planner._llm_chat=writer; threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
for _ in range(50):
    try: api("GET","/films"); break
    except OSError: time.sleep(.2)
ready={"running":True,"has":True}; setup.writer=lambda: ready
freed=[]; P.release=lambda *a: freed.append(a)
def asked(q,**k):
    r=api("POST","/help/ask",{"question":q,**k})
    if "job_id" not in r: return r
    for _ in range(200):
        j=api("GET","/status/"+r["job_id"])
        if j["status"]!="running": break
        time.sleep(.02)
    assert j["status"]=="done", j; return j["result"]
assert {p["id"] for p in api("GET","/help")["parts"]}==set(by)
api("POST","/help/ask",{"question":"  "},fail=400)
heard.clear(); said[:]=['{"answer":"Open Music.","known":true,"part":"music"}']
assert asked("How do I make a song?",page="home")=={"answer":"Open Music.","known":True,"id":"music"} and len(freed)==1
said[:]=[OSError("refused")]
assert asked("Can I export for TikTok?")=={"parts":help.matching("Can I export for TikTok?"),"why":"writer"}
heard.clear(); freed.clear()
jobs.JOBS["b"*12]={"status":"running","step":"Rendering"}
assert asked("Is this private?")["why"]=="busy" and not heard and not freed  # the render keeps the graphics card
del jobs.JOBS["b"*12]; ready["has"]=False
assert asked("Is this private?")=={"parts":help.matching("Is this private?"),"why":"writer"} and not heard and not freed

shutil.rmtree(TMP,ignore_errors=True)
print("ok: help")
