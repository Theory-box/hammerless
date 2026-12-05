"""Selected apply: permanent holes, shared cutters, protected edits, rollback."""
import os, sys, traceback
from pathlib import Path
from unittest.mock import patch
import bpy, bmesh
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockapply, blockcut, blockgrid, blockworkspace as ws, brushtools

def cube(name,loc,size,cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc)
    obj=bpy.context.object;obj.scale=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    (blockgrid.make_cutter if cutter else blockgrid.mark)(obj);obj.name=name
    return obj

def clear():
    for obj in list(bpy.data.objects):bpy.data.objects.remove(obj,do_unlink=True)
    blockcut._known.clear();blockcut._dirty.clear()

def volume(obj,mesh=None):
    bm=bmesh.new();bm.from_mesh(mesh if mesh is not None else obj.data)
    try:return abs(bm.calc_volume())
    finally:bm.free()

def close(obj,want):assert abs(volume(obj)-want)<.05,(obj.name,volume(obj),want)

def pick(obj,index=0):
    raw=blockcut.read(obj,1)[0][index][2]
    s,face=raw.sides[0],raw.faces[0]
    center=sum((Vector(p) for p in face),Vector())/len(face)
    return dict(hit=(obj.name,center,s[0]),source_index=index)

try:
    bpy.context.scene.hammerless.units_per_meter=1
    clear()
    wall=cube('Wall',(0,0,0),(10,2,10));c=cube('Cut',(0,0,0),(2,4,4),True)
    blockcut.set_owner(c,wall);blockcut.sync(bpy.context);close(wall,184)
    wall[blockcut.CONFLICT]='old warning'
    assert not blockcut.protected(wall) and blockcut.CONFLICT not in wall
    before=blockcut.fingerprint(wall);src=blockcut.source(wall)
    # Reverting a direct edit to the stamped result also clears its warning.
    original=wall.data.vertices[0].co.copy();wall.data.vertices[0].co.x+=.25;wall.data.update()
    assert blockcut.protected(wall)
    wall.data.vertices[0].co=original;wall.data.update()
    assert not blockcut.protected(wall) and blockcut.fingerprint(wall)==before
    # Actual edits retain protection, and whole-object Apply keeps them exactly.
    wall.data.vertices[0].co.x+=.25;wall.data.update();assert blockcut.protected(wall)
    edited=blockcut.fingerprint(wall)
    try:blockapply.apply_selected(bpy.context,1,selections=[pick(wall)])
    except ValueError:pass
    else:raise AssertionError('Partial apply accepted ambiguous direct edits')
    assert blockapply.apply_selected(bpy.context,1,objects=[wall])==(1,1)
    assert blockcut.fingerprint(wall)==edited and blockcut.source(wall) is None
    assert not any(blockgrid.is_cutter(o) for o in bpy.data.objects)

    clear()
    wall=cube('Wall',(0,0,0),(10,2,10));other=cube('Second brush',(0,8,0),(10,2,10))
    ws.append_shape(wall,other,1)
    cutter=cube('Shared',(0,4,0),(2,14,4),True);blockcut.set_owner(cutter,wall)
    blockcut.sync(bpy.context);close(wall,368)
    assert len(blockcut.read(wall,1)[0])==2
    assert blockapply.apply_selected(bpy.context,1,selections=[pick(wall)])==(1,0)
    close(wall,368);assert cutter.name in bpy.data.objects
    assert abs(volume(wall,blockcut.source(wall))-384)<.05
    # Deleting the shared cutter heals only the untouched brush.
    bpy.data.objects.remove(cutter,do_unlink=True);blockcut.sync(bpy.context)
    close(wall,384);assert blockcut.source(wall) is None

    clear()
    a=cube('A',(0,0,0),(10,2,10));b=cube('B',(0,8,0),(10,2,10))
    cutter=cube('Global',(0,4,0),(2,14,4),True);blockcut.sync(bpy.context)
    original_b=blockcut.fingerprint(b)
    assert blockapply.apply_selected(bpy.context,1,objects=[a])==(1,0)
    assert blockcut.fingerprint(b)==original_b
    cutter.location.x=3;blockcut.sync(bpy.context)
    close(a,168);close(b,184) # A keeps its old hole, plus the new global cut.
    bpy.data.objects.remove(cutter,do_unlink=True);blockcut.sync(bpy.context)
    close(a,184);close(b,200)

    clear()
    a=cube('A',(0,0,0),(10,2,10));b=cube('Hidden',(0,8,0),(10,2,10))
    cutter=cube('Global',(0,4,0),(2,14,4),True);blockcut.sync(bpy.context)
    b.hide_set(True)
    assert blockapply.apply_selected(bpy.context,1,objects=[a])==(1,0)
    assert cutter.name in bpy.data.objects

    clear()
    a=cube('A',(0,0,0),(10,2,10));b=cube('B',(20,0,0),(10,2,10))
    ca=cube('CA',(0,0,0),(2,4,4),True);cb=cube('CB',(20,0,0),(2,4,4),True)
    blockcut.set_owner(ca,a);blockcut.set_owner(cb,b);blockcut.sync(bpy.context)
    prior={o:(o.data,blockcut.source(o),blockcut.fingerprint(o)) for o in (a,b)}
    original_write=brushtools.write_brushes;calls=[0]
    def fail_second(*args,**kwargs):
        calls[0]+=1
        if calls[0]==2:raise ValueError('injected second write failure')
        return original_write(*args,**kwargs)
    with patch.object(brushtools,'write_brushes',side_effect=fail_second):
        try:blockapply.apply_selected(bpy.context,1,objects=[a,b])
        except ValueError:pass
        else:raise AssertionError('Expected injected failure')
    assert all((o.data,blockcut.source(o),blockcut.fingerprint(o))==old for o,old in prior.items())
    assert ca.name in bpy.context.view_layer.objects and cb.name in bpy.context.view_layer.objects
    assert blockapply.apply_selected(bpy.context,1,objects=[a,b])==(2,2)
    close(a,184);close(b,184)
    assert blockcut.source(a) is None and blockcut.source(b) is None
    # A newly overlapping cutter can be applied before the async recut timer.
    clear()
    a=cube('Fresh',(0,0,0),(10,2,10));c=cube('New cut',(0,0,0),(2,4,4),True)
    assert blockcut.source(a) is None
    assert blockapply.apply_selected(bpy.context,1,selections=[pick(a)])==(1,1)
    close(a,184);assert blockcut.source(a) is None and not blockcut.protected(a)
    # Applying a cutter must never unparent unrelated children or orphan a
    # hidden cutter fragment absent from the current view layer.
    clear()
    a=cube('Wall',(0,0,0),(10,2,10));c=cube('Cut',(0,0,0),(2,4,4),True)
    blockcut.set_owner(c,a)
    child=bpy.data.objects.new('Unrelated child',None);bpy.context.collection.objects.link(child)
    child.parent=c;child.location=(1,2,3);bpy.context.view_layer.update()
    matrix=child.matrix_world.copy()
    blockcut.sync(bpy.context)
    assert blockapply.apply_selected(bpy.context,1,objects=[a])==(1,0)
    assert child.parent==c and child.matrix_world==matrix
    close(a,184)
    # A widened direct result may reach cutters that its source never did.
    clear()
    a=cube('Expanded',(0,0,0),(10,2,10));c=cube('Original cut',(0,0,0),(2,4,4),True)
    blockcut.set_owner(c,a);blockcut.sync(bpy.context)
    for v in a.data.vertices:
        if v.co.x>4:v.co.x+=10
    a.data.update();assert blockcut.protected(a)
    late=cube('Newly reached',(12,0,0),(2,4,4),True);blockcut.set_owner(late,a)
    before=blockcut.fingerprint(a)
    assert blockapply.apply_selected(bpy.context,1,objects=[a])==(1,2)
    blockcut.sync(bpy.context)
    assert blockcut.fingerprint(a)==before and blockcut.source(a) is None

    # The same expanded bounds protect an unselected receiver's shared cutter.
    clear()
    a=cube('A',(0,0,0),(10,2,10));b=cube('Expanded receiver',(20,0,0),(10,2,10))
    c=cube('Shared',(0,0,0),(2,4,4),True)
    cb=cube('Receiver cut',(20,0,0),(2,4,4),True);blockcut.set_owner(cb,b)
    blockcut.sync(bpy.context)
    for v in b.data.vertices:
        if v.co.x<-4:v.co.x-=20
    b.data.update();assert blockcut.protected(b)
    before=blockcut.fingerprint(b)
    assert blockapply.apply_selected(bpy.context,1,objects=[a])==(1,0)
    assert c.name in bpy.data.objects and blockcut.fingerprint(b)==before

    # A present but invalid captured identity must not retarget by name.
    invalid=pick(a);invalid['uid']=None
    try:blockapply.apply_selected(bpy.context,1,selections=[invalid])
    except ValueError:pass
    else:raise AssertionError('Invalid identity redirected by object name')
    print('APPLY SELECTED PASS: stale conflict, real edit protection, partial/shared/local/global/hidden cuts, atomic rollback',flush=True)
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
