"""Real input: Shift-select edges in two owners, bevel, wheel segments, commit."""
import os
import sys
import traceback
from pathlib import Path

import bpy
from mathutils import Quaternion, Vector
from bpy_extras import view3d_utils

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockcut, blockgrid, blockworkspace as ws, drawbrush

bpy.context.preferences.view.show_splash = False
steps = []
state = {'step': 0}


def view():
    window = bpy.context.window_manager.windows[0]
    area = next(area for area in window.screen.areas if area.type == 'VIEW_3D')
    return window, area, next(region for region in area.regions if region.type == 'WINDOW')


def event(kind, value, x=0, y=0, **mods):
    window, area, region = view()
    pixel = view3d_utils.location_3d_to_region_2d(region, area.spaces.active.region_3d, Vector((x, y, 16)))
    window.event_simulate(kind, value, x=int(region.x+pixel.x), y=int(region.y+pixel.y), **mods)


def key(kind):
    return [lambda: event(kind, 'PRESS'), lambda: event(kind, 'RELEASE')]


def click(x, y=0, **mods):
    return [lambda: event('MOUSEMOVE', 'NOTHING', x, y, **mods),
            lambda: event('LEFTMOUSE', 'PRESS', x, y, **mods),
            lambda: event('LEFTMOUSE', 'RELEASE', x, y, **mods)]


def setup():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter = 1
    bpy.context.scene.hl_blockout.grid = 1
    for name, x in (('A', -12), ('B', 12), ('outside', 50)):
        bpy.ops.mesh.primitive_cube_add(size=16, location=(x, 0, 8))
        obj = bpy.context.object
        obj.name = name
        blockgrid.mark(obj)
    for obj in bpy.context.selected_objects: obj.select_set(False)
    bpy.context.view_layer.objects.active = None
    window, area, region = view()
    rv = area.spaces.active.region_3d
    rv.view_perspective = 'ORTHO'
    rv.view_rotation = Quaternion((1, 0, 0, 0))
    rv.view_location = Vector((0, 0, 8))
    rv.view_distance = 65
    bpy.context.view_layer.update()
    state['outside'] = blockcut.fingerprint(bpy.data.objects['outside'])
    with bpy.context.temp_override(window=window, area=area, region=region):
        bpy.ops.hammerless.shape_workspace('INVOKE_DEFAULT')


def selected():
    assert ws.active.component == 'EDGE'
    assert {obj.name for obj in ws.active.owners()} == {'A', 'B'}
    assert len(ws.active.selections) == 2, ws.active.selections
    assert {item['hit'][0] for item in ws.active.selections} == {'A', 'B'}
    assert ws.available('BEVEL')


def preview():
    op = drawbrush._draw['op']
    assert op is not None and op.tool == 'BEVEL' and op.stage == 'EDIT'
    assert len(op.workspace_group) == 2
    assert op.group_plans is not None and len(op.group_plans) == 2, op.edit_text
    state['distance'] = view()[1].spaces.active.region_3d.view_distance


def wheel():
    op = drawbrush._draw['op']
    assert op is not None and op.bevel_segments == op.actual_segments == 3
    assert len(op.group_plans) == 2
    assert abs(view()[1].spaces.active.region_3d.view_distance-state['distance']) < 1e-6


def committed():
    assert drawbrush._draw['op'] is None
    for name, edge_x in (('A', -4), ('B', 20)):
        parts, _records = blockcut.read(bpy.data.objects[name], 1)
        assert len(parts) == 1
        raw = parts[0][2]
        assert len([side for side in raw.sides if side[0][0] > .01 and side[0][2] > .01]) == 3
        assert not any(abs(point[0]-edge_x) < .05 and abs(point[2]-16) < .05
                       for face in raw.faces for point in face), name
    assert blockcut.fingerprint(bpy.data.objects['outside']) == state['outside']


def finish():
    assert ws.active is None and drawbrush._draw['op'] is None
    assert ws.overlay_error is None and drawbrush._draw['error'] is None
    print('MULTI BEVEL UI PASS: Shift-selected owners/edges, grouped preview, wheel without zoom, both edges committed', flush=True)
    os._exit(0)


steps += [setup] + click(-12) + click(12, shift=True) + key('TAB') + key('TWO')
steps += click(-4.2) + click(19.8, shift=True) + [selected] + key('B')
steps += [lambda: event('MOUSEMOVE', 'NOTHING', 17.8), preview,
          lambda: event('WHEELUPMOUSE', 'PRESS', 17.8),
          lambda: event('WHEELUPMOUSE', 'PRESS', 17.8), wheel]
steps += [lambda: event('LEFTMOUSE', 'PRESS', 17.8),
          lambda: event('LEFTMOUSE', 'RELEASE', 17.8), committed]
steps += key('TAB') + key('ESC') + [finish]


def tick():
    try:
        steps[state['step']]()
        state['step'] += 1
    except Exception:
        traceback.print_exc()
        print('FAILED STEP', state['step'], flush=True)
        sys.stdout.flush()
        os._exit(1)
    return .15


bpy.app.timers.register(tick, first_interval=2)
