"""Contextual panel contents and modal Select/Draw transitions."""
import math
import os
import sys
from pathlib import Path

import bpy
from mathutils import Euler, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import hammerless

hammerless.register()
from hammerless.blender import blockgrid, drawbrush, blockworkspace as ws
from hammerless.blender.drawbrush import Drawn, add_shape, frame_for

PNG = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv and len(sys.argv) > sys.argv.index("--") + 1 else ""
fails = []
steps = []
state = {"i": 0, "seen": set()}


def check(ok, what):
    print("EDIT", "ok  " if ok else "FAIL", what)
    if not ok:
        fails.append(what)


def view():
    win = bpy.context.window_manager.windows[0]
    area = next(a for a in win.screen.areas if a.type == "VIEW_3D")
    region = next(r for r in area.regions if r.type == "WINDOW")
    return win, area, region


def upm():
    return bpy.context.scene.hammerless.units_per_meter


def spot(x, y, z=0.0):
    from bpy_extras import view3d_utils
    _win, area, region = view()
    xy = view3d_utils.location_3d_to_region_2d(region, area.spaces.active.region_3d, Vector((x, y, z)) / upm())
    return xy.x / region.width, xy.y / region.height


def ev(kind, value, fx, fy, **mods):
    win, _area, region = view()
    win.event_simulate(kind, value, x=int(region.x + region.width * fx), y=int(region.y + region.height * fy), **mods)


def move(x, y, z=0.0):
    return [lambda: ev("MOUSEMOVE", "NOTHING", *spot(x, y, z))]


def click(x, y, z=0.0):
    return move(x, y, z) + [lambda: ev("LEFTMOUSE", "PRESS", *spot(x, y, z)),
                            lambda: ev("LEFTMOUSE", "RELEASE", *spot(x, y, z))]


def key(kind):
    return [lambda: ev(kind, "PRESS", 0.5, 0.5), lambda: ev(kind, "RELEASE", 0.5, 0.5)]


def op():
    return drawbrush._draw["op"]


def stage(want, what):
    return [lambda: check(op().stage == want, f"{what} (stage {op().stage})")]


def remember():
    state["seen"] = {o.name for o in bpy.data.objects}


def new():
    made = [o for o in bpy.data.objects if o.name not in state["seen"] and o.type == "MESH"]
    return made[0] if len(made) == 1 else None


def corners(obj):
    return [(obj.matrix_world @ v.co) * upm() for v in obj.data.vertices]


def has(pts, x, y, z, tol=0.05):
    return any((q - Vector((x, y, z))).length < tol for q in pts)


def volume(obj):
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    v = abs(bm.calc_volume(signed=True)) * upm() ** 3
    bm.free()
    return v


def setup():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    win, area, region = view()
    rv3d = area.spaces.active.region_3d
    rv3d.view_perspective = "PERSP"
    rv3d.view_location = Vector((0, 0, 0))
    rv3d.view_rotation = Euler((1.0, 0.0, 0.6)).to_quaternion()
    rv3d.view_distance = 22.0
    area.spaces.active.clip_end = 1000
    bpy.context.scene.hl_blockout.keep_drawing = True
    n, u, v = frame_for(Vector((0, 0, 1)))
    add_shape(bpy.context, Drawn("BLOCK", n, u, v, 0.0, 0, 0, 128, 64, 64, upm())).name = "A"
    add_shape(bpy.context, Drawn("BLOCK", n, u, v, 0.0, 200, 0, 264, 64, 64, upm())).name = "B"
    bpy.context.view_layer.update()
    with bpy.context.temp_override(window=win, area=area, region=region):
        bpy.ops.hammerless.shape_workspace("INVOKE_DEFAULT")
    check(ws.active is not None, "workspace starts")


def A():
    return corners(bpy.data.objects["A"])



from types import SimpleNamespace
class Layout:
    def __init__(self,items):self.items=items
    def row(self,**kw):return Layout(self.items)
    column=row
    box=row
    grid_flow=row
    def label(self,**kw):self.items.append(('label',kw.get('text','')))
    def prop(self,obj,key,**kw):self.items.append(('prop',key))
    def operator(self,name,**kw):self.items.append(('operator',name));return SimpleNamespace()
    def separator(self):pass

def panel():
    items=[];win,area,region=view()
    with bpy.context.temp_override(window=win,area=area,region=region):
        drawbrush.HL_PT_blockout.draw(SimpleNamespace(layout=Layout(items)),bpy.context)
    return items

def inspect_select():
    items=panel();labels=[v for k,v in items if k=='label']
    check(not any('P Inset' in s or 'E Extrude' in s for s in labels),'object selection hides face commands')
    check(not any(k=='operator' and v=='hammerless.draw_brush' for k,v in items),'no legacy shape launch buttons')
    check(not any(s=='1  Block' for s in labels),'selection hides drawing shape list')

def inspect_draw():
    items=panel();labels=[v for k,v in items if k=='label']
    arch=SimpleNamespace(shape='ARCH',sticky='CARVE',_upright=lambda:True)
    check(drawbrush.shape_panel_settings(arch)==('arch_segments',),'arch cutter settings omit unused crown and thickness')
    check('1  Block' in labels and '7  Room' in labels,'drawing displays solid shape shortcuts')
    check(not any('E Extrude' in s for s in labels),'drawing hides selection commands')

def inspect_inset():
    items=panel();labels=[v for k,v in items if k=='label']
    check('Inset' in labels and 'Type border width' in labels,'inset has specific help')
    check(not any(k=='operator' and v in ('hammerless.blockout_apply','hammerless.blockout_mark') for k,v in items),'preview hides mutating utilities')

steps += [setup,inspect_select,lambda:bpy.ops.hammerless.shape_action(action='DRAW')]
steps += [lambda:check(op() is not None and op().tool=='DRAW','Draw button enters drawing'),inspect_draw]
steps += click(16,16,64)
steps += [lambda:bpy.ops.hammerless.shape_action(action='SELECT')]
steps += [lambda:check(op() is None,'Select button cancels drawing'),lambda:check(len(bpy.data.objects)==2,'unfinished drawing not committed')]
steps += click(64,32,64) + key('TAB') + key('THREE') + click(64,32,64) + key('P') + key('EIGHT')
steps += [inspect_inset,lambda:bpy.ops.hammerless.shape_action(action='SELECT')]
steps += [lambda:check(op() is None and len(bpy.data.objects['A'].data.polygons)==6,'Select cancels inset without editing')]
steps += key('TAB') + key('G')
steps += [lambda:bpy.ops.hammerless.shape_action(action='SELECT')]
steps += [lambda:check(ws.active.transform is None,'Select cancels object transform')]
steps += key('ESC')
def finish():
    check(drawbrush._draw['error'] is None and ws.overlay_error is None,'no overlay errors')
    print('PANEL UI',fails or 'PASS',flush=True);os._exit(1 if fails else 0)
steps += [finish]
def tick():
    try: steps[state['i']]();state['i']+=1
    except Exception:
        import traceback;traceback.print_exc();sys.stdout.flush();os._exit(1)
    return .2
bpy.app.timers.register(tick,first_interval=2)

