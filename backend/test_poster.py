"""Self-check for posters: the logo on any ground, colours, layout in every size, and the order and the editor through the HTTP API with the fake engines of test_film.py. Run: python test_poster.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_film import *
import io, re, zipfile
import cv2, numpy as np
import planner, poster, projects, writer
from test_library import fetch
from test_logo import at, done, picture
from web import posters

def cup(clear=False, side=900):
    """What a model would draw: a red cup on pale blue; clear: cut out."""
    p=np.full((side,side,3),(230,220,205),np.uint8); m=np.zeros((side,side),np.uint8)
    for x,c in ((p,(40,40,200)),(m,255)): cv2.ellipse(x,(side//2,side//2),(side//5,side//4),0,0,360,c,-1,cv2.LINE_AA)
    return np.dstack([p,m]) if clear else p
cv=lambda p: cv2.imencode(".png",p)[1].tobytes()
WORDS={"head":"Güne taze başla","text":"Her sabah yediden itibaren.","call":"Sipariş ver","small":"Kadıköy"}

def test_logo_on_ground():
    plain=np.full((300,500,3),255,np.uint8); cv2.circle(plain,(250,150),100,(20,20,20),-1); cv2.circle(plain,(250,150),50,(255,255,255),-1)
    m=poster.cleared(plain); assert abs(m.shape[1]-201)<4 and at(m,.02,.02)[3]==0 and at(m,.1,.5)[3]==255 and at(m,.5,.5)[3]==255,("the ground goes, the hole stays white",m.shape)
    photo=np.random.default_rng(1).integers(0,255,(200,300,3),np.uint8); assert poster.cleared(photo)[...,3].min()==255
    one=np.zeros((100,300,4),np.uint8); one[20:80,20:280]=(20,20,20,255); put=poster.mark(one); assert at(put("#ffffff"),.5,.5)==[20,20,20,255] and at(put("#101012"),.5,.5)==[255,255,255,255]
    on=poster.mark(m)("#0c0c0c"); assert on.shape[0]>m.shape[0] and at(on,.5,.04)[:3]==[255,255,255],"black and white: a plate, its drawing would be gone in one colour"
    # a yellow board with dark stripes and a dark name: on a dark ground the name turns white and the board stays; on white all stays
    for name,paper in (("Slate",False),("Slit",True),("Slate",True)):
        s=np.full((120,420,4),255,np.uint8); s[...,3]=255*paper; s[10:110,10:110]=(61,203,255,255)
        for x in (25,60): s[10:30,x:x+15]=(12,11,11,255)
        ink=np.zeros((120,420),np.uint8); cv2.putText(ink,name,(140,80),cv2.FONT_HERSHEY_SIMPLEX,2,255,9); ink=ink>127; s[ink]=(12,11,11,255); s=poster.cleared(s);  # OpenCV 5 would make holes in the paper with its soft rims
        on=poster.mark(s)("#0b0b0c"); assert (poster.mark(s)("#ffffff")==s).all()
        if name=="Slate" and paper: assert on.shape[0]>s.shape[0] and at(on,.5,.04)[:3]==[255,255,255],"paper is left inside a and e: white letters would be filled in, so a plate"; continue
        word=on[:,125:][on[:,125:,3]>200]; assert on.shape==s.shape and word[:,:3].min()>230 and on[60,50,:3].tolist()==[61,203,255] and on[10,24,:3].max()<30,(name,on.shape,word.min(0),on[10,24])
    try: poster.cleared(np.zeros((50,50,4),np.uint8)); assert 0
    except RuntimeError as e: assert "empty" in str(e)

def test_design():
    pic,cut=cup(),cup(True); sets=poster.palettes(cut); assert len(sets)==5 and all(poster.contrast(p["ink"],p["ground"])>=4.4 for p in sets)
    sign=np.zeros((80,80,4),np.uint8); sign[:]=(30,160,20,255); h=lambda c: int(np.argmax(poster.bgr(c))); assert h(poster.palettes(cut,sign)[0]["accent"])==1 and h(poster.palettes(cut)[0]["accent"])==2,"the colour of the logo leads"
    for style in poster.STYLES:
        d={**poster.bound({**WORDS,"style":style,**sets[0]}),"mark":poster.mark(sign)}; empty={**d,**dict.fromkeys(poster.TEXTS,""),"mark":None}
        for size in poster.SIZES:
            w,h_=poster.SIZES[size][1:3]; a=poster.draw(d,size,pic,cut,.25); assert a.shape==(round(h_*.25),round(w*.25),3),(style,size,a.shape)
            b=poster.draw(empty,size,pic,cut,.25); assert np.abs(a.astype(int)-b).max()>60,(style,size)
    d=poster.bound({**WORDS,**sets[0]}); left,right=(poster.draw({**d,"at":[x,.5],"zoom":2,"mark":None},"wide",pic,cut,.2) for x in (.3,.7)); assert np.abs(left.astype(int)-right).mean()>3
    b=poster.pdf("print",[poster.jpg(poster.draw({**d,"mark":None},"print",pic,cut,.1))]*2); at_=int(b.split(b"startxref\n")[1].split()[0]); places=re.findall(rb"(\d{10}) 00000 n",b[at_:]); assert b.startswith(b"%PDF") and b.count(b"/Type/Page/")==2 and len(places)==8 and all(b[int(p):].startswith(b"%d 0 obj"%i) for i,p in enumerate(places,1))
    for bad in ({"style":"round"},{"font":"Comic"},{"side":"left"},{"ink":"red"},{"zoom":"big"},{"at":[1]},{"head":"Жук","font":"Fashion"}):
        try: poster.bound({**d,**bad})
        except ValueError: continue
        raise AssertionError(bad)
    # a post to swipe through: a further picture has words and a place of its own, and shares the rest
    one={"p":"aaaaaa","head":" Neden  1","font":"Comic","ground":"red"}; m=poster.bound({**d,"pages":[one,{"p":"bbbbbb","style":"cut","zoom":9,"at":[2,.5]}]}); a,b=m["pages"]
    assert a=={"p":"aaaaaa","head":"Neden 1","text":"","call":"","small":"","style":"words","side":"","at":None,"zoom":1} and (b["style"],b["zoom"],b["at"])==("cut",3,[1,.5]) and poster.page(m,1)["ground"]==d["ground"] and poster.page(m,0) is m and poster.bound(m)==m,m
    for bad in ([one,one],[{"head":"x"}],["x"],[{**one,"p":"../../"}],[{**one,"style":"round"}],[{"p":f"{i:06}"} for i in range(poster.PAGES)]):
        try: poster.bound({**d,"pages":bad})
        except ValueError: continue
        raise AssertionError(bad)

def test_many_lines():
    k,rows,w,h=poster.fitted("\n".join("abcdef"),"Modern",300,300,40,3); assert len(rows)==6 and w<=301 and h<=301,(len(rows),w,h)
def test_order():
    fake_engines(); HAVE.update(("references","cutout")); asked=[]
    P.klein=lambda prompt,refs,w,h: CALLS.append("klein") or ASKED.append((prompt,len(refs))) or picture("new.png",cv(cup()))
    P.picture=lambda prompt,*a,**k: CALLS.append("picture") or ASKED.append((prompt,0)) or picture("new.png",cv(cup()))
    def cutout(src,out): CALLS.append("cutout"); out.write_bytes(cv(cup(True))); return out
    P.cutout=cutout; planner.poster=lambda brief,lang,pages: asked.append(brief) or {**WORDS,"picture":"a red cup","pages":[{"head":f"Neden {i}","text":"","call":""} for i in range(1,pages)]}
    threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
    for _ in range(50):
        try: assert len(api("GET","/options")["poster_sizes"])==6; break
        except OSError: time.sleep(.2)
    def order(fail=None,file=None,sign=None,**f): return many("/poster",{k:v for k,v in (("file",file),("logo",sign)) if v},fail,**f)
    order(400); order(400,topic="x",style="round"); order(400,head="Жук",font="Fashion"); order(400,topic="x",file=b"nothing"); order(400,topic="x",sign=b"nothing"); assert not list(OUT.glob("*_*")),"nothing of a refused order stays"

    # from a few words: the writer's words, a new picture, its cut-out
    id,j=done(order(topic="a small coffee house")); assert j["status"]=="done",j
    assert asked==["a small coffee house"] and "a red cup" in ASKED[-1][0] and sorted(f.name for f in OUT.glob(id+"*"))==[id+x for x in (".cut.png",".json",".picture.png",".png")],sorted(OUT.glob(id+"*"))
    g=api("GET","/gallery")["items"]; assert len(g)==1 and g[0]["kind"]=="poster" and g[0]["title"]==WORDS["head"] and g[0]["file"]==id+".png",g
    v=api("GET","/poster/"+id); assert v["head"]==WORDS["head"] and v["has"]==["picture","cut"] and abs(v["focus"][0]-.5)<.01 and len(v["palettes"])==5 and v["ground"]==v["palettes"][0]["ground"],v

    # changed: the picture in the gallery follows, and what is refused changes nothing
    before=fetch(f"/outputs/{id}.png"); w=api("POST","/poster/"+id,{"head":"Yeni\nbir gün","style":"cut","zoom":1.4,"at":[.4,.6],"evil":1}); assert w["style"]=="cut" and w["head"]=="Yeni\nbir gün" and "evil" not in w and w["at"]==[.4,.6],w
    after=fetch(f"/outputs/{id}.png"); assert after!=before and api("GET","/gallery")["items"][0]["title"]=="Yeni bir gün"
    # a name of the user's own stays when the words change
    api("POST",f"/item/{id}/name",{"title":"Final"}); api("POST","/poster/"+id,{"text":"Neu"}); g=api("GET","/gallery")["items"][0]; assert g["title"]=="Final" and g["asked"]["topic"]=="a small coffee house" and api("GET","/poster/"+id)["text"]=="Neu",g; after=fetch(f"/outputs/{id}.png")
    for bad in ({"style":"round"},{"zoom":"big"},{"at":5},{"head":"Жук","font":"Fashion"},{"ground":None}): api("POST","/poster/"+id,bad,400)
    assert fetch(f"/outputs/{id}.png")==after

    # its files
    look=lambda b: cv2.imdecode(np.frombuffer(b,np.uint8),-1).shape; assert look(fetch(f"/poster/{id}/story.png"))==(1920,1080,3) and look(fetch(f"/poster/{id}/wide.jpg?w=480"))==(270,480,3) and fetch(f"/poster/{id}/print.pdf")[:5]==b"%PDF-"
    z=zipfile.ZipFile(io.BytesIO(fetch(f"/poster/{id}.zip"))); assert len(z.namelist())==7 and not z.testzip(), z.namelist()
    kept=fetch(f"/outputs/{id}.png"); a=f"/poster/{id}/wide.jpg?w=240"; assert fetch(a)!=fetch(a+"&draft=%7B%22ground%22%3A%22%23ff0000%22%7D") and fetch(f"/outputs/{id}.png")==kept,"a draft is shown and not kept"
    for bad in ("5","%7B%22zoom%22%3A%22big%22%7D","no"): fetch(a+"&draft="+bad,400)
    for no in (f"/poster/{id}/round.png",f"/poster/{id}/story.pdf",f"/poster/{id}/story.gif","/poster/"+"0"*12,"/poster/x.zip"): fetch(no,404)

    # a logo, another picture, the user's own one
    sign=np.full((80,220,3),255,np.uint8); sign[20:60,20:200]=(30,160,20)
    n=many(f"/poster/{id}/logo",{"file":cv(sign)}); assert n["has"]==["picture","cut","logo"] and n["logo"] is True and n["head"]=="Yeni\nbir gün",n
    many(f"/poster/{id}/logo",{"file":b"no"},400)
    r,j=done(many(f"/poster/{id}/picture",{},picture="a blue cup")); assert r==id and j["status"]=="done" and "a blue cup" in ASKED[-1][0] and api("GET","/poster/"+id)["at"] is None,j
    k=CALLS.count("klein"); done(many(f"/poster/{id}/picture",{"file":cv(cup())})); assert CALLS.count("klein")==k,"used as it is"
    done(many(f"/poster/{id}/picture",{"file":cv(cup())},keep="false")); assert CALLS.count("klein")==k+1 and ASKED[-1][1]==1,ASKED[-1]
    many(f"/poster/{id}/picture",{},400); assert not list(OUT.glob(id+"_*"))

    # own words need no writer, the words style no picture, and what fails leaves nothing
    a,j=done(order(head="Sale",style="words",sign=cv(cup()))); v=api("GET","/poster/"+a); assert len(asked)==1 and v["has"]==["logo"] and v["text"]=="",(j,v)
    b,j=done(order(head="Sale",file=cv(cup()),style="split")); assert j["status"]=="done" and len(asked)==1,j
    old=planner.poster; planner.poster=lambda b,lang,pages: {**old(b,lang,pages),"head":"Кофе утром"}; c,j=done(order(topic="кофе",font="Fashion")); assert j["status"]=="done" and api("GET","/poster/"+c)["font"]!="Fashion","a lettering that has the letters"
    def fails(b,lang,pages): raise RuntimeError("The writer did not answer.")
    planner.poster=fails; c,j=done(order(topic="x")); assert j["status"]=="error" and not list(OUT.glob(c+"*")); planner.poster=old
    HAVE.discard("cutout"); c,j=done(order(topic="x")); assert api("GET","/poster/"+c)["has"]==["picture"]; HAVE.add("cutout")

    # a post to swipe through: the writer makes the other pictures, which begin with the picture of the first
    order(400,topic="x",pages=11); order(400,topic="x",pages=0); s,j=done(order(head="Üç neden",pages=4)); assert j["status"]=="done",j
    v=api("GET","/poster/"+s); keys=[p["p"] for p in v["pages"]]; assert v["head"]=="Üç neden" and v["text"]=="" and [p["head"] for p in v["pages"]]==["Neden 1","Neden 2","Neden 3"] and all(p["style"]=="words" and p["has"]==["picture","cut"] for p in v["pages"]) and len({*keys})==3,v
    leaf=lambda n,size="portrait": fetch(f"/poster/{s}/{size}.png?page={n}"); second=leaf(2); assert leaf(keys[0])==second!=leaf(3) and leaf(1)==leaf("")==fetch(f"/outputs/{s}.png")
    for no in (5,"ffffff","x"): fetch(f"/poster/{s}/portrait.png?page={no}",404)
    HAVE.discard("cutout"); done(many(f"/poster/{s}/picture",{},picture="a door",page=keys[0])); HAVE.add("cutout"); many(f"/poster/{s}/picture",{},404,picture="x",page="ffffff")
    w=api("GET","/poster/"+s); assert w["pages"][0]["has"]==["picture"] and w["pages"][0]["style"]=="photo" and [w["pages"][1],w["pages"][2],w["has"],w["style"]]==[v["pages"][1],v["pages"][2],v["has"],v["style"]] and leaf(2)!=second and "a door" in ASKED[-1][0],w
    third=leaf(3); w=api("POST","/poster/"+s,{"pages":[w["pages"][1],w["pages"][0]]}); assert [p["p"] for p in w["pages"]]==[keys[1],keys[0]] and w["pages"][1]["has"]==["picture"] and leaf(2)==third; leaf(3); fetch(f"/poster/{s}/portrait.png?page=4",404)
    for bad in (5,[1],[{"p":"x"}],[{"p":"aaaaaa","head":"Жук"}] if v["font"]=="Fashion" else [{"p":"aaaaaa","side":"left"}]): api("POST","/poster/"+s,{"pages":bad},400)
    assert fetch(f"/poster/{s}/wide.jpg?w=240&page=ffffff&draft=%7B%22style%22%3A%22words%22%7D")!=fetch(f"/poster/{s}/wide.jpg?w=240"),"a picture that is not saved yet is shown"
    z=zipfile.ZipFile(io.BytesIO(fetch(f"/poster/{s}.zip"))); assert len(z.namelist())==3*3+3+2 and "Square post 1080x1080/03.png" in z.namelist() and fetch(f"/poster/{s}/portrait.pdf").count(b"/Type/Page/")==3 and z.read(next(n for n in z.namelist() if "A4" in n and n.endswith("pdf"))).count(b"/Type/Page/")==3,z.namelist()
    api("DELETE","/item/"+s); assert not list(OUT.glob(s+"*"))
    r=api("POST","/api/v1/jobs",{"kind":"poster","prompt":"three reasons","pages":3}); t=api("GET",f"/api/v1/jobs/{r['id']}?wait=30"); assert t["status"]=="done" and len(t["files"])==6+2*3+2 and look(fetch(f"/api/v1/files/{r['id']}.story.3.png"))==(1920,1080,3) and fetch(f"/api/v1/files/{r['id']}.portrait.pdf")[:4]==b"%PDF",t
    fetch(f"/api/v1/files/{r['id']}.story.4.png",404); api("POST","/api/v1/jobs",{"kind":"poster","prompt":"x","pages":11},422)

    # through the public API: every size
    r=api("POST","/api/v1/jobs",{"kind":"poster","prompt":"a coffee house","font":"Classic"}); s=api("GET",f"/api/v1/jobs/{r['id']}?wait=30"); assert s["status"]=="done" and s["kind"]=="poster" and len(s["files"])==7 and s["files"][-1]["type"]=="document",s
    assert look(fetch(f"/api/v1/files/{r['id']}.wide.png"))==(1080,1920,3) and fetch(f"/api/v1/files/{r['id']}.print.pdf")[:4]==b"%PDF" and look(fetch(f"/api/v1/files/{r['id']}"))==(1350,1080,3)
    api("POST","/api/v1/jobs",{"kind":"poster","prompt":"x","style":"round"},400); api("POST","/api/v1/jobs",{"kind":"poster"},400); fetch(f"/api/v1/files/{r['id']}.picture.png",404)
    api("DELETE","/item/"+id); assert not list(OUT.glob(id+"*"))

def many(path, files, fail=None, **fields):
    """A form with several files, each in its own field."""
    b="xx"; line=b"\r\n"; part=lambda head,v: f"--{b}\r\nContent-Disposition: form-data; {head}\r\n\r\n".encode()+v+line
    body=b"".join(part(f'name="{k}"',str(v).encode()) for k,v in fields.items())+b"".join(part(f'name="{k}"; filename="mine"',v) for k,v in files.items())+f"--{b}--\r\n".encode()
    q=urllib.request.Request(f"http://127.0.0.1:{PORT}{path}",body,{"Content-Type":"multipart/form-data; boundary="+b})
    try: r=json.loads(urllib.request.urlopen(q,timeout=60).read())
    except urllib.error.HTTPError as e: assert e.code==fail,(path,e.code,e.read()[:300]); return
    assert not fail,(path,fields,r); return r

def test_film_poster():
    """After test_order: its server and its picture models."""
    planner.plan_ad=lambda *a,**k: planner.normalize_plan({"scenes":[{"visual":"a cup"}]}); writer.poster=lambda ctx,s: {"head":"Жук","text":"Her sabah.","call":"Al"}; f=api("POST","/film",{"synopsis":"x","mode":"ad","cta":"Hemen al"}); to=f"/film/{f['fid']}/poster"; one=f["scenes"][0]["id"]
    api("POST",to,{"scene":one},400); api("POST",to,{"scene":"nobody"},404); api("POST","/film/000000000000/poster",{"scene":one},404); f=run(edit(f,settings={"lettering":"Fashion","card_text":"Hemen al\nyesil.com\nAl"})); send(f"/film/{f['fid']}/upload",cv(cup()),use="logo")
    given=[]; real=posters.poster_picture; posters.poster_picture=lambda j,jid,words,src,keep: given.append(src.name) or real(j,jid,words,src,keep)
    projects.put([f["fid"]],"Demirci"); CALLS.clear(); id,j=done(api("POST",to,{"scene":one})); assert j["status"]=="done" and "klein" not in CALLS and projects.all_()[id]=="Demirci",(j,CALLS); v=api("GET","/poster/"+id)
    assert (v["head"],v["call"],v["small"])==("Жук","Al","yesil.com") and v["font"]!="Fashion" and set(v["has"])=={"picture","cut","logo"} and not list(OUT.glob(id+"_*")),v
    assert given==[f["scenes"][0]["takes"][0]["image"]],given  # the picture the clip was made from: it is larger than the clip
    # it goes along when everything of the film is put into one zip
    pack=lambda q,code=200: fetch(f"/film/{f['fid']}/package{q}",code); p=json.loads(pack("")); assert p["posters"]==[{"id":id,"title":v["head"],"pictures":1}],p
    n=zipfile.ZipFile(io.BytesIO(pack(".zip?posters="+id))).namelist(); assert len(n)==len(poster.SIZES)+1 and all(x.startswith("Posters/") and x.count("/")==2 for x in n),n
    pack(".zip?posters=000000000000",400)
    id,j=done(api("POST",to,{"scene":one,"anew":True})); assert j["status"]=="done" and CALLS.count("klein")==1 and ASKED[-1][1]==1 and f["scenes"][0]["visual"] in ASKED[-1][0],(j,ASKED[-1])
    HAVE.discard("references"); api("POST",to,{"scene":one,"anew":True},400); HAVE.add("references")
    def fails(ctx,s): raise RuntimeError("no writer")
    writer.poster=fails; id,j=done(api("POST",to,{"scene":one})); assert j["status"]=="error" and not list(OUT.glob(id+"*")),j

if __name__=="__main__":
    for t in (test_logo_on_ground,test_design,test_many_lines,test_order,test_film_poster): t(); print("ok:",t.__name__,flush=True)
    P.STOP.set(); shutil.rmtree(TMP,ignore_errors=True); os._exit(0)
