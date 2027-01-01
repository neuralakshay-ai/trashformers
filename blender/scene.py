# ------------------------------------------------------------
#  TRASHFORMERS - the film of the login page, made in Blender with Python
#  A street bin unfolds and lifts out: a city (admin), a thali (restaurant), a food crate (ngo)
#
#  One picture : blender -b --factory-startup --python scene.py -- ngo --still 60 --scale 50
#  All pictures: blender -b --factory-startup --python scene.py -- ngo
#  Save scene  : blender -b --factory-startup --python scene.py -- ngo --save
# ------------------------------------------------------------
import argparse
import math
import os
import random
import sys
import time

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
OPEN = 60          # frames 0..60: the bin opens
IDLE = 96          # frames 60..156: the camera moves around the open bin. The film plays them forwards and then backwards
FPS = 24
PETALS = 8

p = argparse.ArgumentParser()
p.add_argument("role", choices=["admin", "restaurant", "ngo"])
p.add_argument("--still", type=int, nargs="*")
p.add_argument("--scale", type=int, default=100)
p.add_argument("--samples", type=int, default=72)
p.add_argument("--denoiser", default="OPENIMAGEDENOISE", choices=["OPTIX", "OPENIMAGEDENOISE"])
p.add_argument("--start", type=int, default=0)
p.add_argument("--end", type=int, default=OPEN + IDLE)
p.add_argument("--width", type=int, default=3840)
p.add_argument("--step", type=int, default=1)
p.add_argument("--save", action="store_true")
p.add_argument("--out", default=os.path.join(HERE, "frames"))
args = p.parse_args(sys.argv[sys.argv.index("--") + 1:])
CLOCK = time.time()
ROLE = args.role
random.seed(7)
rng = np.random.default_rng(7)

GLOW = {"admin": ((.16, .10, 1), (.02, .45, 1)),
        "restaurant": ((1, .07, .22), (1, .30, .03)),
        "ngo": ((.03, .80, .22), (.55, .85, .04))}[ROLE]

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
col = scene.collection


# ============================================================
# SMALL HELPERS
# ============================================================
def add(name, mesh, mat=None, parent=None, loc=(0, 0, 0), rot=(0, 0, 0), sharp=35, bevel=0):
    ob = bpy.data.objects.new(name, mesh)
    col.objects.link(ob)
    if mat and not mesh.materials:
        mesh.materials.append(mat)
    ob.location, ob.rotation_euler, ob.parent = loc, rot, parent
    if sharp:
        mesh.shade_smooth()
        mesh.set_sharp_from_angle(angle=math.radians(sharp))
    if bevel:
        m = ob.modifiers.new("Bevel", "BEVEL")
        m.width, m.segments, m.limit_method, m.angle_limit = bevel, 3, "ANGLE", math.radians(40)
        m.harden_normals = True
    return ob


def mesh_of(verts, faces, name="mesh"):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.update()
    return me


def bm_mesh(build):
    bm = bmesh.new()
    build(bm)
    me = bpy.data.meshes.new("mesh")
    bm.to_mesh(me)
    bm.free()
    return me


def box(sx, sy, sz):
    return bm_mesh(lambda bm: (bmesh.ops.create_cube(bm, size=1), bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)))


def ball(r, seg=24):
    return bm_mesh(lambda bm: bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=r))


def tube(r, h, seg=32, r2=None):
    """Cylinder that stands on z = 0"""
    def build(bm):
        bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r if r2 is None else r2, depth=h)
        bmesh.ops.translate(bm, vec=(0, 0, h / 2), verts=bm.verts)
    return bm_mesh(build)


def lathe(profile, seg=96):
    """Turn a line of (radius, height) points around the z axis"""
    verts, faces = [], []
    for r, z in profile:
        for i in range(seg):
            a = 2 * math.pi * i / seg
            verts.append((max(r, 1e-5) * math.cos(a), max(r, 1e-5) * math.sin(a), z))
    for j in range(len(profile) - 1):
        for i in range(seg):
            k = (i + 1) % seg
            faces.append((j * seg + i, j * seg + k, (j + 1) * seg + k, (j + 1) * seg + i))
    return mesh_of(verts, faces)


def torus(R, r, seg=96, ring=12):
    pts = [(R + r * math.cos(2 * math.pi * i / ring), r * math.sin(2 * math.pi * i / ring)) for i in range(ring + 1)]
    return lathe(pts, seg)


def cable(points, r, mat, parent=None):
    cu = bpy.data.curves.new("cable", "CURVE")
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution, cu.resolution_u = "3D", r, 4, 16
    s = cu.splines.new("BEZIER")
    s.bezier_points.add(len(points) - 1)
    for b, co in zip(s.bezier_points, points):
        b.co, b.handle_left_type, b.handle_right_type = co, "AUTO", "AUTO"
    cu.materials.append(mat)
    ob = bpy.data.objects.new("cable", cu)
    col.objects.link(ob)
    ob.parent = parent
    return ob


def empty(name, parent=None, loc=(0, 0, 0)):
    ob = bpy.data.objects.new(name, None)
    col.objects.link(ob)
    ob.location, ob.parent = loc, parent
    return ob


