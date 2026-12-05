"""Actual modal plane shortcuts, duplication, and scoped context-menu apply."""
import os,sys,traceback
from pathlib import Path
import bpy,bmesh
from mathutils import Vector,Quaternion
from bpy_extras import view3d_utils
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockgrid,blockcut,blockworkspace as ws,drawbrush
bpy.context.preferences.view.show_splash=False
steps=[];state={'step':0,'mouse':(-4,0,2)}

def view():
    win=bpy.context.window_manager.windows[0]
    area=next(a for a in win.screen.areas if a.type=='VIEW_3D')
    return win,area,next(r for r in area.regions if r.type=='WINDOW')

def event(kind,value,**mods):
    win,area,region=view()
    xy=view3d_utils.location_3d_to_region_2d(region,area.spaces.active.region_3d,Vector(state['mouse']))
    win.event_simulate(kind,value,x=int(region.x+xy.x),y=int(region.y+xy.y),**mods)

def key(kind,**mods):return [lambda:event(kind,'PRESS',**mods),lambda:event(kind,'RELEASE',**mods)]
def click():return [lambda:event('MOUSEMOVE','NOTHING'),lambda:event('LEFTMOUSE','PRESS'),lambda:event('LEFTMOUSE','RELEASE')]
def position(x,y,z=2):state['mouse']=(x,y,z)

def cube(name,loc,size,cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc)
    obj=bpy.context.object;obj.scale=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    (blockgrid.make_cutter if cutter else blockgrid.mark)(obj);obj.name=name
    return obj

def setup(cuts=False,snap=False):
    for o in list(bpy.data.objects):bpy.data.objects.remove(o,do_unlink=True)
    bpy.context.scene.hammerless.units_per_meter=1;bpy.context.scene.hl_blockout.grid=1
    a=cube('A',(-4,0,0),(4,4,4))
    if snap:cube('Snap target',(6.25,3.5,6),(2,2,2))
    if cuts:
        b=cube('B',(4,0,0),(4,4,4));ws.append_shape(a,b,1)
        c=cube('Shared',(0,0,0),(14,2,2),True);blockcut.set_owner(c,a)
        blockcut.sync(bpy.context)
    for o in bpy.context.selected_objects:o.select_set(False)
    a.select_set(True);bpy.context.view_layer.objects.active=a
    win,area,region=view();rv=area.spaces.active.region_3d
    rv.view_perspective='ORTHO';rv.view_rotation=Quaternion((1,0,0,0));rv.view_location=Vector((0,2,0));rv.view_distance=30
    bpy.context.view_layer.update()
    with bpy.context.temp_override(window=win,area=area,region=region):bpy.ops.hammerless.shape_workspace('INVOKE_DEFAULT')
    position(-4,0)

def bounds():
    return [(tuple(min(p[i] for f in raw.faces for p in f) for i in range(3)),
             tuple(max(p[i] for f in raw.faces for p in f) for i in range(3)))
            for _s,_c,raw in blockcut.read(bpy.data.objects['A'],1)[0]]

def close(a,b):assert (Vector(a)-Vector(b)).length<.01,(a,b)
def moved():
    close(bpy.data.objects['A'].location,(-2,2,0));assert ws.active.transform is None
def scaled():
    lo,hi=bounds()[0];close(Vector(hi)-Vector(lo),(8,8,4))
def child_moved():
    assert drawbrush._draw['op'] is None
    lo,hi=bounds()[0];close(lo,(-5,-1,-2));close(hi,(3,7,2))
    assert len(ws.active.selections)==1
def duplicated():
    assert len(bounds())==2,bounds()
    close(bounds()[1][0],(-1,3,-2));close(bounds()[1][1],(7,11,2))
    assert len(ws.active.selections)==1
    print('PLANE UI PASS: object move/scale and brush move/duplicate with Shift+Z',flush=True)

steps += [setup]+key('G')+key('Z',shift=True)+key('TWO')+key('RET')+[moved]
steps += key('S')+key('Z',shift=True)+key('TWO')+key('RET')+[scaled]
steps += [lambda:position(-2,2)]+key('TAB')+key('FOUR')+click()
steps += key('G')+key('Z',shift=True)+key('ONE')+key('RET')+[child_moved]
steps += key('D',shift=True)+key('Z',shift=True)+key('FOUR')+key('RET')+[duplicated]
def snapped():
    close(bpy.data.objects['A'].location,(5.25,2.5,0))
    assert not ws.active.subtract
    print('PLANE UI Ctrl snap PASS: off-grid vertex, excluded Z preserved',flush=True)
