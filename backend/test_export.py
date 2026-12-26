"""Self-check for the export, with the fake engines of test_film.py: the timeline is played back and compared with the film. Run: python test_export.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_film import *
import base64, io, re, uuid, zipfile
import xml.etree.ElementTree as ET
import export, faces, review
from test_titles import grey

def moving(start, prompt, frames, w, h, fps=32, end=None, model="auto"):
    """A clip in which every picture is different, so that one frame too many or too few is seen."""
    n=len(CALLS); CALLS.append(("clip",start)); f=TMP/f"moving{uuid.uuid4().hex}.mp4"; up,nth=config.FPS[fps]
    P.ff("-f","lavfi","-i",f"testsrc2=s={w}x{h}:r={fps}","-vf",f"hue=h={n*67%360},rotate=t*{1+n%3}","-frames:v",str(frames*up//nth),"-pix_fmt","yuv420p","-crf","10",f); return f
def pictures(f, fps):
    raw=subprocess.run([P.FFMPEG,"-v","error","-i",str(f),"-vf",f"fps={fps},scale=32:20:flags=area,format=gray","-f","rawvideo","-"],capture_output=True).stdout
    return [raw[i:i+640] for i in range(0,len(raw),640)]
def far(a, b): return sum(abs(x-y) for x,y in zip(a,b))/len(a)
def make(v, to, look="fill"): api("POST",f"/film/{v['fid']}/export",{"to":to,"look":look}); return wait(v["fid"])

def played(v):
    """Unpack a film's zip and check that its timeline shows the film, picture by picture. Returns the folder and the names on the second video track."""
    d=TMP/uuid.uuid4().hex; zipfile.ZipFile(OUT/v["exports"][-1]["file"]).extractall(d); seq=ET.parse(d/"film.xml").getroot().find("sequence"); num=lambda e,k: int(e.find(k).text)
    fps=v["settings"]["fps"]; real=pictures(OUT/v["file"],fps); total=num(seq,"duration"); assert total==len(real) and num(seq,"rate/timebase")==fps, (total,len(real))
    files={f.get("id"):f.find("pathurl").text for f in seq.iter("file") if len(f)}; assert all((d/x).is_file() for x in files.values()) and {f.get("id") for f in seq.iter("file")}==set(files), files
    shown=[None]*total; tracks=seq.findall("media/video/track")
    for t in tracks:
        last=0
        for c in t.findall("clipitem"):
            a,b,first,end=(num(c,k) for k in ("start","end","in","out")); assert last<=a<b<=total and b-a==end-first, (last,a,b,first,end); last=b
            seen=pictures(d/files[c.find("file").get("id")],fps); assert len(seen)>=end; shown[a:b]=seen[first:end]
    off=[(i,a and round(far(a,b),1)) for i,(a,b) in enumerate(zip(shown,real)) if a is None or far(a,b)>3]; assert not off, off
    for t in seq.findall("media/audio/track"):
        c,=t.findall("clipitem"); assert (num(c,"start"),num(c,"end"))==(0,total) and abs(P.ff_dur(d/files[c.find("file").get("id")])-total/fps)<.03
    return d,[Path(files[c.find("file").get("id")]).stem for c in tracks[1].findall("clipitem")] if len(tracks)>1 else []