# ============================================================
# MATERIALS
# ============================================================
class Mat:
    """A material with short names for the shader nodes"""
    def __init__(self, name, **values):
        self.m = bpy.data.materials.new(name)
        self.t = self.m.node_tree
        self.t.nodes.clear()
        self.out = self.n("ShaderNodeOutputMaterial")
        self.b = self.n("ShaderNodeBsdfPrincipled")
        self.link(self.b.outputs[0], self.out.inputs[0])
        for key, value in values.items():
            self.set(key.replace("_", " "), value)

    def n(self, kind, **inputs):
        node = self.t.nodes.new(kind)
        for key, value in inputs.items():
            node.inputs[key.replace("_", " ")].default_value = value
        return node

    def link(self, a, b):
        self.t.links.new(a, b)

    def set(self, key, value):
        socket = self.b.inputs[key]
        if hasattr(value, "is_linked"):
            self.link(value, socket)
        elif isinstance(value, tuple):
            socket.default_value = (*value, 1) if len(value) == 3 and len(socket.default_value) == 4 else value
        else:
            socket.default_value = value

    def coord(self, kind="Object", scale=(1, 1, 1)):
        mp = self.n("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = scale
        self.link(self.n("ShaderNodeTexCoord").outputs[kind], mp.inputs[0])
        return mp.outputs[0]

    def noise(self, scale, detail=4, vec=None, rough=.55):
        nd = self.n("ShaderNodeTexNoise", Scale=scale, Detail=detail, Roughness=rough)
        self.link(vec or self.coord(), nd.inputs["Vector"])
        return nd.outputs[0]

    def ramp(self, fac, *stops):
        nd = self.n("ShaderNodeValToRGB")
        self.link(fac, nd.inputs[0])
        el = nd.color_ramp.elements
        while len(el) < len(stops):
            el.new(.5)
        for e, (pos, c) in zip(el, stops):
            e.position = pos
            e.color = (*c, 1) if isinstance(c, tuple) else (c, c, c, 1)
        return nd.outputs[0]

    def mix(self, fac, a, b):
        nd = self.t.nodes.new("ShaderNodeMix")
        nd.data_type = "RGBA"
        for s, v in ((nd.inputs[0], fac), (nd.inputs[6], a), (nd.inputs[7], b)):
            if hasattr(v, "is_linked"):
                self.link(v, s)
            else:
                s.default_value = (*v, 1) if isinstance(v, tuple) else v
        return nd.outputs[2]

    def math(self, op, a, b=0.0):
        nd = self.t.nodes.new("ShaderNodeMath")
        nd.operation = op
        for s, v in zip(nd.inputs, (a, b)):
            if hasattr(v, "is_linked"):
                self.link(v, s)
            else:
                s.default_value = v
        return nd.outputs[0]

    def bump(self, height, strength=.3, distance=.01):
        nd = self.n("ShaderNodeBump", Strength=strength, Distance=distance)
        self.link(height, nd.inputs["Height"])
        self.set("Normal", nd.outputs[0])

    def edge(self, radius=.008):
        """1 at the edges of an object, 0 on flat parts: for worn paint"""
        bv = self.t.nodes.new("ShaderNodeBevel")
        bv.samples = 4
        bv.inputs["Radius"].default_value = radius
        dot = self.t.nodes.new("ShaderNodeVectorMath")
        dot.operation = "DOT_PRODUCT"
        self.link(bv.outputs[0], dot.inputs[0])
        self.link(self.n("ShaderNodeNewGeometry").outputs["Normal"], dot.inputs[1])
        return self.math("SUBTRACT", 1.0, dot.outputs["Value"])


def glow(name, colour, strength):
    m = Mat(name, Base_Color=(0, 0, 0), Emission_Color=colour, Emission_Strength=strength, Roughness=.3)
    return m


def steel(name="steel", base=.55, rough=.28, dirt=.35):
    m = Mat(name, Metallic=1.0)
    grime = m.noise(5, 8)
    m.set("Base Color", m.ramp(grime, (.35, (base * (1 - dirt),) * 3), (.65, (base, base * 1.0, base * 1.02))))
    fine = m.noise(1, 3, m.coord(scale=(30, 30, 400)))
    m.set("Roughness", m.math("ADD", m.math("MULTIPLY", grime, .25), m.math("ADD", m.math("MULTIPLY", fine, .1), rough - .15)))
    m.bump(fine, .06, .002)
    return m.m


def paint():
    """Old green paint of a street bin: worn at the edges, dirty at the bottom"""
    m = Mat("paint")
    chips = m.noise(26, 9, rough=.7)
    big = m.noise(4, 6)
    wear = m.math("ADD", m.math("MULTIPLY", m.edge(), 1.6), m.math("MULTIPLY", chips, .75))
    bare = m.ramp(wear, (.50, 0.0), (.53, 1.0))
    green = m.mix(m.ramp(big, (.35, 0.0), (.7, 1.0)), (.012, .085, .055), (.02, .13, .085))
    dirt = m.ramp(m.noise(9, 8), (.48, 0.0), (.75, .75))
    m.set("Base Color", m.mix(bare, m.mix(dirt, green, (.030, .022, .014)), (.42, .40, .38)))
    m.set("Metallic", bare)
    m.set("Roughness", m.math("ADD", .24, m.math("MULTIPLY", big, .3)))
    m.set("Coat Weight", .35)
    m.set("Coat Roughness", .12)
    m.bump(m.math("SUBTRACT", m.math("MULTIPLY", chips, .25), bare), .25, .002)
    return m.m


PAINT = paint()
STEEL = steel()
CHROME = Mat("chrome", Base_Color=(.75, .76, .78), Metallic=1.0, Roughness=.08).m
DARK = Mat("dark", Base_Color=(.018, .018, .02), Metallic=.6, Roughness=.38).m
RUBBER = Mat("rubber", Base_Color=(.012, .012, .012), Roughness=.6).m
COPPER = Mat("copper", Base_Color=(.75, .30, .13), Metallic=1.0, Roughness=.22).m
GLASS = Mat("visor", Base_Color=(.004, .004, .006), Roughness=.04, Coat_Weight=1.0).m
WHITE = Mat("stencil", Base_Color=(.75, .73, .66), Roughness=.5).m
EYES = glow("eyes", (1, .55, .16), 6)
GLOW_A = glow("glow a", GLOW[0], 0)
GLOW_B = glow("glow b", GLOW[1], 0)


# ============================================================
# THE BIN
# ============================================================
bot = empty("bot")
R0, R1, Z0, ZM, Z1 = .44, .50, .13, .56, 1.0


def radius(z):
    return R0 + (R1 - R0) * (z - Z0) / (Z1 - Z0)


def panel(z_low, z_high):
    """One curved wall panel with ribs. Its origin is the hinge at the bottom."""
    half = math.pi / PETALS - .012
    nu, nv, verts, faces = 40, 10, [], []
    hinge = radius(z_low)
    for side in (0, 1):
        for j in range(nv + 1):
            z = z_low + (z_high - z_low) * j / nv
            for i in range(nu + 1):
                u = -1 + 2 * i / nu
                a = u * half
                r = radius(z) - (.028 if side else 0)
                if not side:
                    edge = min(1, (1 - abs(u)) * 6) * min(1, min(j, nv - j) / 1.5)
                    r += .009 * edge * (.5 + .5 * math.cos(u * math.pi * 5))
                verts.append((r * math.cos(a) - hinge, r * math.sin(a), z - z_low))
    row, off = nu + 1, (nu + 1) * (nv + 1)
    for j in range(nv):
        for i in range(nu):
            q = (j * row + i, j * row + i + 1, (j + 1) * row + i + 1, (j + 1) * row + i)
            faces.append(q)
            faces.append(tuple(off + k for k in reversed(q)))
    border = [i for i in range(row)] + [j * row + nu for j in range(1, nv + 1)] + \
             [nv * row + i for i in range(nu - 1, -1, -1)] + [j * row for j in range(nv - 1, 0, -1)]
    for a, b in zip(border, border[1:] + border[:1]):
        faces.append((b, a, off + a, off + b))
    return mesh_of(verts, faces)


lower, upper = [], []
for i in range(PETALS):
    a = -math.pi / 2 + 2 * math.pi * i / PETALS
    r = radius(Z0)
    lo = add(f"lower {i}", panel(Z0, ZM), PAINT, bot, (r * math.cos(a), r * math.sin(a), Z0), (0, 0, a), bevel=.004)
    up = add(f"upper {i}", panel(ZM, Z1), PAINT, lo, (radius(ZM) - r, 0, ZM - Z0), bevel=.004)
    lower.append(lo)
    upper.append(up)
    for ob, h in ((lo, ZM - Z0), (up, Z1 - ZM)):
        lean = (R1 - R0) / (Z1 - Z0)
        # inside of the panel: a dark plate, a light line and two pistons
        add("plate", box(.014, .20, h * .82), DARK, ob, (-.034 + lean * h / 2, 0, h / 2), (0, math.atan(lean), 0), bevel=.004)
        add("line", box(.008, .016, h * .70), GLOW_A.m if i % 2 else GLOW_B.m, ob, (-.044 + lean * h / 2, 0, h / 2), (0, math.atan(lean), 0))
        for y in (-.07, .07):
            add("piston", tube(.010, h * .66, 16), CHROME, ob, (-.045 + lean * h * .15, y, h * .15), (0, math.atan(lean), 0))
            add("nut", tube(.015, .05, 6), STEEL, ob, (-.046 + lean * h * .15, y, h * .13), (0, math.atan(lean), 0), bevel=.002)
    add("hinge", tube(.017, .24, 20), STEEL, lo, (-.012, .12, 0), (math.pi / 2, 0, 0), bevel=.002)
    add("hinge", tube(.014, .22, 20), STEEL, up, (-.012, .11, 0), (math.pi / 2, 0, 0), bevel=.002)

# name on the front panel, bent around the bin
cu = bpy.data.curves.new("name", "FONT")
cu.body, cu.size, cu.align_x, cu.align_y, cu.space_character = "TRASHFORMERS", .043, "CENTER", "CENTER", 1.05
tmp = bpy.data.objects.new("tmp", cu)
col.objects.link(tmp)
bpy.context.view_layer.update()
me = bpy.data.meshes.new_from_object(tmp)
bpy.data.objects.remove(tmp)
bm = bmesh.new()
bm.from_mesh(me)
bmesh.ops.triangulate(bm, faces=bm.faces)
bmesh.ops.subdivide_edges(bm, edges=[e for e in bm.edges if e.calc_length() > .012], cuts=2)
for v in bm.verts:
    z = .30 + v.co.y
    rr = radius(ZM + z) + .0162
    v.co = Vector((rr * math.cos(v.co.x / rr) - radius(ZM), rr * math.sin(v.co.x / rr), z))
bm.to_mesh(me)
bm.free()
me.materials.clear()
# a small sign plate behind the name
half = .17 / R1
pv, pf = [], []
for j, z in enumerate((.262, .338)):
    for i in range(25):
        a = -half + 2 * half * i / 24
        rr = radius(ZM + z) + .0150          # in front of the ribs
        pv.append((rr * math.cos(a) - radius(ZM), rr * math.sin(a), z))
for i in range(24):
    pf.append((i, i + 1, 26 + i, 25 + i))
add("sign plate", mesh_of(pv, pf), DARK, upper[0])
add("name", me, WHITE, upper[0], sharp=0)

# foot, core and rings inside
add("foot", lathe([(0, .02), (.43, .02), (.455, .035), (.455, .10), (.44, .125), (.36, .13), (0, .13)]), STEEL, bot)
add("foot rubber", torus(.44, .026), RUBBER, bot, (0, 0, .03))
for i in range(24):
    a = 2 * math.pi * i / 24
    add("bolt", tube(.009, .008, 6), CHROME, bot, (.405 * math.cos(a), .405 * math.sin(a), .13))
add("core", lathe([(0, .13), (.29, .13), (.29, .17), (.24, .19), (.24, .26), (.27, .28), (.27, .33), (.22, .35), (.22, .43), (.30, .45), (.30, .49), (.10, .50)]), DARK, bot)
for z, R, m in ((.225, .245, GLOW_B.m), (.39, .225, GLOW_A.m), (.47, .303, GLOW_B.m)):
    add("ring", torus(R, .007), m, bot, (0, 0, z))
for z, R in ((.15, .295), (.305, .275), (.445, .30)):
    add("copper ring", torus(R, .008), COPPER, bot, (0, 0, z))
for i in range(28):
    a = 2 * math.pi * i / 28
    add("fin", box(.05, .008, .085), STEEL, bot, (.255 * math.cos(a), .255 * math.sin(a), .225), (0, 0, a))
for i in range(10):
    a = 2 * math.pi * (i + .5) / 10
    c, s = math.cos(a), math.sin(a)
    add("small piston", tube(.013, .27, 16), CHROME, bot, (.32 * c, .32 * s, .14))
    add("small piston 2", tube(.021, .13, 16), DARK, bot, (.32 * c, .32 * s, .14), bevel=.003)
    cable([(.38 * c, .38 * s, .13), (.36 * c - .05 * s, .36 * s + .05 * c, .26), (.29 * c, .29 * s, .42)], .008,
          random.choice([RUBBER, RUBBER, COPPER]), bot)

# tray that lifts the food
tray = empty("tray", bot, (0, 0, .50))
add("tray", lathe([(0, 0), (.355, 0), (.365, .008), (.365, .030), (.355, .036), (.345, .030), (0, .030)], 128), STEEL, tray)
add("tray light", torus(.367, .005), GLOW_B.m, tray, (0, 0, .018))
lift = [add(f"lift {i}", tube(r, .40, 40), CHROME if i % 2 else DARK, bot, (0, 0, .10), bevel=.003) for i, r in enumerate((.085, .068))]
TRAY_TOP = .030

# head: the lid with a visor and two eyes, on two telescope arms
head = empty("head", bot, (0, 0, Z1))
tilt = empty("tilt", head)
add("lid", lathe([(.50, .0), (.545, .0), (.552, .008), (.552, .055), (.545, .065), (.525, .07), (.525, .20), (.545, .205),
                  (.548, .215), (.545, .235), (.50, .265), (.40, .305), (.28, .335), (.14, .35), (0, .354)], 160), STEEL, tilt, bevel=.003)
add("lid inside", lathe([(.545, .0), (.50, -.012), (.47, .0), (.45, .06), (.30, .09), (.12, .09), (.10, .06), (0, .06)]), DARK, tilt)
add("lid light", torus(.40, .008), GLOW_A.m, tilt, (0, 0, .072))
add("lid light 2", torus(.20, .008), GLOW_B.m, tilt, (0, 0, .086))
add("handle", torus(.10, .018, 64, 16), CHROME, tilt, (0, 0, .36), (math.pi / 2, 0, 0))
for x in (-.10, .10):
    add("handle foot", tube(.030, .045, 24), STEEL, tilt, (x, 0, .325), bevel=.004)
for i in range(20):
    a = 2 * math.pi * (i + .5) / 20
    add("lid bolt", tube(.009, .008, 6), CHROME, tilt, (.552 * math.cos(a), .552 * math.sin(a), .032), (0, math.pi / 2, a))


def band(r, half_angle, z_low, z_high, corner, seg=48):
    """Curved plate with round corners, facing the camera (-y)"""
    w, h = r * half_angle, (z_high - z_low) / 2
    verts = []
    for cx, cy, start in ((w - corner, h - corner, 0), (-w + corner, h - corner, 90), (-w + corner, -h + corner, 180), (w - corner, -h + corner, 270)):
        for k in range(9):
            a = math.radians(start + k * 90 / 8)
            verts.append((cx + corner * math.cos(a), cy + corner * math.sin(a), 0))
    me = mesh_of(verts, [tuple(range(len(verts)))])
    bm = bmesh.new()
    bm.from_mesh(me)
    for k in range(1, seg):
        x = -w + 2 * w * k / seg
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], plane_co=(x, 0, 0), plane_no=(1, 0, 0))
    for v in bm.verts:
        a = v.co.x / r
        v.co = Vector((r * math.sin(a), -r * math.cos(a), v.co.y))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bm.faces[0].normal.y > 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    return me


