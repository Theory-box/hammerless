"""Local/global cutter ownership, grouping, duplication and persistence."""
import sys, tempfile, os, traceback
from pathlib import Path
import bpy, bmesh
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockcut, blockgrid, blockworkspace as ws

def volume(obj):
    bm=bmesh.new(); bm.from_mesh(obj.data)
    try: return abs(bm.calc_volume())
    finally: bm.free()
def close(obj,n): assert abs(volume(obj)-n)<.02,(obj.name,volume(obj),n)
def cube(name,loc,size,cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc)
    obj=bpy.context.object;obj.name=name;obj.scale=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    (blockgrid.make_cutter if cutter else blockgrid.mark)(obj)
    obj.name=name
    return obj


from hammerless.blender.blocktransform import TransformSession
from mathutils import Vector
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
bpy.context.scene.hammerless.units_per_meter=1
a=cube('owner',(0,0,0),(10,2,10));c=cube('local',(0,0,0),(2,4,4),True)
blockcut.set_owner(c,a);blockcut.sync(bpy.context)
try:
    session=TransformSession([a,c],'MOVE',1,8,(0,0))
    assert session.objects==[a],'selected child must not move twice'
    session.axis='X';session.set_value(16)
    assert a.matrix_world.translation.x==0,'preview must not mutate scene'
    session.commit(bpy.context,ws.duplicate_objects)
    assert abs(a.matrix_world.translation.x-16)<1e-5 and abs(c.matrix_world.translation.x-16)<1e-5
    close(a,184)
    rotate=TransformSession([a],'ROTATE',1,8,(0,0));rotate.axis='Z';rotate.set_value(90);rotate.commit(bpy.context,ws.duplicate_objects)
    close(a,184)
    scale=TransformSession([a],'SCALE',1,8,(0,0));scale.set_value(2);scale.commit(bpy.context,ws.duplicate_objects)
    assert abs(a.matrix_world.determinant()-8)<.001
    close(a,184)
    try: scale.set_value(0);raise AssertionError('zero scale accepted')
    except ValueError: pass
    copy=TransformSession([a],'MOVE',1,8,(0,0),True);copy.axis='X';copy.set_value(32)
    clones=copy.commit(bpy.context,ws.duplicate_objects)
    assert len(blockcut.local_cutters(bpy.context,clones[0]))==1
    assert blockcut.source(clones[0])!=blockcut.source(a)
    snapped=TransformSession([a],'MOVE',1,8,(0,0))
    snapped.update(Vector((0,0,100)),Vector((0,0,-1)),(0,0))
    snapped.update(Vector((11,14,100)),Vector((0,0,-1)),(10,10))
    assert tuple(snapped.matrix.translation)==(8,16,0)
    snapped.axis='Z';snapped.snap_to(snapped.pivot+Vector((5,6,7)))
    assert tuple(snapped.matrix.translation)==(0,0,7)
    # Names can change through the Outliner while the modal preview is active.
    renamed=TransformSession([a],'MOVE',1,8,(0,0));renamed.axis='X';renamed.set_value(8)
    old_x=a.matrix_world.translation.x
    a.name='renamed during preview'
    renamed.commit(bpy.context,ws.duplicate_objects)
    assert abs(a.matrix_world.translation.x-old_x-8)<1e-5
    rollback=TransformSession([a],'MOVE',1,8,(0,0));rollback.axis='X';rollback.set_value(8)
    before=a.matrix_world.copy();a.name='renamed before rollback'
    from unittest.mock import patch
    with patch.object(blockcut,'sync',side_effect=[ValueError('injected recut failure'),None]):
        try:rollback.commit(bpy.context,ws.duplicate_objects)
        except ValueError:pass
        else:raise AssertionError('Expected recut failure')
    assert all(abs(a.matrix_world[i][j]-before[i][j])<1e-5 for i in range(4) for j in range(4))
    blockgrid.unregister()
    assert blockgrid._grid_handler is None and blockgrid.touch not in bpy.app.handlers.depsgraph_update_post
    blockgrid.register()
    assert bpy.app.handlers.depsgraph_update_post.count(blockgrid.touch)==1
    print('TRANSFORM PASS: custom matrices, grid, preview isolation, parent ownership, rotation, scale, duplicate',flush=True)
except Exception: traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
