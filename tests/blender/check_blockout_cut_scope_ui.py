"""Cut scope: clicked brush versus all brushes, preview, commit and undo."""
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
    bpy.ops.ed.undo_push(message='Test joined room')
    with bpy.context.temp_override(window=win, area=area, region=region):
        bpy.ops.hammerless.shape_workspace("INVOKE_DEFAULT")
    check(ws.active is not None, "workspace starts")


def A():
    return corners(bpy.data.objects["A"])



from hammerless.blender import blockcut

def join():
    ws.append_shape(bpy.data.objects['A'],bpy.data.objects['B'],upm())
    bpy.context.view_layer.update()
    bpy.ops.ed.undo_push(message='Test joined room')
def count():return len(blockcut.read(bpy.data.objects['A'],upm())[0])
steps += [setup,join] + click(64,32,64) + key('TAB') + key('C')
steps += [lambda:check(op().tool=='CUT' and not op().cut_all,'Cut available in vertex mode; defaults to brush')]
steps += click(16,32,64) + move(112,32,64)
steps += [lambda:check(op().plan is not None and len(op().plan[0])==3,'clicked brush preview leaves other brush whole')]
steps += [lambda:ev('TWO','PRESS',*spot(112,32,64)),lambda:ev('TWO','RELEASE',*spot(112,32,64))] + [lambda:check(len(op().plan[0])==4 and op().cut_all,'2 previews all brushes')]
steps += [lambda:ev('ONE','PRESS',*spot(112,32,64)),lambda:ev('ONE','RELEASE',*spot(112,32,64))] + [lambda:check(len(op().plan[0])==3 and not op().cut_all,'1 restores clicked brush')]
steps += [lambda:bpy.ops.hammerless.blockout_tool_menu_action(action='CUT_SCOPE:OBJECT')]
steps += [lambda:check(len(op().plan[0])==4,'panel scope switch recomputes preview')]
steps += click(112,32,64) + [lambda:check(count()==4,'object scope commits two cuts')]
steps += [lambda:ev('Z','PRESS',.5,.5,ctrl=True),lambda:ev('Z','RELEASE',.5,.5,ctrl=True)]
steps += [lambda:check(count()==2,'single undo restores both brushes')]
steps += key('C') + click(16,32,64) + click(112,32,64)
steps += [lambda:check(count()==3,'new Cut defaults to clicked brush and commits one cut')]
steps += key('TAB') + key('ESC')
def finish():
    check(drawbrush._draw['error'] is None and ws.overlay_error is None,'no overlay errors')
    print('CUT SCOPE UI',fails or 'PASS',flush=True);os._exit(1 if fails else 0)
steps += [finish]
def tick():
    try:steps[state['i']]();state['i']+=1
    except Exception:
        import traceback;traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .18
bpy.app.timers.register(tick,first_interval=2)


