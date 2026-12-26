"""Self-check of what the models are told, part by part: the page shows what is sent, and the user can say a part differently. `python test_told.py`"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config, scratch; TMP=scratch.folder(); config.DATA=TMP/"data"; config.OUTDIR=TMP/"out"; config.COMFY_IN=TMP/"in"; config.OUTDIR.mkdir(); config.COMFY_IN.mkdir()
import film, motion, planner, pipeline as P

film.models.has=lambda sid: False
KAYA={**film.new_member(kind="person",name="Kaya",look="a boxer in red shorts."),"id":"aaaaaa"}
def ctx(*scenes, **st): return {"fid":"0"*12,"style":"ink","cast":[KAYA],"mode":"film","settings":{**film.DEFAULTS,**st},"scenes":list(scenes)}
def scene(sid="bbbbbb", **k): return {**film.new_scene(sid),**planner.normalize_scene({"visual":"Kaya in the ring.","cast":["aaaaaa"],"light":"neon","ending":"he falls",**k})}
def parts(c, k, i=0): return {x["part"]:x for x in film.tells(c,i)[k]["parts"]}
def own(**k): return {p:{"text":t,"of":of} for p,(t,of) in k.items()}

# every part that is sent is on the list, in the order in which it is said, and nothing on it is not sent
for more in ({},{"action":"He punches"},{"shot":"medium","angle":"low","lens":"macro","motion":"dolly in"},{"stage":[{"id":"a","who":"aaaaaa","pose":"fight"}],"stage_end":[{"id":"a","who":"aaaaaa","pose":"sit"}]}):
    s=scene(**more); c=ctx(s)
    for k,text in (("picture",film.prompt(c,s,still=True)),("movement",film.prompt(c,s))):
        said=[x["text"] for x in parts(c,k).values() if x["text"]]; at=[text.find(x.rstrip(" .")) for x in said]; assert min(at)>=0 and at==sorted(at),(k,at,said,text)
        left=text
        for x in sorted(said,key=len,reverse=True): left=left.replace(x.rstrip(" ."),"",1)
        assert not left.replace("in the end:","").replace("In the end:","").strip(" .,"),(k,left)
c=ctx(scene()); got=film.tells(c,0); assert got["picture"]["after"]==P.FINE.strip(" ,") and got["movement"]["after"]==motion.TAIL.strip(" ,")
# what is on Automatic is on the list without words: the model decides
assert parts(c,"picture")["lens"]["slate"]=="" and parts(c,"picture")["light"]["text"]

# said differently, left out, and what it stood in for has changed since
s=scene(reworded=own(visual=("Kaya lands a punch on the chin.","Kaya in the ring"),look_aaaaaa=("","x"))); c=ctx(s)
for still in (True,False): t=film.prompt(c,s,still=still); assert "lands a punch on the chin" in t and "in the ring" not in t and "red shorts" not in t and ".." not in t and ".," not in t,t
p=parts(c,"picture"); assert p["visual"]["mine"] and not p["visual"]["moved"] and p["look_aaaaaa"]["moved"] and p["look_aaaaaa"]["text"]=="" and "red shorts" in p["look_aaaaaa"]["slate"]
s=scene(action="He punches",reworded=own(camera=("The camera shakes",""),action=("","He punches"))); t=film.prompt(ctx(s),s); assert t.startswith("The camera shakes. ") and "in the ring" in t and film.tail(ctx(s),s)==motion.TAIL,t  # nothing moves by words: the whole scene is told again
# words for something that is not said say nothing
s=scene(reworded=own(lens=("fisheye",""))); assert "fisheye" not in film.prompt(ctx(s),s)

# only what the server knows is kept
assert planner.reworded({"visual":{"text":" a ","of":3},"look_zzz":{"text":"a"},"no":{"text":"a"},"light":"x","lens":{"text":None}})=={"visual":{"text":"a","of":"3"}} and planner.reworded([1])=={} and scene()["reworded"]=={}

# the picture, or only the movement, is out of date; a page or a tool from before that does not know of it changes nothing
def edited(s, **k): c=ctx(s); s.update(image="a.png",takes=[{"clip":"a.mp4","image":"a.png"}],take=0); film.edit(c,{"scenes":[{**s,**k}]}); return c["scenes"][0]
x=edited(scene(),reworded=own(visual=("a","b"))); assert x["stale"] and x["image"] is None
x=edited(scene(),reworded=own(camera=("a","b"))); assert x["stale"] and x["image"]=="a.png"
x=edited(scene()); assert not x["stale"] and x["image"]=="a.png"
s=scene(reworded=own(visual=("a","b"))); c=ctx(s); film.edit(c,{"scenes":[{k:v for k,v in s.items() if k!="reworded"}]}); assert c["scenes"][0]["reworded"]==own(visual=("a","b"))
# where no model is asked, the page says why
assert film.tells(ctx(scene(photo=True)),0)["movement"]=={"none":"photo"} and film.tells(ctx(scene(),{**scene("cccccc"),"continues":True}),1)["picture"]=={"none":"before"} and film.tells(ctx({**scene(),"own":True}),0)["picture"]=={"none":"own"}

# a picture is drawn from English words, whatever language the film is written in
import json
P.release=lambda engine: LOG.append("release"); LOG=[]; WORDS={"Kaya ip atlıyor":"Kaya is skipping rope","kırmızı şortlu boksör":"a boxer in red shorts","ringin ortasında":"in the middle of the ring","mürekkep":"ink","Kaya yere düşer":"Kaya falls down","Kaya torbaya vuruyor":"Kaya punches the bag"}
def writer(texts,names): LOG.append(list(texts)); assert names==["Kaya"]; return {x:WORDS[x] for x in texts if x in WORDS}
def first(words,model,w,h,tag,*lora): LOG.append(words); f=config.COMFY_IN/f"{tag}.png"; f.write_bytes(b"x"); return f.name
real,planner.seen_in_english=planner.seen_in_english,writer; P.first_frame=first; P.image_models=lambda lora="":["m"]
def turkish(sid="bbbbbb",**k): return scene(sid,**{"visual":"Kaya ip atlıyor.","blocking":"ringin ortasında","ending":"Kaya yere düşer",**k})
def film_of(*s): return {**ctx(*s),"fid":"1"*12,"auto_model":"m","style":"mürekkep","cast":[{**KAYA,"look":"kırmızı şortlu boksör."}]}
c=film_of(turkish(),turkish("cccccc",visual="Kaya torbaya vuruyor.")); a,b=c["scenes"]; was=[film.told(c,s) for s in (a,b)],film.same_key(c); video=film.prompt(c,a); seen=film.describe(c,a)
assert film.tells(c,0)["picture"]["later"] and "ip atlıyor" in parts(c,"picture")["visual"]["text"]
film.stills({},c,[a,b]); asked=[x for x in LOG if isinstance(x,list)]; assert len(asked)==1 and len(asked[0])==5 and LOG.index(asked[0])==2,LOG  # one question, before the first picture; nothing twice
one,two=LOG[3:]; assert all(x in one for x in ("ink","Kaya is skipping rope. in the middle of the ring. Kaya: a boxer in red shorts",film.LIGHTS["neon"])) and "punches the bag" in two and "atlıyor" not in one+two,LOG
p=parts(c,"picture"); assert p["visual"]["text"]=="Kaya is skipping rope" and p["visual"]["slate"]=="Kaya ip atlıyor" and not p["visual"]["mine"] and p["look_aaaaaa"]["text"]=="Kaya: a boxer in red shorts" and not film.tells(c,0)["picture"]["later"]
# nothing is out of date by it, the video and the checker get the words as before, and it is kept with the film
assert was==([film.told(c,s) for s in (a,b)],film.same_key(c)) and film.mark(c)==film.mark({**c,"english":{}}) and film.prompt(c,a)==video and film.describe(c,a)==seen and film.load(c["fid"])["english"]["mürekkep"]=="ink"
LOG.clear(); a["image"]=None; film.stills({},c,[a]); assert LOG==[one],LOG
# words the user said differently stay as they are, and nobody is asked about what they stand in for
s=turkish(reworded=own(visual=("Kaya dans ediyor","Kaya ip atlıyor"))); c=film_of(s); LOG.clear(); film.stills({},c,[s]); assert "Kaya ip atlıyor" not in LOG[2] and "Kaya dans ediyor" in LOG[3] and "red shorts" in LOG[3],LOG
# a name that is new in the cast has to be in the English too
c=film_of(turkish()); c["english"]={"Kaya ip atlıyor":"the boxer is skipping rope"}; assert film.english(c,"Kaya ip atlıyor") is None
# the last picture: its key is the user's words, so one from before stays
c=film_of(turkish()); s=c["scenes"][0]; drew=[]; film.models.has=lambda sid: sid=="references"; film.drawn=lambda draw,w,h: draw(w,h); P.klein=lambda words,refs,w,h: drew.append(words) or config.COMFY_IN/"a.png"; (config.COMFY_IN/"a.png").write_bytes(b"x")
film.end_picture({},c,s,config.COMFY_IN/"a.png"); assert "Now: Kaya falls down." in drew[0] and s["endkey"][0]=="Kaya yere düşer.".rstrip("."),(drew,s["endkey"]); film.end_picture({},c,s,config.COMFY_IN/"a.png"); assert len(drew)==1
film.portrait({},c,c["cast"][0]); assert drew[1].startswith("ink, a boxer in red shorts seen from head to knees"),drew; film.models.has=lambda sid: False
# English is not asked about, nor what is only a name. No writer: the words as they are, and one question for the whole job
assert film.english(c,"A man with a glove.")=="A man with a glove" and film.english(c,"Kaya")=="Kaya" and film.english(c,"Kaya ring kenarinda") is None
planner.seen_in_english=lambda texts,names: LOG.append(list(texts)) or {}; c=film_of(turkish(),turkish("cccccc")); LOG.clear(); j={}
for s in c["scenes"]: film.stills(j,c,[s])
assert sum(isinstance(x,list) for x in LOG)==1 and "Kaya ip atlıyor" in LOG[-1] and film.tells(c,0)["picture"]["later"],LOG
# the writer: what it leaves out, or loses the name of, is asked about once more
said=[]; answers=[{"0":"The boxer jumps.","1":" red   gloves. "},{"0":"Kaya jumps"}]; chat=planner._llm_chat; planner._llm_chat=lambda m,**k: said.append(m[1]["content"]) or "Here: "+json.dumps(answers.pop(0))
assert real(["Kaya'nın ipi","kırmızı eldiven"],["Kaya","Gölge"])=={"Kaya'nın ipi":"Kaya jumps","kırmızı eldiven":"red gloves"} and "eldiven" not in said[1] and "Gölge" in said[0],said
answers=[[1],{"0":5}]; assert real(["ip"],[])=={}
def nobody(*a,**k): said.append(1); raise OSError("refused")
said.clear(); planner._llm_chat=nobody; assert real(["ip"],[])=={} and said==[1]; planner._llm_chat=chat; planner.seen_in_english=real
print("what the models are told self-check OK")
