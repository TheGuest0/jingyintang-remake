#!/usr/bin/env python3
"""v0.10.42 Blender outdoor kit for jingyintang-remake.
User: 「室外場景更真實 面數更高」「用blender捏」
「室外地形、植被、店面細節、街道道具」
Builds terrain / vegetation / facade / street GLBs with bpy
(bevel, subdivision, displacement noise, vertex-colour AO),
renders previews, exports to assets/outdoor/.
Run: blender -b --python outdoor42.py -- [preview|export|all]
"""
import bpy, bmesh, math, os, random, sys
from mathutils import Vector, noise as mnoise

random.seed(42)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "outdoor")
SHOTS = os.path.join(ROOT, "shots")
os.makedirs(OUT, exist_ok=True); os.makedirs(SHOTS, exist_ok=True)
MODE = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "all"

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# ---------- materials (vertex-colour driven) ----------
def vc_mat(name, rough=0.9, metal=0.0, emit=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    vc = m.node_tree.nodes.new("ShaderNodeVertexColor")
    vc.layer_name = "Col"
    m.node_tree.links.new(vc.outputs["Color"], bsdf.inputs["Base Color"])
    if emit:
        bsdf.inputs["Emission Strength"].default_value = emit
        m.node_tree.links.new(vc.outputs["Color"], bsdf.inputs["Emission Color"])
    return m

MAT = {
    "vc":    vc_mat("vc", 0.92),
    "leaf":  vc_mat("leaf", 0.95),
    "metal": vc_mat("metal", 0.45, 0.75),
    "paint": vc_mat("paint", 0.55, 0.1),
    "lamp":  vc_mat("lampLens", 0.4, 0.0, 2.2),
    "glass": vc_mat("glassDark", 0.15, 0.2),
}
MAT["leaf"].surface_render_method = 'DITHERED' if hasattr(MAT["leaf"], "surface_render_method") else MAT["leaf"].blend_method

def srgb(c):
    return tuple(pow(v, 2.2) for v in c) + (1.0,)

def paint(obj, fn):
    """fn(x,y,z,normal)->(r,g,b) srgb 0..1, baked as vertex colour."""
    me = obj.data
    if "Col" not in me.color_attributes:
        me.color_attributes.new(name="Col", type='BYTE_COLOR', domain='POINT')
    attr = me.color_attributes["Col"]
    me.calc_loop_triangles()
    mw = obj.matrix_world
    for i, v in enumerate(me.vertices):
        p = mw @ v.co
        attr.data[i].color = srgb(fn(p.x, p.y, p.z, v.normal))
    return obj

def solid(obj, rgb, jitter=0.05):
    s = random.random() * 100
    def fn(x, y, z, n):
        k = 1.0 + (mnoise.noise(Vector((x*3+s, y*3, z*3))) * jitter)
        ao = 0.82 + 0.18 * min(1.0, max(0.0, z / 1.2)) if z < 1.2 else 1.0
        return tuple(min(1.0, c * k * ao) for c in rgb)
    return paint(obj, fn)

def finish(obj, mat="vc", smooth=True):
    if obj.data.materials:
        obj.data.materials[0] = MAT[mat]
    else:
        obj.data.materials.append(MAT[mat])
    if smooth:
        for p in obj.data.polygons:
            p.use_smooth = True
    return obj

def apply_all(obj):
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    obj.select_set(False)
    return obj

def box(name, loc, dims, rgb, mat="vc", bevel=0.01, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(location=loc, rotation=rot)
    o = bpy.context.active_object; o.name = name
    o.dimensions = dims; apply_all(o)
    if bevel > 0:
        mod = o.modifiers.new("bev", 'BEVEL')
        mod.width = min(bevel, min(dims) * 0.45); mod.segments = 2
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier=mod.name)
    solid(o, rgb); return finish(o, mat, smooth=False)

def cyl(name, loc, r, h, rgb, mat="vc", verts=20, rot=(0, 0, 0), r2=None):
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r,
        radius2=r if r2 is None else r2, depth=h, location=loc, rotation=rot)
    o = bpy.context.active_object; o.name = name; apply_all(o)
    solid(o, rgb); return finish(o, mat)

def blob(name, loc, scale, rgb, mat="leaf", subdiv=3, amp=0.22, seed=0.0, flat=1.0):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdiv, radius=1.0, location=loc)
    o = bpy.context.active_object; o.name = name
    o.scale = scale; apply_all(o)
    for v in o.data.vertices:
        p = v.co
        n = mnoise.fractal(Vector((p.x*1.4+seed, p.y*1.4, p.z*1.4)), 1.0, 2.0, 4)
        d = 1.0 + n * amp
        v.co = Vector((p.x*d, p.y*d, p.z*d*flat))
    def fn(x, y, z, nn):
        k = 0.62 + 0.62 * (mnoise.noise(Vector((x*4+seed, y*4, z*4))) * 0.5 + 0.5)
        up = 0.85 + 0.3 * max(0.0, nn.z)
        return tuple(min(1.0, c*k*up) for c in rgb)
    paint(o, fn); return finish(o, mat)

def tube(name, pts, radii, rgb, mat="vc", sides=10):
    """Tapered tube along points (local coords, origin at 0)."""
    verts, faces = [], []
    pts = [Vector(p) for p in pts]
    for i, p in enumerate(pts):
        if i == 0: t = (pts[1] - pts[0]).normalized()
        elif i == len(pts)-1: t = (pts[-1] - pts[-2]).normalized()
        else: t = (pts[i+1] - pts[i-1]).normalized()
        ref = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
        u = t.cross(ref).normalized(); v = t.cross(u).normalized()
        for j in range(sides):
            a = j / sides * math.tau
            verts.append(tuple(p + (u*math.cos(a) + v*math.sin(a)) * radii[i]))
    for i in range(len(pts)-1):
        for j in range(sides):
            a, b = i*sides+j, i*sides+(j+1) % sides
            faces.append((a, b, b+sides, a+sides))
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
    solid(o, rgb); return finish(o, mat)

def lathe(name, profile, rgb, mat="vc", sides=24):
    """profile: [(r,z),...] revolved around Z."""
    verts, faces = [], []
    for (r, z) in profile:
        for j in range(sides):
            a = j / sides * math.tau
            verts.append((r*math.cos(a), r*math.sin(a), z))
    for i in range(len(profile)-1):
        for j in range(sides):
            a, b = i*sides+j, i*sides+(j+1) % sides
            faces.append((a, b, b+sides, a+sides))
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
    solid(o, rgb); return finish(o, mat)

