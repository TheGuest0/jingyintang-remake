#!/usr/bin/env python3
"""v0.10.43 Blender organic deepening for jingyintang (task B).
User approved split: hard-surface = Sculta, organic = Blender.
Deepens ONLY terrain.glb (terrain + rock_a/b/c) and vegetation.glb
(tree_a/b, palm, bush, flowerbed, grass_tuft) vs v0.10.42:
  - rocks: subdiv4 sculpt (ridged fractal + strata terraces + carved
    crack grooves + shear + flat base), decimated to ~2x v42 tris,
    auto-smooth sharp ridges, satellite shards, strata banding /
    tide-line wet band / algae / barnacle speckle vertex colour.
    (v42: 320-tri smooth blob = 光滑團塊)
  - terrain: multi-scale shoreline warp (coves/headlands), intertidal
    sand ripples, rock outcrops, tide pools, seabed dunes; slope-
    exposed rock, wet waterline band + baked foam speckle, algae
    patches; pebbles / seaweed / driftwood joined into terrain mesh.
    Interior slab/yard heights unchanged (gameplay compat).
  - vegetation: canopy = fewer subdiv3 cores + many subdiv2 puffs
    (better silhouette, fewer tris), leaf-clump displacement + depth/
    sun/underside colour; bark ridge displacement + fissure streaks;
    palm two-tier serrated fronds + dead fronds + ringed trunk;
    bush/flowerbed/grass rebuilt lighter. strip() extra twisted
    quads from v42 removed (halves frond/blade tris).
Same object names, origins, scales, material names (vc/leaf) and
coordinate convention as v42 (Blender y = -game z, export_yup).
Exports to blender/out43/ (NOT assets/outdoor; parent integrates).
facade_soft.glb: awning_canvas / ramp_wedge split exact from v42
joined awning/ramp (pair with Sculta awning_frame/ramp_rail, no
z-fight duplicates) + parapet/mullion same-name fallback nodes.
Previews to shots/blender43-*.png.
Run: blender -b --python outdoor43.py -- [preview|export|all]
"""
import bpy, math, os, random, sys
from mathutils import Vector, noise as mnoise

random.seed(43)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "blender", "out43")
SHOTS = os.path.join(ROOT, "shots")
os.makedirs(OUT, exist_ok=True); os.makedirs(SHOTS, exist_ok=True)
MODE = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "all"

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

# ---------- materials (same names/params as v42) ----------
def vc_mat(name, rough=0.9, metal=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    vc = m.node_tree.nodes.new("ShaderNodeVertexColor")
    vc.layer_name = "Col"
    m.node_tree.links.new(vc.outputs["Color"], bsdf.inputs["Base Color"])
    return m

MAT = {"vc": vc_mat("vc", 0.92), "leaf": vc_mat("leaf", 0.95),
       "paint": vc_mat("paint", 0.55, 0.1), "metal": vc_mat("metal", 0.45, 0.75)}

def srgb(c):
    return tuple(pow(max(0.0, min(1.0, v)), 2.2) for v in c) + (1.0,)

def paint(obj, fn):
    """fn(x,y,z,normal)->(r,g,b) srgb, baked as vertex colour (world)."""
    me = obj.data
    if "Col" not in me.color_attributes:
        me.color_attributes.new(name="Col", type='BYTE_COLOR', domain='POINT')
    attr = me.color_attributes["Col"]
    mw = obj.matrix_world
    for i, v in enumerate(me.vertices):
        p = mw @ v.co
        attr.data[i].color = srgb(fn(p.x, p.y, p.z, v.normal))
    return obj

def finish(obj, mat="vc", smooth=True, auto_angle=None):
    if obj.data.materials:
        obj.data.materials[0] = MAT[mat]
    else:
        obj.data.materials.append(MAT[mat])
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True); bpy.context.view_layer.objects.active = obj
    if auto_angle is not None:
        try:
            bpy.ops.object.shade_auto_smooth(angle=math.radians(auto_angle))
        except Exception:
            bpy.ops.object.shade_smooth()
    elif smooth:
        bpy.ops.object.shade_smooth()
    else:
        bpy.ops.object.shade_flat()
    obj.select_set(False)
    return obj

def apply_all(obj):
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    obj.select_set(False)
    return obj

def clamp(v, a, b): return a if v < a else b if v > b else v
def sstep(a, b, v):
    t = clamp((v - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)
def mix(c1, c2, t):
    return tuple(c1[i] * (1 - t) + c2[i] * t for i in range(3))
def frac_noise(p, H=1.0, octaves=4):
    return mnoise.fractal(p, H, 2.0, octaves)

def solid(obj, rgb, jitter=0.05):
    s = random.random() * 100
    def fn(x, y, z, n):
        k = 1.0 + mnoise.noise(Vector((x*3+s, y*3, z*3))) * jitter
        ao = 0.82 + 0.18 * clamp(z / 1.2, 0, 1) if z < 1.2 else 1.0
        return tuple(min(1.0, c * k * ao) for c in rgb)
    return paint(obj, fn)

def box(name, loc, dims, rgb, mat="vc", bevel=0.01, paint_fn=None, rot=(0,0,0)):
    bpy.ops.mesh.primitive_cube_add(location=loc, rotation=rot)
    o = bpy.context.active_object; o.name = name
    o.dimensions = dims; apply_all(o)
    if bevel > 0:
        mod = o.modifiers.new("bev", 'BEVEL')
        mod.width = min(bevel, min(dims) * 0.45); mod.segments = 2
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier=mod.name)
    if paint_fn: paint(o, paint_fn)
    else: solid(o, rgb)
    return finish(o, mat, smooth=False)

def cyl(name, loc, r, h, rgb, mat="vc", verts=12):
    bpy.ops.mesh.primitive_cone_add(vertices=verts, radius1=r, radius2=r,
        depth=h, location=loc)
    o = bpy.context.active_object; o.name = name; apply_all(o)
    solid(o, rgb); return finish(o, mat)

