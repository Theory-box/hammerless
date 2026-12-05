"""Native floor clearance uses map-scaled eye height; preference always restores."""
import math,os,sys,traceback
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import bpy
from mathutils import Vector,Euler
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockworkspace as ws,blockgrid
state={'step':0};steps=[]

def view():
    w=bpy.context.window_manager.windows[0];a=next(a for a in w.screen.areas if a.type=='VIEW_3D')
    return w,a,next(r for r in a.regions if r.type=='WINDOW')

def event(kind,value):
    w,a,r=view();w.event_simulate(kind,value,x=r.x+r.width//2,y=r.y+r.height//2)

def key(kind):return [lambda:event(kind,'PRESS'),lambda:event(kind,'RELEASE')]

def setup():
    for o in list(bpy.data.objects):bpy.data.objects.remove(o,do_unlink=True)
    bpy.ops.mesh.primitive_plane_add(size=100);blockgrid.mark(bpy.context.object)
    p=bpy.context.preferences.inputs.walk_navigation
    p.view_height=3.456;p.use_gravity=True
    state['preference']=p.view_height
    w,a,r=view()
    with bpy.context.temp_override(window=w,area=a,region=r):bpy.ops.hammerless.shape_workspace('INVOKE_DEFAULT')

def configure(system,scale,upm,hull):
    s=bpy.context.scene;s.unit_settings.system=system;s.unit_settings.scale_length=scale
    s.hammerless.units_per_meter=upm;s.hl_blockout.player_height=hull
    expected=(hull-9)/upm;state['expected']=expected
    rv=view()[1].spaces.active.region_3d
    rv.view_perspective='PERSP';rv.view_rotation=Euler((math.pi/2,0,0)).to_quaternion()
    rv.view_distance=10
    # Begin a little above the target floor clearance; native gravity settles.
    rv.view_location=Vector((0,0,expected+.2))-(rv.view_rotation@Vector((0,0,rv.view_distance)))

def preference():
    assert bpy.context.preferences.inputs.walk_navigation.view_height==state['preference']

def settled():
    preference()
    assert ws.navigation_active(bpy.context)
    z=view()[1].spaces.active.region_3d.view_matrix.inverted().translation.z
    assert abs(z-state['expected'])<.002,(z,state['expected'])
    print('FLOOR HEIGHT',bpy.context.scene.unit_settings.system,bpy.context.scene.unit_settings.scale_length,z,flush=True)

def returned():
    preference();assert not ws.navigation_active(bpy.context)

def failure_restore():
    w,a,r=view()
    fake=SimpleNamespace(ops=SimpleNamespace(view3d=SimpleNamespace(walk=lambda _: {'CANCELLED'})))
    with bpy.context.temp_override(window=w,area=a,region=r):
        with patch.object(ws,'bpy',fake):
            assert ws.invoke_player_walk(bpy.context)=={'CANCELLED'}
        preference()
        def refuse(_):raise RuntimeError('injected refusal')
        fake.ops.view3d.walk=refuse
        with patch.object(ws,'bpy',fake):
            try:ws.invoke_player_walk(bpy.context)
            except RuntimeError:pass
            else:raise AssertionError('expected refusal')
        preference()

steps=[setup]
for system,scale,upm,hull,exit_key in [('NONE',.01,52.49,71,'LEFTMOUSE'),('METRIC',.1,39.37,71,'ESC'),
                                    ('IMPERIAL',2,64,80,'LEFTMOUSE')]:
    steps+=[lambda system=system,scale=scale,upm=upm,hull=hull:configure(system,scale,upm,hull)]
    steps+=key('TWO')+[preference,lambda:event('W','PRESS')]+[lambda:None]*12+[lambda:event('W','RELEASE'),settled]+key(exit_key)+[returned]
steps+=[failure_restore]+key('THREE')+[preference]+key('ESC')+[returned]+key('ESC')

def finish():
    assert ws.active is None;preference()
    print('WALK HEIGHT UI PASS: native floor clearance, None/Metric/Imperial scale, custom player height, immediate preference restore, confirm/cancel/refusal/error, Fly untouched',flush=True)
    os._exit(0)
steps += [finish]

def tick():
    try:steps[state['step']]();state['step']+=1
    except Exception:
        print('FAILED STEP',state['step'],flush=True);traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .10
bpy.app.timers.register(tick,first_interval=2)
