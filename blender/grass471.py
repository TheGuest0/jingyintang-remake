#!/usr/bin/env python3
"""v0.10.47.1 lawn + grass redesign (user: 「草地和草重新設計」).

Old: lawn = flat vertex-colour terrain verge + mottled soil sheet
(apron island_base, 512px), grass = 11 diamond cards/tuft (66 tris)
scattered 1200/500, hidden entirely on outdoor detail low.
Redesign (import-modify-export, trees/rocks/props untouched):
  - vegetation.glb: grass_tuft removed; grass_a (lush), grass_b
    (tall/dry shore), grass_c (flowering + clover) rebuilt as bent
    3-segment blade-cluster cards (JS procedural blade alpha cuts
    the silhouette), vertex-colour base->tip gradient.
  - terrain.glb: terrain mesh gets world-scale UVs + lawn47 PBR
    detail (1024 blade speckle albedo/normal/roughness, near-neutral
    so vertex colour keeps grass/sand/rock zones), grass-zone vertex
    repaint (lush/dry/clover/dirt patches), micro-relief mounds.
  - apron.glb: soil45 textures rebuilt 1024 full lawn/soil/moss/
    sand PBR; island_base vertex repaint + micro height noise
    (stays below paving, no z-fight/poke-through).
Coordinate convention as before: Blender y = -game z, export_yup.
Run: blender -b --python grass471.py -- [preview|export|all]
"""
import bpy, json, math, os, random, struct, sys
import numpy as np
from mathutils import Vector, noise as mnoise

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "outdoor")
SHOTS = os.path.join(ROOT, "shots")
MODE = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "all"

def clamp(v, a, b): return a if v < a else b if v > b else v
def sstep(a, b, v):
    t = clamp((v - a) / (b - a), 0.0, 1.0); return t * t * (3 - 2 * t)
def mix(c1, c2, t): return tuple(c1[i] + (c2[i] - c1[i]) * t for i in range(3))
def srgb(c): return tuple(pow(max(0.0, min(1.0, v)), 2.2) for v in c) + (1.0,)
def fnoise(x, y, s=1.0, octaves=4):
    v, amp, tot = 0.0, 1.0, 0.0
    for o in range(octaves):
        v += mnoise.noise(Vector((x * s, y * s, o * 7.31))) * amp
        tot += amp; amp *= 0.55; s *= 2.13
    return v / tot

# ---------- procedural textures (pattern as apron451) ----------
def tileable_noise(n, cells_list, seed):
    rng = np.random.default_rng(seed)
    out = np.zeros((n, n), dtype=np.float32); tot = 0.0
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    for cells, amp in cells_list:
        if isinstance(cells, tuple):
            cx, cy = cells
        else:
            cx = cy = cells
        g = rng.random((cy, cx)).astype(np.float32)
        u, v = xx / n * cx, yy / n * cy
        iu, iv = np.floor(u).astype(int), np.floor(v).astype(int)
        fu, fv = u - iu, v - iv
        fu = fu * fu * (3 - 2 * fu); fv = fv * fv * (3 - 2 * fv)
        a = g[iv % cy, iu % cx]; b = g[iv % cy, (iu + 1) % cx]
        c = g[(iv + 1) % cy, iu % cx]; d = g[(iv + 1) % cy, (iu + 1) % cx]
        out += amp * (a * (1 - fu) * (1 - fv) + b * fu * (1 - fv)
                      + c * (1 - fu) * fv + d * fu * fv)
        tot += amp
    return out / tot

