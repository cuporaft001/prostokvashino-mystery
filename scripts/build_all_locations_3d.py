#!/usr/bin/env python3
"""One-shot procedural 3D location factory for the Prostokvashino documentary.
Run with: blender -b --python scripts/build_all_locations_3d.py
Creates five stylized, fully modeled 3D locations, preview PNGs and a silent reel.
"""
import bpy, math, os, json, subprocess
from mathutils import Vector
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "locations-3d"
FRAMES = OUT / "frames"
FRAMES.mkdir(parents=True, exist_ok=True)
W, H = 1920, 1080
FPS = 24
DURATION = 4

def mat(name, color, rough=0.82, metallic=0.0, emission=0.0):
    m=bpy.data.materials.new(name); m.diffuse_color=(*color,1); m.use_nodes=True
    p=m.node_tree.nodes.get("Principled BSDF")
    p.inputs["Base Color"].default_value=(*color,1); p.inputs["Roughness"].default_value=rough
    p.inputs["Metallic"].default_value=metallic
    if emission:
        p.inputs["Emission Color"].default_value=(*color,1); p.inputs["Emission Strength"].default_value=emission
    return m

M={}
def materials():
    palette={
    "grass":(0.20,.36,.19),"grass2":(.34,.48,.22),"snow":(.83,.91,.94),
    "wood":(.38,.20,.10),"wood2":(.62,.36,.17),"cream":(.83,.70,.48),
    "plaster":(.76,.67,.49),"red":(.56,.16,.12),"roof":(.22,.25,.29),
    "roofred":(.38,.12,.10),"glass":(.13,.34,.43),"trim":(.91,.79,.57),
    "dark":(.07,.10,.12),"stone":(.36,.39,.37),"leaf":(.12,.27,.16),
    "leaf2":(.22,.39,.22),"gold":(.88,.58,.18),"blue":(.18,.36,.52),
    "wallgreen":(.40,.54,.42),"wallblue":(.31,.47,.54),"floor":(.29,.18,.12),
    "glow":(.35,.95,.81),"violet":(.32,.23,.62),"fog":(.42,.69,.66)}
    for k,c in palette.items(): M[k]=mat(k,c,0.42 if k in ("glass","glow") else .85,
                                           .12 if k=="glass" else 0,
                                           2.2 if k=="glow" else 0)

def clear():
    bpy.ops.object.select_all(action="SELECT"); bpy.ops.object.delete(use_global=False)
    for datablocks in (bpy.data.meshes,bpy.data.curves,bpy.data.materials):
        pass

def bevel(obj, amount=.06):
    mod=obj.modifiers.new("Soft handcrafted edges","BEVEL"); mod.width=amount; mod.segments=2
    obj.modifiers.new("Weighted corner normals","WEIGHTED_NORMAL")
    return obj

def cube(name, loc, scale, material, b=.04):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc); o=bpy.context.object; o.name=name
    o.dimensions=scale; bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if material: o.data.materials.append(M[material])
    if b: bevel(o,b)
    return o

def uv(name, loc, scale, material, seg=16, rings=8):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg, ring_count=rings, location=loc)
    o=bpy.context.object; o.name=name; o.scale=scale
    if material:o.data.materials.append(M[material])
    bpy.ops.object.shade_smooth(); return o

def cylinder(name, loc, radius, depth, material, vertices=12, rotation=None):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=loc,
                                        rotation=rotation or (0,0,0))
    o=bpy.context.object;o.name=name
    if material:o.data.materials.append(M[material])
    bevel(o,.025);return o

def mesh_obj(name, verts, faces, material):
    me=bpy.data.meshes.new(name);me.from_pydata(verts,[],faces);me.materials.append(M[material])
    o=bpy.data.objects.new(name,me);bpy.context.collection.objects.link(o);return o

def roof(name,x,y,z,w,d,ridge,material):
    # Long pitched roof, ridge runs along X; generous overhang and visible fascia.
    v=[(x-w/2,y-d/2,z),(x+w/2,y-d/2,z),(x+w/2,y+d/2,z),(x-w/2,y+d/2,z),
       (x-w/2,y,z+ridge),(x+w/2,y,z+ridge)]
    mesh_obj(name,v,[(0,1,5,4),(4,5,2,3)],material)
    cube(name+" front fascia",(x,y-d/2-.035,z-.04),(w+.25,.13,.22),"wood2",.025)

