"""21 - HZP Crest: real 3D model, path traced with Blender Cycles.

  blender -b -P hzp-crest.py -- OUT.png [--scale 25] [--samples 48] [--emblem]

--emblem renders only the shield, square, on a transparent background.
Fonts (Cinzel-Black, Barlow-SemiBold) come from $FONT_DIR or ~/.fonts.
"""
import argparse
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.geometry import delaunay_2d_cdt

ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("--scale", type=int, default=100)
ap.add_argument("--samples", type=int, default=48)
ap.add_argument("--crop", type=float, nargs=4, metavar=("X0", "X1", "Y0", "Y1"), help="render only this part (0-1)")
ap.add_argument("--emblem", action="store_true")
args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
FONTS = os.environ.get("FONT_DIR") or os.path.expanduser("~/.fonts")

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
# Everything is modelled in XY facing +Z, then stood upright facing the camera (-Y).
UP = Matrix.Rotation(math.pi / 2, 4, "X")


# ---------- materials ----------
def material(name, **inputs):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    for k, v in inputs.items():
        b.inputs[k.replace("_", " ")].default_value = v
    return m, m.node_tree, b


def silver(name, color, rough, edge):
    m, t, b = material(name, Base_Color=(*color, 1), Metallic=1.0, Roughness=rough)
    bevel = t.nodes.new("ShaderNodeBevel")  # rounds edges so they catch light
    bevel.samples = 6
    bevel.inputs["Radius"].default_value = edge
    t.links.new(bevel.outputs[0], b.inputs["Normal"])
    return m


POLISHED = silver("polished", (0.90, 0.925, 0.96), 0.13, 0.010)
FRAME = silver("frame", (0.84, 0.87, 0.92), 0.17, 0.014)
WORD = silver("word", (0.90, 0.925, 0.96), 0.15, 0.006)
SMALL = silver("small", (0.93, 0.95, 0.98), 0.42, 0.004)


def enamel(center):
    """Guilloche enamel: engraved rays in metal under a flat glassy coat."""
    m, t, b = material("enamel", Metallic=0.85, Roughness=0.30, Coat_Weight=1.0, Coat_Roughness=0.03)
    n, l = t.nodes, t.links

    def math_node(op, a, c=None):
        x = n.new("ShaderNodeMath")
        x.operation = op
        for i, v in enumerate((a, c)):
            if isinstance(v, (int, float)):
                x.inputs[i].default_value = v
            elif v is not None:
                l.new(v, x.inputs[i])
        return x.outputs[0]

    sep = n.new("ShaderNodeSeparateXYZ")
    l.new(n.new("ShaderNodeTexCoord").outputs["Object"], sep.inputs[0])
    dx, dy = math_node("SUBTRACT", sep.outputs[0], center[0]), math_node("SUBTRACT", sep.outputs[1], center[1])
    rays = math_node("ABSOLUTE", math_node("SINE", math_node("MULTIPLY", math_node("ARCTAN2", dx, dy), 60)))
    r = math_node("SQRT", math_node("ADD", math_node("MULTIPLY", dx, dx), math_node("MULTIPLY", dy, dy)))
    bump = n.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.16
    bump.inputs["Distance"].default_value = 0.03
    l.new(math_node("MULTIPLY", rays, r), bump.inputs["Height"])
    l.new(bump.outputs[0], b.inputs["Normal"])
    ramp = n.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.004, 0.021, 0.085, 1)
    ramp.color_ramp.elements[1].color = (0.001, 0.004, 0.018, 1)
    l.new(math_node("MULTIPLY", r, 0.27), ramp.inputs[0])
    l.new(ramp.outputs[0], b.inputs["Base Color"])
    return m


# ---------- geometry ----------
def add_mesh(name, verts, faces, mat, at=(0, 0, 0), sharp=28, top=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, v)) for v in verts], [], faces)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-6)
    if top is not None:  # slice the roof off at this height for a crisp flat face
        bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-6,
                               plane_co=(0, 0, top), plane_no=(0, 0, 1))
        for v in bm.verts:
            v.co.z = min(v.co.z, top)
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    me.set_sharp_from_angle(angle=math.radians(sharp))
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    ob.matrix_world = UP @ Matrix.Translation(at)
    scene.collection.objects.link(ob)
    return ob


def resample(points, step):
    out = []
    for a, b in zip(points, np.roll(points, -1, axis=0)):
        k = max(1, math.ceil(np.linalg.norm(b - a) / step))
        out += [a + (b - a) * i / k for i in range(k)]
    return np.array(out)


