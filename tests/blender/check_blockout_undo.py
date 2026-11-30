"""Undo and redo with the blockout draw tool, driven with simulated mouse and keys in a Blender window.

    blender --factory-startup --enable-event-simulate --python tests/blender/check_blockout_undo.py

While the tool is on: Ctrl+Z takes back the last shape (or the last carve) and the tool stays on, Ctrl+Shift+Z
brings it back, Ctrl+Z while a shape is being drawn drops that shape only. After the tool is left: each Ctrl+Z
takes back one shape (none of them does nothing). With Keep Drawing off: one Ctrl+Z takes back the shape.
Prints UNDO lines and quits Blender; exit 1 on a failure.
"""
import os
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import hammerless

hammerless.register()
from hammerless.blender import drawbrush
from hammerless.blender.extract import _loose_parts

fails = []
steps = []
state = {"i": 0}


def check(ok, what):
    print("UNDO", "ok  " if ok else "FAIL", what)
    if not ok:
        fails.append(what)


def view():
    win = bpy.context.window_manager.windows[0]
    area = next(a for a in win.screen.areas if a.type == "VIEW_3D")
    region = next(r for r in area.regions if r.type == "WINDOW")
    return win, area, region


def ev(kind, value, fx, fy, **mods):
    win, _area, region = view()
    win.event_simulate(kind, value, x=int(region.x + region.width * fx), y=int(region.y + region.height * fy), **mods)


def key(kind, **mods):
    return [lambda: ev(kind, "PRESS", 0.5, 0.5, **mods), lambda: ev(kind, "RELEASE", 0.5, 0.5, **mods)]


def parts(obj):
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    n = len(_loose_parts(bm))
    bm.free()
    return n


def tool_on():
    return drawbrush._draw["op"] is not None


def meshes():
    return [o for o in bpy.data.objects if o.type == "MESH"]


def start(shape="BLOCK", mode="ADD"):
    def go():
        win, area, region = view()
        with bpy.context.temp_override(window=win, area=area, region=region):
            bpy.ops.hammerless.draw_brush("INVOKE_DEFAULT", shape=shape, mode=mode)
    return go


def setup():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    win, area, region = view()
    rv3d = area.spaces.active.region_3d
    rv3d.view_perspective = "PERSP"
    from mathutils import Euler, Vector
    rv3d.view_location = Vector((0, 0, 0))
    rv3d.view_rotation = Euler((1.0, 0.0, 0.6)).to_quaternion()
    rv3d.view_distance = 22.0
    area.spaces.active.clip_end = 1000
    area.spaces.active.show_region_ui = True
    bpy.context.scene.hl_blockout.keep_drawing = True
    with bpy.context.temp_override(window=win, area=area, region=region):
        bpy.ops.ed.undo_push(message="empty scene")
    start()()
    check(tool_on(), "the tool starts")


def spot(x, y, z=0.0):
    """Where a point (game units) is in the 3D view, as fractions of it."""
    from bpy_extras import view3d_utils
    from mathutils import Vector
    _win, area, region = view()
    upm = bpy.context.scene.hammerless.units_per_meter
    xy = view3d_utils.location_3d_to_region_2d(region, area.spaces.active.region_3d, Vector((x, y, z)) / upm)
    return xy.x / region.width, xy.y / region.height


def drag(x, y, size=128, h=96):
    """Events for a block on the ground: its corner at (x, y), size square, h tall (game units)."""
    g = lambda kind, value, *p: (lambda: ev(kind, value, *spot(*p)))
    return [g("MOUSEMOVE", "NOTHING", x, y), g("LEFTMOUSE", "PRESS", x, y),
            g("MOUSEMOVE", "NOTHING", x + size / 2, y + size / 2), g("MOUSEMOVE", "NOTHING", x + size, y + size),
            g("LEFTMOUSE", "RELEASE", x + size, y + size), g("LEFTMOUSE", "PRESS", x + size, y + size), g("LEFTMOUSE", "RELEASE", x + size, y + size),
            g("MOUSEMOVE", "NOTHING", x + size / 2, y + size / 2, h),
            g("LEFTMOUSE", "PRESS", x + size / 2, y + size / 2, h),
            g("LEFTMOUSE", "RELEASE", x + size / 2, y + size / 2, h)]


def on_block_top(dx, dy, dz=0.0):
    from bpy_extras import view3d_utils
    from mathutils import Vector
    _win, area, region = view()
    block = meshes()[0]
    bpy.context.view_layer.update()
    cs = [block.matrix_world @ v.co for v in block.data.vertices]
    lo = Vector([min(c[i] for c in cs) for i in range(3)])
    hi = Vector([max(c[i] for c in cs) for i in range(3)])
    upm = bpy.context.scene.hammerless.units_per_meter
    p = Vector((lo.x + (hi.x - lo.x) * dx, lo.y + (hi.y - lo.y) * dy, hi.z + dz / upm))
    xy = view3d_utils.location_3d_to_region_2d(region, area.spaces.active.region_3d, p)
    return xy.x / region.width, xy.y / region.height


