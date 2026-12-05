"""Confirmed cutter face extension -> undo -> timer completion -> redo."""
import os,sys,traceback,inspect
from pathlib import Path
import bpy,bmesh
from mathutils import Vector,Euler
from bpy_extras import view3d_utils
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
SCENE=sys.argv[sys.argv.index('--scene')+1] if '--scene' in sys.argv else None
if SCENE:bpy.ops.wm.open_mainfile(filepath=SCENE,load_ui=False,use_scripts=False)
import hammerless
hammerless.register()
from hammerless.blender import blockworkspace as ws,drawbrush,blockcut,blockgrid,blocksession
bpy.context.preferences.view.show_splash=False
steps=[];state={'step':0,'point':(0,0,2),'rebuilds':0,'round':0}
UPM=bpy.context.scene.hammerless.units_per_meter if SCENE else 1
OFFSET=Vector((500,500,100)) if SCENE else Vector()
original_triangles=blockgrid.triangles
def checked_triangles(context):
    assert not any(f.function=='draw_persistent' for f in inspect.stack()),'Scene mesh rebuild inside draw callback'
    state['rebuilds']+=1
    return original_triangles(context)
blockgrid.triangles=checked_triangles

def view():
    w=bpy.context.window_manager.windows[0];a=next(a for a in w.screen.areas if a.type=='VIEW_3D')
    return w,a,next(r for r in a.regions if r.type=='WINDOW')
def event(kind,value,**mods):
    w,a,r=view();p=view3d_utils.location_3d_to_region_2d(r,a.spaces.active.region_3d,Vector(state['point'])/UPM+OFFSET)
    w.event_simulate(kind,value,x=round(r.x+p.x),y=round(r.y+p.y),**mods)
def key(kind,**mods):return [lambda:event(kind,'PRESS',**mods),lambda:event(kind,'RELEASE',**mods)]
def click():return [lambda:event('MOUSEMOVE','NOTHING'),lambda:event('LEFTMOUSE','PRESS'),lambda:event('LEFTMOUSE','RELEASE')]
def cube(name,size,cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=1,location=OFFSET)
    o=bpy.context.object;o.scale=Vector(size)/UPM;bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    (blockgrid.make_cutter if cutter else blockgrid.mark)(o);o.name=name
    return o
def setup():
    if not SCENE:
        for o in list(bpy.data.objects):bpy.data.objects.remove(o,do_unlink=True)
    bpy.context.scene.hammerless.units_per_meter=UPM;bpy.context.scene.hl_blockout.grid=1
    wall=cube('Audit.Wall',(20,4,12));c=cube('Audit.Cut',(4,8,4),True);blockcut.set_owner(c,wall)
    wall.data.materials.append(bpy.data.materials.new('Wall material'))
    blockcut.sync(bpy.context)
    for o in bpy.context.selected_objects:o.select_set(False)
    w,a,r=view();rv=a.spaces.active.region_3d
    rv.view_perspective='ORTHO';rv.view_rotation=Euler((.7,0,.25)).to_quaternion()
    rv.view_location=Vector((0,0,1))/UPM+OFFSET;rv.view_distance=26/UPM
    a.spaces.active.clip_start=.001
    with bpy.context.temp_override(window=w,area=a,region=r):bpy.ops.hammerless.shape_workspace('INVOKE_DEFAULT')
def volume(o):
    bm=bmesh.new();bm.from_mesh(o.data)
    try:return abs(bm.calc_volume())*UPM**3
    finally:bm.free()
def check(z):
    c=bpy.data.objects['Audit.Cut'];wall=bpy.data.objects['Audit.Wall']
    assert abs(max((c.matrix_world@v.co-OFFSET).z*UPM for v in c.data.vertices)-z)<.01
    assert abs(volume(wall)-(960-16*(z+2)))<.15,(volume(wall),z)
    assert not blockcut.protected(wall)
    assert ws.active and ws.active.subtract and drawbrush._draw['op'] is None
    assert not blockgrid._history_busy and not blockgrid.dirty()
    assert blockgrid._state['error'] is None,blockgrid._state['error']
    assert ws.overlay_error is None,ws.overlay_error
    state['point']=(0,0,z)
def round_done():
    state['round']+=1;print('CUTTER REDO survived',state['round'],flush=True)

steps += [setup]+key('LEFT_CTRL')+click()+key('TAB')+key('THREE')
for tool in ('G','E')*6:
    steps += click()+key(tool)+key('Z')+key('TWO')+key('RET')+[lambda:None]*5+[lambda:check(4)]
    steps += key('Z',ctrl=True)+[lambda:None]*5+[lambda:check(2)]
    steps += key('Z',ctrl=True,shift=True)+[lambda:None]*5+[lambda:check(4),round_done]
    steps += key('Z',ctrl=True)+[lambda:None]*5+[lambda:check(2)]
steps += key('TAB')+key('ESC')
def finish():
    assert ws.active is None and state['rebuilds']>10
    print('CUTTER REDO UI PASS',state,flush=True);os._exit(0)
steps += [finish]
def tick():
    try:steps[state['step']]();state['step']+=1
    except Exception:
        print('FAILED STEP',state['step'],flush=True);traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .05
bpy.app.timers.register(tick,first_interval=2)
