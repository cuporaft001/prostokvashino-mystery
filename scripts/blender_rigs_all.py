import bpy, json, math, os
from mathutils import Vector

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MANIFEST = os.path.join(ROOT, "production/assets/characters/prepared/manifest.json")
OUT_ROOT = os.path.join(ROOT, "production/rig-tests")
with open(MANIFEST, encoding="utf-8") as f:
    roster = json.load(f)["characters"]
# Soviet Fyodor already has the initial Blender pilot.
roster = [c for c in roster if c["output"] != "production/assets/characters/prepared/soviet/fyodor.png"]

def reset_scene():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for datablocks in (bpy.data.meshes, bpy.data.curves, bpy.data.armatures, bpy.data.materials, bpy.data.images, bpy.data.cameras, bpy.data.lights):
        # Orphan datablocks are harmless in this short-lived per-character process.
        pass

def build_character(item):
    rel = item["output"]
    image_path = os.path.join(ROOT, rel)
    if not os.path.isfile(image_path):
        raise FileNotFoundError(image_path)
    slug = rel.split("prepared/", 1)[1].rsplit(".", 1)[0]
    out_dir = os.path.join(OUT_ROOT, slug.replace("/", "-"))
    os.makedirs(out_dir, exist_ok=True)
    reset_scene()
    img = bpy.data.images.load(image_path, check_existing=False)
    img.pack()
    w, h = [int(x) for x in img.size]
    aspect = w / max(h, 1)
    plane_w, plane_h = 2.0 * aspect, 2.0

    nx, nz = 28, 56
    verts, faces = [], []
    for iz in range(nz + 1):
        z = -plane_h/2 + plane_h*iz/nz
        for ix in range(nx + 1):
            x = -plane_w/2 + plane_w*ix/nx
            verts.append((x, 0, z))
    for iz in range(nz):
        for ix in range(nx):
            a = iz*(nx+1)+ix
            faces.append((a, a+1, a+nx+2, a+nx+1))
    mesh = bpy.data.meshes.new(slug.replace("/", "_")+"_Mesh")
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    uv = mesh.uv_layers.new(name="UVMap")
    for poly in mesh.polygons:
        for li in poly.loop_indices:
            vi = mesh.loops[li].vertex_index
            uv.data[li].uv = ((vi%(nx+1))/nx, (vi//(nx+1))/nz)

    mat = bpy.data.materials.new(slug.replace("/", "_")+"_Original_Artwork")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = img
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "DITHERED"
    elif hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND"
    mesh.materials.append(mat)
    puppet = bpy.data.objects.new(slug.replace("/", "_")+"_Original_Puppet", mesh)
    bpy.context.collection.objects.link(puppet)

    def p(x, z):
        return ((x-.5)*plane_w, 0, (z-.5)*plane_h)
    # Shared 2D humanoid puppet layout. It is deliberately marked as a template
    # because each source pose needs hand-calibrated pivots and cutout artwork.
    defs = [
      ("root",(.50,.40),(.50,.48),None),
      ("pelvis",(.50,.40),(.50,.48),"root"),
      ("spine",(.50,.45),(.50,.66),"pelvis"),
      ("neck",(.50,.66),(.50,.77),"spine"),
      ("head",(.50,.73),(.50,.98),"neck"),
      ("upper_arm.L",(.39,.65),(.27,.54),"spine"),
      ("forearm.L",(.27,.54),(.20,.43),"upper_arm.L"),
      ("hand.L",(.20,.43),(.19,.39),"forearm.L"),
      ("upper_arm.R",(.61,.65),(.73,.54),"spine"),
      ("forearm.R",(.73,.54),(.80,.43),"upper_arm.R"),
      ("hand.R",(.80,.43),(.81,.39),"forearm.R"),
      ("thigh.L",(.46,.42),(.43,.23),"pelvis"),
      ("shin.L",(.43,.23),(.42,.04),"thigh.L"),
      ("foot.L",(.42,.04),(.34,.02),"shin.L"),
      ("thigh.R",(.54,.42),(.57,.23),"pelvis"),
      ("shin.R",(.57,.23),(.58,.04),"thigh.R"),
      ("foot.R",(.58,.04),(.66,.02),"shin.R")
    ]
    ad = bpy.data.armatures.new(slug.replace("/", "_")+"_Armature")
    arm = bpy.data.objects.new(slug.replace("/", "_")+"_Rig", ad)
    bpy.context.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = {}
    for name, head, tail, parent in defs:
        b = ad.edit_bones.new(name)
        b.head, b.tail = p(*head), p(*tail)
        eb[name] = b
    for name, head, tail, parent in defs:
        if parent:
            eb[name].parent = eb[parent]
    bpy.ops.object.mode_set(mode="OBJECT")

    segs = {name:(Vector(p(*head)), Vector(p(*tail))) for name,head,tail,_ in defs}
    groups = {name:puppet.vertex_groups.new(name=name) for name,*_ in defs}
    for v in mesh.vertices:
        point = Vector(v.co)
        scores = []
        for name,(a,b) in segs.items():
            ab=b-a
            t=max(0.0,min(1.0,(point-a).dot(ab)/max(ab.length_squared,1e-8)))
            d=(point-(a+t*ab)).length
            scores.append((name,1.0/((d+.04)**2)))
        total=sum(s for _,s in scores)
        for name,score in scores:
            weight=score/total
            if weight>.015:
                groups[name].add([v.index],weight,"REPLACE")
    mod=puppet.modifiers.new("Armature_Deform","ARMATURE")
    mod.object=arm
    puppet.parent=arm

    bpy.context.view_layer.objects.active=arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="POSE")
    for pb in arm.pose.bones:
        pb.rotation_mode="XYZ"
    scene=bpy.context.scene
    scene.frame_start,scene.frame_end=1,24
    # Basic arm test; not a finished acting animation.
    for frame,angle in ((1,0),(12,math.radians(-15)),(24,0)):
        arm.pose.bones["upper_arm.L"].rotation_euler[1]=angle
        arm.pose.bones["upper_arm.L"].keyframe_insert(data_path="rotation_euler",frame=frame)
    bpy.ops.object.mode_set(mode="OBJECT")

    scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in {e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items} else "BLENDER_EEVEE"
    scene.render.resolution_x=640
    scene.render.resolution_y=640
    scene.render.resolution_percentage=100
    scene.render.image_settings.file_format="PNG"
    scene.render.film_transparent=True
    bpy.ops.object.camera_add(location=(0,-8,0))
    cam=bpy.context.object
    cam.name="Rig_Test_Camera"
    cam.data.type="ORTHO"
    cam.data.ortho_scale=max(2.5,plane_h*1.25)
    cam.rotation_euler=(math.radians(90),0,0)
    scene.camera=cam
    bpy.ops.object.light_add(type="AREA",location=(0,-4,3))
    light=bpy.context.object
    light.data.energy=450
    light.data.shape="DISK"
    light.data.size=5
    light.rotation_euler=(math.radians(25),0,0)
    scene.frame_set(1)
    scene.render.filepath=os.path.join(out_dir,"preview.png")
    bpy.ops.render.render(write_still=True)

    report={
      "source":rel,"source_dimensions":[w,h],
      "mesh_vertices":len(mesh.vertices),"mesh_faces":len(mesh.polygons),
      "bones":[b.name for b in arm.data.bones],
      "vertex_groups":[g.name for g in puppet.vertex_groups],
      "armature_modifier":mod.object.name,
      "test_action":arm.animation_data.action.name if arm.animation_data and arm.animation_data.action else None,
      "frames":[1,12,24],
      "status":"automated_2d_template_rig; requires per-character pivot calibration, separated sprite parts and visual deformation review"
    }
    with open(os.path.join(out_dir,"validation.json"),"w",encoding="utf-8") as f:
        json.dump(report,f,ensure_ascii=False,indent=2)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out_dir,"character_rig.blend"))
    print("CHARACTER_RIG_OK",slug,json.dumps(report,ensure_ascii=False))

for item in roster:
    build_character(item)
print("ALL_REMAINING_CHARACTER_RIGS_BUILT",len(roster))
