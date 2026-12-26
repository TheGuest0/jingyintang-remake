#!/usr/bin/env python3
"""v0.10.80 palm-frond realism (loop: next fakest named in
v0.10.78 README). Audit: palms read as spidery umbrellas --
22 fronds, leaflets are wide quad cards sampling the broadleaf
spray alpha texture, so most of each card is cut away and the
crown silhouette is sparse sticks. Real coconut palm: 30+
fronds in three tiers, each rib carrying dense pairs of narrow
V-folded leaflets that droop and twist, deep green at the base
to yellow-green tips, a hanging brown dead skirt, coconut
cluster under a green crown shaft.

Fix (import-modify-export vegetation.glb only; trees/bush/
flowerbed/grass untouched, palm same name/origin/trunk lean/
crown height so placements/collision/layout unchanged):
palm rebuilt -- ringed leaning trunk + root flare (vc), three
frond tiers (9 upright / 12 mid / 11 drooping) with rib tubes
(vc) and ~24 leaflet pairs per frond as solid V-fold bent
strips on a new 'palm80' material (no broadleaf alpha cutout;
JS palm80Inject adds wind/translucency/wet/snow), 7-frond dead
skirt, coconut cluster. Old palm mesh removed, not hidden.
Run: blender -b --python palm80.py
"""
import bpy, math, os, random
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "outdoor")

def mix(c1, c2, t): return tuple(c1[i] + (c2[i] - c1[i]) * t for i in range(3))
def srgb(c): return tuple(pow(max(0.0, min(1.0, v)), 2.2) for v in c) + (1.0,)
def sstep(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a))); return t * t * (3 - 2 * t)

class Builder:
    def __init__(self, name, mat):
        self.name, self.mat = name, mat
        self.verts, self.faces, self.cols = [], [], []
    def _v(self, p, c):
        self.verts.append(tuple(p)); self.cols.append(srgb(c))
        return len(self.verts) - 1
    def tube(self, pts, radii, sides, paint):
        rings = []
        for i, p in enumerate(pts):
            p = Vector(p)
            if i == 0: tang = (Vector(pts[1]) - p).normalized()
            elif i == len(pts) - 1: tang = (p - Vector(pts[i - 1])).normalized()
            else: tang = (Vector(pts[i + 1]) - Vector(pts[i - 1])).normalized()
            ref = Vector((0, 0, 1)) if abs(tang.z) < 0.9 else Vector((1, 0, 0))
            u = tang.cross(ref).normalized(); w = tang.cross(u).normalized()
            ring = []
            for j in range(sides):
                a = j / sides * math.tau
                q = p + (u * math.cos(a) + w * math.sin(a)) * radii[i]
                ring.append(self._v(q, paint(q)))
            rings.append(ring)
        for i in range(len(rings) - 1):
            for j in range(sides):
                j1 = (j + 1) % sides
                self.faces.append((rings[i][j], rings[i][j1], rings[i + 1][j1]))
                self.faces.append((rings[i][j], rings[i + 1][j1], rings[i + 1][j]))
    def blob(self, c, scale, rgb, seed):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.0,
                                              location=c)
        o = bpy.context.active_object; o.scale = scale
        bpy.context.view_layer.objects.active = o; o.select_set(True)
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        o.select_set(False)
        base = len(self.verts)
        for v in o.data.vertices:
            k = 0.82 + 0.36 * abs(math.sin(v.co.x * 7 + seed) *
                                  math.cos(v.co.y * 6 - seed))
            self._v(Vector(c) + Vector(v.co), tuple(min(1.0, x * k) for x in rgb))
        o.data.calc_loop_triangles()
        for tri in o.data.loop_triangles:
            self.faces.append(tuple(base + i for i in tri.vertices))
        bpy.data.objects.remove(o, do_unlink=True)
    def leaflet(self, base_p, direction, length, width, droop, twist,
                c_base, c_tip):
        """Solid V-fold strip: 3 rows (base/mid/tip), ridge raised."""
        d = Vector(direction).normalized()
        side = d.cross(Vector((0, 0, 1)))
        if side.length < 0.05: side = Vector((1, 0, 0))
        side.normalize()
        up = side.cross(d).normalized()
        rows = []
        for i, f in enumerate((0.0, 0.55, 1.0)):
            c = Vector(base_p) + d * (length * f)
            c.z -= droop * length * f * f
            # twist the V plane along the leaflet
            ca, sa = math.cos(twist * f), math.sin(twist * f)
            sdir = side * ca + up * sa
            udir = up * ca - side * sa
            w = width * (1.0 - 0.82 * f) * (0.55 + 0.45 * min(1.0, f * 3))
            col = mix(c_base, c_tip, f)
            rows.append((self._v(c - sdir * w - udir * w * 0.55, col),
                         self._v(c + udir * w * 0.35,
                                 tuple(min(1.0, v * 1.18) for v in col)),
                         self._v(c + sdir * w - udir * w * 0.55, col)))
        for i in range(2):
            for j in range(2):
                a, b = rows[i][j], rows[i][j + 1]
                a1, b1 = rows[i + 1][j], rows[i + 1][j + 1]
                self.faces.append((a, b, b1)); self.faces.append((a, b1, a1))
    def finish(self, mats):
        me = bpy.data.meshes.new(self.name)
        me.from_pydata(self.verts, [], self.faces); me.update()
        attr = me.color_attributes.new(name="Col", type='BYTE_COLOR',
                                       domain='POINT')
        for i, c in enumerate(self.cols):
            attr.data[i].color = c
        for poly in me.polygons:
            poly.use_smooth = True
        me.materials.append(mats[self.mat])
        o = bpy.data.objects.new(self.name, me)
        bpy.context.scene.collection.objects.link(o)
        return o

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.join(OUT, "vegetation.glb"))
keep = []
for o in list(bpy.context.scene.objects):
    if o.name == "palm":
        bpy.data.objects.remove(o, do_unlink=True)
        old = bpy.data.meshes.get("palm")
        if old:
            bpy.data.meshes.remove(old)
    else:
        keep.append(o)
