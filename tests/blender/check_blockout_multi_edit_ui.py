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
bpy.context.preferences.view.show_splash=False
from mathutils import Euler, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import hammerless

print("SELECTION registering addon",flush=True)
hammerless.register()
print("SELECTION addon registered",flush=True)
from hammerless.blender import blockgrid, drawbrush, blockworkspace as ws
from hammerless.blender.drawbrush import Drawn, add_shape, frame_for

PNG = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv and len(sys.argv) > sys.argv.index("--") + 1 else ""
fails = []
steps = []
state = {"i": 0, "seen": set()}


def check(ok, what):
    print("EDIT", "ok  " if ok else "FAIL", what,flush=True)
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




def shift_click(x,y,z):
    return move(x,y,z)+[lambda:ev('LEFTMOUSE','PRESS',*spot(x,y,z),shift=True),lambda:ev('LEFTMOUSE','RELEASE',*spot(x,y,z),shift=True)]

def join():
    ws.append_shape(bpy.data.objects['A'],bpy.data.objects['B'],upm());bpy.context.view_layer.update()
steps += [setup,join]+click(64,32,64)+key('TAB')+key('THREE')+click(64,32,64)+shift_click(232,32,64)
steps += key('E')+key('Z')+key('EIGHT')+key('RET')
def verify_extrude():
    from hammerless.blender import blockcut
    parts,_=blockcut.read(bpy.data.objects['A'],upm())
    check(len(parts)==4,'E creates two independent extrusions')
    check(abs(max(v.z for v in A())-72)<.05,'shared typed extrusion reaches same height')
    check(op() is None,'group extrusion returns to selection')
steps += [verify_extrude]
# Ctrl-Z at parent undoes the complete group in one step.
steps += [lambda:ev('Z','PRESS',.5,.5,ctrl=True),lambda:ev('Z','RELEASE',.5,.5,ctrl=True)]
steps += [lambda:check(abs(max(v.z for v in A())-64)<.05,'one undo removes complete extrusion group')]
steps += key('FOUR')+click(64,32,64)+shift_click(232,32,64)
steps += [lambda:ev('O','PRESS',.5,.5,shift=True),lambda:ev('O','RELEASE',.5,.5,shift=True)]
steps += move(80,32,64)+[lambda:ev('LEFTMOUSE','PRESS',*spot(80,32,64)),lambda:ev('LEFTMOUSE','RELEASE',*spot(80,32,64))]
steps += [lambda:check(op() is None,'multi Hollow commits and returns to selection')]
steps += key('TAB')+key('ESC')
def finish():
    check(ws.overlay_error is None and drawbrush._draw['error'] is None,'no overlay errors')
    print('MULTI UI',fails or 'PASS',flush=True);os._exit(1 if fails else 0)
steps += [finish]
def tick():
    try:steps[state['i']]();state['i']+=1
    except Exception:
        import traceback;traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .15
bpy.app.timers.register(tick,first_interval=2)
