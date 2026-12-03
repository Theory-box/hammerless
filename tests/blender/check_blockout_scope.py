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

def run():
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    a=cube('owner',(0,0,0),(10,2,10)); b=cube('neighbor',(0,0,0),(10,2,10))
    c=cube('local',(0,0,0),(2,4,4),True)
    blockcut.set_owner(c,a);blockcut.sync(bpy.context)
    close(a,184);close(b,200)
    a.location.x=20;bpy.context.view_layer.update();blockcut.sync(bpy.context)
    assert abs(c.matrix_world.translation.x-20)<.001
    close(a,184);close(b,200)
    copies=ws.duplicate_objects(bpy.context,[a]); dup=copies[0]
    local=blockcut.local_cutters(bpy.context,dup)
    assert len(local)==1 and local[0].parent==dup
    assert blockcut.source(dup)!=blockcut.source(a)
    dup.location.x=40;bpy.context.view_layer.update();blockcut.sync(bpy.context)
    close(a,184);close(dup,184);close(b,200)
    assert abs(local[0].matrix_world.translation.x-40)<.001
    addition=cube('addition',(20,10,0),(2,2,2));ws.append_shape(a,addition,1)
    close(a,192);close(dup,184)
    global_c=cube('global',(40,0,0),(2,4,4),True)
    b.location.x=40;bpy.context.view_layer.update();blockcut.sync(bpy.context)
    close(b,184);close(dup,184)
    global_c.location.x=100;blockcut.sync(bpy.context);close(b,200)
    # Deleted local owner cannot turn a cutter global, including after reload.
    orphan=cube('orphan',(40,0,0),(2,4,4),True);blockcut.set_owner(orphan,a)
    orphan.parent=None;orphan.location=(40,0,0)
    bpy.data.objects.remove(a,do_unlink=True);blockcut.sync(bpy.context);close(b,200)
    assert not blockcut.owns(orphan,b)
    with tempfile.TemporaryDirectory(prefix='hl_scope_') as tmp:
        path=os.path.join(tmp,'scope.blend')
        bpy.ops.wm.save_as_mainfile(filepath=path)
        bpy.ops.wm.open_mainfile(filepath=path)
        assert blockgrid.touch in bpy.app.handlers.depsgraph_update_post, "grid watcher survives loading"
        blockcut.sync(bpy.context)
        target=bpy.data.objects['owner.001']
        assert len(blockcut.local_cutters(bpy.context,target))==1
        close(target,184);close(bpy.data.objects['neighbor'],200)
        print('RELOADED',[(o.name,o.get(blockcut.SCOPE)) for o in bpy.data.objects],flush=True)
        assert not blockcut.owns(bpy.data.objects['orphan'],bpy.data.objects['neighbor'])
    print('SCOPE PASS: local/global, transform, duplicate, append, orphan, save/reload',flush=True)
try: run()
except Exception: traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
