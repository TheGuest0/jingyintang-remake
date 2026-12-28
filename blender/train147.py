#!/usr/bin/env python3
"""v0.10.147 levitation train remake (user: 「列車重做 開門要看
得到室內」).  Model only; JS integration is done elsewhere.

Local frame (JS places it in world coords, no rotation):
  length along Z, nose toward -Z (north), z[-11,11],
  width x[-1.45,1.45] (door leaves proud to |x|=1.50),
  cabin floor top y=0.80, roof y=3.60, levitation skirt y=0.25.
Two cars (centres z=-5.8/+5.8) joined by a bellows gangway.
BOTH sides have 4 real sliding-door openings (1.15 x 2.0 m,
centres z=-9,-2.6,2.6,9); the side walls are built as segments
around the openings and around the window band, so with a leaf
slid aside the interior is directly visible from the platform
(west, -X) -- no shell / liner blocks the doorway.  Window
glass is TrainWin147 alpha 0.35 double-sided.

Door leaves are separate nodes door_0..door_7, origin at leaf
centre: door_0..3 = west (-X) z=-9,-2.6,2.6,9;
door_4..7 = east (+X) same z order.  Each leaf is 1.18 m wide,
so full clearance needs a slide of ~1.24 m along Z; the node
extras carry baseX/baseY/baseZ, side (-1 west/+1 east),
slideDir (toward its car centre) and slideDist=1.24.
(Sliding only 0.58 m half-opens it; the leaf's large window
still shows the cabin, but 1.24 m is the intended travel.)

Interior: floor with aisle/tactile strips, longitudinal bench
seats both sides (teal, coral priority seats by the doors),
transverse end seats, stanchions, ceiling rails + hanging
straps, luggage racks, ad frames + route maps over the doors,
CabinLight147 ceiling strips (emissive warm white, JS dims),
cab partition with window at the nose end revealing the
driving console/seat/screens, rear partition likewise.
Exterior: light-blue/cream livery with deep waist band,
Head147/Tail147, LevGlow147 skirt strip, HoverGlow147 glow
discs (JS swaps material), roof AC pods, antennas.

Game coords in helpers: (x, u=up, z) -> Blender (x,-z,u);
export_yup gives glTF (x,u,z).  Geometry is bucketed by
material and joined: 14 material meshes + 8 door nodes
(2 primitives each) = 30 primitives / draw calls.
Run: blender -b --python blender/train147.py
"""
import bpy, math, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
bpy.ops.wm.read_factory_settings(use_empty=True)

def P(x, u, z):
    return (x, -z, u)

# ---------- materials ----------
MATS = {}
def mat(name, color, metal=0.0, rough=0.6, alpha=1.0,
        emissive=None, ei=0.0, clearcoat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1.0)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    if alpha < 1.0:
        b.inputs["Alpha"].default_value = alpha
        m.surface_render_method = 'DITHERED'
    if emissive:
        b.inputs["Emission Color"].default_value = (*emissive, 1.0)
        b.inputs["Emission Strength"].default_value = ei
    if clearcoat:
        b.inputs["Coat Weight"].default_value = clearcoat
        b.inputs["Coat Roughness"].default_value = 0.15
    # vertex-colour tint layer (glTF COLOR_0 multiplies base)
    vc = m.node_tree.nodes.new('ShaderNodeVertexColor')
    vc.layer_name = "Col"
    MATS[name] = m
    return m

mat("Paint147",     (0.58, 0.76, 0.84), 0.25, 0.34, clearcoat=0.6)
mat("PaintDeep147", (0.13, 0.40, 0.50), 0.25, 0.38, clearcoat=0.5)
mat("Cream147",     (0.92, 0.88, 0.78), 0.0, 0.65)
mat("TrainWin147",  (0.35, 0.55, 0.62), 0.10, 0.12, alpha=0.35,
    emissive=(1.0, 0.85, 0.60), ei=0.03)
mat("Head147",      (1.0, 0.95, 0.82), 0.0, 0.3,
    emissive=(1.0, 0.92, 0.72), ei=1.8)
mat("Tail147",      (0.55, 0.08, 0.06), 0.0, 0.3,
    emissive=(1.0, 0.16, 0.10), ei=1.0)
mat("LevGlow147",   (0.30, 0.90, 0.95), 0.0, 0.3,
    emissive=(0.25, 0.90, 1.0), ei=1.5)
mat("HoverGlow147", (0.30, 0.90, 0.95), 0.0, 1.0, alpha=0.45,
    emissive=(0.25, 0.90, 1.0), ei=1.0)
mat("CabinLight147", (1.0, 0.92, 0.78), 0.0, 0.4,
    emissive=(1.0, 0.85, 0.62), ei=1.2)
mat("Seat147",      (0.90, 0.90, 0.90), 0.0, 0.90)
mat("Floor147",     (0.92, 0.92, 0.92), 0.0, 0.95)
mat("Metal147",     (0.75, 0.78, 0.80), 0.85, 0.35)
mat("Dark147",      (0.16, 0.17, 0.19), 0.30, 0.70)
mat("Ad147",        (0.95, 0.95, 0.95), 0.0, 0.55,
    emissive=(1.0, 0.98, 0.94), ei=0.05)

