"""Select All uses source scope without viewport, projection or hidden objects."""
import os
from pathlib import Path
import sys
import traceback
from types import SimpleNamespace
from unittest.mock import patch
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockcut, blockedit, blockgrid, blockselect, blockworkspace as ws


def cube(name, x=0, cutter=False):
    bpy.ops.mesh.primitive_cube_add(size=4, location=(x, 0, 0))
    obj = bpy.context.object; obj.name = name
    (blockgrid.make_cutter if cutter else blockgrid.mark)(obj)
    return obj


try:
    bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
    bpy.context.scene.hammerless.units_per_meter = 1
    owner = cube('Owner')
    ws.append_shape(owner, cube('Offscreen brush', 10000), 1)
    ws.append_shape(owner, cube('Hidden brush', 10), 1)
    hidden = blockedit.hide_parts(owner, [2], 1)
    hidden.hide_set(False)  # Fragment must stay excluded even if Outliner reveals it.
    other = cube('Other owner', -10000)
    native_hidden = cube('Native hidden', 20); native_hidden.hide_set(True)
    excluded = cube('Excluded view layer', 30)
    collection = bpy.data.collections.new('Excluded')
    bpy.context.scene.collection.children.link(collection)
    for old in list(excluded.users_collection): old.objects.unlink(excluded)
    collection.objects.link(excluded)
    bpy.context.view_layer.layer_collection.children[collection.name].exclude = True
    unmarked = cube('Unmarked', 40); del unmarked[blockgrid.TAG]
    bpy.context.view_layer.update()
    context = SimpleNamespace(scene=bpy.context.scene, view_layer=bpy.context.view_layer)
    scoped = lambda obj: ws.in_scope(obj, owner, False)
    with patch.object(blockselect.view3d_utils, 'location_3d_to_region_2d',
                      side_effect=AssertionError('Select All must not project')):
        for component, count in (('CORNER', 16), ('EDGE', 24), ('SIDE', 12), ('BRUSH', 2)):
            items = blockselect.collect_all(context, scoped, component)
            assert len(items) == count, (component, len(items))
            assert {item['hit'][0] for item in items} == {owner.name}
            assert {item['source_index'] for item in items} == {0, 1}
            assert any(item['hit'][1][0] > 9000 for item in items), 'Offscreen components omitted'
        objects = blockselect.collect_all(context, blockgrid.is_blockout, None)
        assert set(objects) == {owner, other}, [o.name for o in objects]
    both = blockselect.collect_all(context, lambda o: o in (owner, other), 'CORNER')
    assert len(both) == 24 and {i['hit'][0] for i in both} == {owner.name, other.name}
    # Same topology/deduplication as a box covering the complete scene.
    box_context = SimpleNamespace(scene=context.scene, view_layer=context.view_layer,
                                  region=SimpleNamespace(x=0, y=0))
    for component in ('CORNER', 'EDGE', 'SIDE', 'BRUSH'):
        all_items = blockselect.collect_all(context, scoped, component)
        box_items = blockselect.collect(box_context, scoped, component, (-20000, -20000),
                                        (20000, 20000), project=lambda p: (p[0], p[2]))
        assert {i['key'] for i in all_items} == {i['key'] for i in box_items}

    # Source components survive live cuts, but edited generated results are protected.
    cutter = cube('Cutter', 0, True); cutter.scale = (.25, 3, 3)
    bpy.context.view_layer.update(); blockcut.set_owner(cutter, owner)
    blockcut.sync(bpy.context)
    assert blockcut.source(owner) is not None
    assert len(blockselect.collect_all(context, scoped, 'CORNER')) == 16
    owner.data.vertices[0].co.x += .5; owner.data.update()
    assert not blockselect.collect_all(context, scoped, 'CORNER')
    # Cutter-only acceptance remains restricted to the chosen cutter.
    cutter.hide_set(False)
    assert len(blockselect.collect_all(context, lambda o: o == cutter, 'CORNER')) == 8
    print('SELECT ALL PASS: source components, offscreen/multiowner scope, hidden/layer exclusion, protected geometry, shared box topology', flush=True)
except Exception:
    traceback.print_exc(); sys.stdout.flush(); os._exit(1)
os._exit(0)
