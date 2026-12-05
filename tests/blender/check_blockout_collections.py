"""Fresh Blockout shapes use map categories; hidden cutters remain hidden."""
import os
from pathlib import Path
import sys
import traceback

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import hammerless
hammerless.register()
from hammerless.blender import blockcut, blockgrid, mapcollection as mc
from hammerless.blender.drawbrush import Drawn, add_shape, frame_for
from hammerless.blender.extract import detail_choice, effective_role


def collection(name, parent=None):
    coll = bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(coll)
    bpy.context.view_layer.update()
    return coll


def shape(coll, name, cutter=False, material=None):
    bpy.context.view_layer.active_layer_collection = mc._layer_collection(
        bpy.context.view_layer.layer_collection, coll)
    n, u, v = frame_for(Vector((0, 0, 1)))
    obj = add_shape(bpy.context, Drawn('BLOCK', n, u, v, 0, 0, 0, 64, 64, 64, 1), material)
    assert obj.hammerless.role == 'BRUSH', 'New Blockout geometry must override Ignore collection roles'
    if cutter:
        blockgrid.make_cutter(obj)
    obj.name = name
    bpy.context.view_layer.update()
    return obj


def category(obj):
    assert len(obj.users_collection) == 1, (obj.name, list(obj.users_collection))
    return obj.users_collection[0].get('hl_category')


try:
    scene = bpy.context.scene
    scene.hammerless.units_per_meter = 1
    scene.hammerless.map_collection = None
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection
    for coll in list(bpy.data.collections):
        bpy.data.collections.remove(coll)

    ignored = collection('Reference kit')
    ignored.hammerless.role = 'IGNORE'
    # Before Organize, the whole scene remains the map; drawing creates no root.
    legacy = shape(ignored, 'Legacy solid')
    assert effective_role(legacy) == 'BRUSH'
    assert not mc.place_blockout(bpy.context, legacy)
    assert mc.map_collection(scene) is None
    mc.organize(bpy.context)
    root = mc.map_collection(scene)
    assert root and category(legacy) == 'Unassigned Material'
    assert legacy.name in mc.map_objects(scene)

    material = bpy.data.materials.new('Brick')
    material.hammerless.source_material = 'brick/test_wall'
    solid = shape(ignored, 'Mapped solid', material=material)
    assert mc.place_blockout(bpy.context, solid)
    assert category(solid) == 'brick/test_wall'
    assert effective_role(solid) == 'BRUSH' and solid.name in mc.map_objects(scene)
    assert not mc.place(scene, solid, new=True), 'Async organizer must not add a second sort/undo step'

    details = collection('Original detail collection')
    details.hammerless.brush_detail = 'DETAIL'
    detail = shape(details, 'Detail solid')
    assert detail_choice(detail) == 'DETAIL'
    assert mc.place_blockout(bpy.context, detail)
    assert category(detail) == mc.DETAIL and detail_choice(detail) == 'DETAIL'
    assert detail.hammerless.brush_detail == 'DETAIL'

    global_cut = shape(ignored, 'Global cutter', cutter=True)
    assert mc.place_blockout(bpy.context, global_cut)
    assert category(global_cut) == mc.CUTTERS
    assert effective_role(global_cut) == 'IGNORE'
    assert not mc.place(scene, global_cut, new=True)

    local_cut = shape(ignored, 'Local cutter', cutter=True)
    blockcut.set_owner(local_cut, solid)
    assert mc.place_blockout(bpy.context, local_cut)
    assert set(local_cut.users_collection) == set(solid.users_collection)
    assert local_cut.parent == solid and local_cut.get(blockcut.OWNER) == solid
    assert effective_role(local_cut) == 'IGNORE'

    hidden = shape(ignored, 'Individually hidden cutter', cutter=True)
    hidden.hide_set(True)
    disabled = shape(ignored, 'Disabled cutter', cutter=True)
    disabled.hide_viewport = True
    local_cut.hide_set(True)
    mc.organize(bpy.context)
    bpy.context.view_layer.update()
    assert category(hidden) == mc.CUTTERS and hidden.hide_get() and not hidden.visible_get()
    assert category(disabled) == mc.CUTTERS and disabled.hide_viewport and not disabled.visible_get()
    assert local_cut.hide_get() and set(local_cut.users_collection) == set(solid.users_collection)

    # A hidden/excluded ancestor must not be bypassed by sorting its children.
    for mode in ('EXCLUDE', 'LAYER_HIDE', 'COLLECTION_HIDE'):
        ancestor = collection(mode)
        child = collection(mode + ' child', ancestor)
        protected = shape(child, mode + ' cutter', cutter=True)
        owned = shape(child, mode + ' owned cutter', cutter=True)
        blockcut.set_owner(owned, solid)
        if mode == 'EXCLUDE':
            mc._layer_collection(bpy.context.view_layer.layer_collection, ancestor).exclude = True
        elif mode == 'LAYER_HIDE':
            mc._layer_collection(bpy.context.view_layer.layer_collection, ancestor).hide_viewport = True
        else:
            ancestor.hide_viewport = True
        bpy.context.view_layer.active_layer_collection = bpy.context.view_layer.layer_collection
        bpy.context.view_layer.update()
        assert mc._layer_hidden(bpy.context.view_layer, child)
        mc.organize(bpy.context)
        bpy.context.view_layer.update()
        assert tuple(protected.users_collection) == (child,), mode
        assert tuple(owned.users_collection) == (child,), mode
        assert not protected.visible_get() and not owned.visible_get(), mode

    # A hidden destination falls back to visible map root, remaining exportable.
    world = next(c for c in root.children if c.get('hl_category') == mc.WORLD)
    mc._layer_collection(bpy.context.view_layer.layer_collection, world).hide_viewport = True
    fallback = shape(ignored, 'Hidden category fallback')
    assert mc.place_blockout(bpy.context, fallback)
    bpy.context.view_layer.update()
    assert tuple(fallback.users_collection) == (root,)
    assert fallback.visible_get() and fallback.name in mc.map_objects(scene)
    assert effective_role(fallback) == 'BRUSH'

    print('BLOCKOUT COLLECTIONS PASS: World/material, Detail inheritance, global/local cutters, hidden ancestors, legacy map and fallback', flush=True)
except Exception:
    traceback.print_exc()
    sys.stdout.flush()
    os._exit(1)
os._exit(0)
