"""Real V2 file: ordinary workspace entry, whole-object Apply, undo/redo/exit.

The supplied file is opened in an isolated test process and is never saved.
"""
import os,sys,traceback
from pathlib import Path
import bpy
from mathutils import Vector,Quaternion
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
path=sys.argv[sys.argv.index('--')+1]
bpy.ops.wm.open_mainfile(filepath=path,load_ui=False,use_scripts=False)
import hammerless
hammerless.register()
from hammerless.blender import blockcut,blockgrid,blocksession,blockworkspace as ws
bpy.context.scene.render.engine='BLENDER_WORKBENCH'
bpy.context.preferences.view.show_splash=False
state={'step':0};steps=[]

def view():
    w=bpy.context.window_manager.windows[0]
    a=next(a for a in w.screen.areas if a.type=='VIEW_3D')
    return w,a,next(r for r in a.regions if r.type=='WINDOW')

def event(kind,value,**mods):
    w,a,r=view()
    w.event_simulate(kind,value,x=r.x+r.width//2,y=r.y+r.height//2,**mods)

def key(kind,**mods):return [lambda:event(kind,'PRESS',**mods),lambda:event(kind,'RELEASE',**mods)]

def setup():
    o=bpy.data.objects['Brush.003']
    assert o.get('hl_hidden_brush')=='' and not o.hide_get(),'Expected original V2 hidden marker'
    assert blockcut.protected(o)
    state['fingerprint']=blockcut.fingerprint(o)
    state['cutters']={c.name for c in bpy.context.scene.objects if blockgrid.is_cutter(c)}
    state['own']={c.name for c in bpy.context.scene.objects if blockgrid.is_cutter(c) and blockcut.owns(c,o)}
    for obj in bpy.context.selected_objects:obj.select_set(False)
    o.select_set(True);bpy.context.view_layer.objects.active=o
    w,a,r=view();rv=a.spaces.active.region_3d
    points=[o.matrix_world@Vector(c) for c in o.bound_box]
    rv.view_perspective='ORTHO';rv.view_rotation=Quaternion((1,0,0,0))
    rv.view_location=sum(points,Vector())/8;rv.view_distance=75
    with bpy.context.temp_override(window=w,area=a,region=r):
        bpy.ops.hammerless.shape_workspace('INVOKE_DEFAULT')
    assert 'hl_hidden_brush' not in o,'Workspace must reconcile a visible whole object automatically'
    assert blockcut.fingerprint(o)==state['fingerprint']

def action():
    assert ws.active.owner().name=='Brush.003' and ws.available('APPLY_OBJECT_CUTS')
    w,a,r=view()
    with bpy.context.temp_override(window=w,area=a,region=r):
        bpy.ops.hammerless.shape_action(action='APPLY_OBJECT_CUTS')

def applied():
    o=bpy.data.objects['Brush.003']
    assert blockcut.source(o) is None and blockcut.fingerprint(o)==state['fingerprint']
    assert {c.name for c in bpy.context.scene.objects if blockgrid.is_cutter(c)}==state['cutters']-state['own']
    assert blocksession.target_valid(o,bpy.context)

def undone():
    o=bpy.data.objects['Brush.003']
    assert blockcut.source(o) is not None and blockcut.protected(o)
    assert blockcut.fingerprint(o)==state['fingerprint']
    assert {c.name for c in bpy.context.scene.objects if blockgrid.is_cutter(c)}==state['cutters']

def finish():
    assert ws.active is None and ws.overlay_error is None,ws.overlay_error
    print('SAVED V2 UI RECOVERY PASS: no file repair, entry/menu/apply/undo/redo/exit, exact visible geometry',flush=True)
    os._exit(0)

steps += [setup]+key('TAB')+key('RIGHTMOUSE')+[lambda:None]+key('ESC')+[action,lambda:None,applied]
steps += key('Z',ctrl=True)+[lambda:None,undone]+key('Z',ctrl=True,shift=True)+[lambda:None,applied]
steps += key('TAB')+key('ESC')+[finish]

def tick():
    try:steps[state['step']]();state['step']+=1
    except Exception:
        print('FAILED STEP',state['step'],flush=True);traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .2
bpy.app.timers.register(tick,first_interval=2)
