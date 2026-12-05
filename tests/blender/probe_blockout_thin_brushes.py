"""Read-only saved-scene diagnosis; mutate only the isolated in-memory copy."""
import os,sys,json,traceback
from pathlib import Path
import bpy
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockcut,blockgrid
from hammerless.blender.brushtools import read_brushes
args=sys.argv[sys.argv.index('--')+1:]

def info(part):
    sides,convex,p=part;points=[v for f in p.faces for v in f]
    lo=[min(v[k] for v in points) for k in range(3)];hi=[max(v[k] for v in points) for k in range(3)]
    dims=[b-a for a,b in zip(lo,hi)]
    return dict(convex=convex,volume=p.volume(),lo=lo,hi=hi,dimensions=dims,thin=min(dims)<1,
                planes=sides,faces=p.faces)

def inspect():
    result=[];upm=bpy.context.scene.hammerless.units_per_meter
    for o in bpy.context.scene.objects:
        if not (blockgrid.is_blockout(o) or blockgrid.is_cutter(o)):continue
        visible,_=read_brushes(o,upm,snap=0)
        source,_=blockcut.read(o,upm)
        v=[info(p) for p in visible];s=[info(p) for p in source]
        d=dict(name=o.name,cutter=blockgrid.is_cutter(o),has_source=blockcut.source(o) is not None,
               protected=blockcut.protected(o),owner=o.get(blockcut.OWNER).name if o.get(blockcut.OWNER) else None,
               scope=o.get(blockcut.SCOPE),visible=v,source=s)
        result.append(d)
        if not d['cutter']:
            print('OBJECT',o.name,'source',len(s),'result',len(v),'protected',d['protected'],flush=True)
            for stage,parts in [('source',s),('result',v)]:
                for i,p in enumerate(parts):
                    if p['thin']:print('THIN',stage,o.name,i+1,'dims',p['dimensions'],'volume',p['volume'],flush=True)
    return result

try:
    bpy.ops.wm.open_mainfile(filepath=args[0],load_ui=False,use_scripts=False)
    print('UNITS',bpy.context.scene.hammerless.units_per_meter,flush=True)
    before=inspect()
    for o in bpy.context.scene.objects:
        if blockcut.INPUTS in o:del o[blockcut.INPUTS]
    blockcut.recut(bpy.context,bpy.context.scene.hammerless.units_per_meter)
    after=inspect()
    Path(args[1]).write_text(json.dumps(dict(before=before,after=after),indent=2))
    print('THIN PROBE COMPLETE',flush=True)
except Exception:
    traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
