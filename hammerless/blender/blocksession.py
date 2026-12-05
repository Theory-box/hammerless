"""Lifetime and source checks for the shape workspace's modal tools.

Names are presentation, not identity. Preview plans also belong to the geometry
and context in which they were made; an intervening native edit must not be
silently replaced by an older plan.
"""
from __future__ import annotations

from types import SimpleNamespace

import bpy


_sessions = {}
_pending_classes = set()
_enabled = True
_revisions = {}
_objects = {}


def clear_history_cache():
    """Drop RNA references before undo/redo replaces their backing data."""
    _objects.clear()
    _revisions.clear()


def is_save_event(event):
    """Keep Blender's Save and Save As shortcuts available inside modal tools."""
    return event.type=='S' and (event.ctrl or event.oskey) and not event.alt


def perform_history(redo=False):
    from . import blocktrace
    # Written before bpy.ops' implicit dependency-graph update as well as undo.
    with blocktrace.span('redo' if redo else 'undo'):
        return (bpy.ops.ed.redo if redo else bpy.ops.ed.undo)()


def enabled():
    return _enabled


def identity(value):
    if value is None:
        return None
    try:
        # Blender keeps session_uid stable across rename and undo reconstruction.
        return ('UID', value.session_uid)
    except AttributeError:
        try:
            return ('PTR', value.as_pointer())
        except (AttributeError, ReferenceError):
            return None
    except ReferenceError:
        return None


def resolve_object(uid):
    if not uid:
        return None
    obj = _objects.get(uid)
    # Names may change, and undo may replace RNA. Validate the cached pointer
    # without scanning the scene on every accepts()/owner() call.
    if identity(obj) == uid and bpy.data.objects.get(obj.name) == obj:
        return obj
    obj = next((candidate for candidate in bpy.data.objects if identity(candidate) == uid), None)
    if obj is None:
        _objects.pop(uid, None)
    else:
        _objects[uid] = obj
    return obj


def bind_owner(op, obj):
    bind_owners(op, [obj] if obj is not None else [], obj)


def bind_owners(op, objects, active=None):
    """Capture Edit membership without joining objects or depending on names."""
    unique = {identity(obj): obj for obj in objects if obj is not None}
    unique.pop(None, None)
    op.owner_uids = tuple(unique)
    if identity(active) not in unique:
        active = next(iter(unique.values()), None)
    op.owner_uid = identity(active)
    op.owner_name = active.name if active is not None else ''
    _objects.update(unique)


def owners(op):
    uids = getattr(op, 'owner_uids', None)
    if uids is None:
        single = owner(op)
        return [single] if single is not None else []
    return [obj for uid in uids if (obj := resolve_object(uid)) is not None]


def owner(op):
    uid = getattr(op, 'owner_uid', None)
    if uid:
        obj = resolve_object(uid)
        if obj is None:
            obj = next(iter(owners(op)), None) if hasattr(op, 'owner_uids') else None
            if obj is not None:
                op.owner_uid = identity(obj)
        if obj is not None:
            op.owner_name = obj.name
        return obj
    name = getattr(op, 'owner_name', '')
    obj = bpy.data.objects.get(name) if name else None
    if obj is not None:
        bind_owner(op, obj)
    return obj


def _pointer(value):
    try:
        return value.as_pointer() if value else 0
    except ReferenceError:
        return 0


def start(op, context):
    """Track an actually invoked modal; lightweight fake operators need no setup."""
    _sessions[id(op)] = dict(op=op, cls=type(op), active=True,
        scene=identity(context.scene), layer=context.view_layer.name,
        area=_pointer(context.area), window=_pointer(context.window))
    from . import blocktrace
    blocktrace.record('tool.start', tool=type(op).__name__, blender=bpy.app.version_string,
                      objects=len(context.scene.objects))
    if _geometry_changed not in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.append(_geometry_changed)
    _ensure_watchdog()


def stop(op):
    state = _sessions.get(id(op))
    if state is not None:
        state['active'] = False
    if not any(state['active'] for state in _sessions.values()):
        if _geometry_changed in bpy.app.handlers.depsgraph_update_post:
            bpy.app.handlers.depsgraph_update_post.remove(_geometry_changed)
        _revisions.clear()
        _objects.clear()


def is_current(op):
    state = _sessions.get(id(op))
    return state is None or state['active']


def retired(op):
    """Call just before returning CANCELLED/FINISHED from a native callback.

    Deferred unregistration runs on a later application timer, after Blender has
    removed this callback from its native handler list.
    """
    _sessions.pop(id(op), None)
    if _pending_classes:
        _ensure_watchdog()


def _window_area(state):
    for window in bpy.context.window_manager.windows:
        if _pointer(window) == state['window']:
            return window, next((area for area in window.screen.areas
                                 if _pointer(area) == state['area']), None)
    return None, None


def context_valid(op, context):
    state = _sessions.get(id(op))
    if state is None:
        return True
    if not state['active']:
        return False
    window, area = _window_area(state)
    if window is None or area is None or area.type != 'VIEW_3D':
        return False
    return (identity(window.scene) == state['scene']
            and window.view_layer.name == state['layer']
            and identity(context.scene) == state['scene']
            and context.view_layer.name == state['layer'])


def whole_object_hide_marker(obj):
    """Whole-object Hide has no detached fragment to rejoin on Reveal.

    An empty marker is meaningful, not an absent marker. A separate ownership
    key (even if its owner was deleted) still denotes a protected fragment.
    """
    return obj.get('hl_hidden_brush') == '' and 'hl_hidden_owner' not in obj


