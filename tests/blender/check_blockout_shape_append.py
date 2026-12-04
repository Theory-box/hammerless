import sys, os, traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import bpy
from mathutils import Vector
import hammerless
hammerless.register()
from hammerless.blender.drawbrush import Drawn, add_shape, frame_for
from hammerless.blender import blockworkspace as ws, blockcut, blockgrid

def run():
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    n,u,v=frame_for(Vector((0,0,1)))
    for shape in ('BLOCK','ARCH','STAIRS','RAMP','CYLINDER','ROOM'):
        target=add_shape(bpy.context,Drawn('BLOCK',n,u,v,0,-200,0,-100,100,16,32))
        addition=add_shape(bpy.context,Drawn(shape,n,u,v,0,0,0,128,64,128,32))
        cutter=add_shape(bpy.context,Drawn('BLOCK',n,u,v,0,-190,10,-170,30,32,32))
        blockgrid.make_cutter(cutter);blockcut.set_owner(cutter,target)
        blockcut.recut(bpy.context,32,objs=[target])
        assert blockcut.source(target) is not None
        material=bpy.data.materials.new('Arch material')
        addition.data.materials.append(material)
        before=len(target.data.polygons); added=len(addition.data.polygons)
        ws.append_shape(target,addition,32)
        print(shape, before, added, len(target.data.polygons),flush=True)
        assert len(target.data.polygons)>before,shape
    print('SHAPE APPEND PASS',flush=True)
try:run()
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)

