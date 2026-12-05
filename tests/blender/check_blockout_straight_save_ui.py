"""Straight drawing on an angled face grid, and native Save during previews."""
import os,sys,traceback,uuid
from pathlib import Path
import bpy
from mathutils import Vector,Quaternion
from bpy_extras import view3d_utils
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockworkspace as ws,drawbrush,blockgrid
bpy.context.preferences.view.show_splash=False
steps=[];state={'step':0,'point':Vector((0,0,0)),'saves':0}
path=Path(__file__).resolve().parents[4]/'outputs'/('audit-save-'+uuid.uuid4().hex+'.blend')
def saved(*args):state['saves']+=1
bpy.app.handlers.save_post.append(saved)
def view():
    w=bpy.context.window_manager.windows[0];a=next(a for a in w.screen.areas if a.type=='VIEW_3D')
    return w,a,next(r for r in a.regions if r.type=='WINDOW')
def event(kind,value,**mods):
    w,a,r=view();p=view3d_utils.location_3d_to_region_2d(r,a.spaces.active.region_3d,state['point'])
    w.event_simulate(kind,value,x=round(r.x+p.x),y=round(r.y+p.y),**mods)
def key(kind,**mods):return [lambda:event(kind,'PRESS',**mods),lambda:event(kind,'RELEASE',**mods)]
def click():return [lambda:event('MOUSEMOVE','NOTHING'),lambda:event('LEFTMOUSE','PRESS'),lambda:event('LEFTMOUSE','RELEASE')]
def setup():
    for o in list(bpy.data.objects):bpy.data.objects.remove(o,do_unlink=True)
    bpy.context.scene.hammerless.units_per_meter=1;bpy.context.scene.hl_blockout.grid=1
    bpy.ops.mesh.primitive_cube_add(size=2,location=(0,0,-1))
    o=bpy.context.object;o.name='Base';o.scale=(6,6,1);o.rotation_euler.z=.5235987756
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True);blockgrid.mark(o)
    w,a,r=view();rv=a.spaces.active.region_3d
    rv.view_perspective='ORTHO';rv.view_rotation=Quaternion((1,0,0,0));rv.view_location=Vector();rv.view_distance=24
    with bpy.context.temp_override(window=w,area=a,region=r):
        bpy.ops.wm.save_as_mainfile(filepath=str(path),check_existing=False)
        bpy.ops.hammerless.shape_workspace('INVOKE_DEFAULT')
    bpy.context.scene['save_marker']=1
def saving(count,stage=None):
    assert state['saves']==count,(state['saves'],count)
    assert ws.active and not ws.active.subtract
    if stage:assert drawbrush._draw['op'] and drawbrush._draw['op'].stage==stage
def aim(du,dv):
    op=drawbrush._draw['op'];u,v=op.base[:2]
    state['point']=(u*(op.pa+du)+v*(op.pb+dv)+op.n*op.d0)/op.upm
    event('MOUSEMOVE','NOTHING')
def straight(enabled,axis):
    op=drawbrush._draw['op'];assert op.straight_line==enabled
    da,db=op.qa-op.pa,op.qb-op.pb
    if enabled:
        assert abs(db if axis=='U' else da)<1e-6,(da,db)
        assert abs(da if axis=='U' else db)>3
    else:assert min(abs(da),abs(db))>.5,(da,db)

steps += [setup]+key('S',ctrl=True)+[lambda:saving(2)]
steps += key('D')+click()+[lambda:aim(5,1)]+key('A')+[lambda:straight(True,'U')]
steps += key('A')+[lambda:straight(False,'U')]+key('A')+[lambda:aim(1,5),lambda:straight(True,'V')]
steps += [lambda:bpy.context.scene.__setitem__('save_marker',2)]+key('S',ctrl=True)+[lambda:saving(3,'LINE')]
steps += key('RIGHTMOUSE')+[lambda:state.__setitem__('point',Vector())]+click()+key('TAB')+key('THREE')+click()
steps += key('E')+key('Z')+key('TWO')
steps += [lambda:bpy.context.scene.__setitem__('save_marker',3)]+key('S',ctrl=True)+[lambda:saving(4,'EDIT')]
steps += key('RIGHTMOUSE')+key('TAB')+key('ESC')
def finish():
    assert ws.active is None and drawbrush._draw['op'] is None
    assert ws.overlay_error is None and blockgrid._state['error'] is None
    bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False,use_scripts=False)
    assert bpy.context.scene['save_marker']==3
    assert len(bpy.data.objects)==1 and len(bpy.data.objects['Base'].data.polygons)==6
    path.unlink()
    backup=path.with_suffix('.blend1')
    if backup.exists():backup.unlink()
    print('STRAIGHT/SAVE UI PASS: rotated grid U/V lock; Save in selection, drawing, extrusion; only confirmed geometry persisted',flush=True)
    os._exit(0)
steps += [finish]
def tick():
    try:steps[state['step']]();state['step']+=1
    except Exception:
        print('FAILED STEP',state['step'],flush=True);traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .12
bpy.app.timers.register(tick,first_interval=2)
