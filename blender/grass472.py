#!/usr/bin/env python3
"""v0.10.47.2 fix grass clipping through concrete (user:
「草地穿模水泥地」).

Root cause: sculpted terrain lawn sits up to y=0.061 under the
perimeter concrete aprons (west/east/back strips), whose outer
edge surface is only y=0.006 (wall side 0.055) -- green terrain
pokes through the concrete, worse after v0.10.47.1 micro-relief
(+-0.022) + lawn texture. Same at parking concrete side edges
(terrain x=+-16.62 up to 0.06).

Fix (import-modify-export terrain.glb only): cap terrain height
below every paved rect (perimeter aprons, forecourt, parking)
at y=-0.03, with a 0.6m smooth falloff outside each rect so the
lawn tucks under the concrete skirt (-0.04) with a clean soil
edge instead of a cliff. Only lowers vertices, never raises.
Grass tuft scatter margin is fixed in JS (tuft reach ~0.61m).
Coordinate convention: Blender x = game x, y = -game z.
Run: blender -b --python grass472.py -- [export]
"""
import bpy, json, math, os, struct, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "assets", "outdoor")

# paved rects in game coords (x0, x1, z0, z1), from apron451.py /
# parking45.py actual mesh extents
RECTS = [
    (-15.15, -13.50, -14.70, 13.85),   # apron_west
    ( 13.30,  14.95, -14.70, 13.85),   # apron_east
    (-15.15,  14.95, -15.55, -13.85),  # apron_back
    (-14.20,  13.90,  13.70, 17.85),   # forecourt_apron
    (-17.00,  17.00,  13.55, 30.95),   # parking concrete/asphalt
]
CAP = -0.03      # below concrete skirt (-0.04..0.006 surface)
FALLOFF = 0.6    # soil edge blend width outside rects

def rect_dist(x, z, r):
    dx = max(r[0] - x, 0.0, x - r[1])
    dz = max(r[2] - z, 0.0, z - r[3])
    return math.hypot(dx, dz)

def swap_color01(fname, mesh_names):
    """Same as grass471.py: exporter writes white COLOR_0 + real
    repaint COLOR_1 for VC x texture; swap so JS reads repaint."""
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

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.join(OUT, "terrain.glb"))
objs = list(bpy.context.scene.objects)
terr = next(o for o in objs if o.name == "terrain")
me = terr.data
lowered = 0
worst = 0.0
for v in me.vertices:
    x, z = v.co.x, -v.co.y
    d = min(rect_dist(x, z, r) for r in RECTS)
    if d >= FALLOFF:
        continue
    t = d / FALLOFF
    cap = CAP + t * t * 0.10   # -0.03 at edge -> 0.07 at 0.6m out
    if v.co.z > cap:
        worst = max(worst, v.co.z - cap)
        v.co.z = cap
        lowered += 1
me.update()
print(f"terrain capped: {lowered} verts lowered, worst poke {worst:.3f}m")

bpy.ops.object.select_all(action='DESELECT')
for o in objs:
    o.select_set(True)
path = os.path.join(OUT, "terrain.glb")
bpy.ops.export_scene.gltf(filepath=path, export_format='GLB',
                          use_selection=True, export_apply=True,
                          export_yup=True,
                          export_image_format='JPEG',
                          export_jpeg_quality=82)
# NOTE: no COLOR_0/1 swap here -- unlike grass471 (new POINT
# attr), importing the already-swapped GLB round-trips COLOR_0
# as the repaint; swapping again whites out the lawn.
print(f"EXPORT terrain.glb {os.path.getsize(path)} bytes")
