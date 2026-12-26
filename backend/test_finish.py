"""Self-check for the look of the whole film and for matching contrast: what the filters do to real pictures. Run: python backend/test_finish.py"""
import colorsys, json, pathlib, shutil, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import config, scratch; TMP=scratch.folder(); config.DATA=TMP/"data"; config.OUTDIR=TMP/"out"; config.COMFY_IN=TMP/"in"; config.OUTDIR.mkdir(); config.COMFY_IN.mkdir()
import numpy as np
import film, finish, grade, planner, pipeline as P

def clip(name, picture, sec=1): P.ff("-f","lavfi","-i",f"nullsrc=s=160x96:d={sec}:r=24,{picture}","-pix_fmt","yuv420p","-crf","4",TMP/name); return TMP/name
def pixels(f, at=0.2):
    P.frame_at(f,at,TMP/"p.ppm"); d=(TMP/"p.ppm").read_bytes(); return np.frombuffer(d[-160*96*3:],np.uint8).reshape(96,160,3).astype(float)
def seen(f): return pixels(f)[20:76,30:130]  # without the corners

def test_looks():
    ramp=clip("ramp.mp4","geq=r='X*255/159':g='X*255/159':b='X*255/159'"); skin=clip("skin.mp4","geq=r=205:g=150:b=120"); plain=pixels(P.concat_clips([ramp],TMP/"plain.mp4",24))
    for name,look in finish.LOOKS.items():
        f=P.concat_clips([ramp],TMP/"f.mp4",24,look=name); now=pixels(f); r,g,b=seen(P.concat_clips([skin],TMP/"s.mp4",24,look=name)).mean((0,1))
        assert abs(P.ff_dur(f)-P.ff_dur(ramp))<.01 and P.ff_size(f)==(160,96), name
        middle=now[40:56].mean(0).mean(1); assert (np.diff(np.convolve(middle,np.ones(9)/9,"valid"))>-1.5).all(), (name,"a brighter thing stays brighter")
        assert r>=g-1 and g>=b-1 and g-(r+b)/2<0 or not look["colour"], (name,r,g,b)                      # skin never turns green
        assert (abs(now-plain).max()<4)==(name=="none"), name
        # the page shows the same: its tables against the film, in the middle of the picture, where no corner is darker
        table=finish.shown()[name]; x=np.array([205,150,120])/255; x=np.clip(np.array(table["matrix"])@x,0,1); page=[np.interp(v,np.linspace(0,1,len(t)),t)*255 for v,t in zip(x,table["tables"])]
        assert abs(np.array(page)-[r,g,b]).max()<9, (name,page,(r,g,b))
    # warm is golden, not pink: grey turns yellowish, and a blue sky stays blue and does not go towards green
    hue=lambda name,*c: (lambda t: colorsys.rgb_to_hsv(*(np.interp(v/255,np.linspace(0,1,len(k)),k) for v,k in zip(c,t))))(finish.shown()[name]["tables"])[0]*360
    for name in ("warm film","vintage"): assert 25<hue(name,128,128,128)<42 and 192<hue(name,150,180,215)<220, (name,hue(name,128,128,128),hue(name,150,180,215))
    r,g,b=seen(P.concat_clips([skin],TMP/"s.mp4",24,look="black and white")).mean((0,1)); assert max(r,g,b)-min(r,g,b)<2
    for old in ("",None,"none","no such look"): assert not finish.graph(old,160,96)
    finish.ON=False; assert not finish.graph("vintage",160,96) and finish.encode(last=False)[-1]=="18"; finish.ON=True

def test_choice():
    """The writer names a look; else the words of the style do; drawings are left alone, and so is what the user cut from their own files."""
    for style,look in (("monochrome black and white photograph","black and white"),("1970s film stock, faded","vintage"),("hand-drawn anime film","none"),("golden light, cosy","warm film"),("icy blue thriller","cool thriller"),("a plain story",finish.BEST)): assert finish.suits(style)==look, (style,finish.suits(style))
    made=lambda mode="film",st={},**plan: film.create("x",mode,"",st,{"style":"ink","scenes":[{"visual":"a"}],**plan})["settings"]
    assert made()["finish"]=="natural" and made(finish="vintage")["finish"]=="vintage" and made(finish="gigantic",style="icy thriller")["finish"]=="cool thriller"
    assert made(st={"finish":"none"},finish="vintage")["finish"]=="none" and made("edit",finish="vintage")["finish"]=="none"
    assert planner.normalize_plan({"finish":" Vintage ","scenes":[{"visual":"a"}]})["finish"]=="vintage" and '"finish"' in planner.LOOK

