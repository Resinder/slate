"""Self-check for 3D models: the order, its files and what is refused, through the HTTP API with the fake engines of test_film.py. Run: python test_object.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_film import *
import cv2, numpy as np
from test_library import fetch
from test_logo import done, picture

png=lambda p: cv2.imencode(".png",p)[1].tobytes()
def cup(clear=False):
    p=np.full((300,300,3),230,np.uint8); cv2.rectangle(p,(90,90),(210,220),(40,40,200),-1)
    return png(np.dstack([p,np.uint8(255*(p[...,1]<100))]) if clear else p)

def test_light():
    img=np.full((1,4,4),200,np.uint8); img[0,3]=0; way=np.uint8([[[128,255,128],[128,0,128],[218,192,128],[255,128,128]]])[...,::-1]  # red: right, green: up; blue: to the camera
    p=P.lit(img,way); up,down,right=(int(p[0,i,0]) for i in range(3)); assert down<right<up<256 and p[0,:,3].tolist()==[200,200,200,0],p

def test_object():
    fake_engines(); HAVE.update({"solid","references"}); seen=[]
    P.klein=lambda prompt,refs,w,h: (CALLS.append("klein"),ASKED.append((prompt,len(refs))),picture("drawn.png",cup()))[2]
    P.picture=lambda words,model,w,h: (CALLS.append("picture"),picture("drawn.png",cup()))[1]
    P.cutout=lambda src,out: (CALLS.append("cutout"),out.write_bytes(cup(True)),out)[2]
    def solid(src,glb,view): seen.append(cv2.imdecode(np.fromfile(src,np.uint8),cv2.IMREAD_UNCHANGED).shape[2]); glb.write_bytes(b"glTF"+b"\0"*20); view.write_bytes(cup(True))
    P.solid=solid; threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
    for _ in range(50):
        try: assert api("GET","/models")["can"]["solid"] is True; break
        except OSError: time.sleep(.2)
    order=lambda fail=None,file=None,**f: send("/object",file,fail,**f); files=lambda id: sorted(f.name for f in OUT.glob(id+"*")); last=lambda: CALLS[at:]
    assert server.stands(picture("a.png",cup(True))) and not server.stands(picture("b.png",cup())) and not server.stands(picture("c.png",png(np.full((9,9,4),255,np.uint8)))) and not server.stands(picture("d.png",png(np.zeros((9,9,4),np.uint8))))
    order(400); order(400,topic="  "); order(400,file=cup(),keep="false"); order(400,file=b"nothing"); assert not list(OUT.iterdir())

    # from words: drawn, cut out, made solid
    at=len(CALLS); id,j=done(order(topic="a red cup.")); assert j["status"]=="done" and j["result"]==id+".glb" and last()==["klein","cutout"] and seen==[4],(j,last())
    assert ASKED[-1][0].startswith("a red cup. One single") and ASKED[-1][1]==0 and files(id)==[id+".glb",id+".json",id+".view.png"],files(id)
    g=api("GET","/gallery")["items"]; assert len(g)==1 and (g[0]["type"],g[0]["kind"],g[0]["title"],g[0]["file"])==("model","object","a red cup.",id+".glb") and "keep" not in g[0]["asked"],g
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/outputs/{id}.glb") as r: assert r.headers["Content-Type"]=="model/gltf-binary" and r.read(4)==b"glTF"

    # from a picture: as it is, with nothing cut out that is cut out already, or drawn again
    at=len(CALLS); a,j=done(order(file=cup())); assert j["status"]=="done" and last()==["cutout"] and len(files(a))==3,(j,last())
    at=len(CALLS); done(order(file=cup(True))); assert last()==[]
    at=len(CALLS); done(order(file=cup(),keep="false",topic="a cup of clay")); assert last()==["klein","cutout"] and ASKED[-1][1]==1 and "image 1" in ASKED[-1][0]
    HAVE.discard("references"); order(400,file=cup(),keep="false",topic="x"); at=len(CALLS); done(order(topic="a cup")); assert last()==["picture","cutout"]; HAVE.add("references")

    # what goes wrong leaves nothing behind
    def broken(*a): raise RuntimeError("out of memory")
    P.solid=broken; b,j=done(order(file=cup())); assert j["status"]=="error" and not files(b),(j,files(b)); P.solid=solid
    HAVE.discard("solid"); order(400,topic="a cup"); HAVE.add("solid")

    # through the public API, with both files; deleting takes all of it
    r=api("POST","/api/v1/jobs",{"kind":"object","prompt":"a chair"}); s=api("GET",f"/api/v1/jobs/{r['id']}?wait=30"); assert s["status"]=="done" and [(f["name"],f["type"]) for f in s["files"]]==[(r["id"]+".glb","model"),(r["id"]+".view.png","image")],s
    assert fetch(f"/api/v1/files/{r['id']}.view.png")[:4]==b"\x89PNG" and fetch(f"/api/v1/files/{r['id']}")[:4]==b"glTF"; api("POST","/api/v1/jobs",{"kind":"object"},400)
    api("DELETE","/item/"+id); assert not files(id)

if __name__=="__main__":
    for t in (test_light,test_object): t(); print("ok:",t.__name__,flush=True)
    P.STOP.set(); shutil.rmtree(TMP,ignore_errors=True); os._exit(0)
