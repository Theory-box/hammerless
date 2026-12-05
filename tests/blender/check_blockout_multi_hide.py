"""Multi-owner hiding/isolation rolls back geometry, fragments and visibility."""
import os
import sys
import traceback
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockcut, blockedit, blockgrid, blocksession, blocktransaction, blockworkspace


def cube(name, x):
    bpy.ops.mesh.primitive_cube_add(size=4, location=(x, 0, 0))
    obj = bpy.context.object
    obj.name = name
    blockgrid.mark(obj)
    return obj


def pair(name, x):
    obj = cube(name, x)
    extra = cube(name + '.extra', x + 4)
    blockworkspace.append_shape(obj, extra, 1)
    return obj


def pick(obj, x, source_index):
    return dict(hit=(obj.name, (x, 0, 2), (0, 0, 1)),
                uid=blocksession.identity(obj), source_index=source_index)


def snapshot():
    return dict(objects=set(bpy.data.objects), meshes=set(bpy.data.meshes),
        geometry={obj: (obj.data, blockcut.source(obj), blockcut.fingerprint(obj))
                  for obj in bpy.context.scene.objects if obj.type == 'MESH'},
        hidden={obj: (obj.get(blockedit.HIDDEN), obj.hide_get()) for obj in bpy.context.view_layer.objects},
        selected=set(bpy.context.selected_objects), active=bpy.context.view_layer.objects.active,
        fake={mesh: mesh.use_fake_user for mesh in bpy.data.meshes},
        cache=(dict(blockcut._known), set(blockcut._dirty),
               {key: set(value) for key, value in blockcut._meshes.items()}))


def verify(before):
    assert set(bpy.data.objects) == before['objects'], 'Hidden fragment object leaked'
    assert set(bpy.data.meshes) == before['meshes'], 'Hidden fragment/source mesh leaked'
    for obj, (mesh, source, fingerprint) in before['geometry'].items():
        assert obj.data == mesh and blockcut.source(obj) == source
        assert blockcut.fingerprint(obj) == fingerprint
    for obj, state in before['hidden'].items():
        assert (obj.get(blockedit.HIDDEN), obj.hide_get()) == state
    assert set(bpy.context.selected_objects) == before['selected']
    assert bpy.context.view_layer.objects.active == before['active']
    assert all(mesh.use_fake_user == value for mesh, value in before['fake'].items())
    assert before['cache'] == (blockcut._known, blockcut._dirty, blockcut._meshes)


try:
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter = 1
    a, b = pair('A', 0), pair('B', 20)
    c, outside = cube('C', 40), cube('outside', 60)
    members = [a, b, c]
    accept = lambda obj: obj in members
    for obj in bpy.context.selected_objects: obj.select_set(False)
    a.select_set(True)
    b.select_set(True)
    bpy.context.view_layer.objects.active = b
    selections = [pick(a, 2, 1), pick(b, 22, 1)]

    # Fail B after A has already created a hidden fragment and changed meshes.
    # Repeat with all of A hidden (visibility/tag mutation), and with isolation.
    original_write = blockedit.write
    def fail_b(obj, *args, **kwargs):
        if obj == b: raise ValueError('injected second-owner hide failure')
        return original_write(obj, *args, **kwargs)
    for items, isolate in ((selections, False),
            ([pick(a, 0, 0), pick(a, 4, 1), pick(b, 22, 1)], False),
            (selections, True)):
        before = snapshot()
        blockedit.write = fail_b
        try:
            try:
                blocktransaction.hide_brushes(bpy.context, items, accept, 1, isolate=isolate)
            except ValueError as error:
                assert 'second-owner' in str(error)
            else:
                raise AssertionError('Injected failure did not propagate')
        finally:
            blockedit.write = original_write
        verify(before)

    # Validation must reject every invalid selection before hiding the first.
    before = snapshot()
    try:
        blocktransaction.hide_brushes(bpy.context, [pick(a, 0, 0), pick(outside, 60, 0)], accept, 1)
    except ValueError:
        pass
    else:
        raise AssertionError('Outside-group pick accepted')
    verify(before)

    outside_fingerprint = blockcut.fingerprint(outside)
    before_meshes = set(bpy.data.meshes)
    blocktransaction.hide_brushes(bpy.context, selections, accept, 1, isolate=True)
    assert len(blockcut.read(a, 1)[0]) == len(blockcut.read(b, 1)[0]) == 1
    assert c.hide_get() and c.get(blockedit.HIDDEN) == ''
    assert not outside.hide_get() and outside.get(blockedit.HIDDEN) is None
    assert blockcut.fingerprint(outside) == outside_fingerprint
    fragments = [obj for obj in bpy.context.scene.objects if obj.get('hl_hidden_owner') in (a, b)]
    assert len(fragments) == 2 and all(obj.hide_get() for obj in fragments)
    assert all(mesh.users > 0 and not mesh.use_fake_user for mesh in set(bpy.data.meshes) - before_meshes)
    blockedit.show_all(bpy.context, 1, members + fragments)
    assert len(blockcut.read(a, 1)[0]) == len(blockcut.read(b, 1)[0]) == 2
    assert not c.hide_get() and c.get(blockedit.HIDDEN) is None
    print('MULTI HIDE PASS: partial/whole/isolate rollback, exact resources, scope and reveal', flush=True)
except Exception:
    traceback.print_exc()
    sys.stdout.flush()
    os._exit(1)
os._exit(0)
