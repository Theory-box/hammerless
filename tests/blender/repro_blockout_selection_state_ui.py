"""Audit-only checks for cached selection, preview constraints, and cancellation."""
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



scenario=sys.argv[sys.argv.index('--')+1] if '--' in sys.argv else 'hidden-before'
def top():return max(p.z for p in corners(bpy.data.objects['A']))
def check_unchanged(label):check(abs(top()-64)<.05,label)
steps += [setup]+click(64,32,64)+key('TAB')+key('THREE')+click(64,32,64)
steps += [lambda:check(ws.active.selected_hit is not None,'face selected')]
if scenario=='hidden-before':
    steps += [lambda:bpy.data.objects['A'].hide_set(True)]+[lambda:None]*3
    steps += key('G')+key('Z')+key('ONE')+key('SIX')+key('RET')
    steps += [lambda:check_unchanged('hidden object not edited through cached selection')]
elif scenario=='hidden-during':
    steps += key('G')+key('Z')+key('ONE')+key('SIX')
    steps += [lambda:check(op() is not None and op().plan is not None,'move preview prepared'),lambda:bpy.data.objects['A'].hide_set(True)]
    steps += [lambda:None]*3+key('RET')
    steps += [lambda:check_unchanged('hidden object not edited by retained preview')]
elif scenario=='axis-toggle':
    steps += key('G')+key('Z')+key('ONE')+key('SIX')
    def remember_plan():
        check(op().plan is not None,'typed move plan prepared');state['plan']=op().plan
    steps += [remember_plan]+key('Z')
    steps += [lambda:check(op().constraint_axis is None and op().constraint_value=='','axis and numeric value cleared'),lambda:check(op().plan is not state['plan'],'cleared constraint invalidates or recomputes old plan')]
    steps += key('RIGHTMOUSE')+[lambda:check_unchanged('cancel leaves geometry intact')]
elif scenario=='cancel-native-change':
    steps += key('G')+key('Z')+key('ONE')+key('SIX')
    def native_change():
        obj=bpy.data.objects['A']
        for vertex in obj.data.vertices:
            if vertex.co.z>0:vertex.co.z+=8/upm()
        obj.data.update();bpy.context.view_layer.update()
    steps += [native_change]+key('RIGHTMOUSE')
    steps += [lambda:check(abs(top()-72)<.05,'cancel preserves intervening native edit')]
else:raise ValueError(scenario)
def finish():
    print('SELECTION STATE',scenario,'TOP',top(),fails or 'PASS',flush=True);os._exit(1 if fails else 0)
steps += [finish]
def tick():
    try:steps[state['i']]();state['i']+=1
    except Exception:
        import traceback;traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .15
bpy.app.timers.register(tick,first_interval=2)
