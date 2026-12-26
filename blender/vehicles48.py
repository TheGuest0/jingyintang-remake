#!/usr/bin/env python3
"""v0.10.48 vehicle redesign (user: 「機車和汽車模型重做」).

Rebuilds assets/hatchback-car.glb + assets/retro-scooter.glb
from scratch in Blender (hard-surface side of the tool split;
Sculta has no loft/lathe for body shells). Same contract as
the old models so driving/collision/seats/lights code is
untouched:
  car  4.36 long x 1.81 wide x 1.46 high, front = +Z game,
       wheels wheel_FL/FR/RL/RR at (+-0.78,0.33,1.35/-1.27)
       r=0.33, SteeringWheel at (-0.38,0.985,0.65),
       front seats x=+-0.38 z=0.
  bike 1.76 long, handlebar_assembly origin (0,0.92,0.52)
       (steers with front fender/fork/headlight/grips),
       grips (+-0.31,1.09,0.43), wheels wheel_front/rear
       (0,0.24,+-0.60) r=0.24.
Game coords in helpers: (x right, u up, f front) ->
Blender (x, -f, u); export_yup gives glTF (x, u, f).
Run: blender -b --python vehicles48.py
"""
import bpy, math, os, random
import numpy as np
from mathutils import Vector

random.seed(48); np.random.seed(48)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
bpy.ops.wm.read_factory_settings(use_empty=True)

def P(x, u, f):
    return (x, -f, u)

# ---------- materials ----------
MATS = {}
def mat(name, color, metal=0.0, rough=0.5, alpha=1.0,
        emissive=None, ei=0.0, clearcoat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1.0)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    if alpha < 1.0:
        b.inputs["Alpha"].default_value = alpha
        m.surface_render_method = 'DITHERED'
    if emissive:
        b.inputs["Emission Color"].default_value = (*emissive, 1.0)
        b.inputs["Emission Strength"].default_value = ei
    if clearcoat:
        b.inputs["Coat Weight"].default_value = clearcoat
        b.inputs["Coat Roughness"].default_value = 0.12
    MATS[name] = m
    return m

def rough_tex_mat(name, color, metal, rough, clearcoat=0.0):
    """Paint with procedural roughness mottling (patina):
    subtle orange-peel + dirt blotches break the mirror."""
    m = mat(name, color, metal, rough, clearcoat=clearcoat)
    n = 256
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    blotch = (np.sin(xx * 0.11 + np.sin(yy * 0.07) * 3.0) *
              np.cos(yy * 0.09 + np.sin(xx * 0.05) * 2.0))
    grain = np.random.rand(n, n).astype(np.float32) * 0.35
    r = np.clip(rough + blotch * 0.10 + grain * 0.12, 0.05, 1.0)
    img = bpy.data.images.new(name + "_rough", n, n)
    px = np.stack([np.ones_like(r), r, np.zeros_like(r),
                   np.ones_like(r)], -1)
    img.pixels = px.ravel().tolist()
    img.colorspace_settings.name = 'Non-Color'
    nt = m.node_tree
    tex = nt.nodes.new('ShaderNodeTexImage'); tex.image = img
    tex.extension = 'REPEAT'
    b = nt.nodes["Principled BSDF"]
    nt.links.new(tex.outputs['Color'], b.inputs['Roughness'])
    return m

PAINT   = rough_tex_mat("PaintTealMetallic", (0.015, 0.20, 0.24), 0.65, 0.34, 1.0)
CREAM   = rough_tex_mat("ScooterMintCream", (0.55, 0.72, 0.62), 0.25, 0.38, 0.8)
CREAM2  = mat("ScooterCreamAccent", (0.92, 0.88, 0.76), 0.1, 0.42, clearcoat=0.6)
GLASS   = mat("TintedGlass", (0.04, 0.07, 0.09), 0.9, 0.08, alpha=0.62)
GLOSSBK = mat("GlossBlackTrim", (0.012, 0.012, 0.014), 0.4, 0.28)
MATTEBK = mat("DarkMattePlastic", (0.03, 0.03, 0.035), 0.0, 0.82)
CHROME  = mat("Chrome", (0.85, 0.87, 0.88), 1.0, 0.14)
ALLOY   = mat("MachinedAlloy", (0.62, 0.64, 0.66), 1.0, 0.32)
DARKMET = mat("DarkMetal", (0.10, 0.10, 0.11), 0.9, 0.45)
TIRE    = mat("TireRubber", (0.015, 0.015, 0.016), 0.0, 0.94)
BRAKE   = mat("BrakeDisc", (0.45, 0.46, 0.47), 1.0, 0.38)
CALIPER = mat("BrakeCaliper", (0.32, 0.035, 0.025), 0.2, 0.5)
LENS    = mat("HeadlampLens", (0.75, 0.85, 0.92), 0.2, 0.12, alpha=0.55)
LED     = mat("LEDClear", (0.9, 0.95, 1.0), 0.0, 0.3,
              emissive=(0.85, 0.92, 1.0), ei=2.4)
LEDRED  = mat("LEDRed", (0.45, 0.02, 0.03), 0.1, 0.3,
              emissive=(0.9, 0.05, 0.06), ei=1.6)
AMBER   = mat("AmberGlass", (0.85, 0.42, 0.05), 0.1, 0.3,
              emissive=(0.9, 0.45, 0.05), ei=0.7)