def window(x,y,z,scale=1.0, shutters=True):
    # Front-facing detailed four-pane window with deep frame and sill.
    cube("window recess",(x,y,z),(1.18*scale,.16,1.35*scale),"dark",.025)
    cube("window glass",(x,y-.095,z),(1.00*scale,.035,1.16*scale),"glass",.015)
    for dx in (-.25,.25):
        cube("window muntin",(x+dx*scale,y-.13,z),(.045,.055,1.17*scale),"trim",.008)
    cube("window crossbar",(x,y-.14,z),(1.02*scale,.055,.045),"trim",.008)
    for dx in (-.61,.61):
        cube("window frame",(x+dx*scale,y-.12,z),(.10,.12,1.43*scale),"wood2",.015)
        if shutters: cube("shutter",(x+dx*scale*1.55,y-.10,z),(.30*scale,.14,1.28*scale),"red",.025)
    cube("window lintel",(x,y-.12,z+.70*scale),(1.45*scale,.15,.13),"trim",.018)
    cube("window sill",(x,y-.18,z-.71*scale),(1.52*scale,.28,.14),"trim",.02)

def door(x,y,z,material="wood"):
    cube("door frame",(x,y,z+.98),(1.25,.20,2.0),"trim",.035)
    cube("door leaf",(x,y-.13,z+.98),(1.02,.12,1.78),material,.035)
    for zz in (.55,1.18):
        cube("door inset",(x,y-.205,z+zz),(.75,.025,.42),"wood2",.025)
    uv("brass handle",(x+.36,y-.30,z+.98),(.07,.045,.07),"gold",12,8)

def house(x,y,w=8.5,depth=5.0,wall="cream",roofmat="roof",snowy=False):
    # A deliberately broad, substantial village house: wide facade, deep body, tall roof.
    base=.25; h=3.45
    cube("broad house foundation",(x,y,base+.18),(w+.5,depth+.35,.36),"stone",.07)
    cube("wide house body",(x,y,base+h/2),(w,depth,h),wall,.10)
    roof("large pitched roof",x,y,base+h,w+1.15,depth+1.05,2.05,roofmat)
    # gable triangles at each short end
    for xx in (x-w/2-.015,x+w/2+.015):
        mesh_obj("gable end",[(xx,y-depth/2,base+h),(xx,y+depth/2,base+h),
                 (xx,y,base+h+2.03)],[(0,1,2)],wall)
    # facade windows and central entry
    window(x-w*.27,y-depth/2-.11,base+2.12,.92)
    window(x+w*.27,y-depth/2-.11,base+2.12,.92)
    door(x,y-depth/2-.12,base)
    # timber corner posts and horizontal trim
    for xx in (x-w/2+.12,x+w/2-.12):
        cube("corner timber",(xx,y-depth/2-.12,base+h/2),(.16,.18,h),"wood2",.02)
    cube("facade belt",(x,y-depth/2-.13,base+1.18),(w,.14,.12),"wood2",.02)
    # chimney with cap
    cube("brick chimney",(x+w*.29,y+.5,base+h+1.65),(.62,.68,2.1),"red",.05)
    cube("chimney cap",(x+w*.29,y+.5,base+h+2.72),(.82,.84,.18),"trim",.03)
    if snowy:
        roof("thick snow cap",x,y,base+h+.12,w+1.22,depth+1.1,2.07,"snow")
        for i in range(13):
            xx=x-w*.48+i*w*.08
            uv("snow roof drift",(xx,y-depth*.48-.18,base+h+.23+2.07*(1-abs(xx-x)/(w*.62))),
               (.42,.24,.13),"snow",12,6)
    return

def pine(x,y,z=0,s=1,snowy=False):
    cylinder("pine trunk",(x,y,z+1.0*s),.22*s,2*s,"wood",10)
    for i,(zz,rad) in enumerate(((1.25,.95),(2.0,.76),(2.65,.56),(3.2,.35))):
        bpy.ops.mesh.primitive_cone_add(vertices=9,radius1=rad*s,radius2=.05*s,depth=1.55*s,
                                       location=(x,y,z+zz*s))
        o=bpy.context.object;o.name="layered pine bough";o.data.materials.append(M["leaf" if i%2 else "leaf2"])
        if snowy:
            uv("snow on pine",(x,y-.05,z+(zz+.42)*s),(rad*.58*s,.35*s,.18*s),"snow",10,6)

