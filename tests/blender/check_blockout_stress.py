"""Blockout shapes pushed hard, then a small map built with them and compiled.

    blender --background --factory-startup --python tests/blender/check_blockout_stress.py [-- nocompile]

1. Every shape at many sizes, on floors, ceilings, walls and slopes, drawn in every direction, up and down,
   flipped and turned, and with random settings: each piece must be convex, closed, facing out, with volume, and
   the pieces must not overlap.
2. A sample of them as real objects: each part reads back as a convex brush.
3. Carving every shape out of blocks: what is left is convex pieces, and exactly the shape's volume is gone.
4. A small map (two rooms, a doorway carved between them, a window, stairs to a platform, a ramp, pillars) built
   and compiled with the add-on's compilers (map hl_test_blockout): no errors, no leak.
Prints STRESS lines; exit 1 on a failure. Needs the game for step 4 (skipped with "nocompile").
"""
import itertools
import math
import os
import random
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import hammerless

hammerless.register()
from hammerless.blender.brushtools import read_brushes
from hammerless.blender.drawbrush import Drawn, add_shape, carve_shape, frame_for, sizes
from hammerless.core import blockshapes as bs
from hammerless.core import compile as cc
from hammerless.core import csg

NOCOMPILE = "nocompile" in sys.argv
fails = {}
counts = {"shapes": 0, "pieces": 0}
upm = bpy.context.scene.hammerless.units_per_meter


def fail(kind, detail):
    fails.setdefault(kind, []).append(detail)


def polygon_fixture(d):
    """Supply the explicit polygon outline required by the drawing tool."""
    if d.shape == 'POLYGON':
        d.poly = [(d.a0,d.b0), (d.a1,d.b0), (d.a1,d.b1), (d.a0,d.b1)]
    return d


def expected_volume(d):
    if d.shape == 'POLYGON':
        # Independent shoelace area, not another call into decomposition.
        area = abs(sum(a[0]*b[1]-b[0]*a[1] for a,b in zip(d.poly,d.poly[1:]+d.poly[:1]))) / 2
        return area * abs(d.h)
    return sum(p.volume() for p in bs.build(d.shape, *d.layout()[:3], d.sz))


def piece_volume(pts, faces):
    """Signed volume by the divergence theorem, faces fanned (their winding as given)."""
    v = 0.0
    for f in faces:
        a = pts[f[0]]
        for i in range(1, len(f) - 1):
            b, c = pts[f[i]], pts[f[i + 1]]
            v += a.dot(b.cross(c)) / 6.0
    return v


def check_pieces(tag, d: Drawn):
    """The drawn shape's pieces, checked. Returns their summed volume."""
    try:
        pieces = d.pieces()
    except Exception as ex:
        fail("raised", (tag, repr(ex)[:120]))
        return 0.0
    counts["shapes"] += 1
    total = 0.0
    all_planes = []
    for pts, faces in pieces:
        counts["pieces"] += 1
        tpts = [tuple(p) for p in pts]
        pl = bs.planes(tpts, faces)
        if len(pl) != len(faces):
            fail("a face with no area", tag)
        worst = max((n[0] * p[0] + n[1] * p[1] + n[2] * p[2] - dd) for n, dd in pl for p in tpts) if pl else 1.0
        if worst > 1e-3:
            fail("not convex", (tag, round(worst, 4)))
        # volume from its planes' polygon fan, both windings give |v|
        v = abs(piece_volume(pts, faces))
        # (the top face is wound like the bottom one, so the fan sum cancels: use the planes instead)
        v = 0.0
        for (n, dd), f in zip(pl, faces):
            a = Vector(tpts[f[0]])
            area = Vector((0.0, 0.0, 0.0))
            for i in range(1, len(f) - 1):
                area += (Vector(tpts[f[i]]) - a).cross(Vector(tpts[f[i + 1]]) - a)
            v += dd * area.length / 2.0 / 3.0
        if v <= 1e-6:
            fail("no volume", (tag, v))
        total += v
        all_planes.append((pl, [sum(p[i] for p in tpts) / len(tpts) for i in range(3)]))
    for (pa, ca), (pb, cb) in itertools.combinations(all_planes, 2):
        if all(n[0] * ca[0] + n[1] * ca[1] + n[2] * ca[2] < dd - 1e-3 for n, dd in pb) or \
                all(n[0] * cb[0] + n[1] * cb[1] + n[2] * cb[2] < dd - 1e-3 for n, dd in pa):
            fail("pieces overlap", tag)
            break
    return total


