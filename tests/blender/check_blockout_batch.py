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
    from mathutils import Vector,Matrix
    from hammerless.blender.blocktransform import TransformSession
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    a=cube('windows',(0,0,0),(2,2,2),True)
    for x in (4,8):ws.append_shape(a,cube('piece',(x,0,0),(2,2,2),True),1)
    parts,recs=blockcut.read(a,1)
    targets=[dict(obj=a,parts=parts,recs=recs,index=i) for i in range(3)]
    plans=blockedit.plan_selection_duplicate(targets,[Vector((0,0,4)),Vector((0,0,8))])
    assert len(plans)==1 and len(plans[0][1])==9
    blockedit.write(a,plans[0][1],recs,1)
    rows=blockcut.read(a,1)[0]
    assert len(rows)==9
    for z in (0,4,8):assert len([raw for _s,_c,raw in rows if abs(sum(v[2] for f in raw.faces for v in f)/sum(len(f) for f in raw.faces)-z)<.01])==3
    # Object mode duplicates all selected objects independently using the same transform.
    b=cube('objectA',(20,0,0),(2,2,2),True);c=cube('objectB',(24,0,0),(2,2,2),True)
    session=TransformSession([b,c],'MOVE',1,1,(0,0),True)
    session.matrix=Matrix.Translation((0,0,5))
    copies=session.commit(bpy.context,ws.duplicate_objects)
    assert len(copies)==2 and all(abs(o.location.z-5)<.001 for o in copies)
    assert copies[0].data!=b.data and copies[1].data!=c.data
    # Line cut remains a geometric split, not subtraction; volume is preserved.
    parts,_=blockcut.read(b,1)
    split=blockedit.plan_cut(parts,((1,0,0),20,999))
    assert split and len(split[0])==2 and abs(sum(raw.volume() for raw in split[0])-8)<.001
    from types import SimpleNamespace
    from hammerless.blender import drawbrush
    fake=SimpleNamespace(tool='DRAW',stage='HOVER',workspace_scope='',workspace_draw=True,
        _shapes=lambda:('BLOCK','POLYGON'),poly=None)
    actions=dict((action,title) for title,action in drawbrush.tool_menu_actions(fake))
    assert 'SHAPE:BLOCK' in actions and 'SHAPE:POLYGON' in actions and 'TOGGLE' in actions
    fake.stage='POLY';fake.poly=[(0,0),(1,0),(1,1)]
    actions=dict((action,title) for title,action in drawbrush.tool_menu_actions(fake))
    assert 'KEY:RET' in actions and 'TOGGLE' not in actions and 'Cancel current shape' in actions['SHAPE:BLOCK']
    previous=ws.active
    try:
        ws.active=SimpleNamespace(owner=lambda:a,component='BRUSH',selected_hit=('windows',(0,0,1),(0,0,1)),selections=[1,2,3])
        assert ws.available('DUPLICATE')
    finally:ws.active=previous
    fake=SimpleNamespace(workspace_draw=True,workspace_edit='',tap=('pending',),menu_action=None,workspace_drag=False,stage='HOVER',area=1,_over_view=lambda *args:True,_pick_view=lambda *args:None)
    context=SimpleNamespace(mode='OBJECT',area=1,region=SimpleNamespace(type='WINDOW'))
    event=SimpleNamespace(type='RIGHTMOUSE',value='PRESS',ctrl=True,shift=False,alt=False,oskey=False)
    fake._end=lambda *args:None
    assert drawbrush.HL_OT_draw_brush._modal(fake,context,event)=={'CANCELLED'} and fake.tap is None
    context.area=2
    assert drawbrush.HL_OT_draw_brush._modal(fake,context,event)=={'PASS_THROUGH'}
    previous_op=drawbrush._draw['op']
    try:
        drawbrush._draw['op']=object()
        parent=SimpleNamespace(child=True,area=1)
        context.mode='OBJECT'
        assert ws.HL_OT_shape_workspace._modal(parent,context,event)=={'PASS_THROUGH'}
    finally:drawbrush._draw['op']=previous_op
    print('BATCH PASS: three-brush rows, object group duplication, independent data, line cut',flush=True)
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)