# ---------- geometry helpers ----------
BUCKETS = {}
def bucket_add(matname, ob):
    BUCKETS.setdefault(matname, []).append(ob)
    return ob

def tint(ob, rgb):
    me = ob.data
    for attr in list(me.color_attributes):
        if attr.name != "Col":
            me.color_attributes.remove(attr)
    if not me.color_attributes:
        me.color_attributes.new("Col", 'FLOAT_COLOR', 'POINT')
    me.color_attributes.active_color = me.color_attributes["Col"]
    attr = me.color_attributes["Col"]
    for d in attr.data:
        d.color = (rgb[0], rgb[1], rgb[2], 1.0)
    return ob

def finish(ob, matname, rgb=(1, 1, 1)):
    ob.data.materials.append(MATS[matname])
    tint(ob, rgb)
    return bucket_add(matname, ob)

def box(matname, sx, sy, sz, x, u, z, rgb=(1, 1, 1),
        rx=0.0, ry=0.0, rz=0.0, bevel=0.0):
    """sx=x size, sy=up size, sz=z size; centre (x,u,z)."""
    bpy.ops.mesh.primitive_cube_add(location=P(x, u, z))
    ob = bpy.context.object
    ob.dimensions = (sx, sz, sy)
    ob.rotation_euler = (rx, rz, -ry)
    bpy.ops.object.transform_apply(location=False, rotation=False,
                                   scale=True)
    if bevel > 0:
        mod = ob.modifiers.new("bev", 'BEVEL')
        mod.width = bevel; mod.segments = 1
        bpy.ops.object.modifier_apply(modifier=mod.name)
    return finish(ob, matname, rgb)

def cyl(matname, r1, r2, h, seg, x, u, z, rgb=(1, 1, 1),
        rx=0.0, ry=0.0, rz=0.0):
    bpy.ops.mesh.primitive_cone_add(vertices=seg, radius1=r2,
        radius2=r1, depth=h, location=P(x, u, z))
    ob = bpy.context.object
    ob.rotation_euler = (rx, rz, -ry)
    return finish(ob, matname, rgb)

