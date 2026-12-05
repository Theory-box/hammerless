"""Blockout: cutters that stay (the blockout tool's cutter mode, drawbrush.py).

A cutter is an object of its own (blockgrid.is_cutter): shown as a wireframe, never built into the map. A blockout
object a cutter reaches keeps the mesh of its shape before the cutters (the object's UNCUT property points at it);
the mesh it shows, and the one built, is that shape less every cutter reaching it, made again by recut() whenever a
cutter or the object is changed by the tool. So a cutter can be moved, changed or deleted afterwards and the hole
follows; an object no cutter reaches any more is whole again.

    recut(context, upm)                         # everything
    recut(context, upm, boxes=[box(cutter)])    # what is near where a cutter was or is
    recut(context, upm, objs=[obj])             # these objects (they were changed)
    read(obj, upm)                              # an object's brushes before the cutters (the ones the tools change)

The tools change the uncut shape (blockedit.brushes / write go through here). Direct edits to a generated result
are preserved and pause recutting. Apply Cutters explicitly commits that visible edited result.
"""
from __future__ import annotations

import bpy
import numpy as np
import hashlib
from types import SimpleNamespace
from bpy.app.handlers import persistent

from . import blockgrid, blocktrace

UNCUT = "hl_uncut"            # (on a cut blockout object: the mesh of its shape before the cutters)
SNAP = 1.0 / 1024.0           # (game units: corners are read on multiples of this, see brushtools.read_brushes)
STAMP = 'hl_cut_result'
INPUTS = 'hl_cut_inputs'
CONFLICT = 'hl_cut_conflict'
SCOPE = 'hl_cutter_scope'
OWNER = 'hl_cutter_owner'
_known = {}
_busy = False
last_error = ''
_dirty = set()
_meshes = {}
_protected_mismatches = {}   # Diagnostic signatures only; never retain RNA IDs.


def owns(cutter, obj):
    """Missing local owners stay inert; they must never become global cutters."""
    owner = cutter.get(OWNER)
    return cutter.get(SCOPE) != 'LOCAL' or (owner is not None and owner in (obj, obj.get('hl_hidden_owner')))


def set_owner(cutter, obj):
    if blockgrid.is_cutter(obj):
        raise ValueError('A cutter cannot own another cutter')
    world = cutter.matrix_world.copy()
    cutter[SCOPE] = 'LOCAL'
    cutter[OWNER] = obj
    cutter.parent = obj
    cutter.matrix_world = world
    _dirty.add(cutter.name_full)


def local_cutters(context, obj):
    return [c for c in context.view_layer.objects if blockgrid.is_cutter(c)
            and c.get(SCOPE) == 'LOCAL' and c.get(OWNER) == obj]


def fingerprint(obj):
    """Local mesh and face appearance, not its transform. Persists with undo/save."""
    me = obj.data
    h = hashlib.sha256()
    for data, field, width, dtype in ((me.vertices, 'co', 3, np.float32),
            (me.loops, 'vertex_index', 1, np.int32), (me.polygons, 'loop_total', 1, np.int32),
            (me.polygons, 'material_index', 1, np.int32),
            (me.polygons, 'use_smooth', 1, np.bool_), (me.edges, 'use_edge_sharp', 1, np.bool_)):
        a = np.empty(len(data)*width, dtype=dtype); data.foreach_get(field, a); h.update(a.tobytes())
    for uv in me.uv_layers:
        a = np.empty(len(uv.data)*2, np.float32); uv.data.foreach_get('uv', a)
        h.update(uv.name.encode()); h.update(a.tobytes())
    painted = me.attributes.get('hl_tex_uv')
    if painted is not None:
        a = np.empty(len(painted.data), np.int32); painted.data.foreach_get('value', a); h.update(a.tobytes())
    h.update(repr([(s.material.name_full if s.material else None, s.link) for s in obj.material_slots]).encode())
    return h.hexdigest()


def _diagnostic_identity(value):
    if value is None:
        return None
    uid = getattr(value, 'session_uid', None)
    return ('UID', uid) if uid is not None else ('PTR', value.as_pointer())


def _clear_protected_diagnostic(obj):
    try:
        _protected_mismatches.pop(_diagnostic_identity(obj), None)
    except Exception:
        pass


