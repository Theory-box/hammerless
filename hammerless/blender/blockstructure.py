"""Join objects and detach selected whole source brushes without baking cutters.

The caller owns the undo checkpoint and workspace scope/selection refresh. Join
keeps the active object's settings and collections. Separate creates one new
object per source owner; local cutters remain with that original owner. An empty
original is retained so its cutters/hidden fragments never lose their ownership.
"""
import bpy
from mathutils import Vector

from . import blockcut, blockedit, blockgrid, blocksession, blocktrace
from .blocktransaction import GeometryTransaction
from .brushtools import write_brushes


_OWNERSHIP = (blockcut.OWNER, blockcut.SCOPE, blockedit.HIDDEN, 'hl_hidden_owner')
_RESULT = (blockcut.UNCUT, blockcut.STAMP, blockcut.CONFLICT, blockcut.INPUTS)


def _editable(context, obj):
    if not blocksession.target_valid(obj, context) or not (
            blockgrid.is_blockout(obj) or blockgrid.is_cutter(obj)):
        raise ValueError('Selection changed; select visible editable shapes again')
    if blockcut.protected(obj):
        raise ValueError('Apply Cuts first to preserve directly edited cutter results')
    if obj.data.shape_keys is not None:
        raise ValueError('Remove shape keys before restructuring Blockout geometry')
    if abs(obj.matrix_world.determinant()) < 1e-12:
        raise ValueError('Cannot restructure a zero-scale shape')


def _scope(obj):
    if obj.get(blockcut.SCOPE) != 'LOCAL':
        return ('GLOBAL', None)
    return ('LOCAL', obj.get(blockcut.OWNER))


def _export_settings(obj):
    from .extract import detail_choice, effective_role
    hs = obj.hammerless
    # Ordinary Brush objects are not restricted by irrelevant model/light options.
    return (effective_role(obj), detail_choice(obj), hs.classname, hs.use_convex_hull,
            tuple(sorted((kv.key, kv.value) for kv in hs.keyvalues)),
            tuple((o.output, o.target, o.input, o.parameter, o.delay, o.only_once) for o in hs.outputs))


def _object_reference(value, donors):
    """Check only declared Object pointers, not arbitrary mesh/RNA relationships."""
    for prop in value.bl_rna.properties:
        if prop.type == 'POINTER' and prop.fixed_type.identifier == 'Object':
            target = getattr(value, prop.identifier)
            if target in donors:
                return target
    return None


def _protect_logic(donors):
    """Deleting a donor must not silently remove a Behaviour or graph target."""
    donors = set(donors)
    for obj in donors:
        if any(slot.graph is not None for slot in obj.hammerless.behaviours):
            raise ValueError(f"'{obj.name}' has a Behaviour; keep it active or remove its Behaviour before joining")
    # Exposed Object controls are stored per Behaviour instance, outside the
    # node tree. Preserve even an orphan override kept for schema/undo recovery.
    for obj in bpy.data.objects:
        for slot in obj.hammerless.behaviours:
            for value in slot.values:
                if value.object in donors:
                    raise ValueError(f"'{value.object.name}' is used by a Behaviour setting on '{obj.name}'; "
                                     "keep it active or change that reference before joining")
    for tree in bpy.data.node_groups:
        if tree.bl_idname != 'HL_LogicTree':
            continue
        # This covers tree.brain, Object Info/Entity Events targets, exposed
        # defaults and all Object/Thing socket values, including nested groups
        # (their trees are themselves present in bpy.data.node_groups).
        containers = [tree]
        for node in tree.nodes:
            containers.append(node)
            containers.extend(node.inputs)
            containers.extend(node.outputs)
        for value in containers:
            target = _object_reference(value, donors)
            if target is not None:
                raise ValueError(f"'{target.name}' is used by Logic graph '{tree.name}'; "
                                 "keep it active or change that reference before joining")


def _watched(context):
    return [o for o in context.scene.objects if o.type == 'MESH' and
            (blockgrid.is_blockout(o) or blockgrid.is_cutter(o) or blockcut.source(o) is not None)]


def _parent(obj, parent):
    world = obj.matrix_world.copy()
    obj.parent = parent
    obj.matrix_world = world


