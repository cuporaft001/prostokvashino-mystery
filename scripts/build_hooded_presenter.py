#!/usr/bin/env python3
"""Create an original rigged 3D hooded presenter, GLB and alpha talking loop."""
from __future__ import annotations
import json, math, sys
from pathlib import Path
import bpy
from mathutils import Vector

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"build/hooded-presenter"
FRAMES=OUT/"frames"
W,H,FPS,N=768,1152,24,96

def mat(name,color,rough=0.75,metal=0.0):
    m=bpy.data.materials.new(name); m.diffuse_color=(*color,1)
    m.use_nodes=True; p=m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value=(*color,1)
    p.inputs["Roughness"].default_value=rough; p.inputs["Metallic"].default_value=metal
    if any(token in name.lower() for token in ("cloth", "fabric", "glove")):
        noise=m.node_tree.nodes.new("ShaderNodeTexNoise"); noise.inputs["Scale"].default_value=165
        bump=m.node_tree.nodes.new("ShaderNodeBump"); bump.inputs["Strength"].default_value=.14; bump.inputs["Distance"].default_value=.018
        m.node_tree.links.new(noise.outputs["Fac"],bump.inputs["Height"])
        m.node_tree.links.new(bump.outputs["Normal"],p.inputs["Normal"])
    if "skin" in name.lower():
        if "Subsurface Weight" in p.inputs: p.inputs["Subsurface Weight"].default_value=.07
    return m

def parent_bone(o,bone):
    arm=bpy.data.objects.get("HoodedPresenter_RIG")
    world=o.matrix_world.copy()
    o.parent=arm; o.parent_type="BONE"; o.parent_bone=bone; o.matrix_world=world
    return o

def orb(name,loc,scale,material,bone,seg=32,rings=20):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg,ring_count=rings,radius=1,location=loc)
    o=bpy.context.object; o.name=name; o.scale=scale
    bpy.ops.object.shade_smooth(); o.data.materials.append(material)
    if bone: parent_bone(o,bone)
    return o

def line(name,points,width,material,bone="head"):
    c=bpy.data.curves.new(name,"CURVE"); c.dimensions="3D"; c.bevel_depth=width; c.bevel_resolution=4
    s=c.splines.new("POLY"); s.points.add(len(points)-1)
    for p,v in zip(s.points,points): p.co=(*v,1)
    o=bpy.data.objects.new(name,c); bpy.context.collection.objects.link(o); o.data.materials.append(material)
    if bone: parent_bone(o,bone)
    return o

def capsule(name,start,end,radius,material,bone=None):
    a,b=Vector(start),Vector(end)
    o=orb(name,(a+b)*.5,(radius,radius,(b-a).length*.5+radius),material,None)
    o.rotation_euler=(b-a).to_track_quat("Z","Y").to_euler()
    return parent_bone(o,bone)

def stroke(name,points,width,material,bone="head"):
    c=bpy.data.curves.new(name,"CURVE"); c.dimensions="3D"; c.bevel_depth=width; c.bevel_resolution=4
    s=c.splines.new("POLY"); s.points.add(len(points)-1)
    for p,v in zip(s.points,points): p.co=(*v,1)
    o=bpy.data.objects.new(name,c); bpy.context.collection.objects.link(o); o.data.materials.append(material)
    return parent_bone(o,bone)

