import bpy, json, math, os, urllib.request
from mathutils import Vector

ROOT=os.path.abspath(os.path.join(os.path.dirname(__file__),".."))
OUT=os.path.join(ROOT,"production/rig-tests")
SOURCES={
 "ded-moroz": "https://photoshop-api.adobe.io/v2/short-url/urn:aaid:ps:US:127ee152-d943-45c6-bcf6-a4233e3dbfa5",
 "snegurochka": "https://photoshop-api.adobe.io/v2/short-url/urn:aaid:ps:US:ed1716f9-037a-4d9c-bba4-e9f8ab3f8d0d",
}
TMP=os.path.join(ROOT,"production/assets/characters/adobe-isolated")
os.makedirs(TMP,exist_ok=True)

def build(slug,url):
    src=os.path.join(TMP,slug+".png")
    req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"})
    with urllib.request.urlopen(req,timeout=60) as response, open(src,"wb") as f:
        f.write(response.read())
    bpy.ops.object.select_all(action="SELECT"); bpy.ops.object.delete(use_global=False)
    img=bpy.data.images.load(src,check_existing=False); img.pack()
    w,h=map(int,img.size); aspect=w/max(h,1); pw,ph=2*aspect,2
    nx,nz=32,64; verts=[]; faces=[]
    for iz in range(nz+1):
        for ix in range(nx+1): verts.append((-pw/2+pw*ix/nx,0,-ph/2+ph*iz/nz))
    for iz in range(nz):
        for ix in range(nx):
            a=iz*(nx+1)+ix; faces.append((a,a+1,a+nx+2,a+nx+1))
    mesh=bpy.data.meshes.new(slug+"_mesh"); mesh.from_pydata(verts,[],faces); mesh.update()
    uv=mesh.uv_layers.new(name="UVMap")
    for poly in mesh.polygons:
        for li in poly.loop_indices:
            vi=mesh.loops[li].vertex_index; uv.data[li].uv=((vi%(nx+1))/nx,(vi//(nx+1))/nz)
    mat=bpy.data.materials.new(slug+"_original_art"); mat.use_nodes=True
    nodes=mat.node_tree.nodes; tex=nodes.new("ShaderNodeTexImage"); tex.image=img
    bsdf=nodes.get("Principled BSDF"); mat.node_tree.links.new(tex.outputs["Color"],bsdf.inputs["Base Color"]); mat.node_tree.links.new(tex.outputs["Alpha"],bsdf.inputs["Alpha"])
    if hasattr(mat,"surface_render_method"): mat.surface_render_method="DITHERED"
    mesh.materials.append(mat)
    puppet=bpy.data.objects.new(slug+"_original_artwork",mesh); bpy.context.collection.objects.link(puppet)
    def p(x,z): return ((x-.5)*pw,0,(z-.5)*ph)
    defs=[
      ("root",(.5,.4),(.5,.48),None),("pelvis",(.5,.4),(.5,.48),"root"),
      ("spine",(.5,.45),(.5,.66),"pelvis"),("neck",(.5,.66),(.5,.77),"spine"),("head",(.5,.73),(.5,.98),"neck"),
      ("upper_arm.L",(.39,.65),(.27,.54),"spine"),("forearm.L",(.27,.54),(.20,.43),"upper_arm.L"),("hand.L",(.20,.43),(.19,.39),"forearm.L"),
      ("upper_arm.R",(.61,.65),(.73,.54),"spine"),("forearm.R",(.73,.54),(.80,.43),"upper_arm.R"),("hand.R",(.80,.43),(.81,.39),"forearm.R"),
      ("thigh.L",(.46,.42),(.43,.23),"pelvis"),("shin.L",(.43,.23),(.42,.04),"thigh.L"),("foot.L",(.42,.04),(.34,.02),"shin.L"),
      ("thigh.R",(.54,.42),(.57,.23),"pelvis"),("shin.R",(.57,.23),(.58,.04),"thigh.R"),("foot.R",(.58,.04),(.66,.02),"shin.R")]
    ad=bpy.data.armatures.new(slug+"_armature"); arm=bpy.data.objects.new(slug+"_rig",ad); bpy.context.collection.objects.link(arm)
    bpy.context.view_layer.objects.active=arm; arm.select_set(True); bpy.ops.object.mode_set(mode="EDIT")
    eb={}
    for name,a,b,parent in defs:
        bone=ad.edit_bones.new(name); bone.head=p(*a); bone.tail=p(*b); eb[name]=bone
    for name,a,b,parent in defs:
        if parent: eb[name].parent=eb[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    segs={n:(Vector(p(*a)),Vector(p(*b))) for n,a,b,_ in defs}; groups={n:puppet.vertex_groups.new(name=n) for n,_,_,_ in defs}
    for v in mesh.vertices:
        point=Vector(v.co); scores=[]
        for n,(a,b) in segs.items():
            ab=b-a; t=max(0,min(1,(point-a).dot(ab)/max(ab.length_squared,1e-8))); d=(point-(a+t*ab)).length
            scores.append((n,1/((d+.045)**2)))
        total=sum(s for _,s in scores)
        for n,s in scores:
            if s/total>.015: groups[n].add([v.index],s/total,"REPLACE")
    mod=puppet.modifiers.new("Armature_Deform","ARMATURE"); mod.object=arm; puppet.parent=arm
    bpy.context.view_layer.objects.active=arm; bpy.ops.object.mode_set(mode="POSE")
    for pb in arm.pose.bones: pb.rotation_mode="XYZ"
    scene=bpy.context.scene; scene.frame_start=1; scene.frame_end=24
    for frame,angle in ((1,0),(12,math.radians(-12)),(24,0)):
        arm.pose.bones["upper_arm.L"].rotation_euler[1]=angle; arm.pose.bones["upper_arm.L"].keyframe_insert(data_path="rotation_euler",frame=frame)
    bpy.ops.object.mode_set(mode="OBJECT")
    scene.render.engine="BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in {e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items} else "BLENDER_EEVEE"
    scene.render.resolution_x=720; scene.render.resolution_y=720; scene.render.resolution_percentage=100; scene.render.image_settings.file_format="PNG"; scene.render.film_transparent=True
    bpy.ops.object.camera_add(location=(0,-8,0)); cam=bpy.context.object; cam.data.type="ORTHO"; cam.data.ortho_scale=max(2.6,ph*1.25); cam.rotation_euler=(math.radians(90),0,0); scene.camera=cam
    bpy.ops.object.light_add(type="AREA",location=(0,-4,3)); light=bpy.context.object; light.data.energy=450; light.data.shape="DISK"; light.data.size=5; light.rotation_euler=(math.radians(25),0,0)
    out=os.path.join(OUT,slug); os.makedirs(out,exist_ok=True)
    scene.frame_set(1); scene.render.filepath=os.path.join(out,"preview.png"); bpy.ops.render.render(write_still=True)
    report={"source":"Adobe Firefly isolated character image","dimensions":[w,h],"bones":[b.name for b in arm.data.bones],"vertices":len(mesh.vertices),"frames":[1,12,24],"status":"2d_single_plane_template_rig; requires character-specific pivot calibration, separated limb artwork and visual deformation review"}
    with open(os.path.join(out,"validation.json"),"w",encoding="utf-8") as f: json.dump(report,f,ensure_ascii=False,indent=2)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out,"character_rig.blend"))
    print("BATCH_CHARACTER_RIG_OK",slug,json.dumps(report,ensure_ascii=False))

for slug,url in SOURCES.items(): build(slug,url)
print("BATCH_NEW_CHARACTER_RIGS_COMPLETE",len(SOURCES))
