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


from hammerless.blender import blockedit
try:
    from hammerless.blender.blocktransform import TransformSession
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    a=cube('owner',(0,0,0),(2,2,2));extra=cube('extra',(4,0,0),(2,2,2))
    ws.append_shape(a,extra,1);hidden=blockedit.hide_parts(a,[1],1)
    before={o.as_pointer() for o in bpy.data.objects};meshes={m.as_pointer() for m in bpy.data.meshes}
    active_before=bpy.context.view_layer.objects.active
    selected_before=set(bpy.context.selected_objects)
    session=TransformSession([a],'MOVE',1,1,(0,0),True);session.axis='Z';session.set_value(4)
    sync=blockcut.sync;calls=[]
    def fail_once(context):
        if not calls:calls.append(1);raise RuntimeError('injected recut failure')
        return sync(context)
    blockcut.sync=fail_once
    try:
        try:session.commit(bpy.context,ws.duplicate_objects)
        except RuntimeError:pass
        else:raise AssertionError('failure not propagated')
    finally:blockcut.sync=sync
    assert {o.as_pointer() for o in bpy.data.objects}==before,'failed duplicate leaves hidden object'
    assert {m.as_pointer() for m in bpy.data.meshes}==meshes,'failed duplicate leaves meshes'
    assert hidden.get('hl_hidden_owner')==a and hidden.hide_get()
    assert bpy.context.view_layer.objects.active==active_before and set(bpy.context.selected_objects)==selected_before
    # A failure while constructing the ownership group must also be atomic.
    source=blockcut.source;calls=[]
    def fail_source(obj):
        calls.append(obj)
        if len(calls)==2:raise RuntimeError('injected second-copy failure')
        return source(obj)
    blockcut.source=fail_source
    try:
        try:ws.duplicate_objects(bpy.context,[a])
        except RuntimeError:pass
        else:raise AssertionError('copy failure not propagated')
    finally:blockcut.source=source
    assert {o.as_pointer() for o in bpy.data.objects}==before
    assert {m.as_pointer() for m in bpy.data.meshes}==meshes
    print('TRANSACTION PASS: failed duplicate removes hidden dependents and meshes',flush=True)
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
