"""Audit: hidden cutter fragments survive owner duplication, deletion and reveal."""
import os,sys,traceback
from pathlib import Path
from types import SimpleNamespace
import bpy,bmesh
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockcut,blockedit,blockgrid,blockworkspace as ws

def cube(name,loc,size,cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=1,location=loc)
    o=bpy.context.object;o.scale=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    (blockgrid.make_cutter if cutter else blockgrid.mark)(o);o.name=name
    return o

def volume(o):
    bm=bmesh.new();bm.from_mesh(o.data)
    try:return abs(bm.calc_volume())
    finally:bm.free()

def near(o,value):assert abs(volume(o)-value)<.02,(o.name,volume(o),value)
try:
    bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter=1
    wall=cube('wall',(0,0,0),(50,4,50))
    cutter=cube('windows',(-10,0,0),(4,8,16),True)
    extra=cube('second',(10,0,0),(4,8,16),True)
    ws.append_shape(cutter,extra,1);blockcut.set_owner(cutter,wall);blockcut.sync(bpy.context)
    near(wall,10000-512)
    hidden=blockedit.hide_parts(cutter,[0],1)
    assert hidden.get('hl_hidden_owner')==cutter and hidden.get(blockcut.OWNER)==wall and hidden.hide_get()
    near(wall,10000-512)
    clone=ws.duplicate_objects(bpy.context,[wall])[0]
    clone.location.x=100;bpy.context.view_layer.update();blockcut.sync(bpy.context)
    near(clone,10000-512);near(wall,10000-512)
    children=ws.owned_dependents(bpy.context,clone)
    hidden_copy=next(o for o in children if o.get('hl_hidden_owner'))
    copied_cutter=hidden_copy.get('hl_hidden_owner')
    assert copied_cutter!=cutter and copied_cutter.get(blockcut.OWNER)==clone
    assert hidden_copy.get(blockcut.OWNER)==clone
    assert blockedit.show_all(bpy.context,1,[hidden_copy])==1
    bpy.context.view_layer.update()
    near(clone,10000-512);near(wall,10000-512)
    assert len(blockcut.read(copied_cutter,1)[0])==2
    parts,_=blockcut.read(cutter,1)
    n,d,tag=next(s for s in parts[0][0] if s[0][2]>.9)
    face=next(f for s,f in zip(parts[0][2].sides,parts[0][2].faces) if s[0][2]>.9)
    loc=tuple(sum(p[i] for p in face)/len(face) for i in range(3))
    picks=[dict(hit=(cutter.name,loc,n))]
    area=SimpleNamespace(tag_redraw=lambda:None)
    ctx=SimpleNamespace(mode='OBJECT',area=area,region=SimpleNamespace(type='WINDOW'),scene=bpy.context.scene,view_layer=bpy.context.view_layer)
    fake=SimpleNamespace(child=False,area=area,transform=None,owner_name=cutter.name,owner=lambda:cutter,
        pending='DELETE',ctrl_down=None,drag_start=None,component='BRUSH',selected_hit=picks[0]['hit'],
        selections=picks,subtract=True,accepts=lambda o:o==cutter,clear_selection=lambda:None,
        rebuild_dim=lambda ctx:None,status=lambda:None,report=lambda *args:None)
    event=SimpleNamespace(type='NONE',value='NOTHING',ctrl=False,alt=False,shift=False,oskey=False)
    ws.active=fake
    try:ws.HL_OT_shape_workspace._modal(fake,ctx,event)
    finally:ws.active=None
    assert cutter.name in bpy.data.objects and len(cutter.data.vertices)==0
    assert hidden.hide_get() and hidden.get('hl_hidden_owner')==cutter
    near(wall,10000-256)
    assert blockedit.show_all(bpy.context,1,[hidden])==1
    assert len(blockcut.read(cutter,1)[0])==1
    near(wall,10000-256);near(clone,10000-512)
    print('HIDDEN CUTTER LIFECYCLE PASS',flush=True)
except Exception:traceback.print_exc();sys.stdout.flush();os._exit(1)
os._exit(0)