def strip(name, pts, widths, rgb, mat="leaf", fold=0.35):
    """Bent tapered leaf/frond strip with V-fold cross-section."""
    verts, faces = [], []
    pts = [Vector(p) for p in pts]
    for i, p in enumerate(pts):
        if i == 0: t = (pts[1]-pts[0]).normalized()
        elif i == len(pts)-1: t = (pts[-1]-pts[-2]).normalized()
        else: t = (pts[i+1]-pts[i-1]).normalized()
        side = t.cross(Vector((0, 0, 1)))
        if side.length < 0.01: side = Vector((1, 0, 0))
        side.normalize()
        w = widths[i]
        verts.append(tuple(p - side*w + Vector((0, 0, -w*fold))))
        verts.append(tuple(p))
        verts.append(tuple(p + side*w + Vector((0, 0, -w*fold))))
    for i in range(len(pts)-1):
        for j in range(4):
            a = i*3+j
            faces.append((a, a+1, a+4, a+3))
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
    solid(o, rgb); finish(o, mat)
    o.data.materials[0] = MAT[mat]
    return o

def join_objs(objs, name):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    o = bpy.context.active_object; o.name = name
    o.data.name = name
    return o

def tris(obj):
    obj.data.calc_loop_triangles()
    return len(obj.data.loop_triangles)

# ---------- 1. TERRAIN: sculpted island ----------
# World: island slab x[-17,17] z(game)[-15.5,31]; Blender y = -game z.
# Terrain built in game coords then flipped: we build x, y=-z, z=up.
def sd_rect(x, z, x0, x1, z0, z1):
    dx = max(x0-x, x-x1); dz = max(z0-z, z-z1)
    if dx <= 0 and dz <= 0: return max(dx, dz)
    return math.hypot(max(dx, 0), max(dz, 0))

def terrain_h(x, z):
    warp = mnoise.fractal(Vector((x*0.08, z*0.08, 3.7)), 1.0, 2.0, 3) * 2.2
    sd = sd_rect(x, z, -17, 17, -15.5, 31) + warp * 0.55
    bump = mnoise.fractal(Vector((x*0.55, z*0.55, 9.1)), 1.0, 2.0, 4)
    # side yards / back strip inside slab: grass above grey slab
    yard = (abs(x) > 13.9 and z < 13.6) or z < -14.5
    if sd < -0.6:
        if yard and sd_rect(x, z, -17, 17, -15.5, 31) < -0.3:
            return 0.015 + bump * 0.05
        return -0.09
    if sd < 0.4:   # grass verge
        t = (sd + 0.6) / 1.0
        return (0.02 + bump * 0.07) * (1-t) + (-0.05) * t
    if sd < 2.6:   # sand slope into water (sea at -0.38)
        t = (sd - 0.4) / 2.2
        return -0.05 - 0.55 * (t*t*(3-2*t)) + bump * 0.05 * t
    t = min(1.0, (sd - 2.6) / 4.5)  # seabed
    return -0.60 - 0.95 * t + bump * 0.12

def build_terrain():
    NX, NZ = 100, 132
    X0, X1, Z0, Z1 = -24, 24, -23, 38.5
    verts, faces = [], []
    for j in range(NZ+1):
        for i in range(NX+1):
            x = X0 + (X1-X0) * i / NX
            z = Z0 + (Z1-Z0) * j / NZ
            verts.append((x, -z, terrain_h(x, z)))
    for j in range(NZ):
        for i in range(NX):
            a = j*(NX+1)+i
            faces.append((a, a+1, a+NX+2, a+NX+1))
    me = bpy.data.meshes.new("terrain"); me.from_pydata(verts, [], faces); me.update()
    o = bpy.data.objects.new("terrain", me); scene.collection.objects.link(o)
    def fn(x, y, z, n):
        gz = -y
        nn = mnoise.fractal(Vector((x*0.7, gz*0.7, 5.5)), 1.0, 2.0, 4) * 0.5 + 0.5
        nn2 = mnoise.noise(Vector((x*3.1, gz*3.1, 1.2))) * 0.5 + 0.5
        if z > -0.04:  # grass
            base = (0.15+0.11*nn, 0.33+0.14*nn, 0.11+0.05*nn2)
            dry = max(0.0, nn-0.62) * 1.4
            return (base[0]+dry*0.22, base[1]+dry*0.10, base[2])
        if z > -0.30:  # dry->wet sand
            t = (-0.04-z)/0.26
            return (0.78-0.30*t+0.05*nn2, 0.68-0.27*t+0.04*nn2, 0.50-0.20*t)
        if z > -0.75:  # wet sand / rock patches
            rock = max(0.0, nn-0.55) * 2.0
            sand = (0.46, 0.40, 0.30); rk = (0.34, 0.33, 0.31)
            return tuple(sand[k]*(1-rock)+rk[k]*rock for k in range(3))
        return (0.16+0.05*nn, 0.23+0.05*nn, 0.20)  # seabed
    paint(o, fn); finish(o, "vc")
    return o

def build_rock(name, seed, scale=(1, 1, 0.75)):
    o = blob(name, (0, 0, 0.18), scale, (0.42, 0.40, 0.37),
             mat="vc", subdiv=3, amp=0.42, seed=seed, flat=0.8)
    def fn(x, y, z, n):
        nn = mnoise.fractal(Vector((x*2.6+seed, y*2.6, z*2.6)), 1.0, 2.0, 4)*0.5+0.5
        wet = max(0.0, 0.25-z) * 1.6
        base = (0.30+0.24*nn, 0.29+0.22*nn, 0.27+0.19*nn)
        algae = max(0.0, nn-0.6) * max(0.0, 0.3-z) * 2.2
        return (base[0]*(1-wet*0.45), base[1]*(1-wet*0.4)+algae*0.10,
                base[2]*(1-wet*0.35))
    paint(o, fn)
    return o

