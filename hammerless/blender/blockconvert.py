"""Convert selected additive source brushes into an ordinary local cutter."""
import bpy
from mathutils import Vector
from . import blockcut, blockedit, blockgrid, blocksession
from .brushtools import write_brushes


def _remove_mesh(mesh):
    if mesh is not None:
        try:
            if mesh.users == 0: bpy.data.meshes.remove(mesh)
        except ReferenceError: pass


def _selected_object(item):
    # A renamed object retains its selection; a deleted object's name must not
    # redirect a stale selection to a new object with the same name.
    uid = item.get('uid')
    return blocksession.resolve_object(uid) if uid else bpy.data.objects.get(item['hit'][0])


def _plan(selections, owner, upm):
    if owner is None or not blockgrid.is_blockout(owner) or blockgrid.is_cutter(owner):
        raise ValueError('Select additive brushes inside a solid object first')
    if blockcut.protected(owner):
        raise ValueError('Apply Cutters first to preserve edited cut geometry')
    parts, records = blockcut.read(owner, upm)
    indices = set()
    for item in selections:
        _name, loc, normal = item['hit']
        if _selected_object(item) != owner:
            raise ValueError('Only additive brushes in the editing object can be converted')
        normal, loc = Vector(normal), Vector(loc) * upm
        source_index = item.get('source_index')
        pick_parts = parts
        if type(source_index) is int:
            if not 0 <= source_index < len(parts):
                raise ValueError('Selected source brush changed; select it again')
            pick_parts = [(sides, convex and i == source_index, raw)
                          for i, (sides, convex, raw) in enumerate(parts)]
        found = blockedit.find_piece(pick_parts, normal, loc.dot(normal), loc)
        if found is None:
            raise ValueError('Pick a source brush face before converting')
        if not parts[found[0]][1]:
            raise ValueError('Only convex source brushes can become cutters')
        indices.add(found[0])
    if not indices: raise ValueError('Select at least one whole brush')
    chosen = [raw for i, (_s, _c, raw) in enumerate(parts) if i in indices]
    remain = [raw for i, (_s, _c, raw) in enumerate(parts) if i not in indices]
    return chosen, remain, records


def convert(context, selections, owner, upm):
    """Move selected source brushes to one local cutter. Return [the new cutter].

    Keeping an empty owner when every brush is converted deliberately preserves
    local scope: converting geometry must never silently create a global cutter.
    Caller owns the undo step and refreshes workspace visibility/selection.
    """
    chosen, remain, records = _plan(selections, owner, upm)
    backup = owner.data.copy()
    backup.use_fake_user = False
    source = blockcut.source(owner)
    saved_source = source.copy() if source is not None else None
    if saved_source is not None: saved_source.use_fake_user = False
    saved_flags = {key:owner.get(key) for key in (blockcut.STAMP,blockcut.CONFLICT,blockcut.INPUTS)}
    cutter = None
    try:
        cutter = owner.copy()
        cutter.data = bpy.data.meshes.new(owner.data.name + '.cutter')
        for key in (blockcut.UNCUT,blockcut.STAMP,blockcut.CONFLICT,blockcut.INPUTS,blockcut.SCOPE,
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


def convert_many(context, selections, owners, upm):
    """Convert across an Edit group, retaining each brush's original local owner.

    Either every owner succeeds or all geometry and cutter caches are restored.
    The caller owns selection refresh and the single undo step.
    """
    from .blocktransaction import GeometryTransaction
    allowed = set(owners)
    groups = {}
    for item in selections:
        obj = _selected_object(item)
        if obj not in allowed or not blocksession.target_valid(obj, context):
            raise ValueError('Selection changed; select visible brushes in the Edit group again')
        groups.setdefault(obj, []).append(item)
    if not groups:
        raise ValueError('Select at least one whole brush')
    # Validate every pick before making any cutter or replacing source geometry.
    for obj, items in groups.items():
        _plan(items, obj, upm)
    watched = [obj for obj in context.view_layer.objects if obj is not None
               and (blockgrid.is_blockout(obj) or blockgrid.is_cutter(obj))]
    created = []
    with GeometryTransaction(watched):
        try:
            for obj, items in groups.items():
                created.extend(convert(context, items, obj, upm))
        except Exception:
            # Delete created objects before the transaction cleans up their
            # meshes. Existing objects/datablocks remain pinned for rollback.
            for cutter in reversed(created):
                bpy.data.objects.remove(cutter, do_unlink=True)
            context.view_layer.update()
            raise
    return created