def test_editor():
    fake_engines(); P.comfy_i2v=moving; threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=PORT,log_level="error"),daemon=True).start()
    for _ in range(50):
        try: api("GET","/films"); break
        except OSError: time.sleep(0.2)
    v=api("POST","/film",{"synopsis":"x","settings":{"fmt":"Custom","cw":320,"ch":192,"sfx":True,"match":False,"finish":"none"}}); fid=v["fid"]
    api("POST",f"/film/{fid}/export",{"to":"editor"},fail=400); assert v["exports"]==[]   # nothing to export yet
    v=run(edit(v,title="A & <B> \x07")); assert v["status"]=="done"
    for bad in ({"to":"../x"},{"to":[]},{"to":["tiktok","../x"]},{"to":"tiktok","look":"stretch"}): api("POST",f"/film/{fid}/export",bad,fail=400)
    api("POST","/film/f_nothing/export",{"to":"editor"},fail=404)

    # only cuts: the scenes themselves, untouched, and nothing above them
    CALLS.clear(); v=make(v,"editor"); assert not CALLS and v["status"]=="done" and [x["to"] for x in v["exports"]]==["editor"], CALLS
    d,above=played(v); assert not above and sorted(x.name for x in d.iterdir())==["effects.wav","film.xml","music.wav","read me.txt","scene-01.mp4","scene-02.mp4","scene-03.mp4","subtitles.srt","voice.wav"]
    ctx=film.load(fid); assert all((d/f"scene-{i+1:02}.mp4").read_bytes()==(OUT/film.take(ctx,s)["clip"]).read_bytes() for i,s in enumerate(ctx["scenes"]))
    at,sec,_=ctx["said"][0]; vol=lambda a,b: loud(d/"voice.wav",a,b); assert vol(0,at-.05)<-60<-30<vol(at,at+sec) and vol(at+sec+.1,6)<-60, (vol(0,at-.05),vol(at,at+sec))

    # trimmed at both ends: the files stay whole, and the timeline leaves out what the film leaves out
    v=run(edit(v,scenes=[{**s,"trims":[[.5,.25] if i<2 else [0,.5]]} for i,s in enumerate(v["scenes"])],settings={"match":True,"match_by":100,"finish":"vintage"})); assert v["scenes"][0]["takes"][0]["trim"], v
    whole=sum(t["sec"] for t in (s["takes"][0] for s in v["scenes"])); assert abs(P.ff_dur(OUT/v["file"])-(whole-2-2/24))<.05
    v=make(v,"editor"); d,above=played(v); assert "Vintage" in (d/"read me.txt").read_text(encoding="utf-8"); assert not above and abs(P.ff_dur(d/"scene-01.mp4")-v["scenes"][0]["takes"][0]["sec"])<.05
    v=make(v,"square"); assert abs(P.ff_dur(OUT/v["exports"][-1]["file"])-P.ff_dur(OUT/v["file"]))<.05
    v=run(edit(v,scenes=[{**s,"trims":[[0,0]]} for s in v["scenes"]],settings={"match":False,"finish":"none"})); v=make(v,"editor")

    # a transition, fades and an end card: they are on the second track, and the timeline is still the film
    old=OUT/v["exports"][0]["file"]; v=edit(v,scenes=[{**s,"enter":["","","dissolve"][i],"enter_sec":1} for i,s in enumerate(v["scenes"])],settings={"fade":True})
    api("POST",f"/film/{fid}/export",{"to":"editor"},fail=400); v=run(v); assert v["exports"]==[] and v["status"]=="done" and not old.exists()
    v=make(v,"editor"); assert played(v)[1]==["fade-in","scene-03-dissolve","fade-out"]
    v=run(edit(v,settings={"card":True,"card_sec":2,"card_text":"The end","music":False,"sfx":False,"upscale":"1080p"})); v=make(v,"editor")
    d,above=played(v); assert above==["fade-in","scene-03-dissolve","end-card"] and not (d/"music.wav").exists() and not (d/"effects.wav").exists() and P.ff_size(d/"end-card.mp4")==(320,192), above
    return v