PLATE   = mat("LicensePlate", (0.92, 0.93, 0.94), 0.1, 0.5)
INTDARK = mat("InteriorDarkGray", (0.05, 0.05, 0.06), 0.0, 0.9)
FABRIC  = mat("SeatFabric", (0.09, 0.10, 0.13), 0.0, 0.96)
SCREEN  = mat("CenterScreen", (0.02, 0.05, 0.09), 0.2, 0.25,
              emissive=(0.10, 0.35, 0.55), ei=1.1)
VINYL   = mat("TanVinyl", (0.42, 0.26, 0.14), 0.0, 0.72)
MIRROR  = mat("MirrorGlass", (0.80, 0.86, 0.90), 1.0, 0.05)
CREASE  = mat("PanelCrease", (0.01, 0.03, 0.035), 0.3, 0.6)

# ---------- geometry helpers (game coords) ----------
def finish(o, material, smooth=True):
    if material:
        o.data.materials.append(material)
    if smooth:
        for p in o.data.polygons:
            p.use_smooth = True
    return o

def mesh_obj(name, verts, faces, material, uvs=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([P(*v) for v in verts], [], faces)
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    if uvs:
        uv = me.uv_layers.new(name="UVMap")
        for loop in me.loops:
            uv.data[loop.index].uv = uvs[loop.vertex_index]
    return finish(o, material)

def rbox(name, c, size, r, material, rot=(0, 0, 0)):
    """Rounded box; c/size in game (x,u,f), rot = (pitch about x,
    roll about f, yaw about u) degrees, game sense."""
    bpy.ops.mesh.primitive_cube_add(location=P(*c))
    o = bpy.context.object; o.name = name
    o.dimensions = (size[0], size[2], size[1])
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    if r > 0:
        bev = o.modifiers.new("bev", 'BEVEL')
        bev.width = min(r, min(size) * 0.49); bev.segments = 3
    o.rotation_euler = (math.radians(rot[0]), math.radians(rot[1]),
                        math.radians(rot[2]))
    return finish(o, material)

def cyl(name, c, radius, depth, axis, material, verts=28, r2=None):
    bpy.ops.mesh.primitive_cone_add(
        vertices=verts, radius1=radius,
        radius2=radius if r2 is None else r2, depth=depth,
        location=P(*c))
    o = bpy.context.object; o.name = name
    if axis == 'x':
        o.rotation_euler = (0, math.radians(90), 0)
    elif axis == 'f':
        o.rotation_euler = (math.radians(90), 0, 0)
    return finish(o, material)

def cyl_between(name, p1, p2, radius, material, verts=14):
    a, b = Vector(P(*p1)), Vector(P(*p2))
    d = b - a
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=verts, radius=radius, depth=d.length,
        location=(a + b) / 2)
    o = bpy.context.object; o.name = name
    o.rotation_mode = 'QUATERNION'
    o.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(
        d.normalized())
    return finish(o, material)

def ball(name, c, scale, material):
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=32, ring_count=20, location=P(*c))
    o = bpy.context.object; o.name = name
    o.scale = (scale[0], scale[2], scale[1])
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(o, material)

def torus(name, c, major, minor, axis, material, arc=360):
    bpy.ops.mesh.primitive_torus_add(
        major_segments=40, minor_segments=12, major_radius=major,
        minor_radius=minor, abso_major_rad=1.0, abso_minor_rad=0.25,
        location=P(*c))
    o = bpy.context.object; o.name = name
    if arc < 360:
        # trim: delete verts past arc in local XY
        me = o.data
        keep = []
        for v in me.vertices:
            ang = math.degrees(math.atan2(v.co.y, v.co.x)) % 360
            keep.append(80 <= ang <= 80 + arc)
        import bmesh
        bm = bmesh.new(); bm.from_mesh(me)
        bm.verts.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[v for v, k in zip(bm.verts, keep)
                                   if not k], context='VERTS')
        bm.to_mesh(me); bm.free()
    if axis == 'x':      # ring in u-f plane (wheel / arch)
        o.rotation_euler = (0, math.radians(90), 0)
    elif axis == 'f':    # ring facing front
        o.rotation_euler = (math.radians(90), 0, 0)
    return finish(o, material)

def tube(name, points, radius, material, bevel_res=3):
    cu = bpy.data.curves.new(name, 'CURVE')
    cu.dimensions = '3D'; cu.bevel_depth = radius
    cu.bevel_resolution = bevel_res
    sp = cu.splines.new('BEZIER')
    sp.bezier_points.add(len(points) - 1)
    for bp, p in zip(sp.bezier_points, points):
        bp.co = P(*p); bp.handle_left_type = 'AUTO'
        bp.handle_right_type = 'AUTO'
    o = bpy.data.objects.new(name, cu)
    bpy.context.collection.objects.link(o)
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    bpy.ops.object.convert(target='MESH')
    o = bpy.context.object; o.name = name
    o.select_set(False)
    return finish(o, material)

