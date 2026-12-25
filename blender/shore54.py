#!/usr/bin/env python3
"""v0.10.54 shore-grass realism (loop: next fakest named in
v0.10.53 README). Audit: the shore verge read as a uniform row
of bright lime spikes -- grass_b was 6 same-height cards
(0.46-0.72m, lean 0.05-0.20) in saturated yellow-green, mixed
with lush/flowering tufts, scattered uniformly along a straight
band, no shadow. Real coastal verge: patchy tussocks, arching
outer blades + upright core, desaturated olive/sage/straw,
seed heads, gaps showing soil/sand, shorter toward the sea.

Fix (import-modify-export vegetation.glb only; trees/palm/bush/
flowerbed/grass_a/grass_c untouched, grass_b same name/origin/
material names so placements/collision/layout unchanged):
grass_b rebuilt as a coastal tussock -- 12 bent blade cards
(outer arching low, inner upright tall), olive/sage/straw
vertex-colour palette, 7 tan seed heads on the 'vc' material.
JS side (index.html): thinner gradient blade alpha texture,
world-space patch/straw/salt-bleach shader, clumped shore
scatter (gaps, seaward taper, no flowering tufts on shore),
alpha-tested shadow casting so tufts ground.
Run: blender -b --python shore54.py
"""
import bpy, math, os, random

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "outdoor")

def mix(c1, c2, t): return tuple(c1[i] + (c2[i] - c1[i]) * t for i in range(3))
def srgb(c): return tuple(pow(max(0.0, min(1.0, v)), 2.2) for v in c) + (1.0,)

class Builder:
    def __init__(self, name, mat):
        self.name, self.mat = name, mat
        self.verts, self.faces, self.cols, self.uvs = [], [], [], []
    def _v(self, p, c, uv=(0.5, 0.5)):
        self.verts.append(tuple(p)); self.cols.append(srgb(c))
        self.uvs.append(uv)
        return len(self.verts) - 1
    def blade_card(self, cx, cy, ang, h, w, lean, c_base, c_tip):
        dx, dy = math.cos(ang), math.sin(ang)
        lx, ly = -dy, dx
        rows = []
        for i in range(4):
            f = i / 3.0
            bend = lean * f * f
            ww = w * (1.0 - 0.62 * f) / 2
            z = h * f
            col = mix(c_base, c_tip, f)
            a = self._v((cx - dx * ww + lx * bend, cy - dy * ww + ly * bend, z),
                        col, (0.0, f))
            b = self._v((cx + dx * ww + lx * bend, cy + dy * ww + ly * bend, z),
                        col, (1.0, f))
            rows.append((a, b))
        for i in range(3):
            a0, b0 = rows[i]; a1, b1 = rows[i + 1]
            self.faces.append((a0, b0, b1)); self.faces.append((a0, b1, a1))
    def seed_head(self, cx, cy, z, r, col, lean_ang):
        # crossed elongated diamonds, tan seed head on a thin stem quad
        for ang in (lean_ang, lean_ang + math.pi / 2):
            dx, dy = math.cos(ang), math.sin(ang)
            idx = [self._v((cx, cy, z - r * 3.2), mix(col, (0.2, 0.22, 0.1), 0.5)),
                   self._v((cx + dx * r, cy + dy * r, z - r * 0.6), col),
                   self._v((cx + dx * r * 0.35, cy + dy * r * 0.35, z + r * 1.9), col),
                   self._v((cx - dx * r, cy - dy * r, z - r * 0.6), col)]
            self.faces.append((idx[0], idx[1], idx[2]))
            self.faces.append((idx[0], idx[2], idx[3]))
    def finish(self, mats):
        me = bpy.data.meshes.new(self.name)
        me.from_pydata(self.verts, [], self.faces); me.update()
        attr = me.color_attributes.new(name="Col", type='BYTE_COLOR',
                                       domain='POINT')
        for i, c in enumerate(self.cols):
            attr.data[i].color = c
        uv = me.uv_layers.new(name="UVMap")
        for loop in me.loops:
            uv.data[loop.index].uv = self.uvs[loop.vertex_index]
        me.materials.append(mats[self.mat])
        o = bpy.data.objects.new(self.name, me)
        bpy.context.scene.collection.objects.link(o)
        return o

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.join(OUT, "vegetation.glb"))
keep = []
for o in list(bpy.context.scene.objects):
    if o.name == "grass_b":
        bpy.data.objects.remove(o, do_unlink=True)
        old = bpy.data.meshes.get("grass_b")
        if old:
            bpy.data.meshes.remove(old)
    else:
        keep.append(o)
print("KEEP", [o.name for o in keep])
mats = {"grass47": bpy.data.materials["grass47"],
        "vc": bpy.data.materials["vc"]}

rng = random.Random(54054)
blade = Builder("grass_b_blade", "grass47")
extra = Builder("grass_b_extra", "vc")
# desaturated coastal palette: olive / sage / straw, dark damp base
pal = [((0.07, 0.13, 0.04), (0.34, 0.40, 0.18)),   # olive
       ((0.09, 0.15, 0.08), (0.30, 0.38, 0.24)),   # sage
       ((0.15, 0.17, 0.07), (0.52, 0.46, 0.24)),   # straw
       ((0.06, 0.12, 0.05), (0.26, 0.34, 0.16))]   # deep olive
# outer arching ring (low, strong lean) + inner upright core (tall)
for i in range(7):
    a = i / 7 * math.tau + rng.uniform(-0.35, 0.35)
    r = rng.uniform(0.06, 0.13)
    cb, ct = pal[i % len(pal)]
    g = rng.uniform(0.82, 1.12)
    blade.blade_card(math.cos(a) * r, math.sin(a) * r, a,
                     rng.uniform(0.30, 0.48), rng.uniform(0.22, 0.32),
                     rng.uniform(0.20, 0.40),
                     tuple(v * g for v in cb), tuple(v * g for v in ct))
for i in range(5):
    a = i / 5 * math.tau + rng.uniform(-0.4, 0.4) + 0.4
    r = rng.uniform(0.0, 0.06)
    cb, ct = pal[(i + 1) % len(pal)]
    g = rng.uniform(0.85, 1.15)
    blade.blade_card(math.cos(a) * r, math.sin(a) * r, a,
                     rng.uniform(0.55, 0.80), rng.uniform(0.18, 0.26),
                     rng.uniform(0.05, 0.18),
                     tuple(v * g for v in cb), tuple(v * g for v in ct))
for i in range(7):
    a = rng.uniform(0, math.tau); r = rng.uniform(0.02, 0.14)
    extra.seed_head(math.cos(a) * r, math.sin(a) * r,
                    rng.uniform(0.52, 0.82), rng.uniform(0.028, 0.042),
                    (0.58, 0.48, 0.27), a)
a_obj, b_obj = blade.finish(mats), extra.finish(mats)
bpy.ops.object.select_all(action='DESELECT')
a_obj.select_set(True); b_obj.select_set(True)
bpy.context.view_layer.objects.active = a_obj
bpy.ops.object.join()
o = bpy.context.active_object; o.name = "grass_b"; o.data.name = "grass_b"
o.data.calc_loop_triangles()
print(f"grass_b: {len(o.data.loop_triangles)} tris")

objs = keep + [o]
bpy.ops.object.select_all(action='DESELECT')
for ob in objs:
    ob.select_set(True)
path = os.path.join(OUT, "vegetation.glb")
bpy.ops.export_scene.gltf(filepath=path, export_format='GLB',
                          use_selection=True, export_apply=True,
                          export_yup=True)
print("EXPORT", path, os.path.getsize(path), "bytes")
