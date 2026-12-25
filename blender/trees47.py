#!/usr/bin/env python3
"""v0.10.47 tree redesign for jingyintang (user: 「樹重新設計」).

Old vegetation (v0.10.43) canopies were displaced ico-sphere blobs
(團簇基底) and palm fronds solid serrated strips. Redesign:
  - recursive branch structure (trunk -> leaders -> branches ->
    twigs, tapered, bark ridge + fissure/moss vertex colour)
  - canopy = dark inner core (occlusion/depth) + hundreds of bent
    leaf-spray cards on ellipsoid shells (outer sunlit yellow-green,
    inner deep shade), broken silhouette, see-through gaps
  - 3 tree variants: tree_a broadleaf round, tree_b conical
    evergreen tiers, tree_c flat-top umbrella pine; palm fronds
    rebuilt as rib + paired pinnate leaflets; bush = branchlets +
    leaf-card shell; flowerbed greenery cards; grass tuft kept.
Same object names (+tree_c), origins, material names (vc/leaf),
coordinate convention (Blender y = -game z, export_yup).
Exports assets/outdoor/vegetation.glb directly (old file replaced,
no leftover meshes). Preview: shots/blender47-trees.png.
Run: blender -b --python trees47.py -- [preview|export|all]
"""
import bpy, math, os, random, sys
from mathutils import Vector, noise as mnoise

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, "shots")
os.makedirs(SHOTS, exist_ok=True)
MODE = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "all"
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

def vc_mat(name, rough=0.9):
    m = bpy.data.materials.new(name); m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = rough
    vc = m.node_tree.nodes.new("ShaderNodeVertexColor")
    vc.layer_name = "Col"
    m.node_tree.links.new(vc.outputs["Color"], bsdf.inputs["Base Color"])
    return m
MAT = {"vc": vc_mat("vc", 0.92), "leaf": vc_mat("leaf", 0.95)}

def srgb(c):
    return tuple(pow(max(0.0, min(1.0, v)), 2.2) for v in c) + (1.0,)
def clamp(v, a, b): return a if v < a else b if v > b else v
def sstep(a, b, v):
    t = clamp((v - a) / (b - a), 0.0, 1.0); return t * t * (3 - 2 * t)
def mix(c1, c2, t): return tuple(c1[i] * (1 - t) + c2[i] * t for i in range(3))