# ---------- 2. VEGETATION ----------
BARK = (0.32, 0.23, 0.16)
def build_tree(name, seed, lean=0.12, canopy_rgb=(0.20, 0.42, 0.16), h=4.6):
    random.seed(seed)
    parts = []
    top = Vector((lean*h*0.4, 0, h*0.62))
    trunk_pts = [(0, 0, -0.1), (lean*0.4, 0.05, h*0.3),
                 (lean*0.9, -0.04, h*0.5), tuple(top)]
    parts.append(tube(name+"_trunk", trunk_pts, [0.27, 0.20, 0.14, 0.08], BARK, sides=14))
    # root flare
    for k in range(5):
        a = k/5*math.tau + seed
        parts.append(tube(name+"_root",
            [(0, 0, 0.28), (math.cos(a)*0.34, math.sin(a)*0.34, 0.02)],
            [0.09, 0.035], BARK, sides=7))
    centers = []
    for k in range(6):
        a = k/6*math.tau + random.uniform(-0.3, 0.3)
        r = random.uniform(0.9, 1.5)
        end = top + Vector((math.cos(a)*r, math.sin(a)*r, random.uniform(0.5, 1.25)))
        mid = top + Vector((math.cos(a)*r*0.45, math.sin(a)*r*0.45, 0.35))
        parts.append(tube(name+"_branch", [tuple(top), tuple(mid), tuple(end)],
                          [0.06, 0.04, 0.02], BARK, sides=8))
        centers.append(end)
    centers.append(top + Vector((0, 0, 1.35)))
    for i, c in enumerate(centers):
        s = random.uniform(0.85, 1.25)
        parts.append(blob(name+"_canopy", tuple(c), (s, s*0.92, s*0.78),
                          canopy_rgb, subdiv=3, amp=0.42, seed=seed+i*3.1))
        # satellite puffs for silhouette breakup
        for j in range(2):
            off = Vector((random.uniform(-1, 1), random.uniform(-1, 1),
                          random.uniform(-0.4, 0.6))) * s * 0.85
            ss = s * random.uniform(0.34, 0.55)
            parts.append(blob(name+"_puff", tuple(c+off), (ss, ss, ss*0.8),
                              canopy_rgb, subdiv=3, amp=0.34, seed=seed+i+j*7.7))
    return join_objs(parts, name)

def build_palm(name, seed):
    random.seed(seed)
    parts = []
    pts = [(0, 0, -0.1), (0.22, 0, 1.6), (0.55, 0.05, 3.2), (0.95, 0.1, 4.7)]
    parts.append(tube(name+"_trunk", pts, [0.17, 0.14, 0.115, 0.09],
                      (0.45, 0.36, 0.26), sides=12))
    crown = Vector(pts[-1]) + Vector((0.08, 0, 0.12))
    for k in range(19):
        a = k/15*math.tau + random.uniform(-0.12, 0.12)
        L = random.uniform(1.9, 2.5)
        droop = random.uniform(0.75, 1.25)
        fpts, fw = [], []
        for s in range(7):
            t = s/6
            fpts.append(tuple(crown + Vector((
                math.cos(a)*L*t, math.sin(a)*L*t,
                math.sin(t*2.4)*0.42 - droop*t*t))))
            fw.append(0.40*(1-t*0.82)*(0.55+0.45*math.sin(t*math.pi)))
        parts.append(strip(name+"_frond", fpts, fw,
                           (0.16, 0.44, 0.18), fold=0.55))
    for k in range(6):  # coconuts
        a = k/6*math.tau
        parts.append(blob(name+"_nut",
            tuple(crown+Vector((math.cos(a)*0.22, math.sin(a)*0.22, -0.22))),
            (0.11, 0.11, 0.13), (0.35, 0.30, 0.14), mat="vc", subdiv=2, amp=0.1))
    return join_objs(parts, name)

def build_bush(name, seed, rgb=(0.18, 0.40, 0.15)):
    random.seed(seed)
    parts = []
    for i in range(7):
        a = i/7*math.tau
        r = 0.34 if i else 0.0
        s = random.uniform(0.34, 0.5)
        parts.append(blob(name+"_b", (math.cos(a)*r, math.sin(a)*r, 0.34),
                          (s, s, s*0.82), rgb, subdiv=3, amp=0.32, seed=seed+i*2.3))
    return join_objs(parts, name)

def build_flowerbed(name, seed):
    random.seed(seed)
    parts = [box(name+"_soil", (0, 0, 0.16), (2.4, 0.85, 0.32),
                 (0.24, 0.17, 0.11), bevel=0.05)]
    # edging stones
    for i in range(14):
        x = -1.15 + i*0.177
        for sy in (-0.48, 0.48):
            parts.append(blob(name+"_stone", (x, sy, 0.10),
                              (0.11, 0.10, 0.09), (0.55, 0.52, 0.47),
                              mat="vc", subdiv=2, amp=0.25, seed=seed+i))
    parts.append(build_bush(name+"_greenery", seed+5, (0.20, 0.44, 0.17)))
    parts[-1].scale = (2.1, 0.62, 0.9); apply_all(parts[-1])
    parts[-1].location.z = 0.22
    cols = [(0.85, 0.30, 0.32), (0.92, 0.72, 0.25), (0.88, 0.55, 0.75),
            (0.95, 0.92, 0.88), (0.55, 0.45, 0.85)]
    for i in range(64):
        x = random.uniform(-1.1, 1.1); y = random.uniform(-0.32, 0.32)
        z = random.uniform(0.46, 0.64)
        parts.append(cyl(name+"_stem", (x, y, z-0.14), 0.012, 0.3,
                         (0.2, 0.42, 0.16), verts=5))
        parts.append(blob(name+"_flower", (x, y, z),
                          (0.045, 0.045, 0.035), cols[i % len(cols)],
                          mat="vc", subdiv=1, amp=0.15, seed=i))
    return join_objs(parts, name)

def build_grass_tuft(name, seed):
    random.seed(seed)
    parts = []
    for i in range(9):
        a = random.uniform(0, math.tau); r = random.uniform(0, 0.13)
        bx, by = math.cos(a)*r, math.sin(a)*r
        lean = random.uniform(0.08, 0.30); la = random.uniform(0, math.tau)
        h = random.uniform(0.30, 0.52)
        pts = [(bx, by, 0),
               (bx+math.cos(la)*lean*0.4, by+math.sin(la)*lean*0.4, h*0.55),
               (bx+math.cos(la)*lean, by+math.sin(la)*lean, h)]
        g = random.uniform(0.85, 1.2)
        parts.append(strip(name+"_blade", pts, [0.030, 0.022, 0.004],
                           (0.20*g, 0.46*g, 0.16*g), fold=0.5))
    return join_objs(parts, name)

