"""Stable identity, native edit rejection and source-aware snapshot checks."""
import os
import sys
import traceback
from pathlib import Path
from types import SimpleNamespace

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockcut, blockgrid, blocksession
from hammerless.blender.drawbrush import Drawn, add_shape, frame_for

try:
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    n, u, v = frame_for(Vector((0, 0, 1)))
    upm = bpy.context.scene.hammerless.units_per_meter
    obj = add_shape(bpy.context, Drawn('BLOCK', n, u, v, 0, 0, 0, 128, 64, 64, upm))
    obj.name = 'Owner'
    other = add_shape(bpy.context, Drawn('BLOCK', n, u, v, 0, 200, 0, 264, 64, 64, upm))
    bpy.context.view_layer.update()
    scope = SimpleNamespace()
    blocksession.bind_owner(scope, obj)
    group = SimpleNamespace()
    blocksession.bind_owners(group, [obj, other, obj], obj)
    assert blocksession.owner(group) == obj and blocksession.owners(group) == [obj, other]
    uid = blocksession.identity(obj)
    before = blocksession.snapshot(obj, bpy.context)
    obj.name = 'Renamed'
    other.name = 'Owner'
    assert blocksession.owner(scope) == obj and scope.owner_name == 'Renamed'
    assert blocksession.owner(group) == obj and blocksession.owners(group) == [obj, other]
    assert blocksession.identity(obj) == uid
    assert blocksession.snapshot_matches(obj, before, bpy.context)
    child = SimpleNamespace(ed={'obj': obj}, workspace_group=[{'obj': other}])
    blocksession.capture_preview(child)
    assert blocksession.preview_valid(child, bpy.context)
    other.hide_set(True)
    assert not blocksession.preview_valid(child, bpy.context)
    other.hide_set(False)
    blocksession.capture_preview(child)
    obj.data.vertices[0].co.z -= 8 / upm
    obj.data.update()
    assert not blocksession.preview_valid(child, bpy.context)
    assert not blocksession.snapshot_matches(obj, before, bpy.context)

    # A plan of an uncut source must also reject a source-only native edit.
    cutter = add_shape(bpy.context, Drawn('BLOCK', n, u, v, 0, 16, 16, 32, 32, 96, upm))
    blockgrid.make_cutter(cutter)
    blockcut.set_owner(cutter, obj)
    blockcut.recut(bpy.context, upm, objs=[obj])
    source = blockcut.source(obj)
    assert source is not None
    before = blocksession.snapshot(obj, bpy.context)
    source.vertices[0].co.z -= 8 / upm
    source.update()
    assert not blocksession.snapshot_matches(obj, before, bpy.context)

    # A same-name object must not inherit a deleted owner's scope.
    old_name = obj.name
    bpy.data.objects.remove(obj, do_unlink=True)
    other.name = old_name
    assert blocksession.owner(scope) is None
    assert blocksession.owner(group) == other and blocksession.owners(group) == [other]
    blocksession.bind_owner(group, None)
    assert blocksession.owner(group) is None and blocksession.owners(group) == []
    assert blocksession.resolve_object(uid) is None
    print('BLOCK SESSION PASS: stable rename/delete identity, hidden targets, result/source revisions', flush=True)
except Exception:
    traceback.print_exc()
    sys.stdout.flush()
    os._exit(1)
os._exit(0)
