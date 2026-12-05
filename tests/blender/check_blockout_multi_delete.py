"""Local/global cutter ownership, grouping, duplication and persistence."""
import sys, tempfile, os, traceback
from pathlib import Path
import bpy, bmesh
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockcut, blockgrid, blockworkspace as ws

def volume(obj):
    bm=bmesh.new(); bm.from_mesh(obj.data)
    try: return abs(bm.calc_volume())
    finally: bm.free()
def close(obj,n): assert abs(volume(obj)-n)<.02,(obj.name,volume(obj),n)
def cube(name,loc,size,cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc)
    obj=bpy.context.object;obj.name=name;obj.scale=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    (blockgrid.make_cutter if cutter else blockgrid.mark)(obj)
    obj.name=name
    return obj


from hammerless.blender import blockedit
try:
    from types import SimpleNamespace
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    a=cube('group',(0,0,0),(2,2,2))
    ws.append_shape(a,cube('second',(4,0,0),(2,2,2)),1)
    ws.append_shape(a,cube('third',(8,0,0),(2,2,2)),1)
    picks=[dict(hit=(a.name,(x,0,1),(0,0,1))) for x in (0,4)]
    area=SimpleNamespace(tag_redraw=lambda:None)
    context=SimpleNamespace(mode='OBJECT',area=area,region=SimpleNamespace(type='WINDOW'),scene=bpy.context.scene,
        view_layer=bpy.context.view_layer,selected_objects=list(bpy.context.selected_objects))
    reports=[]
    fake=SimpleNamespace(child=False,area=area,transform=None,owner_name=a.name,owner=lambda:a,
        pending='DELETE',ctrl_down=None,drag_start=None,component='BRUSH',selected_hit=picks[-1]['hit'],
        selections=picks,subtract=False,accepts=lambda obj:obj==a,clear_selection=lambda:None,
        rebuild_dim=lambda ctx:None,visibility=lambda ctx:None,selection_visuals=lambda ctx:None,
        status=lambda:None,report=lambda kind,text:reports.append((kind,text)))
    event=SimpleNamespace(type='NONE',value='NOTHING',ctrl=False,alt=False,shift=False,oskey=False)
    previous=ws.active;ws.active=fake
    try:assert ws.HL_OT_shape_workspace._modal(fake,context,event)=={'RUNNING_MODAL'}
    finally:ws.active=previous
    remaining=blockcut.read(a,1)[0]
    assert len(remaining)==1 and abs(remaining[0][2].volume()-8)<.01
    assert min(v[0] for face in remaining[0][2].faces for v in face)>6.9
    # Deleting the last visible brush must preserve unselected hidden geometry.
    ws.append_shape(a,cube('fourth',(12,0,0),(2,2,2)),1)
    parts,_=blockcut.read(a,1)
    index=next(i for i,(_s,_c,raw) in enumerate(parts) if min(v[0] for face in raw.faces for v in face)<8)
    hidden=blockedit.hide_parts(a,[index],1)
    fake.pending='DELETE';fake.selections=[dict(hit=(a.name,(12,0,1),(0,0,1)))];fake.selected_hit=fake.selections[0]['hit']
    ws.active=fake
    try:assert ws.HL_OT_shape_workspace._modal(fake,context,event)=={'RUNNING_MODAL'}
    finally:ws.active=previous
    assert a.name in bpy.data.objects and hidden.name in bpy.data.objects and hidden.hide_get()
    assert len(a.data.vertices)==0
    blockedit.show_all(bpy.context,1,[hidden])
    assert len(blockcut.read(a,1)[0])==1
    assert not reports,reports
    print('MULTI DELETE PASS: selected two removed, third preserved',flush=True)
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
