"""The blockout tool's way of drawing: a line at any angle, then a width, then a height. Driven with simulated
mouse and keys in a Blender window.

    blender --factory-startup --enable-event-simulate --python tests/blender/check_blockout_line.py [-- shot.png]

A block along a 45 degree line; a block along the grid; stairs that climb from the line's first point to its second;
a wall (no width step: Wall Thickness); an arch drawn on a wall's face from its top edge down, as deep as the wall.
Prints LINE lines and quits Blender; exit 1 on a failure.
"""
import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import hammerless

hammerless.register()
from hammerless.blender import blockgrid, drawbrush
from hammerless.blender.drawbrush import Drawn, add_shape, frame_for

PNG = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv and len(sys.argv) > sys.argv.index("--") + 1 else ""
fails = []
steps = []
state = {"i": 0, "seen": set()}


def check(ok, what):
    print("LINE", "ok  " if ok else "FAIL", what)
    if not ok:
        fails.append(what)


def view():
    win = bpy.context.window_manager.windows[0]
    area = next(a for a in win.screen.areas if a.type == "VIEW_3D")
    region = next(r for r in area.regions if r.type == "WINDOW")
    return win, area, region


def upm():
    return bpy.context.scene.hammerless.units_per_meter


def spot(x, y, z=0.0):
    from bpy_extras import view3d_utils
    _win, area, region = view()
    xy = view3d_utils.location_3d_to_region_2d(region, area.spaces.active.region_3d, Vector((x, y, z)) / upm())
    return xy.x / region.width, xy.y / region.height


def ev(kind, value, fx, fy, **mods):
    win, _area, region = view()
    win.event_simulate(kind, value, x=int(region.x + region.width * fx), y=int(region.y + region.height * fy), **mods)


def move(x, y, z=0.0):
    return [lambda: ev("MOUSEMOVE", "NOTHING", *spot(x, y, z))]


def click(x, y, z=0.0):
    return move(x, y, z) + [lambda: ev("LEFTMOUSE", "PRESS", *spot(x, y, z)),
                            lambda: ev("LEFTMOUSE", "RELEASE", *spot(x, y, z))]


def key(kind):
    return [lambda: ev(kind, "PRESS", 0.5, 0.5), lambda: ev(kind, "RELEASE", 0.5, 0.5)]


def op():
    return drawbrush._draw["op"]


def stage(want, what):
    return [lambda: check(op().stage == want, f"{what} (stage {op().stage})")]


def remember():
    state["seen"] = {o.name for o in bpy.data.objects}


def new():
    made = [o for o in bpy.data.objects if o.name not in state["seen"] and o.type == "MESH"]
    return made[0] if len(made) == 1 else None


def corners(obj):
    return [(obj.matrix_world @ v.co) * upm() for v in obj.data.vertices]


def has(pts, x, y, z, tol=0.05):
    return any((q - Vector((x, y, z))).length < tol for q in pts)


def volume(obj):
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    v = abs(bm.calc_volume(signed=True)) * upm() ** 3
    bm.free()
    return v


def setup():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    win, area, region = view()
    rv3d = area.spaces.active.region_3d
    rv3d.view_perspective = "PERSP"
    rv3d.view_location = Vector((0, 0, 0))
    rv3d.view_rotation = Euler((1.0, 0.0, 0.6)).to_quaternion()
    rv3d.view_distance = 22.0
    area.spaces.active.clip_end = 1000
    bpy.context.scene.hl_blockout.keep_drawing = True
    # a wall to put an arch in: x -128..128, y 200..216, 128 tall; its near face is y = 200
    n, u, v = frame_for(Vector((0, 0, 1)))
    wall = add_shape(bpy.context, Drawn("BLOCK", n, u, v, 0.0, -128, 200, 128, 216, 128, upm()))
    wall.name = "Wall"
    bpy.context.view_layer.update()
    with bpy.context.temp_override(window=win, area=area, region=region):
        bpy.ops.hammerless.draw_brush("INVOKE_DEFAULT", shape="BLOCK", mode="ADD")
    check(op() is not None, "the tool starts")


steps += [setup, lambda: None, remember]

# ---- a block along a 45 degree line: (0, 0) to (64, 64), 32 wide, 64 tall
R2 = math.sqrt(0.5)
ACROSS = (32 - 32 * R2, 32 + 32 * R2)          # (the line's middle, 32 to its left)


def angled():
    b = new()
    check(b is not None, "the angled block is one new object")
    if b is None:
        return
    pts = corners(b)
    print("LINE      angled block:", sorted((round(q.x, 1), round(q.y, 1), round(q.z, 1)) for q in pts))
    check(len(pts) == 8 and has(pts, 0, 0, 0) and has(pts, 64, 64, 0), "its two clicked points are its corners")
    check(has(pts, -32 * R2, 32 * R2, 64) and has(pts, 64 - 32 * R2, 64 + 32 * R2, 64),
          "its width is square to the line, 32 across")
    want = math.hypot(64, 64) * 32 * 64
    check(abs(volume(b) - want) < 2.0, f"its size is the line's length x 32 x 64 ({volume(b):.0f}, {want:.0f})")
    check(blockgrid.is_blockout(b), "it is a blockout object")


steps += click(0, 0) + move(32, 32) + move(64, 64) + stage("LINE", "after the first click a line is drawn")
steps += [lambda: check(abs(op().a1 - op().a0 - math.hypot(64, 64)) < 1e-3 and abs(abs(op().angle) - 45) < 1e-3,
                        f"the line is at 45 degrees ({op().angle:g})")]