visor = add("visor", band(.548, .92, -.055, .055, .045), GLASS, tilt, (0, 0, .137))
s = visor.modifiers.new("Solid", "SOLIDIFY")
s.thickness, s.offset = .02, 0
eyes = []
for x in (-1, 1):
    e = add("eye", band(.561, .125, -.030, .030, .028, 16), EYES.m, tilt, (0, 0, .137), (0, 0, x * .30))
    eyes.append(e)

arms = []
for x in (-.41, .41):
    for i, (r, m) in enumerate(((.030, DARK), (.023, CHROME), (.016, CHROME))):
        arms.append((i, add(f"arm {i}", tube(r, .82, 32), m, bot, (x * .86, .24, .14), bevel=.003)))
        add("collar", torus(r, .006, 32), COPPER, arms[-1][1], (0, 0, .815))


# ============================================================
# WHAT THE BIN LIFTS OUT
# ============================================================
gift = empty("gift", tray, (0, 0, TRAY_TOP))
moving = []             # (object, start height, phase) - moves a little in the loop


def scatter(base_verts, base_faces, places, name, mat):
    """Many copies of a small shape as one mesh. places: list of 4x4 matrices"""
    bv = np.c_[np.array(base_verts, float), np.ones(len(base_verts))]
    allv = np.concatenate([(bv @ np.array(M).T)[:, :3] for M in places])
    n = len(base_verts)
    faces = [tuple(i + k * n for i in f) for k in range(len(places)) for f in base_faces]
    me = mesh_of(allv, faces, name)
    at = me.attributes.new("tint", "FLOAT", "POINT")
    at.data.foreach_set("value", np.repeat(rng.random(len(places)), n).astype(np.float32))
    return add(name, me, mat, gift, sharp=180)


def grain(length, width):
    seg, prof = 6, [(0, -1), (.55, -.8), (1, -.3), (1, .3), (.55, .8), (0, 1)]
    v = [(r * width * math.cos(2 * math.pi * i / seg), r * width * math.sin(2 * math.pi * i / seg), z * length) for r, z in prof for i in range(seg)]
    f = [(j * seg + i, j * seg + (i + 1) % seg, (j + 1) * seg + (i + 1) % seg, (j + 1) * seg + i) for j in range(len(prof) - 1) for i in range(seg)]
    return v, f


def turn():
    return Matrix.Rotation(random.uniform(0, 6.28), 4, "Z") @ Matrix.Rotation(random.uniform(1.1, 1.9), 4, "X")


def leaf_mat():
    m = Mat("leaf", Roughness=.4, Subsurface_Weight=.2)
    at = m.t.nodes.new("ShaderNodeAttribute")
    at.attribute_name = "tint"
    m.set("Base Color", m.ramp(at.outputs["Fac"], (0, (.03, .16, .012)), (1, (.10, .32, .03))))
    return m.m


LEAF_V = [(0, 0, 0), (.004, .003, .001), (.010, .006, .002), (.015, .002, .001), (.019, 0, 0), (.015, -.003, .001), (.010, -.006, .002), (.004, -.003, .001), (.010, 0, 0)]
LEAF_F = [(0, 1, 8), (1, 2, 8), (2, 3, 8), (3, 4, 8), (4, 5, 8), (5, 6, 8), (6, 7, 8), (7, 0, 8)]


def leaves(spots):
    scatter(LEAF_V, LEAF_F, [Matrix.Translation(s) @ Matrix.Rotation(random.uniform(0, 6.28), 4, "Z") @ Matrix.Rotation(random.uniform(-.5, .5), 4, "X") for s in spots], "leaves", leaf_mat())


