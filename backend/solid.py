"""Slate Studio — 3D models: made from a cut-out, dressed with the picture itself and with clean other sides, looked at, and filmed while they turn.
All of it runs in ComfyUI (TRELLIS.2, its mesh nodes and FLUX.2 klein); here is what finds the camera of the picture and decides what goes where on the model."""
import math, random, shutil, subprocess
import cv2, numpy as np
import pipeline as P
from draw import N

def read(f): return cv2.imdecode(np.fromfile(f,np.uint8),cv2.IMREAD_UNCHANGED)
def write(f, img): cv2.imencode(".png",img)[1].tofile(f); return f

def lit(img, way):
    """Soft daylight from the upper left on a picture drawn without light. way: which way the surface looks in every place (0..255: right, up, to the camera); it may be smaller."""
    n=way[...,2::-1].astype(np.float32)/127.5-1; n/=np.maximum(np.linalg.norm(n,axis=2,keepdims=True),.1)
    f=cv2.resize((.5+.75*np.clip(n@np.float32([-.45,.65,.61]),0,1))**(1/2.2),img.shape[1::-1])  # light adds up in linear colours, and a factor there is this one here
    return np.dstack([cv2.convertScaleAbs(img[...,:3]*f[...,None]),img[...,3]])

def make(src, glb):
    """A 3D model of the object in a cut-out (PNG with a clear ground) with TRELLIS.2 -> glb.
    The parts are found coarsely, then in detail, then coloured; RemeshMesh closes the holes, and the colours are baked onto it (a normal map as well only put bright specks on it).
    Print comes out garbled; dress() mends that."""
    P.only("solid"); seed=random.randint(1,2**31)
    k=lambda m,c,x,steps,cfg,sch="normal": N("KSampler",model=[m,0],positive=[c,0],negative=[c,1],latent_image=x or [c,2],seed=seed,steps=steps,cfg=cfg,sampler_name="euler",scheduler=sch,denoise=1.0)
    g={"i":N("LoadImage",image=P.to_input(src,"solid")),"seen":N("InvertMask",mask=["i",1]),"crop":N("ImageCropToMask",images=["i",0],masks=["seen",0],width=1024,height=1024,pad_factor=1.1,grow_mask=0,background="#000000"),
       "eye":N("CLIPVisionLoader",clip_name="dino_v3_vit_l.safetensors"),"c":N("Trellis2Conditioning",clip_vision_model=["eye",0],image=["crop",0]),
       "m":N("UNETLoader",unet_name="trellis_2_int8_convrot.safetensors",weight_dtype="default"),"sv":N("VAELoader",vae_name="trellis_2_shape_vae_bf16.safetensors"),"tv":N("VAELoader",vae_name="trellis_2_texture_vae_bf16.safetensors"),
       "o1":N("CFGOverride",model=["m",0],cfg=1.0,start_percent=.667,end_percent=1.0),"r1":N("RescaleCFG",model=["o1",0],multiplier=.7),"m1":N("ModelSamplingSD3",model=["r1",0],shift=5.0),
       "o2":N("CFGOverride",model=["m",0],cfg=1.0,start_percent=.769,end_percent=1.0),"m2":N("RescaleCFG",model=["o2",0],multiplier=.5),
       "e":N("EmptyTrellis2LatentStructure",batch_size=1),"k1":k("m1","c",["e",0],12,7.5),"vox":N("VaeDecodeStructureTrellis2",samples=["k1",0],vae=["sv",0],resolution="32"),
       "c2":N("Trellis2ShapeStage",positive=["c",0],negative=["c",1],voxel=["vox",0]),"k2":k("m2","c2",None,20,7.5),
       "c3":N("Trellis2UpsampleStage",positive=["c2",0],negative=["c2",1],shape_latent=["k2",0],vae=["sv",0],target_resolution=1024),"k3":k("m2","c3",None,12,7.5,"simple"),
       "fine":N("VaeDecodeShapeTrellis",samples=["k3",0],vae=["sv",0]),"c4":N("Trellis2TextureStage",positive=["c3",0],negative=["c3",1],shape_latent=["k3",0]),"k4":k("m","c4",None,12,1.0),
       "hue":N("VaeDecodeTextureTrellis",samples=["k4",0],vae=["tv",0],shape_subdivides=["fine",1]),
       "whole":N("RemeshMesh",mesh=["fine",0],resolution=512,sign_mode="solid",**{"sign_mode.fill":20.0,"sign_mode.qef":False},band=1.0,project_back=0.0,fix_poles=False,smooth_iters=0,drop_small_components=.01,precluster_max_verts=20000000),
       "few":N("DecimateMesh",mesh=["whole",0],target_face_count=200000,placement_mode="midpoint"),"even":N("MeshSmoothNormals",mesh=["few",0],crease_angle=180.0),
       "uv":N("UnwrapMesh",mesh=["even",0],segmenter="pec",resolution=2048,padding=1,weld_distance=.0002),"skin":N("BakeTextureFromVoxel",mesh=["uv",0],voxel_colors=["hue",0],texture_size=2048,reference_mesh=["fine",0]),
       "worn":N("ApplyTextureToMesh",mesh=["uv",0],base_color=["skin",0],metallic=["skin",1],roughness=["skin",2]),"done":N("MeshSmoothNormals",mesh=["worn",0],crease_angle=180.0),
       "save":N("SaveGLB",mesh=["done",0],filename_prefix="slate_solid")}
    shutil.copy(P.comfy_run(g,1800),glb)

