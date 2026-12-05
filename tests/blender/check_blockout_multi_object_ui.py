"""Real modal input across separate objects: box move, faces, duplicate and scope."""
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
from hammerless.blender import blockgrid, blockcut, blockworkspace as ws, drawbrush
bpy.context.preferences.view.show_splash=False
steps=[]
state={'step':0}

def view():
    window=bpy.context.window_manager.windows[0]
    area=next(a for a in window.screen.areas if a.type=='VIEW_3D')
    return window,area,next(r for r in area.regions if r.type=='WINDOW')

def event(kind,value,x=0,y=0,**mods):
    window,area,region=view()
    p=view3d_utils.location_3d_to_region_2d(region,area.spaces.active.region_3d,Vector((x,y,2)))
    window.event_simulate(kind,value,x=int(region.x+p.x),y=int(region.y+p.y),**mods)

def key(kind,**mods):
    return [lambda:event(kind,'PRESS',**mods),lambda:event(kind,'RELEASE',**mods)]

def click(x,y,**mods):
    return [lambda:event('MOUSEMOVE','NOTHING',x,y,**mods),lambda:event('LEFTMOUSE','PRESS',x,y,**mods),
            lambda:event('LEFTMOUSE','RELEASE',x,y,**mods)]

def drag(a,b):
    return [lambda:event('MOUSEMOVE','NOTHING',*a),lambda:event('LEFTMOUSE','PRESS',*a),
            lambda:event('MOUSEMOVE','NOTHING',*b),lambda:event('LEFTMOUSE','RELEASE',*b)]

def cube(name,x):
    bpy.ops.mesh.primitive_cube_add(size=2,location=(x,0,1))
    obj=bpy.context.object;obj.name=name;obj.scale=(2,2,1)
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    blockgrid.mark(obj)
    return obj

def setup():
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    bpy.context.scene.hl_blockout.grid=1
    a=cube('A',-2);b=cube('B',2);c=cube('Outside',10)
    state['outside']=blockcut.fingerprint(c)
    hidden=cube('Hidden',2);hidden.hide_set(True);state['hidden']=blockcut.fingerprint(hidden)
    for owner,x in ((a,-2),(b,2),(c,10)):
        cutter=cube('Cut'+owner.name,x);cutter.location.y=8
        bpy.context.view_layer.update()
        blockgrid.make_cutter(cutter);cutter.name='Cut'+owner.name;blockcut.set_owner(cutter,owner);cutter.hide_set(True)
    for obj in bpy.context.selected_objects:obj.select_set(False)
    a.select_set(True);b.select_set(True);bpy.context.view_layer.objects.active=a
    window,area,region=view();rv=area.spaces.active.region_3d
    rv.view_perspective='ORTHO';rv.view_rotation=Quaternion((1,0,0,0));rv.view_location=Vector((2,0,0));rv.view_distance=22
    bpy.context.view_layer.update()
    with bpy.context.temp_override(window=window,area=area,region=region):bpy.ops.hammerless.shape_workspace('INVOKE_DEFAULT')

def scope():
    assert ws.active.owner().name=='A'
    assert {o.name for o in ws.active.owners()}=={'A','B'}
    assert not ws.active.accepts(bpy.data.objects['Outside'])

def baseline():
    # Let startup cutter synchronization finish before measuring edit isolation.
    for name in ('Outside','Hidden'):state[name.lower()]=blockcut.fingerprint(bpy.data.objects[name])

def selections(count):
    if len(ws.active.selections)!=count:
        window,area,region=view()
        with bpy.context.temp_override(window=window,area=area,region=region):
            for x in (-1,4):
                pixel=view3d_utils.location_3d_to_region_2d(region,area.spaces.active.region_3d,Vector((x,0,2)))
                origin=view3d_utils.region_2d_to_origin_3d(region,area.spaces.active.region_3d,pixel)
                direction=view3d_utils.region_2d_to_vector_3d(region,area.spaces.active.region_3d,pixel)
                got=blockgrid.cast(bpy.context,bpy.context.evaluated_depsgraph_get(),origin,direction,'SOLID',ws.active.accepts)
                print('PICK',x,tuple(pixel),tuple(origin),got[:4],getattr(got[4],'name',None),flush=True)
    assert len(ws.active.selections)==count,(len(ws.active.selections),count,ws.active.component,
        [(o.name, o.hide_get(),ws.active.accepts(o)) for o in bpy.context.scene.objects],
        [(n,bounds(n)) for n in ('A','B')])
    assert {item['hit'][0] for item in ws.active.selections}=={'A','B'}

