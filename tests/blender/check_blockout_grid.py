"""The blockout tool's picked grid (Alt+click a face), driven with simulated mouse and keys in a Blender window.

    blender --factory-startup --enable-event-simulate --python tests/blender/check_blockout_grid.py

A box turned 30 degrees stands on the ground. Alt+click its top: a block then drawn over empty ground lands at the
top's height, its sides parallel to the turned box's, its corners on the grid counted from the box's corner.
Alt+right click: the tool stays on and the next block is on the ground, square to the world. Ctrl while drawing
snaps the first corner, the footprint and the height to the brush under the mouse; Shift is off the grid. Also: Alt+click its
sloped side draws on that slope's plane. Prints GRID lines and quits Blender; exit 1 on a failure.
"""
import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import hammerless

hammerless.register()
from hammerless.blender import drawbrush

fails = []
steps = []
state = {"i": 0}
TURN = math.radians(30)
ALONG = Vector((math.cos(TURN), math.sin(TURN), 0.0))


def check(ok, what):
    print("GRID", "ok  " if ok else "FAIL", what)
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


def g(kind, value, *p, **mods):
    return lambda: ev(kind, value, *spot(*p), **mods)


def op():
    return drawbrush._draw["op"]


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
    # the turned box: 128 x 64 x 96 units, its top at 96
    me = bpy.data.meshes.new("Turned")
    hx, hy, hz = 64 / upm(), 32 / upm(), 96 / upm()
    vs = [(-hx, -hy, 0), (hx, -hy, 0), (hx, hy, 0), (-hx, hy, 0), (-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)]
    fs = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    me.from_pydata(vs, [], fs)
    me.update()
    box = bpy.data.objects.new("Turned", me)
    box.rotation_euler = (0, 0, TURN)
    bpy.context.scene.collection.objects.link(box)
    bpy.context.view_layer.update()
    with bpy.context.temp_override(window=win, area=area, region=region):
        bpy.ops.hammerless.draw_brush("INVOKE_DEFAULT", shape="BLOCK", mode="ADD")
    check(op() is not None, "the tool starts")


def block(x, y, z, size=64, h=64):
    """Events for a block whose footprint is dragged from (x, y, z) and whose height click is h above it."""
    def held():        # (drawn with clicks: nothing is held, and letting go of the first click sets nothing)
        check(op().stage == "DRAG", "after a click and a move the footprint is still being drawn (no holding)")
    return [g("MOUSEMOVE", "NOTHING", x, y, z), g("LEFTMOUSE", "PRESS", x, y, z), g("LEFTMOUSE", "RELEASE", x, y, z),
            g("MOUSEMOVE", "NOTHING", x + size / 2, y + size / 2, z), g("MOUSEMOVE", "NOTHING", x + size, y + size, z),
            held, g("LEFTMOUSE", "PRESS", x + size, y + size, z),
            g("LEFTMOUSE", "RELEASE", x + size, y + size, z),
            g("MOUSEMOVE", "NOTHING", x + size / 2, y + size / 2, z + h),
            g("LEFTMOUSE", "PRESS", x + size / 2, y + size / 2, z + h),
            g("LEFTMOUSE", "RELEASE", x + size / 2, y + size / 2, z + h)]


def newest():
    made = [o for o in bpy.data.objects if o.type == "MESH" and o.name != "Turned"]
    return max(made, key=lambda o: o.name not in state.get("seen", ())) if made else None


def corners(obj):
    bpy.context.view_layer.update()
    return [(obj.matrix_world @ v.co) * upm() for v in obj.data.vertices]


def remember():
    state["seen"] = {o.name for o in bpy.data.objects}


def after_pick():
    pl = op().plane
    check(pl is not None, "Alt+click picks the face")
    if pl is None:
        return
    check(abs(pl["n"].z - 1) < 1e-6 and abs(pl["d0"] - 96) < 1e-3, f"its plane is the box's top (height {pl['d0']:.2f})")
    check(abs(abs(pl["u"].dot(ALONG)) - 1) < 1e-4, "its grid runs along the box's long edge")
    check(op() is not None and op().stage == "HOVER", "Alt+click starts no shape")