def test_platform(v):
    # every shape: as long as the film, with its sound, and the text drawn for the new frame
    keep=TMP/"film.mp4"; shutil.copy(OUT/v["file"],keep); dur=P.ff_dur(keep); CALLS.clear()
    for to,look in (("tiktok","fill"),("feed","fit"),("youtube","fit"),("square","fill")):
        v=make(v,to,look); f=OUT/v["exports"][-1]["file"]; p=config.PLATFORMS[to]
        assert v["exports"][-1]["to"]==to and v["exports"][-1]["look"]==look and P.ff_size(f)==(p["w"],p["h"]) and abs(P.ff_dur(f)-dur)<.05 and abs(loud(f,0,dur)-loud(keep,0,dur))<1.5, (to,P.ff_size(f),P.ff_dur(f),dur)
    files=lambda: {x.name for x in OUT.glob(f"{v['fid']}_export*")}; assert not CALLS and v["status"]=="done" and [x["to"] for x in v["exports"]]==["editor","tiktok","feed","youtube","square"] and files()=={x["file"] for x in v["exports"]}, (CALLS,files())
    # several at once, each once; one that is made again takes the place of the old one. What is finished stays when a later one fails, and no file is left behind
    v=make(v,["square","feed","square"],"fit"); assert [(x["to"],x["look"]) for x in v["exports"]]==[("editor","fill"),("tiktok","fill"),("youtube","fit"),("square","fit"),("feed","fit")] and files()=={x["file"] for x in v["exports"]}, v["exports"]
    was=export.for_platform; parts=[]
    def breaks(j,ctx,tmp,p,look):
        parts.append(film.view(ctx,j)["job"]["part"])
        if p["name"]=="Reels": raise RuntimeError("no space")
        return was(j,ctx,tmp,p,look)
    export.for_platform=breaks; api("POST",f"/film/{v['fid']}/export",{"to":["shorts","reels","tiktok"]}); v=wait(v["fid"],ok=False); export.for_platform=was
    assert "no space" in v["error"] and v["exports"][-1]["to"]=="shorts" and "tiktok" in [x["to"] for x in v["exports"]] and parts==["Shorts (1 of 3)","Reels (2 of 3)"] and files()=={x["file"] for x in v["exports"]}, (v,parts)
    # a film from before that kept one
    ctx=film.load(v["fid"]); ctx["export"]=ctx.pop("exports")[0]; film.save(ctx); assert [x["to"] for x in api("GET",f"/film/{v['fid']}")["exports"]]==["editor"]
    v=make(run(edit(v,settings={"card":False,"fade":False})),"tiktok"); plain=TMP/"plain.mp4"; shutil.copy(OUT/v["exports"][-1]["file"],plain); at=film.load(v["fid"])["said"][0][0]+.3
    v=make(run(edit(v,settings={"captions":"Box"})),"tiktok"); P.frame_at(plain,at,TMP/"a.png"); P.frame_at(OUT/v["exports"][-1]["file"],at,TMP/"b.png")
    P.ff("-i",TMP/"a.png","-i",TMP/"b.png","-filter_complex","blend=all_mode=difference",TMP/"c.png")
    assert grey(TMP/"c.png",0,"iw*0.3:ih*0.05:iw*0.35:ih*0.75")>25 and grey(TMP/"c.png",0,"iw:ih*0.7:0:0")<3, "the caption belongs low in the middle of the new frame"
    return v

