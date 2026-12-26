"""Self-check for painting over a part of a picture: what was not painted stays as it was to the last pixel, and the way through the HTTP API into a film, a poster, the library and the Picture room, with pretend engines. Run: python test_paint.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_film import *
import re
import cv2, numpy as np
import paint
from test_library import fetch, job
from test_logo import at, picture
from test_poster import many, cup, WORDS

png=lambda p: cv2.imencode(".png",p)[1].tobytes()
seen=lambda b: cv2.imdecode(np.frombuffer(b,np.uint8),cv2.IMREAD_UNCHANGED)
NEW=(255,0,255)
def noisy(w=1600, h=1000): return np.random.default_rng(1).integers(0,200,(h,w,3),np.uint8)
def dab(w, h, x, y, r): m=np.zeros((h,w),np.uint8); cv2.circle(m,(x,y),r,255,-1); return m
def pretend(asked):
    """klein draws everything anew in one colour, also what it was told to leave alone."""
    def klein(prompt,refs,w,h,part=None):
        asked.append({"words":prompt,"refs":[seen(Path(r).read_bytes()) for r in refs],"part":seen(Path(part).read_bytes()),"size":(w,h)}); return picture("klein.png",png(np.full((round(h/16)*16,round(w/16)*16,3),NEW,np.uint8)))
    P.klein=klein; P.in_english=lambda words: words

def test_only_the_part():
    asked=[]; pretend(asked); img=noisy(); m=dab(1600,1000,500,400,90); was=img.copy()
    out=paint.over(img,m,"a red scarf",TMP/"a"); assert out.shape==img.shape and (img==was).all()
    assert (out[m==0]==img[m==0]).all(),"a pixel that was not painted has changed"
    assert out[400,500].tolist()==list(NEW),"the middle is all new"
    edge=out[400,500-88].astype(int); assert (edge!=img[400,500-88]).any() and edge.tolist()!=list(NEW),("the edge is soft",edge)
    a=asked[0]; w,h=a["size"]; assert .9e6<w*h<1.2e6 and a["refs"][0].shape[:2]==a["part"].shape[:2] and a["part"].max()==255 and a["part"].min()==0 and "a red scarf" in a["words"],a["size"]
    assert (a["part"]>0).mean()>.05,"a small part is drawn large, not as a few dots of the whole picture"

def test_at_the_border_and_all_of_it():
    asked=[]; pretend(asked); img=noisy(700,2000); m=dab(700,2000,0,1999,60)
    out=paint.over(img,m,"grass",TMP/"b"); assert (out[m==0]==img[m==0]).all() and out[1999,0].tolist()==list(NEW),"no soft edge where the picture ends"
    whole=np.full((2000,700),255,np.uint8); assert (paint.over(img,whole,"grass",TMP/"b")==NEW).all()
    dot=dab(700,2000,300,300,1); out=paint.over(img,dot,"grass",TMP/"b"); assert (out[dot==0]==img[dot==0]).all() and (out[300,300]!=img[300,300]).any()

def test_taking_out():
    """klein must not see what has to go, else it draws it again."""
    asked=[]; pretend(asked); img=np.full((1000,1000,3),(200,180,160),np.uint8); cv2.circle(img,(500,500),50,(0,0,255),-1)
    paint.over(img,dab(1000,1000,500,500,70),"",TMP/"c"); ref=asked[0]["refs"][0].astype(int); assert not ((ref[...,2]>200)&(ref[...,1]<100)).any() and abs(ref-[200,180,160]).max()<25
    paint.over(img,dab(1000,1000,500,500,70),"a green ball",TMP/"c"); ref=asked[1]["refs"][0].astype(int); assert ((ref[...,2]>200)&(ref[...,1]<100)).any(),"with words it sees what is there: a hand is repaired, not invented"

def test_what_is_refused():
    for img,m in ((noisy(300,300),np.zeros((300,300),np.uint8)),(np.dstack([noisy(300,300),dab(300,300,150,150,90)]),dab(300,300,150,150,20))):
        try: paint.opened(picture("p.png",png(img)),picture("m.png",png(m)))
        except ValueError as e: assert len(str(e))>20; continue
        raise AssertionError("not refused")
    img,m=paint.opened(picture("p.png",png(np.dstack([noisy(300,200),np.full((200,300),255,np.uint8)]))),picture("m.png",png(dab(150,100,75,50,20)))); assert img.shape==(200,300,3) and m.shape==(200,300) and set(np.unique(m))=={0,255}
    assert paint.opened(picture("p.png",png(noisy(300,200)[...,0])),picture("m.png",png(dab(300,200,75,50,20))))[0].shape==(200,300,3)

def test_graph():
    """The real order to ComfyUI: noise only where it was painted, around what the picture is already."""
    sent=[]; was=P.comfy_run; P.comfy_run=lambda g,*a: sent.append(g) or "x"
    try:
        f=picture("g.png",png(noisy(320,320))); REAL_KLEIN("words",[f],320,320,part=f); REAL_KLEIN("words",[f],320,320)
    finally: P.comfy_run=was
    g,plain=sent; l=g[g["a"]["inputs"]["latent_image"][0]]; assert l["class_type"]=="SetLatentNoiseMask" and l["inputs"]["samples"]==["e0",0] and g[l["inputs"]["mask"][0]]["class_type"]=="LoadImageMask"
    assert plain[plain["a"]["inputs"]["latent_image"][0]]["class_type"]=="EmptyFlux2LatentImage"
    for x in g.values():
        for v in x["inputs"].values(): assert not isinstance(v,list) or v[0] in g,v

def test_everywhere():
    fake_engines(); HAVE.update(("references","cutout")); asked=[]; pretend(asked); P.cutout=lambda src,out: out.write_bytes(png(cup(True))) and out
    threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
    for _ in range(50):
        try: api("GET","/films"); break
        except OSError: time.sleep(.2)
    order=lambda fail=None,file=None,mask=None,**f: many("/paint",{k:v for k,v in (("file",file),("mask",mask)) if v},fail,**f); mine=noisy(800,600); m=dab(800,600,400,300,60)
    HAVE.discard("references"); order(400,png(mine),png(m),words="x"); HAVE.add("references")
    order(400,png(mine),png(m*0),words="x"); order(400,b"nothing",png(m)); order(400,png(mine),b"nothing"); order(404,mask=png(m),name="../secret.png"); order(404,mask=png(m),name="nobody.png"); assert not list(OUT.glob("*_*")),"nothing of a refused order stays"

    # an uploaded picture, and into the Picture room
    got=job(order(None,png(mine),png(m),words="a red scarf")); assert re.fullmatch(r"paint_[0-9a-f]{12}\.png",got) and [f.name for f in OUT.glob("*_*")]==[got] and "a red scarf" in asked[-1]["words"]
    new=seen(fetch("/outputs/"+got)); assert (new[m==0]==mine[m==0]).all() and new[300,400].tolist()==list(NEW)
    assert api("GET","/gallery")["items"]==[],"nothing is kept before the user says so"
    x=api("POST","/paint/keep",{"file":got,"title":"Mara, painted over"}); all_=api("GET","/gallery")["items"]; assert [(i["id"],i["kind"],i["title"]) for i in all_]==[(x["id"],"image","Mara, painted over")]
    api("POST","/paint/keep",{"file":"../x.png"},404); api("POST","/paint/keep",{"file":all_[0]["file"]},404)
    # one that is here already, and one painted over twice: the first change stays
    again=job(order(mask=png(dab(800,600,100,100,40)),name=all_[0]["file"])); two=seen(fetch("/outputs/"+again)); assert two[300,400].tolist()==list(NEW)==two[100,100].tolist() and "scarf" not in asked[-1]["words"]
    for n in range(11): f=OUT/f"paint_{n:012x}.png"; f.write_bytes(b"old"); os.utime(f,(1000+n,1000+n))
    last=job(order(None,png(mine),png(m))); left={f.name for f in OUT.glob("paint_*")}; assert len(left)==10 and {last,again,got}<=left and "paint_000000000000.png" not in left,left

    # the picture of a scene and of somebody in the cast; undo brings the old one back
    v=api("POST","/film",{"blank":True,"mode":"film","settings":{"fmt":"Custom","cw":320,"ch":192}}); to=f"/film/{v['fid']}/painted"; v=send(f"/film/{v['fid']}/upload",png(mine),scene=v["scenes"][0]["id"]); s=v["scenes"][0]
    got=job(order(mask=png(m),name=s["image"],words="a hat")); api("POST",to,{"scene":s["id"],"file":got,"of":"other.png"},409); api("POST",to,{"scene":"nobody","file":got,"of":s["image"]},404); api("POST",to,{"scene":s["id"],"file":"x.png","of":s["image"]},404)
    w=api("POST",to,{"scene":s["id"],"file":got,"of":s["image"]}); n=w["scenes"][0]; assert n["image"]!=s["image"] and n["own"]==s["own"] and seen(fetch("/outputs/"+n["image"]))[300,400].tolist()==list(NEW)
    b=api("POST",f"/film/{v['fid']}/back",{"to":w["was"]}); assert b["scenes"][0]["image"]==s["image"]

    # a poster: the picture is another one, and it stays where it was placed
    P.klein=lambda prompt,refs,w,h: picture("cup.png",png(cup())); P.picture=lambda *a,**k: picture("cup.png",png(cup())); r=many("/poster",{"file":png(cup())},topic="coffee",**WORDS); job(r); id=r["job_id"]; pretend(asked)
    d=api("POST",f"/poster/{id}",{"at":[.3,.4],"zoom":1.7}); assert d["pic"]==f"{id}.picture.png"; got=job(order(mask=png(dab(900,900,450,450,80)),name=d["pic"]))
    job(many(f"/poster/{id}/picture",{"file":fetch("/outputs/"+got)},placed=True)); d=api("GET",f"/poster/{id}"); assert (d["at"],d["zoom"])==([.3,.4],1.7) and seen(fetch("/outputs/"+d["pic"]))[450,450].tolist()==list(NEW)

    # somebody in the library
    e=many("/library",{"photo":png(mine)},name="Mara"); got=job(order(mask=png(m),name=e["image"],words="a scar")); assert seen(fetch("/outputs/"+got))[300,400].tolist()==list(NEW) and seen(fetch(e["image"]))[300,400].tolist()==mine[300,400].tolist()

    # a look of theirs: painting over the coat is not saying "this is them", which a photo of the user's own is
    import looks
    l=looks.keep(e["id"],"",name="Coat",words="coat",changes={"clothes":"coat"},how="",file=picture("look.png",png(mine)),of="",alike=.1,still=False,made=False,agreed=False)["looks"][0]; to=f"/library/{e['id']}/looks/{l['id']}"; mark=lambda x: x["looks"][0]["mark"]
    assert mark(next(x for x in api("GET","/library")["items"] if x["id"]==e["id"]))=="other"; assert mark(many(to+"/photo",{"file":png(mine)},painted=True))=="other"; assert mark(many(to+"/photo",{"file":png(mine)}))=="agreed"

REAL_KLEIN=P.klein
if __name__=="__main__":
    for t in (test_only_the_part,test_at_the_border_and_all_of_it,test_taking_out,test_what_is_refused,test_graph,test_everywhere): t(); print("ok:",t.__name__,flush=True)
    P.STOP.set(); shutil.rmtree(TMP,ignore_errors=True); os._exit(0)