def test_before():
    """A film from before keeps its looks and stays up to date until somebody chooses one."""
    ctx=film.create("x","film","",{},{"style":"ink","scenes":[{"visual":"a"},{"visual":"b"}]}); new=json.dumps(film.signature(ctx)); old=film.create("x","film","",{},{"style":"ink","scenes":[{"visual":"a"},{"visual":"b"}]})
    for k in ("finish","match_tone"): del old["settings"][k]
    film.complete(old); assert old["settings"]["finish"]=="none" and old["settings"]["match_tone"] is False and not any(x in json.dumps(film.signature(old)) for x in ("finish","tone")) and '"finish"' in new
    old["settings"]["finish"]="vintage"; assert "vintage" in json.dumps(film.signature(old))
    try: film.edit(old,{"settings":{"finish":"gigantic"}}); assert old["settings"]["finish"] in finish.LOOKS
    except ValueError: pass

def test_tone():
    """Two takes of one place, one of them flat and grey: they come nearer in brightness, black and contrast, as one shot and never green."""
    wave=lambda lo,hi: f"geq=lum='{lo}+({hi}-{lo})*X/159':cb=122:cr=138"; a=clip("a.mp4",wave(20,225)); b=clip("b.mp4",wave(62,190)); clips=[a,b]
    looks=[grade.measure(c,0,1) for c in clips]; tones=[grade.levels(c,0,1) for c in clips]
    plain=grade.gains(looks,[1,1],["",""],[False,False],1); both=grade.gains(looks,[1,1],["",""],[False,False],1,tones); assert len(plain[0])==3 and len(both[0])==5
    after=lambda gains: [np.array(grade.levels(P.concat_clips([c],TMP/f"t{i}.mp4",24,gains=[g]),0,1)) for i,(c,g) in enumerate(zip(clips,gains))]
    far=lambda t: abs(t[0]-t[1]).max(); was,then,now=far([np.array(t) for t in tones]),far(after(plain)),far(after(both)); assert now<was*.7 and now<then, (was,then,now)
    assert not any(len(g)==5 for g in grade.gains(looks,[1,1],["dawn","moonlight"],[False,False],1,tones)) and not any(len(g)==5 for g in grade.gains(looks,[1,1],["",""],[False,False],0,tones))
    g=np.log2([x[:3] for x in grade.gains([np.array([-1,-1.35,-1.]),np.array([-1,-.95,-1.])],[1,1],["",""],[False,False],1)]); assert (g[:,1]-g[:,0]).max()<=grade.GREEN+1e-6 and g[1,1]<g[1,0], g

def test_hold():
    """The last picture stays for the end card with a look too: some ffmpegs forget the frame rate at setpts, and tpad then adds nothing."""
    c=clip("hold.mp4","geq=r=205:g=150:b=120")
    for look in ("none","warm film"):
        for gains in ((),[(1,1,1),(1.1,1,.9)]): f=P.concat_clips([c,c],TMP/"held.mp4",24,hold=2,gains=gains,look=look); assert abs(P.ff_dur(f)-(4-1/24))<.05, (look,gains,P.ff_dur(f))

def test_encode():
    busy=clip("busy.mp4","geq=lum='random(1)*255':cb=128:cr=128"); assert finish.encode(last=False)!=finish.encode(last=True); size=lambda last: P.concat_clips([busy,busy],TMP/f"e{last}.mp4",24,last=last).stat().st_size; assert size(False)>size(True)

if __name__=="__main__":
    try: test_looks(); test_choice(); test_before(); test_tone(); test_hold(); test_encode(); print("ok: looks, the choice, films from before, contrast, the end card's time, encoding")
    finally: shutil.rmtree(TMP,ignore_errors=True)
