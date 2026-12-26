"""Self-check for camera moves: which model films a scene, what its first picture shows, and what the page says about it. No engine needed."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config, scratch; TMP=scratch.folder(); config.DATA=TMP/"data"; config.OUTDIR=TMP/"out"; config.COMFY_IN=TMP/"in"; config.OUTDIR.mkdir(); config.COMFY_IN.mkdir()
import animate, film, motion, planner, pipeline as P

HAVE=set(); film.models.has=lambda sid: sid in HAVE; mine=[]; animate.usable=lambda: [*mine,*["ltx-2"]*("quick" in HAVE)]; animate.titles=lambda: {"mine":"My Wan","ltx-2":"LTX-2"}
def scene(**k): return {**film.new_scene("aaaaaa"),**planner.normalize_scene({"visual":"An old man on a pier","angle":"eye level",**k})}
def ctx(s, **st): return {"fid":"0"*12,"style":"ink","cast":[],"mode":"film","settings":{**film.DEFAULTS,**st},"scenes":[s]}
def by(move, **st): s=scene(motion=move); return film.films(ctx(s,**st),s)

# auto: what rises goes to LTX-2, sideways and everything else stays with Wan
HAVE|={"video","quick"}; assert [by(m) for m in ("aerial","crane up","crane down","truck left","truck right","static","orbit")]==["ltx-2","ltx-2"]+["auto"]*5
assert by("aerial",vidmodel="mine")=="mine" and by("static",vidmodel="ltx-2")=="ltx-2"             # the user chose
s=scene(motion="aerial",action="He waves"); c=ctx(s); assert film.quick(c,s) and "pier" in film.prompt(c,s) and film.quick(c,scene()) is False and film.cost(c,s)==s["seconds"]*film.QUICK
HAVE.discard("quick"); assert by("aerial")=="auto" and not film.quick(c,s) and "pier" not in film.prompt(c,s)
HAVE.clear(); HAVE.add("quick"); assert by("truck left")=="auto" and film.quick(ctx(scene()),scene())  # the only one there is
mine.append("mine"); assert by("aerial")=="ltx-2" and by("truck left")=="auto" and not film.quick(ctx(scene()),scene()); mine.clear()

# a move down begins high: the first picture shows it from above, and the words for the video only say down
high=config.STARTS["crane down"]; s=scene(motion="crane down"); c=ctx(s); still=film.prompt(c,s,still=True); assert high in still and config.ANGLES["eye level"] not in still and "above" not in config.MOTION_EN["crane down"]
assert high not in film.prompt(c,scene(),still=True) and config.ANGLES["eye level"] in film.prompt(c,scene(),still=True)
s=scene(motion="crane down",angle="overhead"); assert config.ANGLES["overhead"] in film.prompt(ctx(s),s,still=True) and high not in film.prompt(ctx(s),s,still=True)
s=scene(motion="crane down",stage=[{"id":"a","pose":"stand"}]); assert high not in film.prompt(ctx(s),s,still=True)  # the stage has its own camera
s=scene(); s.update(image="a.png",takes=[{"clip":"c.mp4","image":"a.png","thumb":"a.png"}],take=0); c=ctx(s)
def edit(**k): film.edit(c,{"scenes":[{**c["scenes"][0],**k}]}); return c["scenes"][0]["image"]
assert edit(motion="aerial")=="a.png" and edit(motion="crane down") is None and edit(motion="static")=="a.png"  # another first picture, and the old one again

# what the page says
HAVE.clear(); assert film.filmed(ctx(scene()),scene()) is None
HAVE|={"video","quick"}; says=lambda s,**st: film.filmed(ctx(s,**st),s); assert says(scene())[0]=="Wan 2.2" and says(scene(motion="aerial"))[0]=="LTX-2" and "up" in says(scene(motion="aerial"))[1]
assert says(scene(),vidmodel="mine")==["My Wan","you chose it"] and says(scene(photo=True)) is None
# a single clip goes the same way: its first picture is seen from above, the words for the video are not
import inspect, web.quick as quick
def clip(**k):
    got={}; d={n:(p.default.default if hasattr(p.default,"default") else p.default) for n,p in inspect.signature(quick.generate).parameters.items()}
    P.first_frame=lambda words,*a,**k: got.update(first=words) or "a.png"
    def film_it(words,*a,**k): got.update(said=words,model=k["model"]); raise RuntimeError("seen enough")
    P.render_one_scene=film_it; quick.start_job=lambda jid,run,**k: run({})
    try: quick.generate(**{**d,"topic":"a pier","angle":"eye level",**k})
    except RuntimeError as e: assert str(e)=="seen enough",e
    return got
quick.can_animate=lambda m: None; quick.draw.usable=lambda *a: ["m"]; c=clip(motion="crane down"); assert high in c["first"] and config.ANGLES["eye level"] not in c["first"] and high not in c["said"] and c["model"]=="auto", c
c=clip(motion="aerial"); assert c["model"]=="ltx-2" and config.ANGLES["eye level"] in c["first"], c
assert clip(motion="aerial",vidmodel="mine")["model"]=="mine" and high not in clip(motion="crane down",angle="overhead")["first"]
print("ok: who films a move, where it begins, what the page says")