def _record_protected_mismatch(obj, src, expected, current):
    """First observation of each changed result; logging cannot affect guards.

    Operator names are context, not proof of the writer. Capture ordinary values
    at this safe caller boundary; blocktrace itself never follows Blender RNA.
    """
    try:
        identity = _diagnostic_identity(obj)
        mesh_uid, source_uid = _diagnostic_identity(obj.data), _diagnostic_identity(src)
        signature = (mesh_uid, source_uid, expected, current)
        if _protected_mismatches.get(identity) == signature:
            return
        _protected_mismatches[identity] = signature
        if len(_protected_mismatches) > 256:
            _protected_mismatches.pop(next(iter(_protected_mismatches)))
        fields = dict(object=obj.name, object_uid=identity, mesh=obj.data.name,
                      mesh_uid=mesh_uid, source=src.name, source_uid=source_uid,
                      expected=expected, current=current, inputs=obj.get(INPUTS))
        # Missing/retired UI state must not prevent the geometry record itself.
        try:
            import sys
            workspace = getattr(sys.modules.get(__package__ + '.blockworkspace'), 'active', None)
            drawing = getattr(sys.modules.get(__package__ + '.drawbrush'), '_draw', {}).get('op')
            fields['workspace'] = ({key: getattr(workspace, key, None) for key in
                                   ('owner_name', 'component', 'subtract', 'child')}
                                   if workspace is not None else None)
            fields['drawing'] = ({key: getattr(drawing, key, None) for key in
                                 ('tool', 'sub', 'stage', 'workspace_edit', 'workspace_draw')}
                                 if drawing is not None else None)
        except Exception:
            pass
        try:
            fields['context_mode'] = bpy.context.mode
            op = getattr(bpy.context, 'active_operator', None)
            fields['active_operator'] = (getattr(op, 'bl_idname', None) or op.bl_rna.identifier) if op is not None else None
            ops = bpy.context.window_manager.operators
            op = ops[-1] if len(ops) else None
            fields['last_operator'] = (getattr(op, 'bl_idname', None) or op.bl_rna.identifier) if op is not None else None
        except Exception:
            pass
        blocktrace.record('cut.result_mismatch', **fields)
    except Exception:
        pass


def protected(obj):
    """Never overwrite direct edits to the generated result with the saved source."""
    src = source(obj)
    if src is None:
        _clear_protected_diagnostic(obj)
        return False
    if obj.mode == 'EDIT':
        return True
    current = fingerprint(obj)
    if obj.get(STAMP) == current:
        # Undo/restored geometry can leave a stale warning behind. The stamp
        # certifies this exact mesh, including its UVs and face appearance.
        if CONFLICT in obj: del obj[CONFLICT]
        _clear_protected_diagnostic(obj)
        return False
    if not obj.get(CONFLICT):
        # Old files have no stamp; a material rename can also change it. Adopt only
        # when regeneration proves the visible result is still exactly the source.
        from .brushtools import write_brushes
        upm = bpy.context.scene.hammerless.units_per_meter
        parts, recs = read(obj, upm)
        sets = [s for _c, b, group in cutters(bpy.context, upm)
                if owns(_c, obj) and _reach(box(obj, source(obj)), b) for s in group]
        temp = obj.copy(); temp.data = obj.data.copy()
        me = temp.data
        try:
            write_brushes(temp, _cut(parts, sets), recs, upm)
            if fingerprint(temp) == current:
                obj[STAMP] = current
                _clear_protected_diagnostic(obj)
                return False
        finally:
            bpy.data.objects.remove(temp)
            if me.users == 0: bpy.data.meshes.remove(me)
    if obj.get(CONFLICT) or obj.get(STAMP) != current:
        obj[CONFLICT] = 'Result edited: Apply Cutters to keep these edits before changing cuts'
        _record_protected_mismatch(obj, src, obj.get(STAMP), current)
        return True
    return False


def _forget_source(obj):
    src = source(obj)
    for key in (UNCUT, STAMP, CONFLICT, INPUTS):
        if key in obj: del obj[key]
    if src is not None and src.users == 0:
        bpy.data.meshes.remove(src)