class Builder:
    """Collect verts/faces/colours, emit one mesh object."""
    def __init__(self, name, mat):
        self.name, self.mat = name, mat
        self.verts, self.faces, self.cols, self.uvs = [], [], [], []
    def _v(self, p, c, uv=(0.5, 0.5)):
        self.verts.append(tuple(p)); self.cols.append(srgb(c))
        self.uvs.append(uv)
        return len(self.verts) - 1
    def tube(self, pts, radii, sides, color_fn, ridge=0.0, seed=0.0):
        pts = [Vector(p) for p in pts]; rings = []
        for i, p in enumerate(pts):
            if i == 0: t = (pts[1] - pts[0]).normalized()
            elif i == len(pts) - 1: t = (pts[-1] - pts[-2]).normalized()
            else: t = (pts[i + 1] - pts[i - 1]).normalized()
            ref = Vector((0, 0, 1)) if abs(t.z) < 0.9 else Vector((1, 0, 0))
            u = t.cross(ref).normalized(); v = t.cross(u).normalized()
            ring = []
            for j in range(sides):
                a = j / sides * math.tau; r = radii[i]
                if ridge:
                    r *= 1.0 + ridge * mnoise.noise(Vector(
                        (math.cos(a) * 2.4 + seed, math.sin(a) * 2.4, p.z * 1.7)))
                q = p + (u * math.cos(a) + v * math.sin(a)) * r
                ring.append(self._v(q, color_fn(q)))
            rings.append(ring)
        for i in range(len(pts) - 1):
            for j in range(sides):
                a, b = rings[i][j], rings[i][(j + 1) % sides]
                self.faces.append((a, b, rings[i + 1][(j + 1) % sides],
                                   rings[i + 1][j]))
    def card(self, c, normal, up_hint, length, width, c_base, c_tip, fold=0.35):
        """Bent leaf-spray card: notched diamond, raised midrib."""
        n = Vector(normal).normalized()
        up = Vector(up_hint) - n * Vector(up_hint).dot(n)
        if up.length < 0.05: up = Vector((0, 0, 1)) - n * n.z
        up.normalize(); side = n.cross(up).normalized()
        c = Vector(c); L, W = length / 2, width / 2
        outline = [(0, L), (W, L * 0.34), (W * 0.72, -L * 0.42), (0, -L),
                   (-W * 0.72, -L * 0.42), (-W, L * 0.34)]
        idx = []
        for sx, sy in outline:
            t = sy / L * 0.5 + 0.5
            p = c + side * sx + up * sy - n * (abs(sx) * fold)
            idx.append(self._v(p, mix(c_base, c_tip, t),
                               (sx / W * 0.5 + 0.5, sy / L * 0.5 + 0.5)))
        ctr = self._v(c + n * (width * 0.10), mix(c_base, c_tip, 0.55))
        for j in range(6):
            self.faces.append((ctr, idx[j], idx[(j + 1) % 6]))

    def quad_card(self, c, normal, up_hint, length, width, c_base, c_tip):
        """Tapered 2-tri leaflet (palm)."""
        n = Vector(normal).normalized()
        up = Vector(up_hint) - n * Vector(up_hint).dot(n)
        if up.length < 0.05: up = Vector((0, 0, 1)) - n * n.z
        up.normalize(); side = n.cross(up).normalized()
        c = Vector(c); L, W = length / 2, width / 2
        pts = [(-W, -L, c_base, (0.28, 0.0)), (W, -L, c_base, (0.72, 0.0)),
               (W * 0.25, L, c_tip, (0.62, 1.0)),
               (-W * 0.25, L, c_tip, (0.38, 1.0))]
        idx = [self._v(c + side * sx + up * sy - n * abs(sx) * 0.4, col, uv)
               for sx, sy, col, uv in pts]
        self.faces.append((idx[0], idx[1], idx[2]))
        self.faces.append((idx[0], idx[2], idx[3]))
    def blob(self, c, scale, rgb, seed, subdiv=2, amp=0.30):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdiv, radius=1.0,
                                              location=c)
        o = bpy.context.active_object; o.scale = scale
        bpy.context.view_layer.objects.active = o; o.select_set(True)
        bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
        o.select_set(False)
        base = len(self.verts)
        for v in o.data.vertices:
            p = Vector(v.co)
            d = 1.0 + mnoise.fractal(
                Vector((p.x * 1.6 + seed, p.y * 1.6, p.z * 1.6)), 1.0, 2.0, 4) * amp
            q = Vector(c) + p * d  # p is local (scaled), c is centre
            k = 0.75 + 0.45 * (mnoise.noise(
                Vector((q.x * 4 + seed, q.y * 4, q.z * 4))) * 0.5 + 0.5)
            self._v(q, tuple(min(1.0, x * k) for x in rgb))
        o.data.calc_loop_triangles()
        for tri in o.data.loop_triangles:
            self.faces.append(tuple(base + i for i in tri.vertices))
        bpy.data.objects.remove(o, do_unlink=True)
    def finish(self, smooth=True):
        me = bpy.data.meshes.new(self.name)
        me.from_pydata(self.verts, [], self.faces); me.update()
        attr = me.color_attributes.new(name="Col", type='BYTE_COLOR',
                                       domain='POINT')
        for i, c in enumerate(self.cols):
            attr.data[i].color = c
        uv = me.uv_layers.new(name="UVMap")
        for loop in me.loops:
            uv.data[loop.index].uv = self.uvs[loop.vertex_index]
        me.materials.append(MAT[self.mat])
        o = bpy.data.objects.new(self.name, me)
        scene.collection.objects.link(o)
        bpy.ops.object.select_all(action='DESELECT')
        o.select_set(True); bpy.context.view_layer.objects.active = o
        bpy.ops.object.shade_smooth() if smooth else bpy.ops.object.shade_flat()
        o.select_set(False)
        return o

def bark_fn(seed, base=(0.31, 0.24, 0.18)):
    def fn(p):
        fiss = mnoise.noise(Vector((p.x * 7 + seed, p.y * 7, p.z * 1.1))) * 0.5 + 0.5
        moss = sstep(0.62, 0.85, mnoise.fractal(
            Vector((p.x * 2.6 + seed, p.y * 2.6, p.z * 2.6)), 1.0, 2.0, 2) * 0.5 + 0.5) \
            * (1 - sstep(0.4, 1.6, p.z))
        c = tuple(v * (0.52 + 0.68 * fiss) for v in base)
        c = mix(c, (0.22, 0.34, 0.16), moss * 0.55)
        return tuple(v * (0.76 + 0.24 * sstep(0.0, 0.8, p.z)) for v in c)
    return fn

