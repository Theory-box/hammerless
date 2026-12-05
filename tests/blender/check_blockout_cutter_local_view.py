"""Direct cutter picking respects Local View; run with --enable-event-simulate."""
import os,sys,traceback
from pathlib import Path
import bpy
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockgrid,blocksession
state={"step":0}

def run():
    try:
        window=bpy.context.window_manager.windows[0]
        area=next(area for area in window.screen.areas if area.type=='VIEW_3D')
        region=next(region for region in area.regions if region.type=='WINDOW')
        with bpy.context.temp_override(window=window,area=area,region=region):
            step=state['step']
            if step==0:
                bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
                bpy.ops.mesh.primitive_cube_add(size=2,location=(0,0,0))
                inside=bpy.context.object;blockgrid.make_cutter(inside);inside.name='in Local View'
                bpy.ops.mesh.primitive_cube_add(size=2,location=(0,0,3))
                outside=bpy.context.object;blockgrid.make_cutter(outside);outside.name='outside Local View'
                for obj in bpy.context.selected_objects:obj.select_set(False)
                inside.select_set(True);bpy.context.view_layer.objects.active=inside
                state.update(inside=inside,outside=outside)
            elif step==1:
                bpy.ops.view3d.localview(frame_selected=False)
            else:
                inside,outside=state['inside'],state['outside']
                def pick():
                    return blockgrid.cast(bpy.context,bpy.context.evaluated_depsgraph_get(),Vector((.2,.3,10)),Vector((0,0,-1)),'CUTTER')
                if step==2:
                    assert area.spaces.active.local_view is not None
                    assert blocksession._visible(inside,bpy.context),'Isolated cutter should be visible'
                    assert not blocksession._visible(outside,bpy.context),'Other cutter should be isolated out'
                    assert pick()[4]==inside,'Cutter outside Local View stole the nearer hit'
                    bpy.ops.view3d.localview(frame_selected=False)
                else:
                    assert pick()[4]==outside,'Nearest cutter should return after leaving Local View'
                    print('CUTTER LOCAL VIEW PASS: ignored isolated-out cutter, restored normal nearest hit',flush=True)
                    os._exit(0)
        state['step']+=1
        return .2
    except Exception:
        traceback.print_exc();sys.stdout.flush();os._exit(1)
bpy.app.timers.register(run,first_interval=1.0)