def loft(name, sections, material, cap=True):
    """sections: [(f, [(x,u),...] ring CCW seen from front)]"""
    verts, faces, uvs = [], [], []
    rings = []
    for si, (f, ring) in enumerate(sections):
        rings.append(len(verts))
        for ri, (x, u) in enumerate(ring):
            verts.append((x, u, f))
            uvs.append((ri / max(1, len(ring) - 1) * 3, f * 0.4))
    n = len(sections[0][1])
    for si in range(len(sections) - 1):
        a, b = rings[si], rings[si + 1]
        for ri in range(n):
            rj = (ri + 1) % n
            faces.append((a + ri, a + rj, b + rj, b + ri))
    if cap:
        for si, flip in ((0, True), (len(sections) - 1, False)):
            f, ring = sections[si]
            cx = sum(p[0] for p in ring) / n
            cu = sum(p[1] for p in ring) / n
            ci = len(verts); verts.append((cx, cu, f)); uvs.append((0.5, 0.5))
            a = rings[si]
            for ri in range(n):
                rj = (ri + 1) % n
                faces.append((ci, a + ri, a + rj) if flip
                             else (ci, a + rj, a + ri))
    return mesh_obj(name, verts, faces, material, uvs)

def half_ring(hw, top, bot, shoulder_drop=0.22):
    """Full ring from half profile (top centre -> bottom centre)."""
    half = [(0.0, top), (hw * 0.52, top - 0.012),
            (hw * 0.86, top - 0.07), (hw, top - shoulder_drop),
            (hw, max(bot + 0.18, top - 0.52)),
            (hw * 0.97, bot + 0.10), (hw * 0.86, bot + 0.02),
            (hw * 0.48, bot), (0.0, bot)]
    ring = half + [(-x, u) for x, u in reversed(half[1:-1])]
    return ring

def join_objs(objs, name, origin_game):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    o = bpy.context.object; o.name = name
    # move origin to axle/anchor, keep geometry in place
    bpy.context.scene.cursor.location = P(*origin_game)
    bpy.ops.object.origin_set(type='ORIGIN_CURSOR')
    o.select_set(False)
    return o

# ---------- wheel (shared) ----------
def lathe_x(name, cx, cu, cf, prof, material, seg=48):
    """prof: [(x_offset, radius)] revolved about the x axle."""
    verts, faces = [], []
    for si in range(seg):
        a = si / seg * math.tau
        for xo, rr in prof:
            verts.append((cx + xo, cu + math.sin(a) * rr,
                          cf + math.cos(a) * rr))
    np_ = len(prof)
    for si in range(seg):
        sj = (si + 1) % seg
        for pi in range(np_ - 1):
            faces.append((si * np_ + pi, si * np_ + pi + 1,
                          sj * np_ + pi + 1, sj * np_ + pi))
    return mesh_obj(name, verts, faces, material)

def build_wheel(name, cx, cu, cf, radius, width, spokes=5,
                disc=True, tread_n=26):
    """v0.10.83: open barrel + recessed twin spokes + visible
    brake disc/caliper + sidewall ring grooves + chevron tread.
    Same node name / axle / radius / width contract as v0.10.48."""
    parts = []
    w = width
    # tire lathe: bead, rim-protector bulge, two sidewall ring
    # grooves per side, shoulder, tread crown with centre groove
    prof = [(-0.50, 0.60), (-0.515, 0.68), (-0.50, 0.74),
            (-0.512, 0.795), (-0.498, 0.85), (-0.505, 0.905),
            (-0.47, 0.955), (-0.34, 0.992), (-0.16, 1.0),
            (-0.045, 0.988), (0.045, 0.988), (0.16, 1.0),
            (0.34, 0.992), (0.47, 0.955), (0.505, 0.905),
            (0.498, 0.85), (0.512, 0.795), (0.50, 0.74),
            (0.515, 0.68), (0.50, 0.60)]
    parts.append(lathe_x(name + "_tire", cx, cu, cf,
                         [(xo * w, rr * radius) for xo, rr in prof],
                         TIRE, seg=48))
    # chevron tread blocks: two shoulder rows, centre groove open
    for i in range(tread_n):
        a = i / tread_n * math.tau
        for sgn in (-1, 1):
            parts.append(rbox(name + f"_tread{i}_{sgn}",
                (cx + sgn * w * 0.215,
                 cu + math.sin(a) * radius * 0.992,
                 cf + math.cos(a) * radius * 0.992),
                (w * 0.37, radius * 0.05, radius * 0.15),
                0.004, TIRE,
                rot=(90 - math.degrees(a), 0, sgn * 16)))
    # open rim barrel: closed-loop tube profile (outer wall, lip
    # step, inner wall) so spoke windows show depth, not a cap
    barrel = [(-0.36, 0.60), (0.30, 0.60), (0.37, 0.615),
              (0.37, 0.575), (0.28, 0.555), (-0.30, 0.555),
              (-0.36, 0.575), (-0.36, 0.60)]
    parts.append(lathe_x(name + "_rim", cx, cu, cf,
                         [(xo * w, rr * radius) for xo, rr in barrel],
                         DARKMET, seg=48))
    faces = [1 if cx >= 0 else -1] if cx != 0 else [-1, 1]
    if disc:
        # brake disc behind the spoke plane + red caliper
        parts.append(cyl(name + "_disc", (cx, cu, cf),
                         radius * 0.46, 0.022, 'x', BRAKE, verts=40))
        parts.append(cyl(name + "_disc_hat", (cx, cu, cf),
                         radius * 0.24, 0.034, 'x', DARKMET, verts=32))
        ca = math.radians(125)
        parts.append(rbox(name + "_caliper",
            (cx, cu + math.sin(ca) * radius * 0.40,
             cf + math.cos(ca) * radius * 0.40),
            (w * 0.34, radius * 0.36, radius * 0.20),
            radius * 0.05, CALIPER,
            rot=(90 - math.degrees(ca), 0, 0)))
    for side in faces:
        # polished lip ring at the outer edge
        parts.append(torus(name + f"_lip{side}",
            (cx + side * w * 0.375, cu, cf),
            radius * 0.605, radius * 0.032, 'x', ALLOY))
        # recessed twin spokes: outer face at 0.30w, lip at 0.375w
        for i in range(spokes):
            for off in (-0.115, 0.115):
                a = i / spokes * math.tau + 0.3 + off
                parts.append(rbox(name + f"_spoke{side}_{i}_{off}",
                    (cx + side * w * 0.20,
                     cu + math.sin(a) * radius * 0.335,
                     cf + math.cos(a) * radius * 0.335),
                    (w * 0.20, radius * 0.60, radius * 0.105),
                    radius * 0.04, ALLOY,
                    rot=(90 - math.degrees(a), 0, 0)))
        # hub + centre cap + lug nuts, all recessed behind lip
        parts.append(cyl(name + f"_hub{side}",
            (cx + side * w * 0.20, cu, cf),
            radius * 0.17, w * 0.22, 'x', ALLOY, verts=32))
        parts.append(cyl(name + f"_cap{side}",
            (cx + side * w * 0.315, cu, cf),
            radius * 0.085, 0.016, 'x', GLOSSBK, verts=24))
        for i in range(5):
            a = i / 5 * math.tau + 0.3
            parts.append(cyl(name + f"_lug{side}_{i}",
                (cx + side * w * 0.315,
                 cu + math.sin(a) * radius * 0.125,
                 cf + math.cos(a) * radius * 0.125),
                radius * 0.032, 0.02, 'x', DARKMET, verts=6))
        # valve stem
        va = math.radians(210)
        parts.append(cyl_between(name + f"_valve{side}",
            (cx + side * w * 0.30,
             cu + math.sin(va) * radius * 0.52,
             cf + math.cos(va) * radius * 0.52),
            (cx + side * w * 0.40,
             cu + math.sin(va) * radius * 0.55,
             cf + math.cos(va) * radius * 0.55),
            radius * 0.022, MATTEBK, verts=8))
    return join_objs(parts, name, (cx, cu, cf))