def leaf_cards(b, rng, center, radii, count, palette, size=(0.34, 0.58),
               shell=(0.45, 1.0), up_bias=0.35):
    """Cards on an ellipsoid shell; depth-graded colour."""
    dark, mid, sun = palette
    c = Vector(center)
    for _ in range(count):
        # random direction, slight upward bias for lit top
        z = rng.uniform(-1, 1); a = rng.uniform(0, math.tau)
        r = math.sqrt(max(0.0, 1 - z * z))
        d = Vector((r * math.cos(a), r * math.sin(a), z))
        t = rng.uniform(*shell)
        p = c + Vector((d.x * radii[0], d.y * radii[1], d.z * radii[2])) * t
        # clumping: pull toward noise cells so gaps open between sprays
        cl = mnoise.noise(Vector((p.x * 1.9, p.y * 1.9, p.z * 1.9)))
        if cl < -0.28 and rng.random() < 0.75:
            continue
        n = (d + Vector((rng.uniform(-.5, .5), rng.uniform(-.5, .5),
                         rng.uniform(-.4, .4)))).normalized()
        up = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1),
                     up_bias + rng.uniform(0, 0.8)))
        depth = (t - shell[0]) / max(0.01, shell[1] - shell[0])
        lit = clamp(depth * 0.75 + max(0.0, d.z) * 0.45, 0, 1)
        base = mix(dark, mid, lit)
        tip = mix(mid, sun, lit * rng.uniform(0.5, 1.0))
        L = rng.uniform(*size) * (0.8 + 0.45 * depth)
        b.card(p, n, up, L, L * rng.uniform(0.40, 0.62), base, tip)

def branch(b, rng, start, direction, length, radius, depth, seed,
           tips, spread=0.55, rise=0.25):
    """Recursive tapered branch; records twig tips for leaf clusters."""
    start, direction = Vector(start), Vector(direction).normalized()
    segs = 3; pts = [start]; p, d = start, direction
    for i in range(segs):
        d = (d + Vector((rng.uniform(-.16, .16), rng.uniform(-.16, .16),
                         rise * 0.35))).normalized()
        p = p + d * (length / segs); pts.append(p)
    radii = [radius * (1 - 0.62 * i / segs) for i in range(segs + 1)]
    b.tube(pts, radii, 8 if depth < 2 else 5, bark_fn(seed),
           ridge=0.10 if depth == 0 else 0.05, seed=seed + depth)
    if depth >= 3 or radius < 0.012:
        tips.append((p, d)); return
    n = 3 if depth < 2 else 2
    for k in range(n):
        nd = d.copy()
        axis = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1),
                       rng.uniform(-.4, .4)))
        if axis.length < 0.1: axis = Vector((1, 0, 0))
        nd.rotate(axis.normalized().to_track_quat('Z', 'Y').to_euler()
                  if False else _quat(axis, rng.uniform(spread * 0.5, spread)))
        branch(b, rng, p, nd, length * rng.uniform(0.58, 0.74),
               radius * 0.58, depth + 1, seed, tips, spread, rise)

def _quat(axis, angle):
    from mathutils import Quaternion
    return Quaternion(axis.normalized(), angle)

def trunk(b, rng, h, r0, lean, seed, base=(0.35, 0.26, 0.18)):
    pts = [(0, 0, -0.14), (lean * 0.3, 0.05, h * 0.35),
           (lean * 0.75, -0.04, h * 0.7), (lean, 0.02, h)]
    b.tube(pts, [r0, r0 * 0.84, r0 * 0.64, r0 * 0.46], 12,
           bark_fn(seed, base), ridge=0.18, seed=seed)
    for k in range(6):  # root flare
        a = k / 6 * math.tau + seed
        b.tube([(0, 0, 0.36), (math.cos(a) * 0.32, math.sin(a) * 0.32, 0.10),
                (math.cos(a) * 0.52, math.sin(a) * 0.52, -0.05)],
               [0.085, 0.05, 0.02], 7, bark_fn(seed + 1, base),
               ridge=0.1, seed=seed + k)
    return Vector(pts[-1])

