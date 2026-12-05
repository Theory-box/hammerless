"""Audit: delete complete brushes from two separate local cutter objects in one action."""
import os,sys,traceback
from pathlib import Path
from types import SimpleNamespace
import bpy,bmesh
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockcut,blockgrid,blockworkspace as ws

def cube(name,loc,size,cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc)
    o=bpy.context.object;o.scale=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    (blockgrid.make_cutter if cutter else blockgrid.mark)(o);o.name=name
    return o
try:
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    wall=cube('wall',(0,0,0),(50,4,50))
    cutters=[cube('cutter_'+str(x),(x,0,0),(4,8,16),True) for x in (-10,10)]
    for c in cutters:blockcut.set_owner(c,wall)
    blockcut.sync(bpy.context)
    names=[c.name for c in cutters]
    picks=[dict(hit=(c.name,(x,0,8),(0,0,1))) for c,x in zip(cutters,(-10,10))]
    area=SimpleNamespace(tag_redraw=lambda:None)
    ctx=SimpleNamespace(mode='OBJECT',area=area,region=SimpleNamespace(type='WINDOW'),scene=bpy.context.scene,
        view_layer=bpy.context.view_layer,selected_objects=list(bpy.context.selected_objects))
    reports=[]
    fake=SimpleNamespace(child=False,area=area,transform=None,owner_name=wall.name,owner=lambda:wall,
        pending='DELETE',ctrl_down=None,drag_start=None,component='BRUSH',selected_hit=picks[-1]['hit'],
        selections=picks,subtract=True,accepts=lambda o:ws.in_scope(o,wall,True),clear_selection=lambda:None,
        rebuild_dim=lambda ctx:None,visibility=lambda ctx:None,selection_visuals=lambda ctx:None,
        status=lambda:None,report=lambda kind,text:reports.append((kind,text)))
    event=SimpleNamespace(type='NONE',value='NOTHING',ctrl=False,alt=False,shift=False,oskey=False)
    ws.active=fake
    try:assert ws.HL_OT_shape_workspace._modal(fake,ctx,event)=={'RUNNING_MODAL'}
    finally:
        ws.active=None
        print('CUTTERS REMAINING',[name for name in names if name in bpy.data.objects],flush=True)
    assert not any(name in bpy.data.objects for name in names)
    assert not reports,reports
    bm=bmesh.new();bm.from_mesh(wall.data)
    try:assert abs(abs(bm.calc_volume())-10000)<.02
    finally:bm.free()
    print('MULTI CUTTER DELETE PASS',flush=True)
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
