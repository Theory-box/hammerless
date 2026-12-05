"""Custom Edit brush R/S, cutter recuts, UVs, unselected pieces and rollback."""
import os
import sys
import traceback
from pathlib import Path
from unittest.mock import patch
import bpy
import bmesh
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockcut, blockedit, blockgrid, blocksession, blockworkspace
from hammerless.blender.blocktransform import BrushTransformSession, TransformSession

def cube(name,loc,size,cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc)
    obj=bpy.context.object;obj.scale=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    (blockgrid.make_cutter if cutter else blockgrid.mark)(obj);obj.name=name
    return obj

def pick(obj,index=0):
    parts,_=blockcut.read(obj,1)
    piece=parts[index][2];face=piece.faces[0];normal=piece.sides[0][0]
    point=sum((Vector(p) for p in face),Vector())/len(face)
    return dict(hit=(obj.name,tuple(point),normal),uid=blocksession.identity(obj),source_index=index)

def bounds(piece):
    points=[p for face in piece.faces for p in face]
    return tuple(round(f(p[i] for p in points),5) for f in (min,max) for i in range(3))

def volume(obj):
    bm=bmesh.new();bm.from_mesh(obj.data)
    try:return abs(bm.calc_volume())
    finally:bm.free()

def reset():
    for obj in list(bpy.data.objects):bpy.data.objects.remove(obj,do_unlink=True)
    blockcut.reset();bpy.context.scene.hammerless.units_per_meter=1

try:
    reset()
    wall=cube('wall',(0,0,0),(20,2,10))
    cutter=cube('local',(-4,0,0),(2,4,4),True)
    blockcut.set_owner(cutter,wall)
    extra=cube('other-window',(4,0,0),(2,4,4),True)
    blockworkspace.append_shape(cutter,extra,1)
    blockcut.sync(bpy.context)
    assert abs(volume(wall)-368)<.01,volume(wall)
    parts,_=blockcut.read(cutter,1);unchanged=bounds(parts[1][2])
    original_matrix=cutter.matrix_world.copy();original_mesh=cutter.data
    rotate=BrushTransformSession(bpy.context,[pick(cutter)],'ROTATE',1,1,(0,0))
    rotate.axis='Z';rotate.set_value(90)
    assert cutter.data==original_mesh and cutter.matrix_world==original_matrix
    original_parts,original_records,_=rotate.groups[cutter]
    _,new_parts,new_records=rotate.plans()[0]
    # Texture samples move with transformed vertices, including a ninety-degree
    # turn that would collapse a fixed world-space projection onto a line.
    for side,new_side,old_face,new_face in zip(original_parts[0][2].sides,new_parts[0].sides,original_parts[0][2].faces,new_parts[0].faces):
        tag=side[2];old_uv=original_records[tag].uv;new_uv=new_records[new_side[2]].uv
        if old_uv:
            for old,new in zip(old_face,new_face):
                assert (Vector(old_uv(Vector(old)))-Vector(new_uv(Vector(new)))).length<1e-5
    # Defensive case: even shared face records leave unselected mappings intact.
    from hammerless.core.csg import Piece
    shared=BrushTransformSession(bpy.context,[pick(cutter)],'ROTATE',1,1,(0,0))
    shared.axis='Z';shared.set_value(90)
    shared_parts,shared_records,shared_indices=shared.groups[cutter]
    copied=list(shared_parts);raw=copied[0][2]
    shared_tag=copied[1][2].sides[0][2]
    sides=[(n,d,shared_tag if i==0 else tag) for i,(n,d,tag) in enumerate(raw.sides)]
    copied[0]=(sides,True,Piece(sides,raw.faces))
    shared.groups[cutter]=(copied,shared_records,shared_indices)
    _,mapped,records=shared.plans()[0]
    assert mapped[0].sides[0][2]!=shared_tag and records[shared_tag] is shared_records[shared_tag]
    rotate.commit(bpy.context)
    parts,_=blockcut.read(cutter,1)
    assert bounds(parts[1][2])==unchanged
    assert cutter.matrix_world==original_matrix and cutter.parent==wall
    assert abs(volume(wall)-352)<.01,volume(wall)
    assert len(rotate.selection_results(bpy.context))==1
    scale=BrushTransformSession(bpy.context,[pick(cutter)],'SCALE',1,1,(0,0))
    scale.axis='Z';scale.set_value(2);scale.commit(bpy.context)
    parts,_=blockcut.read(cutter,1)
    assert bounds(parts[1][2])==unchanged and bounds(parts[0][2])[-1]==4
    assert abs(volume(wall)-320)<.01,volume(wall)

    # Two selected source objects use a common pivot and roll back together.
    a=cube('A',(30,0,0),(2,2,2));b=cube('B',(40,0,0),(2,2,2))
    session=BrushTransformSession(bpy.context,[pick(a),pick(b)],'SCALE',1,1,(0,0))
    session.axis='X';session.set_value(2)
    assert tuple(session.pivot)==(35,0,0)
    before={obj:(obj.data,blockcut.fingerprint(obj)) for obj in (a,b,wall,cutter)}
    meshes=set(bpy.data.meshes);native_write=blockedit.write
    def fail_b(obj,*args,**kwargs):
        if obj==b:raise ValueError('injected later brush failure')
        return native_write(obj,*args,**kwargs)
    with patch.object(blockedit,'write',fail_b):
        try:session.commit(bpy.context)
        except ValueError:pass
        else:raise AssertionError('Expected group rollback')
    assert set(bpy.data.meshes)==meshes
    assert all(obj.data==mesh and blockcut.fingerprint(obj)==fingerprint for obj,(mesh,fingerprint) in before.items())
    session.commit(bpy.context)
    assert bounds(blockcut.read(a,1)[0][0][2])[0]==23
    assert bounds(blockcut.read(b,1)[0][0][2])[3]==47
    assert len(session.selection_results(bpy.context))==2
    hidden=BrushTransformSession(bpy.context,[pick(a)],'ROTATE',1,1,(0,0))
    a.hide_set(True)
    try:hidden.commit(bpy.context)
    except ValueError:pass
    else:raise AssertionError('Hidden source accepted')

    # Existing object-level cutter R/S must still update both local and global cuts.
    for local in (False,True):
        reset()
        wall=cube('wall',(0,0,0),(20,2,10))
        cutter=cube('cutter',(0,0,0),(2,4,4),True)
        if local:blockcut.set_owner(cutter,wall)
        blockcut.sync(bpy.context)
        assert abs(volume(wall)-384)<.01
        rotate=TransformSession([cutter],'ROTATE',1,1,(0,0));rotate.axis='Z';rotate.set_value(90)
        rotate.commit(bpy.context,blockworkspace.duplicate_objects)
        assert abs(volume(wall)-368)<.01,(local,volume(wall))
        scale=TransformSession([cutter],'SCALE',1,1,(0,0));scale.axis='Z';scale.set_value(2)
        scale.commit(bpy.context,blockworkspace.duplicate_objects)
        assert abs(volume(wall)-336)<.01,(local,volume(wall))
        assert blockgrid.is_cutter(cutter)
    print('BRUSH TRANSFORM PASS: local/global cutter R/S, source isolation, UVs, group rollback and retention',flush=True)
except Exception:
    traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
