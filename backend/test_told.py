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
print("what the models are told self-check OK")
