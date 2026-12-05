"""First placement input chooses one destination, including pinned grids/cutters.

Footprint/height are set deterministically after real mouse input; _place runs
the production append/cutter/undo path. No user file is opened.
"""
import os
import sys
import traceback
from pathlib import Path
import bpy
from mathutils import Vector, Quaternion
from bpy_extras import view3d_utils
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockcut, blockgrid, blockworkspace as ws, drawbrush, blocksession
bpy.context.preferences.view.show_splash=False
state={'step':0};steps=[]

def view():
    window=bpy.context.window_manager.windows[0]
    area=next(a for a in window.screen.areas if a.type=='VIEW_3D')
    return window,area,next(r for r in area.regions if r.type=='WINDOW')

def event(kind,value,x=0,y=0):
    window,area,region=view()
    p=view3d_utils.location_3d_to_region_2d(region,area.spaces.active.region_3d,Vector((x,y,2)))
    window.event_simulate(kind,value,x=int(region.x+p.x),y=int(region.y+p.y))

def key(kind):return [lambda:event(kind,'PRESS'),lambda:event(kind,'RELEASE')]
def click(x,y):return [lambda:event('MOUSEMOVE','NOTHING',x,y),lambda:event('LEFTMOUSE','PRESS',x,y),lambda:event('LEFTMOUSE','RELEASE',x,y)]
def op():return drawbrush._draw['op']
def count(name):return len(blockcut.read(bpy.data.objects[name],1)[0])

def setup():
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1;bpy.context.scene.hl_blockout.grid=1
    for name,x in (('A',-3),('B',3),('Outside',9)):
        bpy.ops.mesh.primitive_cube_add(size=2,location=(x,0,1))
        obj=bpy.context.object;obj.name=name;blockgrid.mark(obj)
    for obj in bpy.context.selected_objects:obj.select_set(False)
    for name in ('A','B'):bpy.data.objects[name].select_set(True)
    bpy.context.view_layer.objects.active=bpy.data.objects['A']
    window,area,region=view();rv=area.spaces.active.region_3d
    rv.view_perspective='ORTHO';rv.view_rotation=Quaternion((1,0,0,0));rv.view_location=Vector((2,0,0));rv.view_distance=26
    bpy.context.view_layer.update()
    with bpy.context.temp_override(window=window,area=area,region=region):bpy.ops.hammerless.shape_workspace('INVOKE_DEFAULT')

def locked(name):
    assert op() is not None and op().stage=='LINE'
    assert op().draw_target_locked and op().workspace_scope==name,(op().workspace_scope,name,op().d0,tuple(op().n),
        [(tuple(o.matrix_world @ v.co)) for o in [bpy.data.objects['B']] for v in o.data.vertices])

def commit(name,expected):
    locked(name)
    child=op();child.a1=child.a0+1;child.b1=child.b0+1;child.h=1
    window,area,region=view()
    with bpy.context.temp_override(window=window,area=area,region=region):child._place(bpy.context)
    assert count(name)==expected,(name,count(name),expected)
    assert op() is child and child.stage=='HOVER'
    assert ws.active.owner().name=='A'
    assert bpy.context.view_layer.objects.active.name=='A'
    print('DRAW OWNERSHIP append',name,'PASS',flush=True)

def pinned():
    # The plane came from A; that must not force all later starts into A.
    child=op()
    child.plane=dict(n=Vector((0,0,1)),u=Vector((1,0,0)),v=Vector((0,1,0)),
        d0=2,ou=0,ov=0,obj='A',index=0)

def cutter_members():
    for name in ('A','B'):
        blockgrid.make_cutter(bpy.data.objects[name]);bpy.data.objects['Cutter'].name=name
    ws.active.subtract=True;ws.active.visibility(bpy.context)
    ws.active.rebuild_dim(bpy.context)
    bpy.context.view_layer.update()

def stale_destination():
    locked('B')
    child=op();child.a1=child.a0+1;child.b1=child.b0+1;child.h=1
    before=count('A');bpy.data.objects['B'].hide_set(True)
    window,area,region=view()
    with bpy.context.temp_override(window=window,area=area,region=region):result=child._place(bpy.context)
    assert result=={'CANCELLED'} and op() is None
    assert count('A')==before,'invalid destination silently redirected to A'
    bpy.data.objects['B'].hide_set(False)

steps += [setup]+key('TAB')+key('D')+click(3,0)+[lambda:locked('B')]
# Moving the mouse over A after the start cannot change the chosen destination.
steps += [lambda:event('MOUSEMOVE','NOTHING',-3,0),lambda:commit('B',2),pinned]
steps += click(3.6,.5)+[lambda:commit('B',3)]
# Empty space on A's pinned plane falls back to primary A.
steps += click(0,3)+[lambda:commit('A',2)]
# The unselected object stays outside the editing group even as a placement surface.
steps += click(9,0)+[lambda:commit('A',3),lambda:assert_outside()]
steps += key('ESC')+[cutter_members]+key('D')
# Cutters are picked directly; default SOLID ray casting would miss this face.
steps += click(3,.5)+[lambda:commit('B',4)]
steps += click(3,-.5)+[stale_destination]+key('TAB')+key('ESC')

def assert_outside():assert count('Outside')==1

def finish():
    assert ws.active is None
    assert ws.overlay_error is None,ws.overlay_error
    assert drawbrush._draw['error'] is None,drawbrush._draw['error']
    print('DRAW OWNERSHIP UI PASS',flush=True);os._exit(0)
steps += [finish]

def tick():
    try:steps[state['step']]();state['step']+=1
    except Exception:
        print('STEP',state['step'],flush=True);traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .15
bpy.app.timers.register(tick,first_interval=2)