PAL_A = ((0.045, 0.13, 0.04), (0.13, 0.34, 0.10), (0.42, 0.62, 0.20))
PAL_B = ((0.03, 0.10, 0.06), (0.08, 0.28, 0.14), (0.30, 0.52, 0.26))
PAL_C = ((0.05, 0.14, 0.05), (0.15, 0.36, 0.13), (0.48, 0.64, 0.24))

def build_tree_a(name, seed):
    """Broadleaf round canopy, forked leaders."""
    rng = random.Random(seed)
    wood, leaf = Builder(name + "_wood", "vc"), Builder(name + "_leaf", "leaf")
    top = trunk(wood, rng, 2.5, 0.30, 0.22, seed)
    tips = []
    for k in range(4):
        a = k / 4 * math.tau + rng.uniform(-.4, .4)
        d = Vector((math.cos(a) * 0.75, math.sin(a) * 0.75, 0.85))
        branch(wood, rng, top, d, rng.uniform(1.5, 1.9), 0.085, 1, seed, tips)
    branch(wood, rng, top, Vector((0.1, 0, 1)), 1.7, 0.09, 1, seed, tips)
    center = top + Vector((0.15, 0, 1.85)); radii = (2.02, 1.82, 1.42)
    leaf.blob(center, tuple(r * 0.58 for r in radii), (0.06, 0.17, 0.05),
              seed, subdiv=2, amp=0.34)
    leaf_cards(leaf, rng, center, radii, 1050, PAL_A, size=(0.25, 0.44))
    for p, d in tips[::2]:  # spray at twig tips, silhouette fringe
        leaf_cards(leaf, rng, p + d * 0.25, (0.42, 0.42, 0.34), 7, PAL_A,
                   size=(0.24, 0.40), shell=(0.3, 1.0))
    return join2(wood, leaf, name)

def build_tree_b(name, seed):
    """Conical evergreen: whorled drooping tiers."""
    rng = random.Random(seed)
    wood, leaf = Builder(name + "_wood", "vc"), Builder(name + "_leaf", "leaf")
    trunk(wood, rng, 5.4, 0.24, -0.12, seed, base=(0.32, 0.22, 0.15))
    tiers = 8
    for i in range(tiers):
        t = i / (tiers - 1)
        z = 1.55 + t * 3.9; R = 1.72 * (1 - t * 0.78)
        n = 6
        for k in range(n):
            a = k / n * math.tau + i * 0.52 + rng.uniform(-.15, .15)
            start = Vector((-0.12 * z / 5.4, 0, z))
            end = start + Vector((math.cos(a) * R, math.sin(a) * R,
                                  -0.34 + t * 0.30))
            mid = start + Vector((math.cos(a) * R * 0.5,
                                  math.sin(a) * R * 0.5, 0.10))
            wood.tube([start, mid, end], [0.045, 0.028, 0.012], 6,
                      bark_fn(seed + i), ridge=0.05, seed=seed + i)
        leaf.blob(( -0.12 * z / 5.4, 0, z + 0.05), (R * 0.62, R * 0.62, 0.30),
                  (0.035, 0.12, 0.06), seed + i, subdiv=2, amp=0.30)
        leaf_cards(leaf, rng, (-0.12 * z / 5.4, 0, z + 0.02),
                   (R, R, 0.34), int(230 - t * 110), PAL_B,
                   size=(0.23, 0.40), shell=(0.35, 1.0), up_bias=-0.15)
    leaf_cards(leaf, rng, (-0.13, 0, 5.75), (0.42, 0.42, 0.55), 140, PAL_B,
               size=(0.22, 0.38))
    return join2(wood, leaf, name)

def build_tree_c(name, seed):
    """Flat-top umbrella pine."""
    rng = random.Random(seed)
    wood, leaf = Builder(name + "_wood", "vc"), Builder(name + "_leaf", "leaf")
    top = trunk(wood, rng, 3.6, 0.26, 0.42, seed, base=(0.38, 0.27, 0.18))
    tips = []
    for k in range(7):
        a = k / 7 * math.tau + rng.uniform(-.25, .25)
        d = Vector((math.cos(a) * 1.15, math.sin(a) * 1.15, 0.42))
        branch(wood, rng, top, d, rng.uniform(1.05, 1.32), 0.07, 1, seed,
               tips, spread=0.42, rise=0.10)
    center = top + Vector((0.25, 0, 1.05)); radii = (2.18, 1.98, 0.80)
    leaf.blob(center, tuple(r * 0.60 for r in radii), (0.065, 0.18, 0.055),
              seed, subdiv=2, amp=0.30)
    leaf_cards(leaf, rng, center, radii, 950, PAL_C, size=(0.25, 0.44), up_bias=0.55)
    for p, d in tips[::2]:
        leaf_cards(leaf, rng, p + d * 0.2, (0.40, 0.40, 0.26), 6, PAL_C,
                   size=(0.24, 0.40), shell=(0.3, 1.0))
    return join2(wood, leaf, name)