def reconcile_revealed_objects(context):
    """Honor native/Outliner Reveal without leaving stale tool restrictions.

    Run before applying the workspace's temporary cutter visibility. Never
    merge geometry or clear the ownership of a detached hidden fragment.
    """
    for obj in context.view_layer.objects:
        if obj.library is None and whole_object_hide_marker(obj) and _visible(obj, context):
            del obj['hl_hidden_brush']


def target_valid(obj, context):
    """Only visible, editable objects in this tool's current layer are targets."""
    try:
        return (obj is not None and obj.type == 'MESH'
                and context.view_layer.objects.get(obj.name) == obj
                and _visible(obj, context)
                and (obj.get('hl_hidden_brush') is None or whole_object_hide_marker(obj))
                and obj.library is None and obj.data.library is None
                and obj.mode == 'OBJECT')
    except (AttributeError, ReferenceError, RuntimeError):
        return False


def _visible(obj, context):
    space = getattr(context, 'space_data', None)
    options = {'view_layer': context.view_layer}
    if space is not None and space.type == 'VIEW_3D':
        options['viewport'] = space
    return obj.visible_get(**options)


def snapshot(obj, context=None):
    """Capture once when a plan starts, and compare again before it can write."""
    from . import blockcut
    uid = identity(obj)
    if uid is None:
        return None
    try:
        _objects[uid] = obj
        source = blockcut.source(obj)
        return (uid, tuple(v for row in obj.matrix_world for v in row),
                identity(obj.data), blockcut.fingerprint(obj), identity(source),
                blockcut.fingerprint(SimpleNamespace(data=source, material_slots=[
                    SimpleNamespace(material=material, link='DATA') for material in source.materials]))
                if source is not None else None,
                obj.get('hl_hidden_brush'),
                (obj.get(blockcut.SCOPE), identity(obj.get(blockcut.OWNER)),
                 identity(obj.get('hl_hidden_owner'))),
                context.scene.hammerless.units_per_meter if context is not None else None,
                target_valid(obj, context) if context is not None else None)
    except (AttributeError, ReferenceError, RuntimeError):
        return None


def snapshot_matches(obj, stamp, context=None):
    return stamp is not None and stamp == snapshot(obj, context)


def _geometry_changed(_scene, depsgraph):
    for update in depsgraph.updates:
        if update.is_updated_geometry:
            uid = identity(update.id.original)
            _revisions[uid] = _revisions.get(uid, 0) + 1


def display_stamp(context, accepts=None):
    """Cheap native-change digest for a timer-driven overlay refresh.

    Geometry is revision-tracked rather than rehashed for every mouse event.
    Commit checks still use complete snapshots, including the saved source.
    """
    entries = []
    for obj in context.view_layer.objects:
        if obj is None or obj.type != 'MESH' or (accepts is not None and not accepts(obj)):
            continue
        uid, data = identity(obj), identity(obj.data)
        entries.append((uid, data, tuple(v for row in obj.matrix_world for v in row),
                        _visible(obj, context), obj.get('hl_hidden_brush'),
                        len(obj.data.vertices), len(obj.data.polygons),
                        _revisions.get(uid, 0), _revisions.get(data, 0)))
    return tuple(entries)


def capture_preview(child, context=None):
    context = context or bpy.context
    items = list(getattr(child, 'workspace_group', ()) or ())
    primary = getattr(child, 'ed', None)
    if primary:
        items.append(primary)
    objects = {identity(item['obj']): item['obj'] for item in items if item.get('obj') is not None}
    child.preview_sources = [(uid, snapshot(obj, context)) for uid, obj in objects.items()]


def preview_valid(child, context):
    return all(target_valid(obj := resolve_object(uid), context)
               and snapshot_matches(obj, stamp, context)
               for uid, stamp in getattr(child, 'preview_sources', ()))


def register_classes(classes):
    """Reuse a class retained during a rapid disable/re-enable cycle."""
    global _enabled
    _enabled = True
    _pending_classes.clear()
    for cls in classes:
        if not cls.is_registered:
            bpy.utils.register_class(cls)


def unregister_classes(classes):
    """Never free an operator's RNA while Blender still owns its modal handler."""
    global _enabled
    _enabled = False
    live = {state['cls'] for state in _sessions.values()}
    for cls in reversed(classes):
        if not cls.is_registered:
            continue
        if cls in live:
            _pending_classes.add(cls)
        else:
            bpy.utils.unregister_class(cls)
    if _pending_classes:
        _ensure_watchdog()


def _ensure_watchdog():
    if not bpy.app.timers.is_registered(_watchdog):
        bpy.app.timers.register(_watchdog, first_interval=.15)


def _watchdog():
    # Area closure can remove event delivery entirely. Cleanup cannot depend on
    # receiving one more mouse event in a viewport that no longer exists.
    for state in list(_sessions.values()):
        if not state['active']:
            continue
        window, area = _window_area(state)
        if (window is not None and area is not None and area.type == 'VIEW_3D'
                and identity(window.scene) == state['scene']
                and window.view_layer.name == state['layer']):
            continue
        op = state['op']
        try:
            if hasattr(op, '_end'):
                op._end(bpy.context)
            else:
                # Finish the child first; it may otherwise restore visibility
                # after the parent restores the user's original cutter state.
                from . import drawbrush
                child = drawbrush._draw['op']
                if child is not None:
                    child._end(bpy.context)
                op.finish(bpy.context)
        finally:
            state['active'] = False
    if not _enabled:
        live = {state['cls'] for state in _sessions.values()}
        for cls in list(_pending_classes - live):
            if cls.is_registered:
                bpy.utils.unregister_class(cls)
            _pending_classes.discard(cls)
    # A stopped native handler is intentionally retained until it returns. The
    # next callback invokes retired(), which schedules its final cleanup.
    return .15 if any(state['active'] for state in _sessions.values()) else None
