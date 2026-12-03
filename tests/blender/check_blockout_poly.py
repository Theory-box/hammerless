"""The blockout tool's Polygon: a click per corner, convex only, closed on the first corner or with Enter, then a
height. Driven with simulated mouse and keys in a Blender window.

    blender --factory-startup --enable-event-simulate --python tests/blender/check_blockout_poly.py

Prints POLY lines and quits Blender; exit 1 on a failure.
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
    print("POLY", "ok  " if ok else "FAIL", what)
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

def shot():
    check(drawbrush._draw["error"] is None, f"the overlay draws with no error ({drawbrush._draw['error']})")
    if PNG:
        win, area, region = view()
        with bpy.context.temp_override(window=win, area=area, region=region):
            bpy.ops.screen.screenshot(filepath=PNG)


# ---- a triangle (0, 0), (64, 0), (64, 64): a corner inside it is refused, one too many is taken back, Enter closes


def triangle():
    b = new()
    check(b is not None, "the triangle is one new object")
    if b is None:
        return
    pts = corners(b)
    print("POLY      triangle:", sorted((round(q.x, 1), round(q.y, 1), round(q.z, 1)) for q in pts))
    check(len(pts) == 6 and all(has(pts, x, y, z) for x, y in ((0, 0), (64, 0), (64, 64)) for z in (0, 64)),
          "a brush of the three corners, 64 tall")
    check(abs(volume(b) - 64 * 64 / 2 * 64) < 2.0, f"its size is the triangle's ({volume(b):.0f})")
    check(blockgrid.is_blockout(b), "it is a blockout object")


steps += key("TWO") + [lambda: check(op().shape == "POLYGON", f"2 is the polygon ({op().shape})")]
steps += click(0, 0) + stage("POLY", "after the first click corners are clicked") + click(64, 0) + click(64, 64)
steps += [lambda: check(len(op().poly) == 3, f"three corners ({len(op().poly)})")]
steps += move(48, 24) + move(48, 32) + [lambda: check(not op().bad, "a corner that dents the outline is fine")]
steps += move(32, -24) + move(32, -32) + [lambda: check(op().bad, "a line across the outline is refused")]
steps += click(32, -32) + [lambda: check(len(op().poly) == 3 and op().stage == "POLY", "a click there does nothing")]
steps += move(8, 56) + move(0, 64) + [lambda: check(not op().bad, "a corner that keeps it convex is fine"), shot]
steps += click(0, 64) + [lambda: check(len(op().poly) == 4, "it is taken")]
steps += key("BACK_SPACE") + [lambda: check(len(op().poly) == 3 and op().stage == "POLY", "Backspace takes a corner back")]
steps += key("RET") + stage("HEIGHT", "Enter closes the outline, the height is next")
steps += click(32, 32, 64) + [triangle, remember]

# ---- a square closed by clicking its first corner; a point in the middle of a side is dropped


def square():
    b = new()
    check(b is not None, "the square is one new object")
    if b is None:
        return
    pts = corners(b)
    ok = len(pts) == 8 and all(has(pts, x, y, z) for x in (128, 192) for y in (0, 64) for z in (0, 64))
    check(ok, f"a box of the four corners, the point in a side dropped ({len(pts)} corners)")


steps += click(128, 0) + click(160, 0) + click(192, 0) + click(192, 64) + click(128, 64)
steps += move(128, 8) + move(128, 0) + [lambda: check(op().closing and not op().bad, "on the first corner it closes")]
steps += click(128, 0) + stage("HEIGHT", "a click on the first corner closes it")
steps += click(160, 32, 64) + [square, remember]

# ---- an L (a dent): two convex brushes in one object
def ell():
    from hammerless.blender import blockcut
    b = new()
    check(b is not None, "the L is one new object")
    if b is None:
        return
    parts = blockcut.read(b, upm())[0]
    print("POLY      L:", len(parts), "brushes, volume", round(volume(b)))
    check(len(parts) == 2 and all(convex for _s, convex, _r in parts), f"two convex brushes ({len(parts)})")
    check(abs(volume(b) - (128 * 128 - 64 * 64) * 64) < 2.0, f"its size is the L's ({volume(b):.0f})")


steps += click(-200, -200) + click(-72, -200) + click(-72, -136) + click(-136, -136) + click(-136, -72) + click(-200, -72)
steps += [lambda: check(not op().bad and len(op().poly) == 6, "six corners with a dent, not red on the corner just clicked"),
          lambda: view()[1].tag_redraw(), lambda: None, shot]
steps += click(-200, -200) + stage("HEIGHT", "it closes") + click(-136, -136, 64) + [ell, remember]

# ---- another shape picked while a polygon is drawn: it starts over
steps += click(-200, 64) + click(-136, 64) + key("ONE")
steps += [lambda: check(op().stage == "HOVER" and op().shape == "BLOCK", "another shape meanwhile starts over")]


def finish():
    check(op() is not None, "the tool is still on at the end")
    print("POLY", "FAILED: " + "; ".join(fails) if fails else "OK")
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
        print("POLY FAILED:", fails)
        sys.stdout.flush()
        os._exit(1)
    state["i"] += 1
    return 0.15 if state["i"] < len(steps) else None


bpy.app.timers.register(run, first_interval=2.0)
