"""Diagnostic: scene-ray rejection can skip coincident cutter and cut-result faces."""
import os,sys,traceback
from pathlib import Path
import bpy
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockgrid,blockcut

def cube(name,size,cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=1)
    o=bpy.context.object;o.scale=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    (blockgrid.make_cutter if cutter else blockgrid.mark)(o);o.name=name
    return o
try:
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    wall=cube('wall',(10,10,10))
    cutter=cube('cutter',(2,2,2),True)
    blockcut.set_owner(cutter,wall);blockcut.sync(bpy.context)
    cutter.hide_set(False);bpy.context.view_layer.update()
    dg=bpy.context.evaluated_depsgraph_get()
    origin=Vector((.3,.2,10));direction=Vector((0,0,-1))
    print('DIRECT',cutter.ray_cast(cutter.matrix_world.inverted()@origin,direction)[0],flush=True)
    p=origin.copy()
    for _ in range(8):
        hit,loc,n,index,obj,m=bpy.context.scene.ray_cast(dg,p,direction)
        print('SCENE_TRACE',hit,obj.name if obj else None,tuple(loc),flush=True)
        if not hit:break
        p=loc+direction*1e-4
    result=blockgrid.cast(bpy.context,dg,origin,direction,'CUTTER')
    print('FILTERED',result[0],result[4].name if result[4] else None,flush=True)
    wall.hide_set(True);bpy.context.view_layer.update();dg=bpy.context.evaluated_depsgraph_get()
    solo=bpy.context.scene.ray_cast(dg,origin,direction)
    print('CUTTER_ALONE',solo[0],solo[4].name if solo[4] else None,flush=True)
    assert result[0], 'Visible buried cutter is missed by filtered scene ray'
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