def test_package(v):
    """Everything of the film in one zip: this film at the top, its versions in folders, and only what is there."""
    from test_library import fetch
    fid=v["fid"]; get=lambda q="",code=200,of=fid: fetch(f"/film/{of}/package{q}",code); show=lambda: json.loads(get()); names=lambda q,of=fid: sorted(zipfile.ZipFile(io.BytesIO(get(".zip?films="+q,200,of))).namelist())
    v=edit(v,title='Ayşe\'s: <b> "film"/1'); base="Ayşe's b film1"; v=make(v,["square","editor"]); p=show(); one,=p["films"]
    assert one["done"] and one["platforms"]==["TikTok","Square"] and len(one["subtitles"])==1 and not one["post"] and not one["cover"] and one["editor"]>1000 and p["posters"]==[],p
    top=[f"{base}.mp4","Platforms/Square 1080x1080.mp4","Platforms/TikTok 1080x1920.mp4",f"Subtitles/{config.LANG_NAMES[one['subtitles'][0]]}.srt"]; assert names(fid)==sorted(top),names(fid)
    # the text and the cover
    photo=media("cover.png","-f","lavfi","-i","testsrc=s=300x200","-frames:v","1"); w=send(f"/film/{fid}/cover",photo); assert faces.read(OUT/w["cover"]).shape==(200,300,3)
    again=send(f"/film/{fid}/cover",photo); assert again["cover"]!=w["cover"] and [x.name for x in OUT.glob(fid+"_cover*")]==[again["cover"]]; send(f"/film/{fid}/cover",b"nothing",400); send(f"/film/{'0'*12}/cover",photo,404)
    api("POST",f"/film/{fid}/post",{"post":{"title":"Kapı","words":"Kim o?","tags":""}}); v=api("GET",f"/film/{fid}"); assert v["cover"]==again["cover"] and v["post"]["title"]=="Kapı" and v["status"]=="done" and not list(OUT.glob("*_upload")),v
    # versions: each in a folder with a name of its own; one that is not finished cannot go in, and a plain copy is another film
    a,b=(api("POST",f"/film/{fid}/copy",{"name":"Subtitles"}) for _ in range(2)); api("POST",f"/film/{fid}/copy",{}); c=api("POST",f"/film/{a['fid']}/copy",{"name":"Rain"})
    c=edit(c,scenes=[{**s,"visual":"rain"} for s in c["scenes"]]); p=show(); assert p["films"][0]["fid"]==fid and {x["fid"]:x["done"] for x in p["films"]}=={fid:True,a["fid"]:True,b["fid"]:True,c["fid"]:False},p
    get(".zip?films="+c["fid"],400); get(".zip",400); get(".zip?films=000000000000",400); get("",404,"0"*12); get(".zip?films="+fid,404,"0"*12)
    z=zipfile.ZipFile(io.BytesIO(get(f".zip?films={fid},{a['fid']},{b['fid']}&editor=true"))); n=z.namelist(); assert z.testzip() is None and z.read(base+".mp4")==(OUT/v["file"]).read_bytes() and z.read("Text for the post.txt").decode()=="Kapı\n\nKim o?" and z.read("Cover.jpg")==(OUT/v["cover"]).read_bytes()
    assert {x.split("/")[0] for x in n}=={base+".mp4","Platforms","Subtitles","Text for the post.txt","Cover.jpg","Video editor.zip","Subtitles 2","Subtitles 3"} and f"Subtitles 2/{base} (Subtitles).mp4" in n,n
    # seen from a version, the first film is in a folder with its title
    n=names(f"{fid},{a['fid']}",a["fid"]); assert f"{base} (Subtitles).mp4" in n and f"{base}/{base}.mp4" in n and f"{base}/Cover.jpg" in n and "Cover.jpg" not in n,n
    # a second language: files beside the one that programs look for
    said=film.subtitles; film.subtitles=lambda ctx: {**(got:=said(ctx)),"de":[(a,b,"Hallo") for a,b,_ in next(iter(got.values()))]}
    try: v=make(v,"editor"); z=zipfile.ZipFile(OUT/v["exports"][-1]["file"]); assert {"subtitles.srt","subtitles.de.srt"}<{*z.namelist()} and b"Hallo" in z.read("subtitles.de.srt") and b"each language" in z.read("read me.txt"),z.namelist()
    finally: film.subtitles=said

