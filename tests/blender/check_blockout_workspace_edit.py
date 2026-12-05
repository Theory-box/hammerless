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



steps += [setup] + click(64,32,64) + key('TAB')
steps += [lambda:check(ws.active.owner_name=='A','Tab edits selected A'),
          lambda:check(ws.active.dim_batch is not None,'outside geometry dim overlay built')]
steps += key('THREE') + click(64,32,64) + key('G')
steps += [lambda:check(op() is not None and op().tool=='MOVE' and op().stage=='EDIT','G begins on selected face')]
steps += move(64,32,80) + move(64,32,96)
steps += [lambda:ev('LEFTMOUSE','PRESS',*spot(64,32,96)),lambda:ev('LEFTMOUSE','RELEASE',*spot(64,32,96))]
steps += [lambda:check(op() is None,'confirmed Move returns to selection'),
          lambda:check(abs(max(q.z for q in A())-96)<.05,'selected face moved'),
          lambda:check(ws.active.owner_name=='A','editing scope remains')]

# Duplicate the selected brush within A, rather than creating another object.
steps += key('FOUR') + click(64,32,96)
steps += [lambda:ev('D','PRESS',*spot(64,32,96),shift=True),lambda:ev('D','RELEASE',*spot(64,32,96),shift=True)]
steps += [lambda:check(op() is not None and op().tool=='DUP' and op().stage=='EDIT','Shift+D starts selected brush copy')]
steps += move(64,40,96) + move(64,160,96)
steps += [lambda:ev('LEFTMOUSE','PRESS',*spot(64,160,96)),lambda:ev('LEFTMOUSE','RELEASE',*spot(64,160,96))]
steps += [lambda:check(op() is None and len(bpy.data.objects['A'].data.vertices)==16,'duplicate stays in A'),
          lambda:check(len([o for o in bpy.data.objects if blockgrid.is_blockout(o)])==2,'no separate object from brush duplicate')]
# Undo and redo while the workspace remains active.
steps += [lambda:ev('Z','PRESS',.5,.5,ctrl=True),lambda:ev('Z','RELEASE',.5,.5,ctrl=True)]
steps += [lambda:check(len(bpy.data.objects['A'].data.vertices)==8,'undo brush duplicate')]
steps += [lambda:ev('Z','PRESS',.5,.5,ctrl=True,shift=True),lambda:ev('Z','RELEASE',.5,.5,ctrl=True,shift=True)]
steps += [lambda:check(len(bpy.data.objects['A'].data.vertices)==16,'redo brush duplicate')]

steps += key('D') + [lambda:check(op().workspace_scope=='A' and op().workspace_draw,'D draws inside A')]
steps += key('ESC') + [lambda:check(op() is None and ws.active.owner_name=='A','Esc returns to edit selection')]
steps += key('LEFT_CTRL') + [lambda:check(ws.active.subtract,'Ctrl accesses local cutters')]
steps += key('D') + [lambda:check(op().mode=='CARVE' and op().workspace_scope=='A','local cutter draw scope')]
steps += key('ESC') + key('TAB') + [lambda:check(ws.active.owner() is None,'Tab leaves scope')]
steps += [lambda:check(ws.active.subtract,'Tab preserves Subtract')] + key('D') + [lambda:check(op().mode=='CARVE' and not op().workspace_scope,'object cutters remain global')]
steps += key('ESC')
def select_cutter():
    n,u,v=frame_for(Vector((0,0,1)))
    cutter=add_shape(bpy.context,Drawn('BLOCK',n,u,v,0,0,0,32,32,32,upm()))
    blockgrid.make_cutter(cutter)
    cutter.hide_set(False)
    for obj in bpy.context.selected_objects: obj.select_set(False)
    cutter.select_set(True);bpy.context.view_layer.objects.active=cutter
steps += [select_cutter] + key('TAB')
steps += [lambda:check(blockgrid.is_cutter(ws.active.owner()),'Tab edits a cutter directly')]
steps += key('D') + [lambda:check(op().workspace_scope==ws.active.owner_name and op().mode=='ADD','drawing adds geometry to cutter')]
steps += key('ESC') + key('TAB') + key('ESC')
def finish():
    check(ws.active is None,'workspace cleans up')
    check(drawbrush._draw['error'] is None,'overlay has no errors')
    print('WORKSPACE EDIT',fails or 'PASS',flush=True)
    os._exit(1 if fails else 0)
steps += [finish]
def tick():
    try: steps[state['i']]();state['i']+=1
    except Exception:
        import traceback;traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .25
bpy.app.timers.register(tick,first_interval=2)
