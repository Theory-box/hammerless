"""Audit transform preview/commit agreement, including rotated axis scaling."""
import sys,os,traceback
from pathlib import Path
import bpy,bmesh
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockgrid,blockcut,blockworkspace as ws
from hammerless.blender.blocktransform import TransformSession

def points(obj):return [obj.matrix_world@v.co for v in obj.data.vertices]
def cube():
    bpy.ops.mesh.primitive_cube_add(size=2)
    obj=bpy.context.object;blockgrid.mark(obj);bpy.context.view_layer.update();return obj
try:
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    failures=[]
    for angle,axis,factor in ((0,'X',2),(45,None,2),(45,'X',2),(30,'Y',.5)):
        obj=cube()
        rotation=TransformSession([obj],'ROTATE',1,8,(0,0));rotation.axis='Z';rotation.set_value(angle)
        rotation.commit(bpy.context,ws.duplicate_objects)
        scale=TransformSession([obj],'SCALE',1,8,(0,0));scale.axis=axis;scale.set_value(factor)
        expected=[scale.matrix@p for p in points(obj)]
        expected_volume=abs((scale.matrix@obj.matrix_world).determinant())*8
        scale.commit(bpy.context,ws.duplicate_objects)
        error=max((a-b).length for a,b in zip(points(obj),expected))
        bm=bmesh.new();bm.from_mesh(obj.data)
        actual_volume=abs(obj.matrix_world.determinant()*bm.calc_volume(signed=True));bm.free()
        print('SCALE CASE',angle,axis,factor,'MAX_VERTEX_ERROR',error,'VOLUME',actual_volume,'EXPECTED',expected_volume,flush=True)
        if error>1e-5:failures.append((angle,axis,factor,error))
        if abs(actual_volume-expected_volume)>1e-4:failures.append(('volume',actual_volume,expected_volume))
        bpy.data.objects.remove(obj,do_unlink=True);bpy.context.view_layer.update()
    assert not failures,failures
    print('TRANSFORM PREVIEW AGREEMENT PASS',flush=True)
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