class _StructureEdit:
    """Restore ownership, links and selection before geometry rollback evaluates."""
    def __init__(self, context, changed=(), unlink=()):
        self.context = context
        self.created = []
        self.links = {obj: list(obj.users_collection) for obj in unlink}
        self.metadata = {obj: (obj.parent, obj.matrix_parent_inverse.copy(), obj.matrix_world.copy(),
                              {key: obj.get(key) for key in _OWNERSHIP}) for obj in changed}
        self.selected = list(context.selected_objects)
        self.active = context.view_layer.objects.active
        self.hidden = {obj: obj.hide_get() for obj in unlink if obj.name in context.view_layer.objects}
        self.geometry = GeometryTransaction(_watched(context))

    def __enter__(self):
        self.geometry.__enter__()
        return self

    def __exit__(self, kind, error, tb):
        if kind is not None:
            # Created objects must disappear before GeometryTransaction frees
            # their orphan meshes and flushes the restored evaluated graph.
            for obj in reversed(self.created):
                bpy.data.objects.remove(obj, do_unlink=True)
            for obj, collections in self.links.items():
                for collection in collections:
                    if obj.name not in collection.objects:
                        collection.objects.link(obj)
            for obj, (parent, inverse, world, flags) in self.metadata.items():
                obj.parent = parent
                obj.matrix_parent_inverse = inverse
                obj.matrix_world = world
                for key, value in flags.items():
                    if value is None:
                        if key in obj: del obj[key]
                    else:
                        obj[key] = value
        result = self.geometry.__exit__(kind, error, tb)
        if kind is not None:
            for obj, value in self.hidden.items():
                obj.hide_set(value)
            for obj in self.context.view_layer.objects:
                obj.select_set(obj in self.selected)
            self.context.view_layer.objects.active = self.active
        return result


def _discard(context, objects):
    """Unlinked donors are only destroyed after all writes have succeeded."""
    meshes = {o.data for o in objects}
    meshes.update(src for o in objects if (src := blockcut.source(o)) is not None)
    for obj in objects:
        bpy.data.objects.remove(obj, do_unlink=True)
    context.view_layer.update()     # retire evaluated references before freeing mesh IDs
    for mesh in meshes:
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh)


def join_objects(context, objects, active, upm):
    """Return the joined active object. Reject incompatible settings before mutation.

    Joining solids merges their local cutter scopes: a transferred cutter can
    therefore also cut overlapping brushes from the other joined objects.
    """
    objects = list(dict.fromkeys(objects))
    if len(objects) < 2 or active not in objects:
        raise ValueError('Select at least two shapes and an active shape to join')
    context.view_layer.update()
    for obj in objects:
        _editable(context, obj)
        if obj.modifiers:
            raise ValueError('Apply modifiers before joining shapes so their visible geometry is preserved')
        if len(obj.users_scene) > 1:
            raise ValueError('Make shapes unique to this scene before joining them')
        ancestor = obj.parent
        while ancestor is not None:
            if ancestor in objects:
                raise ValueError('Unparent selected shapes from each other before joining')
            ancestor = ancestor.parent
    cutter = blockgrid.is_cutter(active)
    if any(blockgrid.is_cutter(obj) != cutter for obj in objects):
        raise ValueError('Join solid shapes or cutters separately')
    if cutter:
        if any(_scope(obj) != _scope(active) for obj in objects):
            raise ValueError('Join cutters with the same local owner, or join global cutters together')
    elif any(_export_settings(obj) != _export_settings(active) for obj in objects):
        raise ValueError('Match Role, Detail and entity settings before joining these shapes')

    donors = [obj for obj in objects if obj != active]
    _protect_logic(donors)
    records = None
    pieces = []
    for obj in [active] + donors:
        parts, records = blockcut.read(obj, upm, records)
        pieces.extend(raw for _sides, _convex, raw in parts)
    if not pieces:
        raise ValueError('The selected shapes have no source brushes to join')

    changed = [obj for obj in bpy.data.objects if obj not in donors and (
        obj.parent in donors or obj.get('hl_hidden_owner') in donors or
        (blockgrid.is_cutter(obj) and obj.get(blockcut.SCOPE) == 'LOCAL' and obj.get(blockcut.OWNER) in donors))]
    with blocktrace.span('structure.join', active=active.name, donors=[o.name for o in donors], brushes=len(pieces)):
        with _StructureEdit(context, changed, donors):
            for obj in changed:
                if obj.get('hl_hidden_owner') in donors:
                    obj['hl_hidden_owner'] = active
                    if blockedit.HIDDEN in obj:
                        obj[blockedit.HIDDEN] = active.name
                if blockgrid.is_cutter(obj) and obj.get(blockcut.SCOPE) == 'LOCAL' and obj.get(blockcut.OWNER) in donors:
                    blockcut.set_owner(obj, active)
                elif obj.parent in donors:
                    _parent(obj, active)
            for obj in donors:
                for collection in list(obj.users_collection):
                    collection.objects.unlink(obj)
            context.view_layer.update()
            blockedit.write(active, pieces, records, upm)
            # Hidden brushes now share the joined owner's local cutter scope.
            affected = set(changed) | {o for o in context.view_layer.objects if o.get('hl_hidden_owner') == active}
            blockcut.recut(context, upm, objs=[o for o in affected if o.name in context.view_layer.objects])
        _discard(context, donors)
    blockgrid.touch()
    return active