steps += click(64, 64) + stage("WIDTH", "the second click sets the line, the width is next")
steps += move(*ACROSS) + [lambda: check(abs(abs(op().b1 - op().b0) - 32) < 1e-3,
                                        f"the width is on the grid, counted from the line ({op().b1 - op().b0:g})")]
steps += click(*ACROSS) + stage("HEIGHT", "the third click sets the width, the height is next")
steps += click(32 - 16 * R2, 32 + 16 * R2, 64) + [angled, remember]

# ---- a block along the grid: (128, 0) to (192, 0), 64 wide, 64 tall: the same box as ever


def square():
    b = new()
    check(b is not None, "the square block is one new object")
    if b is None:
        return
    pts = corners(b)
    ok = len(pts) == 8 and all(has(pts, x, y, z) for x in (128, 192) for y in (0, 64) for z in (0, 64))
    check(ok, "a line along the grid gives a box on the grid")


steps += click(128, 0) + click(192, 0) + click(192, 64) + click(160, 32, 64) + [square, remember]

# ---- stairs: the line (-200, -64) to (-136, -64): they climb towards the second point


def stairs():
    b = new()
    check(b is not None, "the stairs are one new object")
    if b is None:
        return
    pts = corners(b)
    top = [q for q in pts if abs(q.z - 64) < 0.05]
    print("LINE      stairs: top step x from", round(min(q.x for q in top), 1), "to", round(max(q.x for q in top), 1))
    check(top and min(q.x for q in top) > -168 and max(q.x for q in top) > -136.05,
          "stairs climb from the line's first point to its second")
    check(min(q.y for q in pts) > -64.05 and max(q.y for q in pts) < 0.05, "they are as wide as drawn")


steps += key("SIX") + click(-200, -64) + click(-136, -64) + click(-136, 0) + click(-168, -32, 64) + [stairs, remember]

# ---- a wall: a line at an angle, then straight to its height (its thickness is Wall Thickness)


def wall():
    b = new()
    check(b is not None, "the wall is one new object")
    if b is None:
        return
    thick = bpy.context.scene.hl_blockout.wall_thickness
    want = math.hypot(96, 48) * thick * 96
    check(volume(b) < want - 2.0 and volume(b) > want * 0.3,
          f"a doorway along a slanted line, Wall Thickness thick ({volume(b):.0f} of {want:.0f})")


steps += key("THREE") + click(-200, -200) + click(-104, -152) + stage("HEIGHT", "a doorway has no width step")
steps += click(-152, -176, 96) + [wall, remember]

# ---- an arch on the wall's face (y = 200): its top edge from x -32 to 32 at z 104, down to 80, through the wall


def shot():
    check(drawbrush._draw["error"] is None, f"the overlay draws with no error ({drawbrush._draw['error']})")
    if PNG:
        win, area, region = view()
        with bpy.context.temp_override(window=win, area=area, region=region):
            bpy.ops.screen.screenshot(filepath=PNG)


def deep():
    o = op()
    print("LINE      arch depth at the start:", o.h, "through:", o.through)
    check(o.stage == "HEIGHT" and abs(o.h + 16) < 1e-3, f"the arch starts as deep as the wall is thick ({o.h:g})")
    view()[1].tag_redraw()


def arch():
    b = new()
    check(b is not None, "the arch is one new object")
    if b is None:
        return
    pts = corners(b)
    xs, ys, zs = [q.x for q in pts], [q.y for q in pts], [q.z for q in pts]
    print("LINE      arch: x", round(min(xs), 1), round(max(xs), 1), "y", round(min(ys), 1), round(max(ys), 1),
          "z", round(min(zs), 1), round(max(zs), 1))
    check(abs(min(xs) + 32) < 0.05 and abs(max(xs) - 32) < 0.05, "it is as wide as its top edge was drawn")
    check(abs(min(zs) - 80) < 0.05 and abs(max(zs) - 104) < 0.05, "it comes down from that edge as far as drawn")
    check(abs(min(ys) - 200) < 0.05 and abs(max(ys) - 216) < 0.05, "it goes through the wall")
    low = [q for q in pts if abs(q.z - 80) < 0.05]
    check(low and all(abs(abs(q.x) - 32) < 0.05 for q in low), "its round opening is at the bottom, its legs at the ends")


steps += key("FIVE") + click(-32, 200, 104) + move(0, 200, 104) + click(32, 200, 104)
steps += stage("WIDTH", "an arch on a wall: after its top edge, how far down")
steps += move(32, 200, 92) + move(32, 200, 80) + [lambda: None, shot]
steps += [lambda: ev("LEFTMOUSE", "PRESS", *spot(32, 200, 80)), lambda: ev("LEFTMOUSE", "RELEASE", *spot(32, 200, 80)),
          deep, lambda: None,
          lambda: ev("LEFTMOUSE", "PRESS", *spot(32, 200, 80)), lambda: ev("LEFTMOUSE", "RELEASE", *spot(32, 200, 80)),
          arch]


def finish():
    check(op() is not None, "the tool is still on at the end")
    print("LINE", "FAILED: " + "; ".join(fails) if fails else "OK")
    sys.stdout.flush()
    os._exit(1 if fails else 0)


steps += [finish]


def run():
    try:
        steps[state["i"]]()
    except Exception as ex:
        import traceback
        traceback.print_exc()
        fails.append(f"raised {ex!r}")
        print("LINE FAILED:", fails)
        sys.stdout.flush()
        os._exit(1)
    state["i"] += 1
    return 0.15 if state["i"] < len(steps) else None


bpy.app.timers.register(run, first_interval=2.0)