def make_thali():
    dish = steel("dish", .72, .20, .1)
    add("thali", lathe([(0, .006), (.27, .006), (.285, .012), (.300, .034), (.308, .036), (.306, .030), (.290, .004), (0, .0)], 160), dish, gift)

    # biryani: thousands of rice grains on a small hill
    m = Mat("rice", Roughness=.42, Subsurface_Weight=.35, Subsurface_Scale=.004)
    at = m.t.nodes.new("ShaderNodeAttribute")
    at.attribute_name = "tint"
    m.set("Base Color", m.ramp(at.outputs["Fac"], (0, (.92, .80, .56)), (.5, (.95, .70, .22)), (.8, (.95, .46, .04)), (1, (.80, .28, .02))))
    cx, cy, RH, H = .0, -.115, .125, .085
    hill = lambda q: H * max(0, 1 - q * q) ** .62
    core = Mat("rice core", Base_Color=(.62, .38, .10), Roughness=.7).m
    add("rice core", lathe([(RH * q * .97, hill(q) * .93) for q in np.linspace(1, 0, 14)]), core, gift, (cx, cy, .006))
    places = []
    for _ in range(6500):
        q, a = math.sqrt(random.random()) * 1.03, random.uniform(0, 6.28)
        z = hill(min(q, 1)) + random.uniform(-.003, .005)
        places.append(Matrix.Translation((cx + RH * q * math.cos(a), cy + RH * q * math.sin(a), .010 + z)) @ turn())
    scatter(*grain(.0062, .0014), places, "rice", m.m)
    # peas, carrot and fried onion on the rice
    pea = Mat("pea", Base_Color=(.10, .34, .03), Roughness=.3, Subsurface_Weight=.2).m
    carrot = Mat("carrot", Base_Color=(.80, .20, .02), Roughness=.35, Subsurface_Weight=.2).m
    onion = Mat("onion", Base_Color=(.20, .060, .012), Roughness=.35).m
    for k in range(60):
        q, a = math.sqrt(random.random()) * .92, random.uniform(0, 6.28)
        pos = (cx + RH * q * math.cos(a), cy + RH * q * math.sin(a), .013 + hill(q))
        if k % 3 == 0:
            add("pea", ball(.0058, 16), pea, gift, pos)
        elif k % 3 == 1:
            add("carrot", box(.010, .010, .008), carrot, gift, pos, (random.random(), random.random(), random.random()), bevel=.0015)
        else:
            e = random.uniform(0, 6.28)
            cable([(pos[0] - .014 * math.cos(e), pos[1] - .014 * math.sin(e), pos[2]), (pos[0], pos[1] + .005, pos[2] + .008), (pos[0] + .014 * math.cos(e), pos[1] + .014 * math.sin(e), pos[2] + .001)], .0016, onion, gift)
    spots = [(cx + RH * q * math.cos(a), cy + RH * q * math.sin(a), .016 + hill(q)) for q, a in ((math.sqrt(random.random()) * .8, random.uniform(0, 6.28)) for _ in range(16))]

    # three bowls
    def curry(name, c1, c2, rough=.16):
        m = Mat(name, Roughness=rough, Coat_Weight=.6, Coat_Roughness=.05, Subsurface_Weight=.15, Subsurface_Scale=.01)
        nz = m.noise(55, 7)
        m.set("Base Color", m.ramp(nz, (.35, c1), (.65, c2)))
        m.bump(nz, .5, .006)
        return m.m
    bowls = [(-.175, .045, curry("dal", (.75, .30, .02), (.90, .50, .06))),
             (.0, .125, curry("paneer curry", (.38, .035, .006), (.68, .13, .015))),
             (.175, .045, curry("raita", (.78, .76, .70), (.86, .85, .80), .3))]
    for x, y, fill in bowls:
        add("bowl", lathe([(0, .008), (.052, .008), (.066, .020), (.074, .060), (.079, .062), (.078, .056), (.070, .014), (.055, .002), (0, .002)], 96), dish, gift, (x, y, .006))
        add("fill", lathe([(.0735, .051), (.066, .0525), (.03, .055), (0, .056)], 64), fill, gift, (x, y, .006))
        spots += [(x + random.uniform(-.04, .04), y + random.uniform(-.04, .04), .065) for _ in range(9)]
    pm = Mat("paneer", Base_Color=(.86, .78, .62), Roughness=.45, Subsurface_Weight=.3, Subsurface_Scale=.01).m
    for x, y in ((-.03, .10), (.02, .145), (.035, .10), (-.015, .15), (.0, .12)):
        add("paneer", box(.026, .026, .022), pm, gift, (x, y, .064), (random.uniform(-.3, .3), random.uniform(-.3, .3), random.uniform(0, 3)), bevel=.003)
    seed = Mat("chilli powder", Base_Color=(.5, .03, .01), Roughness=.6).m
    scatter(*grain(.0014, .001), [Matrix.Translation((.175 + random.gauss(0, .018), .045 + random.gauss(0, .018), .0625)) for _ in range(160)], "chilli", seed)

    # rotis
    m = Mat("roti", Roughness=.65, Subsurface_Weight=.1, Subsurface_Scale=.004)
    spot = m.noise(38, 5)
    m.set("Base Color", m.ramp(spot, (.40, (.74, .50, .25)), (.56, (.60, .33, .12)), (.66, (.16, .06, .02))))
    m.bump(m.noise(60, 6), .5, .004)
    for k, (x, y, rz) in enumerate(((.175, -.10, .2), (.185, -.112, 1.4), (.178, -.105, 2.5))):
        verts, faces, seg = [], [], 72
        rings = np.linspace(0, 1, 12)
        for q in rings:
            for i in range(seg):
                a = 2 * math.pi * i / seg
                rr = .082 * q * (1 + .025 * math.sin(3 * a + k) + .015 * math.sin(7 * a + 2 * k))
                verts.append((rr * math.cos(a), rr * math.sin(a), .004 * math.sin(3 * a + k) * q * q + .003 * math.sin(9 * q + k)))
        for j in range(11):
            for i in range(seg):
                n = (i + 1) % seg
                faces.append((j * seg + i, j * seg + n, (j + 1) * seg + n, (j + 1) * seg + i))
        ob = add("roti", mesh_of(verts, faces), m.m, gift, (x, y, .016 + .008 * k), (random.uniform(-.04, .04), random.uniform(-.04, .04), rz), sharp=180)
        s = ob.modifiers.new("Solid", "SOLIDIFY")
        s.thickness = .0035
    # lemon and green chilli
    lemon = Mat("lemon", Base_Color=(.85, .62, .03), Roughness=.35, Subsurface_Weight=.25, Subsurface_Scale=.01)
    lemon.bump(lemon.noise(220, 2), .15, .002)
    for x, y, rz in ((-.20, -.085, .4), (-.225, -.045, 2.0)):
        ob = add("lemon", ball(.030, 40), lemon.m, gift, (x, y, .030), (0, .3, rz))
        ob.scale = (1.2, .95, .9)
    chilli = Mat("green chilli", Base_Color=(.05, .22, .015), Roughness=.2, Coat_Weight=.5).m
    cable([(-.235, -.12, .022), (-.19, -.150, .026), (-.145, -.175, .020)], .0065, chilli, gift)
    leaves(spots)

    tomato = Mat("tomato", Base_Color=(.70, .025, .012), Roughness=.14, Coat_Weight=.7, Subsurface_Weight=.12, Subsurface_Scale=.02).m
    stalk = Mat("stalk", Base_Color=(.05, .16, .02), Roughness=.6).m
    red = Mat("red chilli", Base_Color=(.62, .012, .008), Roughness=.15, Coat_Weight=.7).m
    for kind in ("tomato", "chilli", "lemon", "leaf", "tomato", "chilli", "leaf", "lemon", "chilli", "tomato"):
        if kind == "tomato":
            ob = add("tomato", lathe([(0, .036), (.012, .040), (.034, .036), (.052, .012), (.052, -.012), (.036, -.036), (.012, -.044), (0, -.043)], 64), tomato, sharp=180)
            for k in range(5):
                a = k * 2 * math.pi / 5
                cable([(0, 0, .040), (.014 * math.cos(a), .014 * math.sin(a), .045), (.032 * math.cos(a), .032 * math.sin(a), .040)], .0028, stalk, ob)
        elif kind == "chilli":
            ob = cable([(-.085, 0, .015), (-.03, .008, -.006), (.03, 0, -.012), (.085, -.008, .012)], .013, red)
            for q, k in zip(ob.data.splines[0].bezier_points, (1, 1, .75, .12)):
                q.radius = k
            cable([(-.083, 0, .014), (-.10, 0, .024), (-.112, 0, .040)], .004, stalk, ob)
        elif kind == "lemon":
            ob = add("lemon", ball(.046, 48), lemon.m, sharp=180)
            ob.scale = (1.25, 1, 1)
        else:
            ob = add("leaf", mesh_of([(x * 5, y * 5, z * 6 + .010 * math.sin(x * 160)) for x, y, z in LEAF_V], LEAF_F), leaf_mat(), sharp=180)
            sub = ob.modifiers.new("Smooth", "SUBSURF")
            sub.levels = sub.render_levels = 3
        float_piece(ob)

    # steam: two soft cards, the pattern moves up and loops without a jump
    m = Mat("steam")
    m.t.nodes.remove(m.b)
    pos = m.t.nodes.new("ShaderNodeSeparateXYZ")
    m.link(m.n("ShaderNodeTexCoord").outputs["Generated"], pos.inputs[0])
    lift_a, lift_b, blend, power = (m.t.nodes.new("ShaderNodeValue") for _ in range(4))
    waves = []
    for shift in (lift_a, lift_b):
        cb = m.t.nodes.new("ShaderNodeCombineXYZ")
        m.link(m.math("MULTIPLY", pos.outputs[0], 3.2), cb.inputs[0])
        m.link(m.math("SUBTRACT", m.math("MULTIPLY", pos.outputs[2], 2.6), shift.outputs[0]), cb.inputs[2])
        nd = m.n("ShaderNodeTexNoise", Scale=1.6, Detail=5, Roughness=.5, Distortion=1.3)
        m.link(cb.outputs[0], nd.inputs["Vector"])
        waves.append(nd.outputs[0])
    wave = m.math("ADD", m.math("MULTIPLY", waves[0], m.math("SUBTRACT", 1.0, blend.outputs[0])), m.math("MULTIPLY", waves[1], blend.outputs[0]))
    shape = m.ramp(wave, (.47, 0.0), (.72, 1.0))
    side = m.math("SUBTRACT", 1.0, m.math("POWER", m.math("ABSOLUTE", m.math("SUBTRACT", m.math("MULTIPLY", pos.outputs[0], 2.0), 1.0)), 2.0))
    top = m.ramp(pos.outputs[2], (0, 0.0), (.14, 1.0), (.45, .6), (1, 0.0))
    alpha = m.math("MULTIPLY", m.math("MULTIPLY", shape, m.math("MULTIPLY", side, top)), power.outputs[0])
    em = m.n("ShaderNodeEmission")
    em.inputs[0].default_value = (1, .86, .74, 1)
    em.inputs[1].default_value = .55
    mx, tr = m.t.nodes.new("ShaderNodeMixShader"), m.n("ShaderNodeBsdfTransparent")
    m.link(alpha, mx.inputs[0])
    m.link(tr.outputs[0], mx.inputs[1])
    m.link(em.outputs[0], mx.inputs[2])
    m.link(mx.outputs[0], m.out.inputs[0])
    for x, y, w, h in ((-.02, -.10, .30, .52), (.03, .10, .36, .50)):
        add("steam", mesh_of([(-w / 2, 0, 0), (w / 2, 0, 0), (w / 2, .001, h), (-w / 2, .001, h)], [(0, 1, 2, 3)]), m.m, gift, (x, y, .06), sharp=0)
    return {"a": lift_a, "b": lift_b, "blend": blend, "power": power, "tree": m.t}


