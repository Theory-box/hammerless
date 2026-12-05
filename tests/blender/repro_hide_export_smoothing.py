"""Audit: partial hide/reveal must preserve supported brush export smoothing."""
import os,sys,traceback
from pathlib import Path
import bpy
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockgrid,blockedit,blockworkspace as ws,brushshading

def cube(name,x):
    bpy.ops.mesh.primitive_cube_add(size=10,location=(x,0,0));o=bpy.context.object;o.name=name;blockgrid.mark(o);return o
try:
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    owner=cube('pair',0);ws.append_shape(owner,cube('extra',20),1)
    for face in owner.data.polygons:face.use_smooth=True
    owner.data.update();bpy.context.view_layer.update()
    before=brushshading.groups(owner.data)
    assert all(group!=brushshading.HARD for group in before),before
    hidden=blockedit.hide_parts(owner,[0],1)
    after=brushshading.groups(owner.data)+brushshading.groups(hidden.data)
    print('SMOOTHING BEFORE',before,'AFTER HIDE',after,flush=True)
    assert all(group!=brushshading.HARD for group in after),'Partial hide reset smooth faces to hard shading'
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