def skeleton():
    d=bpy.data.armatures.new("HoodedPresenter_Skeleton")
    a=bpy.data.objects.new("HoodedPresenter_RIG",d); bpy.context.collection.objects.link(a)
    bpy.context.view_layer.objects.active=a; a.select_set(True); bpy.ops.object.mode_set(mode="EDIT")
    specs=[
      ("root",None,(0,0,.30),(0,0,.85)),("spine","root",(0,0,.85),(0,0,1.64)),
      ("neck","spine",(0,0,1.55),(0,0,1.88)),("head","neck",(0,0,1.82),(0,0,2.50)),
      ("jaw","head",(0,-.25,2.06),(0,-.36,1.96)),
      ("upper_arm.L","spine",(-.43,0,1.55),(-.66,0,1.12)),
      ("forearm.L","upper_arm.L",(-.66,0,1.12),(-.70,-.02,.72)),
      ("hand.L","forearm.L",(-.70,-.02,.72),(-.72,-.04,.55)),
      ("upper_arm.R","spine",(.43,0,1.55),(.66,0,1.12)),
      ("forearm.R","upper_arm.R",(.66,0,1.12),(.70,-.02,.72)),
      ("hand.R","forearm.R",(.70,-.02,.72),(.72,-.04,.55)),
      ("thigh.L","root",(-.22,0,.84),(-.24,0,.48)),
      ("shin.L","thigh.L",(-.24,0,.48),(-.24,0,.15)),
      ("foot.L","shin.L",(-.24,0,.15),(-.24,-.24,.10)),
      ("thigh.R","root",(.22,0,.84),(.24,0,.48)),
      ("shin.R","thigh.R",(.24,0,.48),(.24,0,.15)),
      ("foot.R","shin.R",(.24,0,.15),(.24,-.24,.10))]
    made={}
    for n,p,h,t in specs:
        b=d.edit_bones.new(n); b.head=h; b.tail=t; made[n]=b
    for n,p,h,t in specs:
        if p: made[n].parent=made[p]; made[n].use_connect=False
    bpy.ops.object.mode_set(mode="OBJECT")
    a.show_in_front=True
    for p in a.pose.bones: p.rotation_mode="XYZ"
    return a,[x[0] for x in specs]