def fence():
    for x in [i*.75-8 for i in range(22)]:
        cube("fence picket",(x,-4.7,.85),(.13,.18,1.7),"wood2",.025)
        bpy.ops.mesh.primitive_cone_add(vertices=4,radius1=.12,radius2=0,depth=.24,location=(x,-4.7,1.82))
        bpy.context.object.data.materials.append(M["wood2"])
    for z in (.55,1.35): cube("fence rail",(.0,-4.7,z),(16.5,.15,.14),"wood",.02)

def ground(snowy=False):
    cube("ground",(0,0,-.35),(200,200,.55),"snow" if snowy else "grass",.02)
    # stylized undulating terrain patches and stones
    for i in range(28):
        x=((i*37)%170)/10-8.5; y=((i*23)%100)/10-5
        uv("terrain tuft",(x,y,-.12),(.45,.32,.12),"snow" if snowy else "grass2",10,6)

def lamp(x,y,z=0):
    cylinder("village lamp post",(x,y,z+1.8),.07,3.6,"dark",10)
    cube("lamp lantern",(x,y,z+3.65),(.48,.48,.55),"gold",.05)
    uv("warm lamp glow",(x,y,z+3.65),(.30,.30,.34),"gold",12,8)

def setup_camera(target=(0,0,2.6), loc=(13,-22,13), ortho=19):
    bpy.ops.object.camera_add(location=loc);cam=bpy.context.object
    direction=Vector(target)-cam.location;cam.rotation_euler=direction.to_track_quat('-Z','Y').to_euler()
    cam.data.type="ORTHO";cam.data.ortho_scale=ortho;bpy.context.scene.camera=cam
    cam.data.lens=48

def lighting(world=(.22,.29,.38), strength=.55):
    scene=bpy.context.scene
    scene.render.engine="BLENDER_EEVEE_NEXT"
    scene.eevee.taa_render_samples=48
    scene.world.color=world
    scene.view_settings.view_transform="AgX"
    scene.render.resolution_x=W;scene.render.resolution_y=H;scene.render.resolution_percentage=100
    scene.render.image_settings.file_format="PNG";scene.render.film_transparent=False
    scene.render.image_settings.color_mode="RGBA"
    bpy.ops.object.light_add(type="AREA",location=(-8,-10,17)); key=bpy.context.object
    key.data.energy=1900;key.data.shape="DISK";key.data.size=11
    key.rotation_euler=(math.radians(24),0,math.radians(-25))
    bpy.ops.object.light_add(type="AREA",location=(7,5,10));fill=bpy.context.object
    fill.data.energy=950;fill.data.size=9;fill.rotation_euler=(math.radians(18),0,math.radians(150))
    scene.render.image_settings.file_format="PNG"

def winter():
    ground(True);house(-4.4,1.2,9.3,5.5,"cream","roof",True);house(5.2,2.0,7.8,5.0,"wallblue","roofred",True)
    for x,y,s in [(-9,3,1.2),(9,4,1.3),(-8,-3,.9),(8,-2,1.0),(0,7,1.3)]:pine(x,y,0,s,True)
    fence();lamp(-7,-3.3);lamp(7,-3.2)
    for i in range(24):
        x=(i*17%190)/10-9.5;y=(i*31%100)/10-5
        uv("snow drift",(x,y,.0),(.7,.38,.12),"snow",12,6)
    setup_camera((0,0,3.0),(13,-24,14),20)

def summer():
    ground(False);house(-4.2,1.4,9.4,5.6,"cream","roofred",False);house(5.2,2.2,7.8,5.0,"wallgreen","roof",False)
    for x,y,s in [(-9,3,1.25),(9,4,1.3),(-8,-3,.9),(8,-2,1.0),(0,7,1.2)]:pine(x,y,0,s,False)
    fence();lamp(-7,-3.3)
    for i in range(32):
        x=(i*19%180)/10-9;y=(i*29%95)/10-4.5
        uv("flower patch",(x,y,.04),(.16,.16,.10),"gold" if i%2 else "red",10,6)
    setup_camera((0,0,3),(13,-24,14),20)