def make_image(name, arr, srgb_space=True):
    n = arr.shape[0]
    img = bpy.data.images.new(name, n, n, alpha=False)
    img.colorspace_settings.name = 'sRGB' if srgb_space else 'Non-Color'
    rgba = np.ones((n, n, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(arr, 0, 1)
    img.pixels = rgba.ravel().tolist()
    img.update()
    return img

def normal_from_height(h, strength):
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * strength
    gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * strength
    nz = np.ones_like(h)
    inv = 1.0 / np.sqrt(gx * gx + gy * gy + nz * nz)
    return np.stack([-gx * inv * 0.5 + 0.5, gy * inv * 0.5 + 0.5,
                     nz * inv * 0.5 + 0.5], -1)

def blade_strokes(n, count, seed, dark, light):
    """Short vertical blade strokes (tileable via wrap drawing)."""
    rng = np.random.default_rng(seed)
    alb = np.zeros((n, n, 3), dtype=np.float32)
    hgt = np.zeros((n, n), dtype=np.float32)
    for i in range(count):
        x = rng.random() * n; y = rng.random() * n
        ln = 6 + rng.random() * 14; lean = (rng.random() - 0.5) * 5
        t = rng.random()
        col = np.array(dark) * (1 - t) + np.array(light) * t
        steps = int(ln)
        for s in range(steps):
            f = s / max(1, steps - 1)
            px = int(x + lean * f * f) % n; py = int(y + ln * f) % n
            w = 1 if f > 0.55 else 2
            for dx in range(w):
                alb[py, (px + dx) % n] = col * (0.72 + 0.5 * f)
                hgt[py, (px + dx) % n] = 0.35 + 0.65 * f
    return alb, hgt

def lawn_detail_textures(n=768):
    """Terrain detail: near-neutral so vertex colour keeps zones.
    Blade speckle + clover-dark blotches + dry flecks + dirt grain."""
    patch = tileable_noise(n, [(7, 1.0), (23, 0.55), (71, 0.3)], 4711)
    grain = np.random.default_rng(41).random((n, n)).astype(np.float32)
    base = 0.86 + 0.30 * (patch - 0.5) + 0.10 * (grain - 0.5)
    alb = np.stack([base * 0.94, base * 1.02, base * 0.86], -1)
    strokes, shgt = blade_strokes(n, 26000, 4712,
                                  (0.52, 0.68, 0.40), (1.05, 1.18, 0.78))
    m = (shgt > 0)[..., None]
    alb = np.where(m, alb * 0.35 + strokes * 0.85, alb)
    dry = tileable_noise(n, [(11, 1.0), (37, 0.5)], 4713)
    dmask = np.clip((dry - 0.66) / 0.22, 0, 1)[..., None] * 0.55
    alb = alb * (1 - dmask) + np.array([1.10, 0.98, 0.62]) * dmask
    dirt = tileable_noise(n, [(17, 1.0), (53, 0.5)], 4714)
    kmask = np.clip((0.30 - dirt) / 0.18, 0, 1)[..., None] * 0.5
    alb = alb * (1 - kmask) + np.array([0.62, 0.52, 0.40]) * kmask
    hgt = patch * 0.35 + grain * 0.25 + shgt * 0.55
    nrm = normal_from_height(hgt, 1.15)
    rough = np.clip(0.97 - 0.10 * patch + 0.05 * (grain - 0.5), 0.82, 1.0)
    return (make_image("lawn_albedo", alb),
            make_image("lawn_normal", nrm, False),
            make_image("lawn_rough",
                       np.stack([np.ones_like(rough), rough,
                                 np.zeros_like(rough)], -1), False))

def soil_lawn_textures(n=768):
    """Island base full colour: lawn patches, dry straw, exposed
    dirt, moss, sand flecks (only seen in gaps / at edges)."""
    patch = tileable_noise(n, [(6, 1.0), (19, 0.6), (57, 0.35)], 4721)
    grain = np.random.default_rng(43).random((n, n)).astype(np.float32)
    lush = np.array([0.20, 0.38, 0.13]); mid = np.array([0.32, 0.48, 0.20])
    dryc = np.array([0.58, 0.52, 0.28]); dirt = np.array([0.38, 0.30, 0.21])
    moss = np.array([0.16, 0.34, 0.16]); sand = np.array([0.72, 0.62, 0.46])
    t = np.clip((patch - 0.30) / 0.42, 0, 1)[..., None]
    alb = dirt * (1 - t) + (mid * 0.6 + lush * 0.4) * t
    d = np.clip((tileable_noise(n, [(9, 1.0), (29, 0.5)], 4722) - 0.64) / 0.24,
                0, 1)[..., None] * 0.65
    alb = alb * (1 - d) + dryc * d
    mo = np.clip((tileable_noise(n, [(13, 1.0), (41, 0.5)], 4723) - 0.68) / 0.22,
                 0, 1)[..., None] * 0.6
    alb = alb * (1 - mo) + moss * mo
    sa = np.clip((tileable_noise(n, [(5, 1.0), (23, 0.5)], 4724) - 0.72) / 0.2,
                 0, 1)[..., None] * 0.7
    alb = alb * (1 - sa) + sand * sa
    strokes, shgt = blade_strokes(n, 30000, 4725,
                                  (0.13, 0.30, 0.09), (0.48, 0.66, 0.26))
    m = (shgt > 0)[..., None] * np.clip(t + 0.25, 0, 1)
    alb = alb * (1 - m * 0.8) + strokes * (m * 0.8)
    alb *= (0.88 + 0.24 * grain)[..., None]
    hgt = patch * 0.4 + grain * 0.3 + shgt * 0.5
    nrm = normal_from_height(hgt, 1.0)
    rough = np.clip(0.98 - 0.08 * patch, 0.85, 1.0)
    return (make_image("soil_albedo", alb),
            make_image("soil_normal", nrm, False),
            make_image("soil_rough",
                       np.stack([np.ones_like(rough), rough,
                                 np.zeros_like(rough)], -1), False))

def tex_mat(name, texs, rough_base=0.97, layer=None):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = rough_base
    vc = nt.nodes.new("ShaderNodeVertexColor")
    if layer: vc.layer_name = layer
    alb = nt.nodes.new("ShaderNodeTexImage"); alb.image = texs[0]
    mul = nt.nodes.new("ShaderNodeMixRGB"); mul.blend_type = 'MULTIPLY'
    mul.inputs[0].default_value = 1.0
    nt.links.new(alb.outputs["Color"], mul.inputs[1])
    nt.links.new(vc.outputs["Color"], mul.inputs[2])
    nt.links.new(mul.outputs["Color"], bsdf.inputs["Base Color"])
    nrm = nt.nodes.new("ShaderNodeTexImage"); nrm.image = texs[1]
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = 0.55
    nt.links.new(nrm.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    rgh = nt.nodes.new("ShaderNodeTexImage"); rgh.image = texs[2]
    nt.links.new(rgh.outputs["Color"], bsdf.inputs["Roughness"])
    return m

def vc_mat(name, rough=0.92):
    m = bpy.data.materials.new(name); m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = rough
    vc = m.node_tree.nodes.new("ShaderNodeVertexColor")
    m.node_tree.links.new(vc.outputs["Color"], bsdf.inputs["Base Color"])
    return m

# ---------- grass tuft builder ----------
class Builder:
    def __init__(self, name, mat):
        self.name, self.mat = name, mat
        self.verts, self.faces, self.cols, self.uvs = [], [], [], []
    def _v(self, p, c, uv=(0.5, 0.5)):
        self.verts.append(tuple(p)); self.cols.append(srgb(c))
        self.uvs.append(uv)
        return len(self.verts) - 1
    def blade_card(self, cx, cy, ang, h, w, lean, c_base, c_tip):
        """Bent 3-segment strip; uv 0..1 for JS blade alpha."""
        dx, dy = math.cos(ang), math.sin(ang)      # card width dir
        lx, ly = -dy, dx                            # lean dir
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
    def flower(self, cx, cy, z, r, col):
        for ang in (0.0, math.pi / 2):
            dx, dy = math.cos(ang) * r, math.sin(ang) * r
            idx = [self._v((cx - dx, cy - dy, z - r * 0.7), col, (0, 0)),
                   self._v((cx + dx, cy + dy, z - r * 0.7), col, (1, 0)),
                   self._v((cx + dx * 0.4, cy + dy * 0.4, z + r), col, (0.7, 1)),
                   self._v((cx - dx * 0.4, cy - dy * 0.4, z + r), col, (0.3, 1))]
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

def build_grass(name, seed, kind, mats):
    rng = random.Random(seed)
    blade = Builder(name + "_blade", "grass47")
    extra = Builder(name + "_extra", "vc")
    if kind == "lush":
        cards, h_rng, w_rng = 7, (0.34, 0.54), (0.24, 0.34)
        pal = [((0.07, 0.22, 0.05), (0.30, 0.55, 0.16)),
               ((0.10, 0.28, 0.07), (0.42, 0.64, 0.20)),
               ((0.06, 0.19, 0.06), (0.24, 0.46, 0.18))]
    elif kind == "dry":
        cards, h_rng, w_rng = 6, (0.46, 0.72), (0.22, 0.32)
        pal = [((0.16, 0.26, 0.08), (0.55, 0.58, 0.26)),
               ((0.24, 0.26, 0.10), (0.68, 0.62, 0.32)),
               ((0.10, 0.24, 0.06), (0.40, 0.56, 0.20))]
    else:  # flowering
        cards, h_rng, w_rng = 6, (0.28, 0.44), (0.24, 0.34)
        pal = [((0.08, 0.24, 0.06), (0.34, 0.58, 0.18)),
               ((0.11, 0.30, 0.08), (0.46, 0.66, 0.22))]
    for i in range(cards):
        a = i / cards * math.tau + rng.uniform(-0.3, 0.3)
        r = rng.uniform(0.0, 0.10)
        cb, ct = pal[i % len(pal)]
        g = rng.uniform(0.85, 1.15)
        blade.blade_card(math.cos(a) * r, math.sin(a) * r, a,
                         rng.uniform(*h_rng), rng.uniform(*w_rng),
                         rng.uniform(0.05, 0.20),
                         tuple(v * g for v in cb), tuple(v * g for v in ct))
    if kind == "flower":
        cols = [(0.92, 0.90, 0.85), (0.95, 0.78, 0.30),
                (0.90, 0.55, 0.72), (0.62, 0.52, 0.90)]
        for i in range(7):
            a = rng.uniform(0, math.tau); r = rng.uniform(0.04, 0.20)
            x, y = math.cos(a) * r, math.sin(a) * r
            z = rng.uniform(0.26, 0.42)
            extra.flower(x, y, z, rng.uniform(0.020, 0.032), cols[i % 4])
        for i in range(9):  # clover leaves near ground
            a = rng.uniform(0, math.tau); r = rng.uniform(0.05, 0.24)
            extra.flower(math.cos(a) * r, math.sin(a) * r,
                         rng.uniform(0.07, 0.14), 0.045,
                         (0.14, 0.38, 0.14))
    a, b = blade.finish(mats), extra.finish(mats)
    bpy.ops.object.select_all(action='DESELECT')
    a.select_set(True); b.select_set(True)
    bpy.context.view_layer.objects.active = a
    bpy.ops.object.join()
    o = bpy.context.active_object; o.name = name; o.data.name = name
    o.data.calc_loop_triangles()
    print(f"{name}: {len(o.data.loop_triangles)} tris")
    return o

def tris(o):
    o.data.calc_loop_triangles()
    return len(o.data.loop_triangles)

def import_glb(fname):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.join(OUT, fname))
    return list(bpy.context.scene.objects)

def swap_color01(fname, mesh_names):
    """Blender glTF exporter cannot parse VC x texture MixRGB: it
    writes white COLOR_0 + real repaint as COLOR_1 (same in the
    original apron.glb). Swap indices so JS vertexColors (COLOR_0)
    reads the repaint."""
    path = os.path.join(OUT, fname)
    d = open(path, "rb").read()
    ln = struct.unpack("<I", d[12:16])[0]
    j = json.loads(d[20:20 + ln])
    for m in j["meshes"]:
        if m.get("name") in mesh_names:
            for prim in m["primitives"]:
                a = prim["attributes"]
                if "COLOR_0" in a and "COLOR_1" in a:
                    a["COLOR_0"], a["COLOR_1"] = a["COLOR_1"], a["COLOR_0"]
    js = json.dumps(j, separators=(",", ":")).encode()
    js += b" " * ((4 - len(js) % 4) % 4)
    rest = d[20 + ln:]
    out = d[:12] + struct.pack("<I", len(js)) + b"JSON" + js + rest
    out = out[:8] + struct.pack("<I", len(out)) + out[12:]
    open(path, "wb").write(out)
    print("SWAP COLOR_0/1", fname, mesh_names)

def export_glb(fname, objs, jpeg=False, swap=()):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    path = os.path.join(OUT, fname)
    kw = dict(filepath=path, export_format='GLB', use_selection=True,
              export_apply=True, export_yup=True)
    if jpeg:
        kw.update(export_image_format='JPEG', export_jpeg_quality=82)
    bpy.ops.export_scene.gltf(**kw)
    if swap:
        swap_color01(fname, swap)
    print(f"EXPORT {fname} {os.path.getsize(path)} bytes")

def vertex_colors(me):
    """Per-vertex colours from imported CORNER-domain attribute."""
    attr = me.color_attributes[0]
    cols = [None] * len(me.vertices)
    for loop in me.loops:
        if cols[loop.vertex_index] is None:
            cols[loop.vertex_index] = tuple(attr.data[loop.index].color)
    return cols

def replace_colors(me, cols):
    """Single POINT attribute Col471 (imported CORNER attrs removed,
    so glTF COLOR_0 is exactly the repaint)."""
    while me.color_attributes:
        me.color_attributes.remove(me.color_attributes[0])
    attr = me.color_attributes.new(name="Col471", type='BYTE_COLOR',
                                   domain='POINT')
    for i, c in enumerate(cols):
        attr.data[i].color = c
    me.color_attributes.active_color = attr
    me.color_attributes.render_color_index = 0
    return attr

# ---------- vegetation: swap grass tufts ----------
def do_vegetation():
    objs = import_glb("vegetation.glb")
    keep = []
    for o in objs:
        if o.name.startswith("grass_tuft"):
            bpy.data.objects.remove(o, do_unlink=True)
        else:
            keep.append(o)
    mats = {"grass47": vc_mat("grass47", 0.95),
            "vc": bpy.data.materials.get("vc") or vc_mat("vc", 0.92)}
    grass = [build_grass("grass_a", 471, "lush", mats),
             build_grass("grass_b", 472, "dry", mats),
             build_grass("grass_c", 473, "flower", mats)]
    if MODE in ("export", "all"):
        export_glb("vegetation.glb", keep + grass)
    return grass

# ---------- terrain: lawn PBR + repaint + micro-relief ----------
def do_terrain():
    objs = import_glb("terrain.glb")
    terr = next(o for o in objs if o.name == "terrain")
    me = terr.data
    old_cols = vertex_colors(me)
    new_cols = list(old_cols)
    # world-scale UVs (Blender x = game x, y = -game z), 2.6m tile
    if me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    uv = me.uv_layers.new(name="UVMap")
    for loop in me.loops:
        v = me.vertices[loop.vertex_index].co
        uv.data[loop.index].uv = (v.x / 2.6, v.y / 2.6)
    # repaint grass zone + micro-relief; sand/rock zones keep hue,
    # only detail texture multiplies them
    for i, v in enumerate(me.vertices):
        c = old_cols[i]
        r, g, b = c[0] ** (1 / 2.2), c[1] ** (1 / 2.2), c[2] ** (1 / 2.2)
        if g > r * 1.08 and g > b * 1.15 and v.co.z > -0.06:
            x, z = v.co.x, -v.co.y
            n = fnoise(x, z, 0.32, 4) * 0.5 + 0.5
            n2 = fnoise(x + 40, z - 17, 0.85, 3) * 0.5 + 0.5
            col = mix((0.13, 0.30, 0.09), (0.30, 0.50, 0.17), n)
            col = mix(col, (0.55, 0.52, 0.26), sstep(0.68, 0.88, n2) * 0.55)
            col = mix(col, (0.10, 0.34, 0.16), sstep(0.62, 0.85, 1 - n) * 0.4)
            col = mix(col, (0.40, 0.32, 0.22),
                      sstep(0.80, 0.95, fnoise(x - 23, z + 31, 1.4, 2) * 0.5 + 0.5) * 0.45)
            new_cols[i] = srgb(col)
            v.co.z += (fnoise(x, z, 1.15, 3)) * 0.022
    attr = replace_colors(me, new_cols)
    me.update()
    lawn = tex_mat("lawn47", lawn_detail_textures(), 0.97 )
    me.materials.clear(); me.materials.append(lawn)
    print("terrain", tris(terr), "tris, lawn47")
    if MODE in ("export", "all"):
        export_glb("terrain.glb", objs, jpeg=True, swap=("terrain",))

# ---------- apron: soil45 lawn PBR + island_base repaint ----------
def do_apron():
    objs = import_glb("apron.glb")
    base = next(o for o in objs if o.name == "island_base")
    me = base.data
    new_cols = vertex_colors(me)
    for i, v in enumerate(me.vertices):
        if v.co.z < -0.20:
            continue  # skirt
        x, z = v.co.x, -v.co.y
        n = fnoise(x, z, 0.30, 4) * 0.5 + 0.5
        col = mix((0.78, 0.82, 0.70), (1.06, 1.08, 0.94), n)
        shore = 1 - min(sstep(17.0, 14.8, abs(x)),
                        sstep(31.0, 28.6, z) * sstep(-15.5, -13.3, z))
        col = mix(col, (1.14, 1.05, 0.86), shore * 0.7)
        new_cols[i] = srgb(tuple(min(1.0, c) for c in col))
        v.co.z += fnoise(x, z, 1.3, 3) * 0.012  # stays below paving
    attr = replace_colors(me, new_cols)
    me.update()
    old = bpy.data.materials.get("soil45")
    if old: old.name = "soil45_old"
    soil = tex_mat("soil45", soil_lawn_textures(), 0.98 )
    me.materials.clear(); me.materials.append(soil)
    print("island_base", tris(base), "tris, soil45 1024")
    if MODE in ("export", "all"):
        export_glb("apron.glb", objs, jpeg=True, swap=("island_base",))

grass = do_vegetation()
do_terrain()
do_apron()

if MODE in ("preview", "all"):
    # grass variants lineup on lawn-coloured ground
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    mats = {"grass47": vc_mat("grass47", 0.95), "vc": vc_mat("vc", 0.92)}
    objs = [build_grass("grass_a", 471, "lush", mats),
            build_grass("grass_b", 472, "dry", mats),
            build_grass("grass_c", 473, "flower", mats)]
    for i, o in enumerate(objs):
        o.location = ((i - 1) * 0.85, 0, 0)
    bpy.ops.mesh.primitive_plane_add(size=8, location=(0, 0, -0.01))
    gnd = bpy.context.active_object
    gm = bpy.data.materials.new("gnd"); gm.use_nodes = True
    gm.node_tree.nodes["Principled BSDF"].inputs["Base Color"] \
        .default_value = srgb((0.24, 0.42, 0.15))
    gnd.data.materials.append(gm)
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", 'SUN'))
    sun.data.energy = 4.5; sun.data.color = (1.0, 0.72, 0.45)
    sun.rotation_euler = (math.radians(58), 0, math.radians(-115))
    scene.collection.objects.link(sun)
    world = bpy.data.worlds.new("w"); scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.55, 0.68, 0.85, 1)
    bg.inputs[1].default_value = 0.55
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    scene.collection.objects.link(cam)
    cam.location = (0, -3.4, 1.5)
    cam.rotation_euler = (math.radians(72), 0, 0)
    scene.camera = cam
    scene.render.engine = 'CYCLES'; scene.cycles.samples = 24
    scene.cycles.device = 'CPU'; scene.cycles.use_denoising = True
    scene.render.resolution_x = 1100; scene.render.resolution_y = 688
    scene.render.filepath = os.path.join(SHOTS, "blender471-grass.png")
    bpy.ops.render.render(write_still=True)
    print("PREVIEW blender471-grass.png")
print("DONE", MODE)
