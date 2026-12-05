"""Audit-only reproductions for workspace scope and external viewport changes."""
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



scenario = sys.argv[sys.argv.index('--')+1] if '--' in sys.argv else 'rename'
def expected_edges():
    return [tuple(o.matrix_world @ o.data.vertices[i].co) for o in bpy.context.view_layer.objects
        if ws.active.accepts(o) and o.visible_get() for e in o.data.edges for i in e.vertices]
def remember_objects():
    state['original']=bpy.data.objects['A'];state['other']=bpy.data.objects['B']
def rename_owner():
    state['original'].name='Renamed original'
    state['other'].name='A'
def switch_scene():
    scene=bpy.data.scenes.new('Other scene');bpy.context.window.scene=scene
    n,u,v=frame_for(Vector((0,0,1)))
    add_shape(bpy.context,Drawn('BLOCK',n,u,v,0,0,0,128,64,64,upm())).name='Other floor'
    bpy.context.view_layer.update()
def switch_layer():
    scene=bpy.context.scene
    layer=scene.view_layers.new('Other layer')
    for child in layer.layer_collection.children:child.exclude=True
    bpy.context.window.view_layer=layer
    n,u,v=frame_for(Vector((0,0,1)))
    add_shape(bpy.context,Drawn('BLOCK',n,u,v,0,0,0,128,64,64,upm())).name='Other floor'
    bpy.context.view_layer.update()
    check(state['original'].name not in bpy.context.view_layer.objects,'original excluded from current layer')
def check_original_unchanged():
    print('ORIGINAL_VERTICES',len(state['original'].data.vertices),'OTHER_VERTICES',len(state['other'].data.vertices),flush=True)
    check(len(state['original'].data.vertices)==8,'inactive scene object unchanged')
steps += [setup,remember_objects] + click(64,32,64) + key('TAB')
if scenario in ('multi-delete','cutter-pick'):
    from hammerless.blender import blockcut
    top=96 if scenario=='multi-delete' else 32
    def make_cutters():
        n,u,v=frame_for(Vector((0,0,1)))
        state['cutters']=[]
        for x in (16,64):
            c=add_shape(bpy.context,Drawn('BLOCK',n,u,v,0,x,16,x+16,32,top,upm()))
            blockgrid.make_cutter(c);blockcut.set_owner(c,state['original']);state['cutters'].append(c.name)
        blockcut.sync(bpy.context)
    def diagnose_pick():
        from bpy_extras import view3d_utils
        win,area,region=view();fx,fy=spot(72,24,top)
        xy=(int(region.x+region.width*fx)-region.x,int(region.y+region.height*fy)-region.y)
        origin=view3d_utils.region_2d_to_origin_3d(region,area.spaces.active.region_3d,xy)
        direction=view3d_utils.region_2d_to_vector_3d(region,area.spaces.active.region_3d,xy)
        dg=bpy.context.evaluated_depsgraph_get()
        picked=blockgrid.cast(bpy.context,dg,origin,direction,'CUTTER',ws.active.accepts)
        obj=bpy.data.objects[state['cutters'][1]];inv=obj.matrix_world.inverted()
        direct=obj.ray_cast(inv@origin,inv.to_3x3()@direction)
        check(obj.visible_get() and ws.active.accepts(obj) and direct[0],'ray intersects a visible in-scope cutter')
        print('PICK',bool(picked[0]),'DIRECT',direct[0],flush=True)
        check(picked[0] and picked[4]==obj,'scene picker finds the intersected cutter')
        if scenario=='cutter-pick':
            for i in range(10):
                hit,loc,normal,face,hitobj,matrix=bpy.context.scene.ray_cast(dg,origin,direction)
                if not hit:break
                print('RAY STEP',i,hitobj.name,tuple(loc),flush=True)
                origin=loc+direction.normalized()*1e-4
            print('DIRECT LOCATION',tuple(obj.matrix_world@direct[1]),flush=True)
    steps += [make_cutters] + key('LEFT_CTRL') + key('FOUR') + [diagnose_pick]
    if scenario=='multi-delete':
        steps += click(24,24,top) + move(72,24,top)
        steps += [lambda:ev('LEFTMOUSE','PRESS',*spot(72,24,top),shift=True),lambda:ev('LEFTMOUSE','RELEASE',*spot(72,24,top),shift=True)]
        steps += [lambda:check(ws.active is not None and len(ws.active.selections)==2,'two cutter brushes selected')]
        steps += key('X') + [lambda:check(not any(name in bpy.data.objects for name in state['cutters']),'both cutters removed by one Delete')]
elif scenario=='rename':
    steps += key('D') + [rename_owner] + [lambda:None]*3
    steps += [lambda:check(ws.active.owner()==state['original'],'rename does not retarget Edit scope')]
    steps += click(16,16,64) + click(48,16,64) + click(48,48,64) + click(32,32,96)
    steps += [lambda:check(len(state['other'].data.vertices)==8,'drawing does not mutate name replacement')]
    steps += [lambda:check(len(state['original'].data.vertices)==16,'drawing still appends to renamed original')]
elif scenario=='hide':
    steps += [lambda:state['original'].hide_set(True)] + [lambda:None]*4
    steps += [lambda:check(ws.active.edit_edges==expected_edges(),'native hide invalidates Edit outlines')]
elif scenario=='isolated-cutter':
    def make_isolated_cutter():
        blockgrid.make_cutter(state['original'])
        ws.active.subtract=True
        ws.active.rebuild_dim(bpy.context)
    steps += [make_isolated_cutter]+[lambda:None]*3
    steps += [lambda:setattr(state['original'].location,'z',10),lambda:bpy.context.view_layer.update()]+[lambda:None]*4
    steps += [lambda:check(ws.active.edit_edges==expected_edges(),'isolated native cutter move refreshes Edit outlines')]
    steps += [lambda:state['original'].hide_set(True)]+[lambda:None]*4
    steps += [lambda:check(ws.active.edit_edges==[],'isolated hidden cutter leaves no Edit outlines')]
elif scenario=='transform':
    steps += [lambda:setattr(state['original'].location,'x',5),lambda:bpy.context.view_layer.update()] + [lambda:None]*4
    steps += [lambda:check(ws.active.edit_edges==expected_edges(),'native transform invalidates Edit outlines')]
elif scenario in ('scene','layer'):
    steps += key('D') + [switch_scene if scenario=='scene' else switch_layer] + [lambda:None]*4
    steps += click(16,16,64) + click(48,16,64) + click(48,48,64) + click(32,32,96)
    steps += [check_original_unchanged]
else:raise ValueError(scenario)
def finish():
    print('WORKSPACE STATE',scenario,fails or 'PASS',flush=True);os._exit(1 if fails else 0)
steps += [finish]
def tick():
    try:steps[state['i']]();state['i']+=1
    except Exception:
        import traceback;traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .15
bpy.app.timers.register(tick,first_interval=2)
