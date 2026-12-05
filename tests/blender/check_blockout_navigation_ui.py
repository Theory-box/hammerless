"""Native Walk/Fly from Object scope; camera, selection, overlays and return path."""
import os,sys,traceback
from pathlib import Path
from unittest.mock import patch
import bpy
from mathutils import Vector,Quaternion
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockworkspace as ws,blockgrid,drawbrush
state={'step':0};steps=[]

def view():
    w=bpy.context.window_manager.windows[0];a=next(a for a in w.screen.areas if a.type=='VIEW_3D')
    return w,a,next(r for r in a.regions if r.type=='WINDOW')

def event(kind,value,**mods):
    w,a,r=view();w.event_simulate(kind,value,x=r.x+r.width//2,y=r.y+r.height//2,**mods)

def key(kind,**mods):return [lambda:event(kind,'PRESS',**mods),lambda:event(kind,'RELEASE',**mods)]

def matrix():return view()[1].spaces.active.region_3d.view_matrix.copy()
def difference(a,b):return max(abs(a[i][j]-b[i][j]) for i in range(4) for j in range(4))

def setup():
    for o in list(bpy.data.objects):bpy.data.objects.remove(o,do_unlink=True)
    bpy.context.scene.hammerless.units_per_meter=1
    bpy.ops.mesh.primitive_cube_add(size=4);blockgrid.mark(bpy.context.object)
    state['object']=bpy.context.object
    w,a,r=view();rv=a.spaces.active.region_3d
    rv.view_perspective='PERSP';rv.view_rotation=Quaternion((1,0,0,0));rv.view_location=Vector();rv.view_distance=20
    bpy.context.preferences.inputs.walk_navigation.use_gravity=False
    with bpy.context.temp_override(window=w,area=a,region=r):bpy.ops.hammerless.shape_workspace('INVOKE_DEFAULT')
    state['workspace']=ws.active

def remember():
    state['before']=matrix();state['menus']=ws.menu_draws
    assert ws.active.selected_fill and ws.active.selected_lines
    # A populated hover must also be suppressed. Starting navigation clears it.
    ws.active.hover_fill=list(ws.active.selected_fill);ws.active.hover_lines=list(ws.active.selected_lines)

def highlighted(want):
    w,a,r=view();batches=[]
    original=ws.batch_for_shader
    def tracked(shader,kind,*args,**kwargs):
        batches.append(kind);return original(shader,kind,*args,**kwargs)
    with bpy.context.temp_override(window=w,area=a,region=r),patch.object(ws,'batch_for_shader',tracked):
        ws.draw_scope()
    assert bool(batches)==want,(want,batches)
    assert not ws.overlay_error,ws.overlay_error

def running(kind):
    w,a,r=view()
    ids=[o.bl_idname for o in w.modal_operators]
    assert 'VIEW3D_OT_'+kind in ids,ids
    with bpy.context.temp_override(window=w,area=a,region=r):assert ws.navigation_active(bpy.context)
    assert ws.active is state['workspace'] and ws.active.owner() is None
    assert ws.active.selected_fill and ws.active.selected_lines,'selection was erased to hide it'
    assert not ws.active.hover_fill and not ws.active.hover_lines
    assert set(bpy.context.selected_objects)=={state['object']}
    assert not drawbrush._draw['op']
    highlighted(False)
    with bpy.context.temp_override(window=w,area=a,region=r):
        blockgrid.draw_persistent()  # grid keeps its own independent draw handler

def moved():
    state['moved']=matrix()
    assert difference(state['before'],state['moved'])>.0001,'native navigation did not move the view'

def returned(confirm):
    w,a,r=view()
    assert not any(o.bl_idname in ('VIEW3D_OT_walk','VIEW3D_OT_fly') for o in w.modal_operators)
    assert ws.active is state['workspace'] and ws.active.owner() is None
    assert set(bpy.context.selected_objects)=={state['object']},'finish click changed selection'
    assert ws.menu_draws==state['menus'],'cancel click opened workspace menu'
    if confirm:assert difference(state['before'],matrix())>.0001,'confirm restored the old view'
    else:assert difference(state['before'],matrix())<.0001,'cancel failed to restore native view'
    highlighted(True)
    assert not ws.overlay_error,ws.overlay_error

steps=[setup]
for number,kind,exit_key,confirm in [('TWO','walk','LEFTMOUSE',True),('TWO','walk','ESC',False),
                                    ('THREE','fly','LEFTMOUSE',True),('THREE','fly','RIGHTMOUSE',False)]:
    steps+=[remember]+key(number)+[lambda kind=kind:running(kind)]
    steps+=[lambda:event('W','PRESS')]+[lambda:None]*4+[lambda:event('W','RELEASE'),moved]
    steps+=key(exit_key)+[lambda confirm=confirm:returned(confirm)]
# Edit number keys must still choose edges/faces, and drawing keys choose shapes.
steps+=key('TAB')+key('TWO')+[lambda:check_edit('EDGE')]+key('THREE')+[lambda:check_edit('SIDE')]+key('TAB')
steps+=key('D')+key('TWO')+[lambda:check_draw('POLYGON')]+key('THREE')+[lambda:check_draw('ARCH')]+key('ESC')+key('ESC')

def check_edit(component):
    assert ws.active.owner() is not None and ws.active.component==component
    assert not ws.navigation_active(bpy.context)

def check_draw(shape):
    op=drawbrush._draw['op'];assert op and op.shape==shape,(op.shape if op else None,shape)
    assert not ws.navigation_active(bpy.context)

def finish():
    assert ws.active is None
    print('NAVIGATION UI PASS: native Walk/Fly movement, confirm/cancel view, highlight hiding/restoration, selection preservation, Edit/Draw number keys',flush=True)
    os._exit(0)
steps += [finish]

def tick():
    try:steps[state['step']]();state['step']+=1
    except Exception:
        print('FAILED STEP',state['step'],flush=True);traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .10
bpy.app.timers.register(tick,first_interval=2)