def inside(p, a, b):
    """Non-zero winding test of points p against the directed edges a -> b."""
    hit, dy = np.zeros(len(p), bool), np.where(b[:, 1] == a[:, 1], 1, b[:, 1] - a[:, 1])
    for i in range(0, len(p), 1000):
        q = p[i:i + 1000, None]
        up, down = (a[:, 1] <= q[..., 1]) & (b[:, 1] > q[..., 1]), (a[:, 1] > q[..., 1]) & (b[:, 1] <= q[..., 1])
        right = a[:, 0] + (q[..., 1] - a[:, 1]) * (b[:, 0] - a[:, 0]) / dy > q[..., 0]
        hit[i:i + 1000] = ((up & right).sum(1) - (down & right).sum(1)) != 0
    return hit


def union(loops):
    """Cinzel builds letters from overlapping parts: merge them into clean outlines."""
    a = np.concatenate(loops)
    b = np.concatenate([np.roll(l, -1, axis=0) for l in loops])
    o, edges = 0, []
    for l in loops:
        edges += [(o + i, o + (i + 1) % len(l)) for i in range(len(l))]
        o += len(l)
    v, _, f, *_ = delaunay_2d_cdt([Vector(p) for p in a], edges, [], 0, 1e-6)
    v, f = np.array(v), np.array(f)
    f = f[inside(v[f].mean(1), a, b)]
    directed = {(int(t[j]), int(t[(j + 1) % 3])) for t in f for j in range(3)}
    follow = {}
    for x, y in directed:
        if (y, x) not in directed:
            follow.setdefault(x, []).append(y)
    out = []
    while follow:
        start = cur = next(iter(follow))
        ring = []
        while cur in follow:
            ring.append(cur)
            nxt = follow[cur].pop()
            if not follow[cur]:
                del follow[cur]
            cur = nxt
            if cur == start:
                break
        if len(ring) > 2:
            out.append(v[ring])
    return out


def distance(p, a, b):
    d, ab = np.zeros(len(p)), b - a
    for i in range(0, len(p), 1000):
        q = p[i:i + 1000, None]
        t = np.clip(((q - a) * ab).sum(-1) / np.maximum((ab * ab).sum(-1), 1e-18), 0, 1)
        d[i:i + 1000] = np.sqrt((((a + ab * t[..., None]) - q) ** 2).sum(-1)).min(1)
    return d


def chisel(name, loops, mat, at, depth, slope, step, cap=None):
    """Extrude outlines and give them a hand-cut roof whose ridge is the medial axis."""
    loops = [resample(l, step) for l in loops]
    pts = np.concatenate(loops)
    edges, o = [], 0
    for l in loops:
        edges += [(o + i, o + (i + 1) % len(l)) for i in range(len(l))]
        o += len(l)
    a, b = pts, pts[[e[1] for e in edges]]

    # The circumcentres of the inner Delaunay triangles are the medial axis.
    v, _, f, *_ = delaunay_2d_cdt([Vector(p) for p in pts], edges, [], 0, 1e-7)
    v, f = np.array(v), np.array(f)
    f = f[inside(v[f].mean(1), a, b)]
    A, B, C = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    u, w = B - A, C - A
    den = 2 * (u[:, 0] * w[:, 1] - u[:, 1] * w[:, 0])
    ok = np.abs(den) > 1e-12
    den = np.where(ok, den, 1)
    uu, ww = (u * u).sum(1), (w * w).sum(1)
    cc = A + np.stack([(w[:, 1] * uu - u[:, 1] * ww) / den, (u[:, 0] * ww - w[:, 0] * uu) / den], 1)
    ok &= inside(cc, a, b)
    ok &= distance(cc, a, b) > step * 0.25
    index = np.full(len(f), -1)
    index[ok] = np.arange(ok.sum()) + len(pts)
    ridge, seen = [], {}
    for i, tri in enumerate(f):
        for j in range(3):
            key = tuple(sorted((int(tri[j]), int(tri[(j + 1) % 3]))))
            k = seen.setdefault(key, i)
            if k != i and index[i] >= 0 and index[k] >= 0:
                ridge.append((int(index[k]), int(index[i])))

    v, _, f, *_ = delaunay_2d_cdt([Vector(p) for p in np.concatenate([pts, cc[ok]])], edges + ridge, [], 0, 1e-6)
    v, f = np.array(v), np.array(f)
    f = f[inside(v[f].mean(1), a, b)]
    z = depth + distance(v, a, b) * slope
    verts = np.column_stack([v, z]).tolist()
    faces = [tuple(map(int, t)) for t in f]
    n = len(verts)
    verts += [(x, y, 0) for x, y in v]
    # Side walls: every roof edge used only once is on the outline.
    count = {}
    for t in faces:
        for j in range(3):
            e = (t[j], t[(j + 1) % 3])
            count[tuple(sorted(e))] = None if tuple(sorted(e)) in count else e
    faces += [(e[1], e[0], e[0] + n, e[1] + n) for e in count.values() if e]
    return add_mesh(name, verts, faces, mat, at, top=cap and depth + cap * slope)