# ---------------------------------------------------------------- 1. shapes, everywhere
NORMALS = [(0, 0, 1), (0, 0, -1), (1, 0, 0), (0, -1, 0), (0, -0.6, 0.8), (0.5, 0.5, 0.7071)]
SIZES = [(8, 8, 8), (1, 1, 1), (3, 5, 7), (64, 8, 128), (128, 128, 16), (1000, 24, 300), (56, 8, 104), (58, 8, 105),
         (40.5, 12.25, 33.3), (2, 300, 2)]
sz0 = bs.Sizes()
for key, _n, _d in bs.SHAPES:
    for normal in NORMALS:
        n, u, v = frame_for(Vector(normal))
        for L, W, H in SIZES:
            for sa, sb, sh, flip, turn in itertools.product((1, -1), (1, -1), (1, -1), (False, True), (False, True)):
                d = Drawn(key, n, u, v, 40.0, 16.0, -24.0, 16.0 + sa * L, -24.0 + sb * W, sh * H, upm, sz0, flip, turn)
                polygon_fixture(d)
                tag = (key, normal, (L, W, H), sa, sb, sh, flip, turn)
                if not d.ready():
                    continue
                vol = check_pieces(tag, d)
                want = expected_volume(d)
                if abs(vol - want) > 1e-3 * max(1.0, want):
                    fail("volume differs from the shape's", (tag, round(vol, 2), round(want, 2)))
print("STRESS 1a: every shape, 6 surfaces, 10 sizes, all directions:", counts["shapes"], "shapes,", counts["pieces"], "pieces")

rng = random.Random(7)
before = counts["shapes"]
n, u, v = frame_for(Vector((0, 0, 1)))
for _ in range(4000):
    key = rng.choice(bs.SHAPES)[0]
    s = bs.Sizes(wall_thickness=rng.choice((1, 2, 8, 16, 64, 300)), floor_thickness=rng.choice((1, 8, 64, 400)),
                 door_width=rng.choice((1, 8, 56, 68, 200, 1024)), door_height=rng.choice((1, 16, 104, 400, 1024)),
                 window_width=rng.choice((1, 48, 300)), window_height=rng.choice((1, 48, 500)),
                 window_sill=rng.choice((0, 1, 40, 500)), arch_segments=rng.choice((2, 3, 5, 8, 32)),
                 step_rise=rng.choice((1, 4, 8, 18, 64)), cylinder_sides=rng.choice((3, 4, 7, 16, 64)),
                 step_height=rng.choice((1, 8, 18, 40)))
    L, W, H = (rng.choice((1, 2, 3, 8, 24, 57, 96, 128, 513, 2048)) for _k in range(3))
    d = Drawn(key, n, u, v, 0.0, 0.0, 0.0, L * rng.choice((1, -1)), W * rng.choice((1, -1)), H * rng.choice((1, -1)),
              upm, s, rng.random() < 0.5, rng.random() < 0.5)
    polygon_fixture(d)
    if d.ready():
        check_pieces((key, (L, W, H), s), d)
print("STRESS 1b: random sizes and settings:", counts["shapes"] - before, "shapes")

# ---------------------------------------------------------------- 2. as objects
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o, do_unlink=True)
made = 0
for key, _n, _d in bs.SHAPES:
    for normal in NORMALS:
        n, u, v = frame_for(Vector(normal))
        for L, W, H, sh, flip in ((96, 64, 128, 1, False), (200, 40, 72, -1, True), (16, 16, 16, 1, True)):
            d = Drawn(key, n, u, v, 0.0, 0.0, 0.0, L, -W, sh * H, upm, sz0, flip, False)
            polygon_fixture(d)
            obj = add_shape(bpy.context, d)
            if obj is None:
                fail("no object", (key, normal, L, W, H))
                continue
            made += 1
            parts, _recs = read_brushes(obj, upm)
            want = len(d.pieces())
            if len(parts) != want or not all(convex for _s, convex, _r in parts):
                fail("an object's parts aren't convex brushes", (key, normal, L, W, H, len(parts), want))
            import bmesh
            bm = bmesh.new()
            bm.from_mesh(obj.data)
            vol = bm.calc_volume(signed=True) * upm ** 3
            ok = all(e.is_manifold for e in bm.edges)
            bm.free()
            should = expected_volume(d)
            if not ok or abs(vol - should) > 1e-2 * max(1.0, should):
                fail("an object isn't closed, or faces inward", (key, normal, L, W, H, round(vol, 1), round(should, 1)))
            bpy.data.objects.remove(obj, do_unlink=True)