def build_palm(name, seed):
    """Pinnate fronds: rib + paired leaflets, two tiers + dead skirt."""
    rng = random.Random(seed)
    wood, leaf = Builder(name + "_wood", "vc"), Builder(name + "_leaf", "leaf")
    pts, radii = [], []
    for i in range(11):
        t = i / 10
        pts.append((0.95 * t * t + 0.1 * t, 0.1 * t, -0.1 + 4.8 * t))
        radii.append((0.175 - 0.085 * t) * (1 + 0.10 * math.sin(t * 46)))
    def palm_bark(p):
        ring = 0.5 + 0.5 * math.sin(p.z * 9.6)
        c = mix((0.38, 0.30, 0.21), (0.56, 0.47, 0.35), ring)
        fib = mnoise.noise(Vector((p.x * 9 + seed, p.y * 9, p.z * 2))) * 0.5 + 0.5
        c = tuple(v * (0.72 + 0.45 * fib) for v in c)
        return mix(c, (0.24, 0.36, 0.17), (1 - sstep(0.2, 1.4, p.z)) * 0.4)
    wood.tube(pts, radii, 12, palm_bark, ridge=0.05, seed=seed)
    crown = Vector(pts[-1]) + Vector((0.10, 0, 0.16))
    leaf.blob(crown + Vector((-0.02, 0, -0.12)), (0.21, 0.21, 0.32),
              (0.30, 0.38, 0.18), seed, subdiv=2, amp=0.12)
    for k in range(7):  # coconuts
        a = k / 7 * math.tau
        leaf.blob(crown + Vector((math.cos(a) * 0.25, math.sin(a) * 0.25, -0.28)),
                  (0.115, 0.115, 0.14), (0.34, 0.30, 0.14),
                  seed + k, subdiv=1, amp=0.08)
    def frond(a, L, rise, droop, palette, leaflet=0.62):
        SEG = 9; rib = []
        for s_ in range(SEG + 1):
            t = s_ / SEG
            rib.append(crown + Vector((math.cos(a) * L * t, math.sin(a) * L * t,
                                       math.sin(t * 2.1) * rise - droop * t * t)))
        wood.tube(rib, [0.030 * (1 - 0.75 * i / SEG) for i in range(SEG + 1)],
                  5, lambda p: (0.30, 0.36, 0.16), seed=seed)
        side = Vector((-math.sin(a), math.cos(a), 0))
        for s_ in range(2, SEG * 2):
            t = s_ / (SEG * 2)
            i0 = min(SEG - 1, int(t * SEG)); ft = t * SEG - i0
            p = rib[i0].lerp(rib[i0 + 1], ft)
            tang = (rib[i0 + 1] - rib[i0]).normalized()
            ll = leaflet * (0.45 + 0.75 * math.sin(min(1, t * 1.12) * math.pi)) \
                * (1 - t * 0.35)
            for sgn in (-1, 1):
                d = (side * sgn * 0.92 + tang * 0.55
                     + Vector((0, 0, -0.30 - 0.35 * t))).normalized()
                c = p + d * ll * 0.5
                lit = 0.35 + 0.65 * t
                leaf.quad_card(c, Vector((0, 0, 1)) + side * sgn * 0.4, d,
                          ll, ll * 0.24, mix(palette[0], palette[1], lit),
                          mix(palette[1], palette[2], lit))
    for k in range(11):
        frond(k / 11 * math.tau + rng.uniform(-.1, .1), rng.uniform(2.0, 2.45),
              rng.uniform(0.6, 0.85), rng.uniform(0.55, 0.85), PAL_A)
    for k in range(11):
        frond(k / 11 * math.tau + 0.35 + rng.uniform(-.1, .1),
              rng.uniform(2.15, 2.6), rng.uniform(0.28, 0.45),
              rng.uniform(1.2, 1.6), PAL_B)
    dead = ((0.36, 0.27, 0.13), (0.48, 0.37, 0.18), (0.58, 0.46, 0.24))
    for k in range(6):
        frond(k / 6 * math.tau + rng.uniform(-.3, .3), rng.uniform(1.1, 1.45),
              0.02, rng.uniform(1.55, 1.95), dead, leaflet=0.4)
    return join2(wood, leaf, name)

