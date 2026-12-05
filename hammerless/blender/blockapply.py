"""Bake selected cutter results without applying unrelated brushes.

Shared cutters remain live: already baked holes cannot heal, but a cutter moved
elsewhere can still make new holes. Remove a cutter only when every potential
receiver has been included. No persistent per-brush exclusion state is needed.
"""
import bpy
import numpy as np
from mathutils import Vector
from . import blockcut, blockgrid, blocksession


def _bounds(piece, upm):
    points = np.asarray([p for face in piece.faces for p in face], dtype=np.float64)
    return (points.min(axis=0)/upm, points.max(axis=0)/upm) if len(points) else None


def apply_selected(context, upm, *, objects=None, selections=None, accept=lambda obj: True):
    """Return (number of objects baked, number of cutters removed).

    Object scope can preserve directly edited results. Brush scope requires an
    intact source/result relationship, because edited result faces cannot be
    unambiguously assigned back to individual source brushes.
    """
    from . import blockedit
    from .brushtools import write_brushes
    from .blocktransaction import GeometryTransaction
    context.view_layer.update()
    groups = {}
    if objects is not None:
        groups = {obj: None for obj in objects}
    else:
        for item in selections or ():
            obj = blocksession.resolve_object(item['uid']) if 'uid' in item else bpy.data.objects.get(item['hit'][0])
            if not blocksession.target_valid(obj, context) or not accept(obj) or blockgrid.is_cutter(obj):
                raise ValueError('Selection changed; select visible additive brushes again')
            if blockcut.protected(obj):
                raise ValueError('This result has direct edits; apply cuts to the whole object to preserve them')
            parts, _ = blockcut.read(obj, upm)
            normal, point = Vector(item['hit'][2]), Vector(item['hit'][1])*upm
            index = item.get('source_index')
            if type(index) is not int or not 0 <= index < len(parts):
                raise ValueError('Selected source brush changed; select it again')
            candidates = [(s, convex and i == index, raw) for i, (s, convex, raw) in enumerate(parts)]
            found = blockedit.find_piece(candidates, normal, point.dot(normal), point)
            if found is None:
                raise ValueError('Selected source brush changed; select it again')
            groups.setdefault(obj, set()).add(index)
    if not groups:
        raise ValueError('Select an object or whole brush first')
    if any(not blocksession.target_valid(obj, context) or not accept(obj) or
           not blockgrid.is_blockout(obj) or blockgrid.is_cutter(obj) for obj in groups):
        raise ValueError('Selection changed; select visible additive shapes again')

    every = blockcut.cutters(context, upm)
    plans, candidates, remaining_bounds = {}, set(), {}
    for obj, indices in groups.items():
        parts, records = blockcut.read(obj, upm)
        bounds = [_bounds(raw, upm) for _s, _c, raw in parts]
        chosen = set(range(len(parts))) if indices is None else indices
        remaining_bounds[obj] = [bounds[i] for i in range(len(parts)) if i not in chosen]
        chosen_bounds = [bounds[i] for i in chosen]
        if indices is None:
            # Direct edits can enlarge the visible mesh beyond its source.
            # Whole-object Apply preserves that visible result, including the
            # decision to remove its unshared cutters before the next recut.
            chosen_bounds.append(blockcut.box(obj))
        mine = [(c, b, sets) for c, b, sets in every if blockcut.owns(c, obj)
                and any(blockcut._reach(bounds, b) for bounds in chosen_bounds)]
        if not mine and (indices is not None or blockcut.source(obj) is None):
            continue
        candidates.update(c for c, _b, _sets in mine)
        if indices is None:
            # A full-object apply is also the explicit way to preserve direct
            # edits to a generated result. Do not rebuild that mesh from source.
            plan = None if blockcut.protected(obj) else blockcut._plan(obj, upm, every)
            plans[obj] = (None if plan is None else plan[1], records if plan is None else plan[2], False)
        else:
            sets = [s for _c, _b, group in mine for s in group]
            pieces = []
            for i, part in enumerate(parts):
                pieces.extend(blockcut._cut([part], sets) if i in chosen else [part[2]])
            plans[obj] = (pieces, records, True)
    if not plans:
        return 0, 0

    # Conservative bounds are deliberate. Keep cutters for hidden fragments,
    # other scenes/view layers and untouched brushes, even if not visible here.
    removable = []
    for cutter, bounds, _sets in every:
        if cutter not in candidates: continue
        shared = False
        for obj in bpy.data.objects:
            if obj.type != 'MESH' or blockgrid.is_cutter(obj) or not (
                    blockgrid.is_blockout(obj) or blockcut.source(obj) is not None): continue
            if not blockcut.owns(cutter, obj): continue
            checks = remaining_bounds[obj] if obj in plans else [
                blockcut.box(obj, blockcut.source(obj)), blockcut.box(obj)]
            if any(blockcut._reach(b, bounds) for b in checks):
                shared = True
                break
        if not shared and cutter.library is None: removable.append(cutter)

    # An unrelated child must not lose its parent/transform as a side effect of
    # applying geometry. This also covers hidden cutter fragments outside the
    # current view layer. Retain ancestors whenever a child must remain live.
    while True:
        safe = [c for c in removable if all(child in removable for child in c.children)]
        if len(safe) == len(removable): break
        removable = safe

    links = {c: list(c.users_collection) for c in removable}
    hidden = {c: c.hide_get() for c in removable}
    selected = list(context.selected_objects)
    active = context.view_layer.objects.active
    with GeometryTransaction(plans):
        try:
            for cutter, collections in links.items():
                for collection in collections: collection.objects.unlink(cutter)
            context.view_layer.update()
            for obj, (pieces, records, partial) in plans.items():
                if partial:
                    src = blockcut.source(obj)
                    new_source = (src if src is not None else obj.data).copy()
                    new_source.use_fake_user = False
                    obj[blockcut.UNCUT] = new_source
                    write_brushes(obj, pieces, records, upm, mesh=new_source)
                    # The visible mesh is still our validated original. A new
                    # target may not have a stamp yet (before the recut timer).
                    obj[blockcut.STAMP] = blockcut.fingerprint(obj)
                    if blockcut.CONFLICT in obj: del obj[blockcut.CONFLICT]
                else:
                    if pieces is not None:
                        obj.data = obj.data.copy()
                        obj.data.use_fake_user = False
                        write_brushes(obj, pieces, records, upm)
                    blockcut._forget_source(obj)
                blockcut._dirty.add(obj.name_full)
            # Only partial objects need their untouched live brushes recut now.
            blockcut.recut(context, upm, objs=[o for o, p in plans.items() if p[2]])
        except Exception:
            for cutter, collections in links.items():
                for collection in collections:
                    if cutter.name not in collection.objects: collection.objects.link(cutter)
            context.view_layer.update()
            for cutter, value in hidden.items(): cutter.hide_set(value)
            for obj in selected: obj.select_set(True)
            context.view_layer.objects.active = active
            raise
    for cutter in removable:
        mesh = cutter.data
        bpy.data.objects.remove(cutter, do_unlink=True)
        if mesh.users == 0: bpy.data.meshes.remove(mesh)
    context.view_layer.update()
    blockgrid.touch()
    return len(plans), len(removable)
