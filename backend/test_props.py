"""Self-check for things that change while they are handled: what the model notes in three pictures of a clip, what counts as a change, and what the film does then. A fake model answers."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config, scratch; TMP=scratch.folder(); config.DATA=TMP/"data"; config.OUTDIR=TMP/"out"; config.COMFY_IN=TMP/"in"; config.OUTDIR.mkdir(); config.COMFY_IN.mkdir()
import film, planner, props, reviewer, pipeline as P

n=lambda state="closed",colour="red",seen=True,clear=True: {"seen":seen,"clear":clear,"state":state,"colour":colour}
def told(*notes, words="She holds the diary"): return props.changed("diary",notes,words)
assert told(n(),n("open"),n())=="The diary changes: closed, then open, then closed"
assert told(n(),n("open"),n(),words="She opens the diary and closes it")                    # both at once is too much for one clip
assert told(n(),n("open"),n("open")) and not told(n(),n("open"),n("open"),words="She opens the old diary slowly")
assert told(n(),n("open"),n("open"),words="She strokes the cover, the closed diary stays closed")
assert "colour" in told(n(),n(),n(colour="dark blue")) and not told(n(colour="brown"),n(colour="dark brown"),n(colour="reddish brown"))
assert told(n(),n("open"),n("open"),words="She holds the closed diary") and not told(n("open"),n(),n(),words="She shuts the diary") and not told(n(),n(),n("open"),words="The closed box is open at the end")
# noted on real clips: a small lantern, a coat in changing light, and the diary that began all this, answered in the language of its name
assert not told(n("neither","yellow"),n("neither","green"),n("neither","white")) and not told(n("closed","black"),n("neither","dark blue"),n("closed","dark blue"))
assert told(n("closed","kahverengi"),n("open","white"),n("closed","kahverengi"))=="The diary changes: closed, then open, then closed"
# a colour counts as one clean change that three clear pictures agree on; dark ones look alike, so do pale ones, and what shines has no colour of its own
hue=lambda *c,**k: told(*(n("neither",x)|k for x in c)); assert hue("red","blue","blue") and hue("red","red","blue") and not hue("red","blue","red") and not hue("red","red","") and hue("red","dark blue","dark blue")
assert not hue("dark brown","navy","navy") and not hue("dark grey","black","black") and not hue("white","light grey","cream") and hue("white","black","black") and not hue("red","dark red","dark red") and not hue("yellow","blue","blue",shines=True)
# what cannot be seen well is no change, and neither is what the model cannot say
assert not told(n(),n("open",clear=False),n()) and not told(n(),n(seen=False),n()) and not told(n(),None,n("neither","")) and not told(None,None,None) and not told(n(colour=""),n(colour="the light"),n())

ASKED=[]; ANSWERS=[]
def ask(content, form, pics=(), more=False, **k): ASKED.append((content,more)); assert len(pics)==1; a=ANSWERS.pop(0); return a and {"things":[{"name":"diary",**a}]}
reviewer._ask=ask; clip=config.OUTDIR/"c.mp4"; P.ff("-f","lavfi","-i","testsrc2=s=64x64:r=24:d=1","-pix_fmt","yuv420p",clip)
ANSWERS[:]=[n(),n("open"),n()]; assert props.look(clip,1,["diary"],"She holds the diary")=="The diary changes: closed, then open, then closed"
assert [m for _,m in ASKED]==[True,True,False] and "diary" in ASKED[0][0] and "in English" in ASKED[0][0] and [f.name for f in config.OUTDIR.iterdir()]==["c.mp4"]
ANSWERS[:]=[n(),None,n()]; assert props.look(clip,1,["diary"],"")==""

# the film: a take in which a thing changes counts as weak, keeps the picture it began with, and the better take stays
def scene_of(kind="object"):
    s={**film.new_scene("aaaaaa"),**planner.normalize_scene({"visual":"Elif holds the diary","cast":["diary"]})}; s["cast"]=["d"]; s["image"]="a.png"
    s["takes"]=[{"clip":"c.mp4","thumb":"a.png","image":"a.png","sec":1,"size":[832,480],"qc":None,"follows":None}]; s["take"]=0
    return {"fid":"0"*12,"title":"x","style":"ink","mode":"film","cast":[{"id":"d","name":"diary","kind":kind,"look":"red leather","image":None}],"settings":{**film.DEFAULTS},"scenes":[s]},s
film.save=lambda ctx: None; P.release=lambda *a: None; reviewer.unload=lambda: None; score=[]; reviewer.verify_scene=lambda *a: {"match":score.pop(0) if score else 95,"depicts":"x","issues":"none"}
KEPT=[]
def again(j,ctx,i,chain=True,meet=True): s=ctx["scenes"][i]; KEPT.append(s["image"]); s["image"]=s["image"] or "new.png"; s["takes"].append({**s["takes"][0],"image":s["image"],"qc":None}); s["take"]=len(s["takes"])-1
film.new_take=again; film.meets=lambda *a: False
c,s=scene_of(); ANSWERS[:]=[n(),n("open"),n()]+[n()]*3; film.check({},c,0,True); q=s["takes"][0]["qc"]
assert q["match"]<c["settings"]["qc_threshold"] and q["issues"]=="The diary changes: closed, then open, then closed" and KEPT==["a.png"] and s["take"]==1 and s["takes"][1]["qc"]["match"]==95, (q,KEPT,s["take"])
KEPT.clear(); c,s=scene_of(); score[:]=[20]; ANSWERS[:]=[n(),n("open"),n()]+[n()]*3; film.check({},c,0,True); assert KEPT==[None] and "x" not in s["takes"][0]["qc"]["issues"]  # the picture itself was weak too
c,s=scene_of("person"); ASKED.clear(); film.check({},c,0,True); assert not ASKED and s["take"]==0
c,s=scene_of(); c["settings"]["autofix"]=False; ANSWERS[:]=[n(),n("open"),n()]; film.check({},c,0,True); assert s["take"]==0 and "diary" in s["takes"][0]["qc"]["issues"]

assert all(w in planner.SCENE for w in ("one action","stays closed","age and sex"))
print("ok: notes, changes, the second try, the writer's rules")
