"""Compare saved cut-result stamps to isolated source regeneration (never save)."""
import os,sys,json,traceback,hashlib
from pathlib import Path
import bpy,numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockcut
from hammerless.blender.brushtools import write_brushes
args=sys.argv[sys.argv.index('--')+1:]

def data(obj):
    me=obj.data;out={}
    for group,field,width,dtype in (('vertices','co',3,np.float32),('loops','vertex_index',1,np.int32),
        ('polygons','loop_total',1,np.int32),('polygons','material_index',1,np.int32),
        ('polygons','use_smooth',1,np.bool_),('edges','use_edge_sharp',1,np.bool_)):
        collection=getattr(me,group);a=np.empty(len(collection)*width,dtype);collection.foreach_get(field,a)
        out[group+'.'+field]=a.tolist()
    out['materials']=[(s.material.name_full if s.material else None,s.link) for s in obj.material_slots]
    for uv in me.uv_layers:
        a=np.empty(len(uv.data)*2,np.float32);uv.data.foreach_get('uv',a);out['uv.'+uv.name]=a.tolist()
    painted=me.attributes.get('hl_tex_uv')
    if painted:
        a=np.empty(len(painted.data),np.int32);painted.data.foreach_get('value',a);out['painted']=a.tolist()
    return out

try:
    result=[]
    for path in args[:-1]:
        bpy.ops.wm.open_mainfile(filepath=path,load_ui=False,use_scripts=False)
        o=bpy.data.objects['Brush.003'];upm=bpy.context.scene.hammerless.units_per_meter
        saved=data(o);parts,recs=blockcut.read(o,upm)
        sets=[s for c,b,group in blockcut.cutters(bpy.context,upm) if blockcut.owns(c,o) and blockcut._reach(blockcut.box(o,blockcut.source(o)),b) for s in group]
        temp=o.copy();temp.data=o.data.copy()
        write_brushes(temp,blockcut._cut(parts,sets),recs,upm)
        regenerated=data(temp)
        changed=[key for key in saved if saved[key]!=regenerated.get(key)]
        d=dict(file=path,matrix=[list(r) for r in o.matrix_world],stamp=o.get(blockcut.STAMP),current=blockcut.fingerprint(o),
               regenerated=blockcut.fingerprint(temp),conflict=o.get(blockcut.CONFLICT),inputs=o.get(blockcut.INPUTS),
               saved=saved,expected=regenerated,source_vertices=[list(v.co) for v in blockcut.source(o).vertices])
        print('FILE',path,'conflict',d['conflict'],'stamp',d['stamp'],'current',d['current'],'regen',d['regenerated'],'changed',changed,flush=True)
        result.append(d)
        me=temp.data;bpy.data.objects.remove(temp);bpy.data.meshes.remove(me)
    Path(args[-1]).write_text(json.dumps(result,indent=2));print('CONFLICT PROBE COMPLETE',flush=True)
except Exception:
    traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
