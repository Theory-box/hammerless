"""The blockout tool's cutter mode: a tap of Ctrl, shapes drawn are cutters that stay, the wall is cut again
when a cutter is moved or deleted or the wall is changed. Driven with simulated mouse and keys.

    blender --factory-startup --enable-event-simulate --python tests/blender/check_blockout_cut.py

Prints CUT lines and quits Blender; exit 1 on a failure.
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
from hammerless.blender import blockcut, blockgrid, drawbrush
from hammerless.blender.drawbrush import Drawn, add_shape, frame_for

PNG = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv and len(sys.argv) > sys.argv.index("--") + 1 else ""
fails = []
steps = []
state = {"i": 0, "seen": set()}


def check(ok, what):
    print("CUT", "ok  " if ok else "FAIL", what)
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
WALL = 256 * 16 * 128
HOLE = 64 * 64 * 16


def wall():
    return bpy.data.objects["Wall"]


def cutter():
    got = [o for o in bpy.data.objects if blockgrid.is_cutter(o)]
    return got[0] if len(got) == 1 else None


def xs(obj):
    return sorted({round(q.x, 1) for q in corners(obj)})


def tap():
    return [lambda: ev("LEFT_CTRL", "PRESS", 0.5, 0.5), lambda: ev("LEFT_CTRL", "RELEASE", 0.5, 0.5)]


def press(x, y, z):
    return [lambda: ev("LEFTMOUSE", "PRESS", *spot(x, y, z)), lambda: ev("LEFTMOUSE", "RELEASE", *spot(x, y, z))]


# ---- a tap of Ctrl: cutter mode. A block drawn on the wall's face, 64 x 64, through the wall
def drawn():
    c = cutter()
    check(c is not None and c.display_type == "WIRE" and not blockgrid.is_blockout(c) and c.visible_get(),
          "the shape is a cutter, a wireframe, shown in cutter mode")
    if c is None:
        return
    print("CUT       cutter x", xs(c), "wall", len(wall().data.vertices), "corners, volume", round(volume(wall())))
    check(xs(c) == [-32.0, 32.0], "it is where it was drawn")
    check(abs(volume(wall()) - (WALL - HOLE)) < 2.0, f"the wall has the hole ({volume(wall()):.0f}, {WALL - HOLE})")
    src = blockcut.source(wall())
    check(src is not None and len(src.vertices) == 8 and src.users == 1, "the wall keeps its shape before the cutters")
    check(abs(volume(c) - HOLE) < 2.0, "the cutter itself is whole")


steps += tap() + [lambda: check(op().sticky == "CARVE" and op().mode == "CARVE", "a tap of Ctrl: cutter mode")]
steps += click(-32, 200, 32) + click(32, 200, 32) + click(32, 200, 96) + stage("HEIGHT", "its depth is next")
steps += move(0, 208, 64) + move(0, 216, 64) + [lambda: check(abs(op().h + 16) < 1e-3, f"into the wall ({op().h:g})")]
steps += press(0, 216, 64) + [drawn]

# ---- M then 4 in cutter mode: the whole cutter moved 64 along the wall; the hole follows
def moved():
    c = cutter()
    print("CUT       after the move: cutter x", xs(c), "wall x", xs(wall()))
    check(xs(c) == [32.0, 96.0], "M 4: the cutter moved 64 along the wall")
    check(abs(volume(wall()) - (WALL - HOLE)) < 2.0 and 96.0 in xs(wall()) and -32.0 not in xs(wall()),
          "the hole went with it, the old one is closed")


steps += key("M") + key("FOUR") + [lambda: check(op().tool == "MOVE" and op().sub == "BRUSH", "M then 4: a whole brush")]
steps += move(8, 200, 64) + move(0, 200, 64)
steps += [lambda: check(op().hot is not None and blockgrid.is_cutter(op().hot["obj"]), "in cutter mode the tools see the cutter, not the wall")]
steps += press(0, 200, 64) + move(32, 200, 64) + move(64, 200, 64)
steps += [lambda: check(op().plan is not None, f"it shows before the click ({op().edit_text})")]
steps += press(64, 200, 64) + [moved]

# ---- back to normal: the wall's top moved up 32. Its uncut shape is what changes, the hole stays
def raised():
    src = blockcut.source(wall())
    top = max(q.z for q in corners(wall()))
    print("CUT       after raising the wall: top", round(top, 1), "volume", round(volume(wall())))
    check(abs(top - 160) < 0.05 and src is not None and len(src.vertices) == 8, "M: the wall's own side moved (its uncut shape)")
    check(abs(volume(wall()) - (256 * 16 * 160 - HOLE)) < 2.0, "the hole is still there")


steps += tap() + [lambda: check(op().sticky == "ADD", "a tap again: back to normal")]
steps += [lambda: check(not cutter().visible_get(), "in normal mode the cutter is not shown, only its hole")]
steps += key("THREE") + move(-96, 208, 128) + move(-100, 208, 128)
steps += [lambda: check(op().hot is not None and op().hot["obj"].name == "Wall", "in normal mode the tools see the wall")]
steps += press(-100, 208, 128) + move(-100, 208, 144) + move(-100, 208, 160) + press(-100, 208, 160) + [raised]

# ---- held Ctrl with a click is not a tap; Ctrl+right click in cutter mode deletes the cutter: the wall is whole
def whole():
    check(cutter() is None, "Ctrl+right click in cutter mode deletes the cutter")
    check(blockcut.source(wall()) is None and len(wall().data.vertices) == 8, "the wall is whole again")
    check(abs(volume(wall()) - 256 * 16 * 160) < 2.0, f"all of it ({volume(wall()):.0f})")


steps += tap() + [lambda: check(cutter().visible_get(), "in cutter mode it shows again"),
                  lambda: ev("MOUSEMOVE", "NOTHING", *spot(64, 200, 64)),
                  lambda: ev("LEFT_CTRL", "PRESS", *spot(64, 200, 64)),
                  lambda: ev("RIGHTMOUSE", "PRESS", *spot(64, 200, 64), ctrl=True),
                  lambda: ev("RIGHTMOUSE", "RELEASE", *spot(64, 200, 64), ctrl=True),
                  lambda: ev("LEFT_CTRL", "RELEASE", *spot(64, 200, 64)),
                  lambda: check(op().sticky == "CARVE", "Ctrl held for a click is not a tap"), whole]

# ---- a doorway cutter (not on the keys for now). It shows on the wall under the mouse; one click puts a door-sized hole through
DOOR = 56 * 104 * 16


def door():
    c = cutter()
    check(c is not None, "the doorway is a cutter")
    if c is None:
        return
    pts = corners(c)
    print("CUT       door x", xs(c), "z", round(min(q.z for q in pts), 1), round(max(q.z for q in pts), 1),
          "y", round(min(q.y for q in pts), 1), round(max(q.y for q in pts), 1))
    check(xs(c) == [-28.0, 28.0] and abs(min(q.z for q in pts)) < 0.05 and abs(max(q.z for q in pts) - 104) < 0.05,
          "a door's size, on the wall's bottom, where the mouse was along it")
    check(abs(min(q.y for q in pts) - 200) < 0.05 and abs(max(q.y for q in pts) - 216) < 0.05, "through the wall")
    check(abs(volume(wall()) - (256 * 16 * 160 - DOOR)) < 2.0, f"the wall has the doorway ({volume(wall()):.0f})")


def applied():
    n = blockcut.apply(bpy.context, upm())
    check(n == 1 and cutter() is None and blockcut.source(wall()) is None, "Apply Cutters: the cutter is gone")
    check(abs(volume(wall()) - (256 * 16 * 160 - DOOR)) < 2.0, "and the doorway stays for good")


def doorway():                 # (off the keys for now: picked here as the tool would)
    op().shape = "DOORWAY"


steps += key("ESC") + key("THREE") + [lambda: check(op().shape == "ARCH", f"3 in cutter mode is the arch ({op().shape})"), doorway]
steps += move(8, 200, 64) + move(0, 200, 64) + [lambda: check(op().preset is not None, "it shows on the wall under the mouse")]
steps += press(0, 200, 64) + [door, applied]
steps += tap() + [lambda: check(op().shape == "BLOCK", "back in normal mode a doorway is not a shape: Block")]


def finish():
    check(op() is not None, "the tool is still on at the end")
    print("CUT", "FAILED: " + "; ".join(fails) if fails else "OK")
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
        print("CUT FAILED:", fails)
        sys.stdout.flush()
        os._exit(1)
    state["i"] += 1
    return 0.15 if state["i"] < len(steps) else None


bpy.app.timers.register(run, first_interval=2.0)
