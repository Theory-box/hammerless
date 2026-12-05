"""Native/tool Reveal keeps whole shapes editable without exposing fragments."""
import os,sys,traceback
from pathlib import Path
from types import SimpleNamespace
import bpy
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockapply,blockcut,blockedit,blockgrid,blocksession,blockworkspace as ws

def cube(name,size,cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=1)
    obj=bpy.context.object;obj.name=name;obj.scale=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    (blockgrid.make_cutter if cutter else blockgrid.mark)(obj)
    obj.name=name
    return obj

try:
    for obj in list(bpy.data.objects):bpy.data.objects.remove(obj,do_unlink=True)
    ctx=bpy.context;ctx.scene.hammerless.units_per_meter=1
    wall=cube('Protected wall',(10,2,10));cutter=cube('Cut',(2,4,4),True)
    blockcut.set_owner(cutter,wall);blockcut.sync(ctx)
    for v in wall.data.vertices:
        if v.co.z<-4:v.co.z-=1
    wall.data.update();assert blockcut.protected(wall)
    before=blockcut.fingerprint(wall);source=blockcut.source(wall)
    wall[blockedit.HIDDEN]='';wall.hide_set(True)
    assert not blocksession.target_valid(wall,ctx)
    assert blockedit.show_all(ctx,1,[wall])==1
    assert not wall.hide_get() and blockedit.HIDDEN not in wall
    assert blockcut.source(wall)==source and blockcut.fingerprint(wall)==before and blockcut.protected(wall)

    wall[blockedit.HIDDEN]='';wall.hide_set(False)
    assert blocksession.target_valid(wall,ctx)
    blocksession.reconcile_revealed_objects(ctx)
    assert blockedit.HIDDEN not in wall and blockcut.fingerprint(wall)==before

    # A genuinely hidden whole cutter remains hidden across mode toggles.
    cutter[blockedit.HIDDEN]='';cutter.hide_set(True)
    fake=SimpleNamespace(accepts=lambda o:o==cutter)
    ws.HL_OT_shape_workspace.visibility(fake,ctx)
    assert cutter.hide_get() and blockedit.HIDDEN in cutter
    # Native unhide is honored before Add mode temporarily hides all cutters.
    cutter.hide_set(False);fake.accepts=lambda o:False
    ws.HL_OT_shape_workspace.visibility(fake,ctx)
    assert cutter.hide_get() and blockedit.HIDDEN not in cutter
    fake.accepts=lambda o:o==cutter
    ws.HL_OT_shape_workspace.visibility(fake,ctx)
    assert not cutter.hide_get() and blocksession.target_valid(cutter,ctx)

    fragment=cube('Detached fragment',(3,3,3))
    for marker,pointer in (('Protected wall',False),('',True)):
        fragment[blockedit.HIDDEN]=marker
        if pointer:fragment['hl_hidden_owner']=wall
        fragment.hide_set(False)
        assert not blocksession.target_valid(fragment,ctx)
        blocksession.reconcile_revealed_objects(ctx)
        assert fragment.get(blockedit.HIDDEN)==marker
    # Directly edited detached results still cannot be merged during Reveal.
    fragment[blockcut.UNCUT]=fragment.data.copy();fragment[blockcut.STAMP]='mismatch'
    fragment[blockcut.CONFLICT]='protected fragment';fragment.hide_set(True)
    fingerprint=blockcut.fingerprint(fragment)
    assert blockedit.show_all(ctx,1,[fragment])==0
    assert fragment.hide_get() and blockcut.fingerprint(fragment)==fingerprint
    assert blockcut.source(wall)==source and blockcut.fingerprint(wall)==before

    assert blockapply.apply_selected(ctx,1,objects=[wall])==(1,0)
    assert cutter.name in bpy.data.objects,'Hidden fragment still needs its cutter'
    assert blockcut.fingerprint(wall)==before and blockcut.source(wall) is None
    print('REVEAL RECOVERY PASS: protected whole reveal/apply, native reveal, mode toggles, hidden fragment preservation',flush=True)
except Exception:
    traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