def after_on_grid():
    o = newest()
    check(o is not None, "a block is drawn while the face's grid is on")
    if o is None:
        return
    cs = corners(o)
    zs = sorted({round(c.z, 2) for c in cs})
    print("GRID      heights:", zs)
    check(len(zs) == 2 and abs(zs[0] - 96) < 0.01, "it stands on the top's plane, over empty ground")
    across = Vector((-ALONG.y, ALONG.x, 0.0))
    box = [(bpy.data.objects["Turned"].matrix_world @ v.co) * upm() for v in bpy.data.objects["Turned"].data.vertices]
    oa, ob = box[4].dot(ALONG), box[4].dot(across)
    offs = [((c.dot(ALONG) - oa) / 8, (c.dot(across) - ob) / 8) for c in cs]
    check(all(abs(a - round(a)) < 1e-3 and abs(b - round(b)) < 1e-3 for a, b in offs),
          "its corners are on the grid counted from the box's corner, along the box's edges")
    spans = sorted({round(c.dot(ALONG), 2) for c in cs})
    check(len(spans) == 2, "its sides are parallel to the turned box's")
    remember()


def after_clear():
    check(op() is not None and op().plane is None and op().stage == "HOVER",
          "Alt+right click goes back to normal and the tool stays on")


def after_normal():
    o = newest()
    check(o is not None, "a block is drawn afterwards")
    if o is None:
        return
    cs = corners(o)
    check(abs(min(c.z for c in cs)) < 0.01, "it stands on the ground")
    check(all(abs(c.x / 8 - round(c.x / 8)) < 1e-3 and abs(c.y / 8 - round(c.y / 8)) < 1e-3 for c in cs),
          "its corners are on the world's grid")
    remember()


def side_spot():
    """A point in the middle of the box's long side that faces the view."""
    m = bpy.data.objects["Turned"].matrix_world
    return (m @ Vector((0, -32 / upm(), 48 / upm()))) * upm()


def after_side():
    pl = op().plane
    want = Matrix.Rotation(TURN, 3, "Z") @ Vector((0, -1, 0))
    check(pl is not None and (pl["n"] - want).length < 1e-4, "Alt+click on a side picks that side's plane")
    if pl is not None:
        print("GRID      side normal:", tuple(round(c, 3) for c in pl["n"]))


steps += [lambda: ev("MOUSEMOVE", "NOTHING", 0.1, 0.9), lambda: ev("ESC", "PRESS", 0.1, 0.9),
          lambda: ev("ESC", "RELEASE", 0.1, 0.9), setup, remember]
steps += [g("MOUSEMOVE", "NOTHING", 0, 0, 96), g("LEFTMOUSE", "PRESS", 0, 0, 96, alt=True), after_pick,
          g("LEFTMOUSE", "RELEASE", 0, 0, 96, alt=True)]
steps += block(250, -150, 96) + [after_on_grid]
steps += [g("MOUSEMOVE", "NOTHING", 0, 0, 96), g("RIGHTMOUSE", "PRESS", 0, 0, 96, alt=True),
          g("RIGHTMOUSE", "RELEASE", 0, 0, 96, alt=True), after_clear]
steps += block(-330, -120, 0) + [after_normal]
steps += [lambda: ev("MOUSEMOVE", "NOTHING", *spot(*side_spot())),
          lambda: ev("LEFTMOUSE", "PRESS", *spot(*side_spot()), alt=True), after_side,
          lambda: ev("LEFTMOUSE", "RELEASE", *spot(*side_spot()), alt=True)]


def on_box(x, y, z):
    """A point given in the turned box's own axes (game units), in the world."""
    return (bpy.data.objects["Turned"].matrix_world @ (Vector((x, y, z)) / upm())) * upm()


def ctrl_move(x, y, z):
    return lambda: ev("MOUSEMOVE", "NOTHING", *spot(*on_box(x, y, z)), ctrl=True)


def height_is(want, what):
    def go():
        o = op()
        check(o.stage == "HEIGHT" and abs(o.h - want) < 1e-3, f"{what} (height {o.h:g}, want {want:g})")
    return go


def after_level():
    o = newest()
    check(o is not None and op() is not None, "Ctrl+click places the shape at that height, the tool stays on")
    if o is not None:
        zs = sorted({round(c.z, 2) for c in corners(o)})
        print("GRID      heights:", zs)
        check(zs == [0.0, 96.0], "the new block is exactly as tall as the box it was pointed at")
    remember()


