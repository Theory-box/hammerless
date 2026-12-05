"""Read a saved scene in an isolated process; never writes the supplied file."""
import os,sys,traceback,json
from pathlib import Path
import bpy
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
args=sys.argv[sys.argv.index('--')+1:]
try:
    bpy.ops.wm.open_mainfile(filepath=args[0],load_ui=False,use_scripts=False)
    import hammerless
    hammerless.register()
    from hammerless.blender import blockcut,blockgrid
    print('FILE',bpy.data.filepath,flush=True)
    print('SCENE',len(bpy.data.objects),'objects',flush=True)
    obj=bpy.data.objects.get(args[1] if len(args)>1 else 'Brush.002')
    if obj is None:raise ValueError('Object absent from saved file')
    src=blockcut.source(obj)
    print('OBJECT',json.dumps(dict(name=obj.name,polygons=len(obj.data.polygons),vertices=len(obj.data.vertices),
        source_polygons=len(src.polygons) if src else 0,stamp=obj.get(blockcut.STAMP),
        fingerprint=blockcut.fingerprint(obj),conflict=obj.get(blockcut.CONFLICT),
        hidden=obj.hide_get(),hidden_brush=obj.get('hl_hidden_brush'),mode=obj.mode,
        matrix=[list(row) for row in obj.matrix_world],materials=[m.name if m else None for m in obj.data.materials])),flush=True)
    print('CUTTERS',[(o.name,o.get(blockcut.SCOPE),getattr(o.get(blockcut.OWNER),'name',None)) for o in bpy.data.objects if blockgrid.is_cutter(o)],flush=True)
    if src is not None and len(src.polygons)<20000:
        print('PROTECTED',blockcut.protected(obj),'CONFLICT',obj.get(blockcut.CONFLICT),flush=True)
        if '--verify-repair' in args:
            from hammerless.blender import blockedit
            assert not blockcut.protected(obj)
            upm=bpy.context.scene.hammerless.units_per_meter
            parts,records=blockcut.read(obj,upm)
            before=blockcut.fingerprint(obj)
            blockedit.write(obj,[p[2] for p in parts],records,upm)
            assert not blockcut.protected(obj)
            assert blockcut.fingerprint(obj)==before,'Regenerating the untouched brushes changed the visible mesh'
            print('REPAIR PASS: source edit path succeeds; exact visible fingerprint unchanged',flush=True)
    print('INSPECT PASS: no scene writes',flush=True)
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