# A camera is (yaw, pitch, field of view) in degrees, and how much larger than just fitting into its picture the object is.
def camera(c): return N("CreateCameraInfo",mode="orbit",**{"mode.yaw":c[0]%360.,"mode.pitch":float(c[1]),"mode.distance":.51/math.sin(math.radians(c[2]/2))},target_x=0.0,target_y=0.0,target_z=0.0,roll=0.0,fov=float(c[2]),zoom=float((*c,1)[3]),camera_type="perspective",mesh=["m",0])
def many(g, cams):
    """The graph g with all these cameras in the node "cams": BatchCameras takes 50 at once."""
    n=range(0,len(cams),50); batch=lambda names: N("BatchCameras",**{f"cameras.camera_info{k}":[x,0] for k,x in enumerate(names)})
    return {**g,**{f"c{i}":camera(c) for i,c in enumerate(cams)},**{f"b{i}":batch([f"c{k}" for k in range(i,min(i+50,len(cams)))]) for i in n},"cams":batch([f"b{i}" for i in n])}
def loaded(glb): return {"f":N("Load3DAdvanced",model_file=P.to_input(glb,"solid"),viewport_state={},width=64,height=64),"m":N("Get3DComponents",model_3d=["f",0])}
def shown(g, cam, size, kind="view", mode="texture", **more):
    """Add to the graph: the model seen from cam (the name of a node, one camera or many), on a clear ground, saved as slate_<kind>. size: of a square, or (width, height)."""
    w,h=size if isinstance(size,tuple) else (size,size)
    g|={kind:N("RenderMesh",mesh=["m",0],mode=mode,width=w,height=h,background="#8080FF" if mode=="normal" else "#808080",camera_info=[cam,0],**more),kind+"a":N("InvertMask",mask=[kind,1]),
        kind+"j":N("JoinImageWithAlpha",image=[kind,0],alpha=[kind+"a",0]),kind+"s":N("SaveImage",images=[kind+"j",0],filename_prefix="slate_"+kind)}
def pictures(g):
    """Run the graph -> {kind: its pictures in order}. The files go at once, as there can be hundreds."""
    out={}
    for f in sorted(P.comfy_run(g,1800,every=True)): out.setdefault(f.name.split("_")[1],[]).append(read(f)); f.unlink()
    return out