def test_review(v):
    # what people write: the page's own text, an e-mail, and times that are none
    r=review.read("Notes on “A”\nVersion: 2\nFrom: Ayşe\nAnswer: Changes, please\n\nMore calm\n0:12.7 The logo\n0:20 Too dark",48)
    assert r=={"no":2,"by":"Ayşe","ok":False,"notes":[{"at":None,"text":"More calm"},{"at":12.7,"text":"The logo"},{"at":20.0,"text":"Too dark"}]}, r
    r=review.read("Hi,\r\n\r\n> - 0:03 - 0:05: louder\r\n>   and warmer\r\n[00:00:07] -3 dB here\r\n0:09\r\nthe hat\r\n\r\nIs the cat at 0:30 yours?\r\nCall me at 15:30, ratio 16:9",48)["notes"]
    assert r==[{"at":None,"text":"Hi,"},{"at":3.0,"text":"louder and warmer"},{"at":7.0,"text":"-3 dB here"},{"at":9.0,"text":"the hat"},{"at":30.0,"text":"Is the cat at 0:30 yours?"},{"at":None,"text":"Call me at 15:30, ratio 16:9"}], r
    # the page: the film in it is as long as the film, and no title can break out of it
    fid=v["fid"]; to=f"/film/{fid}/notes"; v=run(edit(v,title='</script><b>"x" & Co')); v=make(v,"review"); x=v["exports"][-1]; page=(OUT/x["file"]).read_text(encoding="utf-8")
    assert x["to"]=="review" and x["file"].endswith(".html") and page.count("</script>")==3 and "<b>" not in page and "{{" not in page and [s["no"] for s in v["review"]["sent"]]==[1]
    small=TMP/"small.mp4"; small.write_bytes(base64.b64decode(re.search(r'id="film">([^<]+)<',page)[1])); assert abs(P.ff_dur(small)-P.ff_dur(OUT/v["file"]))<.1 and min(P.ff_size(small))<=720
    facts=json.loads(re.search(r'id="facts">([^<]+)<',page)[1]); assert facts["title"]==v["title"] and len(facts["scenes"])==len(v["scenes"])==3, facts
    # the answer: a note hangs on its scene, the same answer twice is one, and an answer to an old version is about that version
    at=facts["scenes"][1]+.5; text=f"Version: 1\nFrom: Ayşe\nAnswer: Changes, please\n\nMore calm\n0:{at:04.1f} The logo"; r=api("POST",to,{"text":text}); calm,logo=r["review"]["notes"]
    assert r["new"]==2 and logo["scene"]==v["scenes"][1]["id"] and .3<logo["into"]<.7 and logo["by"]=="Ayşe" and not calm["scene"] and r["review"]["answer"]["ok"] is False and r["review"]["answer"]["film"]==v["file"], r
    assert api("POST",to,{"text":text})["new"]==0; own=api("POST",to,{"text":"mine\nhere","at":0})["review"]["notes"][-1]; assert (own["text"],own["scene"],own["by"])==("mine here",v["scenes"][0]["id"],"")
    v=run(edit(v,scenes=[v["scenes"][0],*v["scenes"][2:]],title="B")); v=make(v,"review"); assert [s["no"] for s in v["review"]["sent"]]==[1,2] and len(v["review"]["notes"])==3
    r=api("POST",to,{"text":text.replace("The logo","The hat").replace("Changes, please","Approved")})["review"]; assert r["notes"][-1]["scene"]==logo["scene"] and r["answer"]["ok"] and r["answer"]["film"]!=v["file"], r
    # ticking off, deleting, and what is refused
    assert [n["done"] for n in api("POST",f"{to}/{own['id']}",{"done":True})["review"]["notes"]]==[False,False,True,False]; r=api("DELETE",f"{to}/{calm['id']}")["review"]["notes"]; assert len(r)==3 and api("GET",f"/film/{fid}")["review"]["notes"]==r
    for bad in ({"text":" "},{"text":"Version: 1"},{"text":"x","at":-1}): api("POST",to,bad,fail=400)
    api("POST",f"{to}/{calm['id']}",{"done":True},fail=404); api("DELETE",f"{to}/{calm['id']}",fail=404); api("POST","/film/f_nothing/notes",{"text":"x"},fail=404)

def test_window():
    was=faces.ready,faces.read,faces.find; media("wide.mp4","-f","lavfi","-i","testsrc=s=320x180:d=1"); clip=[(TMP/"wide.mp4",0,1)]
    class Im: shape=(180,320,3)
    def at(*boxes, W=1080, H=1920): faces.find=lambda im: [(None,b) for b in boxes]; return export.window(clip,W,H,TMP)
    try:
        faces.ready=lambda: False; assert at((280,40,30,30))==(.5,.5)
        faces.ready=lambda: True; faces.read=lambda p: Im
        assert at()==(.5,.5) and at((280,40,30,30))[0]>.95 and at((280,40,30,30))[1]==.5 and abs(at((145,40,30,30))[0]-.5)<.02
        assert .6<at((200,40,60,60),(10,40,10,10))[0]<.95   # not all of them fit: the large one
        assert at((100,5,30,30),W=1920,H=540)[0]==.5 and at((100,5,30,30),W=1920,H=540)[1]<.05   # a wider frame moves up and down
    finally: faces.ready,faces.read,faces.find=was

if __name__ == "__main__":
    test_window(); v=test_platform(test_editor()); test_package(v); test_review(api("GET",f"/film/{v['fid']}")); shutil.rmtree(TMP,ignore_errors=True); print("export self-check OK")