steps += key('TAB')+key('ESC')+[lambda:setup(snap=True)]
steps += key('G')+key('Z',shift=True)+[lambda:position(5.35,2.6,7),lambda:event('MOUSEMOVE','NOTHING',ctrl=True)]
steps += key('RET',ctrl=True)+[snapped]+key('ESC')+[lambda:setup(True)]

def volume(mesh):
    bm=bmesh.new();bm.from_mesh(mesh)
    try:return abs(bm.calc_volume())
    finally:bm.free()
def action():
    assert ws.available('APPLY_CUTS')
    win,area,region=view()
    with bpy.context.temp_override(window=win,area=area,region=region):bpy.ops.hammerless.shape_action(action='APPLY_CUTS')
def partial_applied():
    a=bpy.data.objects['A']
    assert abs(volume(a.data)-96)<.01
    assert abs(volume(blockcut.source(a))-112)<.01
    assert bpy.data.objects.get('Shared') is not None
def all_applied():
    a=bpy.data.objects['A']
    assert abs(volume(a.data)-96)<.01
    assert blockcut.source(a) is None and bpy.data.objects.get('Shared') is None
    print('APPLY UI PASS: right-click menu, brush scope then object scope',flush=True)

steps += key('TAB')+key('FOUR')+click()
steps += key('RIGHTMOUSE')+[lambda:None]+key('ESC')+[action,lambda:None,partial_applied]
steps += key('TAB')+key('RIGHTMOUSE')+[lambda:None]+key('ESC')+[action,lambda:None,all_applied]
def undone():
    assert blockcut.source(bpy.data.objects['A']) is not None
    assert bpy.data.objects.get('Shared') is not None
    assert not ws.active.subtract
steps += key('Z',ctrl=True)+[lambda:None,undone]+key('Z',ctrl=True,shift=True)+[lambda:None,all_applied]
steps += key('ESC')
def protected_setup():
    setup(True)
    a=bpy.data.objects['A']
    for v in a.data.vertices:
        if v.co.z < -1.9:v.co.z-=1
    a.data.update();assert blockcut.protected(a)
    state['protected_fingerprint']=blockcut.fingerprint(a)
    bpy.ops.ed.undo_push(message='Protected visible edit')
def recover():
    assert ws.active.owner() is not None and ws.active.component=='CORNER'
    assert not ws.active.selections
    assert ws.available('APPLY_OBJECT_CUTS')
    win,area,region=view()
    with bpy.context.temp_override(window=win,area=area,region=region):
        bpy.ops.hammerless.shape_action(action='APPLY_OBJECT_CUTS')
def stale_action():
    # An invalidated popup selection must not become an owner-wide apply.
    op=ws.active;a=bpy.data.objects['A']
    op.selections=[dict(hit=(a.name,(0,0,0),(0,0,1)),key=(a.name,'CORNER',(0,0,0)),
        mouse=(0,0),points=[(0,0,0)],face=0,lines=[],fill=[])]
    op.remember_selection(bpy.context)
    op.pending='APPLY_OBJECT_CUTS'
    co=a.data.vertices[0].co.copy();a.data.vertices[0].co.x+=.25;a.data.update()
    assert not op.validate_selection(bpy.context)
    assert op.pending is None and not op.selections
    a.data.vertices[0].co=co;a.data.update()
    assert blockcut.fingerprint(a)==state['protected_fingerprint']
def recovered():
    a=bpy.data.objects['A']
    assert blockcut.source(a) is None
    assert blockcut.fingerprint(a)==state['protected_fingerprint']
    assert bpy.data.objects.get('Shared') is None
def recovery_undone():
    a=bpy.data.objects['A']
    assert blockcut.source(a) is not None and blockcut.protected(a)
    assert blockcut.fingerprint(a)==state['protected_fingerprint']
    assert bpy.data.objects.get('Shared') is not None
steps += [protected_setup]+key('TAB')+[stale_action]+key('RIGHTMOUSE')+[lambda:None]+key('ESC')+[recover,lambda:None,recovered]
steps += key('Z',ctrl=True)+[lambda:None,recovery_undone]+key('Z',ctrl=True,shift=True)+[lambda:None,recovered]
steps += key('TAB')+key('ESC')
def finish():
    assert ws.active is None and drawbrush._draw['op'] is None
    assert ws.overlay_error is None,ws.overlay_error
    assert ws.menu_draws>=2
    print('PLANE/APPLY UI PASS: protected whole-object recovery from vertex mode and undo/redo included',flush=True);os._exit(0)
steps += [finish]
def tick():
    try:steps[state['step']]();state['step']+=1
    except Exception:
        print('STEP',state['step'],flush=True);traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .15
bpy.app.timers.register(tick,first_interval=2)