print("KEEP", [o.name for o in keep])
palm_mat = bpy.data.materials["leaf"].copy()
palm_mat.name = "palm80"
mats = {"vc": bpy.data.materials["vc"], "palm80": palm_mat}

rng = random.Random(80080)
wood = Builder("palm_wood", "vc")
leaf = Builder("palm_leaf", "palm80")

# trunk: same lean/height as v0.10.47 palm, ringed bark + root flare
pts, radii = [], []
for i in range(13):
    t = i / 12
    pts.append((0.95 * t * t + 0.1 * t, 0.1 * t, -0.1 + 4.8 * t))
    r = (0.185 - 0.09 * t) * (1 + 0.09 * math.sin(t * 52))
    if t < 0.08: r *= 1.0 + (0.08 - t) * 4.5
    radii.append(r)
def palm_bark(p):
    ring = 0.5 + 0.5 * math.sin(p.z * 10.5)
    c = mix((0.34, 0.27, 0.19), (0.55, 0.46, 0.34), ring)
    fib = 0.5 + 0.5 * math.sin(p.x * 34 + p.y * 27 + p.z * 3)
    c = tuple(v * (0.74 + 0.42 * fib) for v in c)
    return mix(c, (0.22, 0.34, 0.16), (1 - sstep(0.2, 1.5, p.z)) * 0.45)
wood.tube(pts, radii, 12, palm_bark)
crown = Vector(pts[-1]) + Vector((0.10, 0, 0.16))
# green crown shaft + coconut cluster
wood.blob(crown + Vector((-0.02, 0, -0.10)), (0.20, 0.20, 0.34),
          (0.32, 0.42, 0.20), 7)
for k in range(9):
    a = k / 9 * math.tau + 0.2
    wood.blob(crown + Vector((math.cos(a) * 0.27, math.sin(a) * 0.27,
                              -0.34 - 0.07 * (k % 2))),
              (0.115, 0.115, 0.145),
              mix((0.36, 0.34, 0.15), (0.48, 0.40, 0.18), (k % 3) / 2), 20 + k)

GREEN = ((0.09, 0.20, 0.06), (0.17, 0.35, 0.11), (0.36, 0.49, 0.17))
DEAD = ((0.34, 0.25, 0.12), (0.47, 0.36, 0.17), (0.58, 0.46, 0.24))

