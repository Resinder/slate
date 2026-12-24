"""Self-check for a film from the user's own pictures, through the HTTP API with the fake engines of test_film.py. Run: python test_pictures.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_film import *
import library

def test_pictures():
    config.DATA=TMP/"data"; fake_engines(); looked=[]; asked=[]; unloaded=[]; reviewer.unload=lambda: unloaded.append(1); talk=json.dumps
    threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
    for _ in range(50):
        try: assert api("GET","/films")["items"]==[]; break
        except OSError: time.sleep(0.2)
    def look(pic,kind,more):
        if isinstance(pic,list): assert all(p.is_file() for p in pic); pic=pic[0]
        looked.append((Path(pic).name,kind,more)); return f"picture {len(looked)}"
    reviewer.describe=look
    def write(kind):
        def plan(text,n,lang,*more,seen,known=()): asked.append((kind,text,n,lang,seen)); return planner._parse_plan(talk({"title":"Mine","lang":"tr","style":"ink","scenes":[{"visual":f"{w}, moving","narration":"Hello.","seconds":2,"continues":True} for w,_ in seen]}),seen)
        return plan
    planner.plan_film=write("film"); planner.plan_ad=write("ad")
    pic=lambda color,size="64x48": media("p.png","-f","lavfi","-i",f"color={color}:s={size}","-frames:v","1"); red,blue=pic("red"),pic("blue"); movie=media("m.mp4","-f","lavfi","-i","testsrc=s=64x64:d=1")
    def end(j):
        for _ in range(300):
            s=api("GET","/status/"+j["job_id"])
            if s["status"]!="running": return s
            time.sleep(0.05)
        raise AssertionError("the job hangs")
    small=talk({"fmt":"Custom","cw":64,"ch":64,"sfx":False,"music":False,"lang":""}); is_red=lambda name: subprocess.run([P.FFMPEG,"-i",str(OUT/name),"-vf","scale=1:1","-pix_fmt","rgb24","-f","rawvideo","-"],capture_output=True).stdout[0]>128

    # without a synopsis: one scene for each picture, in their order, and the pictures are the first pictures
    s=end(send("/film/pictures",None,refs=[red,blue,red],settings=small)); assert s["status"]=="done", s
    v=api("GET","/film/"+s["result"]); sc=v["scenes"]; assert v["title"]=="Mine" and v["settings"]["lang"]=="en" and v["settings"]["cw"]==64 and asked==[("film","",3,"English",[("picture 1",0),("picture 2",0),("picture 3",0)])], (v["settings"],asked)
    assert [x["visual"] for x in sc]==["picture 1, moving","picture 2, moving","picture 3, moving"] and all(x["own"] and not x["continues"] and x["state"]=="new" for x in sc), sc
    assert [x["image"] for x in sc]==[n for n,_,_ in looked] and all(k=="scene" and more for _,k,more in looked) and unloaded==[1]
    assert [is_red(x["image"]) for x in sc]==[True,False,True]
    v=run(v); assert v["status"]=="done" and "image" not in CALLS and len(clips())==3, CALLS   # nothing is drawn, the pictures are animated
    api("DELETE","/item/"+v["fid"]); assert not list(OUT.glob("*"))

    # with somebody of the library: refused before anything is looked at, or in the film
    looked.clear(); send("/film/pictures",None,404,refs=[blue],cast="0"*12); assert not looked and not list(OUT.glob("*"))
    e=library.put(name="Ada",kind="person",look="a girl"); s=end(send("/film/pictures",None,refs=[blue],cast=e["id"],settings=small)); v=api("GET","/film/"+s["result"]); assert [(c["name"],c["look"],c["saved"]) for c in v["cast"]]==[("Ada","a girl",e["id"])],(s,v["cast"])
    api("DELETE","/item/"+v["fid"])

    # an ad, with words, a language, a look and what to do
    asked.clear(); looked.clear(); s=end(send("/film/pictures",None,refs=[blue],synopsis=" A lamp ",mode="ad",cta="Buy it",style="oil",settings=talk({"lang":"de"})))
    v=api("GET","/film/"+s["result"]); assert asked==[("ad","A lamp",1,"German",[("picture 1",0)])] and (v["style"],v["settings"]["lang"],v["settings"]["card_text"],v["synopsis"])==("oil","de","Buy it","A lamp"), v
    api("DELETE","/item/"+v["fid"])

    # a video is its scene as it is, between pictures
    asked.clear(); looked.clear(); s=end(send("/film/pictures",None,refs=[red,movie],settings=small)); assert s["status"]=="done", s
    v=api("GET","/film/"+s["result"]); a,b=v["scenes"]; assert asked[0][4]==[("picture 1",0),("picture 2",1.0)] and (a["state"],b["state"])==("new","ok") and b["visual"]=="picture 2" and b["takes"][0]["source"] and b["takes"][0]["size"]==[64,64], v
    v=run(v); assert v["status"]=="done" and len(clips())==1, CALLS
    api("DELETE","/item/"+v["fid"]); assert not list(OUT.glob("*")), list(OUT.glob("*"))

    # what is refused leaves nothing behind
    send("/film/pictures",None,400,refs=[red]*9); send("/film/pictures",None,400,refs=[movie,b"text"]); send("/film/pictures",None,400,refs=[red,b"text"]); send("/film/pictures",None,400,refs=[red],settings="[1]"); send("/film/pictures",None,422,synopsis="x")
    assert not list(OUT.glob("*")), list(OUT.glob("*"))
    def gone(*a): raise ConnectionRefusedError("x")
    reviewer.describe=gone; unloaded.clear(); s=end(send("/film/pictures",None,refs=[red])); assert s["status"]=="error" and "Ollama" in s["error"] and unloaded==[1], (s,unloaded)
    reviewer.describe=look; planner.plan_film=lambda *a,**k: None; s=end(send("/film/pictures",None,refs=[red])); assert s["status"]=="error" and s["error"].startswith("The writer (Ollama)"), s
    def stopped(*a): P.STOP.set(); return "x"
    reviewer.describe=stopped; s=end(send("/film/pictures",None,refs=[red,blue])); assert s["status"]=="cancelled", s
    time.sleep(0.2); assert not list(OUT.glob("*")) and api("GET","/films")["items"]==[]

if __name__ == "__main__":
    test_pictures(); shutil.rmtree(TMP,ignore_errors=True); print("pictures self-check OK")