# ---- Ctrl while setting the height: as high as what the mouse is on
steps += [g("MOUSEMOVE", "NOTHING", 0, 0, 96), g("RIGHTMOUSE", "PRESS", 0, 0, 96, alt=True),
          g("RIGHTMOUSE", "RELEASE", 0, 0, 96, alt=True)]
steps += block(200, 220, 0, h=40)[:9] + [height_is(40, "without Alt the height follows the mouse on the grid")]
steps += [lambda: ev("LEFT_CTRL", "PRESS", *spot(*on_box(0, -32, 88)), ctrl=True)]      # (Ctrl goes down and stays)
steps += [ctrl_move(0, -32, 88), height_is(96, "Ctrl near the top edge of the box's side: the box's top"),
          ctrl_move(0, -32, 10), height_is(0, "Ctrl near the bottom of its side: the ground"),
          ctrl_move(10, 5, 96), height_is(96, "Ctrl on its top face: the top"),
          lambda: ev("LEFTMOUSE", "PRESS", *spot(*on_box(10, 5, 96)), ctrl=True),
          lambda: ev("LEFTMOUSE", "RELEASE", *spot(*on_box(10, 5, 96)), ctrl=True), after_level]


# ---- Ctrl while drawing the footprint: its corner goes to the corner, edge or face under the mouse
X0, Y0 = -101.3, 301.7            # (a box off the grid, so a snapped corner can't be mistaken for the grid's)


