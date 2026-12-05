"""Restored cut caching, native edits before timer recut, materials and history."""
import os,sys,traceback
from pathlib import Path
import bpy,bmesh
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockcut,blockgrid
steps=[];state={'step':0}

def cube(name,size,cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=1)
    obj=bpy.context.object;obj.name=name;obj.scale=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    (blockgrid.make_cutter if cutter else blockgrid.mark)(obj);obj.name=name
    return obj

def view():
    window=bpy.context.window_manager.windows[0]
    area=next(a for a in window.screen.areas if a.type=='VIEW_3D')
    return dict(window=window,area=area,region=next(r for r in area.regions if r.type=='WINDOW'))

def checkpoint(label):
    with bpy.context.temp_override(**view()):bpy.ops.ed.undo_push(message=label)

def setup():
    for obj in list(bpy.data.objects):bpy.data.objects.remove(obj,do_unlink=True)
    bpy.context.scene.hammerless.units_per_meter=1
    wall=cube('Wall',(10,2,10));c=cube('Cut',(2,4,4),True)
    for name in ('A','B'):wall.data.materials.append(bpy.data.materials.new(name))
    blockcut.sync(bpy.context)
    before=wall.data.session_uid
    blockcut.reset();blockcut.sync(bpy.context)
    assert wall.data.session_uid==before,'History invalidation rewrote an unchanged result'
    # The cutter's active material is an input even when slots stay identical.
    wall.active_material_index=1
    blockcut.recut(bpy.context,1)
    assert wall.data.session_uid!=before
    assert any(p.material_index==1 for p in wall.data.polygons),'Cut face material did not change'
    for obj in bpy.context.selected_objects:obj.select_set(False)
    c.select_set(True);bpy.context.view_layer.objects.active=c
    checkpoint('Cut starting state')

def check_volume(want):
    wall=bpy.data.objects['Wall'];bm=bmesh.new();bm.from_mesh(wall.data)
    try:got=abs(bm.calc_volume())
    finally:bm.free()
    assert abs(got-want)<.01,(got,want)
    assert not blockcut.protected(wall) and not blockcut.last_error

def move():
    with bpy.context.temp_override(**view()):bpy.ops.transform.translate(value=(100,0,0))
    # Capture the native change before the asynchronous derived cut is updated.
    checkpoint('Native cutter move')

def history(redo=False):
    with bpy.context.temp_override(**view()):(bpy.ops.ed.redo if redo else bpy.ops.ed.undo)()

steps=[setup,lambda:check_volume(184),move]+[lambda:None]*5+[lambda:check_volume(200)]
steps += [history]+[lambda:None]*5+[lambda:check_volume(184)]
steps += [lambda:history(True)]+[lambda:None]*5+[lambda:check_volume(200)]
steps += [history]+[lambda:None]*5+[lambda:check_volume(184)]

def remove():
    c=bpy.data.objects['Cut']
    for obj in bpy.context.selected_objects:obj.select_set(False)
    c.select_set(True);bpy.context.view_layer.objects.active=c
    with bpy.context.temp_override(**view()):bpy.ops.object.delete()
    checkpoint('Native cutter deletion')

steps += [remove]+[lambda:None]*5+[lambda:check_volume(200)]
steps += [history]+[lambda:None]*5+[lambda:check_volume(184)]
steps += [lambda:history(True)]+[lambda:None]*5+[lambda:check_volume(200)]

def finish():
    print('HISTORY INPUTS PASS: no-op mesh identity, cut materials, native move/delete undo and redo',flush=True)
    os._exit(0)
steps += [finish]

def tick():
    try:steps[state['step']]();state['step']+=1
    except Exception:
        print('FAILED STEP',state['step'],flush=True);traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .1
bpy.app.timers.register(tick,first_interval=2)
