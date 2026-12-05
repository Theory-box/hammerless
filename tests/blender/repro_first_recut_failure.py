"""Fault-injection audit: a first recut commit failure must not leak a source mesh."""
import os,sys,traceback
from pathlib import Path
from unittest.mock import patch
import bpy
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockcut,blockedit,blockgrid,brushtools
try:
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    bpy.ops.mesh.primitive_cube_add(size=10);wall=bpy.context.object;wall.name='wall';blockgrid.mark(wall)
    parts,recs=blockcut.read(wall,1)
    bpy.ops.mesh.primitive_cube_add(size=2);cutter=bpy.context.object;blockgrid.make_cutter(cutter)
    before={m.as_pointer() for m in bpy.data.meshes};before_result=blockcut.fingerprint(wall)
    real=brushtools.write_brushes;calls=[]
    def fail_commit(*args,**kwargs):
        calls.append(1)
        if len(calls)==2:raise ValueError('injected recut mesh commit failure')
        return real(*args,**kwargs)
    with patch.object(brushtools,'write_brushes',fail_commit):
        try:blockedit.write(wall,[raw for _s,_c,raw in parts],recs,1)
        except ValueError:pass
        else:raise AssertionError('Expected injected commit failure')
    assert blockcut.source(wall) is None and blockcut.fingerprint(wall)==before_result
    leaked=[(m.name,m.users) for m in bpy.data.meshes if m.as_pointer() not in before]
    print('FAILED FIRST RECUT LEAKED',leaked,flush=True)
    assert not leaked,'Failure leaked source mesh'
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