def carve():
    def at_top(kind, value, dx, dy, dz=0.0):
        return lambda: ev(kind, value, *on_block_top(dx, dy, dz))
    return [at_top("MOUSEMOVE", "NOTHING", 0.3, 0.3), at_top("LEFTMOUSE", "PRESS", 0.3, 0.3),
            at_top("MOUSEMOVE", "NOTHING", 0.5, 0.5), at_top("MOUSEMOVE", "NOTHING", 0.7, 0.7),
            at_top("LEFTMOUSE", "RELEASE", 0.7, 0.7), at_top("LEFTMOUSE", "PRESS", 0.7, 0.7), at_top("LEFTMOUSE", "RELEASE", 0.7, 0.7), at_top("MOUSEMOVE", "NOTHING", 0.5, 0.5, -40.0),
            at_top("LEFTMOUSE", "PRESS", 0.5, 0.5, -40.0), at_top("LEFTMOUSE", "RELEASE", 0.5, 0.5, -40.0)]


def count(n, what, on=True):
    def go():
        got = len(meshes())
        check(got == n, f"{what} ({got} object(s), want {n})")
        check(tool_on() == on, f"   the tool is {'still on' if on else 'off'}")
    return go


def block_parts(more, what):
    def go():
        m = meshes()
        n = parts(m[0]) if m else 0
        check(len(m) == 1 and ((n > 1) if more else (n == 1)), f"{what} ({n} piece(s))")
        check(tool_on(), "   the tool is still on")
    return go


BLOCK1 = (-64, -64)
BLOCK2 = (-320, -64)
BLOCK3 = (192, -64)

steps += [lambda: ev("MOUSEMOVE", "NOTHING", 0.1, 0.9)] + key("ESC") + [setup]
# ---- in the tool
steps += drag(*BLOCK1) + [count(1, "a block is drawn")]
steps += key("C") + carve() + [block_parts(True, "a hole is carved in it")]
steps += key("Z", ctrl=True) + [block_parts(False, "Ctrl+Z in the tool takes the carve back")]
steps += key("Z", ctrl=True, shift=True) + [block_parts(True, "Ctrl+Shift+Z in the tool carves it again")]
steps += key("Z", ctrl=True) + key("C")
steps += drag(*BLOCK2) + [count(2, "a second block is drawn")]
steps += key("Z", ctrl=True) + [count(1, "Ctrl+Z in the tool takes the last shape back")]
steps += key("Z", ctrl=True) + [count(0, "Ctrl+Z again takes the first one back")]
steps += key("Z", ctrl=True, shift=True) + [count(1, "Ctrl+Shift+Z brings the first back")]
steps += key("Z", ctrl=True, shift=True) + [count(2, "Ctrl+Shift+Z again brings the second back")]
# (a shape being drawn: Ctrl+Z drops it, what was placed stays)
steps += drag(*BLOCK3)[:5] + key("Z", ctrl=True)
steps += [count(2, "Ctrl+Z while drawing drops that shape only"),
          lambda: check(drawbrush._draw["op"].stage == "HOVER", "   and the tool waits for a new shape")]
steps += drag(*BLOCK3) + [count(3, "a shape drawn after undoing and redoing")]
# ---- after the tool
steps += key("ESC") + [count(3, "Esc leaves the tool", on=False)]
steps += key("Z", ctrl=True) + [count(2, "after the tool, the first Ctrl+Z takes a shape back", on=False)]
steps += key("Z", ctrl=True) + [count(1, "the next takes another", on=False)]
steps += key("Z", ctrl=True, shift=True) + [count(2, "Ctrl+Shift+Z brings it back", on=False)]
# ---- Keep Drawing off: the tool leaves after one shape
steps += [lambda: setattr(bpy.context.scene.hl_blockout, "keep_drawing", False), start()]
steps += drag(*BLOCK3) + [count(3, "Keep Drawing off: a shape is drawn and the tool leaves", on=False)]
steps += key("Z", ctrl=True) + [count(2, "one Ctrl+Z takes it back", on=False)]
steps += key("Z", ctrl=True, shift=True) + [count(3, "Ctrl+Shift+Z brings it back", on=False)]


def finish():
    print("UNDO", "FAILED: " + "; ".join(fails) if fails else "OK")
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
        print("UNDO FAILED:", fails)
        sys.stdout.flush()
        os._exit(1)
    op = drawbrush._draw["op"]
    if op is not None and os.environ.get("UNDO_DEBUG"):
        print("DBG", state["i"], op.stage, op.mode, op.shape, op.a0, op.b0, op.a1, op.b1, op.h, op.hit_obj)
    state["i"] += 1
    return 0.15 if state["i"] < len(steps) else None


bpy.app.timers.register(run, first_interval=2.0)
