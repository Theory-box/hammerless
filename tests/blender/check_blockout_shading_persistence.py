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
    def sharp_edges(obj):
        return {tuple(sorted(tuple(round(x,5) for x in obj.matrix_world@obj.data.vertices[i].co) for i in edge.vertices)) for edge in obj.data.edges if edge.use_edge_sharp}
    owner.data.edges[0].use_edge_sharp=True
    original_sharp=sharp_edges(owner)
    before=brushshading.groups(owner.data)
    assert all(group!=brushshading.HARD for group in before),before
    hidden=blockedit.hide_parts(owner,[0],1)
    after=brushshading.groups(owner.data)+brushshading.groups(hidden.data)
    print('SMOOTHING BEFORE',before,'AFTER HIDE',after,flush=True)
    assert all(group!=brushshading.HARD for group in after),'Partial hide reset smooth faces to hard shading'
    assert sharp_edges(owner)|sharp_edges(hidden)==original_sharp,'Sharp edges changed while hiding'
    assert blockedit.show_all(bpy.context,1,[hidden])==1
    bpy.context.view_layer.update()
    assert sharp_edges(owner)==original_sharp,'Sharp edges changed while revealing'
    assert all(group!=brushshading.HARD for group in brushshading.groups(owner.data))
    print('SMOOTH AND SHARP HIDE/REVEAL PASS',flush=True)
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
