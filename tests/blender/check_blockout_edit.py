"""The blockout tool's changing tools, driven with simulated mouse and keys in a Blender window: M move a side,
C cut along a line, B bevel an edge, H hollow.

    blender --factory-startup --enable-event-simulate --python tests/blender/check_blockout_edit.py

Prints EDIT lines and quits Blender; exit 1 on a failure.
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
    print("EDIT", "ok  " if ok else "FAIL", what)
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
    n, u, v = frame_for(Vector((0, 0, 1)))
    add_shape(bpy.context, Drawn("BLOCK", n, u, v, 0.0, 0, 0, 128, 64, 64, upm())).name = "A"
    add_shape(bpy.context, Drawn("BLOCK", n, u, v, 0.0, 200, 0, 264, 64, 64, upm())).name = "B"
    bpy.context.view_layer.update()
    with bpy.context.temp_override(window=win, area=area, region=region):
        bpy.ops.hammerless.draw_brush("INVOKE_DEFAULT", shape="BLOCK", mode="ADD")
    check(op() is not None, "the tool starts")


def A():
    return corners(bpy.data.objects["A"])


steps += [setup, lambda: None]

# ---- M: the top of A from 64 up to 96
def moved():
    pts = A()
    check(len(pts) == 8 and abs(max(q.z for q in pts) - 96) < 0.05 and abs(min(q.z for q in pts)) < 0.05,
          f"M: the top moved up to 96 ({max(q.z for q in pts):g})")
    check(op().tool == "DRAW" and op().stage == "HOVER", "after the change the tool is back on drawing")


steps += key("M") + move(64, 32, 64) + [lambda: check(op().hot is not None and len(op().edit_lines) == 8,
                                                      "M: the side under the mouse lights up")]
steps += click(64, 32, 64) + move(64, 32, 80) + move(64, 32, 96)
steps += [lambda: check(abs(op().amount - 32) < 1e-3 and op().plan is not None, f"M: it follows the mouse on the grid ({op().amount:g})")]
steps += [lambda: ev("LEFTMOUSE", "PRESS", *spot(64, 32, 96)), lambda: ev("LEFTMOUSE", "RELEASE", *spot(64, 32, 96)), moved]

# ---- C: A cut in two along x = 64, straight down from its top
def cut():
    pts = A()
    mid = [q for q in pts if abs(q.x - 64) < 0.05]
    check(len(pts) == 16 and len(mid) == 8, f"C: the block is two brushes, cut at the line ({len(pts)} corners, {len(mid)} on the cut)")
    b = corners(bpy.data.objects["B"])
    check(len(b) == 8, "C: the other block is not cut")


steps += key("C") + click(64, 16, 96) + move(64, 32, 96) + move(64, 48, 96)
steps += [lambda: check(op().plan is not None, "C: the cut shows before the second click")]
steps += [lambda: ev("LEFTMOUSE", "PRESS", *spot(64, 48, 96)), lambda: ev("LEFTMOUSE", "RELEASE", *spot(64, 48, 96)), cut]

# ---- B: the top edge of A at x = 0 cut off flat, 16 back
def bevelled():
    pts = A()
    print("EDIT      after the bevel:", len(pts), "corners")
    check(len(pts) == 18 and has(pts, 16, 0, 96) and has(pts, 0, 0, 80) and not has(pts, 0, 0, 96),
          "B: the edge is cut off flat, 16 back on both sides")


steps += key("B") + move(3, 32, 96) + [lambda: check(op().hot is not None and "edge" in op().hot, f"B: the edge near the mouse lights up ({op().edit_text})")]
steps += click(3, 32, 96) + move(11, 32, 96) + move(19, 32, 96)
steps += [lambda: check(abs(op().amount - 16) < 1e-3 and op().plan is not None, f"B: its size follows the mouse on the grid ({op().amount:g})")]
steps += [lambda: ev("LEFTMOUSE", "PRESS", *spot(19, 32, 96)), lambda: ev("LEFTMOUSE", "RELEASE", *spot(19, 32, 96)), bevelled]

# ---- H: B hollow, its walls Wall Thickness thick (two clicks, the mouse not moved)
def hollowed():
    pts = corners(bpy.data.objects["B"])
    thick = bpy.context.scene.hl_blockout.wall_thickness
    print("EDIT      after hollow:", len(pts), "corners")
    check(len(pts) == 48 and has(pts, 200 + thick, thick, thick), f"H: six walls, {thick:g} thick")


steps += key("H") + move(232, 32, 64) + [lambda: check(op().hot is not None, "H: the shape under the mouse lights up")]
steps += click(232, 32, 64) + [lambda: None, lambda: ev("LEFTMOUSE", "PRESS", *spot(232, 32, 64)),
                               lambda: ev("LEFTMOUSE", "RELEASE", *spot(232, 32, 64)), hollowed]
# ---- D: B copied 256 along x, two more in between (the wheel twice)
def wheel(up):
    return [lambda: ev("WHEELUPMOUSE" if up else "WHEELDOWNMOUSE", "PRESS", *spot(488, 32, 64))]


def copied():
    made = sorted((o for o in bpy.data.objects if o.name.startswith("B.")), key=lambda o: o.matrix_world.translation.x)
    xs = [round(o.matrix_world.translation.x * upm(), 2) for o in made]
    print("EDIT      copies at", xs)
    check(len(made) == 3 and all(abs(x - w) < 0.05 for x, w in zip(xs, (256 / 3, 512 / 3, 256))),
          "D: a copy where it was placed and two evenly in between")
    check(all(blockgrid.is_blockout(o) and o.data is not bpy.data.objects["B"].data for o in made),
          "D: the copies are blockout objects with their own mesh")


steps += key("D") + click(232, 32, 64) + move(360, 32, 64) + move(488, 32, 64)
steps += [lambda: check(abs(op().amount - 256) < 1e-3, f"D: the copy follows the mouse on the grid ({op().amount:g})")]
steps += wheel(True) + wheel(True) + wheel(True) + wheel(False)
steps += [lambda: check(op().copies == 2 and len(op().plan) == 3, f"D: the wheel sets the copies in between ({op().copies})")]
steps += [lambda: ev("LEFTMOUSE", "PRESS", *spot(488, 32, 64)), lambda: ev("LEFTMOUSE", "RELEASE", *spot(488, 32, 64)), copied]

# ---- E: the top of A's far half (x 64..128) pulled up 32 as a new brush
def extruded():
    pts = A()
    high = [q for q in pts if abs(q.z - 128) < 0.05]
    print("EDIT      after the extrude:", len(pts), "corners,", len(high), "at 128")
    check(len(pts) == 26 and len(high) == 4 and all(q.x > 63.9 for q in high), "E: a new brush on that face, 32 tall")


steps += key("E") + click(96, 32, 96) + move(96, 32, 112) + move(96, 32, 128)
steps += [lambda: check(abs(op().amount - 32) < 1e-3 and op().plan is not None, f"E: it follows the mouse on the grid ({op().amount:g})")]
steps += [lambda: ev("LEFTMOUSE", "PRESS", *spot(96, 32, 128)), lambda: ev("LEFTMOUSE", "RELEASE", *spot(96, 32, 128)), extruded]

# ---- M then 1: a corner of the first copy of B... of a new block C, moved 16 along its top; M then 2: an edge
def corner_moved():
    pts = corners(bpy.data.objects["C"])
    check(has(pts, -184, -200, 64) and not has(pts, -200, -200, 64), "M 1: the corner went to the grid point under the mouse")
    check(len(pts) == 8, f"M 1: still one brush of 8 corners ({len(pts)})")


def edge_moved():
    pts = corners(bpy.data.objects["C"])
    print("EDIT      C:", sorted((round(q.x, 1), round(q.y, 1), round(q.z, 1)) for q in pts))
    check(has(pts, -152, -200, 64) and has(pts, -152, -136, 64) and not has(pts, -136, -136, 64),
          "M 2: the edge moved 16 in on the grid")


def make_c():
    n, u, v = frame_for(Vector((0, 0, 1)))
    add_shape(bpy.context, Drawn("BLOCK", n, u, v, 0.0, -200, -200, -136, -136, 64, upm())).name = "C"
    bpy.context.view_layer.update()


steps += [make_c, lambda: None] + key("M") + key("ONE")
steps += [lambda: check(op().tool == "MOVE" and op().sub == "CORNER", "M then 1: corners")]
steps += move(-197, -197, 64) + [lambda: check(op().hot is not None, f"M 1: the corner near the mouse lights up ({op().edit_text})")]
steps += click(-197, -197, 64) + move(-190, -200, 64) + move(-184, -200, 64)
steps += [lambda: check(op().plan is not None, f"M 1: it shows before the click ({op().edit_text})")]
steps += [lambda: ev("LEFTMOUSE", "PRESS", *spot(-184, -200, 64)), lambda: ev("LEFTMOUSE", "RELEASE", *spot(-184, -200, 64)), corner_moved]
steps += key("M") + key("TWO") + move(-139, -168, 64) + [lambda: check(op().hot is not None and op().sub == "EDGE", f"M 2: the edge near the mouse lights up ({op().edit_text})")]
steps += click(-139, -168, 64) + move(-147, -168, 64) + move(-155, -168, 64)
steps += [lambda: check(op().plan is not None, f"M 2: it shows before the click ({op().edit_text})")]
steps += [lambda: ev("LEFTMOUSE", "PRESS", *spot(-155, -168, 64)), lambda: ev("LEFTMOUSE", "RELEASE", *spot(-155, -168, 64)), edge_moved]
steps += key("H") + key("ESC") + [lambda: check(op() is not None and op().tool == "DRAW", "Esc in a changing tool goes back to drawing"),
                     lambda: check(drawbrush._draw["error"] is None, f"the overlay draws with no error ({drawbrush._draw['error']})")]


# ---- Shift+right click hides the brush under the mouse, Alt+right click shows all, Ctrl+right click deletes it
TOPB = (96, 32, 128)           # (on the brush extruded from A)


def rmb(**mods):
    return [lambda: ev("RIGHTMOUSE", "PRESS", *spot(*TOPB), **mods), lambda: ev("RIGHTMOUSE", "RELEASE", *spot(*TOPB), **mods)]


def hidden():
    gone = [o for o in bpy.data.objects if o.get("hl_hidden_brush") is not None]
    check(len(gone) == 1 and not gone[0].visible_get() and len(gone[0].data.vertices) == 8 and len(A()) == 18,
          f"Shift+right click: that brush is an object of its own, hidden; the rest stay ({len(gone)}, {len(A())} corners)")
    check(op() is not None and op().tool == "DRAW", "the tool is still on")


def through():
    z = op().marker.z * upm() if op().marker is not None else None
    check(z is not None and z < 127, f"the mouse goes through a hidden brush to what is behind it (it lands at height {z})")


def shown():
    gone = [o for o in bpy.data.objects if o.get("hl_hidden_brush") is not None or o.name.endswith(".hidden")]
    check(not gone and len(A()) == 26 and bpy.data.objects["A"].visible_get(),
          f"Alt+right click: the brush is shown again, back in its object ({len(A())} corners)")


def deleted():
    pts = A()
    check(len(pts) == 18 and max(q.z for q in pts) < 96.05, f"Ctrl+right click: that brush is gone, the others stay ({len(pts)} corners)")
    check(op() is not None, "the tool is still on")


steps += move(*TOPB) + rmb(shift=True) + [hidden] + move(95, 31, 128) + move(*TOPB) + [through]
steps += rmb(alt=True) + [shown] + move(95, 31, 128) + move(*TOPB) + rmb(ctrl=True) + [deleted]


def finish():
    check(op() is not None, "the tool is still on at the end")
    print("EDIT", "FAILED: " + "; ".join(fails) if fails else "OK")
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
        print("EDIT FAILED:", fails)
        sys.stdout.flush()
        os._exit(1)
    state["i"] += 1
    return 0.15 if state["i"] < len(steps) else None


bpy.app.timers.register(run, first_interval=2.0)