def outline(img): ys,xs=np.where(img[...,3]>127); return (xs.min(),ys.min(),xs.max()+1,ys.max()+1) if len(xs) else None
def small(img):
    """What a cut-out shows, stretched over a small square: (where it is, its colours, how wide it is for its height). To compare outlines and colours."""
    x0,y0,x1,y1=outline(img); c=img[y0:y1,x0:x1].astype(np.float32); c[...,:3]*=c[...,3:]/255; c=cv2.resize(c,(96,96),interpolation=cv2.INTER_AREA); a=c[...,3]/255
    return a,cv2.GaussianBlur(cv2.cvtColor(np.clip(c[...,:3]/255/np.maximum(a,.05)[...,None],0,1),cv2.COLOR_BGR2Lab),(0,0),1.5),(x1-x0)/(y1-y0)
def alike(p, q):
    """How well two such pictures match: (their outlines, 0 to 1; everything). The overall light does not count, only where things are."""
    a,b=p[0],q[0]; same=np.minimum(a,b).sum()/np.maximum(a,b).sum(); w=(np.minimum(a,b)>.9)[...,None]; x,y=(c[1]-(c[1]*w).sum((0,1))/(w.sum()+1) for c in (p,q))
    return same,2*same+(x*y*w).sum()/math.sqrt((x*x*w).sum()*(y*y*w).sum()+1e-6)-2*abs(math.log(p[2]/q[2]))
def found(src, g):
    """(the camera that sees the model as the picture does, how well the outlines match): first from all around, then closer and closer."""
    p=small(src); y,q,f=0,20,30
    for turns,tilts,lenses in ((range(0,360,15),(-30,-15,0,15,30,50),(1,)),((-8,-4,0,4,8),(-8,-4,0,4,8),(.5,1,1.7)),((-2,0,2),(-2,0,2),(.75,1,1.3))):
        cams=[(y+a,max(-85,min(85,q+b)),f*c) for a in turns for b in tilts for c in lenses]; h=many(g,cams); shown(h,"cams",192)
        (same,_),(y,q,f)=max(((alike(p,small(v)),c) for v,c in zip(pictures(h)["view"],cams) if outline(v)),key=lambda x: x[0][1])
    return (y%360,q,f),same
def placed(img, onto):
    """A cut-out moved and stretched so that its outline lies on that of onto."""
    a,b=(np.float32([[x0,y0],[x1,y0],[x0,y1]]) for x0,y0,x1,y1 in (outline(img),outline(onto))); m=cv2.getAffineTransform(a,b)
    return cv2.warpAffine(img,m,onto.shape[1::-1],flags=cv2.INTER_AREA if m[0,0]<1 else cv2.INTER_CUBIC)

