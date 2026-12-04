"""Shared face extrusion/materials, hollow groups, and axis snap regressions."""
import sys,os,traceback
from pathlib import Path
from types import SimpleNamespace
import bpy
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockedit,blockcut,blockgrid
from hammerless.blender.brushtools import CUTTER_TAG
try:
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    targets=[]
    for x in (0,4):
        bpy.ops.mesh.primitive_cube_add(size=2,location=(x,0,0))
        obj=bpy.context.object;blockgrid.mark(obj)
        parts,recs=blockcut.read(obj,1)
        found=blockedit.find_piece(parts,Vector((0,0,1)),1,Vector((x,0,1)))
        targets.append(dict(obj=obj,parts=parts,recs=recs,index=0,n=Vector((0,0,1)),d=1,found=found))
    plans=blockedit.plan_selection_extrude(targets,3)
    assert len(plans)==2
    for obj,raws,recs,original in plans:
        assert len(raws)==2 and abs(raws[-1].volume()-12)<.001
        assert max(v[2] for f in raws[-1].faces for v in f)==4
        assert recs[raws[-1].sides[0][2]]==next(t for t in targets if t['obj']==obj)['recs'][next(t for t in targets if t['obj']==obj)['found'][1][2]]
    assert blockedit.plan_selection_extrude(targets,3,Vector((3,0,0))) is None
    assert blockedit.plan_selection_extrude(targets,-1) is None
    # Two differently oriented faces of one object retain their own records.
    first=targets[0]
    side=blockedit.find_piece(first['parts'],Vector((1,0,0)),1,Vector((1,0,0)))
    records=dict(first['recs']);records[first['found'][1][2]]='top material';records[side[1][2]]='side material'
    top=dict(first,recs=records)
    right=dict(first,recs=records,found=side,n=Vector((1,0,0)),d=1)
    grouped=blockedit.plan_selection_extrude([top,right,top],3)
    assert len(grouped)==1 and len(grouped[0][1])==3
    new=grouped[0][1][1:]
    assert all(abs(raw.volume()-12)<.001 for raw in new)
    assert {grouped[0][2][raw.sides[0][2]] for raw in new}=={'top material','side material'}
    assert blockedit.plan_selection_extrude([top,right],1,Vector((1,0,2)))
    assert blockedit.plan_selection_extrude([top,right],1,Vector((-1,0,2))) is None
    assert blockedit.plan_selection_hollow(targets,.25)
    assert blockedit.plan_selection_hollow(targets,2) is None
    # Ctrl target wins over grid rounding; axis removes forbidden components.
    tool=SimpleNamespace(constraint_axis='X',constraint_value='',ed={'loc':Vector((1,2,3))},
        upm=1,grid=8,_foot_from=lambda *a:(0,0,Vector((7.3,20,30))))
    delta=blockedit.EditTools._axis_delta(tool,None,SimpleNamespace(ctrl=True),True)
    assert (delta-Vector((6.3,0,0))).length<1e-5
    tool.constraint_value='4'
    assert blockedit.EditTools._axis_delta(tool,None,SimpleNamespace(ctrl=True),True)==Vector((4,0,0))
    # Duplicate now uses Ctrl snapping too, preserving exact off-grid target.
    tool=SimpleNamespace(constraint_axis=None,tool='DUP',u=Vector((1,0,0)),v=Vector((0,1,0)),upm=1,
        pa=1,pb=2,_to_plane=lambda *a:None,_foot_from=lambda *a:(8,8,Vector((7.3,9.2,0))))
    delta,da,db=blockedit.EditTools._across(tool,None,SimpleNamespace(ctrl=True),True,True)
    assert (delta-Vector((6.3,7.2,0))).length<1e-5
    print('SNAP EXTRUDE PASS',flush=True)
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
