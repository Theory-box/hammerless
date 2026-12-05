"""Affine object transforms retain source meshes, child ownership and rollback."""
import math, os, sys, traceback
from pathlib import Path
from unittest.mock import patch
import bpy
from mathutils import Matrix
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockgrid, blockcut, blockedit, blockworkspace as ws
from hammerless.blender.blocktransform import TransformSession


def cube(name, location, size, cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=1, location=location)
    obj=bpy.context.object;obj.scale=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    (blockgrid.make_cutter if cutter else blockgrid.mark)(obj);obj.name=name
    return obj


def points(obj, source=False):
    mesh=blockcut.source(obj) if source else obj.data
    return [obj.matrix_world@v.co for v in mesh.vertices] if mesh else []


def close_points(actual, expected, label, tolerance=.003):
    assert actual and expected,label
    error=max(min((p-q).length for q in expected) for p in actual)
    reverse=max(min((p-q).length for q in actual) for p in expected)
    assert max(error,reverse)<tolerance,(label,error,reverse)


def equal_matrix(a,b):
    return max(abs(a[i][j]-b[i][j]) for i in range(4) for j in range(4))<1e-6


try:
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    parent=bpy.data.objects.new('nonuniform parent',None);bpy.context.collection.objects.link(parent)
    parent.location=(100,0,0);parent.scale=(-2,1,.7);parent.rotation_euler.y=math.radians(30)
    parented=cube('parented',(0,0,0),(4,4,4));parented.parent=parent;parented.rotation_euler.z=math.radians(35)
    bpy.context.view_layer.update()
    inherited=TransformSession([parented],'SCALE',1,1,(0,0));inherited.axis='X';inherited.set_value(1.6)
    expected_parented=[inherited.matrix@p for p in points(parented)]
    inherited.commit(bpy.context,ws.duplicate_objects)
    close_points(points(parented),expected_parented,'scaled/rotated reflected parent',1e-4)
    root=cube('owner',(0,0,0),(10,4,10))
    ws.append_shape(root,cube('second',(20,0,0),(4,4,4)),1)
    hidden=blockedit.hide_parts(root,[1],1)
    cutter=cube('local',(0,0,0),(2,8,4),True)
    blockcut.set_owner(cutter,root);blockcut.sync(bpy.context)
    root.rotation_euler.z=math.radians(45)
    bpy.context.view_layer.update();blockcut.sync(bpy.context)
    # An unrelated linked user must not receive the residual geometry bake.
    twin=bpy.data.objects.new('linked unrelated',root.data)
    bpy.context.collection.objects.link(twin);twin.location=(60,0,0)
    bpy.context.view_layer.update();twin_before=points(twin)
    original_source=blockcut.source(root)
    session=TransformSession([root,cutter],'SCALE',1,1,(0,0));session.axis='X';session.set_value(2)
    group=[root,cutter,hidden]
    before={obj:points(obj) for obj in group}
    expected={obj:[session.matrix@p for p in pts] for obj,pts in before.items()}
    expected_source=[session.matrix@p for p in points(root,True)]
    session.commit(bpy.context,ws.duplicate_objects)
    for obj in group:close_points(points(obj),expected[obj],obj.name)
    close_points(points(root,True),expected_source,'saved source')
    close_points(points(twin),twin_before,'unrelated linked geometry',1e-6)
    assert root.data != twin.data and blockcut.source(root) != original_source
    assert cutter.parent==root and cutter.get(blockcut.OWNER)==root
    assert hidden.parent==root and hidden.get('hl_hidden_owner')==root and hidden.hide_get()
    assert not blockcut.protected(root)
    print('AFFINE: source, linked users, cutters and hidden ownership PASS',flush=True)

    # A second shear plus failed recut must restore exact mesh associations,
    # child parent inverses, root basis, and allocation counts.
    attempt=TransformSession([root],'SCALE',1,1,(0,0));attempt.axis='Y';attempt.set_value(.6)
    old={obj:(obj.data,blockcut.source(obj),obj.matrix_basis.copy(),obj.matrix_parent_inverse.copy(),blockcut.fingerprint(obj)) for obj in group}
    meshes=set(bpy.data.meshes)
    with patch.object(blockcut,'sync',side_effect=ValueError('injected after residual bake')):
        try:attempt.commit(bpy.context,ws.duplicate_objects)
        except ValueError:pass
        else:raise AssertionError('expected injected recut failure')
    for obj,(data,source,basis,parent_inverse,fingerprint) in old.items():
        assert obj.data==data and blockcut.source(obj)==source
        assert equal_matrix(obj.matrix_basis,basis) and equal_matrix(obj.matrix_parent_inverse,parent_inverse)
        assert blockcut.fingerprint(obj)==fingerprint
    assert set(bpy.data.meshes)==meshes,'failed residual bake leaked meshes'
    print('AFFINE: failure restores matrices, source/result and allocation count PASS',flush=True)

    # Duplicating a previously sheared group must preserve its complete geometry
    # and remap all source/hidden/cutter ownership independently.
    dupe=TransformSession([root],'MOVE',1,1,(0,0),True);dupe.axis='Z';dupe.set_value(30)
    expected_copy=[dupe.matrix@p for p in points(root)]
    clone=dupe.commit(bpy.context,ws.duplicate_objects)[0]
    clone_cuts=blockcut.local_cutters(bpy.context,clone)
    clone_hidden=[obj for obj in clone.children if obj.get('hl_hidden_owner')==clone]
    close_points(points(clone_cuts[0]),[dupe.matrix@p for p in points(cutter)],'duplicate cutter')
    close_points(points(clone,True),[dupe.matrix@p for p in points(root,True)],'duplicate source')
    close_points(points(clone),expected_copy,'duplicate after shear')
    assert len(clone_cuts)==1 and len(clone_hidden)==1 and clone_hidden[0].hide_get()
    assert blockcut.source(clone)!=blockcut.source(root)
    print('AFFINE: duplicate after shear retains independent ownership PASS',flush=True)
except Exception:
    traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