# ---------- 3. FACADE DETAILS ----------
def build_awning(name):
    """Wavy canvas canopy 12m wide, origin at wall line, extends +Y."""
    parts = []
    NX, NY = 48, 8
    verts, faces = [], []
    for j in range(NY+1):
        for i in range(NX+1):
            x = -6 + 12*i/NX; y = 1.7*j/NY
            z = 0.34*(1-j/NY) + math.sin(i/NX*math.tau*12)*0.045*(j/NY) \
                - 0.16*(j/NY)**2
            verts.append((x, y, z))
    for j in range(NY):
        for i in range(NX):
            a = j*(NX+1)+i; faces.append((a, a+1, a+NX+2, a+NX+1))
    me = bpy.data.meshes.new(name+"_canvas")
    me.from_pydata(verts, [], faces); me.update()
    o = bpy.data.objects.new(name+"_canvas", me); scene.collection.objects.link(o)
    def fn(x, y, z, n):
        stripe = 0.5+0.5*math.sin(x*math.tau*2.0)
        teal = (0.10, 0.42, 0.44); cream = (0.92, 0.88, 0.78)
        k = 1.0 if stripe > 0.5 else 0.0
        return tuple(teal[i]*k+cream[i]*(1-k) for i in range(3))
    paint(o, fn); finish(o, "paint")
    sol = o.modifiers.new("sol", 'SOLIDIFY'); sol.thickness = 0.025
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.modifier_apply(modifier=sol.name)
    parts.append(o)
    for i in range(9):  # ribs + brackets
        x = -6 + i*1.5
        parts.append(tube(name+"_rib", [(x, 0, 0.24), (x, 0.9, 0.08), (x, 1.7, -0.16)],
                          [0.028, 0.028, 0.028], (0.25, 0.27, 0.29), mat="metal", sides=8))
        parts.append(tube(name+"_brace", [(x, 0, -0.75), (x, 1.55, -0.12)],
                          [0.022, 0.022], (0.25, 0.27, 0.29), mat="metal", sides=8))
    parts.append(box(name+"_valance", (0, 1.72, -0.30), (12, 0.04, 0.34),
                     (0.10, 0.42, 0.44), mat="paint", bevel=0.01))
    return join_objs(parts, name)

def build_ac_unit(name):
    parts = [box(name+"_body", (0, 0, 0.42), (0.92, 0.34, 0.72),
                 (0.78, 0.79, 0.77), mat="paint", bevel=0.03)]
    parts.append(cyl(name+"_fanwell", (0, 0.185, 0.44), 0.27, 0.03,
                     (0.16, 0.17, 0.18), mat="metal", verts=28, rot=(math.pi/2, 0, 0)))
    for k in range(5):  # fan blades
        a = k/5*math.tau
        parts.append(box(name+"_blade",
            (math.cos(a)*0.14, 0.20, 0.44+math.sin(a)*0.14),
            (0.20, 0.015, 0.11), (0.35, 0.37, 0.38), mat="metal",
            bevel=0.008, rot=(0, -a, 0.5)))
    for r in (0.10, 0.17, 0.24):  # grille rings
        bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=0.006,
            major_segments=28, minor_segments=5, location=(0, 0.21, 0.44),
            rotation=(0, 0, 0))
        t = bpy.context.active_object; t.name = name+"_grille"
        solid(t, (0.55, 0.57, 0.58)); parts.append(finish(t, "metal"))
    for i in range(6):  # side vents
        parts.append(box(name+"_vent", (0.465, 0, 0.20+i*0.09),
                         (0.015, 0.26, 0.035), (0.45, 0.46, 0.45),
                         mat="metal", bevel=0.004))
    parts.append(tube(name+"_pipe", [(0.34, -0.10, 0.30), (0.44, -0.22, 0.30),
                                     (0.44, -0.22, 1.15)],
                      [0.028, 0.028, 0.028], (0.62, 0.42, 0.28), mat="metal", sides=8))
    parts.append(tube(name+"_pipe2", [(0.26, -0.10, 0.22), (0.38, -0.24, 0.22),
                                      (0.38, -0.24, 1.15)],
                      [0.020, 0.020, 0.020], (0.75, 0.72, 0.68), mat="paint", sides=8))
    for sx in (-0.36, 0.36):
        parts.append(box(name+"_foot", (sx, 0, 0.03), (0.10, 0.30, 0.06),
                         (0.30, 0.30, 0.31), mat="metal", bevel=0.01))
    return join_objs(parts, name)

def build_water_tank(name):
    parts = []
    parts.append(cyl(name+"_tank", (0, 0, 1.75), 1.05, 1.7,
                     (0.72, 0.74, 0.73), mat="paint", verts=36))
    parts.append(cyl(name+"_lid", (0, 0, 2.68), 0.25, 0.18,
                     (0.55, 0.57, 0.56), mat="metal", verts=20, r2=1.08))
    for i in range(4):  # stiffening rings
        bpy.ops.mesh.primitive_torus_add(major_radius=1.06, minor_radius=0.025,
            major_segments=36, minor_segments=6, location=(0, 0, 1.15+i*0.42))
        t = bpy.context.active_object; t.name = name+"_ring"
        solid(t, (0.58, 0.60, 0.59)); parts.append(finish(t, "metal"))
    for k in range(4):
        a = k/4*math.tau + 0.4
        x, y = math.cos(a)*0.82, math.sin(a)*0.82
        parts.append(box(name+"_leg", (x, y, 0.45), (0.09, 0.09, 0.9),
                         (0.32, 0.34, 0.36), mat="metal", bevel=0.01))
    for i in range(7):  # ladder
        parts.append(box(name+"_rung", (0, 1.12, 0.25+i*0.36),
                         (0.36, 0.03, 0.03), (0.4, 0.42, 0.44), mat="metal", bevel=0.005))
    for sx in (-0.19, 0.19):
        parts.append(box(name+"_rail", (sx, 1.12, 1.35), (0.035, 0.035, 2.5),
                         (0.4, 0.42, 0.44), mat="metal", bevel=0.005))
    parts.append(tube(name+"_downpipe", [(0.7, -0.7, 1.0), (0.7, -0.7, 0.0)],
                      [0.05, 0.05], (0.6, 0.62, 0.63), mat="metal", sides=10))
    return join_objs(parts, name)

def build_vent(name):
    parts = [cyl(name+"_stack", (0, 0, 0.55), 0.21, 1.1,
                 (0.62, 0.64, 0.65), mat="metal", verts=24),
             cyl(name+"_cap", (0, 0, 1.32), 0.34, 0.30,
                 (0.5, 0.52, 0.54), mat="metal", verts=24, r2=0.06),
             cyl(name+"_base", (0, 0, 0.05), 0.32, 0.10,
                 (0.55, 0.56, 0.55), mat="paint", verts=24)]
    for k in range(3):
        a = k/3*math.tau
        parts.append(box(name+"_strut", (math.cos(a)*0.24, math.sin(a)*0.24, 1.16),
                         (0.03, 0.03, 0.22), (0.4, 0.42, 0.44), mat="metal", bevel=0.004))
    return join_objs(parts, name)

