"""Retained source selections survive edits, but never stale index reuse."""
import os
import sys
import traceback
from pathlib import Path
from types import SimpleNamespace
import bpy
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockcut,blockedit,blockgrid,blocksession,blockselection_result as result


def cube(name,x):
    bpy.ops.mesh.primitive_cube_add(size=4,location=(x,0,0))
    obj=bpy.context.object;obj.name=name;blockgrid.mark(obj)
    return obj


def target(obj,point,points=None):
    parts,recs=blockcut.read(obj,1)
    normal=Vector((0,0,1));point=Vector(point)
    found=blockedit.find_piece(parts,normal,point.z,point)
    assert found is not None
    item=dict(obj=obj,parts=parts,recs=recs,index=found[0],found=found,
        n=normal,d=point.z,loc=point,points=[Vector(p) for p in points] if points else None)
    return item


def commit(plans):
    for obj,pieces,recs,_old in plans:blockedit.write(obj,pieces,recs,1)
    bpy.context.view_layer.update()


def check_hit(item):
    obj=blocksession.resolve_object(item['uid'])
    parts,_records=blockcut.read(obj,1)
    name,point,normal=item['hit'];normal=Vector(normal);point=Vector(point)
    found=blockedit.find_piece([(s,c and i==item['source_index'],raw) for i,(s,c,raw) in enumerate(parts)],normal,point.dot(normal),point)
    assert found is not None,(name,point,normal)
    assert item['face']==-1,'retained a stale displayed mesh polygon index'


def move_case(sub,coordinates,delta):
    a=cube('Move'+sub,0);b=cube('Move'+sub+'B',10)
    items=[]
    for obj,x in ((a,0),(b,10)):
        points=[Vector(p)+Vector((x,0,0)) for p in coordinates] if coordinates else None
        point=points[0] if points else Vector((x,0,2))
        items.append(target(obj,point,points))
    plans=blockedit.plan_selection_move(items,sub,Vector(delta))
    assert plans is not None
    child=SimpleNamespace(tool='MOVE',sub=sub,workspace_group=items,ed=items[-1],
        group_plans=plans,selection_delta=Vector(delta),mouse_px=(123,456))
    descriptors=result.describe(child)
    assert len(descriptors)==2
    assert result.resolve(descriptors,bpy.context)==[],'accepted old source at reused indices'
    commit(plans)
    selected=result.resolve(descriptors,bpy.context)
    if len(selected)!=2:
        for descriptor in descriptors:
            obj=blocksession.resolve_object(descriptor['uid']);parts,_=blockcut.read(obj,1)
            print('RETAIN DEBUG',sub,obj.name,'valid',blocksession.target_valid(obj,bpy.context),'protected',blockcut.protected(obj),
                  'descriptor',descriptor,'parts',[(convex,result._vertices(piece)) for _s,convex,piece in parts],flush=True)
    assert len(selected)==2
    for item,old in zip(selected,items):
        check_hit(item)
        assert item['source_index']==0 and item['key'][1]==sub
        if coordinates:
            for got,point in zip(item['points'],old['points']):
                assert (Vector(got)-(point+Vector(delta))).length<.005
        if sub=='SIDE':assert abs(item['hit'][1][2]-5)<.005
    if sub in ('CORNER','EDGE'):
        assert any(Vector(item['hit'][2]).dot(Vector((0,0,1)))<.999 for item in selected),'did not use the changed incident face normal'
    payload=result.package(selected,bpy.context)
    # A large vertex selection must hash its source mesh once per object.
    snapshot=blocksession.snapshot;calls=[]
    def counted(obj,context):
        calls.append(blocksession.identity(obj));return snapshot(obj,context)
    blocksession.snapshot=counted
    try:result.package(selected*3,bpy.context)
    finally:blocksession.snapshot=snapshot
    assert len(calls)==2 and len(set(calls))==2,calls
    a.name+='Renamed'
    restored=result.take_package(payload,bpy.context)
    assert restored and restored[0]['hit'][0]==a.name
    # Internal cutter refresh can replace a datablock with identical geometry.
    b.data=b.data.copy()
    assert result.take_package(payload,bpy.context),'identical mesh refresh cleared selection'
    b.hide_set(True)
    assert result.take_package(payload,bpy.context) is None
    b.hide_set(False)
    assert result.take_package(payload,bpy.context)
    b.data.vertices[0].co.x+=1;b.data.update()
    assert result.take_package(payload,bpy.context) is None
    for obj in (a,b):bpy.data.objects.remove(obj,do_unlink=True)


try:
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    move_case('CORNER',[(2,2,2)],(0,0,1))
    move_case('EDGE',[(2,-2,2),(2,2,2)],(1,0,1))
    move_case('SIDE',None,(0,0,3))
    move_case('BRUSH',None,(3,0,1))

    a=cube('DuplicateA',0);b=cube('DuplicateB',20)
    targets=[target(a,(0,0,2)),target(b,(20,0,2))]
    plans=blockedit.plan_selection_duplicate(targets,[Vector((0,10,0)),Vector((0,20,0))])
    child=SimpleNamespace(tool='DUP',workspace_group=targets,ed=targets[-1],group_plans=plans,mouse_px=(10,20))
    descriptors=result.describe(child);commit(plans)
    selected=result.resolve(descriptors,bpy.context)
    assert len(selected)==4 and {item['source_index'] for item in selected}=={1,2}
    for item in selected:check_hit(item)
    assert all(item['key'][1]=='BRUSH' for item in selected)

    # Extrude's newly created top faces remain selected, independently per owner.
    targets=[target(a,(0,0,2)),target(b,(20,0,2))]
    plans=blockedit.plan_selection_extrude(targets,3)
    child=SimpleNamespace(tool='EXTRUDE',workspace_group=targets,ed=targets[-1],group_plans=plans,mouse_px=(10,20))
    descriptors=result.describe(child);commit(plans)
    selected=result.resolve(descriptors,bpy.context)
    assert len(selected)==2 and all(item['source_index']==3 for item in selected)
    assert all(item['key'][1]=='SIDE' and abs(item['hit'][1][2]-5)<.005 for item in selected)
    for item in selected:check_hit(item)

    # Whole brush transform support chooses source faces, unaffected by mesh IDs.
    item=result.brush_selection(a,0,bpy.context)
    assert item is not None and item['key'][1]=='BRUSH';check_hit(item)
    payload=result.package([item],bpy.context)
    name=a.name;bpy.data.objects.remove(a,do_unlink=True)
    replacement=cube(name,0)
    assert result.take_package(payload,bpy.context) is None,'same-name replacement inherited selection'
    print('SELECTION RESULT PASS: corner/edge/face/brush move, new copies, extrusion, rename and stale rejection',flush=True)
except Exception:
    traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