def _snapshot(context, force=True):
    result = {}
    _meshes.clear()
    for o in context.view_layer.objects:
        if o.type != 'MESH' or not (blockgrid.is_cutter(o) or blockgrid.is_blockout(o) or source(o) is not None): continue
        name = o.name_full; old = _known.get(name)
        matrix = tuple(v for row in o.matrix_world for v in row)
        fresh = force or old is None or name in _dirty
        result[name] = (matrix, fingerprint(o) if fresh else old[1], blockgrid.is_cutter(o),
                        box(o) if fresh or old[0] != matrix else old[3],
                        (o.get(SCOPE), o.get(OWNER).name_full if isinstance(o.get(OWNER), bpy.types.Object) else None))
        _meshes.setdefault(o.data.as_pointer(), set()).add(name)
    return result


def sync(context, force=True):
    """Flush ordinary Blender edits, including deletion of the final cutter."""
    global _busy, _known, last_error
    if _busy or context.mode != 'OBJECT': return
    _busy = True
    try:
        context.view_layer.update()
        now = _snapshot(context, force)
        boxes, targets = [], []
        for name in set(now) | set(_known):
            old, new = _known.get(name), now.get(name)
            if old is not None and new is not None and old[:3] == new[:3] and old[4:] == new[4:]: continue
            if old is not None and old[2]: boxes.append(old[3])
            if new is not None and new[2]: boxes.append(new[3])
            elif new is not None: targets.append(context.view_layer.objects.get(name))
        # Undo resets the snapshot, so both lists can cover the same objects.
        # Rebuild their union once, not once for cutters and again for targets.
        if boxes:
            targets.extend(o for o in context.view_layer.objects if blockgrid.is_blockout(o)
                and not blockgrid.is_cutter(o) and any(_reach(box(o, source(o)), b) for b in boxes))
        if targets:
            blocktrace.record('cut.sync', targets=[o.name for o in targets if o is not None], boxes=len(boxes))
            recut(context, context.scene.hammerless.units_per_meter, objs=list(dict.fromkeys(targets)))
            context.view_layer.update()
        _known = now
        _known = _snapshot(context, force=False)
        _dirty.clear()
        last_error = ''
    finally:
        _busy = False


def _tick():
    global last_error
    if bpy.context.mode != 'OBJECT': return .15
    try: sync(bpy.context, force=False)
    except Exception as ex:
        last_error = str(ex)
        print('Hammerless cutters:', last_error)
    return None


@persistent
def changed(scene, depsgraph):
    if _busy: return
    # Selection/redraw alone need no work. Deletions may have no surviving object ID.
    relevant = False
    for u in depsgraph.updates:
        item = u.id.original
        if isinstance(item, bpy.types.Object) and (blockgrid.is_blockout(item) or blockgrid.is_cutter(item) or item.name_full in _known):
            if u.is_updated_geometry or u.is_updated_transform:
                _dirty.add(item.name_full); relevant = True
        elif isinstance(item, bpy.types.Mesh) and item.as_pointer() in _meshes:
            _dirty.update(_meshes[item.as_pointer()]); relevant = True
    if any(name not in bpy.data.objects for name in _known): relevant = True
    if relevant and not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=.05)


@persistent
def reset(*args):
    global _known, last_error
    _known = {}; last_error = ''; _dirty.clear(); _meshes.clear()
    if not bpy.app.timers.is_registered(_tick): bpy.app.timers.register(_tick, first_interval=.05)


def register():
    for handlers, fn in ((bpy.app.handlers.depsgraph_update_post, changed),
                         (bpy.app.handlers.load_post, reset), (bpy.app.handlers.undo_post, reset),
                         (bpy.app.handlers.redo_post, reset)):
        if fn not in handlers: handlers.append(fn)
    reset()


def unregister():
    for handlers, fn in ((bpy.app.handlers.depsgraph_update_post, changed),
                         (bpy.app.handlers.load_post, reset), (bpy.app.handlers.undo_post, reset),
                         (bpy.app.handlers.redo_post, reset)):
        if fn in handlers: handlers.remove(fn)
    if bpy.app.timers.is_registered(_tick): bpy.app.timers.unregister(_tick)
    _known.clear()


