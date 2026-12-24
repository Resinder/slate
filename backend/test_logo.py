"""Self-check for logos: tracing, letters, layout, and the order and the editor through the HTTP API with the fake engines of test_film.py. Run: python test_logo.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_film import *
import io, zipfile
import cv2, numpy as np
import logo, titles
from test_library import fetch

def drawn(side=1024):
    """What a model would draw: a blue ring with an orange roof before it, on white."""
    p=np.full((side,side,3),252,np.uint8); s=lambda *v: tuple(int(x*side/1024) for x in v)
    cv2.circle(p,s(512,480),s(300)[0],(96,58,20),-1,cv2.LINE_AA); cv2.circle(p,s(512,480),s(120)[0],(252,252,252),-1,cv2.LINE_AA)
    cv2.fillPoly(p,[np.array([s(250,700),s(512,560),s(774,700),s(774,820),s(250,820)])],(40,160,250),cv2.LINE_AA); return p
def near(a, b): return max(abs(int(a[i:i+2],16)-int(b[i:i+2],16)) for i in (1,3,5))<10
def at(p, x, y): return p[int(p.shape[0]*y),int(p.shape[1]*x)].tolist()

def test_mark():
    m=logo.mark(drawn(),2); assert len(m["shapes"])==2 and near(m["fills"][0],"#143a60") and near(m["fills"][1],"#faa028"), m["fills"]
    ring=max(logo.outline(m["shapes"][0],20),key=lambda q:np.ptp(q[:,1])); k=100/max(600,640); up=ring[ring[:,1]<300*k]
    a,b,c=np.linalg.lstsq(np.c_[2*up,np.ones(len(up))],(up**2).sum(1),rcond=None)[0]; r=np.hypot(up[:,0]-a,up[:,1]-b); off=np.abs(r-(c+a*a+b*b)**.5).max()  # against the circle that fits best
    assert len(up)>50 and off<.15 and abs(r.mean()-300*k)<.15,("a circle must stay round",off,r.mean()-300*k)
    p=logo.png(logo.bound({**logo.new(drawn()),"layout":"mark"}),600); assert at(p,.5,.42)[3]==0 and at(p,.15,.5)[3]==255 and at(p,.5,.9)[2]>200 and at(p,.01,.01)[3]==0, "the hole and the ground are clear"
    one=logo.png(logo.new(drawn()),600,"white"); assert (one[one[...,3]>250][:,:3]==255).all()
    clear=np.dstack([drawn(),np.uint8(255*(drawn().min(2)<240))]); n=logo.mark(clear,2); assert len(n["shapes"])==2 and near(n["fills"][0],m["fills"][0]), "a picture without a ground"
    few=logo.mark(drawn(300),1); assert len(few["fills"])==1 and "NaN" not in few["shapes"][0]
    try: logo.mark(np.full((500,500,3),200,np.uint8),2); assert 0
    except RuntimeError as e: assert "one colour" in str(e)

def test_letters():
    for f in titles.LETTERING:
        s=logo.letters("Iğdır Şöförü ÇĞÜİ",f); assert len(s)==15,(f,len(s))  # no letter lost, no box in its place
        assert .85<-logo.bounds([logo.moved(logo.letters("H",f)[0][0],1,0,0)])[1]<1.15, f
    l=logo.new(None,name="  Kuzey   Işığı "); assert l["name"]=="Kuzey Işığı" and l["layout"]=="words" and logo.svg(l).count("<path")==1
    w=lambda **k: logo.parts(logo.bound({**l,**k}))[1:]; assert w(spacing=.5)[0]>w()[0]*1.3 and (w(tagline="kahve")[1]/w(tagline="kahve")[0])>1.3*w()[1]/w()[0] and w(upper=True)!=w()  # the name is set smaller over a second line
    assert [logo.big({"name":a,"tagline":b},a) for a,b in (("iyi şey",""),("iris","çiçekçi ışık"),("iris","flowers"))]==["İYİ ŞEY","İRİS","IRIS"]
    assert "<" not in logo.svg(logo.new(None,name='a"<b>&'))[10:].split("aria-label=")[1].split(">")[0]
    m=logo.new(drawn(),name="Kuzey"); size={k:logo.parts(logo.bound({**m,"layout":k}))[1:] for k in logo.LAYOUTS}; assert size["beside"][0]>size["above"][0]>0 and size["above"][1]>size["beside"][1] and len(set(size.values()))==4, size
    for bad in ({"font":"Comic"},{"layout":"round"},{"fills":["#000000"]},{"ink":"red"},{"ink":"#fff\" onload="},{"name":"","mark":None,"fills":[]}):
        try: logo.bound({**m,**bad}); assert 0,bad
        except ValueError: pass
    try: logo.letters("Жук","Fashion"); assert 0
    except ValueError as e: assert "Ж" in str(e)

def done(r):
    while (j:=api("GET",f"/status/{r['job_id']}"))["status"]=="running": time.sleep(.05)
    return r["job_id"],j
def picture(name, data): f=TMP/name; f.write_bytes(data); return f

def test_order():
    fake_engines(); HAVE.add("references"); cv=lambda p: cv2.imencode(".png",p)[1].tobytes()
    def klein(prompt,refs,w,h): CALLS.append("klein"); ASKED.append((prompt,len(refs))); return picture("mark.png",cv(drawn()))
    P.klein=klein; threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
    for _ in range(50):
        try: assert "Mascot" in api("GET","/options")["marks"]; break
        except OSError: time.sleep(.2)
    order=lambda fail=None,file=None,**f: send("/logo",file or b"",fail,**f) if file else send("/logo",None,fail,**f)
    order(400); order(400,name="x",mark="Blob"); order(400,name="x",colours=9); order(400,name="Жук",font="Fashion"); order(400,name="x",file=b"nothing")

    # a mark from words
    id,j=done(order(topic="a lighthouse",name="Kuzey",tagline="kahve",mark="Line",hues="deep blue",colours=2)); assert j["status"]=="done" and j["result"]==id+".png",j
    assert "a lighthouse" in ASKED[-1][0] and "monoline" in ASKED[-1][0] and "deep blue" in ASKED[-1][0] and ASKED[-1][1]==0
    g=api("GET","/gallery")["items"]; assert len(g)==1 and g[0]["kind"]=="logo" and g[0]["title"]=="Kuzey" and g[0]["type"]=="image" and g[0]["asked"]["mark"]=="Line" and "logo" not in g[0], g
    v=api("GET","/logo/"+id); assert v["mark"] is True and len(v["fills"])==2 and v["layout"]=="beside" and v["tagline"]=="kahve", v
    assert sorted(f.name for f in OUT.glob(id+"*"))==[id+".json",id+".png",id+".svg"]

    # changed: the files follow, and what is refused changes nothing
    before=fetch(f"/outputs/{id}.png"); w=api("POST","/logo/"+id,{"name":"Güney","layout":"above","fills":["#112233","#445566"],"ink":"#778899","evil":1,"mark":None}); assert w["mark"] and w["layout"]=="above" and "evil" not in w
    after=fetch(f"/outputs/{id}.png"); assert after!=before and b"#112233" in fetch(f"/outputs/{id}.svg") and api("GET","/gallery")["items"][0]["title"]=="Güney"
    api("POST",f"/item/{id}/name",{"title":"Final"}); w=api("POST","/logo/"+id,{"size":1.1}); assert api("GET","/gallery")["items"][0]["title"]=="Final" and api("GET","/logo/"+id)["name"]=="Güney"; after=fetch(f"/outputs/{id}.png")
    for bad in ({"fills":["#112233"]},{"font":"Comic"},{"size":"big"},{"name":5},{"name":"Жук","font":"Fashion"}): api("POST","/logo/"+id,bad,400)
    assert fetch(f"/outputs/{id}.png")==after and api("GET","/logo/"+id)=={**w,"at":w["at"]}

    # its files
    assert fetch(f"/logo/{id}/white.svg").count(b"#ffffff")==3 and fetch(f"/logo/{id}/black.png")[:4]==b"\x89PNG"; paper=cv2.imdecode(np.frombuffer(fetch(f"/logo/{id}/paper.png"),np.uint8),-1); assert paper.shape==(1024,1024,3) and paper[0,0].min()==255
    z=zipfile.ZipFile(io.BytesIO(fetch(f"/logo/{id}.zip"))); names=z.namelist(); assert len(names)==25 and "Beside/White.svg" in names and "Profile picture.png" in names and not z.testzip(), names
    for no in (f"/logo/{id}/red.svg",f"/logo/{id}/paper.svg","/logo/"+"0"*12,"/logo/x.zip","/lettering/Comic.svg","/lettering/Fashion.svg?text=%D0%96"): fetch(no,404)
    assert b"<path" in fetch("/lettering/Retro.svg?text=Kuzey")

    # letters alone need no engine; a sketch is drawn again, a finished mark is only traced
    n=CALLS.count("klein"); a,_=done(order(name="Sade")); assert CALLS.count("klein")==n and api("GET","/logo/"+a)["mark"] is False and len(zipfile.ZipFile(io.BytesIO(fetch(f"/logo/{a}.zip"))).namelist())==7
    done(order(file=cv(drawn()),name="K")); assert CALLS.count("klein")==n+1 and ASKED[-1][1]==1 and "image 1" in ASKED[-1][0]
    b,j=done(order(file=cv(drawn()),keep="true")); assert CALLS.count("klein")==n+1 and api("GET","/logo/"+b)["layout"]=="mark" and not list(OUT.glob(b+"_*")), j
    HAVE.discard("references"); order(400,file=cv(drawn())); assert done(order(file=cv(drawn()),keep="true"))[1]["status"]=="done"
    c,j=done(order(file=cv(np.full((200,200,3),255,np.uint8)),keep="true")); assert j["status"]=="error" and "one colour" in j["error"], j; HAVE.add("references")

    # through the public API, with both files
    r=api("POST","/api/v1/jobs",{"kind":"logo","name":"Ada","prompt":"an island","font":"Classic","layout":"above"}); s=api("GET",f"/api/v1/jobs/{r['id']}?wait=30"); assert s["status"]=="done" and s["kind"]=="logo" and [f["name"][-4:] for f in s["files"]]==[".png",".svg"], s
    assert fetch(f"/api/v1/files/{r['id']}.svg")[:4]==b"<svg"; api("POST","/api/v1/jobs",{"kind":"logo","name":"Ada","font":"Comic"},400); api("POST","/api/v1/jobs",{"kind":"logo"},400)

    # a copy to change without touching the first, and several things in one zip
    c=api("POST",f"/item/{id}/copy",{}); v,first=(api("GET","/logo/"+i) for i in (c["id"],id)); assert c["title"]=="Final copy" and c["id"]!=id and v["fills"]==first["fills"] and fetch(f"/outputs/{c['id']}.png")==fetch(f"/outputs/{id}.png"),(c,v)
    api("POST","/logo/"+c["id"],{"name":"Batı"}); assert api("GET","/logo/"+id)["name"]=="Güney" and next(g for g in api("GET","/gallery")["items"] if g["id"]==c["id"])["title"]=="Final copy"
    z=zipfile.ZipFile(io.BytesIO(fetch(f"/works.zip?ids={id},{c['id']},{id},{'0'*12}"))); n=z.namelist(); assert len(n)==50 and "Final/Beside/White.svg" in n and "Final copy/Profile picture.png" in n and not z.testzip(), n
    api("DELETE","/item/"+id); assert not list(OUT.glob(id+"*")) and fetch(f"/logo/{c['id']}/white.svg")

if __name__=="__main__":
    for t in (test_mark,test_letters,test_order): t(); print("ok:",t.__name__,flush=True)
    P.STOP.set(); shutil.rmtree(TMP,ignore_errors=True); os._exit(0)
