"""Plane masks, grid/numeric/surface snapping, and geometric constraint validity."""
import os
import sys
import traceback
from pathlib import Path
from types import SimpleNamespace
import bpy
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender.blocktransform import TransformSession, AXES, constraint_name, constrain_vector
from hammerless.blender import blockedit, drawbrush

def close(a,b):assert (Vector(a)-Vector(b)).length<1e-5,(tuple(a),tuple(b))
def key(axis,shift=False):return SimpleNamespace(type=axis,shift=shift)

try:
    raw=Vector((3.3,5.7,7.1))
    expected={'X':(0,6,8),'Y':(4,0,8),'Z':(4,6,0)}
    for name,normal in AXES.items():
        session=TransformSession([],'MOVE',4,8,(0,0))
        session.input(key(name,True))
        assert session.plane and session.axis==name
        assert constraint_name(name,True)==''.join(k for k in 'XYZ' if k!=name)
        session.update(normal*100,-normal,(0,0))
        session.update(normal*100+raw,-normal,(30,40))
        close(session.matrix.translation,expected[name])
        session.update(normal*100+raw,-normal,(30,40),True)
        close(session.matrix.translation,constrain_vector(raw,name,True))
        session.snap_to(session.pivot+raw)
        close(session.matrix.translation,constrain_vector(raw,name,True))
        assert not session.error
        session.numeric='8';session.update(normal*100,-normal,(0,0))
        close(session.matrix.translation,constrain_vector(Vector((2,2,2)),name,True))
        # Switching axis/plane semantics does not accidentally clear the constraint.
        session.input(key(name));assert session.axis==name and not session.plane
        session.input(key(name,True));assert session.axis==name and session.plane
        session.input(key(name,True));assert session.axis is None and not session.plane

        scale=TransformSession([],'SCALE',4,8,(0,0));scale.input(key(name,True));scale.set_value(2)
        close(scale.matrix.to_scale(),tuple(1 if k==name else 2 for k in 'XYZ'))
        rotate=TransformSession([],'ROTATE',4,8,(0,0));rotate.input(key(name,True))
        assert rotate.axis==name and not rotate.plane

        anchor=Vector((1,2,3))
        child=SimpleNamespace(constraint_axis=name,constraint_plane=True,constraint_value='',
            ed={'loc':anchor},upm=4,grid=8,
            _ray=lambda *args,n=normal:(anchor+n*100+raw,-n),
            _foot_from=lambda *args:(0,0,anchor+raw))
        delta=blockedit.EditTools._axis_delta(child,None,SimpleNamespace(ctrl=False),True)
        close(delta,Vector(expected[name])*4)
        delta=blockedit.EditTools._axis_delta(child,None,SimpleNamespace(ctrl=True),True)
        close(delta,constrain_vector(raw*4,name,True))
        child.constraint_value='8'
        close(blockedit.EditTools._axis_delta(child,None,SimpleNamespace(ctrl=True),True),
            constrain_vector(Vector((8,8,8)),name,True))
        child.constraint_value='nan'
        assert blockedit.EditTools._axis_delta(child,None,SimpleNamespace(ctrl=False),True) is None

    # Parallel view cannot emit a huge invalid delta; numeric input still works.
    session=TransformSession([],'MOVE',1,1,(0,0));session.input(key('X',True))
    session.update(Vector((10,0,10)),Vector((0,0,-1)),(0,0))
    assert session.error
    session.numeric='3';session.update(Vector((10,0,10)),Vector((0,0,-1)),(0,0))
    close(session.matrix.translation,(0,3,3));assert not session.error
    session.numeric='';session.snap_to(Vector((7,8,9)))
    close(session.matrix.translation,(0,8,9));assert not session.error
    top=SimpleNamespace(tool='EXTRUDE',sub='SIDE',ed={'n':Vector((0,0,1))},workspace_group=[])
    assert not drawbrush.constraint_allowed(top,'Z',True)
    assert drawbrush.constraint_allowed(top,'X',True)
    top.tool='MOVE';assert not drawbrush.constraint_allowed(top,'Z',True)
    top.sub='CORNER';assert drawbrush.constraint_allowed(top,'Z',True)
    top.tool='CUT';top.n=Vector((0,0,1))
    assert not drawbrush.constraint_allowed(top,'Z',True)
    assert drawbrush.constraint_allowed(top,'X')
    print('PLANE CONSTRAINTS PASS: all axes, toggles, move/scale, numeric/grid/Ctrl snapping, invalid face and parallel view',flush=True)
except Exception:
    traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
