"""Self-check for motion.py: what the video model is told, and when the words about movement still count. No engine needed."""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config, scratch; TMP=scratch.folder(); config.DATA=TMP/"data"; config.OUTDIR=TMP/"out"; config.COMFY_IN=TMP/"in"; config.OUTDIR.mkdir(); config.COMFY_IN.mkdir()
import film, filmfile, motion, planner, writer, pipeline as P

film.models.has=lambda sid: False
def scene(**k): return {**film.new_scene("aaaaaa"),**planner.normalize_scene({"visual":"An old man on a pier at dawn","motion":"dolly in","light":"neon",**k})}
def ctx(s, **st): return {"fid":"0"*12,"style":"ink","cast":[],"mode":"film","settings":{**film.DEFAULTS,**st},"scenes":[s]}
act="The old man turns his head slowly, his coat moves in the wind"; camera=config.MOTION_EN["dolly in"]

# without words about movement, as in every film from before, the video model is told what it always was
s=scene(); old=film.prompt(ctx(s),s); assert s["action"]=="" and old.startswith(camera) and "pier" in old and "ink" in old
# with them: the camera and what moves, and how it ends; nothing of what the picture shows already. The picture itself is drawn as before
s=scene(action=act+".",ending="he smiles"); c=ctx(s); new=film.prompt(c,s); assert new==f"{camera} {act}. In the end: he smiles.",new
assert film.prompt(c,s,before=True)==f"{camera} {act}." and film.prompt(c,s,still=True)==film.prompt(ctx(scene()),scene(),still=True)
# LTX-2 makes things up when it is told little: what moves comes first, the rest stays
q=ctx(s,vidmodel=P.animate.QUICK); told=film.prompt(q,s); assert told.startswith(f"{camera} {act}. ") and "pier" in told and "he smiles" in told
usable=P.animate.usable; P.animate.usable=lambda: [P.animate.QUICK]; assert film.prompt(c,s)==told; P.animate.usable=usable  # chosen by nobody, because it is the only one here
assert motion.tail(s,False)=="" and motion.tail(s,True)==motion.tail(scene(),False)==motion.TAIL
# the switch: as before
motion.ON=False; assert film.prompt(c,s)==old+", in the end: he smiles" and motion.tail(s,False)==motion.TAIL; motion.ON=True

# words that were written for another description are kept, but not used, until somebody changes them, says they fit, or the description comes back
def edit(s, again=False, **k): was=dict(s); s.update(k); motion.changed(was,s,again); return motion.action(s)
s=scene(action=act); assert edit(s,visual="A cat")=="" and s["action"]==act and edit(s,visual="A dog")==""
assert edit(s,visual="An old man on a pier at dawn")==act and edit(s,visual="A cat")=="" and edit(s,again=True)==act
assert edit(s,visual="A cow")=="" and edit(s,action="The cow looks up")=="The cow looks up" and edit(s,visual="A hen",action="The hen runs")=="The hen runs"

# the words added to every clip are left out, in all of its pieces; the seed can be given
seen=[]; P.concat_clips=lambda chunks,clip,fps: clip; P.last_frame_to_input=lambda *a: "l.png"
def clip(start,prompt,*a,**k): f=TMP/f"c{len(seen)}.mp4"; f.write_bytes(b""); seen.append(prompt); return f
real=P.comfy_i2v; P.comfy_i2v=clip; P.render_one_scene("walks",113,"a.png",64,64,"n",tail=""); assert len(seen)>1 and set(seen)=={"walks"},seen
seen.clear(); P.render_one_scene("walks",33,"a.png",64,64,"n"); assert seen==["walks"+motion.TAIL]
P.comfy_i2v=real; P.only=lambda family: None; P.filmed=lambda g,*a: seen.append(g); P.animate.pick=lambda m: None; P.comfy_i2v("a.png","p",33,64,64,24,seed=5); assert seen[-1]["k0"]["inputs"]["noise_seed"]==5

# no gear in words for a model: "locked on a tripod" drew a tripod on the beach
gear=re.compile(r"\b(tripods?|doll(y|ies)|cranes?|drones?|rigs?|gimbals?|steadicam|jibs?|trucks?|rails?|tracks?|slider|softbox(es)?)\b",re.I)
named=[(k,v) for table in (config.MOTION_EN,config.SHOTS,config.ANGLES,config.LENSES,config.LIGHTS) for k,v in table.items() if gear.search(v)]; assert not named, named

# the writer writes them, may change them, and a film file may hold them
assert '"action"' in planner.SCENE and "action" in writer.FIELDS and {"action","acted"}<=filmfile.WORDS and planner.normalize_scene({"action":None})["action"]==""
print("ok: what the video model is told, words that no longer fit, the writer")
