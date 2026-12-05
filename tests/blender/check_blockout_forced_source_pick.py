"""Forced box-selected source indices disambiguate shared brush vertices."""
import os,sys,traceback
from pathlib import Path
from types import SimpleNamespace,MethodType
import bpy
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockgrid,blockedit,blockcut,blockworkspace
try:
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    bpy.ops.mesh.primitive_cube_add(size=2);obj=bpy.context.object;blockgrid.mark(obj)
    bpy.ops.mesh.primitive_cube_add(size=2,location=(2,0,0));other=bpy.context.object;blockgrid.mark(other)
    blockworkspace.append_shape(obj,other,1);bpy.context.view_layer.update()
    op=SimpleNamespace(upm=1,tool='MOVE',sub='CORNER',workspace_edit='MOVE',workspace_scope=obj.name,
        workspace_points=[(1,-1,1)],u=Vector((1,0,0)),v=Vector((0,1,0)),coplanar=False,
        _ray=lambda *args:(Vector((1,-1,10)),Vector((0,0,-1))),_mine=lambda target:target==obj,
        _near=lambda *args:(None,None),_face_frame=lambda *args:(0,0))
    op._edit_reset=MethodType(blockedit.EditTools._edit_reset,op)
    parts,_=blockcut.read(obj,1);assert len(parts)==2
    for index in (0,1):
        op.workspace_pick=(True,Vector((1,-1,1)),Vector((0,0,1)),-1,obj,obj.matrix_world.copy())
        op.workspace_piece=index
        blockedit.EditTools._edit_hover(op,bpy.context,SimpleNamespace(),True)
        assert op.hot is not None and op.hot['index']==index
        assert all(convex for _sides,convex,_raw in op.hot['parts'])
        assert op.workspace_piece is None
    # A rectangle-selected brush uses its source index even when the hit lies
    # exactly on the neighbouring brush's shared face/corner.
    from hammerless.blender.blocktransaction import delete_brushes
    delete_brushes(bpy.context,[dict(hit=(obj.name,(1,-1,1),(0,0,1)),source_index=1)],lambda o:o==obj,1)
    remaining,_=blockcut.read(obj,1)
    assert len(remaining)==1
    assert max(p[0] for f in remaining[0][2].faces for p in f)<1.001
    print('FORCED SOURCE PICK PASS: adjacent shared vertex resolves both independent brushes',flush=True)
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
