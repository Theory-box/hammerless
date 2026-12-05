"""Clicked render vertices and box-selected source vertices share identity."""
import math,os,sys,traceback
from pathlib import Path
from types import SimpleNamespace
import bpy
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockgrid,blockselect,blockcut
try:
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.ops.mesh.primitive_cube_add(size=2)
    obj=bpy.context.object;blockgrid.mark(obj);obj.rotation_euler.z=math.radians(37)
    bpy.context.view_layer.update()
    context=SimpleNamespace(scene=bpy.context.scene,view_layer=bpy.context.view_layer,region=SimpleNamespace(x=0,y=0))
    items=blockselect.collect(context,lambda o:o==obj,'CORNER',(-100,-100),(100,100),project=lambda p:(p[0],p[2]))
    world=obj.matrix_world@obj.data.vertices[0].co
    from mathutils import Vector
    item=min(items,key=lambda item:(Vector(item['points'][0])-world).length)
    clicked=dict(item);clicked['points']=[tuple(world)];clicked['key']=(obj.name,'CORNER',tuple(clicked['points']))
    error=(Vector(item['points'][0])-world).length
    print('CLICK_SOURCE_POINT_DIFFERENCE',error,flush=True)
    assert blockselect.equivalent(clicked,item),'Same rotated source vertex differs between click and box selection'
    assert blockselect.combine([clicked],[item],'SUBTRACT')==[],'Ctrl box failed to deselect clicked vertex'
    distinct=dict(item);distinct['key']=(obj.name,'CORNER','distinct source corner')
    distinct['points']=[tuple(Vector(p)+Vector((blockcut.SNAP/context.scene.hammerless.units_per_meter,0,0))) for p in item['points']]
    assert not blockselect.equivalent(item,distinct),'Neighbouring source-grid corners must remain distinct'
    print('BOX CLICK QUANTIZATION PASS',flush=True)
except Exception:
    traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
