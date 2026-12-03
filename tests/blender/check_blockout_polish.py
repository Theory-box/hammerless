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
    state["gizmo_before"]=dict(ws.active.gizmo_before)
    check(not any(getattr(area.spaces.active,k) for k in state["gizmo_before"]),"native transform gizmos hidden")


def A():
    return corners(bpy.data.objects["A"])




def grid_ok():
    check(blockgrid._state['batch'] is not None,'grid batch remains alive')
    check(blockgrid.touch in bpy.app.handlers.depsgraph_update_post,'workspace owns grid watcher')
def same_selection():
    check({o.name for o in bpy.context.selected_objects}=={'A'},'component clicks do not change object selection')
def press_at(x,y,z): return [lambda:ev('LEFTMOUSE','PRESS',*spot(x,y,z))]
def release_at(x,y,z): return [lambda:ev('LEFTMOUSE','RELEASE',*spot(x,y,z))]
steps += [setup,grid_ok] + click(64,32,64) + key('TAB') + key('THREE') + [same_selection,grid_ok]
steps += click(64,32,64) + [same_selection] + click(-300,200,0) + [same_selection]
steps += [lambda:ev('A','PRESS',.5,.5,ctrl=True),lambda:ev('A','RELEASE',.5,.5,ctrl=True),same_selection]
steps += move(64,32,64) + press_at(64,32,64) + move(64,32,80) + move(64,32,96) + release_at(64,32,96)
steps += [lambda:check(op() is None and abs(max(q.z for q in A())-96)<.05,'face drag commits on release'),same_selection,grid_ok]
# Independent small block provides known vertex and edge drag geometry.
def make_c():
    n,u,v=frame_for(Vector((0,0,1)))
    add_shape(bpy.context,Drawn('BLOCK',n,u,v,0,-200,-200,-136,-136,64,upm())).name='C'
    bpy.context.view_layer.update()
steps += key('TAB') + [make_c] + click(-168,-168,64) + key('TAB') + key('ONE')
steps += move(-197,-197,64) + press_at(-197,-197,64) + move(-190,-200,64) + move(-184,-200,64) + release_at(-184,-200,64)
steps += [lambda:check(op() is None and has(corners(bpy.data.objects['C']),-184,-200,64),'vertex drag uses grid'),grid_ok]
steps += key('TWO') + move(-139,-168,64) + press_at(-139,-168,64) + move(-147,-168,64) + move(-155,-168,64) + release_at(-155,-168,64)
steps += [lambda:check(op() is None and has(corners(bpy.data.objects['C']),-152,-200,64),'edge drag uses grid'),grid_ok]
def capture_layout():
    path=os.environ.get('HL_WORKSPACE_SCREENSHOT')
    if path: bpy.ops.screen.screenshot(filepath=path)
steps += [capture_layout]
steps += key('D') + key('ESC') + [grid_ok] + key('TAB') + [grid_ok] + key('ESC')
def finish():
    check(ws.active is None,'clean exit')
    check(all(getattr(view()[1].spaces.active,k)==v for k,v in state['gizmo_before'].items()),'native gizmos restored on exit')
    check(blockgrid._state['error'] is None,'grid overlay has no errors')
    print('POLISH',fails or 'PASS',flush=True);os._exit(1 if fails else 0)
steps += [finish]
def tick():
    try: steps[state['i']]();state['i']+=1
    except Exception:
        import traceback;traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .22
bpy.app.timers.register(tick,first_interval=2)