def interior():
    # Room shell and readable, dimensional furniture.
    cube("back wall",(0,3,4),(18,.35,8),"wallgreen",.03)
    cube("left wall",(-8.8,0,4),(.35,6,8),"cream",.03)
    cube("wooden floor",(0,0,-.12),(18,7,.35),"floor",.03)
    for x in range(-8,9,2): cube("floorboard seam",(x,-.1,.07),(.025,6,.015),"wood2",0)
    # broad window, curtains, snow-lit outside
    cube("window frame",(-4,2.77,4.7),(4.1,.3,3.6),"wood2",.06)
    cube("window view",(-4,2.58,4.7),(3.65,.06,3.15),"glass",.02)
    cube("window crossbar",(-4,2.48,4.7),(.10,.08,3.1),"trim",.01)
    cube("window crossbar",(-4,2.48,4.7),(3.7,.08,.10),"trim",.01)
    for x in (-6.2,-1.8):cube("curtain",(x,2.4,4.7),(.65,.22,3.8),"red",.05)
    # stove and chimney
    cube("white tiled stove", (5,1.7,1.75),(2.5,2.2,3.5),"trim",.12)
    cube("stove firebox",(5,.55,1.1),(1.25,.12,.9),"dark",.04)
    uv("fire glow",(5,.43,1.1),(.48,.07,.35),"gold",12,8)
    cube("stove pipe",(5.4,2.1,5.0),(.65,.65,3.3),"stone",.05)
    # kitchen table, chairs, shelf and crockery
    cube("table top",(-.2,-.7,1.55),(4.4,2.1,.22),"wood2",.08)
    for x in (-1.9,1.5):
        for y in (-1.35,-.05):cube("table leg",(x,y,.78),(.18,.18,1.5),"wood",.025)
    for x in (-2.4,2.3):
        cube("chair seat",(x,-2.5,1.0),(1.0,.85,.18),"wood2",.04)
        for xx in (-.4,.4):cube("chair leg",(x+xx,-2.75,.48),(.12,.12,1.0),"wood",.02)
        cube("chair back",(x,-2.95,1.65),(1.0,.16,1.2),"wood",.04)
    for x in (-1.4,-.2,1.0):
        cylinder("tea cup",(x,-.6,1.83),.18,.32,"trim",16)
    cube("wall shelf",(3,2.45,5.7),(4.5,.55,.18),"wood2",.03)
    for x in (1.3,2.5,3.7,4.5):
        cube("book",(x,2.2,6.1),(.38,.35,.72),"red" if x<3 else "blue",.02)
    setup_camera((0,0,3.5),(12,-18,11),18)

def post():
    cube("post office rear wall",(0,3,4),(18,.35,8),"wallblue",.03)
    cube("post office floor",(0,0,-.15),(18,7,.35),"floor",.03)
    # large counter in foreground
    cube("public counter",(0,-1.2,1.45),(12,1.3,2.7),"wood2",.08)
    cube("counter top",(0,-1.2,2.85),(12.4,1.55,.18),"trim",.05)
    for x in (-4.2,-2.1,0,2.1,4.2):
        cube("counter panel",(x,-1.88,1.35),(1.8,.08,1.75),"wood",.025)
    # pigeonholes and letter cubbies
    cube("mail sorting cabinet",(0,2.45,4.5),(10,.65,3.6),"wood",.05)
    for x in range(-4,5):
        for z in (3.45,4.45,5.45):
            cube("mail cubby",(x,2.08,z),(.92,.10,.86),"wood2",.02)
            cube("envelope",(x,1.99,z-.12),(.42,.04,.48),"cream",.01)
    # clock, lamp, parcel stack
    cylinder("wall clock",(-6,2.65,6.2),.62,.12,"trim",32,(math.pi/2,0,0))
    for x,y,z in ((4.8,-1.3,3.1),(5.4,-1.1,3.3),(4.9,-1.0,3.65)):
        cube("parcel",(x,y,z),(.7,.65,.55),"gold",.04)
    cube("service window",(-6,2.5,3.9),(2,.12,2.5),"glass",.03)
    setup_camera((0,.2,3.4),(12,-18,11),18)

