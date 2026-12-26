"""Self-check for place.py: the films move to another folder, and nothing is lost on the way. Run: python test_place.py"""
import http.client, json, os, shutil, socket, subprocess, sys, threading, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent)); import config, scratch
TMP=scratch.folder().resolve(); HERE=TMP/"slate/backend"; HERE.mkdir(parents=True); FAR=TMP/"disk/Slate films"
config.HERE=config.FILMS=HERE; config.DATA=TMP/"slate/data"; config.OUTDIR=HERE/"outputs"; config.OUTDIR.mkdir(); config.AWAY=None; config.SETTINGS.clear()
import filmfile, place, setup, trash
import models as M
import pipeline as P
import server, uvicorn
from web import jobs, studio

A,B,C="a"*12,"b"*12,"c"*12; OUT=config.OUTDIR
def put(home, name, text, at=None):
    f=home/name; f.parent.mkdir(parents=True,exist_ok=True); f.write_text(text); at and os.utime(f,(at,at)); return f
def all_(home): return {f.relative_to(home).as_posix():f.read_text() for f in home.rglob("*") if f.is_file()}
def refused(fn, *a):
    try: fn(*a)
    except (M.Problem,filmfile.Problem) as e: return str(e)
    raise AssertionError("not refused")
def fresh(now=HERE, **settings):
    """As after a start."""
    place.HOME=now; place.OUTDIR=now/"outputs"; place.to=None; place.lost=False; place.sent.clear(); place.added.clear(); config.SETTINGS.clear(); setup.save(**settings)
def clean():
    for d in (HERE/"outputs",HERE/"deleted",TMP/"disk"): shutil.rmtree(d,ignore_errors=True)
    OUT.mkdir(); fresh()

def test_wish():
    put(HERE,f"outputs/{A}.mp4","film")
    assert "whole path" in refused(place.wish,"films") and "already" in refused(place.wish,HERE) and "already" in refused(place.wish,"")
    assert "Slate Studio itself" in refused(place.wish,HERE.parent) and "Slate Studio itself" in refused(place.wish,HERE.parent/"films")
    put(TMP,"disk/other/outputs/thesis.docx","mine"); assert "something else" in refused(place.wish,TMP/"disk/other")
    put(TMP,"disk/file","x"); assert "cannot write" in refused(place.wish,TMP/"disk/file")
    assert place.wish(f' "{FAR}" ')==FAR and FAR.is_dir()
    fresh(FAR); put(FAR,"outputs/x","x"); assert "in now" in refused(place.wish,FAR/"outputs/new") and place.wish("")==HERE

def test_move():
    clean(); old=time.time()-9000
    put(HERE,f"outputs/{A}.job.json","one",old); put(HERE,f"outputs/{A}.mp4","film",old); put(HERE,f"outputs/{B}.mp4","goes",old); put(HERE,f"deleted/{C}/{C}.mp4","bin",old)
    put(FAR,f"outputs/{C}.job.json","from before"); j={}; place.move(FAR,j)
    assert j["share"]==1 and place.to==FAR and "films" not in config.SETTINGS  # nothing counts yet
    assert abs((FAR/f"outputs/{A}.mp4").stat().st_mtime-old)<2 and all_(FAR)=={**all_(HERE),f"outputs/{C}.job.json":"from before"}
    # until Slate has ended: one is changed (as long as before, at the same time), one is deleted, one is new
    put(HERE,f"outputs/{A}.job.json","two",old+1); trash.OUTDIR=OUT; assert trash.put(B); put(HERE,f"outputs/{C}_new.mp4","new")
    place.finish(); s=M.stored("settings.json"); assert s=={"films":str(FAR),"old_films":[str(HERE)]}
    assert all_(FAR)=={**all_(HERE),f"outputs/{C}.job.json":"from before"} and all_(FAR)[f"outputs/{A}.job.json"]=="two" and f"outputs/{B}.mp4" not in all_(FAR)
    # after the start: the old copy is shown, stands in the way back, and goes when the user says so
    fresh(FAR,**s); v=place.status(lambda j: False); assert v["at"]==str(FAR) and not v["own"] and not v["away"] and [o["path"] for o in v["old"]]==[str(HERE)] and v["old"][0]["size"]>0
    assert "old copy" in refused(place.wish,""); before=all_(FAR); place.forget()
    assert not (HERE/"outputs").exists() and not (HERE/"deleted").exists() and HERE.is_dir() and all_(FAR)==before and M.stored("settings.json")=={"films":str(FAR)}
    # and back again
    place.move(place.wish(""),{}); place.finish(); assert all_(HERE)==before and M.stored("settings.json")=={"old_films":[str(FAR)]}
    fresh(HERE,**M.stored("settings.json")); place.forget(); assert not FAR.exists() and not config.SETTINGS.get("old_films")