def frond(a, L, rise, droop, palette, leaflet=0.78, pairs=24, dry=0.0):
    SEG = 10; rib = []
    for s_ in range(SEG + 1):
        t = s_ / SEG
        rib.append(crown + Vector((math.cos(a) * L * t, math.sin(a) * L * t,
                                   math.sin(t * 1.9) * rise - droop * t * t)))
    wood.tube(rib, [0.034 * (1 - 0.78 * i / SEG) for i in range(SEG + 1)],
              5, lambda p: mix(palette[0], (0.42, 0.40, 0.20), 0.35))
    side = Vector((-math.sin(a), math.cos(a), 0))
    tone = rng.uniform(0.88, 1.12)
    for s_ in range(pairs):
        t = 0.10 + 0.90 * s_ / (pairs - 1)
        ft = t * SEG; i0 = min(SEG - 1, int(ft)); fr = ft - i0
        p = rib[i0].lerp(rib[i0 + 1], fr)
        tang = (rib[i0 + 1] - rib[i0]).normalized()
        ll = leaflet * (0.42 + 0.72 * math.sin(min(1.0, t * 1.08) * math.pi)) \
            * (1 - t * 0.30) * rng.uniform(0.9, 1.1)
        for sgn in (-1, 1):
            d = (side * sgn * 0.94 + tang * 0.52
                 + Vector((0, 0, -0.16 - 0.42 * t))).normalized()
            lit = 0.25 + 0.75 * t
            cb = tuple(min(1.0, v * tone) for v in mix(palette[0], palette[1], lit))
            ct = tuple(min(1.0, v * tone) for v in mix(palette[1], palette[2], lit))
            if dry and rng.random() < dry:
                ct = mix(ct, (0.55, 0.43, 0.20), 0.7)
            leaf.leaflet(p, d, ll, 0.036 + 0.013 * math.sin(t * math.pi),
                         0.34 + 0.30 * t, sgn * rng.uniform(0.25, 0.6), cb, ct)

# three tiers: upright spear tier, mid tier, drooping lower tier
for k in range(9):
    frond(k / 9 * math.tau + rng.uniform(-.12, .12), rng.uniform(2.25, 2.65),
          rng.uniform(0.72, 0.98), rng.uniform(0.45, 0.65), GREEN,
          leaflet=0.72, dry=0.05)
for k in range(12):
    frond(k / 12 * math.tau + 0.26 + rng.uniform(-.1, .1),
          rng.uniform(2.5, 2.95), rng.uniform(0.55, 0.80),
          rng.uniform(0.85, 1.15), GREEN, leaflet=0.84, dry=0.10)
for k in range(11):
    frond(k / 11 * math.tau + 0.52 + rng.uniform(-.1, .1),
          rng.uniform(2.3, 2.7), rng.uniform(0.18, 0.38),
          rng.uniform(1.35, 1.70), GREEN, leaflet=0.78, dry=0.22)
# dead skirt hanging against the trunk
for k in range(7):
    frond(k / 7 * math.tau + rng.uniform(-.3, .3), rng.uniform(1.05, 1.4),
          0.0, rng.uniform(1.8, 2.2), DEAD, leaflet=0.42, pairs=16)

a_obj, b_obj = wood.finish(mats), leaf.finish(mats)
bpy.ops.object.select_all(action='DESELECT')
a_obj.select_set(True); b_obj.select_set(True)
bpy.context.view_layer.objects.active = a_obj
bpy.ops.object.join()
o = bpy.context.active_object; o.name = "palm"; o.data.name = "palm"
o.data.calc_loop_triangles()
print(f"palm: {len(o.data.loop_triangles)} tris")

objs = keep + [o]
bpy.ops.object.select_all(action='DESELECT')
for ob in objs:
    ob.select_set(True)
path = os.path.join(OUT, "vegetation.glb")
bpy.ops.export_scene.gltf(filepath=path, export_format='GLB',
                          use_selection=True, export_apply=True,
                          export_yup=True)
print("EXPORT", path, os.path.getsize(path), "bytes")