# ============================================================
# CAR — compact hatchback, deep teal metallic
# ============================================================
def build_car():
    # body loft with wheel-arch cutouts in the side profile
    stations = [  # f, halfW, topU
        (2.18, 0.60, 0.76), (2.10, 0.80, 0.82), (1.95, 0.88, 0.87),
        (1.72, 0.90, 0.90), (1.35, 0.905, 0.93), (0.95, 0.90, 0.96),
        (0.45, 0.895, 0.97), (-0.10, 0.89, 0.97), (-0.70, 0.90, 0.98),
        (-1.27, 0.905, 0.99), (-1.70, 0.89, 1.01), (-2.02, 0.86, 1.03),
        (-2.15, 0.78, 1.00), (-2.18, 0.62, 0.94)]
    def interp(f):
        for i in range(len(stations) - 1):
            f1, f2 = stations[i][0], sections_f[i + 1]
            if f2 <= f <= f1:
                t = (f - f2) / (f1 - f2)
                return (stations[i + 1][1] + t * (stations[i][1] - stations[i + 1][1]),
                        stations[i + 1][2] + t * (stations[i][2] - stations[i + 1][2]))
        return stations[-1][1], stations[-1][2]
    sections_f = [s[0] for s in stations]
    fs = []
    f = 2.18
    while f > -2.18:
        fs.append(round(f, 3)); f -= 0.09
    fs.append(-2.18)
    sections = []
    for f in fs:
        hw, top = interp(f)
        ring = half_ring(hw, top, 0.11)
        # raise outer-lower points over wheel arches
        new = []
        for (x, u) in ring:
            if abs(x) > hw * 0.72:
                for wf in (1.35, -1.27):
                    d = abs(f - wf)
                    if d < 0.44:
                        arch = 0.33 + math.sqrt(max(0.0, 0.44**2 - d**2))
                        u = max(u, min(arch, top - 0.24))
            new.append((x, u))
        sections.append((f, new))
    loft("BodyLower", sections, PAINT)
    # dark arch inners + lips
    for i, (sx, wf) in enumerate([(-1, 1.35), (1, 1.35),
                                  (-1, -1.27), (1, -1.27)]):
        # v0.10.83: tub cap must sit BEHIND the wheel inner face
        # (|x|=0.665); the old centre/depth put the cap at |x|=0.91
        # in front of the tyre, hiding the whole wheel as a black
        # disc. Cap now at |x|=0.63, dark backdrop for spoke windows.
        cyl(f"ArchInner{i}", (sx * 0.38, 0.36, wf), 0.42, 0.50,
            'x', MATTEBK)
        torus(f"ArchLip{i}", (sx * 0.895, 0.33, wf), 0.415, 0.032,
              'x', GLOSSBK, arc=200)
    # cabin glass loft
    cab = [(0.98, 0.50, 1.00), (0.72, 0.66, 1.22), (0.38, 0.75, 1.38),
           (-0.05, 0.785, 1.435), (-0.65, 0.785, 1.44),
           (-1.15, 0.75, 1.39), (-1.50, 0.68, 1.24), (-1.78, 0.56, 1.05)]
    loft("CabinGlass",
         [(f, half_ring(hw, top, 0.93, 0.16)) for f, hw, top in cab],
         GLASS)
    # roof + sunroof
    ball("RoofPanel", (0, 1.40, -0.38), (0.66, 0.07, 1.02), PAINT)
    rbox("Sunroof", (0, 1.462, -0.28), (0.72, 0.025, 0.95), 0.01, GLOSSBK)
    # pillars + window trim
    for s, sn in ((-1, 'L'), (1, 'R')):
        cyl_between(f"APillar{sn}", (s * 0.70, 0.97, 0.82),
                    (s * 0.60, 1.40, 0.30), 0.045, PAINT)
        rbox(f"BPillar{sn}", (s * 0.785, 1.19, -0.32),
             (0.035, 0.46, 0.09), 0.01, GLOSSBK)
        cyl_between(f"CPillar{sn}", (s * 0.76, 0.97, -1.28),
                    (s * 0.60, 1.38, -1.02), 0.075, PAINT)
        rbox(f"SillTrim{sn}", (s * 0.80, 0.955, -0.30),
             (0.03, 0.035, 1.95), 0.01, CHROME)
        # door seams / creases / handles / skirt
        for j, sf in enumerate((0.72, -0.30, -1.18)):
            rbox(f"Seam{sn}{j}", (s * 0.902, 0.64, sf),
                 (0.012, 0.62, 0.016), 0.004, CREASE)
        rbox(f"ShoulderLine{sn}", (s * 0.905, 0.845, -0.10),
             (0.014, 0.028, 2.5), 0.006, CREASE)
        rbox(f"SideSkirt{sn}", (s * 0.865, 0.165, 0.02),
             (0.07, 0.13, 1.72), 0.03, GLOSSBK)
        for j, hf in enumerate((0.05, -0.88)):
            rbox(f"DoorHandle{sn}{j}", (s * 0.905, 0.90, hf),
                 (0.025, 0.035, 0.17), 0.012, GLOSSBK)
        # mirrors
        cyl_between(f"MirrorStalk{sn}", (s * 0.84, 1.00, 0.74),
                    (s * 0.94, 1.05, 0.74), 0.022, GLOSSBK)
        rbox(f"Mirror{sn}", (s * 0.97, 1.07, 0.74),
             (0.07, 0.13, 0.21), 0.03, PAINT)
        rbox(f"MirrorGlass{sn}", (s * 0.97, 1.07, 0.63),
             (0.055, 0.105, 0.012), 0.008, MIRROR)
    # front face
    rbox("Grille", (0, 0.68, 2.12), (0.92, 0.20, 0.10), 0.04, GLOSSBK)
    for i in range(3):
        rbox(f"GrilleSlat{i}", (0, 0.625 + i * 0.055, 2.175),
             (0.84, 0.018, 0.02), 0.006, CHROME)
    cyl("FrontEmblem", (0, 0.68, 2.185), 0.055, 0.03, 'f', CHROME)
    cyl("FrontEmblemCore", (0, 0.68, 2.20), 0.034, 0.02, 'f', PAINT)
    rbox("LowerIntake", (0, 0.34, 2.10), (1.15, 0.20, 0.10), 0.04, MATTEBK)
    for i in range(3):
        rbox(f"IntakeSlat{i}", (0, 0.285 + i * 0.055, 2.155),
             (1.05, 0.016, 0.018), 0.005, DARKMET)
    for s, sn in ((-1, 'L'), (1, 'R')):
        rbox(f"SideIntake{sn}", (s * 0.74, 0.38, 2.04),
             (0.20, 0.26, 0.12), 0.04, MATTEBK, rot=(0, 0, s * -8))
        rbox(f"Headlight{sn}", (s * 0.60, 0.71, 2.02),
             (0.42, 0.15, 0.30), 0.05, GLOSSBK, rot=(0, 0, s * -10))
        rbox(f"HeadlightLens{sn}", (s * 0.60, 0.71, 2.16),
             (0.40, 0.13, 0.03), 0.012, LENS, rot=(0, 0, s * -10))
        rbox(f"DRL{sn}", (s * 0.60, 0.755, 2.17),
             (0.36, 0.028, 0.02), 0.008, LED, rot=(0, 0, s * -10))
        for j, dx in enumerate((-0.12, 0.0, 0.12)):
            cyl(f"Projector{sn}{j}", (s * 0.60 + dx, 0.685, 2.15),
                0.042, 0.05, 'f', CHROME)
            cyl(f"ProjectorLens{sn}{j}", (s * 0.60 + dx, 0.685, 2.18),
                0.030, 0.02, 'f', LED)
        rbox(f"FogLamp{sn}", (s * 0.74, 0.38, 2.11),
             (0.10, 0.07, 0.03), 0.015, LED)
    rbox("FrontPlate", (0, 0.50, 2.17), (0.44, 0.13, 0.015), 0.008, PLATE)
    rbox("FrontPlateStripe", (0, 0.50, 2.182), (0.36, 0.05, 0.006),
         0.003, DARKMET)
    # rear face
    rbox("TaillightBar", (0, 0.94, -2.14), (1.30, 0.07, 0.05),
         0.02, LEDRED)
    for s, sn in ((-1, 'L'), (1, 'R')):
        rbox(f"Taillight{sn}", (s * 0.62, 0.93, -2.10),
             (0.34, 0.14, 0.16), 0.04, GLOSSBK, rot=(0, 0, s * 8))
        rbox(f"Reflector{sn}", (s * 0.68, 0.46, -2.13),
             (0.16, 0.045, 0.03), 0.01, LEDRED)
        cyl(f"Exhaust{sn}", (s * 0.56, 0.26, -2.14), 0.052, 0.16,
            'f', CHROME)
        cyl(f"ExhaustInner{sn}", (s * 0.56, 0.26, -2.21), 0.040, 0.03,
            'f', MATTEBK)
    rbox("RearDiffuser", (0, 0.27, -2.08), (1.05, 0.16, 0.14),
         0.03, MATTEBK)
    for i in range(5):
        rbox(f"DiffuserFin{i}", (-0.36 + i * 0.18, 0.24, -2.14),
             (0.025, 0.13, 0.10), 0.008, GLOSSBK)
    rbox("RearPlate", (0, 0.70, -2.16), (0.44, 0.13, 0.015), 0.008, PLATE)
    cyl("RearEmblem", (0, 0.86, -2.17), 0.045, 0.025, 'f', CHROME)
    cyl_between("RearWiper", (-0.28, 1.10, -1.84), (0.10, 1.16, -1.76),
                0.012, MATTEBK)
    rbox("RearSpoiler", (0, 1.36, -1.52), (1.02, 0.035, 0.26),
         0.012, PAINT, rot=(-8, 0, 0))
    for s, sn in ((-1, 'L'), (1, 'R')):
        rbox(f"SpoilerEnd{sn}", (s * 0.50, 1.345, -1.50),
             (0.02, 0.09, 0.24), 0.008, GLOSSBK, rot=(-8, 0, 0))
    ball("SharkFin", (0, 1.47, -1.02), (0.035, 0.055, 0.11), PAINT)
    # interior
    rbox("InteriorTub", (0, 0.58, -0.25), (1.42, 0.30, 2.5), 0.06, INTDARK)
    rbox("Dashboard", (0, 0.92, 0.82), (1.36, 0.20, 0.34), 0.06, INTDARK)
    rbox("CenterScreen", (0.05, 1.04, 0.72), (0.34, 0.21, 0.03),
         0.01, SCREEN, rot=(-12, 0, 0))
    rbox("CenterConsole", (0, 0.70, 0.28), (0.30, 0.24, 0.85), 0.05, INTDARK)
    cyl_between("SteeringColumn", (-0.38, 0.92, 0.78),
                (-0.38, 0.97, 0.66), 0.035, INTDARK)
    sw_parts = [torus("SW_rim", (-0.38, 0.985, 0.65), 0.185, 0.021,
                      'f', INTDARK)]
    for i, ang in enumerate((90, 210, 330)):
        a = math.radians(ang)
        sw_parts.append(cyl_between(f"SW_spoke{i}",
            (-0.38, 0.985, 0.65),
            (-0.38 + math.cos(a) * 0.17, 0.985 + math.sin(a) * 0.17, 0.65),
            0.018, DARKMET))
    sw_parts.append(cyl("SW_hub", (-0.38, 0.985, 0.65), 0.055, 0.05,
                        'f', INTDARK))
    sw = join_objs(sw_parts, "SteeringWheel", (-0.38, 0.985, 0.65))
    sw.rotation_euler = (math.radians(-18), 0, 0)
    for s, sn in ((-1, 'L'), (1, 'R')):
        rbox(f"SeatBase{sn}", (s * 0.38, 0.64, 0.0),
             (0.52, 0.16, 0.52), 0.06, FABRIC)
        rbox(f"SeatBack{sn}", (s * 0.38, 0.97, -0.32),
             (0.52, 0.68, 0.15), 0.06, FABRIC, rot=(-10, 0, 0))
        rbox(f"Headrest{sn}", (s * 0.38, 1.32, -0.42),
             (0.26, 0.17, 0.11), 0.04, FABRIC, rot=(-10, 0, 0))
        rbox(f"SeatStripe{sn}", (s * 0.38, 0.97, -0.235),
             (0.10, 0.60, 0.02), 0.008, PAINT, rot=(-10, 0, 0))
    rbox("RearBenchBase", (0, 0.64, -0.95), (1.25, 0.16, 0.48), 0.06, FABRIC)
    rbox("RearBenchBack", (0, 0.95, -1.24), (1.25, 0.62, 0.15),
         0.06, FABRIC, rot=(-12, 0, 0))
    # wheels (contract positions)
    build_wheel("wheel_FL", -0.78, 0.33, 1.35, 0.33, 0.23)
    build_wheel("wheel_FR", 0.78, 0.33, 1.35, 0.33, 0.23)
    build_wheel("wheel_RL", -0.78, 0.33, -1.27, 0.33, 0.23)
    build_wheel("wheel_RR", 0.78, 0.33, -1.27, 0.33, 0.23)