def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    OUT.mkdir(parents=True,exist_ok=True); FRAMES.mkdir(parents=True,exist_ok=True)
    cloth=mat("Midnight hood cloth",(.018,.026,.041),.91)
    edge=mat("Hood rim fabric",(.07,.09,.11),.85)
    shadow=mat("Deep hood shadow",(.003,.005,.009),1)
    skin=mat("Muted warm skin",(.38,.27,.22),.86)
    skin2=mat("Warm skin detail",(.48,.33,.26),.8)
    white=mat("Ivory eye whites",(.78,.76,.69),.38)
    iris=mat("Muted amber iris",(.20,.12,.065),.3)
    pupil=mat("Pupil",(.008,.009,.012),.18)
    mouthmat=mat("Mouth interior",(.035,.003,.008),.8)
    glove=mat("Dark gloves",(.025,.034,.048),.82)
    seam=mat("Subtle seams",(.13,.15,.17),.8)
    arm,bones=skeleton()
    orb("Coat_torso",(0,.05,1.20),(.50,.32,.66),cloth,"spine")
    orb("Coat_hem",(0,.05,.69),(.48,.31,.16),edge,"spine")
    orb("Chest_panel_L",(-.20,-.24,1.40),(.24,.075,.37),edge,"spine")
    orb("Chest_panel_R",(.20,-.24,1.40),(.24,.075,.37),edge,"spine")
    stroke("Coat_center_stitch",[(0,-.325,.72),(0,-.35,1.05),(0,-.35,1.42),(0,-.31,1.70)],.009,seam,"spine")
    stroke("Coat_zipper",[(0,-.355,.82),(0,-.365,1.12),(0,-.365,1.48),(0,-.32,1.68)],.012,edge,"spine")
    for zi in range(12):
        z=.88+zi*.06
        orb(f"Zipper_tooth_{zi:02d}",(0,-.37 if z<1.53 else -.33,z),(.014,.008,.008),seam,"spine",12,8)
    orb("High_collar",(0,-.12,1.75),(.43,.30,.28),edge,"neck")
    orb("Hood_shell",(0,.04,2.22),(.51,.42,.59),cloth,"head")
    orb("Hood_inner",(0,-.255,2.22),(.405,.17,.47),shadow,"head")
    orb("Face",(0,-.355,2.18),(.305,.155,.385),skin,"head")
    pts=[(.395*math.cos(2*math.pi*i/64),-.492,2.20+.47*math.sin(2*math.pi*i/64)) for i in range(65)]
    line("Hood_opening_rim",pts,.052,edge)
    inner_pts=[(.34*math.cos(2*math.pi*i/64),-.514,2.20+.415*math.sin(2*math.pi*i/64)) for i in range(65)]
    line("Hood_inner_stitch",inner_pts,.009,seam)
    for sign,suf in [(-1,"L"),(1,"R")]:
        stroke("Hood_panel_seam_"+suf,[(sign*.10,-.27,2.70),(sign*.24,-.31,2.58),(sign*.35,-.32,2.36),(sign*.39,-.30,2.08)],.009,seam)
        stroke("Hood_fold_"+suf,[(sign*.18,-.34,2.64),(sign*.29,-.39,2.55),(sign*.34,-.40,2.45)],.012,cloth)

        line("Hood_cord_"+suf,[(sign*.24,-.455,1.90),(sign*.26,-.48,1.66),(sign*.23,-.47,1.49)],.012,seam,"neck")
    eyes=[]
    for sign,suf in [(-1,"L"),(1,"R")]:
        orb("Eye_socket_"+suf,(sign*.118,-.485,2.265),(.086,.027,.062),skin2,"head")
        eye=orb("Eye_"+suf,(sign*.118,-.498,2.265),(.061,.022,.043),white,"head",28,18)
        iris_obj=orb("Iris_"+suf,(sign*.118,-.520,2.263),(.029,.013,.031),iris,"head",24,16)
        upper_lid=stroke("Upper_eyelid_"+suf,[(sign*.052,-.515,2.265),(sign*.078,-.525,2.295),(sign*.118,-.526,2.302),(sign*.158,-.525,2.295),(sign*.184,-.515,2.265)],.009,skin2)
        lower_lid=stroke("Lower_eyelid_"+suf,[(sign*.055,-.515,2.246),(sign*.118,-.523,2.235),(sign*.181,-.515,2.246)],.006,seam)
        pupil_obj=orb("Pupil_"+suf,(sign*.118,-.532,2.263),(.014,.007,.020),pupil,"head",20,12)
        glint_obj=orb("Eye_glint_"+suf,(sign*.128,-.541,2.277),(.008,.004,.009),white,"head",12,8)
        line("Brow_"+suf,[(sign*.175,-.505,2.335),(sign*.12,-.520,2.355),(sign*.065,-.505,2.335)],.011,shadow)
        # Blink the complete eye assembly together; leaving irises/pupils unscaled
        # was the source of the detached, uncanny-looking eyes in the render.
        eyes.extend([eye, iris_obj, pupil_obj, glint_obj, upper_lid, lower_lid])
        orb("Ear_"+suf,(sign*.295,-.34,2.15),(.060,.075,.105),skin2,"head",20,12)
        orb("Ear_inner_"+suf,(sign*.314,-.407,2.15),(.022,.018,.060),skin,"head",16,10)
        stroke("Brow_detail_"+suf,[(sign*.18,-.51,2.335),(sign*.12,-.531,2.355),(sign*.06,-.51,2.335)],.012,shadow)
    orb("Nose",(0,-.523,2.165),(.038,.035,.048),skin2,"head",20,12)
    # Sculpted nose bridge, tip, nostrils, cheek and chin volumes.
    orb("Cheek_L",(-.205,-.475,2.10),(.085,.045,.085),skin,"head")
    orb("Cheek_R",(.205,-.475,2.10),(.085,.045,.085),skin,"head")
    orb("Chin_volume",(0,-.47,1.94),(.145,.065,.085),skin,"jaw")
    orb("Nose_bridge",(0,-.515,2.16),(.030,.035,.085),skin,"head")
    orb("Nose_tip",(0,-.55,2.115),(.045,.037,.034),skin2,"head")
    for sign,suf in [(-1,"L"),(1,"R")]:
        orb("Nostril_"+suf,(sign*.025,-.58,2.105),(.009,.006,.007),shadow,"head",12,8)
    mouth=orb("LipSync_Mouth",(0,-.514,2.045),(.078,.018,.028),mouthmat,"jaw",24,16)
    mouth.shape_key_add(name="Basis")
    opened=mouth.shape_key_add(name="mouth_open")
    for v in opened.data: v.co.z*=2.75; v.co.x*=1.12
    rounded=mouth.shape_key_add(name="mouth_round")
    for v in rounded.data: v.co.x*=.63; v.co.z*=2.4
    grin=mouth.shape_key_add(name="mouth_grin")
    for v in grin.data: v.co.x*=1.42; v.co.z*=1.25
    # Subtle lip contours, visible teeth and tongue add shape to speech animation.
    stroke("Upper_lip", [(-.085,-.535,2.053),(-.045,-.542,2.065),(0,-.544,2.059),(.045,-.542,2.065),(.085,-.535,2.053)], .009, skin2, "jaw")
    stroke("Lower_lip", [(-.075,-.532,2.034),(0,-.54,2.022),(.075,-.532,2.034)], .010, skin2, "jaw")
    orb("Upper_teeth",(0,-.535,2.054),(.047,.007,.008),white,"jaw",20,12)
    orb("Tongue_detail",(0,-.534,2.026),(.028,.007,.008),skin2,"jaw",20,12)
    for sign,suf in [(-1,"L"),(1,"R")]:
        orb("Shoulder_"+suf,(sign*.47,.015,1.52),(.25,.30,.27),cloth,"spine")
        orb("Upper_sleeve_"+suf,(sign*.57,-.005,1.31),(.18,.22,.34),cloth,"upper_arm."+suf)
        orb("Forearm_sleeve_"+suf,(sign*.69,-.04,.91),(.15,.19,.31),cloth,"forearm."+suf)
        orb("Hand_glove_"+suf,(sign*.72,-.07,.65),(.14,.16,.15),glove,"hand."+suf)
        line("Cuff_"+suf,[(sign*.60,-.16,1.02),(sign*.73,-.16,.98),(sign*.78,-.16,.91)],.018,edge,"forearm."+suf)
        # Individually modelled glove fingers and thumb.
        for finger in range(4):
            fx=sign*(.675+finger*.043); fz=.64-abs(1.5-finger)*.008
            capsule("Finger_"+suf+"_"+str(finger+1),(fx,-.085,fz),(fx+sign*.008,-.09,fz-.085),.021,glove,"hand."+suf)
        capsule("Thumb_"+suf,(sign*.68,-.06,.68),(sign*.64,-.10,.61),.028,glove,"hand."+suf)
    # Full trousers and boots replace the previous hovering torso silhouette.
    boot=mat("Matte dark leather boots",(.035,.045,.060),.48)
    sole=mat("Boot rubber sole",(.008,.011,.016),.82)
    pants=mat("Trouser fabric",(.025,.034,.049),.88)
    for sign,suf in [(-1,"L"),(1,"R")]:
        capsule("Trouser_thigh_"+suf,(sign*.22,.035,.83),(sign*.24,.025,.46),.145,pants,"thigh."+suf)
        orb("Knee_pad_"+suf,(sign*.24,-.10,.46),(.12,.05,.12),cloth,"shin."+suf)
        capsule("Trouser_shin_"+suf,(sign*.24,.025,.45),(sign*.24,.005,.15),.108,pants,"shin."+suf)
        stroke("Trouser_seam_"+suf,[(sign*.22,-.11,.78),(sign*.24,-.12,.58),(sign*.24,-.10,.30)],.007,seam,"thigh."+suf)
        orb("Boot_upper_"+suf,(sign*.24,-.09,.13),(.14,.24,.14),boot,"foot."+suf)
        orb("Boot_toe_"+suf,(sign*.24,-.255,.10),(.14,.17,.08),boot,"foot."+suf)
        orb("Boot_sole_"+suf,(sign*.24,-.17,.035),(.15,.29,.04),sole,"foot."+suf)
        stroke("Boot_lace_"+suf,[(sign*.30,-.29,.17),(sign*.24,-.305,.185),(sign*.18,-.29,.17)],.008,edge,"foot."+suf)
    # Tailoring lines, pocket flaps, cuff seams and soft jacket folds.
    for sign,suf in [(-1,"L"),(1,"R")]:
        orb("Chest_pocket_"+suf,(sign*.27,-.32,1.44),(.095,.023,.10),cloth,"spine")
        stroke("Pocket_flap_"+suf,[(sign*.36,-.34,1.50),(sign*.27,-.35,1.52),(sign*.18,-.34,1.50)],.010,seam,"spine")
        stroke("Jacket_side_seam_"+suf,[(sign*.40,-.20,.80),(sign*.46,-.20,1.16),(sign*.44,-.20,1.52)],.008,seam,"spine")
    for i in range(5):
        z=.91+i*.12
        stroke("Jacket_fold_"+str(i),[(-.21,-.33,z),(-.08,-.35,z-.02),(.08,-.35,z-.01),(.22,-.33,z+.01)],.007,edge,"spine")
    # Lighting and alpha stage.
    world=bpy.data.worlds.new("TransparentPresenterWorld"); world.use_nodes=True
    world.node_tree.nodes["Background"].inputs["Color"].default_value=(.008,.014,.024,1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value=.12
    scene=bpy.context.scene; scene.world=world; scene.render.film_transparent=True
    def lamp(n,loc,energy,color,size,target):
        d=bpy.data.lights.new(n,"AREA"); d.energy=energy; d.color=color; d.shape="DISK"; d.size=size
        o=bpy.data.objects.new(n,d); bpy.context.collection.objects.link(o); o.location=loc
        o.rotation_euler=(Vector(target)-o.location).to_track_quat("-Z","Y").to_euler()
    lamp("Cool_key",(-3.5,-4.5,4),520,(.48,.65,1),4,(0,0,1.8))
    lamp("Warm_rim",(2.5,1.5,3.2),760,(1,.57,.30),3,(0,0,1.8))
    lamp("Face_fill",(0,-4,1.8),90,(.72,.78,.9),2,(0,0,2))
    cd=bpy.data.cameras.new("PresenterCamera"); cam=bpy.data.objects.new("PresenterCamera",cd)
    bpy.context.collection.objects.link(cam); cam.location=(0,-7.5,1.65)
    cam.rotation_euler=(Vector((0,0,1.63))-cam.location).to_track_quat("-Z","Y").to_euler()
    cd.type="ORTHO"; cd.ortho_scale=3.48; scene.camera=cam
    scene.render.engine="BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in {
        x.identifier for x in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items
    } else "BLENDER_EEVEE"
    eevee=getattr(scene,"eevee",None)
    if eevee is not None and hasattr(eevee,"taa_render_samples"): eevee.taa_render_samples=16
    scene.render.resolution_x=W; scene.render.resolution_y=H; scene.render.resolution_percentage=100
    scene.render.fps=FPS; scene.render.image_settings.file_format="PNG"
    scene.render.image_settings.color_mode="RGBA"; scene.render.image_settings.color_depth="8"
    scene.render.film_transparent=True; scene.view_settings.view_transform="AgX"
    # Mouth shapes approximate syllabic changes; eyelids blink twice in the loop.
    open_key=mouth.data.shape_keys.key_blocks["mouth_open"]
    round_key=mouth.data.shape_keys.key_blocks["mouth_round"]
    grin_key=mouth.data.shape_keys.key_blocks["mouth_grin"]
    syllables=[(1,0),(5,.95),(9,.18),(13,0),(17,.72),(21,0),(25,1),(29,.25),
      (33,0),(37,.88),(41,0),(45,.7),(49,.12),(53,0),(57,1),(61,.18),
      (65,0),(69,.82),(73,.08),(77,0),(81,.95),(85,.2),(89,0),(93,0),(96,0)]
    for f,v in syllables:
        open_key.value=v; open_key.keyframe_insert(data_path="value",frame=f)
        round_key.value=.18 if f in (25,57,81) else 0
        round_key.keyframe_insert(data_path="value",frame=f)
        grin_key.value=.25 if f in (17,45,69) else 0
        grin_key.keyframe_insert(data_path="value",frame=f)
    for eye in eyes:
        original=eye.scale.copy()
        for f,sz in [(1,original.z),(34,original.z),(35,.0039),(37,original.z),
                     (78,original.z),(79,.0039),(81,original.z),(96,original.z)]:
            eye.scale.z=sz; eye.keyframe_insert(data_path="scale",frame=f)
    pb=arm.pose.bones
    for f,a in [(1,0),(18,0),(24,-.16),(42,-.16),(48,.12),(66,.12),(72,0),(96,0)]:
        pb["head"].rotation_euler[1]=a; pb["head"].keyframe_insert(data_path="rotation_euler",frame=f)
    for suf,seq in [("L",[(1,0),(18,0),(24,.32),(40,.32),(48,-.08),(68,-.08),(72,0),(96,0)]),
                    ("R",[(1,0),(18,0),(24,-.18),(42,-.18),(48,.18),(66,.18),(72,0),(96,0)])]:
        for f,a in seq:
            pb["upper_arm."+suf].rotation_euler[1]=a
            pb["upper_arm."+suf].keyframe_insert(data_path="rotation_euler",frame=f)
            pb["forearm."+suf].rotation_euler[1]=-a*.8
            pb["forearm."+suf].keyframe_insert(data_path="rotation_euler",frame=f)
    scene.frame_start=1; scene.frame_end=N; scene.frame_set(24)
    scene.render.filepath=str(OUT/"presenter-still.png"); bpy.ops.render.render(write_still=True)
    scene.frame_set(1); scene.render.filepath=str(FRAMES/"frame_")
    bpy.ops.render.render(animation=True)
    blend=OUT/"hooded_presenter.blend"; bpy.ops.wm.save_as_mainfile(filepath=str(blend))
    glb=OUT/"hooded_presenter.glb"
    # Debian's Blender package uses the system Python distribution packages.
    # Make the apt-installed NumPy visible to Blender's embedded interpreter.
    try:
        import numpy  # noqa: F401
    except ImportError:
        candidates = [
            "/usr/lib/python3/dist-packages",
            f"/usr/lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages",
        ]
        for candidate in candidates:
            if Path(candidate).is_dir() and candidate not in sys.path:
                sys.path.append(candidate)
        try:
            import numpy  # noqa: F401
        except ImportError as exc:
            raise RuntimeError(
                "Blender glTF export requires NumPy; install the matching system python3-numpy package."
            ) from exc
    bpy.ops.export_scene.gltf(filepath=str(glb),export_format="GLB",export_animations=True)
    if not glb.is_file() or glb.stat().st_size < 1000:
        raise RuntimeError(f"glTF export did not create a valid GLB: {glb}")
    required_objects=["Boot_sole_L","Boot_sole_R","Face","Nose_bridge","Upper_teeth","Chest_pocket_L","Finger_L_1","Hood_inner_stitch"]
    missing=[name for name in required_objects if bpy.data.objects.get(name) is None]
    if missing: raise RuntimeError(f"Presenter detail QA failed: {missing}")
    report={"status":"generated","character":"detailed full-body anonymous hooded male documentary presenter",
      "model_quality":"layered stylized-realistic face, full-body silhouette, tailored clothing and articulated hands",
      "detail_pass":["sculpted cheeks, chin, nose bridge and nostrils","layered hood rim, lining, seams and folds",
        "jacket zipper, chest panels, pockets, stitching and fabric texture","separated fingers, full trousers and finished boots"],
      "rig":{"bones":bones,"bone_count":len(bones),"type":"full-body segmented 3D rig"},
      "face_controls":["mouth_open","mouth_round","mouth_grin","blink","eye_detail"],
      "animation":{"fps":FPS,"frames":N,"loop_seconds":N/FPS,
       "actions":["speech mouth shapes","two blinks","head nod","explanatory arm gestures"]},
      "files":{"blend":blend.name,"glb":glb.name,"still":"presenter-still.png","frames":"frames/frame_####.png"}}
    (OUT/"presenter-manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(report,ensure_ascii=False))

if __name__=="__main__": build()
