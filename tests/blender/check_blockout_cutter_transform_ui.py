"""Real input: pick one cutter brush, R/Z/90, then S/Z/2 without reselecting."""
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
from hammerless.blender import blockcut, blockgrid, blockworkspace as ws, drawbrush
bpy.context.preferences.view.show_splash=False
steps=[];state={'step':0}

def view():
    window=bpy.context.window_manager.windows[0]
    area=next(a for a in window.screen.areas if a.type=='VIEW_3D')
    return window,area,next(r for r in area.regions if r.type=='WINDOW')

def event(kind,value,x=-4,y=0):
    window,area,region=view()
    p=view3d_utils.location_3d_to_region_2d(region,area.spaces.active.region_3d,Vector((x,y,2)))
    window.event_simulate(kind,value,x=int(region.x+p.x),y=int(region.y+p.y))

def key(kind):return [lambda:event(kind,'PRESS'),lambda:event(kind,'RELEASE')]
def click():return [lambda:event('MOUSEMOVE','NOTHING'),lambda:event('LEFTMOUSE','PRESS'),lambda:event('LEFTMOUSE','RELEASE')]

def cube(name,loc,size,cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc)
    obj=bpy.context.object;obj.scale=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    (blockgrid.make_cutter if cutter else blockgrid.mark)(obj);obj.name=name
    return obj

def setup():
    for obj in list(bpy.data.objects):bpy.data.objects.remove(obj,do_unlink=True)
    bpy.context.scene.hammerless.units_per_meter=1;bpy.context.scene.hl_blockout.grid=1
    wall=cube('Wall',(0,0,0),(20,2,10))
    cutter=cube('Windows',(-4,0,0),(2,4,4),True);blockcut.set_owner(cutter,wall)
    extra=cube('Extra',(4,0,0),(2,4,4),True);ws.append_shape(cutter,extra,1)
    blockcut.sync(bpy.context)
    for obj in bpy.context.selected_objects:obj.select_set(False)
    window,area,region=view();rv=area.spaces.active.region_3d
    rv.view_perspective='ORTHO';rv.view_rotation=Quaternion((1,0,0,0));rv.view_location=Vector((0,0,0));rv.view_distance=24
    bpy.context.view_layer.update()
    with bpy.context.temp_override(window=window,area=area,region=region):bpy.ops.hammerless.shape_workspace('INVOKE_DEFAULT')

def selected():
    assert ws.active.owner().name=='Windows' and ws.active.subtract
    assert len(ws.active.selections)==1 and ws.active.selections[0]['source_index']==0

def dimensions(index):
    piece=blockcut.read(bpy.data.objects['Windows'],1)[0][index][2]
    points=[p for face in piece.faces for p in face]
    return tuple(round(max(p[i] for p in points)-min(p[i] for p in points),4) for i in range(3))

def rotated():
    assert ws.active.transform is None
    assert dimensions(0)==(4,2,4),dimensions(0)
    assert dimensions(1)==(2,4,4),dimensions(1)
    selected()
    print('CUTTER R/S UI rotate and retained selection PASS',flush=True)

def scaled():
    assert ws.active.transform is None
    assert dimensions(0)==(4,2,8),dimensions(0)
    assert dimensions(1)==(2,4,4),dimensions(1)
    selected()
    print('CUTTER R/S UI scale and retained selection PASS',flush=True)

steps += [setup]+key('LEFT_CTRL')+click()+key('TAB')+key('FOUR')+click()+[selected]
steps += key('R')+key('Z')+key('NINE')+key('ZERO')+key('RET')+[rotated]
steps += key('S')+key('Z')+key('TWO')+key('RET')+[scaled]
steps += key('TAB')+key('ESC')

def finish():
    assert ws.active is None and drawbrush._draw['op'] is None
    assert ws.overlay_error is None,ws.overlay_error
    print('CUTTER TRANSFORM UI PASS',flush=True);os._exit(0)
steps += [finish]

def tick():
    try:steps[state['step']]();state['step']+=1
    except Exception:
        print('STEP',state['step'],flush=True);traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .15
bpy.app.timers.register(tick,first_interval=2)
