"""Exercise the real saved conflict in memory, without saving the input file."""
import os, sys, traceback
from pathlib import Path
from types import SimpleNamespace
import bpy
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockapply, blockcut, blockgrid, blocksession, blockworkspace as ws
from hammerless.blender.brushtools import read_brushes

try:
    path=sys.argv[sys.argv.index('--')+1]
    bpy.ops.wm.open_mainfile(filepath=path,load_ui=False,use_scripts=False)
    context=bpy.context
    upm=context.scene.hammerless.units_per_meter
    obj=bpy.data.objects['Brush.003']
    assert blockcut.protected(obj)
    before=blockcut.fingerprint(obj)
    sources={o.name:blockcut.source(o) for o in context.scene.objects if blockcut.source(o)}
    cuts={o.name:blockcut.fingerprint(o) for o in context.scene.objects if blockgrid.is_cutter(o)}
    own={o.name for o in context.scene.objects if blockgrid.is_cutter(o) and blockcut.owns(o,obj)}
    fake=SimpleNamespace(subtract=False,selections=[],owner=lambda:obj,accepts=lambda o:o==obj)
    ws.active=fake
    assert ws.whole_cut_targets(context)==[obj]
    fake.selections=[dict(uid=None,hit=(obj.name,(0,0,0),(0,0,1)))]
    assert ws.whole_cut_targets(context)==[]
    fake.selections=[]
    assert ws.available('APPLY_OBJECT_CUTS')
    count,removed=blockapply.apply_selected(context,upm,objects=ws.whole_cut_targets(context),accept=fake.accepts)
    assert count==1 and removed==len(own),(count,removed,own)
    assert blockcut.fingerprint(obj)==before,'Apply changed visible edited geometry'
    assert blockcut.source(obj) is None and not blockcut.protected(obj)
    assert all(blockcut.source(bpy.data.objects[name])==src for name,src in sources.items() if name!=obj.name)
    assert all(bpy.data.objects.get(name) is None for name in own)
    assert all(blockcut.fingerprint(bpy.data.objects[name])==fp for name,fp in cuts.items() if name not in own)
    ws.active=None
    blockcut.sync(context)
    assert blockcut.fingerprint(obj)==before
    # Old cached decomposition must update without deleting INPUTS manually.
    for name in ('Brush.002','Polygon'):
        owner=bpy.data.objects[name]
        parts,_=read_brushes(owner,upm,snap=0)
        thin=[]
        for index,(_,_,raw) in enumerate(parts):
            points=[p for face in raw.faces for p in face]
            if min(max(p[k] for p in points)-min(p[k] for p in points) for k in range(3))<1:thin.append(index)
        assert not thin,(name,thin)
        assert blockcut.source(owner)==sources[name]
    blockcut.prepare_export(context)
    from hammerless.blender.extract import extract_scene
    from hammerless.core.build import Report
    from hammerless.core.geometry import check_brush
    report=Report()
    ir,_=extract_scene(context,report,defer_textures=True)
    brushes=ir.brushes+[b for e in ir.entities for b in e.brushes]
    problems=[(p.source,p.message) for b in brushes for p in check_brush(b)]
    assert not report.errors,report.errors
    assert not problems,problems
    print('EXPORTED BRUSH VALIDATION PASS',len(brushes),'brushes',flush=True)
    print('SAVED CUT RECOVERY PASS: exact Brush.003 visible edits preserved; only its cutters removed; other cutters live; cached thin partitions repaired',flush=True)
except Exception:
    traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
