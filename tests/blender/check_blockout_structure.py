"""Join/Separate source ownership, appearance, scope and atomic failure checks."""
import os
from pathlib import Path
import sys
import traceback
from collections import Counter
from unittest.mock import patch

import bpy
import bmesh
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockcut, blockedit, blockgrid, blocksession, blockstructure as structure
from hammerless.blender import blockworkspace as ws


def clear():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    blockcut._known.clear(); blockcut._dirty.clear(); blocksession.clear_history_cache()


def cube(name, loc, size, cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    obj = bpy.context.object
    obj.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    (blockgrid.make_cutter if cutter else blockgrid.mark)(obj)
    if not cutter: obj.hammerless.role = 'BRUSH'
    obj.name = name
    return obj


def volume(obj, source=False):
    mesh = blockcut.source(obj) if source else None
    bm = bmesh.new(); bm.from_mesh(mesh if mesh is not None else obj.data)
    try:
        return abs(bm.calc_volume())
    finally:
        bm.free()


def close(obj, expected, source=False):
    got = volume(obj, source)
    assert abs(got - expected) < .05, (obj.name, got, expected, source)


def pick(obj, index=0):
    raw = blockcut.read(obj, 1)[0][index][2]
    side, face = raw.sides[0], raw.faces[0]
    center = sum((Vector(p) for p in face), Vector()) / len(face)
    return dict(uid=blocksession.identity(obj), hit=(obj.name, tuple(center), side[0]), source_index=index)


def at_y(obj, y):
    for i, (_sides, _convex, raw) in enumerate(blockcut.read(obj, 1)[0]):
        coords = [p[1] for face in raw.faces for p in face]
        if abs((min(coords) + max(coords)) / 2 - y) < .05:
            return i
    raise AssertionError((obj.name, y))


def painted(obj, name, shift):
    mat = bpy.data.materials.new(name)
    obj.data.materials.append(mat)
    layer = obj.data.uv_layers.new(name='UVMap')
    flags = obj.data.attributes.new('hl_tex_uv', 'INT', 'FACE')
    for face in obj.data.polygons:
        face.material_index = 0
        flags.data[face.index].value = 1
        for i in face.loop_indices:
            p = obj.matrix_world @ obj.data.vertices[obj.data.loops[i].vertex_index].co
            layer.data[i].uv = (.125*p.x + .0625*p.y + shift, .25*p.z + .03125*p.y + shift)
    obj.data.update()


def appearance(obj):
    mesh = blockcut.source(obj) or obj.data
    uv = mesh.uv_layers.active
    painted = mesh.attributes.get('hl_tex_uv')
    result = Counter()
    for face in mesh.polygons:
        mat = mesh.materials[face.material_index].name if len(mesh.materials) > face.material_index else ''
        for i in face.loop_indices:
            p = obj.matrix_world @ mesh.vertices[mesh.loops[i].vertex_index].co
            result[(tuple(round(v, 4) for v in p), mat,
                    tuple(round(v, 4) for v in uv.data[i].uv) if uv else (),
                    painted.data[face.index].value if painted else 0)] += 1
    return result


def snapshot():
    return {o.name: (blockcut.fingerprint(o), blocksession.identity(o.data),
                     blocksession.identity(blockcut.source(o)),
                     o.parent.name if o.parent else None,
                     o.get(blockcut.OWNER).name if o.get(blockcut.OWNER) else None,
                     o.get('hl_hidden_owner').name if o.get('hl_hidden_owner') else None,
                     o.get(blockedit.HIDDEN), tuple(c.name for c in o.users_collection),
                     tuple(v for row in o.matrix_world for v in row),
                     o.hide_get() if o.name in bpy.context.view_layer.objects else None)
            for o in bpy.data.objects if o.type == 'MESH'}


def fails(call, message=None):
    before = snapshot()
    try:
        call()
    except ValueError as ex:
        if message: assert message in str(ex), str(ex)
    else:
        raise AssertionError('Expected rejected operation')
    assert snapshot() == before, 'Rejected operation changed geometry/ownership'


try:
    bpy.context.scene.hammerless.units_per_meter = 1
    clear()
    a = cube('A', (0, 0, 0), (10, 2, 10)); painted(a, 'A material', .2)
    b = cube('B', (0, 8, 0), (10, 2, 10)); painted(b, 'B material', .7)
    extra = cube('B extra', (0, 16, 0), (10, 2, 10)); painted(extra, 'B hidden material', .9)
    ws.append_shape(b, extra, 1)
    ca = cube('A local', (-2, 8, 0), (2, 40, 4), True); blockcut.set_owner(ca, a)
    cb = cube('B local', (2, 8, 0), (2, 40, 4), True); blockcut.set_owner(cb, b)
    blockcut.sync(bpy.context)
    hidden = blockedit.hide_parts(b, [at_y(b, 16)], 1)
    close(a, 184); close(b, 184); close(hidden, 184)
    expected_appearance = appearance(a) + appearance(b)
    original_collections = tuple(a.users_collection)
    name_b = b.name
    child = bpy.data.objects.new('Unrelated child', None)
    bpy.context.scene.collection.objects.link(child)
    child.parent = b; child.location = (4, 5, 6)
    bpy.context.view_layer.update()
    child_world = child.matrix_world.copy()

    # Failure after a successful write must restore links, owners and meshes.
    before = snapshot(); mesh_ids = {m.as_pointer() for m in bpy.data.meshes}
    original_write = blockedit.write
    def write_then_fail(*args, **kwargs):
        original_write(*args, **kwargs)
        raise ValueError('Injected join failure')
    with patch.object(blockedit, 'write', write_then_fail):
        fails(lambda: structure.join_objects(bpy.context, [a, b], a, 1), 'Injected')
    assert snapshot() == before and {m.as_pointer() for m in bpy.data.meshes} == mesh_ids
    assert child.parent == b and child.matrix_world == child_world

    assert structure.join_objects(bpy.context, [a, b], a, 1) == a
    assert name_b not in bpy.data.objects
    assert tuple(a.users_collection) == original_collections
    assert appearance(a) == expected_appearance, 'Join lost source materials, UVs or paint flags'
    close(a, 400, source=True); close(a, 336); close(hidden, 168)
    assert ca.get(blockcut.OWNER) == a and cb.get(blockcut.OWNER) == a
    assert hidden.get('hl_hidden_owner') == a and hidden.parent == a and hidden.hide_get()
    assert hidden[blockedit.HIDDEN] == a.name
    assert child.parent == a and child.matrix_world == child_world

    # Separation detaches SOURCE geometry from local cutters, while global cuts remain.
    global_cut = cube('Global', (0, 8, 0), (2, 40, 2), True)
    blockcut.sync(bpy.context)
    cutters_before = {o for o in bpy.data.objects if blockgrid.is_cutter(o)}
    new = structure.separate_brushes(bpy.context, [pick(a, at_y(a, 8))], lambda o: o == a, 1)[0]
    assert new != a and new.parent == a.parent
    assert 'hl_hidden_owner' not in new and blockedit.HIDDEN not in new
    assert blockcut.OWNER not in new and blockcut.SCOPE not in new
    assert {o for o in bpy.data.objects if blockgrid.is_cutter(o)} == cutters_before
    # Global overlap: 2 (x) * 2 (wall depth) * 2 (z) = 8.
    # Each disjoint local overlap removes another 2 * 2 * 4 = 16.
    close(new, 200, source=True); close(new, 192)
    close(a, 200, source=True); close(a, 160)
    assert ca.get(blockcut.OWNER) == a and cb.get(blockcut.OWNER) == a
    assert appearance(a) + appearance(new) == expected_appearance

    # Selecting every visible brush still detaches; the old owner retains helpers.
    all_new = structure.separate_brushes(bpy.context, [pick(a)], lambda o: o == a, 1)[0]
    assert all_new != a and len(a.data.vertices) == 0
    close(all_new, 192)
    assert hidden.get('hl_hidden_owner') == a and hidden.hide_get()
    assert ca.get(blockcut.OWNER) == a and cb.get(blockcut.OWNER) == a

    # Cutter join/separate preserve explicit local scope, never a hidden-fragment link.
    cb_name = cb.name
    assert structure.join_objects(bpy.context, [ca, cb], ca, 1) == ca
    assert cb_name not in bpy.data.objects and len(blockcut.read(ca, 1)[0]) == 2
    separated_cut = structure.separate_brushes(bpy.context, [pick(ca)], lambda o: o == ca, 1)[0]
    assert blockgrid.is_cutter(separated_cut)
    assert separated_cut.get(blockcut.SCOPE) == 'LOCAL' and separated_cut.get(blockcut.OWNER) == a
    assert separated_cut.parent == a and 'hl_hidden_owner' not in separated_cut
    assert len(blockcut.read(ca, 1)[0]) == 1
    fails(lambda: structure.join_objects(bpy.context, [ca, global_cut], ca, 1), 'same local owner')
    fails(lambda: structure.join_objects(bpy.context, [new, ca], new, 1), 'separately')
    all_new.hammerless.brush_detail = 'DETAIL'
    fails(lambda: structure.join_objects(bpy.context, [new, all_new], new, 1), 'Role, Detail')

    # Two-owner separation is one transaction, including newly linked objects.
    clear()
    first = cube('First', (0, 0, 0), (4, 4, 4))
    ws.append_shape(first, cube('First other', (8, 0, 0), (4, 4, 4)), 1)
    second = cube('Second', (0, 16, 0), (4, 4, 4))
    ws.append_shape(second, cube('Second other', (8, 16, 0), (4, 4, 4)), 1)
    before = snapshot(); mesh_ids = {m.as_pointer() for m in bpy.data.meshes}; calls = []
    def fail_second(*args, **kwargs):
        calls.append(1)
        if len(calls) == 2: raise ValueError('Injected second owner failure')
        return original_write(*args, **kwargs)
    picks = [pick(first), pick(second)]
    with patch.object(blockedit, 'write', fail_second):
        fails(lambda: structure.separate_brushes(bpy.context, picks, lambda o: True, 1), 'Injected')
    assert snapshot() == before and {m.as_pointer() for m in bpy.data.meshes} == mesh_ids
    bad = pick(first); bad['source_index'] = 999
    fails(lambda: structure.separate_brushes(bpy.context, [bad], lambda o: True, 1), 'changed')
    for invalid_uid in (None, (), ('UID', -1)):
        bad = pick(first); bad['uid'] = invalid_uid
        fails(lambda: structure.separate_brushes(bpy.context, [bad], lambda o: True, 1), 'changed')
    separated = structure.separate_brushes(bpy.context, picks, lambda o: True, 1)
    assert len(separated) == 2
    for obj in [first, second] + separated: close(obj, 64)

    # Join must not delete Behaviour instances or any persistent Logic target.
    # The referenced object may instead be kept as the surviving active object.
    graph = bpy.data.node_groups.new('Join reference audit', 'HL_LogicTree')
    for node_type in ('HL_NodeObjectInfo', 'HL_NodeObject'):
        node = graph.nodes.new(node_type)
        node.target = second
        fails(lambda: structure.join_objects(bpy.context, [first, second], first, 1), 'Logic graph')
        assert node.target == second
        graph.nodes.remove(node)
    graph.brain = second
    fails(lambda: structure.join_objects(bpy.context, [first, second], first, 1), 'Logic graph')
    assert graph.brain == second
    graph.brain = None
    exposed = graph.nodes.new('HL_NodeExposedSetting')
    exposed.value_type = 'OBJECT'; exposed.default_object = second
    fails(lambda: structure.join_objects(bpy.context, [first, second], first, 1), 'Logic graph')
    exposed.default_object = None
    graph.nodes.remove(exposed)
    info = graph.nodes.new('HL_NodeObjectInfo')
    for socket_type in ('HL_ObjectSocket', 'HL_ThingSocket'):
        socket = info.inputs.new(socket_type, 'Audit target')
        socket.value = second
        fails(lambda: structure.join_objects(bpy.context, [first, second], first, 1), 'Logic graph')
        assert socket.value == second
        info.inputs.remove(socket)
    graph.nodes.remove(info)
    graph.is_behaviour = True
    slot = second.hammerless.behaviours.add(); slot.graph = graph
    fails(lambda: structure.join_objects(bpy.context, [first, second], first, 1), 'has a Behaviour')
    assert slot.graph == graph
    second.hammerless.behaviours.clear()
    holder = separated[0]
    slot = holder.hammerless.behaviours.add(); slot.graph = graph
    setting = slot.values.add(); setting.name = 'saved-object'; setting.value_type = 'OBJECT'; setting.object = second
    fails(lambda: structure.join_objects(bpy.context, [first, second], first, 1), 'Behaviour setting')
    assert setting.object == second
    holder.hammerless.behaviours.clear()
    retained = graph.nodes.new('HL_NodeObjectInfo'); retained.target = first
    first.hammerless.behaviours.add().graph = graph
    assert structure.join_objects(bpy.context, [first, second], first, 1) == first
    assert retained.target == first and first.hammerless.behaviours[0].graph == graph
    print('BLOCKOUT STRUCTURE PASS: join ownership/appearance, source separation without local cutters, cutter scope, atomic rollback, Logic references, stale identity', flush=True)
except Exception:
    traceback.print_exc()
    sys.stdout.flush()
    os._exit(1)
os._exit(0)
