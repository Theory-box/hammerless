"""Rectangle collection respects source-piece identity, scope and hidden state."""
import os, sys, traceback
from pathlib import Path
from types import SimpleNamespace
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockcut, blockedit, blockgrid, blockselect, blockworkspace as ws


def cube(name, x=0, cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=2, location=(x, 0, 0))
    obj=bpy.context.object
    obj.name=name
    (blockgrid.make_cutter if cutter else blockgrid.mark)(obj)
    return obj


def assert_hit_on_source(item, owner, upm):
    parts,_=blockcut.read(owner,upm)
    index=item['source_index']
    n=Vector(item['hit'][2]);p=Vector(item['hit'][1])*upm
    restricted=[(s,c and i==index,r) for i,(s,c,r) in enumerate(parts)]
    found=blockedit.find_piece(restricted,n,p.dot(n),p)
    assert found is not None and found[0]==index, item


def run():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    owner=cube('owner')
    ws.append_shape(owner,cube('touching',2),1)
    ws.append_shape(owner,cube('hidden_source',6),1)
    hidden=blockedit.hide_parts(owner,[2],1)
    # Hidden-fragment ownership also excludes it if its native hide flag is
    # manually cleared; it must not become an extra selectable source brush.
    hidden.hide_set(False)
    outsider=cube('other_owner')
    native_hidden=cube('native_hidden',2);native_hidden.hide_set(True)
    excluded=cube('excluded_layer',2)
    collection=bpy.data.collections.new('excluded_collection')
    bpy.context.scene.collection.children.link(collection)
    for old in list(excluded.users_collection):old.objects.unlink(excluded)
    collection.objects.link(excluded)
    bpy.context.view_layer.layer_collection.children[collection.name].exclude=True
    bpy.context.view_layer.update()
    context=SimpleNamespace(scene=bpy.context.scene,view_layer=bpy.context.view_layer,
                            region=SimpleNamespace(x=17,y=23))
    project=lambda p:(p[0]*100,p[2]*100)  # Front view, deliberately ignores depth.
    scoped=lambda obj:ws.in_scope(obj,owner,False)
    def collect(component,a=(-110,-110),b=(710,110),accept=scoped):
        return blockselect.collect(context,accept,component,a,b,project=project)

    all_verts=collect('CORNER')
    assert len(all_verts)==16, len(all_verts)
    assert {item['hit'][0] for item in all_verts}=={owner.name}
    assert {item['source_index'] for item in all_verts}=={0,1}
    upper=collect('CORNER',(-110,10),(310,110))
    assert len(upper)==8, len(upper)
    assert {round(item['points'][0][1],6) for item in upper}=={-1,1}, 'Back-side vertices must be included'
    shared=[item for item in upper if abs(item['points'][0][0]-1)<1e-6]
    assert len(shared)==4 and {item['source_index'] for item in shared}=={0,1}
    for component,count in [('EDGE',24),('SIDE',12),('BRUSH',2)]:
        items=collect(component)
        assert len(items)==count,(component,len(items),count)
        for item in items:assert_hit_on_source(item,owner,1)
    assert len(collect('SIDE',(-110,10),(310,110)))==2
    assert len(collect('BRUSH',(-10,-10),(10,10)))==1, 'Enclosed rectangle must hit the projected face'
    for item in all_verts:assert_hit_on_source(item,owner,1)

    # The regular-click representation has a different key from box picks.
    # Add must retain both independent brushes at a shared world vertex.
    shared_point=[item for item in shared if tuple(item['points'][0])==(1,-1,1)]
    assert len(shared_point)==2
    clicked=dict(shared_point[0]);clicked['key']=(owner.name,'CORNER',tuple(clicked['points']))
    combined=blockselect.combine([clicked],shared_point,'ADD')
    assert len(combined)==2 and {item['source_index'] for item in combined}=={0,1}
    # Even legacy coordinate-only keys cannot erase source-piece identity.
    neighbour=dict(shared_point[1]);neighbour['key']=clicked['key']
    assert not blockselect.equivalent(clicked,neighbour)
    assert len(blockselect.combine([clicked],[neighbour],'ADD'))==2
    assert blockselect.combine([clicked],[neighbour],'SUBTRACT')==[clicked]

    for component in ('SIDE','BRUSH'):
        incoming=collect(component)
        selected=incoming[0]
        clicked=dict(selected)
        clicked['key']=(owner.name,component,'native_click')
        if component=='SIDE':
            # Different points on the same source plane still denote one face.
            n=Vector(clicked['hit'][2]);tangent=n.orthogonal().normalized()*.1
            clicked['hit']=(owner.name,tuple(Vector(clicked['hit'][1])+tangent),tuple(n))
        assert blockselect.equivalent(clicked,selected)
        assert blockselect.combine([clicked],[selected],'SUBTRACT')==[]
        assert len(blockselect.combine([clicked],[selected],'ADD'))==1
    assert blockselect.combine(all_verts,upper,'REPLACE')==upper

    # Reject native-hidden objects even if an accept callback admits them.
    objects=collect(None,accept=lambda obj:blockgrid.is_blockout(obj) and not blockgrid.is_cutter(obj))
    assert set(objects)=={owner,outsider}, [obj.name for obj in objects]
    assert collect('BRUSH',accept=lambda obj:obj==native_hidden)==[]
    assert collect('BRUSH',accept=lambda obj:obj==hidden)==[]
    assert collect(None,accept=lambda obj:obj==excluded)==[]
    owner.hide_set(True)
    assert collect('CORNER')==[]
    owner.hide_set(False)
    local=cube('local_cutter',0,True);blockcut.set_owner(local,owner)
    foreign=cube('foreign_cutter',2,True);blockcut.set_owner(foreign,outsider)
    global_cutter=cube('global_cutter',4,True)
    bpy.context.view_layer.update()
    assert {item['hit'][0] for item in collect('BRUSH',accept=lambda obj:ws.in_scope(obj,owner,True))}=={local.name}
    assert set(collect(None,accept=blockgrid.is_cutter))=={local,foreign,global_cutter}
    print('BOX SELECT PASS: source identity, backside vertices, component hits, add/remove, hidden and owner scope',flush=True)


try:run()
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
