#!/usr/bin/env python3
"""v0.10.45.1 storefront grey-plane rebuild (user:
「店外灰色平面也重建」). Removes the last flat grey planes
outside the shop:
  - storefront.glb ForecourtSlab/ForecourtRamp/YellowLine_*
    (flat ConcretePaving, hidden in JS)
  - JS island slab plane 34x46.5 grey 0x4c4e52
  - JS grass underlay plane under the parking lot
Replaced by assets/outdoor/apron.glb (Blender):
  - forecourt: washed-aggregate concrete pavers (procedural
    PBR albedo/normal/roughness packed in GLB), recessed
    expansion joints as geometry, drainage fall + grated
    channel along the front edge, worn yellow safety line,
    tactile paving strip to the entrance, recessed entrance
    mat with metal threshold; top profile matches the JS
    platformHeightAt() slab profile (0.12m, ramps both ends)
    so feet/wheels/collision are unchanged
  - perimeter apron: concrete walkway strips along west/
    east/back walls, wall-side fall, cross joints, grime/
    moss patina near the wall base, edge skirt into terrain
  - island base: soil/grass PBR sheet under terrain/parking
    (only shows in gaps), edges fall away to the beach
Vertex-colour patina: stains, cracks, gum spots, wall-base
grime (platform patina idea, MIT; values re-derived, no
platform assets). Coordinate convention as parking45:
Blender y = -game z, export_yup.
Run: blender -b --python apron451.py -- [preview|export|all]
"""
import bpy, math, os, random, sys
import numpy as np
from mathutils import Vector, noise as mnoise

random.seed(451); np.random.seed(451)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOTS = os.path.join(ROOT, "shots")
MODE = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else "all"
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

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

# ---------- procedural textures (as parking45) ----------
def tileable_noise(n, cells_list, seed):
    rng = np.random.default_rng(seed)
    out = np.zeros((n, n), dtype=np.float32); tot = 0.0
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    for cells, amp in cells_list:
        g = rng.random((cells, cells)).astype(np.float32)
        u, v = xx / n * cells, yy / n * cells
        iu, iv = np.floor(u).astype(int), np.floor(v).astype(int)
        fu, fv = u - iu, v - iv
        fu = fu * fu * (3 - 2 * fu); fv = fv * fv * (3 - 2 * fv)
        a = g[iv % cells, iu % cells]; b = g[iv % cells, (iu + 1) % cells]
        c = g[(iv + 1) % cells, iu % cells]; d = g[(iv + 1) % cells, (iu + 1) % cells]
        out += amp * (a * (1 - fu) * (1 - fv) + b * fu * (1 - fv)
                      + c * (1 - fu) * fv + d * fu * fv)
        tot += amp
    return out / tot

def make_image(name, arr, srgb_space=True):
    n = arr.shape[0]
    img = bpy.data.images.new(name, n, n, alpha=False)
    # NOTE: set colorspace BEFORE pixels -- setting it after
    # resets the generated image to black (root cause of the
    # v0.10.45 mirror-asphalt: black albedo + roughness G=0)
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

def washed_textures(n=512):
    """Washed-aggregate / terrazzo-like paver: warm grey cement
    with exposed multi-tone stones, fine grain, matte."""
    agg = tileable_noise(n, [(220, 1.0), (90, 0.6), (18, 0.45), (5, 0.3)], 4511)
    grain = np.random.default_rng(21).random((n, n)).astype(np.float32)
    stones = tileable_noise(n, [(260, 1.0)], 4512)
    stones2 = tileable_noise(n, [(150, 1.0)], 4513)
    base = 0.60 + 0.13 * (agg - 0.5) + 0.05 * (grain - 0.5)
    alb = np.stack([base * 1.03, base * 1.00, base * 0.94], -1)
    pale = stones > 0.84
    alb[pale] = np.clip(alb[pale] * 1.5 + 0.06, 0, 1)       # pale quartz
    dark = stones < 0.09
    alb[dark] *= 0.48                                        # basalt chips
    tan = (stones2 > 0.88) & ~pale & ~dark
    alb[tan] = alb[tan] * np.array([1.25, 1.02, 0.72])       # tan aggregate
    hgt = agg * 0.55 + grain * 0.35 + (stones - 0.5) * 0.25
    nrm = normal_from_height(hgt, 1.0)
    rough = np.clip(0.94 - 0.10 * agg + 0.06 * (grain - 0.5), 0.72, 1.0)
    return (make_image("apron_albedo", alb),
            make_image("apron_normal", nrm, False),
            make_image("apron_rough", np.stack([np.ones_like(rough), rough, np.zeros_like(rough)], -1), False))

