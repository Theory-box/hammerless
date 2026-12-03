"""Convert selected additive source brushes into an ordinary local cutter."""
import bpy
from mathutils import Vector
from . import blockcut, blockedit, blockgrid
from .brushtools import write_brushes


def _remove_mesh(mesh):
    if mesh is not None:
        try:
            if mesh.users == 0: bpy.data.meshes.remove(mesh)
        except ReferenceError: pass


def convert(context, selections, owner, upm):
    """Move selected source brushes to one local cutter. Return [the new cutter].

    Keeping an empty owner when every brush is converted deliberately preserves
    local scope: converting geometry must never silently create a global cutter.
    Caller owns the undo step and refreshes workspace visibility/selection.
    """
    if owner is None or not blockgrid.is_blockout(owner) or blockgrid.is_cutter(owner):
        raise ValueError('Select additive brushes inside a solid object first')
    if blockcut.protected(owner):
        raise ValueError('Apply Cutters first to preserve edited cut geometry')
    parts, records = blockcut.read(owner, upm)
    indices = set()
    for item in selections:
        name, loc, normal = item['hit']
        if name != owner.name:
            raise ValueError('Only additive brushes in the editing object can be converted')
        normal, loc = Vector(normal), Vector(loc) * upm
        found = blockedit.find_piece(parts, normal, loc.dot(normal), loc)
        if found is None:
            raise ValueError('Pick a source brush face before converting')
        if not parts[found[0]][1]:
            raise ValueError('Only convex source brushes can become cutters')
        indices.add(found[0])
    if not indices: raise ValueError('Select at least one whole brush')
    chosen = [raw for i, (_s, _c, raw) in enumerate(parts) if i in indices]
    remain = [raw for i, (_s, _c, raw) in enumerate(parts) if i not in indices]
    backup = owner.data.copy()
    source = blockcut.source(owner)
    saved_source = source.copy() if source is not None else None
    saved_flags = {key:owner.get(key) for key in (blockcut.STAMP,blockcut.CONFLICT)}
    cutter = None
    try:
        cutter = owner.copy()
        cutter.data = bpy.data.meshes.new(owner.data.name + '.cutter')
        for key in (blockcut.UNCUT,blockcut.STAMP,blockcut.CONFLICT,blockcut.SCOPE,
                    blockcut.OWNER,blockedit.HIDDEN,'hl_hidden_owner'):
            if key in cutter: del cutter[key]
        # Populate before linking; incomplete geometry never enters the cutter watcher.
        write_brushes(cutter,chosen,records,upm)
        blockgrid.make_cutter(cutter)
        cutter.name = owner.name + '.cutter'
        for collection in owner.users_collection or [context.collection]:
            collection.objects.link(cutter)
        blockcut.set_owner(cutter,owner)
        # write() changes source and performs the ordinary local recut atomically.
        blockedit.write(owner,remain,records,upm)
        cutter.hide_set(True)
        cutter.select_set(False)
        context.view_layer.update()
        blockgrid.touch()
        return [cutter]
    except Exception:
        if cutter is not None:
            mesh = cutter.data
            bpy.data.objects.remove(cutter,do_unlink=True)
            _remove_mesh(mesh)
        damaged, damaged_source = owner.data, blockcut.source(owner)
        owner.data = backup
        backup = None
        if saved_source is not None:
            owner[blockcut.UNCUT] = saved_source
            saved_source = None
        elif blockcut.UNCUT in owner:
            del owner[blockcut.UNCUT]
        for key,value in saved_flags.items():
            if value is None:
                if key in owner: del owner[key]
            else: owner[key] = value
        _remove_mesh(damaged)
        if damaged_source != damaged: _remove_mesh(damaged_source)
        blockgrid.touch()
        raise
    finally:
        _remove_mesh(backup)
        _remove_mesh(saved_source)