def tube(name, pts, radii, rgb, mat="vc", sides=10, paint_fn=None,
         ridge=0.0, seed=0.0):
    """Tapered tube along points (local=world, origin 0).
    ridge>0: radial bark-ridge displacement."""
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
            r = radii[i]
            if ridge:
                r *= 1.0 + ridge * mnoise.noise(
                    Vector((math.cos(a)*2.2+seed, math.sin(a)*2.2, p.z*1.6)))
            verts.append(tuple(p + (u*math.cos(a) + v*math.sin(a)) * r))
    for i in range(len(pts)-1):
        for j in range(sides):
            a, b = i*sides+j, i*sides+(j+1) % sides
            faces.append((a, b, b+sides, a+sides))
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
    if paint_fn: paint(o, paint_fn)
    else: solid(o, rgb)
    return finish(o, mat)

def strip(name, pts, widths, rgb_base, rgb_tip, mat="leaf", fold=0.5):
    """Bent tapered leaf/frond strip, V-fold, base->tip colour gradient.
    v43: only the 2 real quads/segment (v42 emitted 2 extra twisted)."""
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
        for j in range(2):
            a = i*3+j
            faces.append((a, a+1, a+4, a+3))
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
    nseg = len(pts) - 1
    def fn(x, y, z, nn):
        return rgb_base  # placeholder, replaced below per-vertex
    paint(o, fn)
    attr = me.color_attributes["Col"]
    for i in range(len(me.vertices)):
        row, col = divmod(i, 3)
        t = row / nseg
        c = mix(rgb_base, rgb_tip, t)
        if col == 1:  # pale midrib
            c = mix(c, (0.55, 0.62, 0.30), 0.35)
        attr.data[i].color = srgb(c)
    return finish(o, mat)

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

# ---------- leaf blob (canopy / bush / greenery) ----------
def leaf_blob(name, loc, scale, rgb, seed, subdiv=2, amp=0.34):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdiv, radius=1.0,
                                          location=loc)
    o = bpy.context.active_object; o.name = name
    o.scale = scale; apply_all(o)
    for v in o.data.vertices:
        p = v.co
        n = frac_noise(Vector((p.x*1.5+seed, p.y*1.5, p.z*1.5)), 1.0, 4)
        clump = 1.0 - abs(mnoise.noise(Vector((p.x*3.4+seed*2, p.y*3.4, p.z*3.4))))
        d = 1.0 + n * amp + (clump - 0.55) * 0.16
        v.co = Vector((p.x*d, p.y*d, p.z*d))
    cx, cy, cz = loc
    def fn(x, y, z, nn):
        cl = mnoise.noise(Vector((x*5.5+seed, y*5.5, z*5.5))) * 0.5 + 0.5
        cl2 = mnoise.noise(Vector((x*13+seed*3, y*13, z*13))) * 0.5 + 0.5
        k = 0.52 + 0.55 * cl + 0.22 * cl2          # leaf-clump value range
        up = 0.72 + 0.42 * max(0.0, nn.z)           # sunlit top
        under = 0.62 + 0.38 * sstep(-0.7, 0.1, nn.z)  # dark underside
        warm = sstep(0.1, 0.9, nn.z) * 0.35         # yellow-green sun tint
        c = tuple(min(1.0, rgb[i] * k * up * under) for i in range(3))
        return mix(c, (0.35, 0.49, 0.16), warm * cl)
    paint(o, fn)
    return finish(o, "leaf", auto_angle=55)

def plain_blob(name, loc, scale, rgb, seed, subdiv=1, amp=0.3, mat="vc",
               paint_fn=None, flat=False):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdiv, radius=1.0,
                                          location=loc)
    o = bpy.context.active_object; o.name = name
    o.scale = scale; apply_all(o)
    for v in o.data.vertices:
        p = v.co
        n = frac_noise(Vector((p.x*2.2+seed, p.y*2.2, p.z*2.2)), 1.0, 3)
        d = 1.0 + n * amp
        v.co = Vector((p.x*d, p.y*d, p.z*d))
    if paint_fn: paint(o, paint_fn)
    else: solid(o, rgb, jitter=0.10)
    return finish(o, mat, auto_angle=65 if flat else 50)

# ---------- 1. ROCKS: carved, strata, grooves, wet/algae ----------
def rock_paint_fn(seed):
    axis = Vector((0.38*math.sin(seed*1.7), 0.34*math.cos(seed*1.3), 1.0)).normalized()
    def fn(x, y, z, n):
        p = Vector((x, y, z))
        band = p.dot(axis) * 2.6 + frac_noise(
            Vector((x*1.4+seed, y*1.4, z*1.4)), 1.0, 3) * 0.55
        fr = band - math.floor(band)
        strata = sstep(0.0, 0.18, fr) * (1 - sstep(0.72, 0.95, fr))
        grain = frac_noise(Vector((x*4.2+seed, y*4.2, z*4.2)), 1.0, 4)*0.5+0.5
        speck = mnoise.noise(Vector((x*16+seed, y*16, z*16)))*0.5+0.5
        light = (0.56, 0.52, 0.46); dark = (0.26, 0.25, 0.23)
        warm = (0.46, 0.40, 0.33)
        c = mix(dark, light, 0.25 + 0.55*strata)
        c = mix(c, warm, sstep(0.55, 0.85, grain) * 0.5)
        c = tuple(v * (0.82 + 0.30*grain) for v in c)
        # groove / crevice darkening (same ridged field as sculpt)
        g = 1.0 - abs(frac_noise(Vector((x*2.9+seed, y*2.9, z*2.9)), 1.0, 3))
        c = tuple(v * (1 - 0.42*sstep(0.80, 0.97, g)) for v in c)
        # sun-bleached top, dark underside
        c = mix(c, (0.62, 0.59, 0.53), sstep(0.35, 0.95, n.z) * 0.35)
        c = tuple(v * (0.70 + 0.30*sstep(-0.8, 0.0, n.z)) for v in c)
        # tide line: sharp wet band below z~0.06, algae in wet zone
        wet = 1 - sstep(-0.02, 0.14, z + (grain-0.5)*0.10)
        algae_n = frac_noise(Vector((x*3.4+seed*2, y*3.4, z*3.4)), 1.0, 3)*0.5+0.5
        algae = wet * sstep(0.38, 0.68, algae_n)
        c = tuple(v * (1 - 0.55*wet) for v in c)
        splash = sstep(0.02, 0.10, z) * (1 - sstep(0.18, 0.34, z))
        c = mix(c, (0.30, 0.38, 0.24), splash * sstep(0.4, 0.7, algae_n) * 0.45)
        c = mix(c, (0.11, 0.30, 0.12), algae * 0.82)
        c = mix(c, (0.20, 0.30, 0.16),
                wet * sstep(0.75, 0.95, speck) * 0.4)   # algae speckle
        # barnacle / pale encrustation just above waterline
        barn = sstep(0.80, 0.95, speck) * sstep(0.30, 0.10, abs(z-0.10)) \
            if abs(z-0.10) < 0.30 else 0.0
        c = mix(c, (0.78, 0.75, 0.68), barn * 0.7)
        return c
    return fn