def make_crate():
    m = Mat("wood", Roughness=.62)
    vec = m.coord(scale=(3, 40, 40))
    ringy = m.noise(1.6, 9, vec, .62)
    m.set("Base Color", m.ramp(ringy, (.30, (.16, .070, .024)), (.52, (.42, .22, .085)), (.75, (.58, .34, .15))))
    m.bump(ringy, .35, .003)
    W, D, H = .50, .34, .165

    def plank(sx, sy, sz, loc, rot=(0, 0, 0)):
        add("plank", box(sx, sy, sz), m.m, gift, loc, rot, bevel=.0025)
    for k in range(3):
        z = .030 + k * .055
        for y in (-D / 2, D / 2):
            plank(W, .012, .046, (0, y, z), (0, random.uniform(-.006, .006), 0))
        for x in (-W / 2, W / 2):
            plank(D, .012, .046, (x, 0, z), (0, 0, math.pi / 2))
    for x in (-W / 2 + .014, W / 2 - .014):
        for y in (-D / 2 + .014, D / 2 - .014):
            plank(H, .022, .022, (x, y, H / 2 + .004), (0, math.pi / 2, 0))
    for k in range(5):
        plank(W, .056, .010, (0, -D / 2 + .038 + k * .066, .008))
    nail = Mat("nail", Base_Color=(.4, .38, .35), Metallic=1.0, Roughness=.35).m
    for x in (-W / 2 + .014, W / 2 - .014):
        for k in range(3):
            add("nail", tube(.0032, .002, 12), nail, gift, (x, -D / 2 - .006, .030 + k * .055), (math.pi / 2, 0, 0))

    # glowing heart on the front
    pts = []
    for i in range(60):
        t = 2 * math.pi * i / 60
        pts.append((.0032 * 16 * math.sin(t) ** 3, 0, .0032 * (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))))
    ob = add("heart", mesh_of(pts, [tuple(range(59, -1, -1))]), GLOW_A.m, gift, (0, -D / 2 - .012, .088), sharp=0)
    s = ob.modifiers.new("Solid", "SOLIDIFY")
    s.thickness = .008

    # fruit
    a = Mat("apple", Roughness=.2, Coat_Weight=.5, Coat_Roughness=.08, Subsurface_Weight=.08, Subsurface_Scale=.01)
    streak = a.noise(3, 8, a.coord(scale=(22, 22, 3)), .6)
    a.set("Base Color", a.ramp(streak, (.35, (.42, .008, .010)), (.58, (.62, .035, .015)), (.72, (.80, .36, .05))))
    o = Mat("orange", Base_Color=(.92, .27, .012), Roughness=.32, Subsurface_Weight=.15, Subsurface_Scale=.01, Coat_Weight=.2)
    o.bump(o.noise(190, 2), .35, .002)
    stem = Mat("stem", Base_Color=(.10, .05, .02), Roughness=.8).m
    ap = [(0, .020), (.004, .021), (.012, .031), (.024, .037), (.035, .031), (.041, .014), (.041, -.006), (.036, -.024), (.026, -.036), (.014, -.040), (.006, -.036), (0, -.033)]
    fruit = [("a", -.19, -.10, .155), ("o", -.10, -.115, .158), ("a", -.012, -.105, .160), ("a", -.205, -.015, .150), ("o", -.145, -.030, .195),
             ("a", -.055, -.045, .200), ("o", .035, -.035, .165), ("a", -.10, .055, .165), ("o", -.19, .075, .160), ("o", -.02, .055, .180), ("a", -.115, -.0, .225)]
    for kind, x, y, z in fruit:
        rot = (random.uniform(-.5, .5), random.uniform(-.5, .5), random.uniform(0, 6))
        if kind == "a":
            ob = add("apple", lathe(ap, 48), a.m, gift, (x, y, z), rot, sharp=180)
            cable([(0, 0, .018), (.002, 0, .032), (.007, 0, .044)], .0016, stem, ob)
        else:
            ob = add("orange", ball(.041, 48), o.m, gift, (x, y, z), rot, sharp=180)
            ob.scale = (1, 1, .94)
            add("orange end", tube(.004, .003, 5), stem, ob, (0, 0, .0395))
    for kind in "aoaoaaoaoa":
        if kind == "a":
            ob = add("apple", lathe(ap, 64), a.m, sharp=180)
            cable([(0, 0, .018), (.002, 0, .032), (.007, 0, .044)], .0016, stem, ob)
        else:
            ob = add("orange", ball(.041, 48), o.m, sharp=180)
            add("orange end", tube(.004, .003, 5), stem, ob, (0, 0, .0405))
        float_piece(ob, 1.35)
    # bread
    b = Mat("bread", Roughness=.5, Subsurface_Weight=.1, Subsurface_Scale=.01)
    crust = b.noise(12, 7)
    b.set("Base Color", b.ramp(crust, (.32, (.36, .13, .030)), (.52, (.60, .28, .075)), (.72, (.80, .52, .22))))
    b.bump(b.noise(45, 8), .4, .005)
    flour = Mat("cut", Base_Color=(.88, .68, .40), Roughness=.8).m
    for x, y, z, rz, ry in ((.150, -.075, .175, .18, -.10), (.135, .015, .190, -.12, .06), (.150, .100, .180, .10, -.05)):
        ob = add("bread", ball(1, 64), b.m, gift, (x, y, z), (0, ry, rz), sharp=180)
        ob.scale = (.125, .045, .040)
        for k in range(4):
            q = -.55 + .37 * k
            cable([(q - .10, -.55, .80 * math.sqrt(1 - q * q)), (q, 0, 1.0 * math.sqrt(1 - q * q)), (q + .10, .55, .80 * math.sqrt(1 - q * q))], .055, flour, ob)
    # bananas
    y = Mat("banana", Roughness=.4, Subsurface_Weight=.1, Subsurface_Scale=.01)
    ripe = y.noise(30, 6)
    y.set("Base Color", y.ramp(ripe, (.30, (.30, .16, .03)), (.40, (.88, .60, .04)), (.8, (.92, .68, .08))))
    for k in range(4):
        c = cable([(-.03 + .02 * k, .135 - .012 * k, .19), (.02 + .02 * k, .10 - .020 * k, .245 + .004 * k), (.09 + .012 * k, .06 - .026 * k, .262), (.150 + .006 * k, .03 - .030 * k, .238)], .0165, y.m, gift)
        for q, s in zip(c.data.splines[0].bezier_points, (.35, 1, 1, .35)):
            q.radius = s
    return None


