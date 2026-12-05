"""Joining/separating mixed textured and unassigned brushes preserves both."""
import os,sys,traceback
from pathlib import Path
import bpy
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockgrid,blockcut,blocksession,blockstructure as structure

def cube(name,x):
    bpy.ops.mesh.primitive_cube_add(size=4,location=(x,0,0))
    o=bpy.context.object;o.name=name;blockgrid.mark(o);o.hammerless.role='BRUSH'
    return o

def appearance(o):
    parts,recs=blockcut.read(o,1)
    return sorted((round(sum(p[0] for f in raw.faces for p in f)/sum(map(len,raw.faces))),
                   tuple(sorted(recs[s[2]].material.name if recs[s[2]].material else '<none>' for s in raw.sides)))
                  for _,_,raw in parts)

try:
    bpy.context.scene.hammerless.units_per_meter=1
    for textured_active in (True,False):
        for o in list(bpy.data.objects):bpy.data.objects.remove(o,do_unlink=True)
        blockcut._known.clear();blockcut._dirty.clear();blocksession.clear_history_cache()
        textured=cube('Textured',-4);plain=cube('Unassigned',4)
        textured.data.materials.append(bpy.data.materials.new('Brick'))
        expected=sorted(appearance(textured)+appearance(plain))
        active=textured if textured_active else plain
        structure.join_objects(bpy.context,[textured,plain],active,1)
        assert appearance(active)==expected,(textured_active,appearance(active),expected)
        assert len(active.data.materials)==2 and None in active.data.materials[:]
        parts=blockcut.read(active,1)[0]
        index=next(i for i,(_,_,raw) in enumerate(parts) if sum(p[0] for f in raw.faces for p in f)>0)
        raw=parts[index][2];p=sum((Vector(p) for p in raw.faces[0]),Vector())/len(raw.faces[0])
        pick=dict(uid=blocksession.identity(active),source_index=index,hit=(active.name,tuple(p),raw.sides[0][0]))
        detached=structure.separate_brushes(bpy.context,[pick],lambda o:o==active,1)[0]
        assert sorted(appearance(active)+appearance(detached))==expected
    print('STRUCTURE MATERIALS PASS: mixed assigned/unassigned faces survive Join and Separate in both active-object orders',flush=True)
except Exception:
    traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