def sculpt_rock(name, loc, scale, seed, subdiv=4, decimate=0.52):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdiv, radius=1.0,
                                          location=loc)
    o = bpy.context.active_object; o.name = name
    o.scale = scale; apply_all(o)
    axis = Vector((0.38*math.sin(seed*1.7), 0.34*math.cos(seed*1.3), 1.0)).normalized()
    shear = 0.16 * math.sin(seed*2.3)
    for v in o.data.vertices:
        p = v.co.copy()
        d = p.normalized() if p.length > 1e-6 else Vector((0, 0, 1))
        q = Vector((p.x+seed, p.y, p.z))
        large = frac_noise(q*0.85, 1.0, 4) * 0.28
        ridged = (1.0 - abs(frac_noise(q*1.7, 1.0, 4)) - 0.52) * 0.20
        groove = sstep(0.87, 0.985,
                       1.0 - abs(frac_noise(q*2.9, 1.0, 3))) * 0.075
        groove2 = sstep(0.84, 0.98,
                        1.0 - abs(frac_noise(q*5.6, 1.0, 2))) * 0.035
        # strata terraces: sawtooth ledges along tilted axis
        band = p.dot(axis) * 2.6 + frac_noise(q*1.4, 1.0, 3) * 0.55
        fr = band - math.floor(band)
        ledge = ((fr/0.8) if fr < 0.8 else (1-(fr-0.8)/0.2)) * 0.055 - 0.027
        fine = frac_noise(q*6.5, 1.0, 3) * 0.05
        f = clamp(1.0 + large + ridged - groove - groove2 + ledge + fine,
                  0.52, 1.5)
        np_ = p * f
        np_.x += shear * np_.z                      # lean / asymmetry
        floor_z = -0.52 * scale[2] / max(scale) * 1.6
        if np_.z < floor_z:                          # flat buried base
            np_.z = floor_z + (np_.z - floor_z) * 0.18
        v.co = np_
    if decimate and decimate < 1.0:
        mod = o.modifiers.new("dec", 'DECIMATE')
        mod.ratio = decimate
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier=mod.name)
    paint(o, rock_paint_fn(seed))
    return finish(o, "vc", auto_angle=60)

def build_rock(name, seed, scale):
    # v42 convention: main rock origin z=0.18, mesh centred on origin
    parts = [sculpt_rock(name, (0, 0, 0.18), scale, seed,
                         subdiv=4, decimate=0.50)]
    rng = random.Random(int(seed*100))
    for i in range(2):  # satellite shards at the base
        a = rng.uniform(0, math.tau)
        r = rng.uniform(0.78, 1.02)
        s = rng.uniform(0.30, 0.46)
        parts.append(sculpt_rock(
            name+"_shard",
            (math.cos(a)*r*scale[0], math.sin(a)*r*scale[1],
             rng.uniform(-0.16, -0.02)),
            (s, s*rng.uniform(0.75, 1.0), s*0.72),
            seed + 3.7 + i*2.9, subdiv=2, decimate=0.85))
    return join_objs(parts, name)

# ---------- 2. TERRAIN ----------
def sd_rect(x, z, x0, x1, z0, z1):
    dx = max(x0-x, x-x1); dz = max(z0-z, z-z1)
    if dx <= 0 and dz <= 0: return max(dx, dz)
    return math.hypot(max(dx, 0), max(dz, 0))

def shore_sd(x, z):
    warp = frac_noise(Vector((x*0.08, z*0.08, 3.7)), 1.0, 3) * 2.2
    warp += frac_noise(Vector((x*0.21, z*0.21, 7.9)), 1.0, 3) * 0.85
    warp += mnoise.noise(Vector((x*0.55, z*0.55, 1.3))) * 0.28
    return sd_rect(x, z, -17, 17, -15.5, 31) + warp * 0.55

