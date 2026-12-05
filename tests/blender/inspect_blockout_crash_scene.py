"""Read a user scene without executing scripts or saving it; report cutter topology."""
import json, os, sys, traceback
from pathlib import Path
import bpy
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
try:
    scene = sys.argv[sys.argv.index('--scene')+1]
    bpy.ops.wm.open_mainfile(filepath=scene, load_ui=False, use_scripts=False)
    import hammerless
    hammerless.register()
    from hammerless.blender import blockcut, blockgrid
    for o in bpy.context.scene.objects:
        if o.type != 'MESH': continue
        src = blockcut.source(o)
        print(json.dumps(dict(name=o.name, cutter=blockgrid.is_cutter(o), blockout=blockgrid.is_blockout(o),
            verts=len(o.data.vertices), faces=len(o.data.polygons),
            source_faces=len(src.polygons) if src else None, scope=o.get(blockcut.SCOPE),
            owner=o.parent.name if o.parent else None, hidden=o.hide_get(),
            matrix=[list(row) for row in o.matrix_world], modifiers=[m.type for m in o.modifiers],
            collections=[c.name for c in o.users_collection])), flush=True)
    print('INSPECTION PASS', flush=True)
except Exception:
    traceback.print_exc(); sys.stdout.flush(); os._exit(1)
os._exit(0)
