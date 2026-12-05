"""Audit export integration: hidden solids, cutters and excluded cutter collections."""
import os,sys,tempfile,traceback
from pathlib import Path
from unittest.mock import patch
import bpy
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockgrid,blockedit,blockcut,blockworkspace as ws,extract,ops
from hammerless.core.build import Report
from hammerless.core import build

def cube(name,x,size,cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=1,location=(x,0,0));o=bpy.context.object;o.scale=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    (blockgrid.make_cutter if cutter else blockgrid.mark)(o);o.name=name;return o

def volume(ir):
    result=0
    for brush in ir.brushes:
        signed=0
        for face in brush.faces:
            p=[Vector(v) for v in face.verts]
            for i in range(1,len(p)-1):signed+=p[0].dot(p[i].cross(p[i+1]))/6
        result+=abs(signed)
    return result

def snapshot():
    blockcut.prepare_export(bpy.context);rep=Report();ir,_=extract.extract_scene(bpy.context,rep,defer_textures=True)
    assert not rep.errors,rep.errors
    return ir
try:
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    s=bpy.context.scene.hammerless;s.units_per_meter=1;s.auto_seal=False;s.auto_sun=False
    wall=cube('wall',0,(10,2,10));ws.append_shape(wall,cube('second',20,(10,2,10)),1)
    cutter=cube('local',0,(2,4,4),True);blockcut.set_owner(cutter,wall);blockcut.sync(bpy.context)
    hidden=blockedit.hide_parts(wall,[0],1)
    ir=snapshot();assert abs(volume(ir)-384)<.02,(volume(ir),[b.source for b in ir.brushes])
    assert not any(b.source.startswith(cutter.name) for b in ir.brushes)
    print('HIDDEN SOLID + LIVE CUT EXPORT PASS',flush=True)
    blockedit.show_all(bpy.context,1,[hidden]);bpy.context.view_layer.update()
    coll=bpy.data.collections.new('Map');bpy.context.scene.collection.children.link(coll)
    cuts=bpy.data.collections.new('Cutters');coll.children.link(cuts);s.map_collection=coll
    for obj,dest in ((wall,coll),(cutter,cuts)):
        for old in list(obj.users_collection):old.objects.unlink(obj)
        dest.objects.link(obj)
    bpy.context.view_layer.update()
    lc=bpy.context.view_layer.layer_collection.children[coll.name].children[cuts.name];lc.exclude=True
    bpy.context.view_layer.update()
    for obj in bpy.context.selected_objects:obj.select_set(False)
    wall.select_set(True);bpy.context.view_layer.objects.active=wall
    from hammerless.blender.buildvisibility import map_visibility
    with map_visibility(bpy.context):
        full=snapshot();assert abs(volume(full)-384)<.02
    assert lc.exclude,'Build visibility did not restore excluded cutter collection'
    print('FULL BUILD VISIBILITY CONTROL PASS',flush=True)
    captured=[]
    def capture(ir,base=None):captured.append(ir);return '// audit-only VMF',Report()
    with tempfile.TemporaryDirectory() as folder,patch.object(ops,'game_root',return_value=None),patch.object(ops,'game_content',return_value=None),patch.object(ops,'work_dir',return_value=folder),patch.object(build,'piece_vmf',capture):
        path,report=ops.export_selected(None,bpy.context)
        assert path and not report.errors,report.errors
    assert lc.exclude,'Selected export did not restore excluded cutter collection'
    with patch.object(blockcut,'prepare_export',side_effect=ValueError('injected preparation failure')):
        path,report=ops.export_selected(None,bpy.context)
    assert path is None and report.errors==['injected preparation failure']
    assert lc.exclude,'Failed selected export did not restore excluded cutter collection'
    actual=volume(captured[0]);print('SELECTED EXCLUDED CUTTER EXPORT VOLUME',actual,'EXPECTED',384,flush=True)
    lc.exclude=False;bpy.context.view_layer.update()
    assert blockcut.apply(bpy.context,1)==1
    applied=snapshot();assert abs(volume(applied)-384)<.02
    assert not any(blockgrid.is_cutter(o) for o in bpy.context.scene.objects)
    assert blockcut.source(wall) is None
    print('APPLY CUTTERS EXPORT CONTROL PASS',flush=True)
    assert abs(actual-384)<.02,'Selected export lost local cutter in excluded collection'
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
