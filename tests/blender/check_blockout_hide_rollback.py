"""A failed hide after fragment cutting must not leak an uncut source mesh."""
import sys,os,traceback
from pathlib import Path
import bpy
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockcut,blockedit,blockgrid,blockworkspace

def cube(name,loc,size,cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc)
    obj=bpy.context.object;obj.name=name;obj.scale=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    (blockgrid.make_cutter if cutter else blockgrid.mark)(obj)
    return obj

try:
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    owner=cube('owner',(0,0,0),(10,2,10))
    blockworkspace.append_shape(owner,cube('extra',(20,0,0),(10,2,10)),1)
    cutter=cube('local',(0,0,0),(2,4,4),True)
    blockcut.set_owner(cutter,owner);blockcut.sync(bpy.context)
    before_meshes={m.as_pointer() for m in bpy.data.meshes}
    before_objects={o.as_pointer() for o in bpy.data.objects}
    before_result=blockcut.fingerprint(owner)
    source=blockcut.source(owner)
    original_write=blockedit.write
    def fail_owner(obj,*args):
        if obj==owner:raise ValueError('injected owner write failure')
        original_write(obj,*args)
        assert blockcut.source(obj) is not None,'Hidden fragment must create a private source'
    try:
        blockedit.write=fail_owner
        try:blockedit.hide_parts(owner,[0],1)
        except ValueError as ex:assert 'injected' in str(ex)
        else:raise AssertionError('Expected injected write failure')
    finally:blockedit.write=original_write
    assert before_meshes=={m.as_pointer() for m in bpy.data.meshes},'Leaked fragment mesh/source'
    assert before_objects=={o.as_pointer() for o in bpy.data.objects}
    assert blockcut.fingerprint(owner)==before_result and blockcut.source(owner)==source
    print('HIDE ROLLBACK PASS: no orphan fragment or source mesh; original intact',flush=True)
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