CLEAN="Remove all the letters, writing and smudged marks from the object in image 1, and leave its surface plain and clean there. Everything else stays exactly as it is: same shape, same size, same position, same angle. The materials look like in image 2"
def dress(src, glb, clean=False, step=lambda s: None):
    """Put the picture itself on the model, so that print is as sharp as in the picture, and turn that side to the front. clean: FLUX.2 klein then takes the garbled print
    off the sides that the picture does not show, one after another (it also takes off wear and grain, so it is for packages and labels). -> the (yaw, pitch) the picture was taken from, or None when the model does not look like the picture from any side."""
    step("Finding the front"); size=1536; own=read(src); g=loaded(glb); cam,same=found(own,g); print(f"solid: front {tuple(round(float(x),1) for x in cam)}, outline {same:.3f}")
    if same<.92: return None
    ground=lambda x: (x[...,:3]*(x[...,3:]/255.)+200*(1-x[...,3:]/255.)).round().astype(np.uint8); front,side,cut=tmp=[glb.with_name(f"{glb.stem}_{k}.png") for k in ("front","side","cut")]; write(front,ground(own))
    g|={"bare":N("MeshTextureToImage",mesh=["m",0]),"none":N("EmptyImage",width=2048,height=2048,batch_size=1,color=0),"full":N("EmptyImage",width=size,height=size,batch_size=1,color=0xffffff)}
    skin,done=["bare",0],["none",0]; wear=lambda img: N("ApplyTextureToMesh",mesh=["m",0],base_color=img)  # done: white where something better than what TRELLIS made is on it
    try:
        for i,c in enumerate([cam]+[(cam[0]+a,max(20,min(35,cam[1])),30) for a in (90,270,180)]*clean):
            P.check_stop(); h={**g,"cam":camera(c)}|({} if i else {"skins":N("SaveImage",images=skin,filename_prefix="slate_skin")}); shown(h,"cam",size,texture=skin); shown(h,"cam",size,"way","normal"); shown(h,"cam",size,"done",texture=done); got=pictures(h); seen,way,past=(got[k][0] for k in ("view","way","done"))
            free=np.clip((way[...,0]/127.5-1.2)/(.3 if i else .15),0,1)*np.clip(4-past[...,0]/64.,0,1); there=seen[...,3]>127  # not where the surface slants away; the picture itself may reach further
            if i:
                if free[there].mean()<.03: continue
                step(f"Cleaning the other sides ({i} of 3)"); write(side,ground(seen))
                for _ in range(3):
                    pic=read(P.cutout(P.klein(CLEAN,[side,front],1024,1024),cut)); same=alike(small(pic),small(seen))[0]
                    if same>=.92: break
                    print(f"solid: side {i} came out in another shape ({same:.3f})")
                else: continue  # it stays as it was
            else: pic=own; step("Putting the picture on it")
            pic=placed(pic,seen)
            if not i:  # TRELLIS makes the colours a little duller or darker than the picture has them: all of its skin follows, so that no seam shows
                both=np.minimum(pic[...,3],seen[...,3])>250; tone=np.clip(np.median(pic[both][:,:3],0)/np.maximum(np.median(seen[both][:,:3],0),1),.7,1.5); g["skin"]=N("LoadImage",image=P.to_input(write(side,(got["skin"][0][...,:3]*tone).clip(0,255).astype(np.uint8)),"side")); skin=["skin",0]
            mask=free*cv2.GaussianBlur(cv2.erode(np.minimum(pic[...,3],seen[...,3]),np.ones((9,9),np.uint8)),(0,0),4)/255.
            pic,mask=(P.to_input(write(side,x),"side") for x in (pic[...,:3],cv2.cvtColor((255*mask).astype(np.uint8),cv2.COLOR_GRAY2BGR)))
            bake=lambda on,img: N("BakeTextureFromViews",mesh=[f"{on}{i}",0],images=img,camera_info=[f"cam{i}",0],resolution=2048,blend_exponent=4.0,fill_unseen=False,mask=[f"mask{i}",0])
            g|={f"cam{i}":camera(c),f"pic{i}":N("LoadImage",image=pic),f"mask{i}":N("LoadImageMask",image=mask,channel="red"),f"old{i}":wear(skin),f"past{i}":wear(done),f"skin{i}":bake("old",[f"pic{i}",0]),f"done{i}":bake("past",["full",0])}
            skin,done=[f"skin{i}",0],[f"done{i}",0]
        turn=round(cam[0]/90)*90%360
        g|={"worn":wear(skin),"turned":N("RotateMesh",mesh=["worn",0],mode="euler_xyz",**{"mode.angle_x":0.0,"mode.angle_y":float(-turn),"mode.angle_z":0.0}),"save":N("SaveGLB",mesh=["turned",0],filename_prefix="slate_solid")}
        shutil.copy(P.comfy_run(g,600),glb); return (cam[0]-turn+180)%360-180,cam[1]
    finally:
        for f in tmp: f.unlink(missing_ok=True)

def look(glb, view, yaw=25, pitch=15, zoom=1):
    """Draws the model in soft daylight, on a clear ground, into the file view."""
    g=loaded(glb); g["cam"]=camera((yaw,pitch,30,zoom)); shown(g,"cam",1024); shown(g,"cam",1024,"way","normal"); got=pictures(g); write(view,lit(P.own_colours(got["view"][0]),got["way"][0]))

