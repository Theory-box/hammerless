"""Real input: select a building cross-section through its back side, then G/X.

Run with --enable-event-simulate. No user scene or Blender instance is used.
"""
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


def context():
    window=bpy.context.window_manager.windows[0]
    area=next(a for a in window.screen.areas if a.type=='VIEW_3D')
    region=next(r for r in area.regions if r.type=='WINDOW')
    return window,area,region


def pixel(x,y):
    _window,area,region=context()
    p=view3d_utils.location_3d_to_region_2d(region,area.spaces.active.region_3d,Vector((x,y,2)))
    return int(region.x+p.x),int(region.y+p.y)


def event(kind,value,x=0,y=0,**mods):
    context()[0].event_simulate(kind,value,x=pixel(x,y)[0],y=pixel(x,y)[1],**mods)


def key(kind,**mods):
    return [lambda:event(kind,'PRESS',**mods),lambda:event(kind,'RELEASE',**mods)]


def drag(a,b,**mods):
    return [lambda:event('MOUSEMOVE','NOTHING',*a,**mods),
            lambda:event('LEFTMOUSE','PRESS',*a,**mods),
            lambda:event('MOUSEMOVE','NOTHING',*b,**mods),
            lambda:event('LEFTMOUSE','RELEASE',*b,**mods)]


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
    a=cube('Building',-2);b=cube('Wing',2)
    ws.append_shape(a,b,1)
    hidden=cube('Hidden',2);hidden.hide_set(True);state['hidden']=blockcut.fingerprint(hidden)
    outside=cube('Outside',2);outside.hide_set(True)
    state['outside']=blockcut.fingerprint(outside)
    for o in bpy.context.selected_objects:o.select_set(False)
    a.select_set(True);bpy.context.view_layer.objects.active=a
    window,area,region=context()
    rv=area.spaces.active.region_3d
    rv.view_perspective='ORTHO';rv.view_rotation=Quaternion((1,0,0,0));rv.view_location=Vector((0,0,0));rv.view_distance=14
    bpy.context.view_layer.update()
    with bpy.context.temp_override(window=window,area=area,region=region):
        bpy.ops.hammerless.shape_workspace('INVOKE_DEFAULT')
    assert ws.active is not None


def selected(count):
    assert ws.active is not None,'workspace ended unexpectedly'
    assert len(ws.active.selections)==count,(len(ws.active.selections),count)
    assert all(item['hit'][0]=='Building' for item in ws.active.selections)


def moved():
    parts,_=blockcut.read(bpy.data.objects['Building'],1)
    ranges=sorted((round(min(p[0] for f in raw.faces for p in f),4),
                   round(max(p[0] for f in raw.faces for p in f),4)) for _s,_c,raw in parts)
    assert ranges==[(-4.0,2.0),(2.0,6.0)],ranges
    assert blockcut.fingerprint(bpy.data.objects['Hidden'])==state['hidden']
    assert blockcut.fingerprint(bpy.data.objects['Outside'])==state['outside']
    assert drawbrush._draw['op'] is None
    print('BOX UI cross-section move PASS',flush=True)


steps += [setup]+key('TAB')+key('ONE')
# One side of the first brush and all of the second, including back-side points.
steps += drag((-.15,-2.4),(4.4,2.4))+[lambda:selected(12)]
steps += key('G')+key('X')+key('TWO')+key('RET')+[moved]
# Replacement, additive, and subtractive rectangles.
steps += drag((-4.4,-2.4),(-3.6,2.4))+[lambda:selected(4)]
steps += drag((1.6,-2.4),(6.4,2.4),shift=True)+[lambda:selected(16)]
steps += drag((5.6,-2.4),(6.4,2.4),ctrl=True)+[lambda:selected(12),lambda:assert_add()]


def assert_add():
    assert not ws.active.subtract,'Ctrl box selection toggled cutters'


# Right-click cancels a rectangle without discarding the previous selection.
steps += [lambda:event('LEFTMOUSE','PRESS',-5,-3),lambda:event('MOUSEMOVE','NOTHING',7,3),
          lambda:event('RIGHTMOUSE','PRESS',7,3),lambda:event('RIGHTMOUSE','RELEASE',7,3),
          lambda:event('LEFTMOUSE','RELEASE',7,3),lambda:selected(12)]
steps += key('TAB')
steps += drag((-5,-3),(7,3))+[lambda:assert_objects()]


def assert_objects():
    assert {o.name for o in bpy.context.selected_objects}=={'Building'}


steps += key('ESC')


def finish():
    assert ws.active is None
    assert ws.overlay_error is None,ws.overlay_error
    assert drawbrush._draw['error'] is None,drawbrush._draw['error']
    print('BOX UI PASS: move, add, subtract, cancel, object scope and hidden exclusions',flush=True)
    os._exit(0)


steps += [finish]


def tick():
    try:
        steps[state['step']]();state['step']+=1
    except Exception:
        print('STEP',state['step'],flush=True);traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .15


bpy.app.timers.register(tick,first_interval=2)
