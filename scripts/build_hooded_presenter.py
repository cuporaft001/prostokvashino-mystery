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
W,H,FPS,N=640,960,24,96

def mat(name,color,rough=0.75,metal=0.0):
    m=bpy.data.materials.new(name); m.diffuse_color=(*color,1)
    m.use_nodes=True; p=m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value=(*color,1)
    p.inputs["Roughness"].default_value=rough; p.inputs["Metallic"].default_value=metal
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
      ("hand.R","forearm.R",(.70,-.02,.72),(.72,-.04,.55))]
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
    orb("Coat_torso",(0,.05,1.08),(.59,.34,.88),cloth,"spine")
    orb("High_collar",(0,-.12,1.75),(.43,.30,.28),edge,"neck")
    orb("Hood_shell",(0,.04,2.22),(.51,.42,.59),cloth,"head")
    orb("Hood_inner",(0,-.255,2.22),(.405,.17,.47),shadow,"head")
    orb("Face",(0,-.355,2.18),(.305,.155,.385),skin,"head")
    pts=[(.395*math.cos(2*math.pi*i/64),-.492,2.20+.47*math.sin(2*math.pi*i/64)) for i in range(65)]
    line("Hood_opening_rim",pts,.052,edge)
    for sign,suf in [(-1,"L"),(1,"R")]:
        line("Hood_cord_"+suf,[(sign*.24,-.455,1.90),(sign*.26,-.48,1.66),(sign*.23,-.47,1.49)],.012,seam,"neck")
    eyes=[]
    for sign,suf in [(-1,"L"),(1,"R")]:
        eye=orb("Eye_"+suf,(sign*.118,-.498,2.265),(.054,.022,.039),white,"head",24,16)
        orb("Iris_"+suf,(sign*.118,-.520,2.263),(.024,.012,.027),iris,"head",20,12)
        orb("Pupil_"+suf,(sign*.118,-.531,2.263),(.011,.007,.015),pupil,"head",16,10)
        orb("Eye_glint_"+suf,(sign*.125,-.539,2.275),(.006,.004,.007),white,"head",12,8)
        line("Brow_"+suf,[(sign*.175,-.505,2.335),(sign*.12,-.520,2.355),(sign*.065,-.505,2.335)],.013,shadow)
        eyes.append(eye)
        orb("Ear_"+suf,(sign*.295,-.34,2.15),(.055,.075,.095),skin2,"head",20,12)
    orb("Nose",(0,-.523,2.165),(.038,.035,.048),skin2,"head",20,12)
    mouth=orb("LipSync_Mouth",(0,-.514,2.045),(.078,.018,.028),mouthmat,"jaw",24,16)
    mouth.shape_key_add(name="Basis")
    opened=mouth.shape_key_add(name="mouth_open")
    for v in opened.data: v.co.z*=2.75; v.co.x*=1.12
    rounded=mouth.shape_key_add(name="mouth_round")
    for v in rounded.data: v.co.x*=.63; v.co.z*=2.4
    grin=mouth.shape_key_add(name="mouth_grin")
    for v in grin.data: v.co.x*=1.42; v.co.z*=1.25
    for sign,suf in [(-1,"L"),(1,"R")]:
        orb("Shoulder_"+suf,(sign*.47,.015,1.52),(.25,.30,.27),cloth,"spine")
        orb("Upper_sleeve_"+suf,(sign*.57,-.005,1.31),(.18,.22,.34),cloth,"upper_arm."+suf)
        orb("Forearm_sleeve_"+suf,(sign*.69,-.04,.91),(.15,.19,.31),cloth,"forearm."+suf)
        orb("Hand_glove_"+suf,(sign*.72,-.07,.65),(.14,.16,.15),glove,"hand."+suf)
        line("Cuff_"+suf,[(sign*.60,-.16,1.02),(sign*.73,-.16,.98),(sign*.78,-.16,.91)],.018,edge,"forearm."+suf)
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
    cd.type="ORTHO"; cd.ortho_scale=3.25; scene.camera=cam
    scene.render.engine="BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in {
        x.identifier for x in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items
    } else "BLENDER_EEVEE"
    eevee=getattr(scene,"eevee",None)
    if eevee is not None and hasattr(eevee,"taa_render_samples"): eevee.taa_render_samples=16
    scene.render.resolution_x=W; scene.render.resolution_y=H; scene.render.resolution_percentage=100
    scene.render.fps=FPS; scene.render.image_settings.file_format="PNG"
    scene.render.image_settings.color_mode="RGBA"; scene.render.image_settings.color_depth="8"
    scene.render.film_transparent=True; scene.view_settings.view_transform="Standard"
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
    report={"status":"generated","character":"anonymous hooded male documentary presenter",
      "rig":{"bones":bones,"type":"bone-parented segmented 3D rig"},
      "face_controls":["mouth_open","mouth_round","mouth_grin","blink"],
      "animation":{"fps":FPS,"frames":N,"loop_seconds":N/FPS,
       "actions":["speech mouth shapes","two blinks","head nod","explanatory arm gestures"]},
      "files":{"blend":blend.name,"glb":glb.name,"still":"presenter-still.png","frames":"frames/frame_####.png"}}
    (OUT/"presenter-manifest.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(report,ensure_ascii=False))

if __name__=="__main__": build()
