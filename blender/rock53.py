#!/usr/bin/env python3
"""v0.10.53 shore-rock realism (realism loop; next fakest system
named in v0.10.52 README: 岸邊礁石).

Audit: rock_a/b/c are v0.10.43 sculpted ico-spheres decimated to
776 tris each, auto-smooth 60deg, vertex colour only, sharing the
generic 'vc' material with tree trunks / facade parts. At placement
scale 0.55-2.05 they read as smooth brown mounds: rounded
silhouette, no fracture planes, no strata ledges visible, warm
brown tint like dirt, generic building-scale patina shader.

Fix (import-modify-export terrain.glb only; terrain mesh itself
untouched, same rock names/origins/scales/seeds as v0.10.43 so
placements, collision and layout are unchanged):
  - re-sculpt each rock from subdiv5 ico-sphere: stronger ridged
    displacement, carved joint grooves, strata terraces, plus
    random fracture planes that flatten facets into the form
    (jointed coastal rock, not a blob); decimate to ~1.7k tris
    per rock incl. satellite shards; auto-smooth 52deg so facet
    edges stay crisp.
  - repaint vertex colour: grey granite (less brown), strata
    banding, sun-bleached top, sage/orange lichen speckle on
    up-facing surfaces, dark wet band + algae + barnacle speckle
    near the waterline (same heights as v0.10.43).
  - dedicated material name 'rock53' so JS can give rocks their
    own world-space detail shader (grain/cracks/strata/wet
    sheen/snow) instead of the shared 'vc' patina.
Organic form = Blender per user tool split (Sculta has no noise
displacement; v0.10.43.1 rock trial conclusion stands).
Run: blender -b --python rock53.py
"""
import bpy, math, os, random
from mathutils import Vector, noise as mnoise

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "outdoor")
random.seed(53)

def clamp(v, a, b): return a if v < a else b if v > b else v
def sstep(a, b, v):
    t = clamp((v - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)
def mix(c1, c2, t):
    return tuple(c1[i] * (1 - t) + c2[i] * t for i in range(3))
def frac_noise(p, H=1.0, octaves=4):
    return mnoise.fractal(p, H, 2.0, octaves)
def srgb(c):
    return tuple(pow(max(0.0, min(1.0, v)), 2.2) for v in c) + (1.0,)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.join(OUT, "terrain.glb"))
objs = list(bpy.context.scene.objects)
terr = next(o for o in objs if o.name == "terrain")
print("terrain tris before", len(terr.data.polygons))
for o in objs:
    if o.name in ("rock_a", "rock_b", "rock_c"):
        bpy.data.objects.remove(o, do_unlink=True)

# dedicated rock material (vertex colour, matte)
mat = bpy.data.materials.new("rock53"); mat.use_nodes = True
bsdf = mat.node_tree.nodes["Principled BSDF"]
bsdf.inputs["Roughness"].default_value = 0.94
bsdf.inputs["Metallic"].default_value = 0.0
vcn = mat.node_tree.nodes.new("ShaderNodeVertexColor")
vcn.layer_name = "Col"
mat.node_tree.links.new(vcn.outputs["Color"], bsdf.inputs["Base Color"])

def paint(obj, fn):
    me = obj.data
    if "Col" not in me.color_attributes:
        me.color_attributes.new(name="Col", type='BYTE_COLOR', domain='POINT')
    attr = me.color_attributes["Col"]
    mw = obj.matrix_world
    for i, v in enumerate(me.vertices):
        p = mw @ v.co
        attr.data[i].color = srgb(fn(p.x, p.y, p.z, v.normal))
    return obj