def test_stop():
    clean(); put(HERE,f"outputs/{A}.mp4","new"); put(HERE,f"outputs/{B}.mp4","b"); put(FAR,f"outputs/{A}.mp4","of old",time.time()-900); put(FAR,f"outputs/{C}.mp4","stays")
    put(FAR,f"outputs/{B}.mp4","newer",time.time()+900); n=[0]
    def stop():
        n[0]+=1
        if n[0]>1: raise P.Cancelled()
    was,P.check_stop=P.check_stop,stop
    try: place.move(FAR,{}); raise AssertionError
    except P.Cancelled: pass
    finally: P.check_stop=was
    assert place.to is None and all_(FAR)=={f"outputs/{A}.mp4":"new",f"outputs/{B}.mp4":"newer",f"outputs/{C}.mp4":"stays"}  # only what was not there goes away again
    place.finish(); assert "films" not in config.SETTINGS
    room,filmfile.room=filmfile.room,lambda *a: filmfile_full()
    def filmfile_full(): raise filmfile.Problem("Not enough disk space")
    try:
        shutil.rmtree(TMP/"disk"); assert "disk space" in refused(place.move,place.wish(FAR),{}) and not FAR.exists() and place.to is None
        filmfile.room=room; place.move(place.wish(FAR),{}); filmfile.room=lambda *a: filmfile_full(); place.finish()
        assert M.stored("settings.json")=={"films_failed":"Not enough disk space"} and not FAR.exists() and len(all_(HERE))==2
    finally: filmfile.room=room
    # the disk with the settings is full at the last step: the films stay where they are, and Slate starts again all the same
    fresh(); was=all_(HERE); place.move(place.wish(FAR),{}); real=M.store
    def full(*a): raise OSError(28,"No space left on device")
    M.store=full; place.finish(); M.store=real; assert "films" not in config.SETTINGS and "films" not in M.stored("settings.json") and all_(HERE)==was and not FAR.exists()
    # the disk with the films is pulled out while they are copied
    fresh(); place.move(place.wish(FAR),{}); os.rename(OUT,HERE/"gone"); place.finish(); os.rename(HERE/"gone",OUT)
    assert "films" not in config.SETTINGS and "not connected" in config.SETTINGS["films_failed"] and len(all_(HERE))==2

def test_away():
    """The program itself, with a folder that is not there."""
    app=TMP/"app/backend"; app.mkdir(parents=True); [shutil.copy(Path(__file__).with_name(f),app) for f in ("config.py","families.py")]; far=TMP/"usb/films"
    put(TMP,"app/data/settings.json",json.dumps({"films":str(far)}))
    def says(): return subprocess.run([sys.executable,"-c",f"import sys; sys.path.insert(0,{str(app)!r}); import config; print(config.AWAY); print(config.OUTDIR)"],capture_output=True,text=True,check=True).stdout.split("\n")[:2]
    assert says()==[str(far),str(TMP/"app/data/away")] and not far.exists() and not (app/"outputs").exists()
    (far/"outputs").mkdir(parents=True); assert says()==["None",str(far/"outputs")]
    (TMP/"app/data/settings.json").unlink(); assert says()==["None",str(app/"outputs")]

def test_http():
    clean(); put(HERE,f"outputs/{A}.mp4","film"); again=[]; studio.restart=lambda: again.append(1); studio.restart.on=False; M.start_scan=lambda *a,**k: None; studio.HERE=Path(__file__).parent
    with socket.socket() as free: free.bind(("127.0.0.1",0)); port=free.getsockname()[1]
    threading.Thread(target=lambda: uvicorn.run(server.app,host="127.0.0.1",port=port,log_level="error"),daemon=True).start()
    def api(method, path, body=None):
        c=http.client.HTTPConnection("127.0.0.1",port,timeout=60); c.request(method,path,json.dumps(body) if body is not None else None,{"Content-Type":"application/json"}); r=c.getresponse(); return r.status,json.loads(r.read())
    for _ in range(50):
        try: api("GET","/setup/films"); break
        except OSError: time.sleep(.2)
    assert api("GET","/setup/films")[1]=={"at":str(HERE),"base":str(HERE),"own":True,"away":False,"size":4,"old":[],"failed":"","job":"","elsewhere":[]}
    assert api("POST","/setup/films",{"folder":"films"})[0]==400
    job=api("POST","/setup/films",{"folder":str(FAR)})[1]["job_id"]
    while api("GET","/status/"+job)[1]["status"]=="running": time.sleep(.05)
    assert api("GET","/status/"+job)[1]["status"]=="done" and again==[1] and place.to==FAR; place.to=None
    h=api("GET","/health")[1]; assert h["away"]=="" and h["free"]>0
    # the disk goes away: nothing is written, but another folder can be chosen; the old one is not offered for deletion
    os.rename(OUT,HERE/"gone"); assert api("GET","/health")[1]["away"]==str(HERE)
    assert api("POST","/library",{})[0]==409 and api("POST","/api/v1/jobs",{})[1]["error"]["message"].startswith("The disk") and api("DELETE","/setup/films")[0]==400
    assert api("POST","/setup/films",{"folder":str(TMP/"disk/new")})==(200,{}) and again==[1,1] and M.stored("settings.json")=={"films":str(TMP/"disk/new")} and (TMP/"disk/new/outputs").is_dir()
    os.rename(HERE/"gone",OUT); assert api("GET","/health")[1]["away"]=="" and api("POST","/library",{})[0]!=409

if __name__=="__main__":
    try: test_wish(); test_move(); test_stop(); test_away(); test_http(); print("place self-check OK")
    finally: jobs.JOBS.clear()
