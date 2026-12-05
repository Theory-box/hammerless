"""Selected edge profiles are combined per source brush and committed atomically."""
import os
import sys
import traceback
from pathlib import Path
from types import SimpleNamespace

import bpy
import bmesh
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockcut, blockedit, blockgrid, blockworkspace


def cube(name, x, size=16):
    bpy.ops.mesh.primitive_cube_add(size=size, location=(x, 0, 0))
    obj = bpy.context.object
    obj.name = name
    blockgrid.mark(obj)
    for index, face in enumerate(obj.data.polygons):
        material = bpy.data.materials.new(name + '.face.' + str(index))
        obj.data.materials.append(material)
        face.material_index = index
    return obj


def target(obj, first, second, index=0):
    parts, records = blockcut.read(obj, 1)
    raw = parts[index][2]
    s1 = next(side for side in raw.sides if Vector(side[0]).dot(Vector(first)) > .9999)
    s2 = next(side for side in raw.sides if Vector(side[0]).dot(Vector(second)) > .9999)
    points = list({tuple(point) for face in raw.faces for point in face
                   if blockedit._on(s1, point) and blockedit._on(s2, point)})
    assert len(points) == 2, points
    edge = tuple(Vector(point) for point in points)
    return dict(obj=obj, index=index, parts=parts, recs=records,
                found=(index, s1, s2), edge=edge, points=list(edge),
                loc=(edge[0]+edge[1])/2, n=Vector(s1[0]), d=s1[1], lines=points)


def validate(plans, targets, width, requested):
    assert plans is not None
    segments = blockedit.selection_bevel_segments(targets, width, requested)
    for obj, raws, records, original in plans:
        own = [item for item in targets if item['obj'] == obj]
        new_tags = set(records) - set(own[0]['recs'])
        assert len(new_tags) == len(own)
        for tag in new_tags:
            assert sum(side[2] == tag for raw in raws for side in raw.sides) == segments
        assert {records[tag].material for tag in new_tags} == {
            item['recs'][item['found'][1][2]].material for item in own}
        for raw in raws:
            assert raw.volume() > 1e-3
            assert all(blockedit._inside(raw.sides, Vector(point)) for face in raw.faces for point in face)
        assert sum(abs(raw.volume()) for raw in raws) < sum(abs(raw.volume()) for _s, _c, raw in original)


def apply(plans, targets):
    reports = []
    op = SimpleNamespace(tool='BEVEL', ed=targets[0], group_plans=plans,
        plan=([], []), upm=1, made=0, workspace_edit='BEVEL', workspace_complete=False,
        report=lambda kind, text: reports.append((kind, text)), _start_over=lambda: None)
    blockedit.EditTools._edit_apply(op, bpy.context)
    return op, reports