def terrain_h(x, z):
    sd = shore_sd(x, z)
    bump = frac_noise(Vector((x*0.55, z*0.55, 9.1)), 1.0, 4)
    yard = (abs(x) > 13.9 and z < 13.6) or z < -14.5
    if sd < -0.6:
        if yard and sd_rect(x, z, -17, 17, -15.5, 31) < -0.3:
            return 0.015 + bump * 0.05          # unchanged vs v42
        return -0.09                            # unchanged (under slab)
    if sd < 0.4:   # grass verge, mounded
        t = (sd + 0.6) / 1.0
        mound = frac_noise(Vector((x*0.8, z*0.8, 4.4)), 1.0, 3) * 0.045
        return (0.02 + bump * 0.07 + mound) * (1-t) + (-0.05) * t
    if sd < 2.6:   # sand slope into water (sea at -0.38)
        t = (sd - 0.4) / 2.2
        h = -0.05 - 0.55 * (t*t*(3-2*t)) + bump * 0.05 * t
        # intertidal sand ripples (diagonal, noise-warped)
        rip = math.sin((x*0.7 + z*1.15) * 5.2 +
                       frac_noise(Vector((x*0.4, z*0.4, 2.2)), 1.0, 2) * 3.0)
        h += rip * 0.016 * sstep(0.15, 0.45, t) * (1 - sstep(0.8, 1.0, t))
        # rock outcrops poking through the shore slope
        out = frac_noise(Vector((x*0.62, z*0.62, 12.7)), 1.0, 3)
        h += sstep(0.42, 0.78, out) * 0.16 * sstep(0.5, 1.1, sd) \
            * (1 - sstep(2.0, 2.6, sd))
        # tide-pool depressions
        pool = frac_noise(Vector((x*0.5, z*0.5, 15.1)), 1.0, 2)
        h -= sstep(0.48, 0.8, pool) * 0.07 * sstep(0.9, 1.5, sd) \
            * (1 - sstep(2.1, 2.6, sd))
        return h
    t = min(1.0, (sd - 2.6) / 4.5)  # seabed with dunes
    dune = math.sin((x*0.45 - z*0.8) * 1.9 +
                    frac_noise(Vector((x*0.25, z*0.25, 6.6)), 1.0, 2) * 2.0)
    return -0.60 - 0.95 * t + bump * 0.12 + dune * 0.045 * t

def terrain_paint(x, y, z, n):
    gz = -y
    nn = frac_noise(Vector((x*0.7, gz*0.7, 5.5)), 1.0, 4) * 0.5 + 0.5
    nn2 = mnoise.noise(Vector((x*3.1, gz*3.1, 1.2))) * 0.5 + 0.5
    speck = mnoise.noise(Vector((x*14, gz*14, 0.7))) * 0.5 + 0.5
    steep = 1 - sstep(0.55, 0.88, n.z)          # exposed rock on slopes
    if z > -0.04:  # grass: patchy, dry straw, clover-dark patches
        base = (0.12+0.10*nn, 0.28+0.13*nn, 0.09+0.04*nn2)
        dry = sstep(0.62, 0.85, nn) * 0.75
        c = mix(base, (0.42, 0.40, 0.20), dry * 0.5)
        c = mix(c, (0.10, 0.26, 0.10), sstep(0.68, 0.9, nn2) * 0.4)
        c = tuple(v * (0.88 + 0.24*speck) for v in c)
    elif z > -0.30:  # dry -> wet sand
        t = (-0.04 - z) / 0.26
        c = (0.78-0.30*t+0.05*nn2, 0.68-0.27*t+0.04*nn2, 0.50-0.20*t)
        c = tuple(v * (0.90 + 0.18*speck) for v in c)
        c = mix(c, (0.85, 0.80, 0.70), sstep(0.86, 0.97, speck) * 0.5)  # shells
    elif z > -0.75:  # wet sand, algae, rock patches
        rock = sstep(0.52, 0.78, nn)
        c = mix((0.47, 0.40, 0.30), (0.33, 0.32, 0.30), rock)
        algae = sstep(0.58, 0.85,
                      frac_noise(Vector((x*1.1, gz*1.1, 8.8)), 1.0, 3)*0.5+0.5)
        c = mix(c, (0.20, 0.32, 0.18), algae * 0.45)
        c = tuple(v * (0.88 + 0.22*speck) for v in c)
    else:  # seabed
        c = (0.15+0.06*nn, 0.23+0.06*nn, 0.20+0.03*nn2)
        c = mix(c, (0.30, 0.34, 0.26), sstep(0.6, 0.9, nn2) * 0.4)
    if steep > 0 and z <= -0.04:  # slope-exposed rock overrides sand
        c = mix(c, (0.34, 0.32, 0.30), steep * 0.8)
    # wet waterline band + baked foam speckle at sea level -0.38
    wet = 1 - sstep(0.0, 0.16, abs(z + 0.40))
    c = tuple(v * (1 - 0.30*wet) for v in c)
    foam = sstep(0.62, 0.92, speck) * (1 - sstep(0.015, 0.07, abs(z + 0.385)))
    c = mix(c, (0.92, 0.95, 0.94), foam * 0.75)
    return c

def build_terrain():
    NX, NZ = 104, 136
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
    me = bpy.data.meshes.new("terrain"); me.from_pydata(verts, [], faces)
    me.update()
    o = bpy.data.objects.new("terrain", me); scene.collection.objects.link(o)
    paint(o, terrain_paint); finish(o, "vc")
    parts = [o]
    rng = random.Random(4301)
    # pebbles + seaweed clumps scattered on the shore slope (joined in,
    # so the v42 JS that adds only the 'terrain' node still shows them)
    placed = 0; tries = 0
    while placed < 110 and tries < 4000:
        tries += 1
        x = rng.uniform(-22, 22); gz = rng.uniform(-21, 36.5)
        sd = shore_sd(x, gz)
        if not (0.7 < sd < 3.0): continue
        h = terrain_h(x, gz)
        s = rng.uniform(0.07, 0.20)
        grey = rng.uniform(0.34, 0.58)
        parts.append(plain_blob(
            "pebble", (x, -gz, h + s*0.25),
            (s, s*rng.uniform(0.7, 1.0), s*0.62),
            (grey, grey*0.97, grey*0.92), seed=rng.uniform(0, 50),
            subdiv=1, amp=0.38, flat=True))
        placed += 1
    placed = 0; tries = 0
    while placed < 46 and tries < 4000:
        tries += 1
        x = rng.uniform(-22, 22); gz = rng.uniform(-21, 36.5)
        sd = shore_sd(x, gz)
        if not (1.2 < sd < 3.2): continue
        h = terrain_h(x, gz)
        if h > -0.22: continue
        s = rng.uniform(0.16, 0.34)
        parts.append(plain_blob(
            "seaweed", (x, -gz, h + 0.015),
            (s, s*rng.uniform(0.7, 1.1), s*0.22),
            (0.13, 0.24, 0.12), seed=rng.uniform(0, 50),
            subdiv=1, amp=0.45))
        placed += 1
    # driftwood logs on the south + west shore
    for (lx, lz, ang, ln) in [(9.5, 34.2, 0.5, 2.6), (-19.8, 20.0, 1.25, 2.1)]:
        h = terrain_h(lx, lz)
        dx, dz = math.cos(ang)*ln/2, math.sin(ang)*ln/2
        pts = [(lx-dx, -(lz-dz), terrain_h(lx-dx, lz-dz)+0.10),
               (lx, -lz, h+0.13),
               (lx+dx, -(lz+dz), terrain_h(lx+dx, lz+dz)+0.09)]
        def log_paint(x, y, z, n, _s=lx):
            streak = mnoise.noise(Vector((x*2.5+_s, y*2.5, z*9))) * 0.5+0.5
            c = mix((0.42, 0.36, 0.29), (0.62, 0.57, 0.49), streak)
            wet = 1 - sstep(-0.35, -0.05, z)
            return tuple(v*(1-0.4*wet) for v in c)
        parts.append(tube("driftwood", pts, [0.085, 0.115, 0.07],
                          (0.5, 0.44, 0.37), sides=9,
                          paint_fn=log_paint, ridge=0.16, seed=lx))
    return join_objs(parts, "terrain")