def build_parapet(name):
    """6m parapet segment with cap + panel seams."""
    parts = [box(name+"_wall", (0, 0, 0.32), (6, 0.24, 0.64),
                 (0.66, 0.64, 0.60), bevel=0.015),
             box(name+"_cap", (0, 0, 0.68), (6, 0.36, 0.09),
                 (0.52, 0.51, 0.49), mat="paint", bevel=0.02)]
    for i in range(5):
        parts.append(box(name+"_seam", (-2.4+i*1.2, 0.125, 0.32),
                         (0.025, 0.012, 0.6), (0.38, 0.37, 0.35), bevel=0.002))
    return join_objs(parts, name)

def build_ramp(name):
    """Entrance ramp wedge 3.4m long + handrails both sides."""
    verts = [(-0.9, 0, 0.30), (0.9, 0, 0.30), (0.9, 3.4, 0.0), (-0.9, 3.4, 0.0),
             (-0.9, 0, 0.0), (0.9, 0, 0.0)]
    faces = [(0, 1, 2, 3), (5, 4, 3, 2), (4, 0, 3), (1, 5, 2), (4, 5, 1, 0)]
    me = bpy.data.meshes.new(name+"_wedge"); me.from_pydata(verts, [], faces); me.update()
    o = bpy.data.objects.new(name+"_wedge", me); scene.collection.objects.link(o)
    solid(o, (0.62, 0.60, 0.56)); finish(o, "vc", smooth=False)
    parts = [o]
    for i in range(9):  # anti-slip strips
        y = 0.3+i*0.36; z = 0.30*(1-y/3.4)+0.006
        parts.append(box(name+"_strip", (0, y, z), (1.7, 0.07, 0.012),
                         (0.35, 0.34, 0.32), bevel=0.002,
                         rot=(math.atan2(0.30, 3.4), 0, 0)))
    for sx in (-0.95, 0.95):
        parts.append(tube(name+"_rail",
            [(sx, -0.1, 1.15), (sx, 1.7, 1.0), (sx, 3.5, 0.85)],
            [0.03, 0.03, 0.03], (0.62, 0.64, 0.66), mat="metal", sides=10))
        for y in (0.1, 1.7, 3.3):
            z0 = 0.30*(1-y/3.4)
            parts.append(tube(name+"_post", [(sx, y, z0), (sx, y, z0+0.88)],
                              [0.025, 0.025], (0.55, 0.57, 0.59), mat="metal", sides=8))
    return join_objs(parts, name)

def build_sign_frame(name):
    """Border frame + brackets for the storefront sign band (14m)."""
    parts = []
    for z in (0, 1.15):
        parts.append(box(name+"_h", (0, 0, z), (14, 0.10, 0.12),
                         (0.16, 0.20, 0.24), mat="metal", bevel=0.015))
    for x in (-7, 7):
        parts.append(box(name+"_v", (x, 0, 0.575), (0.12, 0.10, 1.27),
                         (0.16, 0.20, 0.24), mat="metal", bevel=0.015))
    for i in range(7):
        x = -6+i*2
        parts.append(tube(name+"_bracket", [(x, -0.05, 0.1), (x, -0.55, 0.55)],
                          [0.03, 0.03], (0.3, 0.32, 0.34), mat="metal", sides=8))
        parts.append(box(name+"_lamp", (x, 0.16, 1.28), (0.34, 0.10, 0.08),
                         (0.2, 0.21, 0.23), mat="metal", bevel=0.01))
        parts.append(box(name+"_lens", (x, 0.16, 1.23), (0.30, 0.08, 0.02),
                         (1.0, 0.9, 0.7), mat="lamp", bevel=0.004))
    return join_objs(parts, name)

def build_mullions(name):
    """Fine glazing mullion kit: 1.5m bay, 3.1m tall, repeat in JS."""
    parts = [box(name+"_post", (0, 0, 1.55), (0.07, 0.09, 3.1),
                 (0.22, 0.24, 0.27), mat="metal", bevel=0.008)]
    for z in (0.55, 1.55, 2.55):
        parts.append(box(name+"_rail", (0.75, 0, z), (1.5, 0.07, 0.06),
                         (0.22, 0.24, 0.27), mat="metal", bevel=0.006))
    return join_objs(parts, name)

# ---------- 4. STREET PROPS ----------
def build_lamp(name):
    parts = [lathe(name+"_base", [(0.30, 0), (0.26, 0.12), (0.15, 0.35),
                                  (0.11, 0.7)], (0.24, 0.27, 0.29), mat="metal", sides=20)]
    parts.append(tube(name+"_pole", [(0, 0, 0.4), (0, 0, 3.4), (0.06, 0, 5.0)],
                      [0.085, 0.065, 0.05], (0.27, 0.30, 0.33), mat="metal", sides=14))
    parts.append(tube(name+"_arm", [(0.06, 0, 5.0), (0.55, 0, 5.42),
                                    (1.25, 0, 5.52), (1.75, 0, 5.48)],
                      [0.045, 0.04, 0.035, 0.03], (0.27, 0.30, 0.33), mat="metal", sides=12))
    parts.append(box(name+"_head", (1.95, 0, 5.46), (0.78, 0.30, 0.13),
                     (0.22, 0.25, 0.28), mat="metal", bevel=0.03))
    for i in range(6):  # heatsink fins
        parts.append(box(name+"_fin", (1.68+i*0.11, 0, 5.56),
                         (0.03, 0.26, 0.07), (0.3, 0.33, 0.36), mat="metal", bevel=0.004))
    parts.append(box(name+"_lens", (1.95, 0, 5.39), (0.66, 0.22, 0.03),
                     (1.0, 0.93, 0.78), mat="lamp", bevel=0.008))
    parts.append(box(name+"_door", (0, 0.10, 0.85), (0.16, 0.03, 0.42),
                     (0.2, 0.23, 0.26), mat="metal", bevel=0.008))
    return join_objs(parts, name)

def build_bench(name):
    parts = []
    wood = (0.48, 0.33, 0.20)
    for i in range(4):
        parts.append(box(name+"_seat", (0, -0.21+i*0.14, 0.45),
                         (1.9, 0.115, 0.045), wood, mat="paint", bevel=0.012))
    for i in range(3):
        parts.append(box(name+"_back", (0, -0.30-i*0.035, 0.68+i*0.17),
                         (1.9, 0.04, 0.13), wood, mat="paint", bevel=0.012,
                         rot=(-0.18, 0, 0)))
    for sx in (-0.82, 0.82):
        parts.append(tube(name+"_legF", [(sx, 0.26, 0.45), (sx, 0.30, 0.0)],
                          [0.035, 0.04], (0.18, 0.20, 0.22), mat="metal", sides=10))
        parts.append(tube(name+"_legB", [(sx, -0.34, 1.05), (sx, -0.28, 0.45),
                                         (sx, -0.34, 0.0)],
                          [0.035, 0.035, 0.04], (0.18, 0.20, 0.22), mat="metal", sides=10))
        parts.append(tube(name+"_arm", [(sx, -0.30, 0.82), (sx, 0.05, 0.70),
                                        (sx, 0.30, 0.66)],
                          [0.028, 0.028, 0.028], (0.18, 0.20, 0.22), mat="metal", sides=10))
        parts.append(box(name+"_foot", (sx, 0.0, 0.025), (0.09, 0.78, 0.05),
                         (0.18, 0.20, 0.22), mat="metal", bevel=0.01))
    return join_objs(parts, name)

