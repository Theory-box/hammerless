"""Stress actual saved-map cutters and receivers, never save the user file.

Commits use the tool's mesh writer; undo/redo uses actual workspace key input.
--addon-root permits comparing the installed version against a working fix.
"""
import os, sys, traceback
from pathlib import Path
import bpy
from mathutils import Vector, Euler

def argument(name, default=None):
    return sys.argv[sys.argv.index(name)+1] if name in sys.argv else default

sys.path.insert(0, argument('--addon-root', str(Path(__file__).resolve().parents[2])))
bpy.ops.wm.open_mainfile(filepath=argument('--scene'), load_ui=False, use_scripts=False)
import hammerless
hammerless.register()
from hammerless.blender import blockcut, blockedit, blockgrid, blockworkspace as ws
bpy.context.preferences.view.show_splash=False
steps=[]; state={'step':0,'round':0}
upm=bpy.context.scene.hammerless.units_per_meter

def view():
    w=bpy.context.window_manager.windows[0]
    a=next(a for a in w.screen.areas if a.type=='VIEW_3D')
    return w,a,next(r for r in a.regions if r.type=='WINDOW')

def event(key,value,**mods):
    w,a,r=view()
    w.event_simulate(key,value,x=r.x+r.width//2,y=r.y+r.height//2,**mods)

def key(kind,**mods):
    return [lambda:event(kind,'PRESS',**mods),lambda:event(kind,'RELEASE',**mods)]

def hashes():
    return {o.name:blockcut.fingerprint(o) for o in bpy.context.scene.objects
            if blockgrid.is_blockout(o) or blockgrid.is_cutter(o)}

def setup():
    for o in bpy.context.selected_objects:o.select_set(False)
    blockcut.sync(bpy.context)
    w,a,r=view();rv=a.spaces.active.region_3d
    rv.view_perspective='ORTHO';rv.view_rotation=Euler((.7,0,.25)).to_quaternion()
    rv.view_location=Vector((0,-2,1));rv.view_distance=24
    with bpy.context.temp_override(window=w,area=a,region=r):
        bpy.ops.ed.undo_push(message='Complex map starting state')
        bpy.ops.hammerless.shape_workspace('INVOKE_DEFAULT')
    state['cutters']=[o.name for o in bpy.context.scene.objects if blockgrid.is_cutter(o)]
    assert len(state['cutters'])>=2
    assert max(len(o.data.polygons) for o in bpy.context.scene.objects if blockgrid.is_blockout(o))>100

def commit(index):
    name=state['cutters'][index % len(state['cutters'])]
    o=bpy.data.objects[name]
    state['before']=hashes();state['name']=name
    print('COMMIT',index,name,'receiver',o.parent.name if o.parent else None,flush=True)
    parts,recs=blockcut.read(o,upm)
    sides=parts[0][0]
    normal,d,_=max(sides,key=lambda side:side[0][2])
    plan=blockedit.plan_move(parts,Vector(normal),d,16)
    assert plan is not None,name
    blockedit.write(o,plan[0],recs,upm)
    blockcut.sync(bpy.context)
    state['after']=hashes()
    assert state['before']!=state['after']
    w,a,r=view()
    with bpy.context.temp_override(window=w,area=a,region=r):
        bpy.ops.ed.undo_push(message='Extend real cutter '+name)

def check(which):
    got=hashes();expected=state[which]
    assert got==expected, (which,[n for n in expected if got.get(n)!=expected[n]])
    assert ws.active is not None and not ws.overlay_error,ws.overlay_error
    assert not blockgrid._state['error'],blockgrid._state['error']
    assert not blockcut.last_error,blockcut.last_error
    if which=='after':
        state['round']+=1;print('COMPLEX HISTORY survived',state['round'],state['name'],flush=True)

steps += [setup]+key('LEFT_CTRL')
for i in range(24):
    steps += [lambda i=i:commit(i)]+[lambda:None]*4
    steps += key('Z',ctrl=True)+[lambda:None]*5+[lambda:check('before')]
    steps += key('Z',ctrl=True,shift=True)+[lambda:None]*5+[lambda:check('after')]
    steps += key('Z',ctrl=True)+[lambda:None]*5+[lambda:check('before')]
steps+=key('ESC')

def finish():
    assert ws.active is None
    print('COMPLEX CUTTER HISTORY PASS',state['round'],flush=True);os._exit(0)
steps += [finish]

def tick():
    try:steps[state['step']]();state['step']+=1
    except Exception:
        print('FAILED STEP',state['step'],flush=True);traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .05
bpy.app.timers.register(tick,first_interval=2)
