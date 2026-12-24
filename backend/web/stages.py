"""Slate Studio — HTTP: who stands where in a scene."""
import base64, copy, uuid
import planner, posed, stage
import models as M
import cv2, numpy as np
from fastapi import APIRouter, Body, File, UploadFile, HTTPException
from web.common import inside, picture_in

router=APIRouter()

@router.post("/stage")
def stage_preview(scene:dict=Body(...), w:int=Body(832), h:int=Body(480)):
    """How the scene's camera sees its stage at the beginning and at the end. Nothing is saved."""
    s=planner.normalize_scene(scene); s["continues"]=scene.get("continues") is True; w,h=(max(64,min(4096,x)) for x in (w,h)); out={"stage":s["stage"],"stage_end":s["stage_end"]}
    for k,there in (("start",stage.start(s)),("end",s["stage_end"])):
        if there: out[k]=stage_seen(*stage.preview(s,w,h,k=="end"))
    return out
def stage_seen(jpg, cam, outside): return {"out":outside,"image":"data:image/jpeg;base64,"+base64.b64encode(jpg).decode(),"camera":cam}

@router.post("/stage/pull")
def stage_pull(scene:dict=Body(...), w:int=Body(832), h:int=Body(480), end:bool=Body(False), id:str=Body(...), grip:str=Body(...), x:float|None=Body(None), y:float|None=Body(None), near:float=Body(0)):
    """Somebody's hand, foot, knee, elbow or upper body goes to a point of the picture (0 to 1), or nearer to the camera (metres): how the limbs are then, and a small picture."""
    s=planner.normalize_scene(scene); s["continues"]=scene.get("continues") is True; w,h=(max(64,min(4096,v)) for v in (w,h)); who=next((p for p in (s["stage_end"] if end else stage.start(s)) if p["id"]==id),None)
    if grip not in stage.GRIPS or not who or "thing" in stage.POSES[who["pose"]] or (x is None)!=(y is None) or not all(stage.real(v) for v in (near,x or 0,y or 0)): raise HTTPException(400,"There is nothing to move here.")
    was=copy.deepcopy(s); inside=lambda v: v if v is None else max(0,min(1,v)); who["limbs"]=stage.pull(who,stage.setting(was,w,h,end)[1],grip,inside(x),inside(y),max(-1,min(1,near)))
    return {"limbs":who["limbs"],**stage_seen(*stage.preview(s,w,h,end,was,360))}

@router.post("/stage/photo")
def stage_photo(file:UploadFile=File(...)):
    """How the person in a photo holds their body. The photo is not kept."""
    if not M.has("pose"): raise HTTPException(400,"Taking a pose from a photo needs the pose reader. You can download it on the Models page.")
    pic=picture_in(file,f"pose_{uuid.uuid4().hex[:8]}","photo")
    try: got=posed.read(cv2.imdecode(np.fromfile(pic,np.uint8),cv2.IMREAD_COLOR))
    finally: pic.unlink(missing_ok=True)
    if not got: raise HTTPException(422,"Nobody was found in this photo. Take one that shows a person from the head to the hips at least.")
    return stage.checked([got])[0]