def soil_textures(n=512):
    """Island base: mottled grass/soil/sand, only seen in gaps."""
    m1 = tileable_noise(n, [(10, 1.0), (40, 0.6), (160, 0.4)], 4521)
    grain = np.random.default_rng(31).random((n, n)).astype(np.float32)
    grass = np.array([0.30, 0.42, 0.22]); soil = np.array([0.42, 0.35, 0.26])
    sand = np.array([0.72, 0.62, 0.46])
    t = np.clip((m1 - 0.32) / 0.36, 0, 1)[..., None]
    alb = soil * (1 - t) + grass * t
    s = np.clip((tileable_noise(n, [(6, 1.0), (24, 0.5)], 4522) - 0.62) / 0.3, 0, 1)[..., None]
    alb = alb * (1 - s * 0.8) + sand * (s * 0.8)
    alb *= (0.9 + 0.2 * grain)[..., None]
    nrm = normal_from_height(m1 * 0.6 + grain * 0.4, 0.9)
    rough = np.clip(0.97 - 0.08 * m1, 0.8, 1.0)
    return (make_image("soil_albedo", alb),
            make_image("soil_normal", nrm, False),
            make_image("soil_rough", np.stack([np.ones_like(rough), rough, np.zeros_like(rough)], -1), False))

def tex_mat(name, texs, rough_base=0.95):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = rough_base
    vc = nt.nodes.new("ShaderNodeVertexColor"); vc.layer_name = "Col"
    alb = nt.nodes.new("ShaderNodeTexImage"); alb.image = texs[0]
    mul = nt.nodes.new("ShaderNodeMixRGB"); mul.blend_type = 'MULTIPLY'
    mul.inputs[0].default_value = 1.0
    nt.links.new(alb.outputs["Color"], mul.inputs[1])
    nt.links.new(vc.outputs["Color"], mul.inputs[2])
    nt.links.new(mul.outputs["Color"], bsdf.inputs["Base Color"])
    nrm = nt.nodes.new("ShaderNodeTexImage"); nrm.image = texs[1]
    nm = nt.nodes.new("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = 0.45
    nt.links.new(nrm.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    rgh = nt.nodes.new("ShaderNodeTexImage"); rgh.image = texs[2]
    nt.links.new(rgh.outputs["Color"], bsdf.inputs["Roughness"])
    return m

def vc_mat(name, rough=0.85, metal=0.0):
    m = bpy.data.materials.new(name); m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    vc = m.node_tree.nodes.new("ShaderNodeVertexColor"); vc.layer_name = "Col"
    m.node_tree.links.new(vc.outputs["Color"], bsdf.inputs["Base Color"])
    return m

MAT = {"apron45": tex_mat("apron45", washed_textures(), 0.96),
       "soil45": tex_mat("soil45", soil_textures(), 0.98),
       "paint45": vc_mat("paint45", 0.82),
       "metal45": vc_mat("metal45", 0.5, 0.65),
       "mat45": vc_mat("mat45", 0.98)}

def paint_verts(obj, fn):
    me = obj.data
    if "Col" not in me.color_attributes:
        me.color_attributes.new(name="Col", type='BYTE_COLOR', domain='POINT')
    attr = me.color_attributes["Col"]
    me.color_attributes.active_color = attr
    me.color_attributes.render_color_index = list(me.color_attributes).index(attr)
    for i, v in enumerate(me.vertices):
        p = obj.matrix_world @ v.co
        attr.data[i].color = srgb(fn(p.x, -p.y, p.z))
    return obj

def finish(obj, mat):
    obj.data.materials.clear(); obj.data.materials.append(MAT[mat])
    for poly in obj.data.polygons:
        poly.use_smooth = True
    return obj

def grid_mesh(name, x0, x1, z0, z1, nx, nz, hfn, paintfn, mat,
              uv_tile=3.0, skirt=None):
    """Heightfield grid in game coords + optional edge skirt
    down to skirt height (curb / edge face)."""
    verts, faces, uvs = [], [], []
    for j in range(nz + 1):
        for i in range(nx + 1):
            x = x0 + (x1 - x0) * i / nx
            z = z0 + (z1 - z0) * j / nz
            verts.append((x, -z, hfn(x, z)))
            uvs.append((x / uv_tile, z / uv_tile))
    for j in range(nz):
        for i in range(nx):
            a = j * (nx + 1) + i
            faces.append((a, a + nx + 1, a + nx + 2, a + 1))
    if skirt is not None:
        ring = ([(i, 0) for i in range(nx + 1)] +
                [(nx, j) for j in range(1, nz + 1)] +
                [(i, nz) for i in range(nx - 1, -1, -1)] +
                [(0, j) for j in range(nz - 1, 0, -1)])
        base = len(verts)
        for (i, j) in ring:
            x = x0 + (x1 - x0) * i / nx
            z = z0 + (z1 - z0) * j / nz
            verts.append((x, -z, skirt))
            uvs.append((x / uv_tile, z / uv_tile))
        for k in range(len(ring)):
            i, j = ring[k]; i2, j2 = ring[(k + 1) % len(ring)]
            a = j * (nx + 1) + i; b = j2 * (nx + 1) + i2
            faces.append((a, b, base + (k + 1) % len(ring), base + k))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces); me.update()
    uv = me.uv_layers.new(name="UVMap")
    for loop in me.loops:
        uv.data[loop.index].uv = uvs[loop.vertex_index]
    o = bpy.data.objects.new(name, me)
    scene.collection.objects.link(o)
    paint_verts(o, paintfn)
    return finish(o, mat)

def joint_dip(v, period, width=0.028, depth=0.009):
    d = abs((v % period) - period / 2)
    d = period / 2 - d  # distance to nearest joint line
    return -depth * sstep(width, 0.0, d)

def patina(x, z, wall_d=9.0):
    """Shared concrete patina: stains/cracks/gum/wall grime."""
    n = fnoise(x, z, 0.4, 4) * 0.5 + 0.5
    n2 = fnoise(x + 40, z, 2.2, 3) * 0.5 + 0.5
    c = mix((0.92, 0.91, 0.89), (1.04, 1.02, 0.98), n)
    c = mix(c, (0.78, 0.76, 0.72), sstep(0.62, 0.9, n2) * 0.5)   # blotches
    cr = 1 - abs(fnoise(x, z, 1.1, 3))
    c = mix(c, (0.5, 0.5, 0.5), sstep(0.978, 0.998, cr) * 0.4)    # cracks
    gum = fnoise(x, z, 14.0, 2) * 0.5 + 0.5
    c = mix(c, (0.32, 0.32, 0.33), sstep(0.93, 0.99, gum) * 0.55)  # gum spots
    # wall-base grime + moss tint
    g = sstep(1.1, 0.05, wall_d)
    c = mix(c, (0.55, 0.56, 0.5), g * 0.55)
    c = mix(c, (0.42, 0.52, 0.34), g * sstep(0.45, 0.8, n2) * 0.4)
    return c

# ---------- forecourt (replaces ForecourtSlab/Ramp) ----------
def fore_h(x, z):
    # JS platformHeightAt profile: ramp up z13.55..14.35,
    # flat 0.12 to z17.03, ramp down to z17.74
    if z < 14.35:
        h = 0.12 * max(0.0, (z - 13.55) / 0.8)
    elif z <= 17.03:
        h = 0.12
    else:
        h = 0.12 * max(0.0, (17.74 - z) / 0.71)
    # gentle drainage fall toward front channel (feet-safe)
    h -= 0.004 * sstep(14.4, 17.4, z)
    # expansion joints: 1.4m bays x, 1.0m rows z
    if 14.3 < z < 17.5:
        h += joint_dip(x + 14.2, 1.4) + joint_dip(z - 14.35, 1.0)
    # drainage channel along front edge
    h -= 0.028 * math.exp(-((z - 17.52) / 0.09) ** 2) * sstep(17.15, 17.4, z)
    # micro undulation
    h += fnoise(x, z, 3.0, 2) * 0.0012
    return h

def build_forecourt():
    o = grid_mesh("forecourt_apron", -14.2, 13.9, 13.7, 17.85, 168, 50,
                  fore_h, lambda x, z, h: patina(x, z, z - 13.9),
                  "apron45", uv_tile=3.0, skirt=-0.03)
    return o

def strip_mesh(name, quads, base_rgb, mat="paint45", hfn=fore_h, lift=0.004):
    verts, faces = [], []
    for (cx, cz, w, d, rot) in quads:
        ca, sa = math.cos(rot), math.sin(rot)
        base = len(verts)
        segs = max(1, int(d / 0.4))
        for s in range(segs + 1):
            for sx in (-w / 2, w / 2):
                lx, lz = sx, -d / 2 + d * s / segs
                x = cx + lx * ca - lz * sa
                z = cz + lx * sa + lz * ca
                verts.append((x, -z, hfn(x, z) + lift))
        for s in range(segs):
            a = base + s * 2
            faces.append((a, a + 2, a + 3, a + 1))
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    uv = me.uv_layers.new(name="UVMap")
    for loop in me.loops:
        v = verts[loop.vertex_index]
        uv.data[loop.index].uv = (v[0] / 3, -v[1] / 3)
    o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
    def wear(x, z, h):
        n = fnoise(x, z, 3.4, 3) * 0.5 + 0.5
        n2 = fnoise(x, z, 12.0, 2) * 0.5 + 0.5
        t = sstep(0.3, 0.85, n * 0.65 + n2 * 0.35)
        return mix(tuple(v * 0.5 for v in base_rgb), base_rgb, 0.3 + 0.7 * t)
    paint_verts(o, wear)
    return finish(o, mat)

def box_mesh(name, boxes, base_rgb, mat):
    """boxes: (cx,cz,cy_top,w,d,h,rot) axis-ish boxes, merged."""
    verts, faces = [], []
    for (cx, cz, top, w, d, h, rot) in boxes:
        ca, sa = math.cos(rot), math.sin(rot)
        base = len(verts)
        for yy in (top - h, top):
            for (lx, lz) in ((-w/2, -d/2), (w/2, -d/2), (w/2, d/2), (-w/2, d/2)):
                x = cx + lx * ca - lz * sa
                z = cz + lx * sa + lz * ca
                verts.append((x, -z, yy))
        faces += [(base+4, base+5, base+6, base+7),
                  (base+1, base+0, base+3, base+2),
                  (base+0, base+1, base+5, base+4),
                  (base+1, base+2, base+6, base+5),
                  (base+2, base+3, base+7, base+6),
                  (base+3, base+0, base+4, base+7)]
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    uv = me.uv_layers.new(name="UVMap")
    for loop in me.loops:
        v = verts[loop.vertex_index]
        uv.data[loop.index].uv = (v[0] / 3, -v[1] / 3)
    o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
    paint_verts(o, lambda x, z, h: tuple(
        v * (0.85 + 0.3 * (fnoise(x, z, 6.0, 2) * 0.5 + 0.5)) for v in base_rgb))
    return finish(o, mat)

def build_forecourt_details():
    objs = []
    # worn yellow safety line + bay ticks (replaces YellowLine_*)
    quads = [(-0.15, 16.72, 0.13, 27.2, math.pi / 2)]
    for tx in range(-12, 13, 4):
        quads.append((tx, 15.5, 0.11, 2.45, 0))
    objs.append(strip_mesh("apron_yellow", quads, (0.88, 0.70, 0.18)))
    # drainage grate bars + rails over the front channel
    bars = []
    x = -14.0
    while x < 13.8:
        bars.append((x, 17.52, fore_h(x, 17.52) + 0.030, 0.05, 0.24, 0.012, 0))
        x += 0.42
    for rz in (17.40, 17.64):
        bars.append((-0.15, rz, fore_h(0, rz) + 0.026, 27.9, 0.045, 0.012, 0))
    objs.append(box_mesh("apron_grate", bars, (0.30, 0.31, 0.33), "metal45"))
    # recessed entrance mat + metal threshold strip
    objs.append(strip_mesh("entrance_mat",
                [(-2.2, 14.42, 2.5, 1.05, 0)], (0.16, 0.16, 0.17),
                mat="mat45", lift=0.002))
    objs.append(box_mesh("entrance_threshold",
                [(-2.2, 13.94, fore_h(-2.2, 13.94) + 0.008, 2.6, 0.09, 0.012, 0)],
                (0.55, 0.56, 0.58), "metal45"))
    # tactile paving: strip + truncated domes to the door
    objs.append(strip_mesh("tactile_strip",
                [(-2.2, 15.75, 0.42, 1.9, 0)], (0.78, 0.66, 0.30),
                lift=0.003))
    domes = []
    for r in range(12):
        for cix in range(3):
            domes.append((-2.2 + (cix - 1) * 0.13, 14.95 + r * 0.145,
                          fore_h(-2.2, 14.95 + r * 0.145) + 0.016,
                          0.055, 0.055, 0.014, math.pi / 4))
    objs.append(box_mesh("tactile_domes", domes, (0.82, 0.70, 0.32), "paint45"))
    return objs

# ---------- perimeter apron (west / east / back) ----------
def peri_h_factory(axis, wall, outer):
    def h(x, z):
        v = x if axis == 'x' else z
        t = clamp(abs(v - wall) / abs(outer - wall), 0, 1)
        hh = 0.055 * (1 - t) + 0.006 * t          # fall away from wall
        along = z if axis == 'x' else x
        hh += joint_dip(along, 1.4, 0.026, 0.008) * (1 - t * 0.5)
        hh += fnoise(x, z, 2.6, 2) * 0.0015
        return hh
    return h

def build_perimeter():
    objs = []
    # west strip x[-15.15,-13.5] z[-14.7,13.85]
    objs.append(grid_mesh("apron_west", -15.15, -13.5, -14.7, 13.85, 14, 114,
                peri_h_factory('x', -13.5, -15.15),
                lambda x, z, h: patina(x, z, abs(x + 13.5)),
                "apron45", skirt=-0.04))
    # east strip x[13.3,14.95]
    objs.append(grid_mesh("apron_east", 13.3, 14.95, -14.7, 13.85, 14, 114,
                peri_h_factory('x', 13.3, 14.95),
                lambda x, z, h: patina(x, z, abs(x - 13.3)),
                "apron45", skirt=-0.04))
    # back strip z[-15.55,-13.85] x[-15.15,14.95]
    objs.append(grid_mesh("apron_back", -15.15, 14.95, -15.55, -13.85, 120, 14,
                peri_h_factory('z', -13.85, -15.55),
                lambda x, z, h: patina(x, z, abs(z + 13.85)),
                "apron45", skirt=-0.04))
    return objs

# ---------- island base (replaces grey island slab) ----------
def base_h(x, z):
    ex = sstep(17.0, 15.6, abs(x))
    ez = sstep(31.0, 29.6, z) * sstep(-15.5, -14.1, z)
    e = min(ex, ez)
    return -0.062 - 0.14 * (1 - e) + fnoise(x, z, 0.8, 3) * 0.008 * e

def build_base():
    def paint(x, z, h):
        n = fnoise(x, z, 0.5, 4) * 0.5 + 0.5
        c = mix((0.85, 0.82, 0.76), (1.05, 1.03, 0.95), n)
        # sandier toward shore edges
        shore = 1 - min(sstep(17.0, 14.8, abs(x)),
                        sstep(31.0, 28.6, z) * sstep(-15.5, -13.3, z))
        c = mix(c, (1.12, 1.04, 0.86), shore * 0.7)
        return c
    return grid_mesh("island_base", -17.0, 17.0, -15.5, 31.0, 68, 93,
                     base_h, paint, "soil45", uv_tile=4.0, skirt=-0.34)

def tris(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)

objs = [build_forecourt()] + build_forecourt_details() + \
       build_perimeter() + [build_base()]
for o in objs:
    print(o.name, tris(o), "tris")

if MODE in ("preview", "all"):
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", 'SUN'))
    sun.data.energy = 3.2; sun.data.color = (1.0, 0.62, 0.34)
    sun.rotation_euler = (math.radians(72), 0, math.radians(-115))
    scene.collection.objects.link(sun)
    world = bpy.data.worlds.new("w"); scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.30, 0.38, 0.55, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.55
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    cam.location = (-13, -27, 7.5)
    _d = Vector((1, -15.5, 0)) - cam.location
    cam.rotation_euler = _d.to_track_quat('-Z', 'Y').to_euler()
    scene.collection.objects.link(cam); scene.camera = cam
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 24; scene.cycles.device = 'CPU'
    scene.render.resolution_x = 960; scene.render.resolution_y = 540
    scene.render.filepath = os.path.join(SHOTS, "blender451-apron.png")
    bpy.ops.render.render(write_still=True)

if MODE in ("export", "all"):
    for o in list(scene.objects):
        if o.type in ('LIGHT', 'CAMERA'):
            bpy.data.objects.remove(o, do_unlink=True)
    out = os.path.join(ROOT, "assets", "outdoor", "apron.glb")
    bpy.ops.export_scene.gltf(filepath=out, export_format='GLB',
                              export_yup=True, export_apply=True,
                              export_image_format='JPEG', export_jpeg_quality=82)
    print("exported", out, os.path.getsize(out))
    bpy.ops.wm.save_as_mainfile(
        filepath=os.path.join(ROOT, "blender", "apron451.blend"))
