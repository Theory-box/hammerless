"""The blockout draw tool driven like a person would: simulated mouse and keys in a Blender window.

    blender --factory-startup --enable-event-simulate --python tests/blender/check_blockout_tool.py [-- <png>]

Starts the tool, draws a block (drag, move, click), picks stairs with a number key and draws them, picks the
doorway with Tab-free keys, carves a block out of the first block with C, leaves with Esc. Checks what was made
after each step and that the tool stayed on in between. With a path after --, saves a picture of the window.
Prints TOOL lines and quits Blender; exit 1 on a failure.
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

PNG = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv and len(sys.argv) > sys.argv.index("--") + 1 else ""
fails = []
steps = []
state = {"i": 0}


def check(ok, what):
    print("TOOL", "ok  " if ok else "FAIL", what)
    if not ok:
        fails.append(what)


def view():
    win = bpy.context.window_manager.windows[0]
    area = next(a for a in win.screen.areas if a.type == "VIEW_3D")
    region = next(r for r in area.regions if r.type == "WINDOW")
    return win, area, region


def at(fx, fy):
    """Window coordinates of a spot in the 3D view (fractions of its size)."""
    _win, _area, region = view()
    return int(region.x + region.width * fx), int(region.y + region.height * fy)


def ev(kind, value, fx=None, fy=None, **mods):
    win = view()[0]
    if fx is None:
        win.event_simulate(kind, value, **mods)
    else:
        x, y = at(fx, fy)
        win.event_simulate(kind, value, x=x, y=y, **mods)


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
    with bpy.context.temp_override(window=win, area=area, region=region):
        r = bpy.ops.hammerless.draw_brush("INVOKE_DEFAULT", shape="BLOCK", mode="ADD")
    check(r == {"RUNNING_MODAL"} and tool_on(), "the tool starts and stays on")


def drag(x0, y0, x1, y1, hx, hy):
    """Events for one shape: press at 0, drag to 1, release, move to h (the height), click."""
    return [lambda: ev("MOUSEMOVE", "NOTHING", x0, y0), lambda: ev("LEFTMOUSE", "PRESS", x0, y0),
            lambda: ev("MOUSEMOVE", "NOTHING", (x0 + x1) / 2, (y0 + y1) / 2), lambda: ev("MOUSEMOVE", "NOTHING", x1, y1),
            lambda: ev("LEFTMOUSE", "RELEASE", x1, y1), lambda: ev("LEFTMOUSE", "PRESS", x1, y1), lambda: ev("LEFTMOUSE", "RELEASE", x1, y1), lambda: ev("MOUSEMOVE", "NOTHING", hx, hy),
            lambda: ev("LEFTMOUSE", "PRESS", hx, hy), lambda: ev("LEFTMOUSE", "RELEASE", hx, hy)]


def after_block():
    m = meshes()
    check(len(m) == 1 and parts(m[0]) == 1, f"a block was drawn ({len(m)} object(s))")
    check(tool_on(), "the tool is still on after a shape")
    state["block"] = m[0].name if m else ""
    upm = bpy.context.scene.hammerless.units_per_meter
    if m:
        dims = [round(c * upm, 2) for c in m[0].dimensions]
        print("TOOL      block size (units):", dims)
        check(all(abs(d / 8 - round(d / 8)) < 1e-3 and d > 0 for d in dims), "its sizes are on the 8-unit grid")


def after_stairs():
    m = [o for o in meshes() if o.name.startswith("Stairs")]
    check(len(m) == 1 and parts(m[0]) > 1, f"stairs were drawn with a number key ({parts(m[0]) if m else 0} steps)")
    check(drawbrush._draw["op"].shape == "STAIRS", "the tool shows Stairs")


def after_doorway():
    m = [o for o in meshes() if o.name.startswith("Doorway")]
    check(len(m) == 1 and parts(m[0]) in (2, 3), f"a doorway was drawn ({parts(m[0]) if m else 0} brushes)")


def after_carve():
    block = bpy.data.objects.get(state["block"])
    check(block is not None and parts(block) > 1, f"C carved a shape out of the block ({parts(block) if block else 0} pieces)")
    check(len(meshes()) == 3, "carving added no object")


def after_drop():
    check(len(meshes()) == 3 and tool_on(), "right mouse dropped the shape being drawn, the tool stayed on")


def finish():
    check(not tool_on(), "Esc leaves the tool")
    if PNG:
        win, area, region = view()
        with bpy.context.temp_override(window=win, area=area, region=region):
            bpy.ops.screen.screenshot(filepath=PNG)
    print("TOOL", "FAILED: " + "; ".join(fails) if fails else "OK")
    sys.stdout.flush()
    os._exit(1 if fails else 0)


steps += [lambda: ev("MOUSEMOVE", "NOTHING", 0.1, 0.9), lambda: ev("ESC", "PRESS", 0.1, 0.9),
          lambda: ev("ESC", "RELEASE", 0.1, 0.9), setup]      # (the splash screen goes first)


def spot(x, y, z=0.0):
    """Where a point (game units) is in the 3D view, as fractions of it."""
    from bpy_extras import view3d_utils
    from mathutils import Vector
    _win, area, region = view()
    upm = bpy.context.scene.hammerless.units_per_meter
    xy = view3d_utils.location_3d_to_region_2d(region, area.spaces.active.region_3d, Vector((x, y, z)) / upm)
    return xy.x / region.width, xy.y / region.height


def first_block():
    """A 128 x 128 x 96 block in the middle of the ground (the same size whatever the window's)."""
    g = lambda kind, value, *p: (lambda: ev(kind, value, *spot(*p)))
    return [g("MOUSEMOVE", "NOTHING", -64, -64), g("LEFTMOUSE", "PRESS", -64, -64),
            g("MOUSEMOVE", "NOTHING", 0, 0), g("MOUSEMOVE", "NOTHING", 64, 64), g("LEFTMOUSE", "RELEASE", 64, 64), g("LEFTMOUSE", "PRESS", 64, 64), g("LEFTMOUSE", "RELEASE", 64, 64),
            g("MOUSEMOVE", "NOTHING", 0, 0, 96), g("LEFTMOUSE", "PRESS", 0, 0, 96),
            g("LEFTMOUSE", "RELEASE", 0, 0, 96)]


steps += first_block() + [after_block]


def sidebar_spot():
    """Window coordinates of an empty spot low in the sidebar (which lies over the 3D view)."""
    _win, area, _region = view()
    area.spaces.active.show_region_ui = True
    ui = next(r for r in area.regions if r.type == "UI")
    return ui.x + ui.width // 2, ui.y + 12


def click_sidebar(value):
    def go():
        x, y = sidebar_spot()
        view()[0].event_simulate("LEFTMOUSE", value, x=x, y=y)
    return go


def after_sidebar():
    op = drawbrush._draw["op"]
    check(op is not None and op.stage == "HOVER" and len(meshes()) == 1,
          "a click on the sidebar over the view starts no shape")


steps += [lambda: sidebar_spot(), lambda: view()[0].event_simulate("MOUSEMOVE", "NOTHING", x=sidebar_spot()[0], y=sidebar_spot()[1]),
          click_sidebar("PRESS"), after_sidebar, click_sidebar("RELEASE")]      # (checked while it is held)
steps += [lambda: ev("SEVEN", "PRESS", 0.5, 0.5), lambda: ev("SEVEN", "RELEASE", 0.5, 0.5)]
steps += drag(0.25, 0.42, 0.38, 0.38, 0.38, 0.55) + [after_stairs]
steps += [lambda: ev("THREE", "PRESS", 0.5, 0.5), lambda: ev("THREE", "RELEASE", 0.5, 0.5)]
steps += drag(0.60, 0.30, 0.82, 0.30, 0.82, 0.62) + [after_doorway]
steps += [lambda: ev("ONE", "PRESS", 0.5, 0.5), lambda: ev("ONE", "RELEASE", 0.5, 0.5), lambda: ev("C", "PRESS", 0.5, 0.5), lambda: ev("C", "RELEASE", 0.5, 0.5)]


def on_block_top(dx, dy, dz=0.0):
    """Where a spot on the block's top (fractions across it; dz units above or below) is in the 3D view."""
    from bpy_extras import view3d_utils
    from mathutils import Vector
    _win, area, region = view()
    block = bpy.data.objects[state["block"]]
    cs = [block.matrix_world @ Vector(c) for c in block.bound_box]
    lo = Vector([min(c[i] for c in cs) for i in range(3)])
    hi = Vector([max(c[i] for c in cs) for i in range(3)])
    upm = bpy.context.scene.hammerless.units_per_meter
    p = Vector((lo.x + (hi.x - lo.x) * dx, lo.y + (hi.y - lo.y) * dy, hi.z + dz / upm))
    xy = view3d_utils.location_3d_to_region_2d(region, area.spaces.active.region_3d, p)
    return xy.x / region.width, xy.y / region.height


def carve_events():
    """A hole in the middle of the block's top, 32 units down."""
    def at_top(kind, value, dx, dy, dz=0.0):
        return lambda: ev(kind, value, *on_block_top(dx, dy, dz))
    return [at_top("MOUSEMOVE", "NOTHING", 0.3, 0.3), at_top("LEFTMOUSE", "PRESS", 0.3, 0.3),
            at_top("MOUSEMOVE", "NOTHING", 0.5, 0.5), at_top("MOUSEMOVE", "NOTHING", 0.7, 0.7),
            at_top("LEFTMOUSE", "RELEASE", 0.7, 0.7), at_top("LEFTMOUSE", "PRESS", 0.7, 0.7), at_top("LEFTMOUSE", "RELEASE", 0.7, 0.7), at_top("MOUSEMOVE", "NOTHING", 0.5, 0.5, -40.0),
            at_top("LEFTMOUSE", "PRESS", 0.5, 0.5, -40.0), at_top("LEFTMOUSE", "RELEASE", 0.5, 0.5, -40.0)]


steps += carve_events() + [after_carve]
steps += [lambda: ev("C", "PRESS", 0.5, 0.5), lambda: ev("C", "RELEASE", 0.5, 0.5),
          lambda: ev("MOUSEMOVE", "NOTHING", 0.3, 0.7), lambda: ev("LEFTMOUSE", "PRESS", 0.3, 0.7),
          lambda: ev("MOUSEMOVE", "NOTHING", 0.4, 0.75), lambda: ev("RIGHTMOUSE", "PRESS", 0.4, 0.75),
          lambda: ev("RIGHTMOUSE", "RELEASE", 0.4, 0.75), lambda: ev("LEFTMOUSE", "RELEASE", 0.4, 0.75), after_drop]


def press_again():
    """A shape button pressed while the tool is on: the running tool takes the shape, no second tool starts."""
    win, area, region = view()
    first = drawbrush._draw["op"]
    with bpy.context.temp_override(window=win, area=area, region=region):
        r = bpy.ops.hammerless.draw_brush("INVOKE_DEFAULT", shape="RAMP", mode="ADD")
    check(r == {"CANCELLED"} and drawbrush._draw["op"] is first and first.shape == "RAMP",
          "a shape button while the tool is on changes its shape (no second tool)")


def ground(x, y):
    """Where a spot on the ground (game units) is in the 3D view, as fractions."""
    from bpy_extras import view3d_utils
    from mathutils import Vector
    _win, area, region = view()
    upm = bpy.context.scene.hammerless.units_per_meter
    xy = view3d_utils.location_3d_to_region_2d(region, area.spaces.active.region_3d, Vector((x / upm, y / upm, 0)))
    return xy.x / region.width, xy.y / region.height


def line_then_block():
    """A wall drawn as a straight line, switched to a block before the click: nothing with no size is placed."""
    g = lambda kind, value, x, y: (lambda: ev(kind, value, *ground(x, y)))
    return ([lambda: ev("TWO", "PRESS", 0.5, 0.5), lambda: ev("TWO", "RELEASE", 0.5, 0.5),
             g("MOUSEMOVE", "NOTHING", -320, -400), g("LEFTMOUSE", "PRESS", -320, -400),
             g("MOUSEMOVE", "NOTHING", -256, -400), g("MOUSEMOVE", "NOTHING", -192, -400),
             g("LEFTMOUSE", "RELEASE", -192, -400), g("LEFTMOUSE", "PRESS", -192, -400), g("LEFTMOUSE", "RELEASE", -192, -400),
             lambda: state.__setitem__("line", (drawbrush._draw["op"].stage, drawbrush._draw["op"].a0,
                                                drawbrush._draw["op"].b0, drawbrush._draw["op"].a1,
                                                drawbrush._draw["op"].b1)),
             lambda: ev("ONE", "PRESS", 0.5, 0.5), lambda: ev("ONE", "RELEASE", 0.5, 0.5),
             g("LEFTMOUSE", "PRESS", -192, -400), g("LEFTMOUSE", "RELEASE", -192, -400)])


def after_line():
    stage, a0, b0, a1, b1 = state["line"]
    straight = a0 == a1 or b0 == b1
    print("TOOL      wall drawn from", (a0, b0), "to", (a1, b1), "stage", stage)
    check(stage == "HEIGHT" and straight, "the wall was drawn as a straight line")
    check(len(meshes()) == 3 and tool_on(), "a line switched to a block places nothing and the tool stays on")


steps += [press_again] + line_then_block() + [after_line]
steps += [lambda: ev("ESC", "PRESS", 0.5, 0.5), lambda: ev("ESC", "RELEASE", 0.5, 0.5), finish]


def run():
    try:
        steps[state["i"]]()
    except Exception as ex:
        import traceback
        traceback.print_exc()
        fails.append(f"raised {ex!r}")
        print("TOOL FAILED:", fails)
        sys.stdout.flush()
        os._exit(1)
    state["i"] += 1
    return 0.15 if state["i"] < len(steps) else None


bpy.app.timers.register(run, first_interval=2.0)
