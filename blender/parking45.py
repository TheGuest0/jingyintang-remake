#!/usr/bin/env python3
"""v0.10.45 parking/road rebuild (user: 「路面和停車場模型移除
建一個更真實的」). Blender organic/terrain side of the split.
Replaces the original flat planes + canvas-noise textures with a
sculpted ground kit (assets/outdoor/parking.glb):
  - grid mesh with drainage falls, gutter dip at the drain line,
    road crown, raised sidewalk + entrance ramp, puddle hollows
    aligned to the JS puddle registry (wxHash positions)
  - procedural aggregate asphalt + concrete tile textures
    (albedo/normal/roughness generated + packed in the GLB)
  - worn painted markings as geometry (bay lines, road dashes,
    edge lines, direction arrows, no-parking yellow kerb paint)
  - vertex-colour patina: patches, oil stains, tyre tracks,
    cracks darkening, edge dirt (platform patina idea, MIT;
    values re-derived here, no platform assets)
Coordinate convention as outdoor42/43: Blender y = -game z,
export_yup. Heights stay within +-0.04m of y=0 so player /
vehicle / NPC ground logic is unchanged.
Run: blender -b --python parking45.py -- [preview|export|all]
"""
import bpy, math, os, random, sys
import numpy as np
from mathutils import Vector, noise as mnoise

random.seed(45); np.random.seed(45)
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

# JS puddle registry positions (wxHash) -> hollows align
def wx_hash(n):
    x = math.sin(n * 127.1 + 311.7) * 43758.5453
    return x - math.floor(x)
PUDDLES = []
for i in range(26):
    px = -14.5 + wx_hash(i * 11) * 29
    pz = 15.5 + wx_hash(i * 13) * 14.5
    sc = 0.65 + wx_hash(i * 3) * 1.15
    PUDDLES.append((px, pz, sc, sc * (0.55 + wx_hash(i * 5) * 0.6)))

def ground_h(x, z):
    """Height of new road/parking surface (game coords)."""
    # sidewalk z 13.55..15.70 raised, entrance ramp x[-5.2,0.8]
    sw = sstep(15.95, 15.62, z) * sstep(13.35, 13.75, z)
    ramp = sstep(-5.6, -4.6, x) * sstep(1.2, 0.2, x)
    h = 0.038 * sw * (1 - 0.82 * ramp * sstep(15.7, 14.6, z))
    # parking fall toward gutter z=20.65, road crown z=24.6
    if 15.7 < z <= 20.9:
        t = (z - 15.7) / 5.2
        h += 0.012 * (1 - t) - 0.020 * math.exp(-((z - 20.65) / 0.34) ** 2)
    elif 20.9 < z < 28.4:
        h += 0.016 * math.cos((z - 24.6) / 7.5 * math.pi) \
             - 0.014 * math.exp(-((z - 28.05) / 0.3) ** 2)
    elif z >= 28.4:  # far verge rises to guardrail / grass
        h += 0.02 * sstep(28.4, 30.2, z)
    # micro undulation (not on sidewalk)
    h += fnoise(x, z, 0.55, 3) * 0.006 * (1 - sw)
    h += fnoise(x, z, 2.6, 2) * 0.0016
    # puddle hollows
    for (px, pz, rx, rz) in PUDDLES:
        d = ((x - px) / (rx * 1.15)) ** 2 + ((z - pz) / (rz * 1.15)) ** 2
        if d < 1.0:
            h -= 0.011 * (1 - d) ** 1.5
    # feather to terrain at side edges
    edge = sstep(17.0, 15.9, abs(x))
    return h * (0.25 + 0.75 * edge) - 0.012 * (1 - edge)

# ---------- procedural textures ----------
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

def asphalt_textures(n=512):
    agg = tileable_noise(n, [(256, 1.0), (128, 0.7), (32, 0.5), (8, 0.35)], 4501)
    grain = np.random.default_rng(7).random((n, n)).astype(np.float32)
    stones = tileable_noise(n, [(180, 1.0)], 4502)
    base = 0.63 + 0.20 * agg + 0.10 * (grain - 0.5)
    warm = 0.92 + 0.10 * tileable_noise(n, [(6, 1.0), (24, 0.5)], 4503)
    alb = np.stack([base * warm, base * 0.97, base * 0.90], -1)
    light = stones > 0.86
    alb[light] = np.clip(alb[light] * 1.55 + 0.05, 0, 1)  # pale aggregate
    dark = stones < 0.10
    alb[dark] *= 0.55
    hgt = agg * 0.7 + grain * 0.3
    nrm = normal_from_height(hgt, 1.1)
    rough = np.clip(0.86 - 0.22 * agg + 0.10 * (grain - 0.5), 0.4, 1.0)
    return (make_image("asphalt_albedo", alb),
            make_image("asphalt_normal", nrm, False),
            make_image("asphalt_rough", np.stack([np.ones_like(rough), rough, np.zeros_like(rough)], -1), False))