def prepare_export(context):
    sync(context)
    problems = [o.name for o in context.view_layer.objects if source(o) is not None and protected(o)]
    if problems:
        raise ValueError('Apply Cutters before building edited cut results: ' + ', '.join(problems))
    if last_error: raise ValueError(last_error)


def source(obj):
    """The mesh of the object's shape before the cutters, or None when no cutter reaches it."""
    src = obj.get(UNCUT) if obj is not None else None
    return src if isinstance(src, bpy.types.Mesh) else None


def box(obj, mesh=None):
    """(lowest, highest) corner of the object's mesh in the world (Blender units), or None when it is empty."""
    me = mesh if mesh is not None else obj.data
    if not len(me.vertices):
        return None
    co = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", co)
    m = np.array(obj.matrix_world, np.float64)
    world = co.reshape(-1, 3).astype(np.float64) @ m[:3, :3].T + m[:3, 3]
    return world.min(axis=0), world.max(axis=0)


def _reach(a, b, pad: float = 1e-5) -> bool:
    """Two boxes with something in common (touching is not enough)."""
    return a is not None and b is not None and bool(np.all(a[0] < b[1] - pad) and np.all(b[0] < a[1] - pad))


def read(obj, upm: float, recs=None):
    """(parts, records) of the object's brushes before the cutters (brushtools.read_brushes)."""
    from .brushtools import CUTTER_TAG, _Side, read_brushes
    recs = recs if recs is not None else {CUTTER_TAG: _Side(obj.active_material, None, False)}
    return read_brushes(obj, upm, 0, recs, mesh=source(obj), snap=SNAP)


def cutters(context, upm: float) -> list:
    """[(the cutter, its box, [a plane set per convex brush of it])] of every cutter in the view layer."""
    from .brushtools import CUTTER_TAG, read_brushes
    out = []
    for obj in context.view_layer.objects:
        if not blockgrid.is_cutter(obj):
            continue
        parts, _recs = read_brushes(obj, upm, snap=SNAP)
        sets = [[(n, d, CUTTER_TAG) for n, d, _t in sides] for sides, convex, _raw in parts if convex]
        if sets:
            out.append((obj, box(obj), sets))
    return out


def _cut(parts, sets) -> list:
    """The brushes less every plane set: the convex pieces left (a part that is not convex stays as it is)."""
    from ..core import csg
    out = []
    for sides, convex, raw in parts:
        whole = csg.intersect(sides, sides) if convex else None
        if whole is None:                              # (no solid to cut, e.g. a flat part)
            out.append(raw)
            continue
        pts = [q for f in raw.faces for q in f]
        lo = [min(q[i] for q in pts) - 0.1 for i in range(3)]
        hi = [max(q[i] for q in pts) + 0.1 for i in range(3)]

        def within(piece) -> bool:                     # (a piece of a brush is inside it: anything else is a fault)
            return all(lo[i] <= q[i] <= hi[i] for f in piece.faces for q in f for i in range(3))
        now = [whole]
        for cutter in sets:
            left = []
            for piece in now:
                if piece is None:
                    continue
                if csg.intersect(piece.sides, cutter) is None:
                    left.append(piece)
                else:
                    result = csg.subtract_stable(piece.sides, cutter)
                    # Native CSG can emit spurious unbounded slivers for jagged
                    # cutters. Retain the existing bounds filter; rejecting the
                    # entire operation also rejects valid, volume-tested cuts.
                    left += [q for q in result if within(q)]
            now = left
        out += [p for p in now if p is not None]
    return out