print("STRESS 2: as objects:", made, "objects read back as convex brushes")

# ---------------------------------------------------------------- 3. carving
import bmesh


def volume(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    vv = bm.calc_volume(signed=True) * upm ** 3
    bm.free()
    return vv


def cut_volume(target_sides, cutter: Drawn):
    out = 0.0
    for pts, faces in cutter.pieces():
        sides = [(nn, dd, 0) for nn, dd in bs.planes([tuple(p) for p in pts], faces)]
        got = csg.intersect(target_sides, sides)
        out += got.volume() if got is not None else 0.0
    return out


n, u, v = frame_for(Vector((0, 0, 1)))
carved = 0
for key, _n, _d in bs.SHAPES:
    for case in range(3):
        block = add_shape(bpy.context, Drawn("BLOCK", n, u, v, 0.0, 0, 0, 256, 192, 128, upm, sz0))
        target = [(nn, dd, 0) for nn, dd in bs.planes(*[(tuple(Vector(p) ) for p in pts) for pts in ()] or
                                                       ([(0, 0, 0), (256, 0, 0), (256, 192, 0), (0, 192, 0),
                                                         (0, 0, 128), (256, 0, 128), (256, 192, 128), (0, 192, 128)],
                                                        [[0, 1, 2, 3], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5],
                                                         [2, 3, 7, 6], [3, 0, 4, 7]]))]
        if case == 0:        # down into the top
            cutter = Drawn(key, n, u, v, 128.0, 40, 40, 168, 120, -64, upm, sz0)
        elif case == 1:      # through a side, sticking out both ways
            wn, wu, wv = frame_for(Vector((0, -1, 0)))
            cutter = Drawn(key, wn, wu, wv, 0.0, 64, 16, 160, 96, -300, upm, sz0, True, False)
        else:                # overlapping a corner, partly outside
            cutter = Drawn(key, n, u, v, 0.0, 200, 150, 320, 260, 200, upm, sz0)
        polygon_fixture(cutter)
        before_v = volume(block)
        want = cut_volume(target, cutter)
        nobj = carve_shape(bpy.context, cutter)
        after_v = volume(block)
        parts, _recs = read_brushes(block, upm)
        carved += 1
        if want > 1.0 and nobj != 1:
            fail("a carve that should cut didn't", (key, case))
        if not all(convex for _s, convex, _r in parts):
            fail("carving left a part that isn't convex", (key, case, len(parts)))
        if abs((before_v - after_v) - want) > 2.0 + 1e-4 * want:
            fail("carving removed the wrong amount", (key, case, round(before_v - after_v, 1), round(want, 1)))
        if key == "CYLINDER" and case == 0:
            print("STRESS      a 16-sided cylinder carved out of a block leaves", len(parts), "brushes")
        bpy.data.objects.remove(block, do_unlink=True)
# linked duplicates: carving where one stands leaves the other whole
a = add_shape(bpy.context, Drawn("BLOCK", n, u, v, 0.0, 0, 0, 128, 128, 128, upm, sz0))
b = bpy.data.objects.new("twin", a.data)
b.location = (4000 / upm, 0, 0)
bpy.context.collection.objects.link(b)
whole = volume(b)
got = carve_shape(bpy.context, Drawn("BLOCK", n, u, v, 128.0, 32, 32, 96, 96, -64, upm, sz0))
if got != 1 or abs(volume(b) - whole) > 1e-3 or abs(volume(a) - (whole - 64 ** 3)) > 2.0 or a.data is b.data:
    fail("carving a linked duplicate changed its twin", (got, round(volume(a)), round(volume(b)), a.data is b.data))
for o in (a, b):
    bpy.data.objects.remove(o, do_unlink=True)
print("STRESS 3: carving:", carved, "carves")