def rock_paint_fn(seed):
    axis = Vector((0.38*math.sin(seed*1.7), 0.34*math.cos(seed*1.3), 1.0)).normalized()
    def fn(x, y, z, n):
        p = Vector((x, y, z))
        band = p.dot(axis) * 3.1 + frac_noise(
            Vector((x*1.4+seed, y*1.4, z*1.4)), 1.0, 3) * 0.55
        fr = band - math.floor(band)
        strata = sstep(0.0, 0.16, fr) * (1 - sstep(0.70, 0.95, fr))
        grain = frac_noise(Vector((x*4.2+seed, y*4.2, z*4.2)), 1.0, 4)*0.5+0.5
        speck = mnoise.noise(Vector((x*18+seed, y*18, z*18)))*0.5+0.5
        # grey granite, only a whisper of warm mineral tint
        light = (0.60, 0.59, 0.55); dark = (0.27, 0.27, 0.26)
        warm = (0.50, 0.46, 0.40)
        c = mix(dark, light, 0.22 + 0.58*strata)
        c = mix(c, warm, sstep(0.58, 0.88, grain) * 0.32)
        c = tuple(v * (0.80 + 0.34*grain) for v in c)
        # joint grooves / crevices (same ridged fields as sculpt)
        g = 1.0 - abs(frac_noise(Vector((x*2.9+seed, y*2.9, z*2.9)), 1.0, 3))
        c = tuple(v * (1 - 0.46*sstep(0.78, 0.97, g)) for v in c)
        g2 = 1.0 - abs(frac_noise(Vector((x*6.1+seed, y*6.1, z*6.1)), 1.0, 2))
        c = tuple(v * (1 - 0.26*sstep(0.82, 0.98, g2)) for v in c)
        # sun-bleached top, dark underside
        c = mix(c, (0.66, 0.65, 0.60), sstep(0.35, 0.95, n.z) * 0.38)
        c = tuple(v * (0.68 + 0.32*sstep(-0.8, 0.0, n.z)) for v in c)
        # lichen: sage patches + sparse orange dots, up-facing only
        lich = frac_noise(Vector((x*5.2+seed*2, y*5.2, z*5.2)), 1.0, 3)*0.5+0.5
        up = sstep(0.25, 0.75, n.z) * sstep(-0.05, 0.30, z)
        c = mix(c, (0.45, 0.52, 0.38), up * sstep(0.55, 0.80, lich) * 0.55)
        c = mix(c, (0.72, 0.45, 0.20),
                up * sstep(0.86, 0.97, speck) * sstep(0.45, 0.75, lich) * 0.65)
        # tide line: wet band, algae, barnacle speckle
        wet = 1 - sstep(-0.02, 0.14, z + (grain-0.5)*0.10)
        algae_n = frac_noise(Vector((x*3.4+seed*2, y*3.4, z*3.4)), 1.0, 3)*0.5+0.5
        algae = wet * sstep(0.38, 0.68, algae_n)
        c = tuple(v * (1 - 0.55*wet) for v in c)
        splash = sstep(0.02, 0.10, z) * (1 - sstep(0.18, 0.34, z))
        c = mix(c, (0.30, 0.38, 0.24), splash * sstep(0.4, 0.7, algae_n) * 0.45)
        c = mix(c, (0.11, 0.30, 0.12), algae * 0.82)
        barn = sstep(0.80, 0.95, speck) * sstep(0.30, 0.10, abs(z-0.10)) \
            if abs(z-0.10) < 0.30 else 0.0
        c = mix(c, (0.78, 0.75, 0.68), barn * 0.7)
        return c
    return fn