# ---------- 3. VEGETATION ----------
def bark_paint(seed, base=(0.34, 0.25, 0.17)):
    def fn(x, y, z, n):
        fiss = mnoise.noise(Vector((x*7+seed, y*7, z*1.1))) * 0.5 + 0.5
        moss = sstep(0.62, 0.85,
                     frac_noise(Vector((x*2.6+seed, y*2.6, z*2.6)), 1.0, 2)*0.5+0.5) \
            * (1 - sstep(0.4, 1.6, z))
        c = tuple(v * (0.55 + 0.65*fiss) for v in base)
        c = mix(c, (0.22, 0.34, 0.16), moss * 0.55)
        c = tuple(v * (0.78 + 0.22*sstep(0.0, 0.8, z)) for v in c)
        return c
    return fn

def build_tree(name, seed, lean=0.12, canopy_rgb=(0.19, 0.40, 0.15), h=4.6):
    rng = random.Random(seed)
    parts = []
    top = Vector((lean*h*0.4, 0, h*0.62))
    trunk_pts = [(0, 0, -0.12), (lean*0.35, 0.06, h*0.22),
                 (lean*0.75, -0.05, h*0.42), (lean*1.05, 0.03, h*0.55),
                 tuple(top)]
    parts.append(tube(name+"_trunk", trunk_pts,
                      [0.29, 0.22, 0.165, 0.12, 0.08], (0.34, 0.25, 0.17),
                      sides=14, paint_fn=bark_paint(seed), ridge=0.13,
                      seed=seed))
    for k in range(6):  # root flare
        a = k/6*math.tau + seed
        parts.append(tube(name+"_root",
            [(0, 0, 0.34), (math.cos(a)*0.30, math.sin(a)*0.30, 0.10),
             (math.cos(a)*0.48, math.sin(a)*0.48, -0.04)],
            [0.10, 0.06, 0.025], (0.34, 0.25, 0.17), sides=7,
            paint_fn=bark_paint(seed+1), ridge=0.1, seed=seed+k))
    centers = []
    for k in range(7):
        a = k/7*math.tau + rng.uniform(-0.3, 0.3)
        r = rng.uniform(0.95, 1.55)
        end = top + Vector((math.cos(a)*r, math.sin(a)*r,
                            rng.uniform(0.45, 1.3)))
        mid = top + Vector((math.cos(a)*r*0.45, math.sin(a)*r*0.45, 0.38))
        parts.append(tube(name+"_branch", [tuple(top), tuple(mid), tuple(end)],
                          [0.065, 0.042, 0.02], (0.34, 0.25, 0.17), sides=8,
                          paint_fn=bark_paint(seed+2), ridge=0.08, seed=seed+k*3))
        centers.append(end)
    centers.append(top + Vector((0, 0, 1.4)))
    for i, c in enumerate(centers):
        s = rng.uniform(0.82, 1.18)
        tint = tuple(min(1.0, v*rng.uniform(0.88, 1.14)) for v in canopy_rgb)
        parts.append(leaf_blob(name+"_canopy", tuple(c),
                               (s, s*0.92, s*0.76), tint,
                               seed=seed+i*3.1, subdiv=3, amp=0.36))
        for j in range(3):  # satellite puffs: silhouette breakup
            off = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1),
                          rng.uniform(-0.45, 0.65))) * s * 0.92
            ss = s * rng.uniform(0.32, 0.52)
            twig_end = c + off
            parts.append(tube(name+"_twig",
                              [tuple(c), tuple(twig_end)],
                              [0.022, 0.010], (0.34, 0.25, 0.17), sides=5,
                              paint_fn=bark_paint(seed+3)))
            parts.append(leaf_blob(name+"_puff", tuple(twig_end),
                                   (ss, ss, ss*0.8), tint,
                                   seed=seed+i*7+j*11.3, subdiv=2, amp=0.40))
    return join_objs(parts, name)