def _plan(obj, upm, every):
    from .brushtools import CUTTER_TAG, _Side, read_brushes
    src = source(obj)
    mine = [sets for _c, b, sets in every if owns(_c, obj) and _reach(box(obj, src), b)]
    if not mine and src is None:
        return None
    try: obj.matrix_world.inverted()
    except ValueError:
        raise ValueError('Cannot cut zero-scale object: ' + obj.name)
    if src is not None and protected(obj): return None
    # Restoring undo also restores these inputs and the certified result. Do
    # not replace live mesh IDs just because the transient snapshot was reset.
    # Native edits captured before an asynchronous recut still mismatch and
    # rebuild, including changes to a cutter's geometry, pose or ownership.
    data = src if src is not None else obj.data
    source_stamp = fingerprint(SimpleNamespace(data=data, material_slots=[
        SimpleNamespace(material=material, link='DATA') for material in data.materials]))
    inputs = hashlib.sha256(repr(('stable-csg-1', upm, tuple(v for row in obj.matrix_world for v in row),
                                 source_stamp, obj.active_material.name_full if obj.active_material else None,
                                 mine)).encode()).hexdigest()
    if src is not None and obj.get(INPUTS) == inputs:
        return None
    recs = {CUTTER_TAG: _Side(obj.active_material, None, False)}
    parts, recs = read_brushes(obj, upm, 0, recs, mesh=src, snap=SNAP)
    with blocktrace.span('cut.calculate', object=obj.name, brushes=len(parts), cutters=len(mine)):
        result = _cut(parts, [s for sets in mine for s in sets]) if mine else [raw for _s, _c, raw in parts]
    return obj, result, recs, bool(mine), inputs


def _commit(plan, upm):
    from .brushtools import write_brushes
    obj, result, recs, mine, inputs = plan
    blocktrace.record('cut.commit.begin', object=obj.name, pieces=len(result), mesh=obj.data.name,
                      mesh_uid=obj.data.session_uid, vertices=len(obj.data.vertices), faces=len(obj.data.polygons))
    src = source(obj)
    if obj.data.users > 1:                             # (linked duplicates: only this one is cut)
        obj.data = obj.data.copy()
        obj.data.use_fake_user = False
    if src is None:
        src = obj.data.copy()
        src.use_fake_user = False
        src.name = obj.data.name + ".uncut"
        obj[UNCUT] = src
    write_brushes(obj, result, recs, upm)
    _dirty.add(obj.name_full)
    if not mine:                                       # (no cutter reaches it any more: whole again)
        _forget_source(obj)
        blocktrace.record('cut.commit.end', object=obj.name, uncut=True)
        return True
    obj[STAMP] = fingerprint(obj)
    obj[INPUTS] = inputs
    if CONFLICT in obj: del obj[CONFLICT]
    blocktrace.record('cut.commit.end', object=obj.name, mesh=obj.data.name, mesh_uid=obj.data.session_uid)
    return True


def recut_object(obj, upm: float, every) -> bool:
    from .blocktransaction import GeometryTransaction
    plan = _plan(obj, upm, every)
    if not plan:return False
    with GeometryTransaction([obj]):return _commit(plan, upm)


def recut(context, upm: float, boxes=None, objs=None) -> int:
    """Blockout objects cut again by the cutters as they are now. boxes: only the objects reaching one of these
    boxes (where a cutter was, where it is). objs: only these. Returns how many were made again."""
    context.view_layer.update()
    every = cutters(context, upm)
    plans = []
    for obj in (list(objs) if objs is not None else list(context.view_layer.objects)):
        if not blockgrid.is_blockout(obj) or blockgrid.is_cutter(obj):
            continue
        if boxes is not None and not any(_reach(box(obj, source(obj)), b) for b in boxes):
            continue
        plan = _plan(obj, upm, every)
        if plan: plans.append(plan)
    # Validate every subtraction before touching any source/result mesh.
    if not plans:return 0
    from .blocktransaction import GeometryTransaction
    with GeometryTransaction([plan[0] for plan in plans]):
        for plan in plans: _commit(plan, upm)
    if plans:
        blockgrid.touch()
    return len(plans)


def apply(context, upm: float, only=None) -> int:
    """Cutters made permanent: what each cuts stays cut for good (it becomes the shape of the objects it reaches)
    and the cutter is removed. Returns how many were applied."""
    if only is not None:
        raise ValueError('Apply Cutters currently applies all cutters together')
    context.view_layer.update()
    # Re-evaluate new targets before removing cutters, even when no prior cut exists.
    recut(context, upm)
    done = cutters(context, upm)
    conflicts = [o for o in context.view_layer.objects if source(o) is not None and protected(o)]
    # Recut already validated and committed the final visible result for every clean
    # object. Conflicts retain the user's visible edits. No second subtraction needed.
    for obj in list(context.view_layer.objects):
        if source(obj) is not None: _forget_source(obj)
    for c, _b, _sets in done:
        bpy.data.objects.remove(c, do_unlink=True)
    blockgrid.touch()
    return len(done) or len(conflicts)
