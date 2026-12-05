"""Invalid extrusion/cut preview -> rejected click -> cancel -> undo/redo.

Uses a disposable scene and actual modal input; never saves a user file.
"""
import os,sys,traceback
from pathlib import Path
import bpy
from mathutils import Vector,Euler
from bpy_extras import view3d_utils
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockworkspace as ws,drawbrush,blockcut,blockgrid
bpy.context.preferences.view.show_splash=False
steps=[];state={'step':0,'round':0,'point':(0,0,4)}
COMMITTED='--committed' in sys.argv
CUTTER='--cutter' in sys.argv

def view():
    w=bpy.context.window_manager.windows[0]
    a=next(a for a in w.screen.areas if a.type=='VIEW_3D')
    return w,a,next(r for r in a.regions if r.type=='WINDOW')

def event(kind,value,**mods):
    w,a,r=view()
    p=view3d_utils.location_3d_to_region_2d(r,a.spaces.active.region_3d,Vector(state['point']))
    w.event_simulate(kind,value,x=round(r.x+p.x),y=round(r.y+p.y),**mods)

def key(kind,**mods):return [lambda:event(kind,'PRESS',**mods),lambda:event(kind,'RELEASE',**mods)]
def click():return [lambda:event('MOUSEMOVE','NOTHING'),lambda:event('LEFTMOUSE','PRESS'),lambda:event('LEFTMOUSE','RELEASE')]

def setup():
    for o in list(bpy.data.objects):bpy.data.objects.remove(o,do_unlink=True)
    bpy.context.scene.hammerless.units_per_meter=1;bpy.context.scene.hl_blockout.grid=1
    bpy.ops.mesh.primitive_cube_add(size=4,location=(0,0,2))
    o=bpy.context.object;o.name='Box';blockgrid.mark(o)
    material=bpy.data.materials.new('Face material');o.data.materials.append(material)
    if CUTTER:
        bpy.ops.mesh.primitive_cube_add(size=1,location=(0,0,2))
        c=bpy.context.object;c.scale=(1,8,1)
        bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
        blockgrid.make_cutter(c);blockcut.set_owner(c,o)
        blockcut.sync(bpy.context)
        c.hide_set(True);c.select_set(False);o.select_set(True);bpy.context.view_layer.objects.active=o
    w,a,r=view();rv=a.spaces.active.region_3d
    rv.view_perspective='ORTHO';rv.view_rotation=Euler((.8,0,.4)).to_quaternion()
    rv.view_location=Vector((0,0,2));rv.view_distance=16
    with bpy.context.temp_override(window=w,area=a,region=r):
        bpy.ops.ed.undo_push(message='Before test change')
        o.location.x=.125;bpy.context.view_layer.update()
        bpy.ops.ed.undo_push(message='Test change')
        bpy.ops.hammerless.shape_workspace('INVOKE_DEFAULT')

def valid():
    op=drawbrush._draw['op']
    assert op is not None and op.stage=='EDIT' and op.plan is not None
    state['mesh']=blockcut.fingerprint(bpy.data.objects['Box'])
def invalid():
    op=drawbrush._draw['op']
    assert op is not None and op.stage=='EDIT' and op.plan is None
    assert blockcut.fingerprint(bpy.data.objects['Box'])==state['mesh']
def cancelled():
    assert drawbrush._draw['op'] is None
    assert blockcut.fingerprint(bpy.data.objects['Box'])==state['mesh']
def survived():
    assert ws.active is not None and drawbrush._draw['op'] is None
    assert ws.overlay_error is None,ws.overlay_error
    assert drawbrush._draw['error'] is None,drawbrush._draw['error']
    state['round']+=1
    print('CANCEL UNDO survived',state['round'],flush=True)

def height(z):
    o=bpy.data.objects['Box']
    got=max((o.matrix_world@v.co).z for v in o.data.vertices)
    assert abs(got-z)<.01,(got,z)
    state['point']=(0,0,z)

steps += [setup]+key('TAB')
for iteration in range(12):
    if COMMITTED:
        steps += key('THREE')+click()+key('E')+key('Z')+key('TWO')+key('RET')+[lambda:height(6)]
    steps += key('THREE')+click()+key('E')+key('Z')+key('TWO')+[valid]
    steps += key('BACK_SPACE')+key('ZERO')+click()+[invalid]
    steps += key('RIGHTMOUSE')+[cancelled]+key('Z',ctrl=True)
    if COMMITTED:steps += [lambda:height(4)]
    steps += key('Z',ctrl=True,shift=True)+[survived]
    if COMMITTED:steps += [lambda:height(6)]+key('Z',ctrl=True)+[lambda:height(4)]
steps += key('TAB')+key('ESC')
def finish():
    assert ws.active is None
    print('CANCEL UNDO UI PASS',flush=True);os._exit(0)
steps += [finish]
def tick():
    try:
        steps[state['step']]();state['step']+=1
    except Exception:
        print('FAILED STEP',state['step'],'ROUND',state['round'],flush=True)
        traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .04
bpy.app.timers.register(tick,first_interval=2)