def make_city():
    base = Mat("city floor", Base_Color=(.01, .012, .02), Metallic=.7, Roughness=.18).m
    add("city floor", lathe([(0, .010), (.315, .010), (.325, .004), (.325, 0), (0, 0)], 128), base, gift)
    m = Mat("tower", Base_Color=(.03, .035, .05), Metallic=.8, Roughness=.22)
    br = m.t.nodes.new("ShaderNodeTexBrick")
    br.offset = 0
    for key, v in (("Color1", (0, 0, 0, 1)), ("Color2", (1, 1, 1, 1)), ("Mortar", (0, 0, 0, 1)), ("Scale", 1.0), ("Mortar Size", .0022), ("Brick Width", .0090), ("Row Height", .0110)):
        br.inputs[key].default_value = v
    m.link(m.coord("UV"), br.inputs["Vector"])
    lit = m.ramp(br.outputs[0], (.60, 0.0), (.66, 1.0))
    m.set("Emission Color", m.mix(m.ramp(br.outputs[0], (.6, 0.0), (.9, 1.0)), GLOW[1], (1, .62, .25)))
    power = m.t.nodes.new("ShaderNodeValue")
    m.link(m.math("MULTIPLY", lit, power.outputs[0]), m.b.inputs["Emission Strength"])
    towers = []
    step = .050
    for ix in range(-6, 7):
        for iy in range(-6, 7):
            x, y = ix * step, iy * step
            d = math.hypot(x, y)
            if d > .285 or ix == 0 or iy == -1 or (ix + iy) % 7 == 0 or random.random() < .08:
                continue
            w, dp = random.uniform(.026, .040), random.uniform(.026, .040)
            h = random.uniform(.03, .08) + .20 * math.exp(-((x + .07) ** 2 + (y - .10) ** 2) / .008) + random.random() ** 5 * .10
            if y < -.05:
                h = min(h, .065)
            ob = add("tower", wall_box(w, dp, h), m.m, gift, (x, y, .010), sharp=0, bevel=.0008)
            towers.append((ob, d))
            if h > .14:
                add("mast", tube(.0012, .04, 8), GLOW_A.m, ob, (0, 0, h))
    road = GLOW_B.m
    for x0, y0, sx, sy in ((0, 0, .004, .60), (0, -.05, .60, .004)):
        add("road", box(sx, sy, .002), road, gift, (x0, y0, .011))
    add("city ring", torus(.318, .0035), GLOW_A.m, gift, (0, 0, .011))
    pins = [(-.17, -.13, .15), (.15, -.12, .17), (.02, -.05, .24), (.20, .08, .20), (-.13, .06, .33)]
    pm = Mat("pin", Base_Color=(.9, .09, .02), Roughness=.2, Coat_Weight=.6, Emission_Color=(1, .10, .02), Emission_Strength=.5).m
    PINS.append(pm)
    for k, (x, y, z) in enumerate(pins):
        pin = empty("pin", gift, (x, y, z))
        add("pin tip", tube(.0005, .052, 32, .0215), pm, pin, (0, 0, -.052))
        add("pin ball", ball(.0245, 32), pm, pin, (0, 0, .006))
        add("pin eye", ball(.0115, 24), WHITE, pin, (0, -.0165, .008))
        add("pin ring", torus(.022, .0015, 48), GLOW_A.m, gift, (x, y, .014))
        moving.append((pin, z, k * 1.25))
    for i, j in ((0, 2), (2, 1), (2, 3), (4, 2), (4, 3)):
        a, b = Vector(pins[i]), Vector(pins[j])
        mid = (a + b) / 2 + Vector((0, 0, .09))
        cable([a, mid, b], .0016, GLOW_B.m, gift)
    cube = Mat("glass cube", Base_Color=(.35, .55, 1), Roughness=.03, Metallic=.9).m
    for k in range(10):
        q = random.uniform(.05, .09)
        ob = add("cube", box(q, q, q), cube, bevel=.004)
        for x in (-1, 1):
            for y in (-1, 1):
                add("edge", tube(.0022, q * 1.02, 8), (GLOW_A if k % 2 else GLOW_B).m, ob, (x * q / 2, y * q / 2, -q * .51))
        float_piece(ob)
    return {"towers": towers, "power": power, "tree": m.t}


def wall_box(w, d, h):
    """Box on z = 0 with a UV map in metres, so that windows have the same size everywhere"""
    v = [(-w / 2, -d / 2, 0), (w / 2, -d / 2, 0), (w / 2, d / 2, 0), (-w / 2, d / 2, 0)]
    v += [(x, y, h) for x, y, _ in v]
    f = [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7), (4, 5, 6, 7)]
    me = mesh_of(v, f)
    uv = me.uv_layers.new(name="UV").data
    off = random.randint(0, 400) * .0062
    for k, width in enumerate((w, d, w, d)):
        for n, (a, b) in enumerate(((0, 0), (width, 0), (width, h), (0, h))):
            uv[k * 4 + n].uv = (off + a + (w if k % 2 else 0), b)
    for n in range(4):
        uv[16 + n].uv = (0, 0)
    return me


FLOATS = []         # (object, place, start turn, delay)


def float_piece(ob, size=1.0):
    """Hang a piece of food in the air around the bin, like frozen time in a film"""
    n = len(FLOATS)
    hold = empty("float", bot)
    ob.parent = hold
    side = math.radians((-52, 58, 128, -118, 88, -84, 160, -150, 40, -36)[n % 10] + random.uniform(-8, 8))
    far, z = random.uniform(.78, 1.12), (1.62, 1.28, 1.86, 1.05, 1.92, 1.80, 1.45, 1.70, .98, 1.55)[n % 10]
    # angle 0 is behind the bin, the camera looks from the front: the food on the tray stays free
    place = Vector((far * math.sin(side), .15 + far * .75 * math.cos(side), z))
    FLOATS.append((hold, place, [random.uniform(-1.2, 1.2) for _ in range(3)], random.uniform(0, .12), size))


PINS = []
extra = {"restaurant": make_thali, "ngo": make_crate, "admin": make_city}[ROLE]()


ring = empty("light ring", None, (0, 1.0, 1.30))
add("ring a", torus(1.20, .026, 160, 16), GLOW_A.m, ring, rot=(math.pi / 2, 0, 0))
add("ring b", torus(1.09, .009, 160, 12), GLOW_B.m, ring, rot=(math.pi / 2, 0, 0))
add("ring back", torus(1.20, .048, 160, 12), DARK, ring, (0, .05, 0), (math.pi / 2, 0, 0))
sparks = empty("sparks", bot, (0, .1, 1.35))
gold = glow("gold", (1, .50, .12), 14).m
for part, mat in ((0, gold), (1, GLOW_B.m), (2, gold)):
    spots = []
    for _ in range(80):
        a, d, z = random.uniform(0, 6.28), .45 + 1.1 * random.random() ** .7, random.uniform(-1.0, 1.0)
        spots.append(Matrix.Translation((d * math.cos(a), d * math.sin(a), z)) @ Matrix.Scale(random.uniform(.5, 1.5), 4))
    ob = scatter([(.0045 * x, .0045 * y, .0045 * z) for x, y, z in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))],
                 [(0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)], spots, "spark", mat)
    ob.parent = sparks

# ============================================================
# THE STREET
# ============================================================
random.seed(21)          # the same street for all three films, so that they fit together
m = Mat("wet street")
vec = m.coord()
wet = m.ramp(m.noise(.55, 5, vec, .6), (.44, 0.0), (.56, 1.0))
grit = m.noise(95, 6, vec, .7)
m.set("Base Color", m.mix(wet, m.ramp(grit, (.3, .012), (.75, .055)), (.007, .007, .008)))
m.set("Roughness", m.math("SUBTRACT", .52, m.math("MULTIPLY", wet, .485)))
dry = m.math("SUBTRACT", 1.0, m.math("MULTIPLY", wet, .97))
m.bump(m.math("MULTIPLY", grit, dry), .14, .010)
add("street", mesh_of([(-30, -12, 0), (30, -12, 0), (30, 70, 0), (-30, 70, 0)], [(0, 1, 2, 3)]), m.m, sharp=0)

m = Mat("house", Roughness=.8)
br = m.t.nodes.new("ShaderNodeTexBrick")
br.offset = 0
for key, v in (("Color1", (0, 0, 0, 1)), ("Color2", (1, 1, 1, 1)), ("Mortar", (0, 0, 0, 1)), ("Scale", 1.0), ("Mortar Size", .42), ("Brick Width", 1.7), ("Row Height", 2.6)):
    br.inputs[key].default_value = v
m.link(m.coord("UV"), br.inputs["Vector"])
m.set("Base Color", m.ramp(m.noise(.8, 6), (.3, (.035, .026, .026)), (.7, (.085, .060, .052))))
m.set("Emission Color", m.ramp(br.outputs[0], (.55, (1, .30, .10)), (.75, (.9, .16, .55)), (.92, (.10, .55, 1))))
m.set("Emission Strength", m.math("MULTIPLY", m.ramp(br.outputs[0], (.56, 0.0), (.60, 1.0)), 1.1))
HOUSE = m.m