def build_bush(name, seed):
    rng = random.Random(seed)
    wood, leaf = Builder(name + "_wood", "vc"), Builder(name + "_leaf", "leaf")
    tips = []
    for k in range(7):
        a = k / 7 * math.tau + rng.uniform(-.3, .3)
        branch(wood, rng, Vector((0, 0, 0.02)),
               Vector((math.cos(a) * 0.8, math.sin(a) * 0.8, 1.0)),
               rng.uniform(0.42, 0.55), 0.028, 2, seed, tips, spread=0.7)
    leaf.blob((0, 0, 0.42), (0.44, 0.44, 0.34), (0.045, 0.14, 0.04),
              seed, subdiv=2, amp=0.34)
    leaf_cards(leaf, rng, (0, 0, 0.44), (0.64, 0.64, 0.46), 380, PAL_A,
               size=(0.20, 0.34), shell=(0.4, 1.0))
    for i in range(16):
        a = rng.uniform(0, math.tau); r = rng.uniform(0.2, 0.6)
        leaf.blob((math.cos(a) * r, math.sin(a) * r, rng.uniform(0.5, 0.82)),
                  (0.038, 0.038, 0.032),
                  rng.choice([(0.88, 0.55, 0.62), (0.94, 0.90, 0.85),
                              (0.90, 0.72, 0.30)]), seed + i, subdiv=1, amp=0.1)
    return join2(wood, leaf, name)

def build_flowerbed(name, seed):
    rng = random.Random(seed)
    wood, leaf = Builder(name + "_wood", "vc"), Builder(name + "_leaf", "leaf")
    def soil(p):
        sp = mnoise.noise(Vector((p.x * 11 + seed, p.y * 11, p.z * 11))) * 0.5 + 0.5
        return mix(mix((0.20, 0.14, 0.09), (0.34, 0.25, 0.16), sp),
                   (0.45, 0.38, 0.30), sstep(0.85, 0.97, sp) * 0.6)
    # soil box (8 verts, 6 faces) + edging stones
    hx, hy, hz = 1.2, 0.425, 0.32
    vs = [(x, y, z) for z in (0, hz) for y in (-hy, hy) for x in (-hx, hx)]
    idx = [wood._v(Vector(v), soil(Vector(v))) for v in vs]
    for f in [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6),
              (0, 2, 6, 4), (1, 5, 7, 3)]:
        wood.faces.append(tuple(idx[i] for i in f))
    for i in range(14):
        x = -1.15 + i * 0.177
        for sy in (-0.48, 0.48):
            g = rng.uniform(0.42, 0.62)
            wood.blob((x + rng.uniform(-.02, .02), sy, 0.10),
                      (0.115, 0.105, 0.095), (g, g * 0.97, g * 0.92),
                      seed + i * 3 + sy, subdiv=1, amp=0.42)
    for i in range(11):
        x = -1.08 + i * 0.216
        leaf_cards(leaf, rng, (x, rng.uniform(-.14, .14), 0.44),
                   (0.30, 0.24, 0.20), 40, PAL_A, size=(0.17, 0.28),
                   shell=(0.3, 1.0))
    cols = [(0.85, 0.30, 0.32), (0.92, 0.72, 0.25), (0.88, 0.55, 0.75),
            (0.95, 0.92, 0.88), (0.55, 0.45, 0.85), (0.92, 0.45, 0.20)]
    for i in range(84):
        x = rng.uniform(-1.12, 1.12); y = rng.uniform(-0.33, 0.33)
        z = rng.uniform(0.52, 0.72)
        leaf.tube([(x, y, z - 0.30), (x, y, z)], [0.011, 0.008], 5,
                  lambda p: (0.16, 0.36, 0.13), seed=i)
        leaf.blob((x, y, z), (0.05, 0.05, 0.04), cols[i % len(cols)],
                  seed + i, subdiv=1, amp=0.18)
    return join2(wood, leaf, name)