def build_palm(name, seed):
    rng = random.Random(seed)
    parts = []
    # ringed, gently curving trunk (radius modulated per ring)
    pts, radii = [], []
    for i in range(11):
        t = i / 10
        pts.append((0.95*t*t + 0.1*t, 0.1*t, -0.1 + 4.8*t))
        radii.append((0.175 - 0.085*t) * (1 + 0.10*math.sin(t*46)))
    def palm_bark(x, y, z, n):
        ring = 0.5 + 0.5*math.sin(z*9.6)
        c = mix((0.38, 0.30, 0.21), (0.55, 0.46, 0.34), ring)
        fib = mnoise.noise(Vector((x*9+seed, y*9, z*2))) * 0.5+0.5
        c = tuple(v*(0.75+0.4*fib) for v in c)
        moss = (1 - sstep(0.2, 1.4, z)) * 0.4
        return mix(c, (0.24, 0.36, 0.17), moss)
    parts.append(tube(name+"_trunk", pts, radii, (0.45, 0.36, 0.26),
                      sides=12, paint_fn=palm_bark, ridge=0.05, seed=seed))
    crown = Vector(pts[-1]) + Vector((0.10, 0, 0.16))
    # crown shaft bulb
    parts.append(plain_blob(name+"_shaft", tuple(crown+Vector((-0.02, 0, -0.10))),
                            (0.20, 0.20, 0.30), (0.36, 0.42, 0.22),
                            seed=seed, subdiv=2, amp=0.12))
    def frond(a, L, rise, droop, base, tip, w0=0.45):
        fpts, fw = [], []
        SEG = 8
        for s_ in range(SEG+1):
            t = s_/SEG
            fpts.append(tuple(crown + Vector((
                math.cos(a)*L*t, math.sin(a)*L*t,
                math.sin(t*2.2)*rise - droop*t*t))))
            serr = 1.0 if s_ % 2 == 0 else 0.84   # leaflet serration
            fw.append(w0*(1-t*0.85)*(0.45+0.55*math.sin(min(1, t*1.15)*math.pi))
                      * serr)
        return strip(name+"_frond", fpts, fw, base, tip, fold=0.58)
    for k in range(13):   # upper tier, more upright
        a = k/13*math.tau + rng.uniform(-0.1, 0.1)
        parts.append(frond(a, rng.uniform(1.9, 2.4), rng.uniform(0.55, 0.8),
                           rng.uniform(0.55, 0.85),
                           (0.12, 0.34, 0.13), (0.27, 0.50, 0.17)))
    for k in range(12):   # lower tier, drooping
        a = k/12*math.tau + 0.26 + rng.uniform(-0.1, 0.1)
        parts.append(frond(a, rng.uniform(2.1, 2.6), rng.uniform(0.25, 0.45),
                           rng.uniform(1.25, 1.65),
                           (0.10, 0.30, 0.11), (0.23, 0.45, 0.15)))
    for k in range(5):    # dead hanging fronds
        a = k/5*math.tau + rng.uniform(-0.3, 0.3)
        parts.append(frond(a, rng.uniform(1.1, 1.5), 0.02,
                           rng.uniform(1.5, 1.9),
                           (0.45, 0.34, 0.18), (0.58, 0.45, 0.24), w0=0.20))
    for k in range(7):    # coconuts
        a = k/7*math.tau
        parts.append(plain_blob(name+"_nut",
            tuple(crown+Vector((math.cos(a)*0.24, math.sin(a)*0.24, -0.26))),
            (0.115, 0.115, 0.14), (0.36, 0.31, 0.15),
            seed=seed+k, subdiv=2, amp=0.08))
    return join_objs(parts, name)

def build_bush(name, seed, rgb=(0.17, 0.38, 0.14)):
    rng = random.Random(seed)
    parts = []
    for i in range(11):
        a = i/10*math.tau
        r = 0.36 if i else 0.0
        s = rng.uniform(0.30, 0.46) if i else 0.48
        z = 0.34 if i == 0 else rng.uniform(0.30, 0.48)
        tint = tuple(min(1.0, v*rng.uniform(0.85, 1.18)) for v in rgb)
        parts.append(leaf_blob(name+"_b",
                     (math.cos(a)*r, math.sin(a)*r, z),
                     (s, s, s*0.95), tint, seed=seed+i*2.3,
                     subdiv=2, amp=0.38))
    for i in range(14):  # tiny flower dots in the foliage
        a = rng.uniform(0, math.tau); r = rng.uniform(0.15, 0.62)
        parts.append(plain_blob(name+"_dot",
            (math.cos(a)*r, math.sin(a)*r, rng.uniform(0.42, 0.72)),
            (0.035, 0.035, 0.03),
            rng.choice([(0.88, 0.55, 0.62), (0.94, 0.90, 0.85),
                        (0.90, 0.72, 0.30)]),
            seed=seed+i, subdiv=1, amp=0.1, mat="leaf"))
    return join_objs(parts, name)

def build_flowerbed(name, seed):
    rng = random.Random(seed)
    def soil_paint(x, y, z, n):
        sp = mnoise.noise(Vector((x*11+seed, y*11, z*11))) * 0.5+0.5
        c = mix((0.20, 0.14, 0.09), (0.34, 0.25, 0.16), sp)
        c = mix(c, (0.45, 0.38, 0.30), sstep(0.85, 0.97, sp)*0.6)  # grit
        return c
    parts = [box(name+"_soil", (0, 0, 0.16), (2.4, 0.85, 0.32),
                 (0.24, 0.17, 0.11), bevel=0.05, paint_fn=soil_paint)]
    for i in range(14):  # edging stones, chunkier (subdiv1, flat)
        x = -1.15 + i*0.177
        for sy in (-0.48, 0.48):
            g = rng.uniform(0.42, 0.62)
            parts.append(plain_blob(name+"_stone",
                (x+rng.uniform(-0.02, 0.02), sy, 0.10),
                (0.115, 0.105, 0.095), (g, g*0.97, g*0.92),
                seed=seed+i*3+sy, subdiv=1, amp=0.42, flat=True))
    for i in range(11):   # greenery puffs along the bed (not stretched)
        x = -1.08 + i*0.216
        s = rng.uniform(0.23, 0.32)
        parts.append(leaf_blob(name+"_greenery",
                     (x, rng.uniform(-0.14, 0.14), 0.42),
                     (s*1.25, s, s*0.78), (0.19, 0.42, 0.16),
                     seed=seed+5+i*4.1, subdiv=2, amp=0.46))
    cols = [(0.85, 0.30, 0.32), (0.92, 0.72, 0.25), (0.88, 0.55, 0.75),
            (0.95, 0.92, 0.88), (0.55, 0.45, 0.85), (0.92, 0.45, 0.20)]
    for i in range(84):
        x = rng.uniform(-1.12, 1.12); y = rng.uniform(-0.33, 0.33)
        z = rng.uniform(0.50, 0.70)
        parts.append(cyl(name+"_stem", (x, y, z-0.15), 0.011, 0.32,
                         (0.2, 0.42, 0.16), mat="leaf", verts=5))
        col = cols[i % len(cols)]
        def flower_paint(px, py, pz, n, _c=col, _z=z):
            if pz > _z + 0.022:   # pale/yellow centre on top
                return mix(_c, (0.96, 0.85, 0.40), 0.55)
            return tuple(v*0.85 for v in _c)
        parts.append(plain_blob(name+"_flower", (x, y, z),
                     (0.05, 0.05, 0.04), col, seed=i,
                     subdiv=1, amp=0.18, paint_fn=flower_paint))
    return join_objs(parts, name)