# ============================================================
# BIKE — retro scooter, mint + cream, tan seat
# ============================================================
def ellipse_ring(hw, ht, cu, cf, n=18):
    return [(math.cos(i / n * math.tau) * hw,
             cu - math.sin(i / n * math.tau) * ht) for i in range(n)]

def build_bike():
    # leg shield: loft along f, tall ellipse sections
    shield = [(0.74, 0.10, 0.30, 0.52), (0.68, 0.21, 0.34, 0.55),
              (0.58, 0.24, 0.36, 0.56), (0.46, 0.22, 0.34, 0.54),
              (0.36, 0.17, 0.30, 0.50)]
    loft("leg_shield",
         [(f, ellipse_ring(hw, ht, cu, f)) for f, hw, ht, cu in shield],
         CREAM)
    rbox("horn_cover", (0, 0.62, 0.70), (0.13, 0.30, 0.06), 0.025, CREAM2)
    cyl("badge", (0, 0.86, 0.71), 0.035, 0.02, 'f', CHROME)
    for s in (-1, 1):
        ball(f"front_indicator_{s}", (s * 0.20, 0.66, 0.62),
             (0.045, 0.04, 0.05), AMBER)
    # floorboard + tunnel
    rbox("floorboard", (0, 0.27, 0.10), (0.40, 0.06, 0.62), 0.025, CREAM)
    for i in range(6):
        rbox(f"floor_strip_{i}", (0, 0.305, 0.32 - i * 0.09),
             (0.34, 0.012, 0.035), 0.005, MATTEBK)
    rbox("center_tunnel", (0, 0.37, -0.02), (0.20, 0.16, 0.55), 0.05, CREAM)
    # rear body loft
    rear = [(0.05, 0.16, 0.20, 0.48), (-0.25, 0.23, 0.26, 0.50),
            (-0.55, 0.25, 0.27, 0.50), (-0.80, 0.21, 0.24, 0.48),
            (-0.92, 0.12, 0.17, 0.46)]
    loft("rear_body",
         [(f, ellipse_ring(hw, ht, cu, f)) for f, hw, ht, cu in rear],
         CREAM)
    for s in (-1, 1):
        ball(f"side_cowl_{s}", (s * 0.20, 0.50, -0.58),
             (0.09, 0.17, 0.30), CREAM2)
        rbox(f"cowl_trim_{s}", (s * 0.275, 0.52, -0.58),
             (0.015, 0.03, 0.42), 0.006, CHROME)
    # seat: sculpted two-up
    seat = rbox("seat", (0, 0.80, -0.38), (0.36, 0.15, 0.78), 0.07, VINYL)
    rbox("seat_step", (0, 0.855, -0.62), (0.34, 0.09, 0.34), 0.04, VINYL)
    tube("seat_piping", [(-0.17, 0.845, -0.02), (-0.185, 0.845, -0.38),
                         (-0.17, 0.845, -0.74), (0.17, 0.845, -0.74),
                         (0.185, 0.845, -0.38), (0.17, 0.845, -0.02)],
         0.008, CREAM2)
    # grab rail
    tube("grab_rail", [(-0.15, 0.80, -0.72), (-0.16, 0.84, -0.86),
                       (0, 0.85, -0.90), (0.16, 0.84, -0.86),
                       (0.15, 0.80, -0.72)], 0.016, CHROME)
    # rear fender + tail
    torus("rear_fender", (0, 0.24, -0.60), 0.30, 0.055, 'x', CREAM, arc=150)
    rbox("tail_light_housing", (0, 0.70, -0.88), (0.13, 0.11, 0.06),
         0.02, CHROME)
    rbox("tail_light", (0, 0.70, -0.915), (0.10, 0.08, 0.03), 0.012, LEDRED)
    for s in (-1, 1):
        ball(f"rear_indicator_{s}", (s * 0.15, 0.62, -0.86),
             (0.04, 0.035, 0.045), AMBER)
    rbox("license_plate", (0, 0.50, -0.91), (0.20, 0.14, 0.012),
         0.006, PLATE, rot=(10, 0, 0))
    # engine / exhaust / shock / stand
    rbox("engine_case", (0.10, 0.27, -0.58), (0.22, 0.26, 0.42), 0.06, DARKMET)
    cyl("engine_cover", (0.22, 0.25, -0.60), 0.11, 0.05, 'x', ALLOY)
    tube("exhaust_pipe", [(0.10, 0.20, -0.30), (0.16, 0.16, -0.45),
                          (0.18, 0.18, -0.58)], 0.028, CHROME)
    cyl("muffler", (0.19, 0.20, -0.72), 0.05, 0.34, 'f', CHROME, r2=0.065)
    rbox("muffler_shield", (0.255, 0.22, -0.72), (0.02, 0.09, 0.30),
         0.008, DARKMET)
    cyl("muffler_tip", (0.19, 0.20, -0.90), 0.032, 0.04, 'f', MATTEBK)
    cyl_between("rear_shock", (-0.16, 0.62, -0.50), (-0.16, 0.30, -0.62),
                0.026, DARKMET)
    helix = []
    for i in range(41):
        t = i / 40
        a = t * math.tau * 6
        helix.append((-0.16 + math.cos(a) * 0.042,
                      0.60 - t * 0.28,
                      -0.515 - t * 0.095 + math.sin(a) * 0.042))
    tube("rear_spring", helix, 0.009, CHROME, bevel_res=2)
    rbox("rear_swingarm", (-0.09, 0.27, -0.46), (0.05, 0.09, 0.36),
         0.02, DARKMET)
    cyl_between("kick_lever", (0.20, 0.30, -0.52), (0.26, 0.38, -0.64),
                0.014, CHROME)
    for s in (-1, 1):
        cyl_between(f"stand_leg_{s}", (s * 0.10, 0.24, -0.32),
                    (s * 0.15, 0.02, -0.44), 0.014, DARKMET)
        rbox(f"stand_foot_{s}", (s * 0.15, 0.012, -0.44),
             (0.07, 0.02, 0.09), 0.008, DARKMET)
    cyl_between("stand_crossbar", (-0.15, 0.03, -0.43),
                (0.15, 0.03, -0.43), 0.012, DARKMET)
    # wheels (contract positions)
    build_wheel("wheel_front", 0, 0.24, 0.60, 0.24, 0.095,
                spokes=5, disc=True, tread_n=20)
    build_wheel("wheel_rear", 0, 0.24, -0.60, 0.24, 0.105,
                spokes=5, disc=False, tread_n=20)
    # ---- handlebar assembly (steers) ----
    asm = bpy.data.objects.new("handlebar_assembly", None)
    bpy.context.collection.objects.link(asm)
    asm.location = P(0, 0.92, 0.52)
    kids = []
    kids.append(cyl_between("steering_column", (0, 0.62, 0.60),
                            (0, 0.98, 0.50), 0.030, DARKMET))
    kids.append(ball("headset_cowl", (0, 1.02, 0.50),
                     (0.11, 0.09, 0.13), CREAM))
    kids.append(cyl("headlight_bucket", (0, 1.03, 0.60), 0.085, 0.10,
                    'f', CHROME))
    kids.append(cyl("headlight_lens", (0, 1.03, 0.655), 0.072, 0.025,
                    'f', LED))
    kids.append(torus("headlight_ring", (0, 1.03, 0.66), 0.078, 0.012,
                      'f', CHROME))
    kids.append(tube("handlebar",
        [(-0.31, 1.09, 0.43), (-0.20, 1.10, 0.46), (0, 1.08, 0.48),
         (0.20, 1.10, 0.46), (0.31, 1.09, 0.43)], 0.014, CHROME))
    for s in (-1, 1):
        kids.append(cyl(f"grip_{s}", (s * 0.31, 1.09, 0.43),
                        0.021, 0.13, 'x', VINYL))
        kids.append(cyl(f"grip_end_{s}", (s * 0.385, 1.09, 0.43),
                        0.024, 0.02, 'x', CHROME))
        kids.append(rbox(f"lever_{s}", (s * 0.285, 1.065, 0.50),
                         (0.10, 0.012, 0.025), 0.005, ALLOY,
                         rot=(0, 0, s * 6)))
        kids.append(rbox(f"switch_{s}", (s * 0.235, 1.09, 0.445),
                         (0.055, 0.045, 0.06), 0.012, MATTEBK))
        kids.append(cyl_between(f"mirror_stalk_{s}",
            (s * 0.24, 1.10, 0.44), (s * 0.31, 1.30, 0.42),
            0.008, CHROME))
        kids.append(ball(f"mirror_back_{s}", (s * 0.315, 1.325, 0.42),
                         (0.055, 0.045, 0.018), CHROME))
        kids.append(ball(f"mirror_glass_{s}", (s * 0.315, 1.325, 0.402),
                         (0.048, 0.038, 0.008), MIRROR))
        kids.append(cyl_between(f"fork_leg_{s}",
            (s * 0.055, 0.78, 0.555), (s * 0.055, 0.24, 0.60),
            0.020, CHROME))
        kids.append(cyl_between(f"fork_shroud_{s}",
            (s * 0.055, 0.78, 0.555), (s * 0.055, 0.52, 0.578),
            0.032, CREAM))
    kids.append(cyl("instrument", (0, 1.125, 0.47), 0.045, 0.035,
                    'f', GLOSSBK))
    kids.append(cyl("instrument_face", (0, 1.135, 0.455), 0.038, 0.012,
                    'f', SCREEN))
    # front fender arc over wheel
    fender = torus("front_fender", (0, 0.24, 0.60), 0.295, 0.052,
                   'x', CREAM, arc=165)
    fender.scale = (1.5, 1, 1)
    kids.append(fender)
    kids.append(ball("fender_crest", (0, 0.545, 0.66),
                     (0.018, 0.035, 0.05), CHROME))
    kids.append(cyl("front_axle", (0, 0.24, 0.60), 0.022, 0.17,
                    'x', DARKMET))
    # parent kids to assembly, keep world transform
    bpy.ops.object.select_all(action='DESELECT')
    for o in kids:
        o.select_set(True)
    asm.select_set(True)
    bpy.context.view_layer.objects.active = asm
    bpy.ops.object.parent_set(type='OBJECT', keep_transform=True)
    bpy.ops.object.select_all(action='DESELECT')

def export_only(objects, path):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objects:
        o.select_set(True)
        for c in o.children_recursive:
            c.select_set(True)
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB',
                              use_selection=True, export_yup=True,
                              export_apply=True)
    print("exported", path, os.path.getsize(path))

build_car()
car_objs = list(bpy.context.scene.objects)
export_only(car_objs, os.path.join(ROOT, "assets", "hatchback-car.glb"))
for o in car_objs:
    bpy.data.objects.remove(o, do_unlink=True)
build_bike()
bike_objs = list(bpy.context.scene.objects)
export_only(bike_objs, os.path.join(ROOT, "assets", "retro-scooter.glb"))
bpy.ops.wm.save_as_mainfile(
    filepath=os.path.join(ROOT, "blender", "vehicles48.blend"))
print("vehicles48 done")
