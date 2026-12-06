"""Personal shortcut launch, sidebar context and legacy command compatibility.

Run in one isolated factory-startup Blender with --enable-event-simulate. Never
save preferences: the temporary F6 keymap item belongs only to this test process.
"""
import os
import sys
import traceback
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import hammerless

hammerless.register()
from hammerless.blender import blockgrid, blockworkspace as ws, drawbrush

LAUNCHER = 'view3d.hammerless_shape_workspace'
state = {'step': 0}


def view():
    window = bpy.context.window_manager.windows[0]
    area = next(a for a in window.screen.areas if a.type == 'VIEW_3D')
    return window, area, next(r for r in area.regions if r.type == 'WINDOW')


def event(kind, value):
    window, area, region = view()
    window.event_simulate(kind, value, x=region.x + region.width // 2,
                          y=region.y + region.height // 2)


def key(kind):
    return [lambda: event(kind, 'PRESS'), lambda: event(kind, 'RELEASE')]


def setup():
    bpy.context.preferences.view.show_splash = False
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    bpy.context.scene.hammerless.units_per_meter = 1
    bpy.ops.mesh.primitive_cube_add(size=4)
    blockgrid.mark(bpy.context.object)
    window, area, region = view()
    area.spaces.active.show_region_ui = True
    # The VIEW3D prefix is how Blender 4.4/4.5's native button menu selects the
    # 3D View keymap for Assign Shortcut; the original HAMMERLESS prefix is unknown.
    assert bpy.ops.view3d.hammerless_shape_workspace.get_rna_type().identifier == 'VIEW3D_OT_hammerless_shape_workspace'
    kc = bpy.context.window_manager.keyconfigs.user
    assert not any(kmi.idname == LAUNCHER for km in kc.keymaps for kmi in km.keymap_items)
    kc.keymaps['3D View'].keymap_items.new(LAUNCHER, 'F6', 'PRESS')


def running():
    if ws.active is None:
        window, area, region = view()
        with bpy.context.temp_override(window=window, area=area, region=region):
            print('LAUNCH DIAGNOSTICS', bpy.ops.view3d.hammerless_shape_workspace.poll(),
                  [(k.idname, k.type, k.active) for k in bpy.context.window_manager.keyconfigs.user.keymaps['3D View'].keymap_items if k.type == 'F6'],
                  [op.bl_idname for op in window.modal_operators], flush=True)
    assert ws.active is not None and drawbrush._draw['op'] is None
    assert ws.active.region.type == 'WINDOW', 'Sidebar launch kept the UI region'
    ids = [op.bl_idname for op in view()[0].modal_operators]
    assert ids.count('HAMMERLESS_OT_shape_workspace') == 1, ids
    assert 'VIEW3D_OT_hammerless_shape_workspace' not in ids, 'Launcher leaked a modal handler'


def drawing():
    assert ws.active is not None and drawbrush._draw['op'] is not None
    assert drawbrush._draw['op'].workspace_draw


def stopped():
    assert ws.active is None and drawbrush._draw['op'] is None
    assert ws.overlay_error is None and blockgrid._state['error'] is None


def sidebar_launch():
    window, area, region = view()
    ui = next(r for r in area.regions if r.type == 'UI')
    with bpy.context.temp_override(window=window, area=area, region=ui):
        assert bpy.ops.view3d.hammerless_shape_workspace('EXEC_DEFAULT') == {'FINISHED'}


def legacy_launch():
    window, area, region = view()
    with bpy.context.temp_override(window=window, area=area, region=region):
        assert bpy.ops.hammerless.shape_workspace('INVOKE_DEFAULT') == {'RUNNING_MODAL'}


def poll_and_reload():
    window, area, region = view()
    with bpy.context.temp_override(window=window, area=area, region=region):
        bpy.ops.object.mode_set(mode='EDIT')
        assert not bpy.ops.view3d.hammerless_shape_workspace.poll()
        bpy.ops.object.mode_set(mode='OBJECT')
    other = next(a for a in window.screen.areas if a.type == 'PROPERTIES')
    with bpy.context.temp_override(window=window, area=other):
        assert not bpy.ops.view3d.hammerless_shape_workspace.poll()
    hammerless.unregister()
    assert not ws.VIEW3D_OT_hammerless_shape_workspace.is_registered
    hammerless.register()
    assert any(k.idname == LAUNCHER and k.type == 'F6'
               for k in bpy.context.window_manager.keyconfigs.user.keymaps['3D View'].keymap_items), 'Reload replaced the user binding'


def finish():
    stopped()
    # Keymap RNA can be replaced by native updates after addon registration.
    km = bpy.context.window_manager.keyconfigs.user.keymaps['3D View']
    bindings = [k for k in km.keymap_items if k.idname == LAUNCHER and k.type == 'F6']
    assert len(bindings) == 1
    km.keymap_items.remove(bindings[0])
    print('SHORTCUT UI PASS: personal key launch, sidebar region, Draw/Esc, legacy command, '
          'mode polling, disable/re-enable, no imposed key or extra modal handler', flush=True)
    os._exit(0)


steps = [lambda: event('MOUSEMOVE', 'NOTHING')] + key('ESC')
steps += [setup, lambda: event('MOUSEMOVE', 'NOTHING')] + key('F6') + [running] + key('D') + [drawing]
steps += key('ESC') + [running] + key('ESC') + [stopped, sidebar_launch, running]
steps += key('ESC') + [stopped, legacy_launch, running] + key('ESC') + [stopped, poll_and_reload]
steps += key('F6') + [running] + key('ESC') + [finish]


def tick():
    try:
        steps[state['step']]()
        state['step'] += 1
    except Exception:
        print('FAILED STEP', state['step'], flush=True)
        traceback.print_exc()
        sys.stdout.flush()
        os._exit(1)
    return .2


bpy.app.timers.register(tick, first_interval=2)
