"""Self-check for 3D models: the order, its files and what is refused, through the HTTP API with the fake engines of test_film.py. Run: python test_object.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_film import *
import cv2, numpy as np, projects, re, solid
from web import objects
from test_library import fetch
from test_logo import done, picture

png=lambda p: cv2.imencode(".png",p)[1].tobytes()
def cup(clear=False):
    p=np.full((300,300,3),230,np.uint8); cv2.rectangle(p,(90,90),(210,220),(40,40,200),-1)
    return png(np.dstack([p,np.uint8(255*(p[...,1]<100))]) if clear else p)

def test_light():
    img=np.full((1,4,4),200,np.uint8); img[0,3]=0; way=np.uint8([[[128,255,128],[128,0,128],[218,192,128],[255,128,128]]])[...,::-1]  # red: right, green: up; blue: to the camera
    p=solid.lit(img,way); up,down,right=(int(p[0,i,0]) for i in range(3)); assert down<right<up<256 and p[0,:,3].tolist()==[200,200,200,0],p

def test_place():
    """Finding the side of the picture, laying one outline on another, and where things are for a camera."""
    def thing(turned=False,wide=80):
        p=np.zeros((200,200,4),np.uint8); cv2.rectangle(p,(40,40),(40+wide,160),(60,60,200,255),-1); cv2.circle(p,(100 if turned else 60,70),15,(240,240,240,255),-1); return p
    a=solid.small(thing()); same,all=solid.alike(a,a); assert same>.99 and all>solid.alike(a,solid.small(thing(True)))[1]+.1 and all>solid.alike(a,solid.small(thing(wide=120)))[1]+.1
    big=np.zeros((400,400,4),np.uint8); big[100:300,50:250,3]=255; assert np.abs(np.subtract(solid.outline(solid.placed(thing(),big)),(50,100,250,300))).max()<=2
    at=lambda p,yaw=0,zoom=1: solid.seen_at([p],(yaw,0,30,zoom),400,200)[0]; middle,side=np.array((200,100)),at((.2,0,0))
    assert np.allclose(at((0,0,0)),middle) and side[0]>200 and at((0,.2,0))[1]<100 and at((.2,0,0),180)[0]<200 and at((0,0,.2),90)[0]<200 and np.allclose(at((.2,0,0),0,2)-middle,2*(side-middle))

def test_turn():
    """The turntable: the object is in the middle of a picture as large as asked, with a shadow under it, for as long as asked."""
    ran=[]; real=P.comfy_run,P.to_input
    def run(g,timeout,every=False):  # a red box, as ComfyUI would draw it
        out=[]
        for kind,c in (("view",(0,0,200,255)),("way",(255,128,128,255)),("depth",(255,255,255,255))):
            if kind not in g: continue
            i=g[kind]["inputs"]; w,h=i["width"],i["height"]; cams=[g[f"c{k}"]["inputs"] for k in range(sum(bool(re.fullmatch(r"c\d+",k)) for k in g))]; ran.append((kind,w,h,len(cams)))
            for cam in cams: p=np.zeros((h,w,4),np.uint8); r=int(.2*h*cam["zoom"]); p[max(0,h//2-r):h//2+r,max(0,w//2-r):w//2+r]=c; f=OUT/f"slate_{kind}_{len(out):05}_.png"; f.write_bytes(png(p)); out.append(f)
        return out
    P.comfy_run,P.to_input=run,lambda f,tag: "x.glb"; out=OUT/"x.mp4"
    try: solid.turn(OUT/"x.glb",out,2,320,180,np.full((180,320,3),220,np.uint8),25)
    finally: P.comfy_run,P.to_input=real
    v=cv2.VideoCapture(str(out)); ok,p=v.read(); n,fps=v.get(cv2.CAP_PROP_FRAME_COUNT),v.get(cv2.CAP_PROP_FPS); v.release(); assert ok and p.shape==(180,320,3) and (n,fps)==(60,30),(n,fps)
    ys,xs=np.where((p[...,2]>120)&(p[...,0]<90)); assert abs(xs.mean()-160)<3 and abs(ys.mean()-90)<3 and p[2,2].min()>212 and p[ys.max()+4,160].max()<205,(xs.mean(),ys.mean(),p[ys.max()+4,160])
    assert [n for k,w,h,n in ran if k=="way"]==[30,30] and all(w<480 for k,w,h,n in ran if k=="view" and n==30),ran  # only the part with the object is drawn
    out.unlink(); assert not list(OUT.iterdir())

def test_object():
    fake_engines(); HAVE.update({"solid","references"}); seen=[]
    P.klein=lambda prompt,refs,w,h: (CALLS.append("klein"),ASKED.append((prompt,len(refs))),picture("drawn.png",cup()))[2]
    P.picture=lambda words,model,w,h: (CALLS.append("picture"),picture("drawn.png",cup()))[1]
    P.cutout=lambda src,out: (CALLS.append("cutout"),out.write_bytes(cup(True)),out)[2]
    def make(src,glb): seen.append(cv2.imdecode(np.fromfile(src,np.uint8),cv2.IMREAD_UNCHANGED).shape[2]); glb.write_bytes(b"glTF"+b"\0"*20)
    front=[(-20,15)]; dressed=[]; looked=[]; turns=[]
    solid.make=make; solid.dress=lambda src,glb,clean,step: (step("Finding the front"),dressed.append(clean),front[0])[2]; solid.look=lambda glb,view,yaw: (looked.append(yaw),view.write_bytes(cup(True)))
    solid.turn=lambda glb,out,sec,w,h,ground,yaw,step: (turns.append((glb.name,sec,(w,h),ground.shape,ground[0,0].tolist(),yaw)),out.write_bytes(b"video"))
    threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
    for _ in range(50):
        try: assert api("GET","/models")["can"]["solid"] is True; break
        except OSError: time.sleep(.2)
    order=lambda fail=None,file=None,**f: send("/object",file,fail,**f); files=lambda id: sorted(f.name for f in OUT.glob(id+"*")); last=lambda: CALLS[at:]
    assert objects.stands(picture("a.png",cup(True))) and not objects.stands(picture("b.png",cup())) and not objects.stands(picture("c.png",png(np.full((9,9,4),255,np.uint8)))) and not objects.stands(picture("d.png",png(np.zeros((9,9,4),np.uint8))))
    order(400); order(400,topic="  "); order(400,file=cup(),keep="false"); order(400,file=b"nothing"); assert not list(OUT.iterdir())

    # from words: drawn, cut out, made solid
    at=len(CALLS); id,j=done(order(topic="a red cup.")); assert j["status"]=="done" and j["result"]==id+".glb" and last()==["klein","cutout"] and seen==[4],(j,last())
    assert ASKED[-1][0].startswith("a red cup. One single") and ASKED[-1][1]==0 and files(id)==[id+".glb",id+".json",id+".view.png"],files(id)
    g=api("GET","/gallery")["items"]; assert len(g)==1 and (g[0]["type"],g[0]["kind"],g[0]["title"],g[0]["file"])==("model","object","a red cup.",id+".glb") and "keep" not in g[0]["asked"] and g[0]["yaw"]==-25==looked[-1] and dressed==[False],g
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/outputs/{id}.glb") as r: assert r.headers["Content-Type"]=="model/gltf-binary" and r.read(4)==b"glTF"

    # from a picture: as it is, with nothing cut out that is cut out already, or drawn again
    at=len(CALLS); a,j=done(order(file=cup())); assert j["status"]=="done" and last()==["cutout"] and len(files(a))==3,(j,last())
    at=len(CALLS); done(order(file=cup(True))); assert last()==[]
    at=len(CALLS); done(order(file=cup(),keep="false",topic="a cup of clay")); assert last()==["klein","cutout"] and ASKED[-1][1]==1 and "image 1" in ASKED[-1][0]
    HAVE.discard("references"); order(400,file=cup(),keep="false",topic="x"); at=len(CALLS); done(order(topic="a cup")); assert last()==["picture","cutout"]; HAVE.add("references")

    # what goes wrong leaves nothing behind
    def broken(*a): raise RuntimeError("out of memory")
    solid.make=broken; b,j=done(order(file=cup())); assert j["status"]=="error" and not files(b),(j,files(b)); solid.make=make

    # with print on it, and a model that looks like the picture from no side
    front[0]=None; l,j=done(order(file=cup(),label="true")); assert j["status"]=="done" and dressed[-1] is True and looked[-1]==25
    HAVE.discard("references"); order(400,file=cup(),label="true"); HAVE.add("references")

    # the turntable video: from the side it is seen from, before a colour or a picture
    turn=lambda id,fail=None,file=None,**f: send(f"/object/{id}/turn",file,fail,**f)
    projects.put([id],"Demirci"); t,j=done(turn(id)); assert projects.all_()[t]=="Demirci" and j["status"]=="done" and files(t)==[t+".json",t+".mp4"] and turns[-1]==(id+".glb",6,(1920,1080),(1080,1920,3),[0xdc,0xe4,0xe8],-25),(j,turns)
    v=api("GET","/gallery")["items"][0]; assert (v["id"],v["kind"],v["type"],v["title"])==(t,"video","video","a red cup."),v
    t,j=done(turn(id,file=cup(),shape="4:5",seconds="10",yaw="190.5")); assert j["status"]=="done" and files(t)==[t+".json",t+".mp4"] and turns[-1][1:4]==(10,(1080,1350),(1350,1080,3)) and min(turns[-1][4])>220 and turns[-1][5]==190.5,(j,turns)
    turn("0"*12,404); turn(t,404); turn(id,400,shape="2:1"); turn(id,400,seconds="60"); turn(id,400,ground="red"); turn(id,400,file=b"nothing"); assert len(turns)==2
    works,solid.turn=solid.turn,broken; b,j=done(turn(id,file=cup())); assert j["status"]=="error" and not files(b),(j,files(b)); solid.turn=works
    HAVE.discard("solid"); order(400,topic="a cup"); HAVE.add("solid")

    # through the public API, with both files; deleting takes all of it
    r=api("POST","/api/v1/jobs",{"kind":"object","prompt":"a chair"}); s=api("GET",f"/api/v1/jobs/{r['id']}?wait=30"); assert s["status"]=="done" and [(f["name"],f["type"]) for f in s["files"]]==[(r["id"]+".glb","model"),(r["id"]+".view.png","image")],s
    assert fetch(f"/api/v1/files/{r['id']}.view.png")[:4]==b"\x89PNG" and fetch(f"/api/v1/files/{r['id']}")[:4]==b"glTF"; api("POST","/api/v1/jobs",{"kind":"object"},400)
    t=api("POST","/api/v1/jobs",{"kind":"turntable","start":r["id"],"shape":"9:16","ground":"#000000"}); s=api("GET",f"/api/v1/jobs/{t['id']}?wait=30"); assert s["status"]=="done" and s["files"][0]["name"]==t["id"]+".mp4" and turns[-1][2:]==((1080,1920),(1920,1080,3),[0,0,0],25),(s,turns)
    api("POST","/api/v1/jobs",{"kind":"turntable","start":"0"*12},404); api("POST","/api/v1/jobs",{"kind":"turntable","start":r["id"],"ground":"red"},422)
    api("DELETE","/item/"+id); assert not files(id)

if __name__=="__main__":
    for t in (test_light,test_place,test_turn,test_object): t(); print("ok:",t.__name__,flush=True)
    P.STOP.set(); shutil.rmtree(TMP,ignore_errors=True); os._exit(0)