def seen_at(points, c, w, h):
    """Where these places are in the picture of a camera. The object's middle is 0, its widest measure 1, and y goes up."""
    yaw,pitch,fov=map(math.radians,c[:3]); z=np.array([math.sin(yaw)*math.cos(pitch),math.sin(pitch),math.cos(yaw)*math.cos(pitch)]); x=np.array([math.cos(yaw),0,-math.sin(yaw)]); y=np.cross(z,x)
    p=np.array(points)-z*.51/math.sin(fov/2); s=h/2/math.tan(fov/2)*(*c,1)[3]/-(p@z); return np.float32(np.stack([w/2+p@x*s,h/2-p@y*s],1))
def turn(glb, out, sec, w, h, ground, yaw=0, step=lambda s: None):
    """A silent video in which the model turns round once and ends where it began, so that it can run in a loop. ground: a picture (BGR) of w x h that it stands before. yaw: where it begins."""
    step("Measuring the model"); g=loaded(glb); fps,tilt,near=30,12,256; n=round(sec*fps); below,side=(0,-89,10),(0,0,2)
    got=many(g,[(a,tilt,30) for a in range(0,360,15)]+[side]); shown(got,"cams",near); low=many(g,[below]); shown(low,"cams",near*2,"depth","depth"); boxes=[outline(v) for v in pictures(got)["view"]]
    half=lambda k: max(abs(b[i]/near-.5) for b in boxes[:-1] for i in (k,k+2)); zoom=min(.39/half(1),.42*w/h/half(0)); floor=(.5-boxes[-1][3]/near)*2*math.tan(math.radians(1))*.51/math.sin(math.radians(1))
    # the shadow: soft under all of it, dark where it stands
    d=pictures(low)["depth"][0].astype(np.float32)/255; over=d[...,3]; stands=over*np.clip((d[...,0]-.9)/.07,0,1); soft=lambda x,r: cv2.GaussianBlur(x,(0,0),r)
    dark=1-(1-.3*soft(over,24))*(1-.3*soft(stands,10))*(1-.35*soft(stands,3)); corners=[(x,floor,z) for x,z in ((-.6,-.6),(.6,-.6),(.6,.6),(-.6,.6))]
    # only the part of the picture where the object is gets drawn: every pixel is a ray
    cw,ch=(min(math.ceil((2.1*half(k)*zoom*h)/16)*16,x//16*16) for k,x in ((0,w),(1,h))); x,y=(w-cw)//2,(h-ch)//2; big=1.5 if max(cw,ch)<=2720 else 1; size=(int(cw*big),int(ch*big)); cams=[(yaw+360*i/n,tilt,30,zoom*h/ch) for i in range(n)]
    film=subprocess.Popen([P.FFMPEG,"-v","error","-y","-f","rawvideo","-pix_fmt","bgr24","-s",f"{w}x{h}","-r",str(fps),"-i","-","-c:v","libx264","-pix_fmt","yuv420p","-crf","16","-movflags","+faststart",str(out)],stdin=subprocess.PIPE,stderr=subprocess.PIPE)
    try:
        for i in range(0,n,30):
            step(f"Turning it ({100*i//n} %)"); part=many(g,cams[i:i+30]); shown(part,"cams",size); shown(part,"cams",(cw//2,ch//2),"way","normal"); got=pictures(part)
            for c,v,way in zip(cams[i:],got["view"],got["way"]):
                v=lit(v,way).astype(np.float32); a=v[...,3:]/255; v=cv2.resize(np.dstack([v[...,:3]*a,a]),(cw,ch),interpolation=cv2.INTER_AREA)
                m=cv2.getPerspectiveTransform(seen_at(corners,below,near*2,near*2),seen_at(corners,(*c[:3],zoom),w,h)); all=ground*(1-cv2.warpPerspective(dark,m,(w,h)))[...,None]
                all[y:y+ch,x:x+cw]=all[y:y+ch,x:x+cw]*(1-v[...,3:])+v[...,:3]; film.stdin.write(all.clip(0,255).round().astype(np.uint8).tobytes())
        said=film.communicate()[1]
        if film.returncode: raise RuntimeError("ffmpeg: "+said.decode("utf-8","replace")[-300:])
    finally: film.kill()