def _separation_plans(context, selections, accept, upm):
    groups = {}
    for item in selections:
        # A present but invalid UID must not fall back to a same-name object.
        obj = blocksession.resolve_object(item['uid']) if 'uid' in item else bpy.data.objects.get(item['hit'][0])
        _editable(context, obj)
        if not accept(obj):
            raise ValueError('Select whole brushes inside the current Edit scope')
        if obj not in groups:
            parts, records = blockcut.read(obj, upm)
            groups[obj] = [parts, records, set()]
        parts, _records, indices = groups[obj]
        index = item.get('source_index')
        if type(index) is not int or not 0 <= index < len(parts):
            raise ValueError('Selected source brush changed; select it again')
        normal, point = Vector(item['hit'][2]), Vector(item['hit'][1]) * upm
        candidates = [(sides, convex and i == index, raw) for i, (sides, convex, raw) in enumerate(parts)]
        if blockedit.find_piece(candidates, normal, point.dot(normal), point) is None:
            raise ValueError('Select a whole source brush before separating')
        indices.add(index)
    if not groups:
        raise ValueError('Select at least one whole brush in Brush mode (4)')
    return {obj: ([raw for i, (_s, _c, raw) in enumerate(parts) if i in indices],
                  [raw for i, (_s, _c, raw) in enumerate(parts) if i not in indices], records)
            for obj, (parts, records, indices) in groups.items()}


def separate_brushes(context, selections, accept, upm):
    """Return new objects, one per owner, containing the selected SOURCE brushes.

    Local cutters/hidden fragments stay with the original owner, even when it
    becomes empty. Detached solids therefore lose their old local holes; global
    cutters still apply normally. Detached cutters keep their local/global scope.
    """
    context.view_layer.update()
    plans = _separation_plans(context, selections, accept, upm)
    separated = []
    with blocktrace.span('structure.separate', owners=[o.name for o in plans]):
        with _StructureEdit(context) as edit:
            for owner, (chosen, _remain, records) in plans.items():
                obj = owner.copy()
                edit.created.append(obj)
                obj.name = owner.name + '.separated'
                obj.data = bpy.data.meshes.new(owner.data.name + '.separated')
                # Never carry a generated result or hidden-fragment ownership
                # into a permanent new object. Cutters retain their real scope.
                for key in _RESULT + (blockedit.HIDDEN, 'hl_hidden_owner'):
                    if key in obj: del obj[key]
                if not blockgrid.is_cutter(obj):
                    for key in (blockcut.OWNER, blockcut.SCOPE):
                        if key in obj: del obj[key]
                write_brushes(obj, chosen, records, upm)
                for collection in owner.users_collection or [context.collection]:
                    collection.objects.link(obj)
                obj.hide_set(False)
                separated.append(obj)
            context.view_layer.update()
            for owner, (_chosen, remain, records) in plans.items():
                blockedit.write(owner, remain, records, upm)
            blockcut.recut(context, upm, objs=separated)
    blockgrid.touch()
    return separated