def sculpt_rock(name, loc, scale, seed, subdiv=5, target_tris=1300):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdiv, radius=1.0,
                                          location=loc)
    o = bpy.context.active_object; o.name = name
    o.scale = scale
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    o.select_set(False)
    axis = Vector((0.38*math.sin(seed*1.7), 0.34*math.cos(seed*1.3), 1.0)).normalized()
    shear = 0.16 * math.sin(seed*2.3)
    # fracture planes: jointed facets cut into the form
    rng = random.Random(int(seed*977))
    planes = []
    for _ in range(7):
        th = rng.uniform(0, math.tau); ph = rng.uniform(-0.5, 1.0)
        nrm = Vector((math.cos(th)*math.cos(ph), math.sin(th)*math.cos(ph),
                      math.sin(ph))).normalized()
        planes.append((nrm, rng.uniform(0.55, 0.92)))
    for v in o.data.vertices:
        p = v.co.copy()
        q = Vector((p.x+seed, p.y, p.z))
        large = frac_noise(q*0.85, 1.0, 4) * 0.34
        ridged = (1.0 - abs(frac_noise(q*1.7, 1.0, 4)) - 0.52) * 0.26
        groove = sstep(0.85, 0.985,
                       1.0 - abs(frac_noise(q*2.9, 1.0, 3))) * 0.10
        groove2 = sstep(0.82, 0.98,
                        1.0 - abs(frac_noise(q*5.6, 1.0, 2))) * 0.05
        band = p.dot(axis) * 3.1 + frac_noise(q*1.4, 1.0, 3) * 0.55
        fr = band - math.floor(band)
        ledge = ((fr/0.8) if fr < 0.8 else (1-(fr-0.8)/0.2)) * 0.085 - 0.042
        fine = frac_noise(q*7.5, 1.0, 3) * 0.045
        f = clamp(1.0 + large + ridged - groove - groove2 + ledge + fine,
                  0.50, 1.55)
        np_ = p * f
        np_.x += shear * np_.z
        # flatten against fracture planes (in scaled local space)
        for nrm, dist in planes:
            d = np_.dot(nrm) - dist * max(scale)
            if d > 0:
                np_ -= nrm * d * 0.88
        floor_z = -0.52 * scale[2] / max(scale) * 1.6
        if np_.z < floor_z:
            np_.z = floor_z + (np_.z - floor_z) * 0.18
        v.co = np_
    o.data.calc_loop_triangles()
    cur = len(o.data.loop_triangles)
    if cur > target_tris:
        mod = o.modifiers.new("dec", 'DECIMATE')
        mod.ratio = target_tris / cur
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier=mod.name)
    paint(o, rock_paint_fn(seed))
    if o.data.materials:
        o.data.materials[0] = mat
    else:
        o.data.materials.append(mat)
    bpy.ops.object.select_all(action='DESELECT')
    o.select_set(True); bpy.context.view_layer.objects.active = o
    try:
        bpy.ops.object.shade_auto_smooth(angle=math.radians(52))
    except Exception:
        bpy.ops.object.shade_flat()
    o.select_set(False)
    return o

def build_rock(name, seed, scale):
    parts = [sculpt_rock(name, (0, 0, 0.18), scale, seed,
                         subdiv=5, target_tris=1300)]
    rng = random.Random(int(seed*100))
    for i in range(2):
        a = rng.uniform(0, math.tau)
        r = rng.uniform(0.78, 1.02)
        s = rng.uniform(0.30, 0.46)
        parts.append(sculpt_rock(
            name+"_shard",
            (math.cos(a)*r*scale[0], math.sin(a)*r*scale[1],
             rng.uniform(-0.16, -0.02)),
            (s, s*rng.uniform(0.75, 1.0), s*0.72),
            seed + 3.7 + i*2.9, subdiv=3, target_tris=200))
    bpy.ops.object.select_all(action='DESELECT')
    for o in parts: o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    o = bpy.context.active_object; o.name = name; o.data.name = name
    o.data.calc_loop_triangles()
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    dims = tuple(round(max(v[i] for v in bb) - min(v[i] for v in bb), 2)
                 for i in range(3))
    print(f"{name}: {len(o.data.loop_triangles)} tris bbox{dims}")
    return o

rocks = []
for i, (s, sc) in enumerate([(1.7, (1.0, 0.85, 0.7)), (4.2, (1.3, 1.0, 0.8)),
                             (8.9, (0.8, 0.7, 0.55))]):
    rocks.append(build_rock(f"rock_{'abc'[i]}", s, sc))

for o in rocks:
    # re-apply after join: first shade_auto_smooth call can fall
    # back to flat while the smooth-by-angle asset still loads
    bpy.ops.object.select_all(action='DESELECT')
    o.select_set(True); bpy.context.view_layer.objects.active = o
    try:
        bpy.ops.object.shade_auto_smooth(angle=math.radians(52))
    except Exception:
        bpy.ops.object.shade_smooth()
    while o.data.uv_layers:
        o.data.uv_layers.remove(o.data.uv_layers[0])
bpy.ops.object.select_all(action='DESELECT')
terr.select_set(True)
for o in rocks: o.select_set(True)
path = os.path.join(OUT, "terrain.glb")
bpy.ops.export_scene.gltf(filepath=path, export_format='GLB',
                          use_selection=True, export_apply=True,
                          export_yup=True,
                          export_image_format='JPEG',
                          export_jpeg_quality=82)
# NOTE: no COLOR_0/1 swap (see grass472.py): importing the
# already-swapped GLB round-trips COLOR_0 as the lawn repaint.
print(f"EXPORT terrain.glb {os.path.getsize(path)} bytes")
