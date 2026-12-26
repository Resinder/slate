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
for p in ps:
    assert len(p["text"])<=3000, f"{p['id']} is too long: make two parts of it, the writer gets {help.SENT} at once"
    assert p["words"], f"{p['id']} has no list of words"

# ---- the parts that fit a question ----
assert help.matching("How do I put my logo on something?")[0]=="logo"
assert "export" in help.matching("Can I export for TikTok?")
assert help.matching("Is this private?")[0]=="private"
assert help.matching("xyzzy")==[]
QUESTIONS = [  # (what somebody asks, the parts that answer it)
 ("How do I put subtitles on my film?","text export"), ("Can I use my own voice as the narrator?","voice lips storyboard"), ("Why is it so slow?","waiting"),
 ("I deleted a film by mistake, can I get it back?","work"), ("How do I make a version for TikTok?","export"), ("My character looks different in the next scene","storyboard"),
 ("Can I use this for a paying client?","private models ad"), ("The program ran out of memory","trouble"), ("How can I open it on my phone?","setup"), ("How do I translate a video into German?","dub"),
 ("Filme altyazı nasıl eklerim?","text export"), ("Kendi sesimi kullanabilir miyim?","voice lips storyboard"), ("Film neden bu kadar uzun sürüyor?","waiting"),
 ("Yanlışlıkla sildiğim filmi geri getirebilir miyim?","work"), ("Müşteriden nasıl onay alırım?","review"), ("Videolarım internete yükleniyor mu?","private"),
 ("Karakterin saçını nasıl değiştiririm?","library"), ("Arka planı nasıl silerim?","picture"), ("Yeni sürüme nasıl geçerim?","renew"), ("Marka renklerimi nereye girerim?","brands"),
 # these came after the lists of words were written
 ("Bir şarkıya söz yazabilir miyim?","music"), ("Şişemi 3 boyutlu gösterebilir miyim?","object"), ("Eski bilgisayarımdaki filmleri yenisine nasıl taşırım?","export setup"),
 ("Ekran kartım boşta kalsın istiyorum","engines"), ("Dudaklar sesle uyuşmuyor","lips"), ("Civitai anahtarını nereye yazacağım?","models setup"),
 ("Müzik çok yüksek, nasıl kısarım?","score"), ("Can two people talk in one scene?","lips"), ("Where do I change the bottle's label?","object"),
 ("How much space do the models need?","setup models"), ("The voice says my name wrong","voice lips lines"), ("Can I make a post with several pictures?","poster")]
for q,right in QUESTIONS: assert set(right.split())&set(help.matching(q)), (q,right,help.matching(q))  # also without the writer, which shows three
assert help.matching("MUZIK")[0]==help.matching("müziğim")[0]=="music"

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
sent=lambda m: re.findall(r"(?m)^\[(\w+)\] ",m[0]["content"]); assert len(heard)==1 and 1<len(sent(heard[0]))<=help.SENT+1 and "home" in sent(heard[0]) and "setup" not in sent(heard[0])  # only what fits, and the page
said[:]=[json.dumps({"answer":"Müzik odasını aç.","known":True})]; assert help.answer("Nasıl müzik yaparım?","home")["id"]==help.matching("Nasıl müzik yaparım?")[0]  # no part named: the best fit
heard.clear(); said[:]=['{"words":["music","song"]}',json.dumps({"answer":"Öffne Music.","known":True,"part":"music"})]
assert help.answer("Wie komponiere ich?")["id"]=="music" and len(heard)==2 and sent(heard[1])[0]=="music"  # another language: the writer finds the words first
heard.clear(); said[:]=['{"answer":"Not covered.","known":false}','{"words":["phone"]}','{"answer":"Scan the code.","known":true,"part":"setup"}']
assert help.answer("Is there music in my pocket?")["id"]=="setup" and "setup" in sent(heard[2])  # the wrong parts: once more
said[:]=['{"answer":"Not covered.","known":false}','{"words":["xyzzy"]}']
assert help.answer("Is this private?")=={"answer":"Not covered.","known":False,"id":""} and not said  # nothing else fits: it says so
said[:]=["no words",'no idea','Sure: {"answer":"Yes.","known":"yes","part":"javascript:alert(1)"}']
assert help.answer("Hm?","<b>")=={"answer":"Yes.","known":False,"id":""} and "<b>" not in heard[-1][1]["content"]  # an unknown page and part do not count
said[:]=['{}','{"answer":""}','[1]']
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
