"""Cutter lifecycle regressions; isolated scene, no user file saves."""
from pathlib import Path
import sys,json,traceback
import bpy,bmesh
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from hammerless.blender import props,blockcut,blockgrid,blockedit

def run():
    props.register();blockcut.register()
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    def cube(name,loc,size,cutter=False):
        bpy.ops.mesh.primitive_cube_add(size=1,location=loc)
        o=bpy.context.object;o.name=name;o.scale=size
        bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
        (blockgrid.make_cutter if cutter else blockgrid.mark)(o)
        return o
    def volume(o):
        bm=bmesh.new();bm.from_mesh(o.data)
        try:return abs(bm.calc_volume())
        finally:bm.free()
    def close(o,want):assert abs(volume(o)-want)<.01,(o.name,volume(o),want)
    w=cube('wall',(0,0,0),(10,2,10));blue=bpy.data.materials.new('blue');w.data.materials.append(blue)
    c=cube('cut',(0,0,0),(2,4,4),True)
    blockcut.sync(bpy.context);close(w,184)
    c.location.x=100;blockcut.sync(bpy.context);close(w,200)
    c.location.x=0;blockcut.sync(bpy.context);close(w,184)
    bpy.data.objects.remove(c,do_unlink=True);blockcut.sync(bpy.context);close(w,200)
    assert blockcut.source(w) is None
    c=cube('cut',(100,0,0),(2,4,4),True);blockcut.sync(bpy.context)
    c.location.x=0
    assert blockcut.apply(bpy.context,1)==1
    close(w,184);assert blockcut.source(w) is None
    # Fresh target: appearance edits survive recut, export refuses an unresolved result.
    w2=cube('painted',(30,0,0),(10,2,10));w2.data.materials.append(blue)
    c=cube('cut',(30,0,0),(2,4,4),True);blockcut.sync(bpy.context)
    red=bpy.data.materials.new('red');w2.data.materials.append(red)
    for p in w2.data.polygons:p.material_index=1
    blockcut.sync(bpy.context)
    assert w2.get(blockcut.CONFLICT)
    assert all(w2.data.materials[p.material_index]==red for p in w2.data.polygons)
    try:blockcut.prepare_export(bpy.context)
    except ValueError:pass
    else:raise AssertionError('Conflicted result exported silently')
    blockcut.apply(bpy.context,1)
    assert blockcut.source(w2) is None and not w2.get(blockcut.CONFLICT)
    assert all(w2.data.materials[p.material_index]==red for p in w2.data.polygons)
    # Geometry changes remain visible after deleting the last cutter; Apply accepts them.
    w3=cube('edited',(60,0,0),(10,2,10));c=cube('cut',(60,0,0),(2,4,4),True)
    blockcut.sync(bpy.context)
    for v in w3.data.vertices:
        if v.co.z>4.9:v.co.z+=1
    w3.data.update();bpy.data.objects.remove(c,do_unlink=True)
    blockcut.sync(bpy.context)
    assert max(v.co.z for v in w3.data.vertices)==6 and w3.get(blockcut.CONFLICT)
    blockcut.apply(bpy.context,1)
    assert max(v.co.z for v in w3.data.vertices)==6 and blockcut.source(w3) is None
    # Ordinary duplication keeps independent outputs and the source survives edits of a copy.
    w4=cube('original',(90,0,0),(10,2,10));w4.data.materials.append(blue)
    c=cube('cut',(90,0,0),(2,4,4),True)
    blockcut.sync(bpy.context)
    del w4[blockcut.STAMP]
    assert not blockcut.protected(w4), 'Unedited legacy source must be adopted'
    blue.name='renamed blue'
    assert not blockcut.protected(w4), 'Renaming a material is not an edit conflict'
    copy=blockedit.duplicate(w4,[(30,0,0)],1)[0]
    blockcut.sync(bpy.context);close(copy,200);close(w4,184)
    assert blockcut.source(w4) is not None
    from unittest.mock import patch
    w5=cube('failure',(150,0,0),(10,2,10));c5=cube('cut',(150,0,0),(2,4,4),True)
    old=blockcut.fingerprint(w4)
    with patch.object(blockcut,'_cut',side_effect=ValueError('invalid test cut')):
        try:blockcut.recut(bpy.context,1)
        except ValueError:pass
        else:raise AssertionError('Expected failed subtraction')
    assert blockcut.source(w5) is None and blockcut.fingerprint(w4)==old
    blockcut.sync(bpy.context)
    # A later invalid transform cannot leave an earlier target partly applied.
    previous=blockcut.fingerprint(w4)
    c.location.x=100
    w5.scale.z=0;bpy.context.view_layer.update()
    try:blockcut.recut(bpy.context,1,objs=[w4,w5])
    except ValueError:pass
    else:raise AssertionError('Zero-scale target accepted')
    assert blockcut.fingerprint(w4)==previous
    w5.scale.z=1;blockcut.sync(bpy.context)
    # Handler doesn't schedule work for unrelated objects.
    from types import SimpleNamespace
    bpy.ops.mesh.primitive_cube_add();prop=bpy.context.object
    blockcut.sync(bpy.context)
    if bpy.app.timers.is_registered(blockcut._tick):bpy.app.timers.unregister(blockcut._tick)
    blockcut.changed(bpy.context.scene,SimpleNamespace(updates=[SimpleNamespace(id=prop,is_updated_geometry=False,is_updated_transform=True)]))
    assert not bpy.app.timers.is_registered(blockcut._tick)
    return {'ok':True,'checks':['move','delete final cutter','apply new target','paint protected','export conflict','apply edited result','mesh edit protected','duplicate independence','legacy adoption','material rename','failed cut atomicity','unrelated transform ignored']}

try:result=run()
except Exception:result={'ok':False,'error':traceback.format_exc()}
print('LIFECYCLE '+json.dumps(result),flush=True)
out=Path(__file__).resolve().parents[4]/'outputs/blockout-lifecycle.json'
out.write_text(json.dumps(result,indent=2))
blockcut.unregister()
bpy.app.timers.register(lambda:bpy.ops.wm.quit_blender() and None,first_interval=.1)