def add_square():
    me = bpy.data.meshes.new("Square")
    k = 1 / upm()
    x0, x1, y0, y1, z1 = X0 * k, (X0 + 64) * k, Y0 * k, (Y0 + 64) * k, 96 * k
    vs = [(x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    me.from_pydata(vs, [], [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
    me.update()
    square = bpy.data.objects.new("Square", me)
    square["hl_blockout"] = 1                      # (a blockout object: it can be carved, and gets the grid)
    bpy.context.scene.collection.objects.link(square)
    bpy.context.view_layer.update()
    remember()


def corner_is(a, b, what):
    def go():
        o = op()
        ok = o.stage == "DRAG" and abs(o.a1 - a) < 1e-2 and abs(o.b1 - b) < 1e-2
        check(ok, f"{what} (corner {o.a1:g}, {o.b1:g}, want {a:g}, {b:g})")
    return go


def ctrl_at(x, y, z, kind="MOUSEMOVE", value="NOTHING"):
    return lambda: ev(kind, value, *spot(x, y, z), ctrl=True)


steps += [lambda: ev("LEFT_CTRL", "RELEASE", 0.5, 0.5), add_square,
          g("MOUSEMOVE", "NOTHING", -300, 420, 0), g("LEFTMOUSE", "PRESS", -300, 420, 0),
          g("LEFTMOUSE", "RELEASE", -300, 420, 0), g("MOUSEMOVE", "NOTHING", -250, 386, 0),
          corner_is(-248, 384, "without Alt the footprint's corner follows the mouse on the grid"),
          ctrl_at(-250, 386, 0, "LEFT_CTRL", "PRESS"),
          ctrl_at(X0 + 64, Y0, 96), corner_is(X0 + 64, Y0, "Ctrl on a corner of another brush: that corner, both ways"),
          ctrl_at(-70, Y0, 92), corner_is(-72, Y0, "Ctrl near an edge: across it the edge, along it the grid"),
          ctrl_at(X0 + 64, 330, 48), corner_is(X0 + 64, 328, "Ctrl on a face: flush with the face, along it the grid"),
          ctrl_at(X0 + 64, 330, 48, "LEFTMOUSE", "PRESS"), ctrl_at(X0 + 64, 330, 48, "LEFTMOUSE", "RELEASE"),
          lambda: check(op().stage == "HEIGHT" and abs(op().a1 - (X0 + 64)) < 1e-2,
                        "Ctrl+click sets the footprint there"),
          lambda: ev("LEFT_CTRL", "RELEASE", 0.5, 0.5),
          lambda: ev("RIGHTMOUSE", "PRESS", 0.5, 0.5), lambda: ev("RIGHTMOUSE", "RELEASE", 0.5, 0.5)]


# ---- Ctrl at the first click: the shape starts on the corner under the mouse; Shift: off the grid
def first_corner():
    o = op()
    ok = o.stage == "DRAG" and abs(o.a0 - (X0 + 64)) < 1e-2 and abs(o.b0 - Y0) < 1e-2 and abs(o.d0 - 96) < 1e-2
    check(ok, f"Ctrl+click near a corner starts the shape on that corner ({o.a0:g}, {o.b0:g}, level {o.d0:g})")


def off_grid():
    o = op()
    off = lambda x: abs(x / 8 - round(x / 8)) > 1e-3
    check(o.stage == "DRAG" and (off(o.a1) or off(o.b1)), f"Shift: the corner is off the grid ({o.a1:g}, {o.b1:g})")


NEAR = (X0 + 60, Y0 + 3, 96)
steps += [ctrl_at(*NEAR, "LEFT_CTRL", "PRESS"), ctrl_at(*NEAR), ctrl_at(*NEAR, "LEFTMOUSE", "PRESS"),
          ctrl_at(*NEAR, "LEFTMOUSE", "RELEASE"), first_corner, lambda: ev("LEFT_CTRL", "RELEASE", 0.5, 0.5),
          lambda: ev("LEFT_SHIFT", "PRESS", *spot(X0 + 31.3, Y0 + 37.9, 96), shift=True),
          lambda: ev("MOUSEMOVE", "NOTHING", *spot(X0 + 31.3, Y0 + 37.9, 96), shift=True), off_grid,
          lambda: ev("LEFT_SHIFT", "RELEASE", 0.5, 0.5),
          lambda: ev("RIGHTMOUSE", "PRESS", 0.5, 0.5), lambda: ev("RIGHTMOUSE", "RELEASE", 0.5, 0.5)]


# ---- Ctrl held at the first click: that shape is carved (red), Ctrl let go afterwards; the next one is added
def mode_is(want, what):
    def go():
        check(op().mode == want, f"{what} (mode {op().mode})")
    return go


def after_ctrl_carve():
    sq = bpy.data.objects["Square"]
    made = [o for o in bpy.data.objects if o.name not in state["seen"]]
    print("GRID      the square's corners after carving:", len(sq.data.vertices))
    check(len(sq.data.vertices) > 8 and not made, "the shape was cut out of the brush, nothing was added")
    check(op().mode == "ADD" and op().stage == "HOVER", "the next shape is added again")


IN = (X0 + 24, Y0 + 24, 96)
OUT = (X0 + 48, Y0 + 48, 96)
DEEP = (X0 + 36, Y0 + 36, 64)
steps += [remember, g("MOUSEMOVE", "NOTHING", *IN), mode_is("ADD", "without Ctrl a shape is added"),
          ctrl_at(*IN, "LEFT_CTRL", "PRESS"), mode_is("CARVE", "Ctrl held before the first click: carve"),
          ctrl_at(*IN, "LEFTMOUSE", "PRESS"), ctrl_at(*IN, "LEFTMOUSE", "RELEASE"),
          lambda: ev("LEFT_CTRL", "RELEASE", *spot(*IN)), g("MOUSEMOVE", "NOTHING", *OUT),
          mode_is("CARVE", "Ctrl let go after the first click: still carving this shape"),
          g("LEFTMOUSE", "PRESS", *OUT), g("LEFTMOUSE", "RELEASE", *OUT), g("MOUSEMOVE", "NOTHING", *DEEP),
          g("LEFTMOUSE", "PRESS", *DEEP), g("LEFTMOUSE", "RELEASE", *DEEP), g("MOUSEMOVE", "NOTHING", *DEEP),
          after_ctrl_carve,
          lambda: ev("SEVEN", "PRESS", *spot(*IN)), lambda: ev("SEVEN", "RELEASE", *spot(*IN)),
          ctrl_at(*IN, "LEFT_CTRL", "PRESS"), mode_is("ADD", "Ctrl with another shape (stairs) does not carve"),
          lambda: ev("LEFT_CTRL", "RELEASE", *spot(*IN)),
          lambda: ev("ONE", "PRESS", *spot(*IN)), lambda: ev("ONE", "RELEASE", *spot(*IN))]


# ---- the ruler, and the heights the game cares about
PNG = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv and len(sys.argv) > sys.argv.index("--") + 1 else ""
RX, RY = -480, 100


def guide_is(height, name, what):
    def go():
        o = op()
        got = o.guide[0] if o.guide else None
        ok = o.stage == "HEIGHT" and abs(o.h - height) < 1e-3 and (got == name)
        check(ok, f"{what} (height {o.h:g}, named {got})")
    return go


def ruler_shows():
    win, area, region = view()
    extra = op()._overlay(area.spaces.active.region_3d)
    texts = [t for _p, t, _c in extra["labels"]]
    print("GRID      the ruler's numbers:", texts)
    check(len(extra["ruler"]) >= 2 * 9 and "71" in texts and "64" in texts and "32" in texts,
          "the ruler has a tick per grid step, numbers every fourth, and the height at its top")
    check(len(extra["guide"]) == 8, "a named height shows as a line round the shape")
    check(texts.count("64") >= 2, "the footprint's two sizes are written on its edges")
    area.tag_redraw()


def shot():
    check(drawbrush._draw["error"] is None, f"the overlay draws with no error ({drawbrush._draw['error']})")
    if PNG:
        win, area, region = view()
        with bpy.context.temp_override(window=win, area=area, region=region):
            bpy.ops.screen.screenshot(filepath=PNG)


def no_guides():
    bpy.context.scene.hl_blockout.snap_guides = False


steps += block(RX, RY, 0, h=19)[:9] + [guide_is(18, "Step up", "a height near a step's is taken as the step")]
steps += [g("MOUSEMOVE", "NOTHING", RX + 32, RY + 32, 30),
          lambda: check(op().guide is None and abs(op().h - 32) < 1e-3, f"away from them the grid as usual ({op().h:g})"),
          g("MOUSEMOVE", "NOTHING", RX + 32, RY + 32, 70), guide_is(71, "Player", "near the player's height: the player's"),
          ruler_shows, lambda: None, shot, no_guides,
          g("MOUSEMOVE", "NOTHING", RX + 32, RY + 32, 71),
          lambda: check(op().guide is None and abs(op().h - 72) < 1e-3, f"Snap to Heights off: the grid only ({op().h:g})"),
          lambda: setattr(bpy.context.scene.hl_blockout, "snap_guides", True),
          lambda: ev("RIGHTMOUSE", "PRESS", 0.5, 0.5), lambda: ev("RIGHTMOUSE", "RELEASE", 0.5, 0.5)]


# ---- the grid on blockout objects (O), and only blockout objects are carved
from hammerless.blender import blockgrid
PNG2 = PNG.replace(".png", "_grid.png") if PNG else ""


def grid_on():
    st = blockgrid._state
    check(bpy.context.scene.hl_blockout.show_grid, "O turns the grid on")
    marked = [o.name for o in bpy.data.objects if blockgrid.is_blockout(o)]
    print("GRID      blockout objects:", marked, "triangles drawn:", st["triangles"])
    check("Turned" not in marked and "Square" in marked and len(marked) >= 4,
          "the shapes the tool drew are blockout objects, a mesh made elsewhere is not")
    check(st["batch"] is not None and st["triangles"] >= 12 * 4, "their faces are in the grid's batch")


def face_numbers():
    labels, by_mouse = op()._face_labels()
    print("GRID      by the mouse:", repr(by_mouse), "numbers:", [t for _p, t, _c in labels][:8])
    check(op().face_box is not None and "up" in by_mouse and "across" in by_mouse,
          "on a wall of a blockout object the mouse's place is written from the face's bottom left")
    view()[1].tag_redraw()


def grid_shot():
    check(blockgrid._state["error"] is None and drawbrush._draw["error"] is None,
          f"the grid draws with no error ({blockgrid._state['error']}, {drawbrush._draw['error']})")
    if PNG2:
        win, area, region = view()
        with bpy.context.temp_override(window=win, area=area, region=region):
            bpy.ops.screen.screenshot(filepath=PNG2)


def turned_whole():
    n = len(bpy.data.objects["Turned"].data.vertices)
    check(n == 8, f"a mesh that is not a blockout object is not carved ({n} corners)")


WALL = (X0 + 64, Y0 + 40, 50)          # (on the square's side that faces the view)
TOP = (0, 0, 96)                       # (the turned box's top: not a blockout object)
steps += [g("MOUSEMOVE", "NOTHING", *WALL), g("O", "PRESS", *WALL), g("O", "RELEASE", *WALL),
          g("MOUSEMOVE", "NOTHING", *WALL), grid_on, face_numbers, lambda: None, grid_shot,
          lambda: ev("C", "PRESS", *spot(*TOP)), lambda: ev("C", "RELEASE", *spot(*TOP)),
          g("MOUSEMOVE", "NOTHING", -16, -8, 96), g("LEFTMOUSE", "PRESS", -16, -8, 96),
          g("LEFTMOUSE", "RELEASE", -16, -8, 96), g("MOUSEMOVE", "NOTHING", 16, 8, 96),
          g("LEFTMOUSE", "PRESS", 16, 8, 96), g("LEFTMOUSE", "RELEASE", 16, 8, 96),
          g("MOUSEMOVE", "NOTHING", 0, 0, 64), g("LEFTMOUSE", "PRESS", 0, 0, 64),
          g("LEFTMOUSE", "RELEASE", 0, 0, 64), turned_whole,
          lambda: ev("C", "PRESS", 0.5, 0.5), lambda: ev("C", "RELEASE", 0.5, 0.5)]


# ---- a turned blockout: the grid runs along its own sides from its corner, and the tool draws on that grid
def on_turned(x, y, z):
    return tuple((bpy.data.objects["Turned"].matrix_world @ (Vector((x, y, z)) / upm())) * upm())


def mark_turned():
    blockgrid.mark(bpy.data.objects["Turned"])
    ev("MOUSEMOVE", "NOTHING", *spot(*on_turned(-30, -10, 96)))


def turned_grid():
    o = op()
    m = bpy.data.objects["Turned"].matrix_world.to_3x3()
    long_way, corner = (m @ Vector((1, 0, 0))).normalized(), Vector(on_turned(-64, -32, 96))
    print("GRID      on the turned block: u", tuple(round(c, 3) for c in o.u), "start", round(o.ou, 2), round(o.ov, 2))
    check(abs(abs(o.u.dot(long_way)) - 1) < 1e-4 or abs(abs(o.v.dot(long_way)) - 1) < 1e-4,
          "on a turned blockout the tool draws along the block's own edges")
    da, db = (corner.dot(o.u) - o.ou) / o.grid, (corner.dot(o.v) - o.ov) / o.grid
    check(abs(da - round(da)) < 1e-3 and abs(db - round(db)) < 1e-3, f"its grid starts at the block's corner ({da:g}, {db:g})")
    got = Vector(o.marker) * upm()
    a, b = (got.dot(o.u) - o.ou) / o.grid, (got.dot(o.v) - o.ov) / o.grid
    check(abs(a - round(a)) < 1e-3 and abs(b - round(b)) < 1e-3, f"the mouse snaps to that grid ({a:g}, {b:g})")
    sq = blockgrid.frame_of(bpy.data.objects["Square"], 0)
    check(sq is None, "a blockout square to the world keeps the world's grid")
    view()[1].tag_redraw()


def turned_shot():
    check(blockgrid._state["error"] is None, f"the grid draws with no error ({blockgrid._state['error']})")
    if PNG2:
        win, area, region = view()
        with bpy.context.temp_override(window=win, area=area, region=region):
            bpy.ops.screen.screenshot(filepath=PNG2.replace("_grid", "_turned"))


steps += [mark_turned, g("MOUSEMOVE", "NOTHING", *on_turned(-30, -10, 96)) if False else (lambda: ev("MOUSEMOVE", "NOTHING", *spot(*on_turned(-29, -11, 96)))),
          turned_grid, lambda: None, turned_shot]


def finish():
    check(op() is not None, "the tool is still on at the end")
    print("GRID", "FAILED: " + "; ".join(fails) if fails else "OK")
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
        print("GRID FAILED:", fails)
        sys.stdout.flush()
        os._exit(1)
    state["i"] += 1
    return 0.15 if state["i"] < len(steps) else None


bpy.app.timers.register(run, first_interval=2.0)