def bounds(name):
    parts,_=blockcut.read(bpy.data.objects[name],1)
    return [(min(p[0] for f in raw.faces for p in f),max(p[0] for f in raw.faces for p in f),
             max(p[2] for f in raw.faces for p in f)) for _,_,raw in parts]

def moved():
    assert bounds('A')==[(-4,2,2)],bounds('A')
    assert bounds('B')==[(2,6,2)],bounds('B')
    assert blockcut.fingerprint(bpy.data.objects['Outside'])==state['outside']
    assert blockcut.fingerprint(bpy.data.objects['Hidden'])==state['hidden']
    assert drawbrush._draw['op'] is None
    print('MULTI OBJECT UI box move PASS',flush=True)

def extruded():
    for name in ('A','B'):
        parts=bounds(name)
        assert len(parts)==2 and max(p[2] for p in parts)==3,(name,parts)
    assert drawbrush._draw['op'] is None
    print('MULTI OBJECT UI extrusion PASS',flush=True)

def duplicated():
    assert sorted(bounds('A'))==[(-4,2,2),(6,12,2)],bounds('A')
    assert sorted(bounds('B'))==[(2,6,2),(12,16,2)],bounds('B')
    assert drawbrush._draw['op'] is None
    print('MULTI OBJECT UI duplicate PASS',flush=True)

def cutter_scope():
    assert ws.active.subtract
    assert not bpy.data.objects['CutA'].hide_get() and not bpy.data.objects['CutB'].hide_get()
    assert bpy.data.objects['CutOutside'].hide_get()
    assert ws.active.accepts(bpy.data.objects['CutA']) and ws.active.accepts(bpy.data.objects['CutB'])
    assert not ws.active.accepts(bpy.data.objects['CutOutside'])
    print('MULTI OBJECT UI local cutters PASS',flush=True)

def exited():
    assert ws.active.owner() is None
    assert not ws.active.subtract,'leaving Edit must return to Add'
    assert {o.name for o in bpy.context.selected_objects}=={'A','B'}
    assert bpy.context.view_layer.objects.active.name=='A'

steps += [setup]+key('TAB')+[scope,baseline]+key('ONE')+drag((-.15,-2.4),(6.4,2.4))+[lambda:selections(12)]
steps += key('G')+key('X')+key('TWO')+key('RET')+[moved,lambda:selections(12)]
steps += key('THREE')+click(-1,0)+click(4,0,shift=True)+[lambda:selections(2)]
steps += key('E')+key('Z')+key('ONE')+key('RET')+[extruded,lambda:selections(2)]
steps += key('Z',ctrl=True)+[moved]
steps += key('FOUR')+click(-1,0)+click(4,0,shift=True)+[lambda:selections(2)]
steps += key('D',shift=True)+key('X')+key('ONE')+key('ZERO')+key('RET')+[duplicated,lambda:selections(2)]
steps += key('Z',ctrl=True)+[moved]
steps += key('LEFT_CTRL')+[cutter_scope]
steps += key('TAB')+[exited]+key('ESC')

def finish():
    assert ws.active is None
    assert ws.overlay_error is None,ws.overlay_error
    assert drawbrush._draw['error'] is None,drawbrush._draw['error']
    print('MULTI OBJECT UI PASS',flush=True);os._exit(0)
steps += [finish]

def tick():
    try:steps[state['step']]();state['step']+=1
    except Exception:
        print('STEP',state['step'],flush=True);traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .15
bpy.app.timers.register(tick,first_interval=2)