def sphere(matname, r, x, u, z, rgb=(1, 1, 1), scale=(1, 1, 1),
           seg=10):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=seg,
        ring_count=max(5, seg // 2), radius=r, location=P(x, u, z))
    ob = bpy.context.object
    ob.scale = (scale[0], scale[2], scale[1])
    bpy.ops.object.transform_apply(location=False, rotation=False,
                                   scale=True)
    return finish(ob, matname, rgb)

def torus(matname, R, r, x, u, z, rgb=(1, 1, 1),
          rx=0.0, ry=0.0, rz=0.0, seg=12):
    bpy.ops.mesh.primitive_torus_add(major_radius=R, minor_radius=r,
        major_segments=seg, minor_segments=4, location=P(x, u, z))
    ob = bpy.context.object
    ob.rotation_euler = (rx, rz, -ry)
    return finish(ob, matname, rgb)

def mesh_obj(matname, verts, faces, rgb=(1, 1, 1)):
    """verts in game coords (x,u,z)."""
    me = bpy.data.meshes.new("m")
    me.from_pydata([P(*v) for v in verts], [], faces)
    me.update()
    ob = bpy.data.objects.new("m", me)
    bpy.context.collection.objects.link(ob)
    return finish(ob, matname, rgb)

def quad(matname, a, b, c, d, rgb=(1, 1, 1)):
    return mesh_obj(matname, [a, b, c, d], [(0, 1, 2, 3)], rgb)

def tube(matname, pts, r, rgb=(1, 1, 1), seg=6):
    import numpy as np
    verts, faces = [], []
    n = len(pts)
    for i, p in enumerate(pts):
        q = pts[min(i + 1, n - 1)]; o = pts[max(i - 1, 0)]
        d = np.array(q, float) - np.array(o, float)
        d = d / (np.linalg.norm(d) + 1e-9)
        up = np.array([0.0, 1.0, 0.0])
        if abs(d @ up) > 0.9:
            up = np.array([1.0, 0.0, 0.0])
        a = np.cross(up, d); a /= np.linalg.norm(a)
        b = np.cross(d, a)
        for j in range(seg):
            t = j / seg * 2 * math.pi
            v = np.array(p, float) + r * (math.cos(t) * a +
                                          math.sin(t) * b)
            verts.append(tuple(v))
    for i in range(n - 1):
        for j in range(seg):
            j2 = (j + 1) % seg
            faces.append((i * seg + j, i * seg + j2,
                          (i + 1) * seg + j2, (i + 1) * seg + j))
    return mesh_obj(matname, verts, faces, rgb)

# ---------- dimensions ----------
DOOR_Z = [-9.0, -2.6, 2.6, 9.0]
DOOR_W, DOOR_Y0, DOOR_Y1 = 1.15, 0.80, 2.80
CARS = [(-5.8, -1), (5.8, 1)]      # (centre z, nose dir)
WALL_X = 1.41                        # side-wall centre |x|
BRASS = (0.95, 0.72, 0.38)
STEEL = (0.85, 0.88, 0.90)

def side_wall(s, cz, nose):
    """Segmented side wall for one car/side: real door + window
    openings, interior liner on the solid parts only."""
    x = s * WALL_X
    inner = -0.44 if cz < 0 else 0.44    # gangway end
    outer = cz + nose * 4.22             # nose taper start
    z0, z1 = min(inner, outer), max(inner, outer)
    doors = [cz - 3.2, cz + 3.2]
    segs = [(z0, doors[0] - DOOR_W / 2),
            (doors[0] + DOOR_W / 2, doors[1] - DOOR_W / 2),
            (doors[1] + DOOR_W / 2, z1)]
    for (a, b) in segs:
        L, zc = b - a, (a + b) / 2
        if L < 0.05:
            continue
        # exterior bands: deep lower, cream waist, glass, header
        box("PaintDeep147", 0.08, 0.73, L, x, 1.085, zc)
        box("Cream147", 0.08, 0.27, L, x, 1.585, zc)
        box("TrainWin147", 0.04, 0.94, L, x, 2.19, zc)
        box("Paint147", 0.08, 0.40, L, x, 2.90, zc)
        # waist stripe + window sill/header rails (proud)
        box("Metal147", 0.03, 0.07, L, s * 1.46, 1.50, zc, BRASS)
        box("Metal147", 0.05, 0.06, L, s * 1.445, 1.74, zc, STEEL)
        # window mullions
        n = max(1, round(L / 1.15))
        for k in range(1, n):
            box("Paint147", 0.07, 0.98, 0.09, x, 2.19,
                a + L * k / n, (0.82, 0.90, 0.95))
        # interior liner (solid bands only; glass/door stay open)
        box("Cream147", 0.03, 0.90, L, s * 1.355, 1.26, zc,
            (1.0, 0.99, 0.95))
        box("Cream147", 0.03, 0.34, L, s * 1.355, 2.86, zc,
            (1.0, 0.99, 0.95))
        # luggage rack above the window line, inside
        if L > 1.6:
            box("Metal147", 0.34, 0.03, L - 0.3, s * 1.16, 2.68,
                zc, (0.70, 0.73, 0.76))
    # header + sign over each door opening (opening stays clear
    # below y=2.80), threshold step, jambs, route map inside
    for d in doors:
        box("Paint147", 0.09, 0.32, DOOR_W + 0.02, x, 2.94, d)
        box("Cream147", 0.03, 0.30, DOOR_W + 0.02, s * 1.355,
            2.94, d, (1.0, 0.99, 0.95))
        # exterior destination sign + lit strip
        box("Ad147", 0.04, 0.20, 0.92, s * 1.46, 2.94, d,
            (0.10, 0.16, 0.20))
        box("CabinLight147", 0.02, 0.09, 0.78, s * 1.485, 2.94, d,
            (0.75, 0.95, 1.0))
        # interior route map over the door + door indicator
        box("Ad147", 0.03, 0.24, 1.02, s * 1.33, 2.92, d,
            (0.97, 0.97, 0.94))
        box("Ad147", 0.015, 0.05, 0.88, s * 1.31, 2.92, d,
            (0.15, 0.55, 0.75))
        for k in range(3):
            box("Ad147", 0.015, 0.09, 0.09, s * 1.31, 2.92,
                d - 0.30 + k * 0.30, (0.90, 0.35, 0.30))
        box("CabinLight147", 0.03, 0.05, 0.30, s * 1.33, 2.76, d)
        # threshold + yellow edge, jambs, grab poles inside
        box("Metal147", 0.30, 0.05, DOOR_W, s * 1.34, 0.775, d,
            (0.55, 0.58, 0.60))
        box("Floor147", 0.10, 0.02, DOOR_W, s * 1.20, 0.81, d,
            (0.95, 0.78, 0.20))
        for e in (-1, 1):
            box("Dark147", 0.10, 2.0, 0.07, x, 1.80,
                d + e * (DOOR_W / 2 + 0.02), (0.8, 0.8, 0.85))
            cyl("Metal147", 0.026, 0.026, 2.18, 6, s * 1.16, 1.89,
                d + e * 0.74, BRASS)

def roof(cz, nose):
    """Arched roof loft, tapering over the nose/tail."""
    NP = 13
    inner = -0.44 if cz < 0 else 0.44
    outer = cz + nose * 4.22
    secs = [(inner, 1.0, 3.06, 3.60), (outer, 1.0, 3.06, 3.60),
            (cz + nose * 4.72, 0.87, 3.00, 3.48),
            (cz + nose * 5.08, 0.73, 2.94, 3.22)]
    verts, faces = [], []
    for (z, xs, yb, yt) in secs:
        for j in range(NP):
            fx = -1.0 + 2.0 * j / (NP - 1)
            y = yb + (yt - yb) * (1 - fx * fx) ** 0.65
            verts.append((fx * 1.45 * xs, y, z))
    for i in range(len(secs) - 1):
        for j in range(NP - 1):
            a = i * NP + j
            faces.append((a, a + NP, a + NP + 1, a + 1))
    mesh_obj("Cream147", verts, faces, (0.96, 0.97, 0.98))
    # centre roof stripe
    tube("PaintDeep147",
         [(0, 3.615, inner), (0, 3.615, outer),
          (0, 3.50, cz + nose * 4.72)], 0.035)
    # AC pods + vents, antenna fin/dome, beacon
    for pz in (-2.3, 2.3):
        box("Metal147", 1.25, 0.17, 2.5, 0, 3.62, cz + pz,
            (0.88, 0.90, 0.92), bevel=0.05)
        for k in range(3):
            box("Dark147", 1.05, 0.03, 0.16, 0, 3.715,
                cz + pz - 0.7 + k * 0.7, (0.9, 0.9, 0.95))
    box("PaintDeep147", 0.06, 0.22, 0.55, 0, 3.68,
        cz - nose * 3.6, (1, 1, 1), rx=nose * 0.25)
    sphere("Cream147", 0.16, 0.45, 3.66, cz + nose * 3.4,
           (0.95, 0.95, 0.95), scale=(1, 0.55, 1.4), seg=8)
    sphere("LevGlow147", 0.055, 0, 3.68, cz + nose * 4.35, seg=8)

def nose_end(cz, f):
    """Tapered streamlined end: side bands, windshield with a
    real opening into the cab, lights, destination box."""
    z0, z1 = cz + f * 4.22, f * 10.96
    bands = [("PaintDeep147", 0.72, 1.45, 0.92, 1.55, (1, 1, 1)),
             ("Cream147", 1.45, 1.72, 1.55, 1.78, (1, 1, 1)),
             ("TrainWin147", 1.72, 2.72, 1.78, 2.68, (1, 1, 1)),
             ("Paint147", 2.72, 3.08, 2.68, 2.96, (1, 1, 1))]
    for s in (-1, 1):
        for (mn, ya, yb, yc, yd, rgb) in bands:
            quad(mn, (s * 1.45, ya, z0), (s * 1.45, yb, z0),
                 (s * 1.04, yd, z1), (s * 1.04, yc, z1), rgb)
        # corner pillar beside the windshield
        quad("Paint147", (s * 1.04, 1.92, z1), (s * 1.04, 2.96, z1),
             (s * 0.92, 2.96, f * 10.78), (s * 0.92, 2.02, z1))
    # lower front panel + deep stripe + skirt
    box("Cream147", 2.08, 1.10, 0.08, 0, 1.47, z1)
    box("PaintDeep147", 2.10, 0.30, 0.06, 0, 1.30, z1 + f * 0.03)
    box("Dark147", 1.90, 0.55, 0.30, 0, 0.62, z1 - f * 0.10)
    # windshield glass (sloped) + frame + centre pillar + wipers
    quad("TrainWin147", (-0.92, 2.02, z1), (-0.92, 2.96, f * 10.78),
         (0.92, 2.96, f * 10.78), (0.92, 2.02, z1))
    tube("Dark147", [(-0.94, 2.00, z1 + f * 0.02),
                     (-0.94, 2.98, f * 10.76),
                     (0.94, 2.98, f * 10.76),
                     (0.94, 2.00, z1 + f * 0.02)], 0.035,
         (0.7, 0.7, 0.75))
    box("Dark147", 0.07, 0.98, 0.05, 0, 2.49, f * 10.90,
        (0.7, 0.7, 0.75), rx=f * 0.19)
    for wx in (-0.45, 0.45):
        tube("Dark147", [(wx, 2.06, z1 + f * 0.04),
                         (wx + 0.28, 2.55, f * 10.86)], 0.016,
             (0.5, 0.5, 0.55))
    # panel over windshield + destination display
    quad("Paint147", (-0.92, 2.96, f * 10.78), (-0.80, 3.22, f * 10.88),
         (0.80, 3.22, f * 10.88), (0.92, 2.96, f * 10.78))
    box("Ad147", 0.95, 0.20, 0.05, 0, 3.08, f * 10.86,
        (0.10, 0.16, 0.20), rx=f * 0.35)
    box("CabinLight147", 0.80, 0.09, 0.02, 0, 3.08, f * 10.90,
        (0.75, 0.95, 1.0), rx=f * 0.35)
    # head / tail lights with bezels, marker, coupler cover
    lamp = "Head147" if f < 0 else "Tail147"
    for hx in (-0.68, 0.68):
        cyl("Metal147", 0.20, 0.20, 0.07, 10, hx, 1.74,
            z1 + f * 0.02, (0.45, 0.42, 0.40), rx=math.pi / 2)
        cyl(lamp, 0.155, 0.155, 0.09, 10, hx, 1.74,
            z1 + f * 0.03, (1, 1, 1), rx=math.pi / 2)
        cyl("Tail147" if f < 0 else "Head147", 0.06, 0.06, 0.07,
            8, hx * 1.28, 1.74, z1 + f * 0.02, (1, 1, 1),
            rx=math.pi / 2)
    sphere("LevGlow147", 0.07, 0, 1.74, z1 + f * 0.05, seg=8)
    box("Dark147", 0.55, 0.28, 0.10, 0, 0.98, z1 + f * 0.02)

def partition(z, with_cab):
    """End / cab partition with a glazed window; cab furniture
    sits on the far side when with_cab (nose/rear ends)."""
    sgn = 1 if z > 0 else -1
    box("Cream147", 0.82, 2.22, 0.07, 0.96, 1.91, z,
        (1.0, 0.99, 0.95))
    # left segment split around the cab-door window (real hole)
    box("Cream147", 0.82, 1.14, 0.07, -0.96, 1.37, z,
        (1.0, 0.99, 0.95))
    box("Cream147", 0.82, 0.46, 0.07, -0.96, 2.79, z,
        (1.0, 0.99, 0.95))
    for px in (-1.27, -0.65):
        box("Cream147", 0.20, 0.62, 0.07, px, 2.25, z,
            (1.0, 0.99, 0.95))
    box("Cream147", 1.10, 0.90, 0.07, 0, 1.25, z, (1.0, 0.99, 0.95))
    box("Cream147", 1.10, 0.42, 0.07, 0, 2.81, z, (1.0, 0.99, 0.95))
    box("TrainWin147", 1.10, 0.90, 0.04, 0, 2.15, z)
    box("Metal147", 1.16, 0.06, 0.09, 0, 1.70, z, STEEL)
    box("Metal147", 1.16, 0.06, 0.09, 0, 2.60, z, STEEL)
    # sliding cab door outline + handle on the passenger side
    box("Paint147", 0.62, 1.14, 0.03, -0.96, 1.37, z - sgn * 0.05,
        (0.90, 0.95, 0.98))
    box("Paint147", 0.62, 0.19, 0.03, -0.96, 2.655, z - sgn * 0.05,
        (0.90, 0.95, 0.98))
    for px in (-1.22, -0.70):
        box("Paint147", 0.10, 0.62, 0.03, px, 2.25, z - sgn * 0.05,
            (0.90, 0.95, 0.98))
    box("TrainWin147", 0.40, 0.62, 0.04, -0.96, 2.25,
        z - sgn * 0.05)
    cyl("Metal147", 0.02, 0.02, 0.30, 6, -0.72, 1.55,
        z - sgn * 0.09, BRASS)
    if with_cab:
        cz2 = z + sgn * 0.72          # console centre
        box("Dark147", 1.85, 0.75, 0.55, 0, 1.18, cz2,
            (0.85, 0.88, 0.95))
        box("Dark147", 1.85, 0.10, 0.62, 0, 1.60, cz2 - sgn * 0.05,
            (0.65, 0.68, 0.75), rx=sgn * 0.35)
        for sx in (-0.52, 0.0, 0.52):
            box("Ad147", 0.42, 0.30, 0.04, sx, 1.72,
                cz2 - sgn * 0.16,
                (0.25, 0.75, 0.85) if sx else (0.30, 0.85, 0.55),
                rx=sgn * 0.35)
        for bx in (-0.55, 0.55):
            cyl("Tail147", 0.035, 0.035, 0.04, 8, bx, 1.52,
                cz2 - sgn * 0.30, (1, 1, 1), rx=math.pi / 2)
        # master controller lever + driver seat
        tube("Metal147", [(0.62, 1.55, cz2 - sgn * 0.35),
                          (0.62, 1.85, cz2 - sgn * 0.48)], 0.025,
             STEEL)
        sphere("Dark147", 0.055, 0.62, 1.88, cz2 - sgn * 0.50,
               seg=8)
        box("Seat147", 0.55, 0.13, 0.52, -0.45, 1.22,
            z + sgn * 0.38, (0.20, 0.30, 0.55))
        box("Seat147", 0.55, 0.68, 0.12, -0.45, 1.62,
            z + sgn * 0.16, (0.18, 0.27, 0.50))
        cyl("Metal147", 0.05, 0.07, 0.42, 8, -0.45, 1.0,
            z + sgn * 0.38, STEEL)
        box("CabinLight147", 0.90, 0.04, 0.22, 0, 2.96,
            z + sgn * 0.55)

def benches(cz, nose):
    """Longitudinal bench seats, segmented, priority coral by
    the doors; transverse seats at the gangway end."""
    doors = [cz - 3.2, cz + 3.2]
    inner = -0.44 if cz < 0 else 0.44
    inner_door = doors[1] if cz < 0 else doors[0]
    a = inner_door - nose * 0.78
    b = inner + nose * 0.85
    spans = [(doors[0] + 0.78, doors[1] - 0.78),
             (min(a, b), max(a, b))]
    TEAL, TEAL_D = (0.16, 0.50, 0.56), (0.13, 0.42, 0.48)
    CORAL, CORAL_D = (0.92, 0.42, 0.32), (0.80, 0.35, 0.27)
    for s in (-1, 1):
        for (a, b) in spans:
            L = b - a
            if L < 0.4:
                continue
            box("Dark147", 0.42, 0.34, L, s * 1.12, 0.97, (a + b) / 2,
                (0.75, 0.78, 0.85))
            if L > 2.4:
                secs = [(a, a + 1.1, CORAL, CORAL_D),
                        (a + 1.1, b - 1.1, TEAL, TEAL_D),
                        (b - 1.1, b, CORAL, CORAL_D)]
            else:
                secs = [(a, b, CORAL, CORAL_D)]
            for (za, zb, c, cd) in secs:
                box("Seat147", 0.54, 0.13, zb - za - 0.04,
                    s * 1.07, 1.20, (za + zb) / 2, c)
                box("Seat147", 0.13, 0.60, zb - za - 0.04,
                    s * 1.285, 1.56, (za + zb) / 2, cd)
            divs = [a, b] + [za for (za, zb, c, cd) in secs[1:]]
            mid = (a + b) / 2
            if L > 3.4:
                divs += [mid - 0.62, mid + 0.62]
            for dz in divs:             # divider armrests
                box("Metal147", 0.40, 0.05, 0.05, s * 1.08, 1.52,
                    dz, STEEL)
    # transverse seats flanking the gangway opening
    f = nose                            # facing away from gangway
    gz = (-0.96 if cz < 0 else 0.96)
    for s in (-1, 1):
        box("Seat147", 0.78, 0.13, 0.50, s * 0.92, 1.20, gz, TEAL)
        box("Seat147", 0.78, 0.60, 0.13, s * 0.92, 1.56,
            gz - f * 0.30, TEAL_D)
        box("Dark147", 0.66, 0.34, 0.38, s * 0.92, 0.97, gz,
            (0.75, 0.78, 0.85))

def interior(cz, nose):
    inner = -0.44 if cz < 0 else 0.44
    fz = (inner + nose * 10.85) / 2     # floor centre z
    fl = abs(inner - nose * 10.85)
    # floor slab (top y=0.80) + aisle + anti-slip lines
    box("Floor147", 2.74, 0.08, fl, 0, 0.76, fz, (0.42, 0.48, 0.52))
    box("Floor147", 1.15, 0.015, 9.6, 0, 0.805, cz, (0.55, 0.62, 0.66))
    for fx in (-0.45, 0.45):
        box("Floor147", 0.07, 0.018, 9.6, fx, 0.806, cz,
            (0.25, 0.30, 0.34))
    for d in (cz - 3.2, cz + 3.2):     # tactile pads at doors
        for s in (-1, 1):
            box("Floor147", 0.42, 0.018, 1.05, s * 0.98, 0.807, d,
                (0.95, 0.78, 0.20))
    # ceiling + light strips + vents + speakers
    box("Cream147", 2.56, 0.06, fl - 0.2, 0, 3.01, fz,
        (1.0, 0.99, 0.96))
    for lx in (-0.55, 0.55):
        box("CabinLight147", 0.26, 0.03, 9.2, lx, 2.955, cz)
    for k in range(3):
        box("Dark147", 0.70, 0.03, 0.42, 0, 2.975,
            cz - 2.6 + k * 2.6, (0.85, 0.88, 0.92))
    # ad frames on the header liner between the doors
    for s in (-1, 1):
        for az in (cz - 1.55, cz + 1.55):
            box("Ad147", 0.03, 0.33, 1.45, s * 1.325, 2.84, az,
                (0.96, 0.94, 0.88))
            box("Ad147", 0.02, 0.20, 0.55, s * 1.315, 2.86,
                az - 0.38, (0.30, 0.65, 0.80))
            box("Ad147", 0.02, 0.07, 0.70, s * 1.315, 2.92,
                az + 0.32, (0.92, 0.45, 0.35))
    benches(cz, nose)
    # stanchions, ceiling rails, hanging straps
    for pz in (cz - 1.6, cz, cz + 1.6):
        cyl("Metal147", 0.030, 0.030, 2.18, 6, 0, 1.89, pz, BRASS)
    for s in (-1, 1):
        tube("Metal147", [(s * 0.62, 2.62, cz - 4.3),
                          (s * 0.62, 2.62, cz + 4.3)], 0.022, STEEL)
        for k in range(5):
            hz = cz - 2.4 + k * 1.2
            tube("Dark147", [(s * 0.62, 2.62, hz),
                             (s * 0.62, 2.44, hz)], 0.014,
                 (0.9, 0.9, 0.9))
            torus("Seat147", 0.085, 0.018, s * 0.62, 2.33, hz,
                  (0.92, 0.45, 0.35), rz=math.pi / 2, seg=8)

def underframe(cz, nose):
    uc = cz - nose * 0.25
    box("Dark147", 2.30, 0.47, 10.1, 0, 0.485, uc, (0.85, 0.88, 0.95))
    for s in (-1, 1):
        box("PaintDeep147", 0.06, 0.38, 9.8, s * 1.27, 0.47, uc,
            (0.85, 0.92, 0.95))
        box("LevGlow147", 0.05, 0.12, 9.6, s * 1.31, 0.40, uc)
    for pz in (-3.4, 0.0, 3.4):        # levitation modules
        box("Dark147", 1.90, 0.30, 1.5, 0, 0.30, cz + pz,
            (0.65, 0.68, 0.75))
        torus("LevGlow147", 0.52, 0.045, 0, 0.17, cz + pz,
              (1, 1, 1), seg=12)
    # hover glow disc (JS swaps in additive material)
    bpy.ops.mesh.primitive_circle_add(vertices=28, radius=1.0,
        fill_type='NGON', location=P(0, 0.06, cz))
    ob = bpy.context.object
    ob.scale = (1.55, 5.1, 1.0)
    bpy.ops.object.transform_apply(location=False, rotation=False,
                                   scale=True)
    finish(ob, "HoverGlow147")

def gangway():
    # bellows tunnel + exterior ribs; passage stays open inside
    for s in (-1, 1):
        box("Dark147", 0.08, 2.05, 0.86, s * 1.06, 1.86, 0,
            (0.80, 0.82, 0.88))
    box("Dark147", 2.20, 0.10, 0.86, 0, 2.94, 0, (0.80, 0.82, 0.88))
    box("Floor147", 2.12, 0.07, 0.90, 0, 0.765, 0, (0.42, 0.48, 0.52))
    for k in range(4):
        rz = -0.33 + k * 0.22
        for s in (-1, 1):
            box("Dark147", 0.10, 2.30, 0.09, s * 1.30, 1.90, rz,
                (0.62, 0.65, 0.72))
        box("Dark147", 2.70, 0.12, 0.09, 0, 3.10, rz,
            (0.62, 0.65, 0.72))
    NP = 13
    verts, faces = [], []
    for z in (-0.46, 0.46):
        for j in range(NP):
            fx = -1.0 + 2.0 * j / (NP - 1)
            verts.append((fx * 1.42,
                          3.04 + 0.54 * (1 - fx * fx) ** 0.65, z))
    for j in range(NP - 1):
        faces.append((j, j + NP, j + NP + 1, j + 1))
    mesh_obj("Cream147", verts, faces, (0.94, 0.95, 0.96))
    box("Dark147", 2.30, 0.42, 0.90, 0, 0.46, 0, (0.80, 0.82, 0.88))
    for s in (-1, 1):
        box("LevGlow147", 0.05, 0.12, 0.86, s * 1.31, 0.40, 0)
    # gangway end walls around the passage opening, both cars
    for f in (-1, 1):
        z = f * 0.44
        for s in (-1, 1):
            box("Cream147", 0.80, 1.00, 0.07, s * 0.97, 1.30, z,
                (1.0, 0.99, 0.95))
            box("Cream147", 0.80, 0.42, 0.07, s * 0.97, 2.81, z,
                (1.0, 0.99, 0.95))
            for px in (0.66, 1.28):
                box("Cream147", 0.18, 0.80, 0.07, s * px, 2.20, z,
                    (1.0, 0.99, 0.95))
            box("TrainWin147", 0.44, 0.80, 0.04, s * 0.97, 2.20, z)
        box("Cream147", 1.14, 0.30, 0.07, 0, 2.87, z,
            (1.0, 0.99, 0.95))
        box("Ad147", 0.80, 0.20, 0.03, 0, 2.87, z - f * 0.05,
            (0.15, 0.50, 0.70))

def build_train():
    for (cz, nose) in CARS:
        for s in (-1, 1):
            side_wall(s, cz, nose)
        roof(cz, nose)
        nose_end(cz, nose)
        interior(cz, nose)
        underframe(cz, nose)
        partition(cz + nose * 3.98, with_cab=True)
    gangway()
    # side logo / car-number plates near each cab
    for (cz, nose) in CARS:
        for s in (-1, 1):
            lz = -1.23 if cz < 0 else 1.23   # gangway-side panel
            box("Ad147", 0.03, 0.34, 0.85, s * 1.465, 1.06, lz,
                (0.95, 0.95, 0.92))
            box("Ad147", 0.02, 0.12, 0.65, s * 1.48, 1.06, lz,
                (0.15, 0.50, 0.70))

def build_doors():
    """8 single-leaf sliding doors, own nodes, origin centred."""
    di = 0
    for s in (-1, 1):                    # west doors first
        for d in DOOR_Z:
            cz = -5.8 if d < 0 else 5.8
            slide_dir = -1 if d > cz else 1   # toward car centre
            x = s * 1.47
            parts = []
            # frame-style leaf: solid lower panel, big window
            parts.append(box("Paint147", 0.06, 0.82, 1.18,
                             x, 1.21, d, (0.94, 0.98, 1.0)))
            parts.append(box("Paint147", 0.06, 0.20, 1.18,
                             x, 2.70, d, (0.94, 0.98, 1.0)))
            for e in (-1, 1):
                parts.append(box("Paint147", 0.06, 0.98, 0.15,
                                 x, 2.11, d + e * 0.515,
                                 (0.94, 0.98, 1.0)))
            # waist stripe aligned with the bodyside + seal + grip
            parts.append(box("Paint147", 0.03, 0.09, 1.18,
                             s * 1.505, 1.50, d, (0.30, 0.55, 0.65)))
            parts.append(box("Paint147", 0.02, 1.96, 0.05,
                             s * 1.50, 1.80, d - slide_dir * 0.565,
                             (0.18, 0.22, 0.26)))
            parts.append(box("TrainWin147", 0.04, 0.96, 0.88, x,
                             2.11, d))
            for ob in parts:
                for lst in BUCKETS.values():
                    if ob in lst:
                        lst.remove(ob)
            bpy.ops.object.select_all(action='DESELECT')
            for ob in parts:
                ob.select_set(True)
            bpy.context.view_layer.objects.active = parts[0]
            bpy.ops.object.join()
            door = bpy.context.object
            door.name = "door_%d" % di
            while door.data.uv_layers:
                door.data.uv_layers.remove(door.data.uv_layers[0])
            bpy.context.scene.cursor.location = P(x, 1.80, d)
            bpy.ops.object.origin_set(type='ORIGIN_CURSOR')
            door["baseX"] = x
            door["baseY"] = 1.80
            door["baseZ"] = d
            door["side"] = s
            door["slideDir"] = slide_dir
            door["slideDist"] = 1.24
            di += 1

def join_buckets():
    for matname, obs in list(BUCKETS.items()):
        if not obs:
            continue
        bpy.ops.object.select_all(action='DESELECT')
        for o in obs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = obs[0]
        if len(obs) > 1:
            bpy.ops.object.join()
        ob = bpy.context.object
        ob.name = matname
        while ob.data.uv_layers:
            ob.data.uv_layers.remove(ob.data.uv_layers[0])
    BUCKETS.clear()

build_train()
build_doors()
join_buckets()

# report + export
tris = 0
for ob in bpy.context.scene.objects:
    if ob.type == 'MESH':
        tris += sum(len(p.vertices) - 2 for p in ob.data.polygons)
print("OBJECTS", [o.name for o in bpy.context.scene.objects])
print("TRIS", tris)
out = os.path.join(ROOT, "assets/outdoor/levtrain147.glb")
os.makedirs(os.path.dirname(out), exist_ok=True)
bpy.ops.object.select_all(action='SELECT')
bpy.ops.export_scene.gltf(filepath=out, export_format='GLB',
    export_yup=True, export_apply=True, export_extras=True,
    export_vertex_color='ACTIVE')
def quantize_normals(path):
    """Rewrite NORMAL accessors as normalized int8
    (KHR_mesh_quantization; three.js GLTFLoader supports it).
    Positions/transforms untouched, so JS door sliding and
    material lookup are unaffected.  Saves ~9 bytes/vertex."""
    import json, struct
    data = open(path, 'rb').read()
    jlen = struct.unpack('<I', data[12:16])[0]
    gltf = json.loads(data[20:20 + jlen])
    boff = 20 + jlen
    blen = struct.unpack('<I', data[boff:boff + 4])[0]
    buf = data[boff + 8:boff + 8 + blen]
    normal_views = {}
    for mesh in gltf['meshes']:
        for prim in mesh['primitives']:
            ai = prim['attributes'].get('NORMAL')
            if ai is not None:
                acc = gltf['accessors'][ai]
                assert acc.get('byteOffset', 0) == 0
                normal_views[acc['bufferView']] = acc
    new_buf = bytearray()
    for vi, view in enumerate(gltf['bufferViews']):
        chunk = buf[view['byteOffset']:
                    view['byteOffset'] + view['byteLength']]
        if vi in normal_views:
            acc = normal_views[vi]
            n = acc['count'] * 3
            floats = struct.unpack('<%df' % n, chunk[:n * 4])
            chunk = bytes(struct.pack(
                '<%db' % n,
                *[max(-127, min(127, round(v * 127)))
                  for v in floats]))
            acc['componentType'] = 5120      # BYTE
            acc['normalized'] = True
            acc.pop('min', None); acc.pop('max', None)
        while len(new_buf) % 4:
            new_buf.append(0)
        view['byteOffset'] = len(new_buf)
        view['byteLength'] = len(chunk)
        new_buf += chunk
    gltf['buffers'][0]['byteLength'] = len(new_buf)
    ext = gltf.setdefault('extensionsUsed', [])
    if 'KHR_mesh_quantization' not in ext:
        ext.append('KHR_mesh_quantization')
    js = json.dumps(gltf, separators=(',', ':')).encode()
    js += b' ' * ((4 - len(js) % 4) % 4)
    new_buf += b'\0' * ((4 - len(new_buf) % 4) % 4)
    total = 12 + 8 + len(js) + 8 + len(new_buf)
    with open(path, 'wb') as fh:
        fh.write(struct.pack('<III', 0x46546C67, 2, total))
        fh.write(struct.pack('<II', len(js), 0x4E4F534A)); fh.write(js)
        fh.write(struct.pack('<II', len(new_buf), 0x004E4942))
        fh.write(new_buf)

quantize_normals(out)
print("EXPORTED", out, os.path.getsize(out))
print("DONE train147")