def concrete_textures(n=512):
    agg = tileable_noise(n, [(200, 0.8), (64, 0.6), (12, 0.5), (4, 0.4)], 4511)
    grain = np.random.default_rng(11).random((n, n)).astype(np.float32)
    base = 0.68 + 0.16 * (agg - 0.5) + 0.05 * (grain - 0.5)
    alb = np.stack([base * 1.02, base * 0.99, base * 0.93], -1)
    # paving joints every 1/4 tile (tile = 4m -> 1m slabs)
    yy, xx = np.mgrid[0:n, 0:n]
    joint = ((xx % (n // 4)) < 3) | ((yy % (n // 4)) < 3)
    alb[joint] *= 0.55
    hgt = agg * 0.5 + grain * 0.2 - joint * 0.8
    nrm = normal_from_height(hgt, 1.6)
    rough = np.clip(0.92 - 0.15 * agg, 0.5, 1.0)
    return (make_image("concrete_albedo", alb),
            make_image("concrete_normal", nrm, False),
            make_image("concrete_rough", np.stack([np.ones_like(rough), rough, np.zeros_like(rough)], -1), False))

def tex_mat(name, texs, rough_base=0.9):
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
    nm = nt.nodes.new("ShaderNodeNormalMap"); nm.inputs["Strength"].default_value = 0.5
    nt.links.new(nrm.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    rgh = nt.nodes.new("ShaderNodeTexImage"); rgh.image = texs[2]
    nt.links.new(rgh.outputs["Color"], bsdf.inputs["Roughness"])
    return m

def vc_mat(name, rough=0.85):
    m = bpy.data.materials.new(name); m.use_nodes = True
    bsdf = m.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = rough
    vc = m.node_tree.nodes.new("ShaderNodeVertexColor"); vc.layer_name = "Col"
    m.node_tree.links.new(vc.outputs["Color"], bsdf.inputs["Base Color"])
    return m

MAT = {"asphalt45": tex_mat("asphalt45", asphalt_textures(), 0.8),
       "concrete45": tex_mat("concrete45", concrete_textures(), 0.9),
       "paint45": vc_mat("paint45", 0.8)}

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
    return obj

# ---------- ground grid ----------
def ground_paint(x, z, h):
    n = fnoise(x, z, 0.35, 4) * 0.5 + 0.5
    n2 = fnoise(x, z, 1.7, 3) * 0.5 + 0.5
    c = (1.0,) * 3
    # repair patches: darker rectangles with soft edges
    for (px, pz, pw, pd) in [(-7.5, 19.4, 3.4, 2.2), (5.8, 24.9, 4.2, 2.6),
                              (11.5, 18.2, 2.6, 1.8), (-12.0, 26.4, 3.0, 2.0)]:
        d = max(abs(x - px) - pw / 2, abs(z - pz) - pd / 2)
        c = mix(c, (0.52, 0.52, 0.54), sstep(0.25, -0.05, d) * 0.8)
    # oil stains in bays
    for i in range(8):
        bx = -9.92 + i * 3.3
        d = math.hypot((x - bx) / 0.85, (z - 18.3) / 1.5)
        c = mix(c, (0.30, 0.30, 0.32), sstep(1.0, 0.25, d) * 0.35)
    # tyre tracks along road lanes + parking entry arcs
    for lane_z in (22.9, 26.3):
        for off in (-0.72, 0.72):
            d = abs(z - lane_z - off)
            c = mix(c, (0.62, 0.62, 0.63),
                    sstep(0.30, 0.10, d) * (0.35 + 0.3 * n2))
    # cracks: ridged noise darkening
    cr = 1 - abs(fnoise(x, z, 0.9, 3))
    c = mix(c, (0.45, 0.45, 0.46), sstep(0.975, 0.998, cr) * 0.35)
    # dirt at edges / gutter grime
    c = mix(c, (0.66, 0.62, 0.55), sstep(15.2, 16.9, abs(x)) * 0.45)
    c = mix(c, (0.55, 0.56, 0.52),
            math.exp(-((z - 20.65) / 0.4) ** 2) * 0.4)
    # AO-ish: hollows darker
    c = tuple(v * (0.82 + 0.18 * sstep(-0.03, 0.02, h)) for v in c)
    return c

def build_ground():
    X0, X1, Z0, Z1 = -17.0, 17.0, 13.55, 30.95
    NX, NZ = 170, 100
    verts, faces, uvs = [], [], []
    for j in range(NZ + 1):
        for i in range(NX + 1):
            x = X0 + (X1 - X0) * i / NX
            z = Z0 + (Z1 - Z0) * j / NZ
            verts.append((x, -z, ground_h(x, z)))
            uvs.append((x / 4.0, z / 4.0))  # 4m texture tile
    for j in range(NZ):
        for i in range(NX):
            a = j * (NX + 1) + i
            faces.append((a, a + NX + 1, a + NX + 2, a + 1))  # normal up (blender y=-game z)
    me = bpy.data.meshes.new("parking_ground")
    me.from_pydata(verts, [], faces); me.update()
    uv = me.uv_layers.new(name="UVMap")
    for loop in me.loops:
        uv.data[loop.index].uv = uvs[loop.vertex_index]
    o = bpy.data.objects.new("parking_ground", me)
    scene.collection.objects.link(o)
    paint_verts(o, lambda x, z, h: ground_paint(x, z, h))
    # material split: sidewalk + far verge concrete, rest asphalt
    me.materials.append(MAT["asphalt45"]); me.materials.append(MAT["concrete45"])
    for poly in me.polygons:
        cz = -poly.center.y
        poly.material_index = 1 if (cz < 15.72 or cz > 28.42) else 0
        poly.use_smooth = True
    return o

# ---------- worn markings as geometry ----------
def strip_mesh(name, quads, base_rgb):
    """quads: (cx,cz,w,d,rot) flat strips following ground_h."""
    verts, faces = [], []
    for (cx, cz, w, d, rot) in quads:
        ca, sa = math.cos(rot), math.sin(rot)
        base = len(verts)
        # subdivide lengthwise so wear + height follow ground
        segs = max(1, int(d / 0.45))
        for s in range(segs + 1):
            for sx in (-w / 2, w / 2):
                lx, lz = sx, -d / 2 + d * s / segs
                x = cx + lx * ca - lz * sa
                z = cz + lx * sa + lz * ca
                verts.append((x, -z, ground_h(x, z) + 0.006))
        for s in range(segs):
            a = base + s * 2
            faces.append((a, a + 2, a + 3, a + 1))  # normal up
    me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
    uv = me.uv_layers.new(name="UVMap")
    for loop in me.loops:
        v = verts[loop.vertex_index]
        uv.data[loop.index].uv = (v[0] / 4, -v[1] / 4)
    o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
    def wear(x, z, h):
        n = fnoise(x, z, 3.2, 3) * 0.5 + 0.5
        n2 = fnoise(x, z, 11.0, 2) * 0.5 + 0.5
        t = sstep(0.35, 0.85, n * 0.65 + n2 * 0.35)
        return mix(tuple(v * 0.55 for v in base_rgb), base_rgb, 0.35 + 0.65 * t)
    paint_verts(o, wear)
    return finish(o, "paint45")

def build_markings():
    white, yellow = [], []
    # parking bay lines (same positions as removed planes)
    SX = 27 / 98.1
    for bx in range(8, 93, 12):
        white.append(((bx - 50) * SX, 18.29, 0.14, 4.85, 0))
    white.append((-0.28, 20.72, 33.0, 0.16, math.pi / 2))   # bay end line
    white.append((-0.28, 15.86, 33.0, 0.14, math.pi / 2))   # kerb-side line
    # road centre dashes + edge lines
    for rx in range(-16, 115, 10):
        yellow.append(((rx - 50) * SX, 24.57, 0.32, 1.24, math.pi / 2))
    white.append((0, 21.25, 33.6, 0.15, math.pi / 2))
    white.append((0, 27.95, 33.6, 0.15, math.pi / 2))
    # no-parking yellow along entrance kerb
    yellow.append((-2.2, 15.80, 6.4, 0.18, math.pi / 2))
    # direction arrows on road (shaft + head strips)
    for ax, rot in [(-8.5, math.pi / 2), (8.5, -math.pi / 2)]:
        white.append((ax, 22.9 if rot > 0 else 26.3, 0.34, 2.2, rot))
        white.append((ax + (1.35 if rot > 0 else -1.35),
                      22.9 if rot > 0 else 26.3, 1.15, 0.85, rot))
    return [strip_mesh("markings_white", white, (0.88, 0.88, 0.85)),
            strip_mesh("markings_yellow", yellow, (0.90, 0.72, 0.20))]

def tris(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)

objs = [build_ground()] + build_markings()
for o in objs:
    print(o.name, tris(o), "tris")

if MODE in ("preview", "all"):
    # dusk-ish preview render
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", 'SUN'))
    sun.data.energy = 3.2; sun.data.color = (1.0, 0.62, 0.34)
    sun.rotation_euler = (math.radians(72), 0, math.radians(-115))
    scene.collection.objects.link(sun)
    world = bpy.data.worlds.new("w"); scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.30, 0.38, 0.55, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.55
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    cam.location = (-14, -36, 8.5)
    _d = Vector((2, -19, 0)) - cam.location
    cam.rotation_euler = _d.to_track_quat('-Z', 'Y').to_euler()
    scene.collection.objects.link(cam); scene.camera = cam
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 24; scene.cycles.device = 'CPU'
    scene.render.resolution_x = 960; scene.render.resolution_y = 540
    scene.render.filepath = os.path.join(SHOTS, "blender45-parking.png")
    bpy.ops.render.render(write_still=True)

if MODE in ("export", "all"):
    for o in list(scene.objects):
        if o.type in ('LIGHT', 'CAMERA'):
            bpy.data.objects.remove(o, do_unlink=True)
    out = os.path.join(ROOT, "assets", "outdoor", "parking.glb")
    bpy.ops.export_scene.gltf(filepath=out, export_format='GLB',
                              export_yup=True, export_apply=True,
                              export_image_format='JPEG', export_jpeg_quality=82)
    print("exported", out, os.path.getsize(out))
    bpy.ops.wm.save_as_mainfile(
        filepath=os.path.join(ROOT, "blender", "parking45.blend"))