def forest():
    ground(False)
    # darkened forest floor, layered tree silhouettes and glowing rift.
    for i in range(15):
        x=-10+i*1.45
        pine(x,3+(i%3)*1.1,0,1.5+(i%4)*.25,False)
        pine(x+.45,6,0,1.0+(i%3)*.2,False)
    # portal ring and fractured luminous shards
    bpy.ops.mesh.primitive_torus_add(major_radius=2.15,minor_radius=.14,major_segments=64,minor_segments=12,
                                     location=(0,1,4.1),rotation=(math.pi/2,0,0))
    ring=bpy.context.object;ring.name="floating anomaly ring";ring.data.materials.append(M["glow"])
    uv("anomaly core",(0,1.05,4.1),(1.72,.18,1.72),"violet",32,16)
    uv("core light",(0,.72,4.1),(1.1,.12,1.1),"glow",32,16)
    for i in range(9):
        a=i*math.tau/9
        shard=uv("levitating energy fragment",(2.7*math.cos(a),.8,4.1+2.7*math.sin(a)),
                 (.18,.18,.75),"glow",10,6)
        shard.rotation_euler[1]=-a
    # foreground stones and mist banks
    for i in range(18):
        x=-9+i*1.05
        uv("mossy stone",(x,-3,.15),(.55,.38,.25),"stone",12,6)
    for i in range(7):
        uv("low mist bank",(-7+i*2.2,-1.5,1.1), (2.1,.45,.28),"fog",16,8)
    setup_camera((0,0,3.8),(12,-23,12),19)

LOCATIONS=[
 ("01-winter-village","Зимняя улица Простоквашино",winter,(.23,.31,.40)),
 ("02-summer-village","Летнее Простоквашино",summer,(.38,.43,.31)),
 ("03-house-interior","Интерьер дома",interior,(.42,.34,.24)),
 ("04-post-office","Почтовое отделение",post,(.28,.38,.43)),
 ("05-anomaly-forest","Аномальный лес",forest,(.08,.12,.20)),
]

def main():
    materials()
    manifest=[]
    for slug,title,builder,world in LOCATIONS:
        clear();builder();lighting(world)
        scene=bpy.context.scene
        scene.render.filepath=str(FRAMES/(slug+".png"))
        bpy.ops.render.render(write_still=True)
        manifest.append({"id":slug,"title":title,"image":str((FRAMES/(slug+".png")).relative_to(ROOT)),
                         "objects":len(scene.objects),"resolution":[W,H],"mode":"stylized_3d"})
        print("RENDERED",slug,"objects",len(scene.objects),flush=True)
    (OUT/"manifest.json").write_text(json.dumps({"status":"rendered","locations":manifest},ensure_ascii=False,indent=2))
    # Turn all five authored 3D renders into one silent cinematic preview reel.
    clips=[]
    for item in manifest:
        src=ROOT/item["image"]; clip=OUT/(item["id"]+".mp4")
        vf=f"zoompan=z='min(zoom+0.0007,1.045)':d={FPS*DURATION}:s={W}x{H}:fps={FPS},format=yuv420p"
        subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-loop","1","-i",str(src),
                        "-vf",vf,"-t",str(DURATION),"-an","-c:v","libx264","-preset","veryfast",
                        "-crf","19","-pix_fmt","yuv420p",str(clip)],check=True)
        clips.append(clip)
    listing=OUT/"concat.txt"
    listing.write_text("".join("file '"+str(p)+"'\n" for p in clips))
    reel=OUT/"prostokvashino-all-locations-3d-silent.mp4"
    subprocess.run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","concat","-safe","0",
                    "-i",str(listing),"-c","copy","-movflags","+faststart",str(reel)],check=True)
    probe=subprocess.run(["ffprobe","-v","error","-show_entries","format=duration,size",
                          "-show_entries","stream=codec_name,width,height,r_frame_rate,codec_type",
                          "-of","json",str(reel)],check=True,capture_output=True,text=True)
    meta=json.loads(probe.stdout)
    assert len(manifest)==5 and all((ROOT/i["image"]).stat().st_size>10000 for i in manifest)
    assert abs(float(meta["format"]["duration"])-20)<.5
    assert not any(s.get("codec_type")=="audio" for s in meta["streams"])
    validation={"status":"passed","locations":len(manifest),"silent":True,"ffprobe":meta}
    (OUT/"validation.json").write_text(json.dumps(validation,ensure_ascii=False,indent=2))
    print(json.dumps({"reel":str(reel),"manifest":str(OUT/"manifest.json"),"validation":validation},ensure_ascii=False),flush=True)

if __name__=="__main__": main()
