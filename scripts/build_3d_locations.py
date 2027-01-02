#!/usr/bin/env python3
"""Build a set of original low-poly/cinematic 3D locations for the documentary."""
from __future__ import annotations

import json
import math
from pathlib import Path

import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build" / "3d-locations"
WIDTH, HEIGHT = 1920, 1080

def material(name, color, roughness=0.82, metallic=0.0, emission=None, emission_strength=0.0):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*color, 1)
    m.use_nodes = True
    bsdf = m.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if emission is not None:
        key = "Emission Color" if "Emission Color" in bsdf.inputs else "Emission"
        if key in bsdf.inputs:
            bsdf.inputs[key].default_value = (*emission, 1)
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = emission_strength
    return m

def assign(obj, mat):
    if mat:
        obj.data.materials.append(mat)
    return obj

def cube(name, location, dimensions, mat, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dimensions
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    assign(obj, mat)
    if bevel:
        mod = obj.modifiers.new("Soft handcrafted edges", "BEVEL")
        mod.width = bevel
        mod.segments = 3
        obj.modifiers.new("Weighted corner normals", "WEIGHTED_NORMAL")
    return obj

def sphere(name, location, scale, mat, segments=24, rings=16):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings, radius=1, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.shade_smooth()
    assign(obj, mat)
    return obj

def cylinder(name, location, radius, depth, mat, rotation=(0, 0, 0), vertices=20):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth, location=location, rotation=rotation)
    obj = bpy.context.object
    obj.name = name
    assign(obj, mat)
    return obj

def cone(name, location, radius1, radius2, depth, mat, vertices=12):
    bpy.ops.mesh.primitive_cone_add(vertices=vertices, radius1=radius1, radius2=radius2, depth=depth, location=location)
    obj = bpy.context.object
    obj.name = name
    assign(obj, mat)
    return obj

def mesh_object(name, vertices, faces, mat):
    mesh = bpy.data.meshes.new(name + "_mesh")
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(mat)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj

def curve(name, points, bevel, mat):
    data = bpy.data.curves.new(name, "CURVE")
    data.dimensions = "3D"
    data.bevel_depth = bevel
    data.bevel_resolution = 3
    spline = data.splines.new("POLY")
    spline.points.add(len(points) - 1)
    for p, v in zip(spline.points, points):
        p.co = (*v, 1)
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    assign(obj, mat)
    return obj

def area_light(name, location, energy, color, size, target):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.color = color
    data.shape = "DISK"
    data.size = size
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    obj.location = location
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()
    return obj

def point_light(name, location, energy, color, radius=0.8):
    data = bpy.data.lights.new(name, "POINT")
    data.energy = energy
    data.color = color
    data.shadow_soft_size = radius
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    obj.location = location
    return obj