def text_loops(text, font, size, spacing=1.0):
    path = os.path.join(FONTS, font)
    if not os.path.exists(path):
        sys.exit(f"Font ontbreekt: {path}")
    cu = bpy.data.curves.new(text, "FONT")
    cu.body, cu.font, cu.size, cu.space_character = text, bpy.data.fonts.load(path), size, spacing
    ob = bpy.data.objects.new(text, cu)
    scene.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.convert(target="CURVE")
    ob = bpy.context.view_layer.objects.active
    loops = []
    for s in ob.data.splines:
        bp, out = s.bezier_points, []
        for i, p in enumerate(bp):
            q = bp[(i + 1) % len(bp)]
            P = [np.array(c[:2]) for c in (p.co, p.handle_right, q.handle_left, q.co)]
            chord = P[3] - P[0]
            bend = max(abs(chord[0] * (c - P[0])[1] - chord[1] * (c - P[0])[0]) for c in P[1:3])
            k = 1 if bend < 1e-5 * size else 24
            for t in np.arange(k) / k:
                out.append((1 - t) ** 3 * P[0] + 3 * t * (1 - t) ** 2 * P[1] + 3 * t * t * (1 - t) * P[2] + t ** 3 * P[3])
        out = np.array(out)
        loops.append(out[np.linalg.norm(out - np.roll(out, 1, axis=0), axis=1) > 1e-6 * size])
    bpy.data.objects.remove(ob)
    loops = union(loops)
    pts = np.concatenate(loops)
    lo, hi = pts.min(0), pts.max(0)
    return [l - [(lo[0] + hi[0]) / 2, lo[1]] for l in loops], hi - lo


def glyphs(loops):
    """Split a word into letters (outline plus its holes); far faster to chisel one by one."""
    groups = []
    for l in sorted(loops, key=lambda l: -np.ptp(l[:, 0]) * np.ptp(l[:, 1])):
        for g in groups:
            if (l.min(0) > g[0].min(0)).all() and (l.max(0) < g[0].max(0)).all():
                g.append(l)
                break
        else:
            groups.append([l])
    return groups


def bez(p0, p1, p2, p3, k):
    t = (np.arange(k) / k)[:, None]
    p0, p1, p2, p3 = map(np.array, (p0, p1, p2, p3))
    return (1 - t) ** 3 * p0 + 3 * t * (1 - t) ** 2 * p1 + 3 * t * t * (1 - t) * p2 + t ** 3 * p3


def shield():
    right = np.concatenate([
        bez((0, 2.42), (0.62, 2.12), (1.35, 2.02), (2.12, 2.10), 60),
        bez((2.12, 2.10), (2.12, 1.4), (2.12, 0.9), (2.12, 0.25), 50),
        bez((2.12, 0.25), (2.12, -1.15), (1.15, -2.05), (0, -2.72), 110)])
    left = right[1:][::-1] * [-1, 1]
    return np.concatenate([right, [[0, -2.72]], left])[::-1]  # counter-clockwise


def inset(loop, d):
    e = np.roll(loop, -1, axis=0) - loop
    n = np.stack([-e[:, 1], e[:, 0]], 1) / np.linalg.norm(e, axis=1)[:, None]
    m = n + np.roll(n, 1, axis=0)
    m /= (m * np.roll(n, 1, axis=0)).sum(1)[:, None]
    out = loop + m * d
    # Near a sharp corner neighbouring offsets cross each other: pull them back to its mitre.
    corners = np.flatnonzero((n * np.roll(n, 1, axis=0)).sum(1) < 0.97)
    if d > 0:
        for i in np.flatnonzero(distance(out, loop, np.roll(loop, -1, axis=0)) < d * 0.995):
            out[i] = out[corners[np.linalg.norm(loop[corners] - loop[i], axis=1).argmin()]]
    return out


