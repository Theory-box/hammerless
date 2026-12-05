"""Multi-owner conversion keeps local ownership and rolls back the whole group."""
import os
import sys
import traceback
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockconvert, blockcut, blockedit, blockgrid, blocksession, blockworkspace


def cube(name, x):
    bpy.ops.mesh.primitive_cube_add(size=4, location=(x, 0, 0))
    obj = bpy.context.object
    obj.name = name
    blockgrid.mark(obj)
    return obj


def pick(obj, x, source_index=None):
    return dict(hit=(obj.name, (x, 0, 2), (0, 0, 1)),
                uid=blocksession.identity(obj), source_index=source_index)


def two_parts(name, x):
    obj = cube(name, x)
    extra = cube(name + '.extra', x + 4)
    blockworkspace.append_shape(obj, extra, 1)
    assert len(blockcut.read(obj, 1)[0]) == 2
    return obj


def bounds_x(obj):
    values = [(obj.matrix_world @ vertex.co).x for vertex in obj.data.vertices]
    return min(values), max(values)


try:
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter = 1
    a = two_parts('owner_a', 0)
    b = two_parts('owner_b', 20)
    untouched = cube('outside_group', 40)
    outside_fingerprint = blockcut.fingerprint(untouched)

    # Boundary point belongs to both adjacent top faces. Explicit source index
    # must choose the second brush rather than whichever find_piece finds first.
    selections = [pick(a, 2, 1), pick(b, 22, 1)]
    # UID identifies the selected object even after its display name changes.
    a.name = 'renamed_owner_a'
    cutters = blockconvert.convert_many(bpy.context, selections, [a, b], 1)
    assert len(cutters) == 2
    for owner, cutter, x in zip((a, b), cutters, (0, 20)):
        assert cutter.get(blockcut.OWNER) == owner and cutter.parent == owner
        assert cutter.get(blockcut.SCOPE) == 'LOCAL' and blockgrid.is_cutter(cutter)
        assert cutter.hide_get() and cutter.hide_render
        assert len(blockcut.read(owner, 1)[0]) == 1
        assert bounds_x(owner) == (x - 2, x + 2)
        assert bounds_x(cutter) == (x + 2, x + 6)
    assert blockcut.fingerprint(untouched) == outside_fingerprint

    # A later owner's failure must undo the already-successful earlier owner,
    # retaining exact original mesh/source identities and existing cutters.
    names = set(bpy.data.objects.keys())
    meshes = set(bpy.data.meshes)
    owners = (a, b)
    snapshots = {obj: (obj.data, blockcut.source(obj), blockcut.fingerprint(obj)) for obj in owners}
    fake_users = {mesh: mesh.use_fake_user for mesh in meshes}
    caches = (dict(blockcut._known), set(blockcut._dirty),
              {key: set(value) for key, value in blockcut._meshes.items()})
    original = blockedit.write

    def fail_second(obj, *args, **kwargs):
        if obj == b:
            raise ValueError('injected second-owner failure')
        return original(obj, *args, **kwargs)

    blockedit.write = fail_second
    try:
        try:
            blockconvert.convert_many(bpy.context, [pick(a, 0, 0), pick(b, 20, 0)], [a, b], 1)
        except ValueError as error:
            assert 'second-owner' in str(error)
        else:
            raise AssertionError('Injected failure did not propagate')
    finally:
        blockedit.write = original
    assert set(bpy.data.objects.keys()) == names
    assert set(bpy.data.meshes) == meshes, 'Failed conversion leaked backup/source meshes'
    for obj, (mesh, source, fingerprint) in snapshots.items():
        assert obj.data == mesh and blockcut.source(obj) == source
        assert blockcut.fingerprint(obj) == fingerprint
    assert all(mesh.use_fake_user == value for mesh, value in fake_users.items())
    assert caches == (blockcut._known, blockcut._dirty, blockcut._meshes)

    # Missing/hidden/out-of-scope sources reject before changing any owner.
    for items in ([pick(a, 0, 0), pick(untouched, 40, 0)], [pick(a, 0, 99)]):
        try:
            blockconvert.convert_many(bpy.context, items, [a, b], 1)
        except ValueError:
            pass
        else:
            raise AssertionError('Invalid selection accepted')
    b.hide_set(True)
    try:
        try:
            blockconvert.convert_many(bpy.context, [pick(a, 0, 0), pick(b, 20, 0)], [a, b], 1)
        except ValueError:
            pass
        else:
            raise AssertionError('Hidden owner accepted')
    finally:
        b.hide_set(False)
    stale_object = cube('reused_name', 60)
    stale = pick(stale_object, 60, 0)
    bpy.data.objects.remove(stale_object, do_unlink=True)
    replacement = cube('reused_name', 60)
    try:
        blockconvert.convert_many(bpy.context, [stale], [replacement], 1)
    except ValueError:
        pass
    else:
        raise AssertionError('Deleted selection hijacked a same-name replacement')
    print('MULTI CONVERSION PASS: ownership, exact source, rename, group rollback, invalid picks', flush=True)
except Exception:
    traceback.print_exc()
    sys.stdout.flush()
    os._exit(1)
os._exit(0)
