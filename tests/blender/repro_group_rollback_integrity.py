"""Fault-injection audit: grouped extrusion rollback and duplicated sources."""
import os,sys,traceback
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import bpy
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockcut,blockedit as edit,blockgrid,blockworkspace as ws

def cube(name,loc,size,cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc)
    o=bpy.context.object;o.scale=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    (blockgrid.make_cutter if cutter else blockgrid.mark)(o);o.name=name
    return o
def semantic(obj):
    mesh=obj.data;uv=mesh.uv_layers.active
    faces=[]
    for poly in mesh.polygons:
        material=obj.material_slots[poly.material_index].material.name if poly.material_index<len(obj.material_slots) and obj.material_slots[poly.material_index].material else None
        corners=tuple(sorted(tuple(round(x,5) for x in obj.matrix_world@mesh.vertices[mesh.loops[i].vertex_index].co)+(tuple(round(x,5) for x in uv.data[i].uv) if uv else ()) for i in poly.loop_indices))
        faces.append((material,corners))
    return sorted(faces,key=repr)
try:
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    wall=cube('wall',(0,0,0),(50,4,50))
    cutters=[cube('window_'+str(x),(x,0,0),(4,8,16),True) for x in (-10,10)]
    targets=[]
    for index,c in enumerate(cutters):
        mat=bpy.data.materials.new('material_'+str(index));c.data.materials.append(mat)
        blockcut.set_owner(c,wall)
        parts,recs=blockcut.read(c,1);n=Vector((0,0,1));d=8;loc=Vector(((-10,10)[index],0,8))
        found=edit.find_piece(parts,n,d,loc)
        targets.append(dict(obj=c,parts=parts,recs=recs,found=found,n=n,d=d,index=0))
    blockcut.sync(bpy.context)
    objects=[wall]+cutters
    original={o.name:semantic(o) for o in objects}
    source=blockcut.source(wall)
    meshes={m.as_pointer() for m in bpy.data.meshes}
    plans=edit.plan_selection_extrude(targets,4)
    assert plans and len(plans)==2
    op=SimpleNamespace(ed=targets[-1],tool='EXTRUDE',upm=1,workspace_edit='EXTRUDE',group_plans=plans,
        workspace_complete=False,made=0,report=lambda *args:None,_start_over=lambda:None)
    real=edit.write;calls=[]
    def fail_second(obj,*args):
        calls.append(obj.name)
        if obj==cutters[1]:raise ValueError('injected second target failure')
        return real(obj,*args)
    with patch.object(edit,'write',fail_second):edit.EditTools._edit_apply(op,bpy.context)
    assert op.workspace_complete and op.made==0
    assert len(calls)==3,calls
    print('ROLLBACK SEMANTICS',[(o.name,semantic(o)==original[o.name]) for o in objects],flush=True)
    assert all(semantic(o)==original[o.name] for o in objects)
    assert blockcut.source(wall)==source
    assert len(bpy.data.meshes)==len(meshes)
    clone=ws.duplicate_objects(bpy.context,[wall])[0]
    assert clone.data!=wall.data and blockcut.source(clone)!=source
    before=blockcut.fingerprint(wall)
    parts,recs=blockcut.read(clone,1)
    changed=edit.plan_move(parts,Vector((0,0,1)),25,8)
    assert changed
    edit.write(clone,changed[0],recs,1)
    assert blockcut.fingerprint(wall)==before and blockcut.source(wall)==source
    print('GROUP ROLLBACK AND SOURCE INDEPENDENCE PASS',flush=True)
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
