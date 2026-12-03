"""Conversion uses normal local cutters, preserves source geometry, and rolls back."""
import sys, os, traceback
from pathlib import Path
import bpy
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockconvert,blockcut,blockedit,blockgrid,blockworkspace


def cube(name,loc):
    bpy.ops.mesh.primitive_cube_add(size=4,location=loc)
    obj=bpy.context.object;obj.name=name;blockgrid.mark(obj)
    return obj


def select_top(obj,x):return dict(hit=(obj.name,(x,0,2),(0,0,1)))

try:
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    owner=cube('owner',(0,0,0));extra=cube('extra',(10,0,0))
    mat=bpy.data.materials.new('preserved');owner.data.materials.append(mat)
    blockworkspace.append_shape(owner,extra,1)
    before=owner.matrix_world.copy()
    cutters=blockconvert.convert(bpy.context,[select_top(owner,0)],owner,1)
    cutter=cutters[0]
    assert blockgrid.is_cutter(cutter) and cutter.get(blockcut.OWNER)==owner
    assert cutter.get(blockcut.SCOPE)=='LOCAL' and cutter.hide_get() and cutter.hide_render
    assert cutter.parent==owner and owner.matrix_world==before
    assert mat in list(cutter.data.materials)
    assert len(blockcut.read(owner,1)[0])==1
    assert len(blockcut.read(cutter,1)[0])==1
    assert min((owner.matrix_world@v.co).x for v in owner.data.vertices)>7
    cutter.location.x+=10;bpy.context.view_layer.update();blockcut.sync(bpy.context)
    assert len(owner.data.vertices)==0,'Converted cutter must use normal live recutting'
    cutter.location.x-=10;bpy.context.view_layer.update();blockcut.sync(bpy.context)
    assert len(owner.data.vertices)>0
    # Every brush converted: keep an empty local owner, never switch to global.
    last=blockconvert.convert(bpy.context,[select_top(owner,10)],owner,1)[0]
    assert len(owner.data.vertices)==0 and blockgrid.is_blockout(owner)
    assert last.get(blockcut.OWNER)==owner and last.get(blockcut.SCOPE)=='LOCAL'
    # Empty owner can receive new geometry through existing append workflow.
    new=cube('new',(20,0,0));blockworkspace.append_shape(owner,new,1)
    assert len(owner.data.vertices)>0
    # Inject failure after cutter construction; no leaked cutter or changed source.
    names=set(bpy.data.objects.keys());fingerprint=blockcut.fingerprint(owner)
    original=blockedit.write
    def fail(*args,**kwargs):raise ValueError('injected write failure')
    blockedit.write=fail
    try:
        try:blockconvert.convert(bpy.context,[select_top(owner,20)],owner,1)
        except ValueError as ex:assert 'injected' in str(ex)
        else:raise AssertionError('Failure did not propagate')
    finally:blockedit.write=original
    assert set(bpy.data.objects.keys())==names
    assert blockcut.fingerprint(owner)==fingerprint
    assert len(blockcut.read(owner,1)[0])==1
    print('CONVERSION PASS: local scope, materials, live recut, empty owner, rollback',flush=True)
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
