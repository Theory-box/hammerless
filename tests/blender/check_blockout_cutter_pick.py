"""Cutter picking respects scope/visibility and compares world-space hits."""
import os,sys,traceback
from pathlib import Path
import bpy
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockgrid,blockcut


def cube(name,loc,size,cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc)
    obj=bpy.context.object;obj.scale=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    (blockgrid.make_cutter if cutter else blockgrid.mark)(obj);obj.name=name
    return obj


def pick(accept=None):
    bpy.context.view_layer.update()
    return blockgrid.cast(bpy.context,bpy.context.evaluated_depsgraph_get(),Vector((.3,.2,10)),Vector((0,0,-2)),'CUTTER',accept)


try:
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    wall=cube('solid',(0,0,0),(10,10,10))
    near=cube('near',(0,0,0),(2,2,2),True)
    far=cube('far',(0,0,-3),(2,2,2),True)
    blockcut.set_owner(near,wall);blockcut.set_owner(far,wall)
    blockcut.sync(bpy.context)
    near.hide_set(False);far.hide_set(False)
    assert pick()[4]==near,'Nearest buried cutter must win'
    assert pick(lambda obj:obj==far)[4]==far,'Scope predicate must exclude closer cutters'
    near.scale=(2,.5,.25)
    result=pick()
    assert result[4]==near and abs(result[1].z-.25)<1e-5 and result[2].z>.999
    near.hide_set(True)
    assert pick()[4]==far,'Hidden object must not pick'
    near.hide_set(False);near['hl_hidden_brush']=''
    assert pick()[4]==near,'Native Reveal of a whole cutter must make it editable again'
    near['hl_hidden_owner']=wall
    assert pick()[4]==far,'Detached hidden fragment must remain protected even if manually visible'
    del near['hl_hidden_owner']
    del near['hl_hidden_brush']
    for polygon in near.data.polygons:
        if polygon.normal.z>.9:polygon.hide=True
    near.data.update()
    result=pick()
    assert result[4]==near and abs(result[1].z+.25)<1e-5,'Skip hidden face, retain next visible face'
    for polygon in near.data.polygons:polygon.hide=True
    near.data.update()
    assert pick()[4]==far,'Fully hidden faces must not pick'
    print('CUTTER PICK PASS: buried, nearest, scope, scale, hidden object/brush/faces',flush=True)
except Exception:
    traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