def sweep(name, loop, profile, mat, at=(0, 0, 0)):
    n = len(loop)
    verts = np.concatenate([np.column_stack([inset(loop, d), np.full(n, z)]) for d, z in profile])
    faces = [(r * n + i, r * n + (i + 1) % n, (r + 1) * n + (i + 1) % n, (r + 1) * n + i)
             for r in range(len(profile) - 1) for i in range(n)]
    return add_mesh(name, verts, faces, mat, at)


def star(r, waist):
    a = np.arange(8) * math.pi / 4 + math.pi / 2
    rad = np.where(np.arange(8) % 2 == 0, r, waist)
    rad[[2, 6]] *= 0.72
    return [np.stack([np.cos(a) * rad, np.sin(a) * rad], 1)]


# ---------- the crest ----------
GAP = 0.22  # distance to the wall
SY = 0.0 if args.emblem else 1.02
S = shield()
STAR = (0, 1.42)
sweep("frame", S, [(0.0, 0.0), (0.0, 0.40), (0.15, 0.49), (0.27, 0.42), (0.27, 0.36),
                   (0.345, 0.36), (0.345, 0.20)], FRAME, (0, SY, GAP))
panel = inset(S, 0.335)
add_mesh("enamel", np.column_stack([panel, np.full(len(panel), 0.21)]), [tuple(range(len(panel)))],
         enamel(STAR), (0, SY, GAP))
add_mesh("back", np.column_stack([S, np.zeros(len(S))]), [tuple(range(len(S)))[::-1]], FRAME, (0, SY, GAP))

FACE = GAP + 0.21
chisel("star", star(0.48, 0.115), POLISHED, (STAR[0], SY + STAR[1], FACE), 0.06, 0.7, 0.006)
# H and P hang from the same line as the Z; the big Z drops into the point of the shield.
TOP, AIR = 0.84, 0.07
(zl, zs), (hl, hs), (pl, ps) = (text_loops(c, "Cinzel-Black.ttf", s) for c, s in (("Z", 3.0), ("H", 1.50), ("P", 1.50)))
total = hs[0] + zs[0] + ps[0] + 2 * AIR
hx = -total / 2 + hs[0] / 2
zx = -total / 2 + hs[0] + AIR + zs[0] / 2
px = total / 2 - ps[0] / 2
chisel("Z", zl, POLISHED, (zx, SY + TOP - zs[1], FACE), 0.20, 0.62, 0.010)
chisel("H", hl, POLISHED, (hx, SY + TOP - hs[1], FACE), 0.14, 0.62, 0.008)
chisel("P", pl, POLISHED, (px, SY + TOP - ps[1], FACE), 0.14, 0.62, 0.008)

if not args.emblem:
    w, _ = text_loops("HOLTENBRONX", "Cinzel-Black.ttf", 1.22, 1.12)
    for g in glyphs(w):
        chisel("wordmark", g, WORD, (0, -3.02, 0.10), 0.16, 0.75, 0.010, 0.030)
    t, ts = text_loops("ZILVER PRODUCTIONS", "Barlow-SemiBold.ttf", 0.44, 1.7)
    for g in glyphs(t):
        chisel("subline", g, SMALL, (0, -3.72, 0.05), 0.05, 0.4, 0.006, 0.012)
    for side in (-1, 1):
        bar = np.array([(-0.5, 0), (0, -0.016), (0.5, 0), (0, 0.016)]) * [2.0, 1]
        chisel(f"bar{side}", [bar], SMALL, (side * (ts[0] / 2 + 1.35), -3.72 + ts[1] / 2, 0.05), 0.04, 0.8, 0.01)

    m, t_, b_ = material("wall", Base_Color=(0.006, 0.014, 0.036, 1), Roughness=0.5, Metallic=0.0)
    noise, bump = t_.nodes.new("ShaderNodeTexNoise"), t_.nodes.new("ShaderNodeBump")
    noise.inputs["Scale"].default_value = 90
    bump.inputs["Strength"].default_value = 0.10
    bump.inputs["Distance"].default_value = 0.01
    t_.links.new(noise.outputs[0], bump.inputs["Height"])
    t_.links.new(bump.outputs[0], b_.inputs["Normal"])
    add_mesh("wall", [(-40, -30, 0), (40, -30, 0), (40, 30, 0), (-40, 30, 0)], [(0, 1, 2, 3)], m)


# ---------- light ----------
def area(name, loc, target, size, power, color):
    li = bpy.data.lights.new(name, "AREA")
    li.shape, li.size, li.size_y, li.energy, li.color = "RECTANGLE", size[0], size[1], power, color
    ob = bpy.data.objects.new(name, li)
    ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(ob)
    return ob


