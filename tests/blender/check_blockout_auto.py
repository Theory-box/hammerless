"""Real deferred cutter updates and undo/redo, without manually calling sync."""
from pathlib import Path
import sys,json,traceback
import bpy,bmesh
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from hammerless.blender import props,blockcut,blockgrid
props.register();blockcut.register()
bpy.context.preferences.edit.use_global_undo=True
bpy.context.scene.hammerless.units_per_meter=1
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
def cube(name,size,cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=1)
    o=bpy.context.object;o.scale=size
    bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    (blockgrid.make_cutter if cutter else blockgrid.mark)(o);o.name=name
cube('wall',(10,2,10));cube('cutter',(2,4,4),True)
step=0
def check(want):
    bm=bmesh.new();bm.from_mesh(bpy.data.objects['wall'].data)
    try:got=abs(bm.calc_volume())
    finally:bm.free()
    assert abs(got-want)<.01,(step,got,want,blockcut.last_error)
def finish(result):
    print('AUTO '+json.dumps(result),flush=True)
    (Path(__file__).resolve().parents[4]/'outputs/blockout-auto.json').write_text(json.dumps(result,indent=2))
    blockcut.unregister()
    bpy.app.timers.register(lambda:bpy.ops.wm.quit_blender() and None,first_interval=.1)
def tick():
    global step
    try:
        if step==0:
            check(184);bpy.ops.ed.undo_push(message='initial cut')
            bpy.data.objects['cutter'].location.x=100
            bpy.context.view_layer.update();bpy.ops.ed.undo_push(message='move cutter')
        elif step==1:
            check(200);bpy.ops.ed.undo()
        elif step==2:
            assert abs(bpy.data.objects['cutter'].location.x)<.01
            check(184);bpy.ops.ed.redo()
        elif step==3:
            assert abs(bpy.data.objects['cutter'].location.x-100)<.01
            check(200);bpy.data.objects['cutter'].location.x=0;bpy.context.view_layer.update()
        elif step==4:
            check(184);bpy.data.objects.remove(bpy.data.objects['cutter'],do_unlink=True);bpy.context.view_layer.update()
        elif step==5:
            check(200);finish({'ok':True,'checks':['automatic initial cut','ordinary move','undo','redo','delete final cutter']});return
        step+=1;return .4
    except Exception:
        finish({'ok':False,'step':step,'error':traceback.format_exc()})
bpy.app.timers.register(tick,first_interval=1)
