"""Self-check for matching colours: takes that are nearly alike come closer, takes that are meant to differ stay. Run: python backend/test_grade.py"""
import pathlib, shutil, sys, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import numpy as np
import grade, pipeline as P

def by(looks, lights=None, joined=None, strength=1, secs=None):
    n=len(looks); return np.log2(grade.gains([np.array(x,float) for x in looks], secs or [4]*n, lights or [""]*n, joined or [False]*n, strength))

def test_gains():
    a,b,night=(-1,-1,-1),(-1.2,-1.1,-1.3),(-3,-2.9,-2.8)
    g=by([a,b]); assert (g[0]<0).all() and (g[1]>0).all() and abs(np.add(a,g[0])-np.add(b,g[1])).max()<0.1, g       # they meet in the middle
    assert np.allclose(by([a,b],strength=0.5),g/2) and not by([a,b],strength=0).any() and not by([a]).any() and not by([a,a]).any()
    g=by([a,night,b]); assert abs(g[1]).max()<0.01 and abs(g-by([a,b])[[0,0,1]])[[0,2]].max()<0.01, g            # a night between two days
    warm=(-0.7,-1,-1.3); far=(-1.6,-1,-0.4); assert abs(by([warm,far])).max()<0.01                                     # as bright, another colour
    assert not by([a,b],["moonlight","dawn"]).any() and by([a,b],["","dawn"]).any() and by([a,b],["dawn","dawn"]).any()   # what the scenes say counts first
    assert abs(by([a]*9+[(-1.5,-1.5,-1.5)])).max()<=grade.MOST+1e-9                                                  # many against one: never more than this
    g=by([a,b,(-1.4,-1.4,-1.4),a],joined=[False,False,True,False]); assert (g[1]==g[2]).all() and (g[1]!=g[0]).any()     # one long shot, one correction

def test_clips():
    """On real files: nearer afterwards, the same for the whole take, and not a frame longer or shorter."""
    tmp=pathlib.Path(tempfile.mkdtemp()); grey=lambda y,u,name: P.ff("-f","lavfi","-i",f"nullsrc=s=64x64:d=2:r=24,geq=lum='{y}+X/2':cb={u}:cr=128","-pix_fmt","yuv420p",tmp/name) and tmp/name
    try:
        clips=[grey(90,128,"a.mp4"),grey(110,122,"b.mp4")]; looks=[grade.measure(c,0,2) for c in clips]; gains=grade.gains(looks,[2,2],["",""],[False,False],1)
        plain=P.ff_dur(P.concat_clips(clips,tmp/"plain.mp4",24,cuts=[(0,0.5),(0.25,0)])); f=P.concat_clips(clips,tmp/"even.mp4",24,cuts=[(0,0.5),(0.25,0)],gains=gains)
        assert abs(P.ff_dur(f)-plain)<0.01, (P.ff_dur(f),plain)
        a,b,c=(grade.measure(f,at,0.4) for at in (0,1.6,2.6)); before=abs(looks[0]-looks[1]).max(); assert before>0.2 and abs(a-b).max()<before/2 and abs(b-c).max()<0.03, (before,a,b,c)
        assert len({tuple(grade.measure(clips[0],0,s).round(1)) for s in (0.04,0.3,2)})==1                               # even a single frame can be measured
        still=P.frame_at(clips[1],0,tmp/"b.png"); P.ff("-i",clips[0],"-vf",grade.like(clips[0],still),tmp/"like.mp4"); a,b=grade.measure(tmp/"like.mp4",0,0.4),grade.measure(clips[1],0,0.4); assert abs(a-b).max()<0.05<before, (a,b)  # the colours of a picture
        try: grade.measure(tmp/"none.mp4",0,1); raise AssertionError("measured nothing")
        except RuntimeError: pass
    finally: shutil.rmtree(tmp,ignore_errors=True)

if __name__=="__main__": test_gains(); test_clips(); print("grade self-check OK")
