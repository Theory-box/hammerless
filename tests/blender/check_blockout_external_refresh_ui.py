"""External undo/redo invalidation, modifier chords, and history-handler cleanup."""
import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import hammerless

hammerless.register()
from hammerless.blender import blockgrid, drawbrush, blockworkspace as ws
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
        bpy.ops.hammerless.shape_workspace("INVOKE_DEFAULT")
    check(ws.active is not None, "workspace starts")


def A():
    return corners(bpy.data.objects["A"])



def expected_edges():
    return [tuple(o.matrix_world @ o.data.vertices[i].co) for o in bpy.context.view_layer.objects
        if ws.active.accepts(o) and o.visible_get() for e in o.data.edges for i in e.vertices]
def check_edges(label):check(ws.active.edit_edges==expected_edges(),label)
def external_undo(redo=False):
    win,area,region=view()
    with bpy.context.temp_override(window=win,area=area,region=region):
        (bpy.ops.ed.redo if redo else bpy.ops.ed.undo)()
steps += [setup] + click(64,32,64) + key('TAB') + key('D')
steps += click(16,16,64) + click(48,16,64) + click(48,48,64) + click(32,32,96)
steps += key('RIGHTMOUSE') + [lambda:check_edges('initial edges current')]
steps += [lambda:ev('LEFT_CTRL','PRESS',.5,.5,shift=True),lambda:ev('LEFT_CTRL','RELEASE',.5,.5,shift=True)]
steps += [lambda:check(not ws.active.subtract,'Shift+Ctrl must not toggle Add/Subtract')]
steps += [lambda:ws.active.toggle_subtract(bpy.context) if ws.active.subtract else None,external_undo]
steps += [lambda:None]*4 + [lambda:check_edges('external undo refreshes Edit edges')]
steps += [lambda:external_undo(True)] + [lambda:None]*4 + [lambda:check_edges('external redo refreshes Edit edges')]
steps += key('D')
for modifier in ('shift','alt','oskey'):
    steps += [lambda mod=modifier:ev('LEFT_CTRL','PRESS',.5,.5,**{mod:True}),lambda mod=modifier:ev('LEFT_CTRL','RELEASE',.5,.5,**{mod:True})]
    steps += [lambda mod=modifier:check(not ws.active.subtract,'drawing ignores '+mod+' Ctrl chord')]
steps += click(16,16,64) + [lambda:check(op().stage!='HOVER','drawing preview is active'),external_undo] + [lambda:None]*4
steps += [lambda:check(op() is None,'external undo cancels drawing references'),lambda:check_edges('external undo during child refreshes edges')]
steps += [lambda:external_undo(True)] + [lambda:None]*4
steps += key('TAB') + click(64,32,64) + key('G')
steps += [lambda:check(ws.active.transform is not None,'object transform preview active'),external_undo] + [lambda:None]*4
steps += [lambda:check(ws.active.transform is None,'external undo discards transform references')]
steps += key('ESC')
steps += [lambda:check(ws.history_changed not in bpy.app.handlers.undo_post and ws.history_changed not in bpy.app.handlers.redo_post,'workspace removes history handlers')]


def finish():
    check(drawbrush._draw['error'] is None and ws.overlay_error is None,'no overlay errors')
    print('EXTERNAL REFRESH UI',fails or 'PASS',flush=True);os._exit(1 if fails else 0)
steps += [finish]
def tick():
    try:steps[state['i']]();state['i']+=1
    except Exception:
        import traceback;traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .15
bpy.app.timers.register(tick,first_interval=2)