# ---------------------------------------------------------------- 4. a small map
if not NOCOMPILE and cc.find_game_root():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    s = bpy.context.scene.hammerless
    out = tempfile.mkdtemp(prefix="hl_test_blockout_")
    s.map_name, s.output_dir, s.sound_mode = "hl_test_blockout", out, "OFF"
    s.auto_seal = False                          # (the rooms themselves must seal the map)
    sz = sizes(bpy.context.scene)
    n, u, v = frame_for(Vector((0, 0, 1)))
    draw = lambda key, a0, b0, a1, b1, h, d0=0.0, **kw: add_shape(bpy.context, Drawn(key, n, u, v, d0, a0, b0, a1, b1, h, upm, sz, **kw))
    carve = lambda key, a0, b0, a1, b1, h, d0=0.0, **kw: carve_shape(bpy.context, Drawn(key, n, u, v, d0, a0, b0, a1, b1, h, upm, sz, **kw))
    draw("ROOM", 0, 0, 1024, 768, 192)
    draw("ROOM", 1024, 128, 1664, 640, 256)
    cut = carve("BLOCK", 1024 - 16, 356, 1024 + 16, 412, 104)              # a door between the rooms
    wall = draw("WALL", 300, 200, 700, 208, 192)                           # an inner wall...
    cut += carve("BLOCK", 480, 190, 544, 220, 48, d0=40.0)                 # ...with a window carved in it
    draw("BLOCK", 64, 512, 320, 704, 64)                                   # a platform
    draw("STAIRS", 448, 544, 320, 672, 64)                                 # stairs up to it (dragged towards it)
    draw("RAMP", 64, 384, 192, 512, 64, turn=True)
    for x in (256, 512, 768):
        draw("CYLINDER", x - 16, 240, x + 16, 272, 192)
    draw("DOORWAY", 1200, 384, 1456, 384, 256)                              # a wall with a door across room two
    draw("ARCH", 640, 64, 640, 320, 192)
    draw("WINDOW", 700, 520, 956, 520, 192)
    draw("FLOOR", 1100, 200, 1300, 320, 0, d0=128.0)
    bpy.ops.object.empty_add(location=(600 / upm, 400 / upm, 4 / upm))
    sp = bpy.context.object
    sp.hammerless.role, sp.hammerless.classname = "ENTITY", "info_survivor_position"
    bpy.ops.object.light_add(type="POINT", location=(500 / upm, 380 / upm, 150 / upm))
    bpy.context.object.data.energy = 2000
    bpy.ops.object.light_add(type="POINT", location=(1350 / upm, 300 / upm, 200 / upm))
    bpy.context.object.data.energy = 2000
    objs = [o for o in bpy.data.objects if o.type == "MESH"]
    brushes = sum(len(read_brushes(o, upm)[0]) for o in objs)
    print(f"STRESS 4: map of {len(objs)} drawn objects, {brushes} brushes, {cut} objects carved")
    try:
        bpy.ops.hammerless.export_vmf()
    except RuntimeError as ex:
        fail("the map didn't export", str(ex).splitlines()[0][:200])
    log = bpy.data.texts["hammerless_log"].as_string() if "hammerless_log" in bpy.data.texts else ""
    for line in log.splitlines():
        if line.startswith("ERROR") or (line.startswith("WARNING") and ("convex" in line.lower() or "brush" in line.lower())):
            fail("export said", line[:200])
    vmf = os.path.join(out, "hl_test_blockout.vmf")
    if os.path.exists(vmf):
        job = cc.CompileJob(cc.Tools(cc.find_game_root()), vmf, "FAST").start().wait()
        print("STRESS      compiled: failed", job.failed, "leaked", job.summary.leaked, "| errors", job.summary.errors[:3],
              "| warnings", [w[:90] for w in job.summary.warnings[:4]])
        if job.failed or job.summary.leaked:
            fail("the map didn't compile clean", (job.summary.errors[:3], job.summary.leaked))
            print("\n".join(job.log[-30:]))
        gamedir = cc.Tools(cc.find_game_root()).gamedir
        for sub in ("maps", os.path.join("scripts", "vscripts", "hammerless")):
            folder = os.path.join(gamedir, sub)
            for f in (os.listdir(folder) if os.path.isdir(folder) else []):
                if "hl_test_blockout" in f:
                    try:
                        os.remove(os.path.join(folder, f))
                    except OSError:
                        pass
else:
    print("STRESS 4: skipped (no game, or nocompile)")

for kind, items in fails.items():
    print(f"STRESS FAIL {kind}: {len(items)} case(s), e.g.", str(items[0])[:260])
    for extra in items[1:3]:
        print("             ", str(extra)[:260])
print("STRESS", "FAILED" if fails else "OK")
sys.exit(1 if fails else 0)
