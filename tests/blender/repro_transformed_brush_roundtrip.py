"""Positive geometry/UV/paint roundtrip audit under reflected and parented transforms."""
import os,sys,traceback,math
from pathlib import Path
import bpy
from mathutils import Matrix,Vector
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockgrid,blockcut,blockedit
from hammerless.blender.extract import PAINTED

def capture(obj):
    uv=obj.data.uv_layers.active
    paint=obj.data.attributes[PAINTED]
    faces=[]
    for f in obj.data.polygons:
        pairs=[(obj.matrix_world@obj.data.vertices[obj.data.loops[i].vertex_index].co*32,Vector(uv.data[i].uv)) for i in f.loop_indices]
        faces.append((sum((p for p,u in pairs),Vector())/len(pairs),obj.data.materials[f.material_index].name,paint.data[f.index].value,pairs))
    return faces
try:
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=32
    for case in ('identity','reflected','nonuniform','parent-shear'):
        bpy.ops.mesh.primitive_cube_add(size=2);obj=bpy.context.object;blockgrid.mark(obj)
        for name in ('one','two'):obj.data.materials.append(bpy.data.materials.get(name) or bpy.data.materials.new(name))
        attr=obj.data.attributes.new(PAINTED,'INT','FACE')
        for face in obj.data.polygons:face.material_index=face.index%2;attr.data[face.index].value=face.index%2
        if case=='reflected':obj.scale=(-1,1,1)
        if case=='nonuniform':obj.rotation_euler.z=.43;obj.scale=(2,.5,1.5)
        if case=='parent-shear':
            parent=bpy.data.objects.new('scaled parent',None);bpy.context.collection.objects.link(parent)
            parent.scale=(2,.5,1);parent.rotation_euler.z=.3;obj.parent=parent;obj.rotation_euler.z=.7
        bpy.context.view_layer.update()
        before=capture(obj);parts,recs=blockcut.read(obj,32)
        assert len(parts)==1 and parts[0][1],case
        blockedit.write(obj,[p for _,_,p in parts],recs,32);bpy.context.view_layer.update()
        after=capture(obj);assert len(after)==len(before)
        for center,mat,paint,pairs in before:
            match=min(after,key=lambda f:(f[0]-center).length)
            assert (match[0]-center).length<.02 and match[1:3]==(mat,paint),(case,match[1:3],mat,paint)
            for point,uv in pairs:
                found=min(match[3],key=lambda item:(item[0]-point).length)
                assert (found[0]-point).length<.02,(case,'geometry')
                assert (found[1]-uv).length<.001,(case,'UV')
        reread,_=blockcut.read(obj,32);assert len(reread)==1 and reread[0][1]
        print('GEOMETRY ROUNDTRIP PASS',case,flush=True)
        bpy.data.objects.remove(obj,do_unlink=True);bpy.context.view_layer.update()
    print('TRANSFORMED GEOMETRY/MATERIAL/UV/PAINT PASS',flush=True)
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
