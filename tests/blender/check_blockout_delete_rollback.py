"""Deletion rollback before planning and after a previous recut commit succeeds."""
import os,sys,traceback
from pathlib import Path
from unittest.mock import patch
import bpy
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockcut,blockgrid,brushtools
from hammerless.blender.blocktransaction import delete_objects

def cube(name,x,size,cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=1,location=(x,0,0));o=bpy.context.object;o.scale=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    (blockgrid.make_cutter if cutter else blockgrid.mark)(o);o.name=name;return o
try:
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    walls=[cube('wall_'+str(x),x,(10,2,10)) for x in (-10,10)]
    cutter=cube('wide_cutter',0,(30,4,4),True);blockcut.sync(bpy.context)
    for obj in bpy.context.selected_objects:obj.select_set(False)
    cutter.select_set(True);bpy.context.view_layer.objects.active=cutter
    before={o:blockcut.fingerprint(o) for o in walls}
    sources={o:blockcut.source(o) for o in walls};meshes=set(bpy.data.meshes)
    real=brushtools.write_brushes;written=[]
    def fail_second(obj,*args,**kwargs):
        written.append(obj.name)
        if len(written)==2:raise ValueError('injected second result commit failure')
        return real(obj,*args,**kwargs)
    with patch.object(brushtools,'write_brushes',fail_second):
        try:delete_objects(bpy.context,[cutter],1)
        except ValueError:pass
        else:raise AssertionError('Expected recut commit failure')
    assert len(written)==2,written
    assert cutter.name in bpy.context.view_layer.objects and cutter.select_get()
    assert bpy.context.view_layer.objects.active==cutter
    assert all(blockcut.fingerprint(o)==before[o] and blockcut.source(o)==sources[o] for o in walls)
    assert set(bpy.data.meshes)==meshes
    walls[0].scale.x=0;bpy.context.view_layer.update()
    try:delete_objects(bpy.context,[cutter],1)
    except ValueError:pass
    else:raise AssertionError('Expected invalid target failure')
    assert cutter.name in bpy.context.view_layer.objects and cutter.select_get()
    assert all(blockcut.fingerprint(o)==before[o] and blockcut.source(o)==sources[o] for o in walls)
    assert set(bpy.data.meshes)==meshes
    print('DELETE ROLLBACK PASS: invalid transform + later recut commit; geometry/source/links/selection restored',flush=True)
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
