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
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    a=cube('owner',(0,0,0),(10,2,10));extra=cube('extra',(20,0,0),(10,2,10))
    ws.append_shape(a,extra,1)
    cutter=cube('local',(0,0,0),(2,4,4),True);blockcut.set_owner(cutter,a);blockcut.sync(bpy.context)
    close(a,384)
    hidden=blockedit.hide_parts(a,[0],1)
    assert hidden.hide_get() and hidden.get('hl_hidden_owner')==a
    close(hidden,184);close(a,200)
    clones=ws.duplicate_objects(bpy.context,[a]);clone=clones[0]
    dependents=ws.owned_dependents(bpy.context,clone)
    hidden_copy=next(o for o in dependents if o.get('hl_hidden_owner')==clone)
    assert hidden_copy.hide_get()
    clone.location.x=40;bpy.context.view_layer.update();blockcut.sync(bpy.context)
    close(hidden_copy,184);close(clone,200)
    assert blockedit.show_all(bpy.context,1,[hidden])==1
    close(a,384)
    assert blockedit.show_all(bpy.context,1,[hidden_copy])==1
    close(clone,384)
    # Axis extrusion supports a slanted face displaced along a world axis.
    from hammerless.core import csg
    from mathutils import Vector
    face=[(0,0,0),(2,0,0),(2,2,0),(0,2,0)]
    result=blockedit.plan_extrude([],face,Vector((0,0,1)),0,4,0,Vector((2,0,4)))
    assert result and abs(result[1][0].volume()-16)<.001
    # Independent and coplanar face movement, including a selected subset.
    block=blockcut.read(cube('test bevel',(100,0,0),(10,10,10)),1)[0]
    raw=block[0][2]
    shifted=blockedit.plan_shift(block,0,Vector((20,0,0)))[0][0]
    parts=block+[(shifted.sides,True,shifted)]
    single=blockedit.plan_move(parts,Vector((0,0,1)),5,3,[0])
    together=blockedit.plan_move(parts,Vector((0,0,1)),5,3)
    assert max(v[2] for f in single[0][1].faces for v in f)==5
    assert abs(max(v[2] for f in together[0][1].faces for v in f)-8)<.001
    target=bpy.data.objects['test bevel']
    targets=[dict(obj=target,parts=parts,recs={},index=i,n=Vector((0,0,1)),d=5) for i in (0,1)]
    group=blockedit.plan_selection_move(targets,'SIDE',Vector((0,0,3)))
    assert group and all(abs(max(v[2] for f in raw.faces for v in f)-8)<.001 for raw in group[0][1])
    single_group=blockedit.plan_selection_move(targets[:1],'SIDE',Vector((0,0,3)))
    assert max(v[2] for f in single_group[0][1][1].faces for v in f)==5
    from types import SimpleNamespace
    wheel=SimpleNamespace(tool='BEVEL',bevel_segments=1,stage='EDIT')
    assert blockedit.EditTools._edit_wheel(wheel,True) and wheel.bevel_segments==2
    hollow=blockedit.plan_hollow(parts,1,[0])
    assert hollow and hollow[0][-1] is shifted
    # Moving all six selected faces by more than a brush width is a translation,
    # not six sequential changes that collapse the brush halfway through.
    all_faces=[dict(obj=target,parts=block,recs={},index=0,n=Vector(n),d=d) for n,d,_tag in raw.sides]
    translated=blockedit.plan_selection_move(all_faces,'SIDE',Vector((20,20,20)))
    assert translated and abs(translated[0][1][0].volume()-1000)<.01
    # Regression: a constrained face group retains the world-axis vector,
    # rather than projecting it onto the active face and moving another face up.
    from hammerless.blender import drawbrush
    ed=dict(obj=target,parts=block,recs={},index=0,n=Vector((1,0,1)).normalized(),d=0,
            loc=Vector((0,0,0)),lines=[])
    targets=[dict(obj=target,parts=block,recs={},index=0,n=Vector(n),d=d)
             for n,d,_tag in raw.sides if n[0]>.99 or n[2]>.99]
    fake=SimpleNamespace(ed=ed,upm=1,tool='MOVE',sub='SIDE',region=None,rv3d=None,
        mouse_px=(0,0),hold_px=(0,0),constraint_axis='X',workspace_edit='MOVE',coplanar=False,
        workspace_group=targets,_mouse=lambda e:(0,0),_axis_delta=lambda *args:Vector((8,0,0)))
    location=blockedit.view3d_utils.region_2d_to_location_3d
    blockedit.view3d_utils.region_2d_to_location_3d=lambda *args:Vector((0,0,0))
    try:blockedit.EditTools._edit_adjust(fake,None,SimpleNamespace(),True)
    finally:blockedit.view3d_utils.region_2d_to_location_3d=location
    assert fake.group_plans and max(v[2] for f in fake.group_plans[0][1][0].faces for v in f)==5
    fake.constraint_axis=None;fake.workspace_draw=False;fake._status=lambda c:None
    fake.report=lambda *args:None;fake.ed=dict(ed,n=Vector((0,0,1)))
    event=SimpleNamespace(type='X',value='PRESS',ctrl=False,alt=False,oskey=False)
    fake.area=1;fake.stage='EDIT';fake._over_view=lambda *args:True
    drawbrush.HL_OT_draw_brush._modal(fake,SimpleNamespace(mode='OBJECT',area=1,region=SimpleNamespace(type='WINDOW')),event)
    assert fake.constraint_axis=='X', 'Other selected side permits axis tangent to active top'
    previous=ws.active
    try:
        for component in ('CORNER','EDGE','SIDE','BRUSH'):
            ws.active=SimpleNamespace(owner=lambda:target,component=component,selected_hit=None,selections=[])
            assert ws.available('CUT'),component
            assert not ws.available('HOLLOW'),component
    finally:ws.active=previous
    # Circular bevels preserve convexity and generate the requested number of cuts.
    s1=next(side for side in raw.sides if side[0][0]>.99)
    s2=next(side for side in raw.sides if side[0][2]>.99)
    for segments in (1,2,4,8,16):
        bevel=blockedit.plan_bevel(block,0,s1,s2,Vector((105,0,5)),2,999,segments)
        assert bevel is not None,segments
        changed=bevel[1][0]
        assert len([side for side in changed.sides if side[2]==999])==min(segments,blockedit.bevel_segment_limit(s1,s2,2))
        assert 0<abs(changed.volume())<1000, (segments,changed.volume(),raw.volume(),s1,s2)
        for face in changed.faces:
            for vertex in face:assert blockedit._inside(changed.sides,Vector(vertex))
    print('HIDE PASS: local cuts, hidden fragments, parent movement, duplicate, reveal, axis extrusion',flush=True)
except Exception: traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
