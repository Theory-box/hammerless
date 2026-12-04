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
    from hammerless.blender import drawbrush
    area=SimpleNamespace(tag_redraw=lambda:None)
    context=SimpleNamespace(mode='OBJECT',area=area,region=SimpleNamespace(type='WINDOW'))
    fake=SimpleNamespace(child=False,area=area,transform=None,owner_name='',owner=lambda:None,
        pending='LEAVE',ctrl_down=None,drag_start=None,finish=lambda ctx:{'CANCELLED'})
    def event(kind,value='NOTHING'):
        return SimpleNamespace(type=kind,value=value,ctrl=False,alt=False,shift=False,oskey=False)
    assert ws.HL_OT_shape_workspace._modal(fake,context,event('LEFTMOUSE','RELEASE'))=={'RUNNING_MODAL'}
    assert fake.pending=='LEAVE'
    assert ws.HL_OT_shape_workspace._modal(fake,context,event('WHEELUPMOUSE','PRESS'))=={'PASS_THROUGH'}
    assert fake.pending=='LEAVE'
    dirty=blockgrid.dirty;blockgrid.dirty=lambda:False
    try:assert ws.HL_OT_shape_workspace._modal(fake,context,event('TIMER'))=={'CANCELLED'}
    finally:blockgrid.dirty=dirty
    assert fake.pending is None
    stale=SimpleNamespace(name='deselected')
    selected=SimpleNamespace(name='selected',type='MESH',get=lambda key:False,visible_get=lambda:True)
    fake.accepts=lambda obj:True;fake.report=lambda *args:None;fake.owner_name=''
    context.selected_objects=[];context.view_layer=SimpleNamespace(objects=SimpleNamespace(active=stale))
    ws.HL_OT_shape_workspace.switch_scope(fake,context)
    assert fake.owner_name=='','Tab entered stale deselected active object'
    context.selected_objects=[selected]
    fake.clear_selection=lambda:None;fake.visibility=lambda ctx:None;fake.rebuild_dim=lambda ctx:None
    fake.selection_visuals=lambda ctx:None;fake.status=lambda:None
    ws.HL_OT_shape_workspace.switch_scope(fake,context)
    assert fake.owner_name=='selected'
    fake.ctrl_down=('pending',);fake.drag_start=(0,0);context.area=object()
    assert ws.HL_OT_shape_workspace._modal(fake,context,event('MOUSEMOVE'))=={'PASS_THROUGH'}
    assert fake.ctrl_down is None and fake.drag_start is None
    context.area=area
    fake.ctrl_down=('pending',);fake.drag_start=(0,0)
    assert ws.HL_OT_shape_workspace._modal(fake,context,event('WINDOW_DEACTIVATE'))=={'PASS_THROUGH'}
    assert fake.ctrl_down is None and fake.drag_start is None
    # Overlay sidebar can retain WINDOW context: both child and parent must pass.
    area.regions=[SimpleNamespace(type='UI',x=40,y=0,width=60,height=100)]
    context.region=SimpleNamespace(type='WINDOW',x=0,y=0,width=100,height=100)
    click=event('LEFTMOUSE','PRESS');click.mouse_x=50;click.mouse_y=50
    child=drawbrush._draw['op'];drawbrush._draw['op']=SimpleNamespace(tool='MOVE');fake.child=True
    try:assert ws.HL_OT_shape_workspace._modal(fake,context,click)=={'PASS_THROUGH'}
    finally:drawbrush._draw['op']=child;fake.child=False
    area.type='NODE_EDITOR'
    assert ws.HL_OT_shape_workspace._modal(fake,context,event('TIMER'))=={'CANCELLED'}
    print('MENU DISPATCH PASS: release and navigation preserve queued action',flush=True)
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