def lamp(name, kind, loc, energy, colour, size=.2, aim=None, **more):
    li = bpy.data.lights.new(name, kind)
    li.energy, li.color = energy, colour
    if kind == "AREA":
        li.size = size
    elif kind in ("POINT", "SPOT"):
        li.shadow_soft_size = size
    for k, v in more.items():
        setattr(li, k, v)
    ob = bpy.data.objects.new(name, li)
    col.objects.link(ob)
    ob.location = loc
    if aim is not None:
        ob.rotation_euler = (Vector(aim) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return ob


neon = [(1, .10, .30), (.05, .55, 1), (1, .42, .06), (.10, .9, .45), (.55, .16, 1), (1, .75, .25)]
neon_mats = [glow(f"neon {i}", c, 6).m for i, c in enumerate(neon)]
sm = Mat("shop", Base_Color=(0, 0, 0), Roughness=.1)
inside = sm.noise(.45, 1)
sm.set("Emission Color", sm.ramp(inside, (.30, (.80, .27, .06)), (.70, (1, .50, .18))))
sm.set("Emission Strength", sm.math("MULTIPLY", sm.ramp(inside, (.30, .35), (.70, 1.0)), .62))
shop = sm.m
bulb = glow("bulb", (1, .56, .20), 16).m
pole = Mat("pole", Base_Color=(.02, .02, .022), Metallic=.8, Roughness=.4).m
for side in (-1, 1):
    y = -5.5
    while y < 58:
        d, h, w = random.uniform(5, 8), random.uniform(6, 15), 6
        x = side * (5.6 + w / 2 + random.uniform(0, .5))
        add("house", wall_box(w, d - .15, h), HOUSE, None, (x, y + d / 2, 0), sharp=0)
        face = side * 5.55
        add("shop", box(.1, d * .7, 1.9), shop, None, (face, y + d / 2, 1.25))
        add("shop frame", box(.16, .12, 2.1), pole, None, (face, y + d * .38, 1.2))
        add("shop frame", box(.16, .12, 2.1), pole, None, (face, y + d * .62, 1.2))
        add("roof", box(1.1, d * .8, .06), random.choice([PAINT, DARK]), None, (face - side * .5, y + d / 2, 2.55), (0, side * .3, 0))
        add("neon", box(.12, random.uniform(.5, 2.2), random.uniform(.25, .6)), random.choice(neon_mats), None, (face - side * .2, y + d / 2, random.uniform(3, 3.6)))
        if random.random() < .8:
            add("neon tall", box(.55, .12, random.uniform(1, 2.4)), random.choice(neon_mats), None, (face - side * .45, y + random.uniform(.3, 1), random.uniform(3.6, 5)))
        y += d
    for k in range(9):
        yy = 3.5 + k * 6
        px = side * 3.9
        add("pole", tube(.05, 4.2, 16), pole, None, (px, yy, 0))
        add("globe", ball(.17, 20), bulb, None, (px, yy, 4.3))
        if k < 3:
            lamp("street lamp", "POINT", (px, yy, 4.0), 90, (1, .55, .22), .2)
for k in range(9):                                    # lights that hang over the street
    yy, sag = 2.6 + k * 2.7, random.uniform(.6, 1.0)
    pts = [(-4.6 + 9.2 * t, yy + .5 * math.sin(k + t * 2), 4.35 - sag * 4 * t * (1 - t)) for t in np.linspace(0, 1, 21)]
    cable(pts[::4], .008, pole)
    for q in pts[1:-1]:
        add("bulb", ball(.040, 12), bulb, None, (q[0], q[1], q[2] - .06))
white, red = glow("car white", (1, .9, .75), 22).m, glow("car red", (1, .03, .02), 22).m
for x, yy, cm in ((-1.9, 27, white), (-1.7, 40, white), (1.6, 23, red), (1.9, 33, red), (1.7, 46, red)):
    for dx in (-.65, .65):
        add("car light", ball(.12, 12), cm, None, (x + dx, yy, .75))
    add("car", box(1.8, 3.6, 1.2), DARK, None, (x, yy + 2, .75), bevel=.2)
sky = add("end", mesh_of([(-40, 66, 0), (40, 66, 0), (40, 66, 45), (-40, 66, 45)], [(0, 1, 2, 3)]), glow("sky", (.16, .04, .30), .34).m, sharp=0)

w = bpy.data.worlds.new("world")
scene.world = w
nt = w.node_tree
bg = next(n for n in nt.nodes if n.type == "BACKGROUND") if nt.nodes else nt.nodes.new("ShaderNodeBackground")
env = nt.nodes.new("ShaderNodeTexEnvironment")
env.image = bpy.data.images.load(os.path.join(bpy.utils.resource_path("LOCAL"), "datafiles", "studiolights", "world", "night.exr"))
nt.links.new(env.outputs[0], bg.inputs[0])
bg.inputs[1].default_value = .22

lamp("key", "AREA", (-2.6, -3.0, 3.6), 210, (1, .74, .48), 1.6, (0, 0, .9))
lamp("fill", "AREA", (3.4, -3.6, 1.6), 60, (.30, .42, 1), 2.5, (0, 0, .8))
lamp("back", "AREA", (2.2, 2.6, 2.9), 380, (.28, .50, 1), .9, (0, 0, 1.0))
rim_a = lamp("role rim", "AREA", (-2.4, 1.9, 1.7), 0, GLOW[0], .9, (0, 0, 1.1))
rim_b = lamp("role floor", "POINT", (0, -.1, .62), 0, GLOW[1], .15)
food = lamp("food light", "AREA", (0, -.24, .05), 0, (1, .80, .56), .4)          # sits in the lid and shines down
food.parent = tilt

# ============================================================
# CAMERA
# ============================================================
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
col.objects.link(cam)
scene.camera = cam
cam.data.lens = 42
cam.data.shift_x = .125
cam.data.dof.use_dof = True
cam.data.dof.aperture_fstop = 1.1
cam.data.dof.aperture_blades = 0


# ============================================================
# MOVEMENT - every frame gets its own position
# ============================================================
LEAN = {"admin": 10, "restaurant": 17, "ngo": 9}[ROLE]      # the tray shows the food to the camera


def ease(t, start, end, back=0.0):
    t = min(1, max(0, (t - start) / (end - start)))
    s = t * t * t * (t * (6 * t - 15) + 10)
    return s + back * math.sin(math.pi * t) * t * (1 - t) * 4 * (t > 0)


KEYS = {}           # (object or material tree, path, index) -> [(frame, value)]


def key(ob, path, frame):
    for i, v in enumerate(getattr(ob, path)):
        KEYS.setdefault((ob, path, i), []).append((frame, v))


def key_value(owner, socket, frame):
    path = socket.path_from_id("default_value") if owner is not socket else ""
    KEYS.setdefault((owner, path, 0), []).append((frame, socket.default_value))


def key_number(owner, path, frame, value):
    KEYS.setdefault((owner, path, 0), []).append((frame, value))


def write_keys():
    for (owner, path, i), values in KEYS.items():
        if max(v for _, v in values) - min(v for _, v in values) < 1e-7:
            continue
        ad = owner.animation_data or owner.animation_data_create()
        if ad.action is None:
            ad.action = bpy.data.actions.new("move")
        fc = ad.action.fcurve_ensure_for_datablock(owner, path, index=i)
        fc.keyframe_points.add(len(values))
        fc.keyframe_points.foreach_set("co", np.array(values, float).ravel())
        fc.keyframe_points.foreach_set("interpolation", np.full(len(values), 1, dtype=np.int32))      # straight lines
        fc.update()


def pose(f):
    t = min(1, f / OPEN)
    phi = math.pi * max(0, f - OPEN) / IDLE
    calm = lambda k=1: (1 - math.cos(k * phi)) / 2          # starts and ends without speed, so it can also run backwards
    wave = lambda k=1, shift=0.0: calm(2) * math.cos(shift)
    shake = math.sin(f * 2.4) * .006 * ease(t, .02, .08) * (1 - ease(t, .08, .20))

    rise = ease(t, .10, .62, .05)
    head.location = (shake, 0, Z1 + .02 * ease(t, .02, .1) + .68 * rise + .014 * calm(2))
    key(head, "location", f)
    tilt.rotation_euler = (.13 * ease(t, .45, .95) + .02 * calm(), .045 * ease(t, .35, .9) - .035 * calm(), shake * 3 + .06 * ease(t, .5, 1) - .13 * calm())
    key(tilt, "rotation_euler", f)
    for i, arm in arms:
        arm.location.z = .14 + (head.location.z - Z1) * (0, .5, 1)[i] * .98
        key(arm, "location", f)

    for i in range(PETALS):
        late = .10 * (min(i, PETALS - i) / (PETALS / 2))
        lo = ease(t, .22 + late, .66 + late, .10)
        up = ease(t, .36 + late, .84 + late, .12)
        breathe = .018 * calm() * (1 if i % 2 else .6)
        lower[i].rotation_euler.y = math.radians(50) * lo + breathe
        upper[i].rotation_euler.y = math.radians(34) * up + breathe
        key(lower[i], "rotation_euler", f)
        key(upper[i], "rotation_euler", f)

    up = ease(t, .34, .88, .04)
    tray.location.z = .50 + .60 * up + .008 * calm()
    out = ease(t, .50, .95)
    tray.location.y = -.17 * out
    tray.scale = (1 + .32 * out,) * 3
    key(tray, "scale", f)
    key(tray, "location", f)
    tray.rotation_euler.x = math.radians(LEAN) * ease(t, .60, 1)
    key(tray, "rotation_euler", f)
    for i, ob in enumerate(lift):
        ob.location.z = .10 + (tray.location.z - .50) * (.5, 1)[i]
        key(ob, "location", f)
    turn_z = (-.55 + .55 * ease(t, .34, 1)) + .22 * calm()
    gift.rotation_euler.z = turn_z
    key(gift, "rotation_euler", f)

    look = .10 + .90 * ease(t, .06, .16)
    blink = 1 - .92 * max(0, 1 - abs((f - OPEN) - 50) / 3) if f > OPEN else 1
    for e in eyes:
        e.scale.z = look * blink
        e.location.z = .137 * 1.0
        key(e, "scale", f)

    # light
    on = ease(t, .16, .70)
    pulse = 1 + .22 * calm()
    for mat, power in ((GLOW_A, 7), (GLOW_B, 6)):
        s = mat.b.inputs["Emission Strength"]
        s.default_value = power * on * pulse
        key_value(mat.t, s, f)
    for ob, power in ((rim_a, 420), (rim_b, 9), (food, 13 if ROLE == "restaurant" else 8)):
        ob.data.energy = power * on * (pulse if ob is not food else 1)
        key_number(ob.data, "energy", f, ob.data.energy)

    if ROLE == "admin":
        for ob, d in extra["towers"]:
            ob.scale.z = .02 + .98 * ease(t, .50 + d * .6, .80 + d * .6, .12)
            key(ob, "scale", f)
        extra["power"].outputs[0].default_value = 2.6 * on
        key_value(extra["tree"], extra["power"].outputs[0], f)
    if ROLE == "restaurant":
        for name, v in (("a", .5 * calm()), ("b", 5 + .5 * calm()), ("blend", calm(3)), ("power", .26 * ease(t, .72, 1))):
            extra[name].outputs[0].default_value = v
            key_value(extra["tree"], extra[name].outputs[0], f)
    for ob, z, shift in moving:
        show = ease(t, .70, .98, .2)
        ob.location.z = z * (.35 + .65 * show) + .010 * wave(1, shift)
        ob.scale = (max(.001, show),) * 3
        ob.rotation_euler.z = .5 * wave(1, shift)
        for path in ("location", "scale", "rotation_euler"):
            key(ob, path, f)

    # the light ring grows out from behind the bin, the food floats up
    ring.scale = (max(.001, ease(t, .28, .82, .10)),) * 3
    ring.location.z = .55 + .75 * ease(t, .28, .82)
    key(ring, "scale", f)
    key(ring, "location", f)
    sparks.scale = (max(.001, ease(t, .30, .95)),) * 3
    sparks.rotation_euler.z = -1.4 * (1 - ease(t, .30, 1)) + .30 * calm()
    key(sparks, "scale", f)
    key(sparks, "rotation_euler", f)
    for ob, place, spin, late, size in FLOATS:
        out = ease(t, .38 + late, .88 + late)
        swirl = Matrix.Rotation(-1.5 * (1 - out) + .10 * calm(), 3, "Z")
        ob.location = swirl @ Vector((place.x * out, place.y * out, .75 + (place.z - .75) * out + .03 * calm(2) * spin[0]))
        ob.scale = (max(.001, out * size * 1.35),) * 3
        ob.rotation_euler = [v * (1 + .9 * calm() + 2 * (1 - out)) for v in spin]
        for path in ("location", "scale", "rotation_euler"):
            key(ob, path, f)

    # the camera starts low and close, then moves back and up
    c = ease(t, 0, 1)
    angle = -.30 + .48 * c - .62 * calm()                     # 35 degrees around the bin
    dist = 4.35 - .36 * c + .60 * math.sin(math.pi * ease(t, .05, .95)) - .22 * calm()
    aim = Vector((0, 0, .66 + .60 * ease(t, .08, .72)))
    cam.location = (dist * math.sin(angle), -dist * math.cos(angle), .62 + 1.26 * c - .34 * calm())
    cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.dof.focus_distance = (aim - cam.location).length - (.32 + .02 * c)
    key(cam, "location", f)
    key(cam, "rotation_euler", f)
    key_number(cam.data, "dof.focus_distance", f, cam.data.dof.focus_distance)


print(f"built in {time.time() - CLOCK:.0f} s, {len(bpy.data.objects)} objects")
FRAMES = range(OPEN + IDLE + 1) if args.still is None else sorted({k for f in args.still for k in (f - 1, f, f + 1) if k >= 0})
for f in FRAMES:
    pose(f)
write_keys()
print(f"moved in {time.time() - CLOCK:.0f} s")

# ============================================================
# RENDER
# ============================================================
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "OPTIX"
prefs.get_devices()
for d in prefs.devices:
    d.use = d.type == "OPTIX"
r = scene.render
r.engine = "CYCLES"
c = scene.cycles
c.device, c.samples, c.use_adaptive_sampling, c.adaptive_threshold = "GPU", args.samples, True, .02
c.use_denoising, c.denoiser, c.denoising_use_gpu = True, args.denoiser, True
c.max_bounces, c.diffuse_bounces, c.glossy_bounces, c.transparent_max_bounces = 6, 2, 4, 8
c.sample_clamp_indirect, c.caustics_reflective, c.caustics_refractive = 4, False, False
r.use_persistent_data = True
r.use_motion_blur, r.motion_blur_shutter = True, .45
r.resolution_x, r.resolution_y, r.resolution_percentage = args.width, args.width * 9 // 16, args.scale
r.fps = FPS
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Punchy"
scene.view_settings.exposure = .20
bpy.context.view_layer.use_pass_z = True
bpy.context.view_layer.use_pass_mist = True
w.mist_settings.start, w.mist_settings.depth, w.mist_settings.falloff = 6.5, 55, "LINEAR"
r.compositor_device = "GPU"

g = bpy.data.node_groups.new("Film look", "CompositorNodeTree")
g.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
layers, bloom, out = g.nodes.new("CompositorNodeRLayers"), g.nodes.new("CompositorNodeGlare"), g.nodes.new("NodeGroupOutput")
bloom.inputs["Type"].default_value = "Bloom"
bloom.inputs["Threshold"].default_value = 1.4
bloom.inputs["Strength"].default_value = .45
bloom.inputs["Size"].default_value = .70
far, haze, streak = g.nodes.new("ShaderNodeMath"), g.nodes.new("ShaderNodeMix"), g.nodes.new("CompositorNodeGlare")
far.operation = "MULTIPLY"
far.inputs[1].default_value = .32
haze.data_type = "RGBA"
haze.inputs[7].default_value = (.085, .040, .19, 1)
g.links.new(layers.outputs["Mist"], far.inputs[0])
g.links.new(far.outputs[0], haze.inputs[0])
g.links.new(layers.outputs["Image"], haze.inputs[6])
g.links.new(haze.outputs[2], bloom.inputs["Image"])
streak.inputs["Type"].default_value = "Streaks"
streak.inputs["Streaks"].default_value = 2
streak.inputs["Threshold"].default_value = 5.0
streak.inputs["Strength"].default_value = .10
streak.inputs["Fade"].default_value = .94
streak.inputs["Iterations"].default_value = 4
streak.inputs["Tint"].default_value = (.55, .70, 1, 1)
g.links.new(bloom.outputs["Image"], streak.inputs["Image"])
g.links.new(streak.outputs["Image"], out.inputs[0])
scene.compositing_node_group = g
folder = os.path.join(args.out, ROLE)
os.makedirs(folder, exist_ok=True)
print("outputs", [o.name for o in layers.outputs])
fo = g.nodes.new("CompositorNodeOutputFile")
fo.directory, fo.file_name = folder, "z_"
fo.file_output_items.new("FLOAT", "depth")
fo.format.media_type = "IMAGE"
fo.format.file_format = "OPEN_EXR"
fo.format.color_depth = "16"
g.links.new(next(o for o in layers.outputs if o.name in ("Depth", "Z")), fo.inputs[0])

r.image_settings.file_format = "PNG"
if args.save:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, f"login_{ROLE}.blend"))
elif args.still is not None:
    for f in args.still:
        scene.frame_set(f)
        r.filepath = os.path.join(folder, f"still_{f:04d}.png")
        bpy.ops.render.render(write_still=True)
else:
    for f in range(args.start, args.end + 1, args.step):
        r.filepath = os.path.join(folder, f"f_{f:04d}.png")
        if os.path.exists(r.filepath):                # a stopped render can go on later
            continue
        scene.frame_set(f)
        fo.file_name = f"z_{f:04d}_"
        bpy.ops.render.render(write_still=True)
        print(f"FRAME {ROLE} {f} at {time.time() - CLOCK:.0f} s", flush=True)