def build_cone(name):
    parts = [box(name+"_base", (0, 0, 0.025), (0.38, 0.38, 0.05),
                 (0.85, 0.32, 0.10), mat="paint", bevel=0.015)]
    prof = [(0.17, 0.05), (0.145, 0.22), (0.115, 0.42), (0.085, 0.60),
            (0.045, 0.74), (0.04, 0.78)]
    c = lathe(name+"_body", prof, (0.9, 0.36, 0.10), mat="paint", sides=24)
    def fn(x, y, z, n):
        if 0.34 < z < 0.52: return (0.94, 0.94, 0.92)
        k = 0.92+0.13*mnoise.noise(Vector((x*8, y*8, z*8)))
        return (0.9*k, 0.36*k, 0.10*k)
    paint(c, fn); parts.append(c)
    return join_objs(parts, name)

def build_bin(name):
    prof = [(0.001, 0), (0.26, 0), (0.30, 0.06), (0.32, 0.55),
            (0.34, 0.78), (0.36, 0.84), (0.30, 0.88), (0.28, 0.82)]
    parts = [lathe(name+"_body", prof, (0.20, 0.38, 0.34), mat="paint", sides=28)]
    for i in range(12):  # ribs
        a = i/12*math.tau
        parts.append(box(name+"_rib",
            (math.cos(a)*0.325, math.sin(a)*0.325, 0.45),
            (0.03, 0.03, 0.66), (0.16, 0.32, 0.29), mat="paint",
            bevel=0.006, rot=(0, 0, a)))
    parts.append(cyl(name+"_liner", (0, 0, 0.80), 0.27, 0.10,
                     (0.12, 0.12, 0.13), verts=24))
    return join_objs(parts, name)

def build_bicycle(name):
    parts = []
    frame = (0.75, 0.22, 0.20)
    def wheel(cx):
        bpy.ops.mesh.primitive_torus_add(major_radius=0.34, minor_radius=0.028,
            major_segments=36, minor_segments=10, location=(cx, 0, 0.36),
            rotation=(math.pi/2, 0, 0))
        t = bpy.context.active_object; t.name = name+"_tyre"
        solid(t, (0.10, 0.10, 0.11)); parts.append(finish(t, "vc"))
        bpy.ops.mesh.primitive_torus_add(major_radius=0.315, minor_radius=0.012,
            major_segments=36, minor_segments=6, location=(cx, 0, 0.36),
            rotation=(math.pi/2, 0, 0))
        t = bpy.context.active_object; t.name = name+"_rim"
        solid(t, (0.75, 0.76, 0.78)); parts.append(finish(t, "metal"))
        for k in range(12):
            a = k/12*math.tau
            parts.append(tube(name+"_spoke",
                [(cx, 0, 0.36), (cx+math.cos(a)*0.31, 0, 0.36+math.sin(a)*0.31)],
                [0.004, 0.004], (0.8, 0.8, 0.82), mat="metal", sides=4))
        parts.append(cyl(name+"_hub", (cx, 0, 0.36), 0.03, 0.09,
                         (0.5, 0.52, 0.55), mat="metal", verts=10,
                         rot=(math.pi/2, 0, 0)))
    wheel(-0.55); wheel(0.58)
    R, F = (-0.55, 0, 0.36), (0.58, 0, 0.36)
    BB, ST, HT = (-0.08, 0, 0.34), (-0.24, 0, 0.92), (0.42, 0, 0.95)
    for a, b, r in [(R, BB, .022), (BB, ST, .024), (ST, R, .016),
                    (BB, HT, .026), (ST, HT, .024), (HT, F, .02)]:
        parts.append(tube(name+"_frame", [a, b], [r, r], frame, mat="paint", sides=10))
    parts.append(cyl(name+"_crank", BB, 0.09, 0.03, (0.3, 0.3, 0.32),
                     mat="metal", verts=20, rot=(math.pi/2, 0, 0)))
    for s in (-1, 1):
        parts.append(box(name+"_pedal", (BB[0]+0.10*s, 0.13*s, BB[2]-0.08*s),
                         (0.16, 0.07, 0.025), (0.15, 0.15, 0.16), bevel=0.006))
    parts.append(box(name+"_saddle", (-0.27, 0, 0.99), (0.27, 0.15, 0.06),
                     (0.25, 0.16, 0.10), mat="paint", bevel=0.025))
    parts.append(tube(name+"_stem", [HT, (0.40, 0, 1.08)], [0.02, 0.02],
                      (0.6, 0.62, 0.65), mat="metal", sides=8))
    parts.append(tube(name+"_bar", [(0.34, -0.26, 1.10), (0.40, 0, 1.09),
                                    (0.34, 0.26, 1.10)],
                      [0.016, 0.016, 0.016], (0.6, 0.62, 0.65), mat="metal", sides=8))
    for s in (-1, 1):
        parts.append(cyl(name+"_grip", (0.335, 0.27*s, 1.10), 0.022, 0.11,
                         (0.15, 0.13, 0.12), verts=10, rot=(math.pi/2, 0, 0)))
    # front basket: wire grid box
    bx, bz = 0.62, 0.82
    for i in range(6):
        x = bx-0.16+i*0.064
        parts.append(tube(name+"_basket", [(x, -0.17, bz-0.13), (x, -0.17, bz+0.13),
                                           (x, 0.17, bz+0.13), (x, 0.17, bz-0.13)],
                          [0.006]*4, (0.35, 0.37, 0.40), mat="metal", sides=5))
    for z in (bz-0.13, bz, bz+0.13):
        parts.append(box(name+"_basketrim", (bx, 0, z), (0.36, 0.36, 0.012),
                         (0.35, 0.37, 0.40), mat="metal", bevel=0.002))
    parts.append(tube(name+"_stand", [(-0.42, 0.05, 0.30), (-0.52, 0.22, 0.0)],
                      [0.014, 0.014], (0.4, 0.42, 0.45), mat="metal", sides=6))
    return join_objs(parts, name)

