"""blender -b --factory-startup --python scripts/build_rig.py
Builds an armature + layered meshes from production/layers/<actor>/rig.json.
Characters without layer markup get a diagnostic entry, never a fake rig."""
import json, math
from pathlib import Path
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
LAYERS = ROOT / 'production/layers'
RIGS = ROOT / 'production/rigs'
REP = ROOT / 'production/reports'
SCALE = 0.01
CELL = 2.0

def inside(p, poly):
    x, y = p
    c = False
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i], poly[i - 1]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c

def material(name, path):
    img = bpy.data.images.load(str(path), check_existing=True)
    if not img.packed_file:
        img.pack()
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    tex = nt.nodes.new('ShaderNodeTexImage')
    tex.image = img
    tex.extension = 'CLIP'
    em, tr = nt.nodes.new('ShaderNodeEmission'), nt.nodes.new('ShaderNodeBsdfTransparent')
    mix, out = nt.nodes.new('ShaderNodeMixShader'), nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(tex.outputs['Color'], em.inputs['Color'])
    nt.links.new(tex.outputs['Alpha'], mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs['Surface'])
    return m

def weights(p, chain, bones, parent):
    """Smooth blend across joints; the limb root stays attached to its parent (no holes)."""
    segs = []
    for n in chain:
        a, b = Vector(bones[n][0]), Vector(bones[n][1])
        t = max(0.0, min(1.0, (p - a).dot(b - a) / (b - a).length_squared))
        segs.append(((p - a - (b - a) * t).length, n))
    i = chain.index(min(segs)[1])
    for j in (i, i + 1):
        if j >= len(chain):
            continue
        joint, end = Vector(bones[chain[j]][0]), Vector(bones[chain[j]][1])
        s = (p - joint).dot((end - joint).normalized())
        prev = chain[j - 1] if j else parent
        if abs(s) < 14.0 and (p - joint).length < 40:
            f = (s + 14.0) / 28.0
            return {prev: 1 - f, chain[j]: f}
    return {chain[i]: 1.0}

def drive(owner, path, arm, prop, expression):
    d = owner.driver_add(path).driver
    v = d.variables.new()
    v.name = 'v'
    v.targets[0].id = arm
    v.targets[0].data_path = '["%s"]' % prop
    d.expression = expression

