"""Audit reproduction: cutter deletion followed by recut failure must be atomic."""
import os,sys,traceback
from pathlib import Path
from types import SimpleNamespace
import bpy
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockgrid,blockcut,blockworkspace as ws

def cube(name,loc,size,cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc)
    obj=bpy.context.object;obj.scale=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    (blockgrid.make_cutter if cutter else blockgrid.mark)(obj)
    obj.name=name
    return obj
try:
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    wall=cube('wall',(0,0,0),(10,2,10))
    cutter=cube('cutter',(0,0,0),(2,4,4),True)
    blockcut.sync(bpy.context)
    wall.scale.x=0
    bpy.context.view_layer.update()
    for obj in bpy.context.selected_objects:obj.select_set(False)
    cutter.select_set(True);bpy.context.view_layer.objects.active=cutter
    fingerprints={obj:blockcut.fingerprint(obj) for obj in (wall,cutter)}
    source=blockcut.source(wall);meshes=set(bpy.data.meshes)
    reports=[]
    area=SimpleNamespace(tag_redraw=lambda:None)
    context=SimpleNamespace(mode='OBJECT',area=area,region=SimpleNamespace(type='WINDOW'),scene=bpy.context.scene,view_layer=bpy.context.view_layer,selected_objects=[cutter])
    fake=SimpleNamespace(child=False,area=area,transform=None,owner_name='',owner=lambda:None,
        pending='DELETE',ctrl_down=None,drag_start=None,component='BRUSH',selected_hit=None,
        selections=[],subtract=True,accepts=blockgrid.is_cutter,clear_selection=lambda:None,
        rebuild_dim=lambda ctx:None,visibility=lambda ctx:None,selection_visuals=lambda ctx:None,
        status=lambda:None,report=lambda kind,text:reports.append((kind,text)))
    event=SimpleNamespace(type='NONE',value='NOTHING',ctrl=False,alt=False,shift=False,oskey=False)
    ws.active=fake
    try:result=ws.HL_OT_shape_workspace._modal(fake,context,event)
    finally:ws.active=None
    failure=next((text for kind,text in reports if 'WARNING' in kind),None)
    print('DELETE_FAILURE',repr(failure),'CUTTER_SURVIVES','cutter' in bpy.data.objects,flush=True)
    assert result=={'RUNNING_MODAL'} and failure,reports
    assert 'cutter' in bpy.data.objects,'Failed delete removed the cutter without rollback'
    assert cutter.name in bpy.context.view_layer.objects and cutter.select_get()
    assert bpy.context.view_layer.objects.active==cutter
    assert all(blockcut.fingerprint(obj)==fingerprint for obj,fingerprint in fingerprints.items())
    assert blockcut.source(wall)==source and set(bpy.data.meshes)==meshes
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