try:
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter = 1
    a, b = cube('A', 0), cube('B', 40)
    outside = cube('outside', 80)
    original = {obj: blockcut.fingerprint(obj) for obj in (a, b, outside)}
    adjacent = [target(a, (1, 0, 0), (0, 0, 1)), target(a, (0, 1, 0), (0, 0, 1))]
    disjoint = [adjacent[0], target(a, (-1, 0, 0), (0, 0, -1))]
    across_objects = adjacent + [target(b, (-1, 0, 0), (0, 0, 1))]
    for chosen in (adjacent, disjoint, across_objects):
        for requested in (1, 2, 4, 16):
            plans = blockedit.plan_selection_bevel(chosen, 2, requested)
            validate(plans, chosen, 2, requested)
    assert all(blockcut.fingerprint(obj) == before for obj, before in original.items())

    # Native CSG can merge coplanar source triangles and retain either source
    # tag. A surviving original supporting plane must not require one tag.
    triangulated = cube('triangulated', 120)
    mesh = bmesh.new()
    mesh.from_mesh(triangulated.data)
    bmesh.ops.triangulate(mesh, faces=list(mesh.faces))
    mesh.to_mesh(triangulated.data)
    mesh.free()
    triangulated.data.update()
    chosen = [target(triangulated, (1, 0, 0), (0, 0, 1)),
              target(triangulated, (0, 1, 0), (0, 0, 1))]
    validate(blockedit.plan_selection_bevel(chosen, 2, 4), chosen, 2, 4)

    # Selecting the same edge through its other face does not double-bevel it.
    duplicate = [adjacent[0], target(a, (0, 0, 1), (1, 0, 0))]
    dedup = blockedit.plan_selection_bevel(duplicate, 2, 4)
    assert dedup and len(set(dedup[0][2]) - set(duplicate[0]['recs'])) == 1
    wheel = SimpleNamespace(tool='BEVEL', bevel_segments=1, stage='EDIT')
    assert blockedit.EditTools._edit_wheel(wheel, True) and wheel.bevel_segments == 2
    assert blockedit.EditTools._edit_wheel(wheel, False) and wheel.bevel_segments == 1

    # Wide opposing profiles retain convex volume, but would consume their
    # shared top face. Reject that width coherently instead of accepting overlap.
    opposing = [target(a, (0, 1, 0), (0, 0, 1)), target(a, (0, -1, 0), (0, 0, 1))]
    for width in (10, 100, float('nan'), float('inf'), -2):
        assert blockedit.plan_selection_bevel(opposing + [across_objects[-1]], width, 4) is None
    stale = dict(across_objects[-1], found=(99, *across_objects[-1]['found'][1:]))
    assert blockedit.plan_selection_bevel(adjacent + [stale], 2, 4) is None
    assert all(blockcut.fingerprint(obj) == before for obj, before in original.items())

    plans = blockedit.plan_selection_bevel(across_objects, 2, 4)
    meshes = set(bpy.data.meshes)
    saved = {obj: (obj.data, blockcut.source(obj), blockcut.fingerprint(obj)) for obj in (a, b, outside)}
    real_write = blockedit.write
    def fail_second(obj, *args, **kwargs):
        if obj == b: raise ValueError('injected second-owner bevel failure')
        return real_write(obj, *args, **kwargs)
    blockedit.write = fail_second
    try:
        op, reports = apply(plans, across_objects)
    finally:
        blockedit.write = real_write
    assert op.made == 0 and any('second-owner' in text for _kind, text in reports)
    assert set(bpy.data.meshes) == meshes
    for obj, (mesh, source, fingerprint) in saved.items():
        assert obj.data == mesh and blockcut.source(obj) == source and blockcut.fingerprint(obj) == fingerprint
    op, reports = apply(plans, across_objects)
    assert op.made == 1 and not any('ERROR' in kind for kind, _text in reports)
    assert blockcut.fingerprint(a) != original[a] and blockcut.fingerprint(b) != original[b]
    assert blockcut.fingerprint(outside) == original[outside]

    # Cutters retain independent local owners; editing both updates each solid.
    owners = [cube('owner1', 200), cube('owner2', 240)]
    cutters = [cube('cutter1', 206, 8), cube('cutter2', 246, 8)]
    for cutter, owner in zip(cutters, owners):
        blockgrid.make_cutter(cutter)
        blockcut.set_owner(cutter, owner)
    bpy.context.view_layer.update()
    blockcut.recut(bpy.context, 1, objs=owners)
    before = [blockcut.fingerprint(owner) for owner in owners]
    chosen = [target(cutter, (-1, 0, 0), (0, 0, 1)) for cutter in cutters]
    plans = blockedit.plan_selection_bevel(chosen, 1, 3)
    validate(plans, chosen, 1, 3)
    op, reports = apply(plans, chosen)
    assert op.made == 1 and not any('ERROR' in kind for kind, _text in reports)
    for cutter, owner, fingerprint in zip(cutters, owners, before):
        assert cutter.get(blockcut.OWNER) == owner and cutter.parent == owner
        assert cutter.get(blockcut.SCOPE) == 'LOCAL'
        assert blockcut.fingerprint(owner) != fingerprint
    print('MULTI BEVEL PASS: adjacent/disjoint edges, segment wheel, materials, source ownership, rollback and local cutters', flush=True)
except Exception:
    traceback.print_exc()
    sys.stdout.flush()
    os._exit(1)
os._exit(0)