def build_bike_rack(name):
    parts = []
    for i in range(4):
        x = -1.2+i*0.8
        parts.append(tube(name+"_u", [(x, -0.4, 0), (x, -0.4, 0.72),
                                      (x, 0.4, 0.72), (x, 0.4, 0)],
                          [0.03]*4, (0.62, 0.65, 0.68), mat="metal", sides=10))
    return join_objs(parts, name)

def build_signboard(name):
    parts = []
    for sx in (-0.55, 0.55):
        parts.append(cyl(name+"_post", (sx, 0, 0.85), 0.045, 1.7,
                         (0.35, 0.38, 0.41), mat="metal", verts=12))
    parts.append(box(name+"_panel", (0, 0, 1.55), (1.5, 0.06, 0.95),
                     (0.08, 0.35, 0.42), mat="paint", bevel=0.02))
    parts.append(box(name+"_face", (0, 0.04, 1.55), (1.36, 0.02, 0.81),
                     (0.93, 0.94, 0.92), mat="paint", bevel=0.008))
    for i, (w, z, c) in enumerate([(1.1, 1.82, (0.08, 0.35, 0.42)),
                                   (0.9, 1.58, (0.35, 0.38, 0.40)),
                                   (1.0, 1.36, (0.35, 0.38, 0.40))]):
        parts.append(box(name+"_line", (-0.68+w/2, 0.055, z), (w, 0.012, 0.09),
                         c, mat="paint", bevel=0.003))
    parts.append(cyl(name+"_disc", (0.52, 0.055, 1.82), 0.11, 0.015,
                     (0.85, 0.30, 0.22), mat="paint", verts=20, rot=(math.pi/2, 0, 0)))
    return join_objs(parts, name)

def build_guardrail(name):
    """3m segment: posts + double rail, origin at segment start."""
    parts = []
    for x in (0.15, 1.5, 2.85):
        parts.append(box(name+"_post", (x, 0, 0.38), (0.11, 0.11, 0.76),
                         (0.55, 0.57, 0.59), mat="metal", bevel=0.01))
    for z in (0.72, 0.42):
        parts.append(box(name+"_rail", (1.5, 0.09, z), (3.0, 0.05, 0.16),
                         (0.72, 0.74, 0.76), mat="metal", bevel=0.015))
        parts.append(box(name+"_rail2", (1.5, 0.05, z), (3.0, 0.04, 0.10),
                         (0.62, 0.64, 0.66), mat="metal", bevel=0.01))
    return join_objs(parts, name)

def build_curb(name):
    parts = [box(name+"_curb", (1.0, 0, 0.075), (2.0, 0.18, 0.15),
                 (0.58, 0.56, 0.52), bevel=0.02)]
    parts.append(box(name+"_paint", (1.0, 0.095, 0.10), (2.0, 0.012, 0.09),
                     (0.88, 0.86, 0.80), mat="paint", bevel=0.003))
    return join_objs(parts, name)

def build_drain(name):
    parts = [box(name+"_frame", (0, 0, 0.02), (0.9, 0.5, 0.04),
                 (0.30, 0.31, 0.33), mat="metal", bevel=0.008)]
    for i in range(9):
        parts.append(box(name+"_slat", (-0.36+i*0.09, 0, 0.045),
                         (0.045, 0.42, 0.02), (0.42, 0.44, 0.46),
                         mat="metal", bevel=0.004))
    return join_objs(parts, name)

def build_parking_stop(name):
    verts = [(-0.85, -0.09, 0), (0.85, -0.09, 0), (0.85, 0.09, 0), (-0.85, 0.09, 0),
             (-0.78, -0.045, 0.14), (0.78, -0.045, 0.14),
             (0.78, 0.045, 0.14), (-0.78, 0.045, 0.14)]
    faces = [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)]
    me = bpy.data.meshes.new(name+"_body"); me.from_pydata(verts, [], faces); me.update()
    o = bpy.data.objects.new(name+"_body", me); scene.collection.objects.link(o)
    solid(o, (0.55, 0.54, 0.50)); finish(o, "vc", smooth=False)
    parts = [o]
    for x in (-0.5, 0.5):
        parts.append(box(name+"_refl", (x, 0.075, 0.085), (0.16, 0.015, 0.05),
                         (0.9, 0.75, 0.2), mat="lamp", bevel=0.004,
                         rot=(-0.32, 0, 0)))
    return join_objs(parts, name)

# ---------- vending machine (recolour of earlier Blender model) ----------
def build_vending(name):
    src = os.path.join(ROOT, "..", "tokyo-platform-repro", "blender",
                       "vending_machine.glb")
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.abspath(src))
    objs = [o for o in bpy.data.objects if o not in before and o.type == 'MESH']
    # recolour: deep teal body to match shop, keep drinks/sign colours
    for o in objs:
        for slot in o.material_slots:
            m = slot.material
            if not m or not m.use_nodes: continue
            bsdf = m.node_tree.nodes.get("Principled BSDF")
            if not bsdf: continue
            c = bsdf.inputs["Base Color"].default_value
            lum = c[0]*0.3+c[1]*0.59+c[2]*0.11
            if lum > 0.55 and abs(c[0]-c[2]) < 0.25:  # pale body panels
                bsdf.inputs["Base Color"].default_value = (0.02, 0.16, 0.17, 1)
    o = join_objs(objs, name)
    # side poster + kick plate details
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    xs = [v.x for v in bb]; ys = [v.y for v in bb]; zs = [v.z for v in bb]
    w, d, h = max(xs)-min(xs), max(ys)-min(ys), max(zs)-min(zs)
    print(f"vending bbox {w:.2f}x{d:.2f}x{h:.2f} tris={tris(o)}")
    return o

# ---------- build everything ----------
GROUPS = {}
def reg(group, obj):
    GROUPS.setdefault(group, []).append(obj)
    print(f"{obj.name}: {tris(obj)} tris")
    return obj

reg("terrain", build_terrain())
for i, (s, sc) in enumerate([(1.7, (1.0, 0.85, 0.7)), (4.2, (1.3, 1.0, 0.8)),
                             (8.9, (0.8, 0.7, 0.55))]):
    reg("terrain", build_rock(f"rock_{'abc'[i]}", s, sc))

reg("vegetation", build_tree("tree_a", 11, lean=0.10))
reg("vegetation", build_tree("tree_b", 23, lean=-0.16,
                             canopy_rgb=(0.24, 0.46, 0.15), h=5.3))
