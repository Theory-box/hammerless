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
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    a=cube('owner',(0,0,0),(10,2,10));extra=cube('extra',(20,0,0),(10,2,10))
    ws.append_shape(a,extra,1)
    cutter=cube('local',(0,0,0),(2,4,4),True);blockcut.set_owner(cutter,a);blockcut.sync(bpy.context)
    close(a,384)
    hidden=blockedit.hide_parts(a,[0],1)
    assert hidden.hide_get() and hidden.get('hl_hidden_owner')==a
    close(hidden,184);close(a,200)
    clones=ws.duplicate_objects(bpy.context,[a]);clone=clones[0]
    dependents=ws.owned_dependents(bpy.context,clone)
    hidden_copy=next(o for o in dependents if o.get('hl_hidden_owner')==clone)
    assert hidden_copy.hide_get()
    clone.location.x=40;bpy.context.view_layer.update();blockcut.sync(bpy.context)
    close(hidden_copy,184);close(clone,200)
    assert blockedit.show_all(bpy.context,1,[hidden])==1
    close(a,384)
    assert blockedit.show_all(bpy.context,1,[hidden_copy])==1
    close(clone,384)
    # Axis extrusion supports a slanted face displaced along a world axis.
    from hammerless.core import csg
    from mathutils import Vector
    face=[(0,0,0),(2,0,0),(2,2,0),(0,2,0)]
    result=blockedit.plan_extrude([],face,Vector((0,0,1)),0,4,0,Vector((2,0,4)))
    assert result and abs(result[1][0].volume()-16)<.001
    print('HIDE PASS: local cuts, hidden fragments, parent movement, duplicate, reveal, axis extrusion',flush=True)
except Exception: traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