def build_grass_tuft(name, seed):
    rng = random.Random(seed)
    leaf = Builder(name + "_leaf", "leaf")
    for i in range(11):
        a = rng.uniform(0, math.tau); r = rng.uniform(0, 0.14)
        bx, by = math.cos(a) * r, math.sin(a) * r
        lean = rng.uniform(0.08, 0.32); la = rng.uniform(0, math.tau)
        h = rng.uniform(0.34, 0.60)
        dry = rng.random() < 0.18
        g = rng.uniform(0.85, 1.2)
        base, tip = ((0.36, 0.34, 0.16), (0.62, 0.56, 0.30)) if dry else \
            ((0.10 * g, 0.28 * g, 0.08 * g), (0.34 * g, 0.58 * g, 0.20 * g))
        c = Vector((bx + math.cos(la) * lean * 0.5,
                    by + math.sin(la) * lean * 0.5, h * 0.5))
        up = Vector((math.cos(la) * lean, math.sin(la) * lean, h))
        leaf.card(c, Vector((-math.sin(la), math.cos(la), 0.25)), up,
                  h, 0.075, base, tip, fold=0.5)
    o = leaf.finish(); o.name = name; o.data.name = name
    return o

def join2(wood, leaf, name):
    a, b = wood.finish(), leaf.finish()
    bpy.ops.object.select_all(action='DESELECT')
    a.select_set(True); b.select_set(True)
    bpy.context.view_layer.objects.active = a
    bpy.ops.object.join()
    o = bpy.context.active_object; o.name = name; o.data.name = name
    o.data.calc_loop_triangles()
    bb = [o.matrix_world @ Vector(c) for c in o.bound_box]
    dims = tuple(round(max(v[i] for v in bb) - min(v[i] for v in bb), 2)
                 for i in range(3))
    print(f"{name}: {len(o.data.loop_triangles)} tris bbox{dims}")
    return o

objs = [build_tree_a("tree_a", 11), build_tree_b("tree_b", 23),
        build_tree_c("tree_c", 37), build_palm("palm", 5),
        build_bush("bush", 7), build_flowerbed("flowerbed", 9),
        build_grass_tuft("grass_tuft", 3)]

if MODE in ("preview", "all"):
    # lineup preview: variants on ground plane, sun + sky
    pos = {"tree_a": (-7.5, 0), "tree_b": (-3.4, 0), "tree_c": (0.6, 0),
           "palm": (4.6, 0), "bush": (7.2, 0), "flowerbed": (7.2, -2.2),
           "grass_tuft": (5.6, -2.2)}
    for o in objs:
        o.location = (*pos[o.name], 0)
    bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, -0.01))
    gnd = bpy.context.active_object
    gm = bpy.data.materials.new("gnd"); gm.use_nodes = True
    gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"] \
        .default_value = (0.16, 0.28, 0.10, 1)
    gnd.data.materials.append(gm)
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", 'SUN'))
    sun.data.energy = 4.5; sun.data.color = (1.0, 0.72, 0.45)
    sun.rotation_euler = (math.radians(58), 0, math.radians(-115))
    scene.collection.objects.link(sun)
    world = bpy.data.worlds.new("w"); scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.45, 0.58, 0.78, 1); bg.inputs[1].default_value = 0.55
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    cam.location = (0, -19, 5.2); cam.rotation_euler = (math.radians(82), 0, 0)
    cam.data.lens = 42; scene.collection.objects.link(cam); scene.camera = cam
    scene.render.engine = 'CYCLES'; scene.cycles.samples = 24
    scene.cycles.device = 'CPU'
    scene.render.resolution_x, scene.render.resolution_y = 1280, 720
    scene.render.filepath = os.path.join(SHOTS, "blender47-trees.png")
    bpy.ops.render.render(write_still=True)
    print("preview written")
    for o in objs:
        o.location = (0, 0, 0)
    bpy.data.objects.remove(gnd, do_unlink=True)

if MODE in ("export", "all"):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs: o.select_set(True)
    out = os.path.join(ROOT, "assets", "outdoor", "vegetation.glb")
    bpy.ops.export_scene.gltf(filepath=out, export_format='GLB',
                              use_selection=True, export_yup=True,
                              export_apply=True)
    print("exported", out, os.path.getsize(out))
    bpy.ops.wm.save_as_mainfile(
        filepath=os.path.join(ROOT, "blender", "trees47.blend"))