def build_grass_tuft(name, seed):
    rng = random.Random(seed)
    parts = []
    for i in range(11):
        a = rng.uniform(0, math.tau); r = rng.uniform(0, 0.14)
        bx, by = math.cos(a)*r, math.sin(a)*r
        lean = rng.uniform(0.08, 0.32); la = rng.uniform(0, math.tau)
        h = rng.uniform(0.34, 0.60)
        pts = [(bx, by, 0),
               (bx+math.cos(la)*lean*0.35, by+math.sin(la)*lean*0.35, h*0.55),
               (bx+math.cos(la)*lean, by+math.sin(la)*lean, h)]
        dry = rng.random() < 0.18
        if dry:
            base, tip = (0.36, 0.34, 0.16), (0.62, 0.56, 0.30)
        else:
            g = rng.uniform(0.85, 1.2)
            base = (0.10*g, 0.28*g, 0.08*g)
            tip = (0.34*g, 0.58*g, 0.20*g)
        parts.append(strip(name+"_blade", pts, [0.052, 0.036, 0.005],
                           base, tip, fold=0.5))
    return join_objs(parts, name)


# ---------- 4. FACADE SOFT (split from v42 joined nodes for Sculta) ----------
# Sculta provides awning_frame / ramp_rail skeletons only; canvas and
# wedge live in v42 joined awning/ramp nodes and cannot be separated
# there. These reproduce the v42 canvas/valance and wedge/strips
# EXACTLY (same origin/coords) as standalone nodes so parent can pair
# them with the Sculta skeletons without z-fighting duplicates.
# parapet/mullion retained same-name as fallback nodes.
def build_awning_canvas(name):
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
    parts.append(box(name+"_valance", (0, 1.72, -0.30), (12, 0.04, 0.34),
                     (0.10, 0.42, 0.44), mat="paint", bevel=0.01))
    return join_objs(parts, name)

def build_ramp_wedge(name):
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
    return join_objs(parts, name)

def build_parapet(name):
    parts = [box(name+"_wall", (0, 0, 0.32), (6, 0.24, 0.64),
                 (0.66, 0.64, 0.60), bevel=0.015),
             box(name+"_cap", (0, 0, 0.68), (6, 0.36, 0.09),
                 (0.52, 0.51, 0.49), mat="paint", bevel=0.02)]
    for i in range(5):
        parts.append(box(name+"_seam", (-2.4+i*1.2, 0.125, 0.32),
                         (0.025, 0.012, 0.6), (0.38, 0.37, 0.35), bevel=0.002))
    return join_objs(parts, name)

def build_mullions(name):
    parts = [box(name+"_post", (0, 0, 1.55), (0.07, 0.09, 3.1),
                 (0.22, 0.24, 0.27), mat="metal", bevel=0.008)]
    for z in (0.55, 1.55, 2.55):
        parts.append(box(name+"_rail", (0.75, 0, z), (1.5, 0.07, 0.06),
                         (0.22, 0.24, 0.27), mat="metal", bevel=0.006))
    return join_objs(parts, name)

# ---------- build ----------
GROUPS = {}
def reg(group, obj):
    GROUPS.setdefault(group, []).append(obj)
    bb = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
    dims = tuple(round(max(v[i] for v in bb) - min(v[i] for v in bb), 2)
                 for i in range(3))
    print(f"{obj.name}: {tris(obj)} tris bbox{dims} loc{tuple(round(v,2) for v in obj.location)}")
    return obj

reg("terrain", build_terrain())
for i, (s, sc) in enumerate([(1.7, (1.0, 0.85, 0.7)), (4.2, (1.3, 1.0, 0.8)),
                             (8.9, (0.8, 0.7, 0.55))]):
    reg("terrain", build_rock(f"rock_{'abc'[i]}", s, sc))

reg("vegetation", build_tree("tree_a", 11, lean=0.10))
reg("vegetation", build_tree("tree_b", 23, lean=-0.16,
                             canopy_rgb=(0.23, 0.44, 0.14), h=5.3))
reg("vegetation", build_palm("palm", 31))
reg("vegetation", build_bush("bush", 41))
reg("vegetation", build_flowerbed("flowerbed", 53))
reg("vegetation", build_grass_tuft("grass_tuft", 61))

reg("facade_soft", build_awning_canvas("awning_canvas"))
reg("facade_soft", build_ramp_wedge("ramp_wedge"))
reg("facade_soft", build_parapet("parapet"))
reg("facade_soft", build_mullions("mullion"))

# placed-tris estimate with v42 integration placement counts
PLACED = {"terrain": 1, "rock_a": 22, "rock_b": 21, "rock_c": 21,
          "tree_a": 4, "tree_b": 4, "palm": 4, "bush": 5,
          "flowerbed": 4, "grass_tuft": 500}