reg("vegetation", build_palm("palm", 31))
reg("vegetation", build_bush("bush", 41))
reg("vegetation", build_flowerbed("flowerbed", 53))
reg("vegetation", build_grass_tuft("grass_tuft", 61))

reg("facade", build_awning("awning"))
reg("facade", build_ac_unit("ac_unit"))
reg("facade", build_water_tank("water_tank"))
reg("facade", build_vent("vent_pipe"))
reg("facade", build_parapet("parapet"))
reg("facade", build_ramp("ramp"))
reg("facade", build_sign_frame("sign_frame"))
reg("facade", build_mullions("mullion"))

reg("street", build_lamp("street_lamp"))
reg("street", build_bench("bench"))
reg("street", build_cone("cone"))
reg("street", build_bin("bin"))
reg("street", build_bicycle("bicycle"))
reg("street", build_bike_rack("bike_rack"))
reg("street", build_signboard("signboard"))
reg("street", build_guardrail("guardrail"))
reg("street", build_curb("curb"))
reg("street", build_drain("drain"))
reg("street", build_parking_stop("parking_stop"))
reg("vending", build_vending("vending"))

# park all kit pieces at origin for export; preview arranges copies visually
# by moving objects, then restores.
HOME = {o.name: o.location.copy() for g in GROUPS.values() for o in g}

def export_group(group, fname):
    bpy.ops.object.select_all(action='DESELECT')
    for o in GROUPS[group]:
        o.location = HOME[o.name]
        o.select_set(True)
    path = os.path.join(OUT, fname)
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB',
        use_selection=True, export_apply=True, export_yup=True)
    print(f"EXPORT {fname} {os.path.getsize(path)} bytes")

def preview(fname, layout, cam_loc, cam_rot, ortho=None, ground=True):
    """layout: {obj_name:(x,y,z,ry)}; others hidden."""
    for g in GROUPS.values():
        for o in g:
            if o.name in layout:
                x, y, z, ry = layout[o.name]
                o.location = (x, y, z); o.rotation_euler = (0, 0, ry)
                o.hide_render = False
            else:
                o.hide_render = True
    # ground + sun + sky
    bpy.ops.mesh.primitive_plane_add(size=80, location=(0, 0, -0.02 if ground else -3.0))
    gnd = bpy.context.active_object
    gm = bpy.data.materials.new("gnd"); gm.use_nodes = True
    gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.32, 0.34, 0.30, 1)
    gm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 1
    gnd.data.materials.append(gm)
    sun_data = bpy.data.lights.new("sun", 'SUN')
    sun_data.energy = 4.5; sun_data.angle = 0.03
    sun = bpy.data.objects.new("sun", sun_data); scene.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(52), 0, math.radians(-125))
    world = bpy.data.worlds.new("w"); scene.world = world; world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.55, 0.68, 0.85, 1); bg.inputs[1].default_value = 0.55
    cam_data = bpy.data.cameras.new("cam")
    if ortho:
        cam_data.type = 'ORTHO'; cam_data.ortho_scale = ortho
    cam = bpy.data.objects.new("cam", cam_data); scene.collection.objects.link(cam)
    cam.location = cam_loc; cam.rotation_euler = cam_rot
    scene.camera = cam
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 24
    scene.cycles.device = 'CPU'
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1100; scene.render.resolution_y = 688
    scene.render.filepath = os.path.join(SHOTS, fname)
    
    bpy.ops.render.render(write_still=True)
    print("PREVIEW", fname)
    bpy.data.objects.remove(gnd); bpy.data.objects.remove(sun); bpy.data.objects.remove(cam)
    for g in GROUPS.values():
        for o in g:
            o.location = HOME[o.name]; o.rotation_euler = (0, 0, 0)
            o.hide_render = False

if MODE in ("preview", "all"):
    preview("blender42-vegetation.png",
        {"tree_a": (-4.5, 0, 0, 0.4), "tree_b": (0.5, 1.5, 0, -0.7),
         "palm": (5.0, 0, 0, 2.6), "bush": (-2.2, -2.6, 0, 0),
         "flowerbed": (1.8, -2.8, 0, 0.15), "grass_tuft": (-0.6, -3.4, 0, 0),
         "rock_a": (4.2, -2.8, 0, 0.5), "rock_b": (6.0, -2.2, 0, 1.9)},
        (0, -17, 6.5), (math.radians(72), 0, 0))
    preview("blender42-street.png",
        {"street_lamp": (-6.2, 1.8, 0, -0.5), "bench": (-3.4, -1.6, 0, 0.25),
         "cone": (-1.2, -2.2, 0, 0), "bin": (-0.2, -1.8, 0, 0),
         "bicycle": (1.6, -1.4, 0, -0.35), "bike_rack": (4.4, -1.2, 0, 0.2),
         "signboard": (6.6, 0.8, 0, -0.4), "guardrail": (-1.5, 2.6, 0, 0),
         "curb": (2.6, 2.6, 0, 0), "drain": (0.4, -3.2, 0, 0.3),
         "parking_stop": (3.4, -3.2, 0, 0.1), "vending": (-6.4, -1.6, 0, 0.5)},
        (0, -17.5, 6.8), (math.radians(69), 0, 0))
    preview("blender42-facade.png",
        {"awning": (0, 1.8, 2.6, math.pi), "ac_unit": (-4.6, -1.6, 0, 0.4),
         "water_tank": (4.8, 0.8, 0, 0), "vent_pipe": (2.6, -1.8, 0, 0),
         "parapet": (-3.0, 3.4, 0, 0), "ramp": (-4.8, 0.6, 0, 2.8),
         "sign_frame": (0, 4.6, 3.4, math.pi), "mullion": (6.2, -1.8, 0, 0)},
        (0, -16, 6.2), (math.radians(71), 0, 0))
    preview("blender42-terrain.png",
        {"terrain": (0, 7.75, 0, 0), "tree_a": (-15.3, 8, 0, 0.4),
         "palm": (15.9, -12, 0, 2.9), "rock_a": (19.4, -20, -0.3, 0.5),
         "rock_b": (-19.4, 6, -0.3, 1.9)},
        (34, -46, 30), (math.radians(56), 0, math.radians(22)),
        ground=False)

if MODE in ("export", "all"):
    for group, fname in [("terrain", "terrain.glb"), ("vegetation", "vegetation.glb"),
                         ("facade", "facade.glb"), ("street", "street.glb"),
                         ("vending", "vending.glb")]:
        export_group(group, fname)
    bpy.ops.wm.save_as_mainfile(
        filepath=os.path.join(ROOT, "blender", "outdoor42.blend"))
print("DONE", MODE)
