"""Actual mode keys retain a quad's selection and reject partial face promotion."""
import os,sys,traceback
from pathlib import Path
import bpy
from mathutils import Vector,Quaternion
from bpy_extras import view3d_utils
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockworkspace as ws,blockgrid
steps=[];state={'step':0,'point':(0,0,4)}

def view():
    w=bpy.context.window_manager.windows[0];a=next(a for a in w.screen.areas if a.type=='VIEW_3D')
    return w,a,next(r for r in a.regions if r.type=='WINDOW')

def event(kind,value,**mods):
    w,a,r=view();p=view3d_utils.location_3d_to_region_2d(r,a.spaces.active.region_3d,Vector(state['point']))
    w.event_simulate(kind,value,x=round(r.x+p.x),y=round(r.y+p.y),**mods)

def key(kind):return [lambda:event(kind,'PRESS'),lambda:event(kind,'RELEASE')]
def click(**mods):return [lambda:event('MOUSEMOVE','NOTHING',**mods),lambda:event('LEFTMOUSE','PRESS',**mods),lambda:event('LEFTMOUSE','RELEASE',**mods)]

def setup():
    for obj in list(bpy.data.objects):bpy.data.objects.remove(obj,do_unlink=True)
    bpy.context.scene.hammerless.units_per_meter=1
    bpy.ops.mesh.primitive_cube_add(size=8);blockgrid.mark(bpy.context.object)
    w,a,r=view();rv=a.spaces.active.region_3d
    rv.view_perspective='ORTHO';rv.view_rotation=Quaternion((1,0,0,0));rv.view_location=Vector();rv.view_distance=20
    with bpy.context.temp_override(window=w,area=a,region=r):bpy.ops.hammerless.shape_workspace('INVOKE_DEFAULT')

def check(mode,count):
    op=ws.active
    assert op and op.component==mode and len(op.selections)==count,(mode,count,len(op.selections))
    assert all(item['key'][1]==mode for item in op.selections)
    assert not ws.overlay_error,ws.overlay_error
    if mode=='CORNER':
        assert len(op.selected_points)==count
        assert all(abs(p[2]-4)<.001 for p in op.selected_points)

steps=[setup]+key('TAB')+key('THREE')+click()+[lambda:check('SIDE',1)]
steps+=key('ONE')+[lambda:check('CORNER',4)]+key('TWO')+[lambda:check('EDGE',4)]
steps+=key('THREE')+[lambda:check('SIDE',1)]+key('ONE')+[lambda:check('CORNER',4)]
# Stay inside the ray-cast face but within the 12-pixel vertex hit radius even
# on large/high-resolution test displays.
steps+=[lambda:state.update(point=(-3.99,-3.99,4))]+click(shift=True)+[lambda:check('CORNER',3)]
steps+=key('THREE')+[lambda:check('SIDE',0)]+key('TAB')+key('ESC')

def finish():
    assert ws.active is None
    print('SELECTION MODES UI PASS: face/vertex/edge roundtrip; partial vertices do not select a face',flush=True)
    os._exit(0)
steps += [finish]

def tick():
    try:steps[state['step']]();state['step']+=1
    except Exception:
        print('FAILED STEP',state['step'],flush=True);traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .08
bpy.app.timers.register(tick,first_interval=2)