def setup(camera_location, target, world_color=(0.12, 0.16, 0.19), lens=48):
    scene = bpy.context.scene
    world = bpy.data.worlds.new("LocationWorld")
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (*world_color, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.65
    scene.world = world
    camera_data = bpy.data.cameras.new("LocationCamera")
    camera = bpy.data.objects.new("LocationCamera", camera_data)
    bpy.context.collection.objects.link(camera)
    camera.location = camera_location
    camera.rotation_euler = (Vector(target) - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera_data.lens = lens
    scene.camera = camera
    scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in {
        item.identifier for item in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items
    } else "BLENDER_EEVEE"
    scene.render.resolution_x = WIDTH
    scene.render.resolution_y = HEIGHT
    scene.render.resolution_percentage = 100
    scene.render.fps = 24
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.compression = 18
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "AgX"
    scene.render.filepath = str(OUT / "render.png")
    # Keep lighting and geometry readable in headless software rendering.
    for name, value in (("taa_render_samples", 32),):
        eevee = getattr(scene, "eevee", None)
        if eevee is not None and hasattr(eevee, name):
            setattr(eevee, name, value)
    return scene

def room_shell(wall, floor, side=True):
    cube("Wooden floor", (0, 1, -0.15), (16, 15, 0.3), floor, 0.08)
    cube("Back wall", (0, 4.8, 3.2), (16, 0.3, 6.4), wall, 0.04)
    if side:
        cube("Left wall", (-7.9, -1.5, 3.2), (0.25, 12.5, 6.4), wall, 0.04)
        cube("Right wall", (7.9, -1.5, 3.2), (0.25, 12.5, 6.4), wall, 0.04)

def bookcase(x, y, wood, book_mats):
    cube("Bookcase body", (x, y, 2.35), (2.4, 0.55, 4.7), wood, 0.06)
    for z in (0.75, 1.75, 2.75, 3.75):
        cube("Bookcase shelf", (x, y - 0.31, z), (2.25, 0.08, 0.08), wood, 0.02)
    for row, z in enumerate((1.22, 2.22, 3.22, 4.22)):
        for i in range(7):
            h = 0.48 + ((i + row) % 3) * 0.08
            width = 0.16 + (i % 2) * 0.04
            obj = cube("Archive book", (x - 0.93 + i * 0.30, y - 0.37, z), (width, 0.20, h), book_mats[(i + row) % len(book_mats)], 0.015)
            obj.rotation_euler[1] = ((i % 3) - 1) * 0.045

def add_tree(x, y, snow=False, size=1.0, greens=None, white=None, trunk=None):
    cylinder("Pine trunk", (x, y, 0.75 * size), 0.16 * size, 1.5 * size, trunk, vertices=10)
    colors = greens or []
    for layer, z in enumerate((1.35, 2.05, 2.75)):
        cone("Pine tier", (x, y, z * size), (0.95 - layer * 0.12) * size, 0.0, (2.0 - layer * 0.12) * size, colors[layer % len(colors)], vertices=9)
        if snow and white:
            cone("Snow cap", (x, y - 0.02, (z + 0.22) * size), (0.62 - layer * 0.08) * size, 0.0, 1.10 * size, white, vertices=9)

def cabin(x, y, scale, wall_mat, roof_mat, trim, winter=False):
    w, d, h = 4.2 * scale, 3.2 * scale, 2.8 * scale
    cube("Village house walls", (x, y, h / 2), (w, d, h), wall_mat, 0.06)
    base = h
    z0 = base - 0.06
    verts = [
        (x - w/2 - .12, y - d/2 - .12, z0),
        (x + w/2 + .12, y - d/2 - .12, z0),
        (x + w/2 + .12, y + d/2 + .12, z0),
        (x - w/2 - .12, y + d/2 + .12, z0),
        (x, y - d/2 - .12, z0 + 1.75 * scale),
        (x, y + d/2 + .12, z0 + 1.75 * scale),
    ]
    mesh_object("Pitched roof", verts, [(0, 1, 4), (3, 5, 2), (0, 4, 5, 3), (4, 1, 2, 5)], roof_mat)
    # Front-facing door and warm windows.
    front = y - d/2 - 0.07
    cube("Front door", (x + .75 * scale, front, .93 * scale), (.82 * scale, .12, 1.85 * scale), trim, .04)
    window = material("Warm cottage window", (0.85, .55, .22), emission=(1.0, .48, .12), emission_strength=1.1)
    for wx in (x - 1.0 * scale, x + 1.7 * scale):
        cube("Lit window", (wx, front - .03, 1.70 * scale), (.78 * scale, .08, .86 * scale), window, .03)
        cube("Window mullion", (wx, front - .08, 1.70 * scale), (.045 * scale, .04, .86 * scale), trim)
        cube("Window crossbar", (wx, front - .08, 1.70 * scale), (.78 * scale, .04, .045 * scale), trim)
    if winter:
        cube("Snow blanket roof", (x, y, h + 1.05 * scale), (w + .25, d + .25, .16 * scale), material("Soft roof snow", (.83,.89,.92)), .08)

def create_narrator_room():
    wood = material("Narrator walnut", (.15,.075,.045))
    floor = material("Studio parquet", (.21,.12,.075))
    wall = material("Deep blue-green wall", (.035,.075,.085))
    brass = material("Old brass", (.55,.34,.12), metallic=.55)
    leather = material("Desk leather", (.12,.055,.035))
    paper = material("Warm paper", (.74,.66,.48))
    dark = material("Dark metal", (.025,.035,.04), metallic=.45)
    books = [material("Book " + str(i), c) for i,c in enumerate([
        (.36,.12,.08),(.12,.22,.24),(.48,.31,.12),(.14,.16,.17),(.32,.23,.17)])]
    room_shell(wall, floor)
    bookcase(-5.65, 4.45, wood, books)
    bookcase(-2.95, 4.45, wood, books)
    # Central map board and its pinned evidence.
    cube("Map board frame", (0.15, 4.55, 3.0), (4.4,.16,2.65), brass, .04)
    cube("Map board cork", (0.15, 4.43, 3.0), (4.15,.06,2.42), material("Map parchment",(.52,.43,.29)), .02)
    for x,z in [(-1.25,2.45),(-.20,3.55),(1.2,2.7),(1.45,3.55)]:
        cube("Evidence card", (x,4.35,z), (.62,.035,.62), paper, .015)
        sphere("Evidence pin", (x,4.29,z+.25), (.045,.04,.045), brass, 12, 8)
    red = material("Red evidence thread", (.62,.08,.045), emission=(.35,.025,.015), emission_strength=.25)
    curve("Red evidence connection", [(-1.25,4.27,2.45),(-.2,4.26,3.55),(1.2,4.27,2.7),(1.45,4.27,3.55)], .018, red)
    # Desk is on the left so the presenter can stand unobstructed on the right.
    cube("Narrator desk top", (-2.45,-.55,1.05), (4.6,1.55,.18), wood, .09)
    for x in (-4.2,-.7):
        for y in (-1.0,-.1):
            cube("Desk leg", (x,y,.52), (.16,.16,1.05), wood, .025)
    cube("Desk writing pad", (-2.5,-.35,1.16), (2.4,.92,.035), leather, .02)
    for i in range(3):
        cube("Case file", (-3.15 + i*.72,-.34,1.21+i*.012), (.62,.78,.08), paper, .015)
    cube("Desk lamp base", (-.75,-.35,1.18), (.48,.35,.08), brass, .04)
    cylinder("Desk lamp stem", (-.75,-.35,1.52), .045,.62,brass)
    sphere("Desk lamp shade", (-.75,-.35,1.84), (.38,.28,.18), brass)
    point_light("Warm desk lamp", (-.75,-.55,1.72), 175, (1.0,.62,.30), .45)
    # A clock, framed village map and a few restrained practical props.
    cylinder("Wall clock rim", (3.15,4.32,4.2), .58,.08,brass,rotation=(math.pi/2,0,0))
    cylinder("Wall clock face", (3.15,4.25,4.2), .48,.05,paper,rotation=(math.pi/2,0,0))
    curve("Clock hand", [(3.15,4.20,4.2),(3.15,4.19,4.55)], .025, dark)
    area_light("Warm studio key", (-4,-4,7), 850, (1.0,.72,.47), 5, (0,2,2))
    area_light("Cool studio fill", (5,-1,5), 500, (.45,.64,.78), 5, (1,2,2))
    setup((0,-13,4.3),(0,2.0,2.1),(.025,.045,.055),48)

def create_village(winter=False):
    sky = (0.12,.19,.25) if winter else (.31,.53,.70)
    grass = material("Winter snowfield" if winter else "Summer grass", (.70,.78,.79) if winter else (.18,.34,.15))
    wood = material("Cottage timber", (.36,.20,.11))
    plaster = material("Cottage plaster", (.63,.49,.30))
    roof = material("Winter roof" if winter else "Terracotta roof", (.72,.79,.82) if winter else (.22,.12,.10))
    trim = material("Cottage trim", (.12,.075,.045))
    greens = [material("Pine green " + str(i), c) for i,c in enumerate([(.055,.16,.13),(.07,.22,.17),(.10,.28,.20)])]
    white = material("Snow white", (.83,.90,.93))
    ground = cube("Rolling village ground", (0,1,-.28), (40,45,.55), grass)
    cabin(-5,3,1.1,wood,roof,trim,winter)
    cabin(4.9,4,.9,plaster,roof,trim,winter)
    cabin(0,10,.72,plaster,roof,trim,winter)
    for x,y,size in [(-10,1,1.4),(-8,9,1.1),(8,1,1.45),(10,9,1.2),(-2,12,.9),(7,13,.85)]:
        add_tree(x,y,winter,size,greens,white,trim)
    pathmat = material("Dirt lane" if not winter else "Snow path", (.35,.24,.14) if not winter else (.50,.59,.63))
    cube("Village road", (0,-1,-.02), (4.8,32,.08), pathmat, .12)
    # Fence posts give the foreground a strong sense of scale.
    for side in (-1,1):
        for y in range(-5,10,3):
            cube("Fence post", (side*7.7,y,.65), (.18,.18,1.3), trim, .025)
        curve("Fence rail", [(side*7.7,y,.85) for y in range(-5,10,1)], .055, trim)
    if winter:
        for i in range(70):
            x = ((i*37)%220)/11-10
            y = ((i*19)%260)/10-7
            sphere("Snow drift", (x,y,.05), (.18,.18,.06), white, 8, 6)
        point_light("Village lantern", (0,-2,4), 450, (1.0,.69,.34), 1.5)
    else:
        for x,y in [(-8,-3),(8,-1),(-4,8),(5,10)]:
            sphere("Flowering shrub", (x,y,.6), (1.0,.6,.7), material("Leaf green",(.12,.28,.10)))
    area_light("Open sky key", (-6,-6,12), 1600, (1.0,.84,.68), 9, (0,3,0))
    area_light("Blue fill", (7,2,8), 900, (.52,.70,1.0), 8, (0,4,1))
    setup((0,-27,9),(0,4,1.8),sky,38)

def create_house_interior():
    floor=material("Interior honey wood",(.27,.16,.09))
    wall=material("Warm plaster",(.60,.48,.32))
    dark=material("Dark oak",(.12,.065,.035))
    cloth=material("Blue woven upholstery",(.18,.28,.34))
    glass=material("Window dawn",(.30,.48,.59),emission=(.15,.27,.39),emission_strength=.3)
    room_shell(wall,floor)
    cube("Window opening",(-4.4,4.48,3.0),(2.3,.12,1.85),dark,.04)
    cube("Window glass",(-4.4,4.38,3.0),(2.05,.05,1.6),glass)
    cube("Window crossbar",(-4.4,4.31,3.0),(.07,.05,1.7),dark)
    cube("Window mullion",(-4.4,4.31,3.0),(2.1,.05,.07),dark)
    # Dining table and simple chairs.
    cube("Kitchen table",(-.55,.6,1.0),(3.2,1.6,.16),dark,.06)
    for x in (-1.8,.7):
        for y in (0.05,1.15):
            cube("Table leg",(x,y,.5),(.13,.13,1.0),dark,.02)
    for x in (-2.6,1.5):
        cube("Kitchen chair seat",(x,-.4,.65),(.75,.72,.14),wood:=dark,.04)
        for z in (.3,.9):
            cube("Chair back",(x,-.72,z),(.68,.12,.18),dark,.03)
    # Stove, cupboard, bowls and small details.
    cube("Traditional stove",(-6.0,2.6,1.05),(1.6,1.3,2.1),material("Stove enamel",(.23,.25,.24)),.08)
    cube("Stove top",(-6.0,2.6,2.15),(1.72,1.4,.12),dark,.04)
    cube("Cupboard",(5.4,3.3,2.0),(1.65,.7,3.8),dark,.06)
    for z in (1.0,1.8,2.6):
        cube("Cupboard shelf",(5.4,2.92,z),(1.45,.05,.05),material("Shelf edge",(.37,.23,.12)))
    sphere("Blue enamel bowl",(-.2,.55,1.18),(.22,.22,.09),cloth)
    area_light("Window light",(-4,-2,5),950,(1.0,.79,.54),5,(0,2,1))
    area_light("Interior fill",(4,-3,4),520,(.65,.75,1.0),4,(0,2,1))
    setup((0,-10,4.5),(0,2,1.8),(.11,.085,.055),48)

def create_post_office():
    floor=material("Post office floor",(.20,.12,.07))
    wall=material("Post office wall",(.40,.28,.17))
    dark=material("Mahogany counter",(.14,.075,.04))
    paper=material("Letter paper",(.84,.76,.58))
    brass=material("Post office brass",(.55,.36,.13),metallic=.45)
    room_shell(wall,floor)
    cube("Post counter",(0,1.5,1.0),(8.2,1.0,1.9),dark,.06)
    cube("Counter top",(0,1.45,2.0),(8.45,1.12,.12),brass,.03)
    cube("Sorting pigeonholes",(-1.0,4.45,3.7),(5.7,.18,2.0),dark,.04)
    for row in range(2):
        for col in range(6):
            x=-3.3+col*.92; z=3.15+row*.88
            cube("Mail compartment",(x,4.30,z),(.78,.08,.72),paper,.015)
            cube("Compartment shadow",(x,4.22,z),(.64,.035,.57),dark)
            cube("Posted letter",(x-.18,4.16,z-.05),(.25,.035,.38),paper,.008)
    for i in range(4):
        cube("Parcel",(2.25+(i%2)*.55,1.1,.45+(i//2)*.35),(.45,.44,.55),material("Parcel kraft",(.48,.31,.17)),.03)
    cube("Post window frame",(5.2,4.52,3.45),(2.4,.18,2.0),brass,.04)
    cube("Post window glass",(5.2,4.40,3.45),(2.16,.06,1.76),material("Window glass",(.20,.38,.48),emission=(.12,.22,.3),emission_strength=.25))
    for z in (2.62,4.28):
        cube("Window trim",(5.2,4.30,z),(2.25,.04,.05),dark)
    cube("Old post scale",(-4.2,1.0,2.5),(.85,.55,.13),brass,.025)
    area_light("Ceiling warm light",(0,-1,7),1050,(1.0,.73,.47),6,(0,2,1))
    area_light("Window cool light",(5,-1,4),450,(.48,.68,1.0),4,(2,3,2))
    setup((0,-11,4.6),(0,2,2.0),(.075,.055,.04),48)

def create_anomaly_forest():
    ground=material("Forest earth",(.055,.09,.075))
    trunk=material("Pine bark",(.13,.09,.06))
    greens=[material("Forest pine "+str(i),c) for i,c in enumerate([(.025,.10,.08),(.035,.15,.105),(.055,.19,.13)])]
    crystal=material("Anomaly crystal",(.12,.38,.39),metallic=.28,emission=(.12,.48,.48),emission_strength=1.15)
    pale=material("Crystal facets",(.55,.95,.92),emission=(.22,.65,.68),emission_strength=1.15)
    filament=material("Anomaly orbit filaments",(.16,.55,.60),metallic=.25,emission=(.18,.72,.82),emission_strength=.85)
    floor=cube("Forest floor",(0,2,-.3),(42,45,.6),ground)
    for x,y,s in [(-10,0,1.5),(-8,8,1.2),(-6,13,1.1),(-4,3,1.25),(7,1,1.5),(10,8,1.2),(8,14,1.0),(4,10,1.2),(-12,13,.9),(12,4,.9)]:
        add_tree(x,y,False,s,greens,None,trunk)
    for i in range(45):
        x=math.sin(i*12.7)*7.5; y=(i%9)*1.5+1
        sphere("Floating energy particle",(x,y,1.2+(i%5)*.55),(.035,.035,.035),pale,8,6)
    cylinder("Crystal plinth",(0,2,.25),.8,.5,material("Dark stone",(.09,.13,.13)),vertices=8)
    # The anomaly is a faceted vertical crystal, not an oversized opaque cyan ball.
    cone("Crystal shard",(0,2,2.0),.42,0,2.55,pale,vertices=8)
    for idx, (radius, tilt) in enumerate(((.78,.18),(1.02,-.24),(1.24,.42))):
        bpy.ops.mesh.primitive_torus_add(major_radius=radius,minor_radius=.018,
            major_segments=72,minor_segments=8,location=(0,2,2.0),
            rotation=(tilt,0,idx*.7))
        ring=bpy.context.object; ring.name="Anomaly orbit filament "+str(idx+1); assign(ring,filament)
    for i in range(28):
        angle=i*2.399963; radius=.55+(i%7)*.105
        x=math.cos(angle)*radius; y=2+math.sin(angle)*radius*.55
        z=1.0+(i%9)*.29
        sphere("Crystal mote "+str(i+1),(x,y,z),(.018,.018,.018),pale,8,6)
    point_light("Anomaly glow",(0,1,2.0),260,(.22,.72,.77),1.6)
    area_light("Moon shaft",(-3,-4,10),1100,(.58,.78,1.0),7,(0,3,1))
    setup((0,-15,4.2),(0,3,1.9),(.018,.04,.038),48)

def create_artifact_chamber():
    stone=material("Vault stone",(.075,.085,.095))
    floor=material("Polished dark floor",(.045,.055,.065),roughness=.35,metallic=.25)
    gold=material("Antique metal",(.48,.30,.095),metallic=.7)
    ice=material("Staff crystal",(.25,.72,.9),metallic=.2,emission=(.2,.72,1.0),emission_strength=3.0)
    room_shell(stone,floor)
    for x in (-6,-3,0,3,6):
        cube("Vault column",(x,4.45,3.4),(.38,.45,6.6),gold,.05)
    cylinder("Artifact dais",(0,1.0,.18),2.5,.36,gold,vertices=48)
    cylinder("Dais upper ring",(0,1.0,.40),1.85,.12,stone,vertices=48)
    cylinder("Staff shaft",(0,1.0,2.05),.09,3.1,gold,vertices=16)
    sphere("Staff crystal",(0,1.0,3.85),(.36,.24,.48),ice)
    torus_data=bpy.data.curves.new("Staff halo","CURVE")
    torus_data.dimensions="3D"; torus_data.bevel_depth=.035; torus_data.bevel_resolution=4
    spline=torus_data.splines.new("POLY"); count=64; spline.points.add(count-1)
    for i,p in enumerate(spline.points):
        a=2*math.pi*i/count; p.co=(.58*math.cos(a),1.0,.58*math.sin(a)+3.85,1)
    spline.use_cyclic_u=True
    obj=bpy.data.objects.new("Staff halo",torus_data); bpy.context.collection.objects.link(obj); assign(obj,ice)
    point_light("Artifact cold glow",(0,-.2,4.1),700,(.3,.7,1.0),1.8)
    area_light("Vault key",(-4,-5,8),1250,(.65,.78,1.0),5,(0,2,2))
    area_light("Warm rim",(5,2,6),900,(1.0,.55,.25),4,(0,2,2))
    setup((0,-10,4.4),(0,1.2,2.1),(.025,.035,.05),52)

def create_multiverse_hall():
    floor=material("Multiverse obsidian",(.018,.025,.04),roughness=.28,metallic=.25)
    wall=material("Deep space wall",(.008,.015,.035))
    colors=[
        material("Portal amber",(.8,.35,.09),metallic=.3,emission=(1.0,.25,.05),emission_strength=1.55),
        material("Portal cyan",(.12,.65,.78),metallic=.25,emission=(.08,.72,1.0),emission_strength=1.65),
        material("Portal violet",(.42,.22,.75),metallic=.2,emission=(.48,.16,1.0),emission_strength=1.55)]
    portal_cores=[
        material("Portal depth amber",(.11,.055,.045),metallic=.35,emission=(.20,.055,.025),emission_strength=.35),
        material("Portal depth cyan",(.025,.10,.14),metallic=.4,emission=(.025,.16,.22),emission_strength=.38),
        material("Portal depth violet",(.075,.04,.12),metallic=.4,emission=(.10,.035,.18),emission_strength=.35)]
    cube("Hall floor",(0,2,-.25),(40,32,.5),floor)
    cube("Hall back wall",(0,10,4),(40,.3,8),wall)
    for idx,x in enumerate((-6,0,6)):
        torus=bpy.ops.mesh.primitive_torus_add(major_radius=2.15,minor_radius=.17,major_segments=64,minor_segments=12,
          location=(x,5.5,3.2),rotation=(math.pi/2,0,0))
        obj=bpy.context.object; obj.name="Parallel world portal "+str(idx+1); assign(obj,colors[idx])
        sphere("Portal core",(x,5.7,3.2),(1.58,.055,1.58),portal_cores[idx],40,24)
        # Fine concentric rings and floating markers give each threshold real depth.
        for ring_index, radius in enumerate((1.28, 1.42)):
            bpy.ops.mesh.primitive_torus_add(major_radius=radius,minor_radius=.018,
                major_segments=72,minor_segments=8,location=(x,5.62,3.2),
                rotation=(math.pi/2,0,0))
            detail=bpy.context.object; detail.name=f"Portal {idx+1} inner tracer {ring_index+1}"
            assign(detail,colors[idx])
        for marker in range(8):
            angle=marker*math.tau/8
            sphere(f"Portal {idx+1} marker {marker+1}",
                (x+1.78*math.cos(angle),5.48,3.2+1.78*math.sin(angle)),
                (.045,.035,.045),colors[idx],12,8)
        cube("Portal threshold",(x,5.5,.18),(4.5,1.0,.35),floor,.08)
        point_light("Portal spill "+str(idx),(x,3.6,3.2),550,[(1,.25,.08),(.08,.65,1),(.45,.18,1)][idx],2.0)
    area_light("Hall top light",(0,-3,10),1200,(.38,.55,1.0),8,(0,4,2))
    setup((0,-19,4.7),(0,4.5,2.2),(.008,.012,.028),40)

def create_evidence_archive():
    floor=material("Archive floor",(.10,.075,.052))
    wall=material("Archive wall",(.13,.12,.095))
    cork=material("Cork board",(.37,.27,.17))
    frame=material("Brass frame",(.48,.31,.11),metallic=.6)
    paper=material("Evidence paper",(.78,.70,.53))
    red=material("Evidence red string",(.55,.07,.045),emission=(.32,.02,.01),emission_strength=.35)
    books=[material("Archive file "+str(i),c) for i,c in enumerate([(.22,.09,.06),(.08,.15,.17),(.34,.24,.13)])]
    room_shell(wall,floor)
    cube("Main evidence board",(0,4.45,3.0),(7.7,.18,3.7),frame,.06)
    cube("Board cork surface",(0,4.30,3.0),(7.4,.08,3.4),cork,.02)
    coords=[(-2.8,2.2),(-1.0,3.45),(1.0,2.45),(2.8,3.5),(-.1,4.0)]
    for i,(x,z) in enumerate(coords):
        cube("Evidence photo",(x,4.20,z),(.95,.04,.82),paper,.018)
        sphere("Evidence thumbtack",(x,4.14,z+.30),(.06,.035,.06),frame,12,8)
    for a,b in [(( -2.8,2.2),(-1.0,3.45)),((-1.0,3.45),(1.0,2.45)),((1.0,2.45),(2.8,3.5)),((-1.0,3.45),(-.1,4.0))]:
        curve("Evidence red string",[(a[0],4.12,a[1]),(b[0],4.12,b[1])],.018,red)
    bookcase(-5.4,4.35,frame,books)
    cube("Archive filing cabinet",(5.0,2.5,1.65),(1.5,1.0,3.3),frame,.04)
    for z in (.55,1.35,2.15,2.95):
        cube("Cabinet drawer",(5.0,1.95,z),(1.35,.08,.55),paper,.02)
        cube("Drawer handle",(5.0,1.86,z),(.22,.08,.06),frame,.015)
    cube("Research table",(-1.0,-.4,.95),(5.4,1.7,.14),frame,.05)
    for i in range(3):
        cube("Research folder",(-2.3+i*1.35,-.3,1.06),(.95,1.05,.08),books[i],.02)
    area_light("Archive key",(-4,-3,7),950,(1.0,.72,.43),5,(0,3,2))
    area_light("Archive fill",(5,-2,5),500,(.48,.62,.85),4,(0,3,2))
    setup((0,-12,4.4),(0,2.5,2.2),(.035,.03,.023),48)

BUILDERS = {
    "narrator_room": create_narrator_room,
    "village_summer": lambda: create_village(False),
    "village_winter": lambda: create_village(True),
    "house_interior": create_house_interior,
    "post_office": create_post_office,
    "anomaly_forest": create_anomaly_forest,
    "artifact_chamber": create_artifact_chamber,
    "multiverse_hall": create_multiverse_hall,
    "evidence_archive": create_evidence_archive,
}

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = {"renderer": "Blender Eevee 3D environments", "resolution": [WIDTH,HEIGHT], "locations": []}
    for key, builder in BUILDERS.items():
        bpy.ops.wm.read_factory_settings(use_empty=True)
        builder()
        # Every location builder configures the active Blender scene via setup().
        # The builders intentionally return no value; take the configured scene
        # from Blender's context instead of treating the return as a scene.
        scene = bpy.context.scene
        if scene is None or scene.camera is None:
            raise RuntimeError(f"Location builder did not configure a renderable scene: {key}")
        scene.render.filepath = str(OUT / (key + ".png"))
        bpy.ops.render.render(write_still=True)
        path = OUT / (key + ".png")
        if not path.is_file() or path.stat().st_size < 10000:
            raise RuntimeError(f"3D location render missing or too small: {path}")
        manifest["locations"].append({"key": key, "file": path.name, "bytes": path.stat().st_size, "status": "rendered"})
        print("Rendered 3D location:", key, path.stat().st_size)
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False))

if __name__ == "__main__":
    main()