def build(spec_path, assets):
    spec = json.loads(spec_path.read_text())
    actor = spec['actor']
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    shift = (0, 0)
    if spec.get('coords') == 'old-cutout':
        rec = assets[spec['source_id']]
        W, H = rec['source_size'][0] + 2 * rec['padding'], rec['source_size'][1] + 2 * rec['padding']
        ox, oy = rec['old_cutout']['offset']
        shift = (ox + rec['padding'], oy + rec['padding'])
        base_image = ROOT / rec['output']
    else:
        W, H = spec['size']
        base_image = None
    sh = Vector(shift)
    bones = {n: (list(Vector(h) + sh), list(Vector(t) + sh), p, lo, hi) for n, h, t, p, lo, hi in spec['bones']}
    xz = lambda p, y=0.0: Vector(((p[0] - W / 2) * SCALE, y, (H - p[1]) * SCALE))

    arm = bpy.data.objects.new(actor + '_RIG', bpy.data.armatures.new(actor + '_ARM'))
    scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm.data.edit_bones
    for n, (h, t, parent, lo, hi) in bones.items():
        b = eb.new(n)
        b.head, b.tail = xz(h), xz(t)
        b.align_roll(Vector((0, -1, 0)))
        if parent:
            b.parent = eb[parent]
    limbs = [(a + s, f + s) for a, f in (('upper_arm', 'forearm'), ('thigh', 'shin')) for s in ('.L', '.R') if a + s in bones]
    for upper, lower in limbs:
        b = eb.new('ik_' + lower)
        b.head = eb[lower].tail.copy()
        b.tail = b.head + Vector((0, 0, 0.2))
        b.parent = eb['root']
        b.use_deform = False
    bpy.ops.object.mode_set(mode='OBJECT')
    arm.show_in_front = True

    for n, (h, t, parent, lo, hi) in bones.items():
        pb = arm.pose.bones[n]
        pb.rotation_mode = 'XYZ'
        if n not in ('root', 'hips'):
            pb.lock_location = (True, True, True)
        pb.lock_rotation = (True, True, False)
        c = pb.constraints.new('LIMIT_ROTATION')
        c.owner_space = 'LOCAL'
        c.use_limit_x = c.use_limit_y = c.use_limit_z = True
        c.min_z, c.max_z = math.radians(lo), math.radians(hi)
    for upper, lower in limbs:
        for n in (upper, lower):
            pb = arm.pose.bones[n]
            pb.lock_ik_x = pb.lock_ik_y = True
        arm['ik_' + lower] = 0.0
        c = arm.pose.bones[lower].constraints.new('IK')
        c.name = 'IK'
        c.target, c.subtarget, c.chain_count = arm, 'ik_' + lower, 2
        drive(c, 'influence', arm, 'ik_' + lower, 'v')
    arm['expression'] = 0
    arm['mouth'] = 0

    count = 0
    for L in spec['layers']:
        poly = [[p[0] + shift[0], p[1] + shift[1]] for p in L['polygon']]
        x0, y0 = min(p[0] for p in poly), min(p[1] for p in poly)
        x1, y1 = max(p[0] for p in poly), max(p[1] for p in poly)
        index, verts, faces = {}, [], []
        for iy in range(int((y1 - y0) / CELL) + 1):
            for ix in range(int((x1 - x0) / CELL) + 1):
                px, py = x0 + ix * CELL, y0 + iy * CELL
                if not inside((px + CELL / 2, py + CELL / 2), poly):
                    continue
                face = []
                for c in ((px, py + CELL), (px + CELL, py + CELL), (px + CELL, py), (px, py)):
                    if c not in index:
                        index[c] = len(verts)
                        verts.append(c)
                    face.append(index[c])
                faces.append(face)
        me = bpy.data.meshes.new(L['name'])
        me.from_pydata([xz(v, -0.01 * L['z']) for v in verts], [], faces)
        uv = me.uv_layers.new()
        for face_ in me.polygons:
            for li in face_.loop_indices:
                vx, vy = verts[me.loops[li].vertex_index]
                uv.data[li].uv = (vx / W, 1 - vy / H)
        me.materials.append(material(L['name'], spec_path.parent / L['image'] if 'image' in L else base_image))
        ob = bpy.data.objects.new(L['name'], me)
        scene.collection.objects.link(ob)
        groups = {}
        for i, v in enumerate(verts):
            for bone, w in weights(Vector(v), L['chain'], bones, L['parent']).items():
                if bone not in groups:
                    groups[bone] = ob.vertex_groups.new(name=bone)
                groups[bone].add([i], w, 'REPLACE')
        ob.modifiers.new('rig', 'ARMATURE').object = arm
        ob.parent = arm
        if L.get('variant'):
            prop, value = L['variant']
            for attr in ('hide_render', 'hide_viewport'):
                drive(ob, attr, arm, prop, 'v != %d' % value)
        count += 1

    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
    scene.collection.objects.link(cam)
    cam.data.type, cam.data.ortho_scale = 'ORTHO', max(W, H) * 1.4 * SCALE
    cam.location = (0, -20, H * SCALE / 2)
    cam.rotation_euler = (math.radians(90), 0, 0)
    scene.camera = cam
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 8
    scene.cycles.use_denoising = False
    scene.cycles.transparent_max_bounces = 32
    scene.cycles.filter_width = 1.0
    scene.render.film_transparent = True
    scene.render.resolution_x = scene.render.resolution_y = 600
    scene.view_settings.view_transform = 'Standard'
    scene.render.image_settings.color_mode = 'RGBA'
    out = RIGS / (actor + '.blend')
    bpy.ops.wm.save_as_mainfile(filepath=str(out))
    return actor, {'blend': str(out.relative_to(ROOT)), 'bones': len(arm.data.bones), 'layers': count,
                   'ik_limbs': [l for _, l in limbs], 'status': spec.get('status', 'pipeline test fixture')}

def main():
    RIGS.mkdir(parents=True, exist_ok=True)
    assets = {a['id']: a for a in json.loads((REP / 'assets.json').read_text())['assets']}
    built = dict(build(p, assets) for p in sorted(LAYERS.glob('*/rig.json')))
    missing = {i: {'status': 'MANUAL_LAYERS_REQUIRED', 'needed': ['head', 'torso', 'arms', 'legs', 'paws/hands', 'tail if any',
                   'eyes', 'brows', 'mouth shapes', 'painted areas hidden behind limbs'], 'asset': a['output']}
               for i, a in assets.items() if i not in built}
    (REP / 'rig-build.json').write_text(json.dumps({'blender': bpy.app.version_string, 'built': built, 'not_built': missing}, indent=1))
    print('BUILT', list(built))

main()
