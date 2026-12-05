"""Contextual Join/Separate, whole-brush scope, local cuts and actual history."""
import os,sys,traceback
from pathlib import Path
from types import SimpleNamespace
import bpy,bmesh
from mathutils import Vector,Quaternion
from bpy_extras import view3d_utils
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockworkspace as ws,blockcut,blockgrid
steps=[];state={'step':0,'point':(-4,0,2)}

def view():
    w=bpy.context.window_manager.windows[0];a=next(a for a in w.screen.areas if a.type=='VIEW_3D')
    return w,a,next(r for r in a.regions if r.type=='WINDOW')

def event(kind,value,**mods):
    w,a,r=view();p=view3d_utils.location_3d_to_region_2d(r,a.spaces.active.region_3d,Vector(state['point']))
    w.event_simulate(kind,value,x=round(r.x+p.x),y=round(r.y+p.y),**mods)

def key(kind,**mods):return [lambda:event(kind,'PRESS',**mods),lambda:event(kind,'RELEASE',**mods)]
def click():return [lambda:event('MOUSEMOVE','NOTHING'),lambda:event('LEFTMOUSE','PRESS'),lambda:event('LEFTMOUSE','RELEASE')]

def cube(name,loc,size,cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc)
    o=bpy.context.object;o.scale=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    (blockgrid.make_cutter if cutter else blockgrid.mark)(o);o.name=name
    return o

def setup():
    for o in list(bpy.data.objects):bpy.data.objects.remove(o,do_unlink=True)
    bpy.context.scene.hammerless.units_per_meter=1
    a=cube('A',(-4,0,0),(4,4,4));b=cube('B',(4,0,0),(4,4,4))
    c=cube('Local',(0,0,0),(14,2,2),True);blockcut.set_owner(c,a)
    blockcut.sync(bpy.context);c.hide_set(True)
    for o in bpy.context.selected_objects:o.select_set(False)
    a.select_set(True);b.select_set(True);bpy.context.view_layer.objects.active=a
    w,area,r=view();rv=area.spaces.active.region_3d
    rv.view_perspective='ORTHO';rv.view_rotation=Quaternion((1,0,0,0));rv.view_location=Vector();rv.view_distance=24
    with bpy.context.temp_override(window=w,area=area,region=r):
        bpy.ops.ed.undo_push(message='Before join')
        bpy.ops.hammerless.shape_workspace('INVOKE_DEFAULT')

def actions():
    entries=[]
    def operator(*args,**kwargs):
        entry=SimpleNamespace(action='');entries.append(entry);return entry
    ws.HL_MT_shape_context.draw(SimpleNamespace(layout=SimpleNamespace(operator=operator)),bpy.context)
    return {entry.action for entry in entries}

def scope(join,separate):
    available=actions()
    assert ('JOIN' in available)==join,available
    assert ('SEPARATE' in available)==separate,available

def action(name):
    assert ws.available(name)
    w,a,r=view()
    with bpy.context.temp_override(window=w,area=a,region=r):bpy.ops.hammerless.shape_action(action=name)
    event('MOUSEMOVE','NOTHING')

def volume(o):
    bm=bmesh.new();bm.from_mesh(o.data)
    try:return abs(bm.calc_volume())
    finally:bm.free()

def joined():
    a=bpy.data.objects['A']
    assert bpy.data.objects.get('B') is None
    assert len(blockcut.read(a,1)[0])==2 and abs(volume(a)-96)<.01
    assert bpy.data.objects['Local'].get(blockcut.OWNER)==a
    scope(False,False)

def separated():
    a=bpy.data.objects['A']
    new=[o for o in bpy.context.scene.objects if blockgrid.is_blockout(o) and o!=a]
    assert len(new)==1,[o.name for o in new]
    assert abs(volume(a)-48)<.01 and abs(volume(new[0])-64)<.01
    assert new[0].get('hl_hidden_owner') is None
    assert sum(blockgrid.is_cutter(o) for o in bpy.context.scene.objects)==1
    assert blockcut.source(new[0]) is None
    state['separate']=new[0].name

def restored():
    assert bpy.data.objects.get('B') is not None
    assert abs(volume(bpy.data.objects['A'])-48)<.01
    assert abs(volume(bpy.data.objects['B'])-64)<.01

steps=[setup,lambda:scope(True,False),lambda:action('JOIN')]+[lambda:None]*4+[joined]
steps+=key('TAB')+[lambda:scope(False,False)]+key('THREE')+click()+[lambda:scope(False,False)]
steps+=key('FOUR')+click()+[lambda:scope(False,True),lambda:action('SEPARATE')]+[lambda:None]*4+[separated]
steps+=key('Z',ctrl=True)+[lambda:None]*4+[lambda:assert_joined()]

def assert_joined():
    assert len(blockcut.read(bpy.data.objects['A'],1)[0])==2
    assert abs(volume(bpy.data.objects['A'])-96)<.01
    assert bpy.data.objects.get(state['separate']) is None

steps+=key('Z',ctrl=True,shift=True)+[lambda:None]*4+[separated]
steps+=key('Z',ctrl=True)+[lambda:None]*4+key('Z',ctrl=True)+[lambda:None]*4+[restored]
steps+=key('TAB')+key('ESC')

def finish():
    assert ws.active is None
    print('STRUCTURE UI PASS: contextual menus, whole-brush-only Separate, no inherited local cutters, Join/Separate undo/redo',flush=True)
    os._exit(0)
steps += [finish]

def tick():
    try:steps[state['step']]();state['step']+=1
    except Exception:
        print('FAILED STEP',state['step'],flush=True);traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .08
bpy.app.timers.register(tick,first_interval=2)
