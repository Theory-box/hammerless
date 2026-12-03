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

The tools change the uncut shape (blockedit.brushes / write go through here). A cut object changed outside the
blockout tool (Edit Mode) loses that change at the next recut: the cut mesh is a result, not the source.
"""
from __future__ import annotations

import bpy
import numpy as np

from . import blockgrid

UNCUT = "hl_uncut"            # (on a cut blockout object: the mesh of its shape before the cutters)
SNAP = 1.0 / 1024.0           # (game units: corners are read on multiples of this, see brushtools.read_brushes)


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
                    left += [q for q in csg.subtract(piece.sides, cutter) if q is not None and within(q)]
            now = left
        out += [p for p in now if p is not None]
    return out


def recut_object(obj, upm: float, every) -> bool:
    """One blockout object's mesh made again from its uncut shape and the cutters reaching it (every: cutters()).
    False when there was nothing to do (no cutter reaches it, and none did)."""
    from .brushtools import CUTTER_TAG, _Side, read_brushes, write_brushes
    src = source(obj)
    mine = [sets for _c, b, sets in every if _reach(box(obj, src), b)]
    if not mine and src is None:
        return False
    if obj.data.users > 1:                             # (linked duplicates: only this one is cut)
        obj.data = obj.data.copy()
    if src is None:
        src = obj.data.copy()
        src.name = obj.data.name + ".uncut"
        obj[UNCUT] = src
    recs = {CUTTER_TAG: _Side(obj.active_material, None, False)}
    parts, recs = read_brushes(obj, upm, 0, recs, mesh=src, snap=SNAP)
    if not mine:                                       # (no cutter reaches it any more: whole again)
        write_brushes(obj, [raw for _s, _c, raw in parts], recs, upm)
        del obj[UNCUT]
        if src.users == 0:
            bpy.data.meshes.remove(src)
        return True
    write_brushes(obj, _cut(parts, [s for sets in mine for s in sets]), recs, upm)
    return True


def recut(context, upm: float, boxes=None, objs=None) -> int:
    """Blockout objects cut again by the cutters as they are now. boxes: only the objects reaching one of these
    boxes (where a cutter was, where it is). objs: only these. Returns how many were made again."""
    context.view_layer.update()
    every = cutters(context, upm)
    n = 0
    for obj in (list(objs) if objs is not None else list(context.view_layer.objects)):
        if not blockgrid.is_blockout(obj) or blockgrid.is_cutter(obj):
            continue
        if boxes is not None and not any(_reach(box(obj, source(obj)), b) for b in boxes):
            continue
        n += bool(recut_object(obj, upm, every))
    if n:
        blockgrid.touch()
    return n


def apply(context, upm: float, only=None) -> int:
    """Cutters made permanent: what each cuts stays cut for good (it becomes the shape of the objects it reaches)
    and the cutter is removed. only: these cutters (all of them otherwise). Returns how many were applied."""
    from .brushtools import write_brushes
    context.view_layer.update()
    done = [c for c in cutters(context, upm) if only is None or c[0] in only]
    if not done:
        return 0
    for obj in list(context.view_layer.objects):
        src = source(obj)
        if src is None or not blockgrid.is_blockout(obj):
            continue
        sets = [s for _c, b, group in done if _reach(box(obj, src), b) for s in group]
        if not sets:
            continue
        if src.users > 1:                              # (a copy of the object has the same one: this one's own)
            src = src.copy()
            obj[UNCUT] = src
        parts, recs = read(obj, upm)
        write_brushes(obj, _cut(parts, sets), recs, upm, mesh=src)
    for c, _b, _sets in done:
        bpy.data.objects.remove(c, do_unlink=True)
    recut(context, upm)
    blockgrid.touch()
    return len(done)
