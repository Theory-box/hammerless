"""Real A/Alt+A events respect selection mode, owners, hidden objects and cutters."""
import os,sys,traceback
from pathlib import Path
import bpy
from mathutils import Vector,Quaternion
from bpy_extras import view3d_utils
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockworkspace as ws,blockgrid,blockcut,drawbrush
state={'step':0}

def view():
    w=bpy.context.window_manager.windows[0];a=next(a for a in w.screen.areas if a.type=='VIEW_3D')
    return w,a,next(r for r in a.regions if r.type=='WINDOW')

def event(kind,value,**mods):
    w,a,r=view();p=view3d_utils.location_3d_to_region_2d(r,a.spaces.active.region_3d,Vector((0,0,4)))
    w.event_simulate(kind,value,x=round(r.x+p.x),y=round(r.y+p.y),**mods)

def key(kind,**mods):return [lambda:event(kind,'PRESS',**mods),lambda:event(kind,'RELEASE',**mods)]

def setup():
    for o in list(bpy.data.objects):bpy.data.objects.remove(o,do_unlink=True)
    bpy.context.scene.hammerless.units_per_meter=1
    for name,loc in [('A',(0,0,0)),('Offscreen',(1000,0,0)),('Hidden',(20,0,0)),('Cutter',(30,0,0)),('Plain',(40,0,0))]:
        bpy.ops.mesh.primitive_cube_add(size=8,location=loc);o=bpy.context.object;o.name=name
        if name=='Cutter':blockgrid.make_cutter(o)
        elif name!='Plain':blockgrid.mark(o)
        if name=='Hidden':o.hide_set(True)
    for o in list(bpy.context.selected_objects):o.select_set(False)
    a=bpy.data.objects['A'];a.select_set(True);bpy.context.view_layer.objects.active=a
    w,area,r=view();rv=area.spaces.active.region_3d
    rv.view_perspective='ORTHO';rv.view_rotation=Quaternion((1,0,0,0));rv.view_location=Vector();rv.view_distance=20
    with bpy.context.temp_override(window=w,area=area,region=r):bpy.ops.hammerless.shape_workspace('INVOKE_DEFAULT')

def objects(names):
    assert {o.name for o in bpy.context.selected_objects}==set(names),[o.name for o in bpy.context.selected_objects]

def components(mode,count):
    op=ws.active
    assert op.component==mode and len(op.selections)==count,(mode,count,len(op.selections))
    assert all(s['hit'][0] in ('A','Offscreen') for s in op.selections)
    assert not ws.overlay_error,ws.overlay_error

def only_a():
    for o in list(bpy.context.selected_objects):o.select_set(False)
    o=bpy.data.objects['A'];o.select_set(True);bpy.context.view_layer.objects.active=o

def drawing():
    assert drawbrush._draw['op'] is not None
    assert not ws.active.selections,'A escaped the drawing modal into select-all'

steps=[setup]+key('A')+[lambda:objects(['A','Offscreen'])]+key('A',alt=True)+[lambda:objects([])]
steps+=key('A')+key('TAB')+key('A')+[lambda:components('CORNER',16)]
steps+=key('A',alt=True)+[lambda:components('CORNER',0)]+key('TWO')+key('A')+[lambda:components('EDGE',24)]
steps+=key('A',alt=True)+[lambda:components('EDGE',0)]+key('THREE')+key('A')+[lambda:components('SIDE',12)]
steps+=key('A',alt=True)+[lambda:components('SIDE',0)]+key('FOUR')+key('A')+[lambda:components('BRUSH',2)]
steps+=key('A',alt=True)+[lambda:components('BRUSH',0)]+key('TAB')+[only_a]+key('TAB')
steps+=key('ONE')+key('A')+[lambda:components('CORNER',8)]
steps+=key('A',alt=True)+key('D')+key('A')+[drawing]+key('ESC')+key('TAB')
steps+=key('LEFT_CTRL')+key('A')+[lambda:objects(['Cutter'])]+key('A',alt=True)+[lambda:objects([])]
steps+=key('LEFT_CTRL')+key('ESC')

def finish():
    assert ws.active is None
    print('SELECT ALL UI PASS: object/add/subtract, multi-owner components, hidden exclusion, offscreen inclusion, draw-modal isolation',flush=True)
    os._exit(0)
steps += [finish]

def tick():
    try:steps[state['step']]();state['step']+=1
    except Exception:
        print('FAILED STEP',state['step'],flush=True);traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .08
bpy.app.timers.register(tick,first_interval=2)