C = (0, 0, SY)
# These only light the logo, so the wall stays free of hot spots.
logo = bpy.data.collections.new("logo")
for ob in scene.collection.objects:
    if ob.name != "wall":
        logo.objects.link(ob)
for light in (("top", (-1.5, -8, 12), C, (12, 4), 1500, (0.95, 0.97, 1.0)),
              ("left", (-11, -7, 3), C, (4, 10), 1300, (0.92, 0.96, 1.0)),
              ("right", (11, -7, 1), C, (3, 10), 520, (0.55, 0.78, 1.0)),
              ("low", (1, -9, -10), C, (12, 3), 420, (0.50, 0.72, 1.0)),
              ("card", (0, -46, -11), (0, 0, -3), (44, 9), 4200, (0.95, 0.98, 1.0)),  # mirrored by the flat word faces
              ("front", (-5, -26, 9), C, (10, 5), 1100, (1.0, 1.0, 1.0))):
    if args.emblem and light[0] == "card":
        continue  # without the wordmark it would only mirror as a grey band in the enamel
    area(*light).light_linking.receiver_collection = logo
if not args.emblem:  # one soft pool of light behind the logo; also casts its shadow
    area("pool", (-2.6, -11, 6.5), (0, 0, 0.2), (1.6, 1.6), 520, (0.55, 0.75, 1.0)).data.spread = math.radians(62)

if not args.emblem:  # ice blue light strip behind the shield, shining on the wall
    m, t_, b_ = material("halo", Emission_Color=(0.16, 0.55, 1.0, 1), Emission_Strength=9.0)
    sweep("halo", S, [(0.05, -0.01), (0.20, -0.01)], m, (0, SY, GAP))

world = bpy.data.worlds.new("w")
scene.world = world
world.use_nodes = True
wt = world.node_tree
env = wt.nodes.new("ShaderNodeTexEnvironment")
env.image = bpy.data.images.load(os.path.join(bpy.utils.resource_path("LOCAL"), "datafiles/studiolights/world/studio.exr"))
hsv = wt.nodes.new("ShaderNodeHueSaturation")
hsv.inputs["Saturation"].default_value = 0.0
tint = wt.nodes.new("ShaderNodeMix")
tint.data_type, tint.blend_type = "RGBA", "MULTIPLY"
tint.inputs[0].default_value = 1
tint.inputs[7].default_value = (0.62, 0.80, 1.0, 1)
wt.links.new(env.outputs[0], hsv.inputs["Color"])
wt.links.new(hsv.outputs[0], tint.inputs[6])
fill = wt.nodes.new("ShaderNodeMix")  # so no facet ever reflects pure black
fill.data_type, fill.blend_type = "RGBA", "ADD"
fill.inputs[0].default_value = 1
fill.inputs[7].default_value = (0.055, 0.075, 0.105, 1)
wt.links.new(tint.outputs[2], fill.inputs[6])
wt.links.new(fill.outputs[2], wt.nodes["Background"].inputs[0])
# The studio is bright in reflections but barely lights the wall.
path, mix = wt.nodes.new("ShaderNodeLightPath"), wt.nodes.new("ShaderNodeMapRange")
mix.inputs["To Min"].default_value, mix.inputs["To Max"].default_value = 0.04, 0.85
wt.links.new(path.outputs["Is Glossy Ray"], mix.inputs[0])
wt.links.new(mix.outputs[0], wt.nodes["Background"].inputs[1])

# ---------- camera and render ----------
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
scene.collection.objects.link(cam)
scene.camera = cam
cam.data.lens = 85
aim = Vector((0, 0, -0.10 if args.emblem else -0.22))
cam.location = (0, -14.2 if args.emblem else -37.5, aim.z + (0 if args.emblem else 0.5))
cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()

r = scene.render
r.engine = "CYCLES"
r.resolution_x, r.resolution_y = (2048, 2048) if args.emblem else (3840, 2160)
r.resolution_percentage = args.scale
r.film_transparent = args.emblem
r.image_settings.file_format = "PNG"
r.image_settings.color_mode = "RGBA" if args.emblem else "RGB"
r.filepath = os.path.abspath(args.out)
if args.crop:
    r.use_border = r.use_crop_to_border = True
    r.border_min_x, r.border_max_x, r.border_min_y, r.border_max_y = args.crop
c = scene.cycles
c.samples, c.use_adaptive_sampling, c.adaptive_threshold = args.samples, True, 0.015
c.use_denoising, c.denoiser = True, "OPENIMAGEDENOISE"
c.max_bounces, c.sample_clamp_indirect = 6, 6
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
bpy.ops.render.render(write_still=True)