tot = sum(tris(o) * PLACED.get(o.name, 0)
          for g in GROUPS.values() for o in g)
print(f"PLACED tris estimate (touch, grass=500): {tot}")
print(f"PLACED tris estimate (desktop, grass=1200): "
      f"{tot + tris(GROUPS['vegetation'][-1]) * 700}")

HOME = {o.name: o.location.copy() for g in GROUPS.values() for o in g}

def export_group(group, fname):
    bpy.ops.object.select_all(action='DESELECT')
    for o in GROUPS[group]:
        o.location = HOME[o.name]
        o.rotation_euler = (0, 0, 0)
        o.select_set(True)
    path = os.path.join(OUT, fname)
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB',
        use_selection=True, export_apply=True, export_yup=True,
        export_texcoords=False)
    print(f"EXPORT {fname} {os.path.getsize(path)} bytes")

def preview(fname, layout, cam_loc, cam_rot, ground_rgb=(0.32, 0.34, 0.30),
            ground_z=-0.02, water=False, sun_rot=(52, -125), sun_e=4.5):
    for g in GROUPS.values():
        for o in g:
            if o.name in layout:
                x, y, z, ry = layout[o.name]
                o.location = (x, y, z); o.rotation_euler = (0, 0, ry)
                o.hide_render = False
            else:
                o.hide_render = True
    extras = []
    bpy.ops.mesh.primitive_plane_add(size=90, location=(0, 0, ground_z))
    gnd = bpy.context.active_object; extras.append(gnd)
    gm = bpy.data.materials.new("gnd"); gm.use_nodes = True
    gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = \
        srgb(ground_rgb)
    gm.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 1
    gnd.data.materials.append(gm)
    if water:
        bpy.ops.mesh.primitive_plane_add(size=90, location=(0, 6.5, -0.38))
        w = bpy.context.active_object; extras.append(w)
        wm = bpy.data.materials.new("water"); wm.use_nodes = True
        bsdf = wm.node_tree.nodes["Principled BSDF"]
        bsdf.inputs["Base Color"].default_value = srgb((0.10, 0.32, 0.42))
        bsdf.inputs["Roughness"].default_value = 0.12
        w.data.materials.append(wm)
    sun_data = bpy.data.lights.new("sun", 'SUN')
    sun_data.energy = sun_e; sun_data.angle = 0.03
    sun = bpy.data.objects.new("sun", sun_data); scene.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(sun_rot[0]), 0, math.radians(sun_rot[1]))
    extras.append(sun)
    world = bpy.data.worlds.new("w"); scene.world = world; world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.55, 0.68, 0.85, 1); bg.inputs[1].default_value = 0.55
    cam_data = bpy.data.cameras.new("cam")
    cam = bpy.data.objects.new("cam", cam_data); scene.collection.objects.link(cam)
    cam.location = cam_loc; cam.rotation_euler = cam_rot
    extras.append(cam)
    scene.camera = cam
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 24
    scene.cycles.device = 'CPU'
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1100; scene.render.resolution_y = 688
    scene.render.filepath = os.path.join(SHOTS, fname)
    bpy.ops.render.render(write_still=True)
    print("PREVIEW", fname)
    for o in extras:
        bpy.data.objects.remove(o)
    for g in GROUPS.values():
        for o in g:
            o.location = HOME[o.name]; o.rotation_euler = (0, 0, 0)
            o.hide_render = False

if MODE in ("preview", "all"):
    # rock close-up on wet sand at the waterline, low sun for carving
    preview("blender43-rock.png",
        {"rock_a": (-1.55, 0, -0.16, 0.5), "rock_b": (0.75, 0.65, -0.24, 1.9),
         "rock_c": (2.35, -0.55, -0.10, 3.4)},
        (0.2, -5.4, 1.35), (math.radians(82), 0, math.radians(3)),
        ground_rgb=(0.52, 0.46, 0.36), ground_z=-0.55, water=True,
        sun_rot=(38, -118), sun_e=5.0)
    preview("blender43-vegetation.png",
        {"tree_a": (-4.5, 0, 0, 0.4), "tree_b": (0.5, 1.5, 0, -0.7),
         "palm": (5.0, 0, 0, 2.6), "bush": (-2.2, -2.6, 0, 0),
         "flowerbed": (1.8, -2.8, 0, 0.15), "grass_tuft": (-0.6, -3.4, 0, 0),
         "rock_a": (4.2, -2.8, -0.25, 0.5), "rock_b": (6.0, -2.2, -0.25, 1.9)},
        (0, -17, 6.5), (math.radians(72), 0, 0))
    preview("blender43-terrain.png",
        {"terrain": (0, 7.75, 0, 0), "tree_a": (-15.3, 15.75, 0, 0.4),
         "tree_b": (15.4, 12.75, 0, 2.1), "palm": (15.9, -12.75, 0, 2.9),
         "rock_a": (19.4, -25.85, -0.3, 0.5), "rock_b": (-19.4, 1.75, -0.3, 1.9),
         "rock_c": (-8, -26.3, -0.25, 1.2)},
        (36, -48, 40), (math.radians(58.9), 0, math.radians(32.9)),
        ground_rgb=(0.10, 0.32, 0.42), ground_z=-0.38)
    preview("blender43-facade-soft.png",
        {"awning_canvas": (0, 1.8, 2.6, math.pi),
         "ramp_wedge": (-4.8, 0.6, 0, 2.8),
         "parapet": (-3.0, 3.4, 0, 0), "mullion": (6.2, -1.8, 0, 0)},
        (0, -16, 6.2), (math.radians(71), 0, 0))

if MODE in ("export", "all"):
    export_group("terrain", "terrain.glb")
    export_group("vegetation", "vegetation.glb")
    export_group("facade_soft", "facade_soft.glb")
    bpy.ops.wm.save_as_mainfile(
        filepath=os.path.join(ROOT, "blender", "outdoor43.blend"))
print("DONE", MODE)
