"""Blockout: changing shapes already drawn, from inside the blockout tool (drawbrush.py).

    M  move             hover, click, move, click. 3 (as it starts): a side, every face of the object in that plane;
                        2: an edge; 1: a corner; 4: a whole brush. An edge or a corner moves on the grid of the face it was picked on
    C  cut              click two points on a face: the object is cut along that line, straight in from the face
    H  hollow           hover a shape (all of it lights up), click, move for the wall thickness, click
    B  bevel            hover an edge, click, move for its size, click (a flat cut across the corner)
    D  duplicate        hover a shape, click, move the copy on the grid, click. The wheel: copies in between
    E  extrude          hover a face, click, pull it out, click: a new brush on that face

The tool stays on for the next change; the same key again, Esc and right mouse go back to drawing. Everything is on the grid; Shift is off it; Ctrl takes
the place of what the mouse is on (a level when moving a side, a corner or edge when moving on a face). Only blockout
objects are changed.

They work on the object's brushes as planes (brushtools.read_brushes), so a brush stays convex whatever is done to
it: a side is moved by moving its plane (the sides next to it keep theirs), a cut is a plane through the line along
the face's normal, a bevel one more plane across the edge, hollow the brush minus itself with every plane moved in,
an extruded face a new brush of that face's outline. A moved corner or edge makes the brush the convex hull of its
corners (so its faces may become triangles, as in Hammer), and is refused when a corner would end up inside.
plan_*() work the result out (for the preview while the mouse moves); write() puts it in the mesh.
"""
from __future__ import annotations

import math

import bpy
from bpy_extras import view3d_utils
from mathutils import Vector

from . import blockgrid

TOOLS = {"M": "MOVE", "C": "CUT", "H": "HOLLOW", "B": "BEVEL", "D": "DUP", "E": "EXTRUDE"}
NAMES = {"MOVE": "Move", "CUT": "Cut", "HOLLOW": "Hollow", "BEVEL": "Bevel", "DUP": "Duplicate", "EXTRUDE": "Extrude", "INSET": "Inset"}
SUBS = ("CORNER", "EDGE", "SIDE", "BRUSH")        # (Move's 1, 2, 3, 4)
SUB_NAMES = {"CORNER": "a corner", "EDGE": "an edge", "SIDE": "a side", "BRUSH": "a whole brush"}
EPS = 0.05                    # (game units: planes this near are the same plane)
MAX_COPIES = 64


def _match(side, n, d) -> bool:
    nn, dd = side[0], side[1]
    return nn[0] * n[0] + nn[1] * n[1] + nn[2] * n[2] > 0.9999 and abs(dd - d) < EPS


def _on(side, p) -> bool:
    nn, dd = side[0], side[1]
    return abs(nn[0] * p[0] + nn[1] * p[1] + nn[2] * p[2] - dd) < EPS


def _inside(sides, p) -> bool:
    return all(s[0][0] * p[0] + s[0][1] * p[1] + s[0][2] * p[2] - s[1] <= EPS for s in sides)


def brushes(obj, upm: float):
    """(parts, records) of a blockout object or a cutter (brushtools.read_brushes), kept until the scene next
    changes. Of an object cutters reach: its brushes before the cutters (blockcut.py), the ones that are changed."""
    from . import blockcut
    got = blockgrid.frames(obj)
    if got is not None and "brushes" in got:
        return got["brushes"]
    out = blockcut.read(obj, upm)
    if got is not None:
        got["brushes"] = out
    return out


def write(obj, pieces, recs, upm: float) -> None:
    """The object's brushes are these now. Of an object cutters reach, its brushes before the cutters; it is then
    cut again. Of a cutter: everything near where it was and where it is now is cut again."""
    from . import blockcut
    from .brushtools import write_brushes
    if blockcut.protected(obj):
        raise ValueError('Apply Cutters first to preserve edits to ' + obj.name)
    pieces = [p for p in pieces if p is not None]
    from .blocktransaction import GeometryTransaction
    with GeometryTransaction([obj]):
        source = blockcut.source(obj)
        obj.data = obj.data.copy(); obj.data.use_fake_user=False
        src = source.copy() if source is not None else None
        if src is not None:
            src.use_fake_user=False
            obj[blockcut.UNCUT] = src
        if blockgrid.is_cutter(obj):
            before = blockcut.box(obj)
            write_brushes(obj, pieces, recs, upm)
            blockcut.recut(bpy.context, upm, boxes=[before, blockcut.box(obj)])
        else:
            write_brushes(obj, pieces, recs, upm, mesh=src)
            blockcut.recut(bpy.context, upm, objs=[obj])
    blockgrid.touch()


def edges(pieces, upm: float, only=None, shift=None) -> list:
    """The pieces' face outlines as point pairs (Blender units). only(side): which faces. shift: moved by that
    (game units)."""
    out = []
    add = Vector(shift) if shift is not None else Vector((0.0, 0.0, 0.0))
    for p in pieces:
        for side, f in zip(p.sides, p.faces):
            if only is not None and not only(side):
                continue
            for i in range(len(f)):
                out += [tuple((Vector(f[i]) + add) / upm), tuple((Vector(f[(i + 1) % len(f)]) + add) / upm)]
    return out


# ---------------------------------------------------------------- the results
def plan_move(parts, n, d, amount: float, indices=None):
    """The side on plane (n, d) moved out by amount (in when negative), in every brush that has it:
    (all pieces, the changed ones), or None when a brush would be pushed away to nothing."""
    from ..core import csg
    out, changed = [], []
    for index, (sides, convex, raw) in enumerate(parts):
        if (indices is not None and index not in indices) or not convex or not any(_match(s, n, d) for s in sides):
            out.append(raw)
            continue
        new = [(nn, dd + amount if _match((nn, dd), n, d) else dd, t) for nn, dd, t in sides]
        piece = csg.intersect(new, new)
        if piece is None or not any(_match(s, n, d + amount) for s in piece.sides):
            return None
        out.append(piece)
        changed.append(piece)
    return (out, changed) if changed else None


def plan_selection_move(targets, sub, way, coplanar=False):
    """Prepare all selected components together, combining shared brush corners."""
    from collections import defaultdict
    grouped=defaultdict(list)
    for target in targets: grouped[target['obj'].name].append(target)
    plans=[]
    for group in grouped.values():
        first=group[0]; parts=first['parts']; out=[raw for _s,_c,raw in parts]
        if sub=='SIDE':
            planes={}
            for item in group:
                key=tuple(round(v,5) for v in item['n'])+(round(item['d'],4),)
                entry=planes.setdefault(key,[item['n'],item['d'],set()])
                entry[2].add(item['index'])
            from ..core import csg
            for index,(sides,convex,raw) in enumerate(parts):
                updates=[(normal,d,normal.dot(way)) for normal,d,indices in planes.values()
                         if (coplanar or index in indices) and abs(normal.dot(way))>1e-6]
                moved=[(normal,d,tag) for normal,d,tag in sides]
                changed=False
                for side_index,(normal,d,tag) in enumerate(sides):
                    for n,plane,amount in updates:
                        if _match((normal,d),n,plane):
                            moved[side_index]=(normal,d+amount,tag);changed=True;break
                if changed:
                    if not convex:return None
                    piece=csg.intersect(moved,moved)
                    if piece is None:return None
                    out[index]=piece
        elif sub=='BRUSH':
            for index in {item['index'] for item in group}:
                result=plan_shift([(raw.sides,True,raw) for raw in out],index,way)
                if result is None:return None
                out=result[0]
        else:
            vertices=defaultdict(dict)
            for item in group:
                for point in item['points']:
                    vertices[item['index']][tuple(round(v,5) for v in point)]=point
            for index,points in vertices.items():
                result=plan_points([(raw.sides,True,raw) for raw in out],index,[(p,p+way) for p in points.values()])
                if result is None:return None
                out=result[0]
        plans.append((first['obj'],out,first['recs'],parts))
    return plans


def plan_selection_duplicate(targets, offsets):
    """Copy each selected source brush once per offset, grouped by source object."""
    from ..core.csg import Piece
    groups={}
    for item in targets:
        group=groups.setdefault(item['obj'].name,[item,{}])
        group[1][item['index']]=item['parts'][item['index']][2]
    plans=[]
    for first,selected in groups.values():
        pieces=[raw for _s,_c,raw in first['parts']]
        for off in offsets:
            for raw in selected.values():
                sides=[(n,d+Vector(n).dot(off),tag) for n,d,tag in raw.sides]
                faces=[[tuple(Vector(v)+off) for v in face] for face in raw.faces]
                pieces.append(Piece(sides,faces))
        plans.append((first['obj'],pieces,first['recs'],first['parts']))
    return plans


def plan_selection_extrude(targets, amount, offset=None):
    """Extrude each selected face, sharing distance (or an explicit world offset)."""
    from .brushtools import CUTTER_TAG
    groups={}
    for item in targets:
        first,selected=groups.setdefault(item['obj'].name,(item,{}))
        index,side,face=item['found']
        selected[(index,tuple(round(v,5) for v in item['n']),round(item['d'],4))]=item
    plans=[]
    for first,selected in groups.values():
        pieces=[raw for _s,_c,raw in first['parts']];records=dict(first['recs'])
        for item in selected.values():
            index,side,face=item['found']
            distance=item['n'].dot(offset) if offset is not None else amount
            if distance<=1e-6:return None
            tag=max([CUTTER_TAG]+list(records))+1
            records[tag]=records.get(side[2],records[CUTTER_TAG])
            result=plan_extrude([],face,item['n'],item['d'],distance,tag,offset)
            if result is None:return None
            pieces.extend(result[1])
        plans.append((first['obj'],pieces,records,first['parts']))
    return plans


def plan_selection_hollow(targets, thickness):
    groups={}
    for item in targets:
        first,indices=groups.setdefault(item['obj'].name,(item,set()))
        indices.add(item['index'])
    plans=[]
    for first,indices in groups.values():
        # All selected brushes must support the thickness; never partially hollow.
        for index in indices:
            if plan_hollow([first['parts'][index]],thickness) is None:return None
        result=plan_hollow(first['parts'],thickness,indices)
        if result is None:return None
        plans.append((first['obj'],result[0],first['recs'],first['parts']))
    return plans


def plan_cut(parts, plane, indices=None):
    """Every brush the plane passes through, in two: (all pieces, the new ones), or None when it cuts nothing."""
    from ..core import csg
    out, changed = [], []
    for index, (sides, convex, raw) in enumerate(parts):
        if not convex or (indices is not None and index not in indices):
            out.append(raw)
            continue
        front, back = csg.clip(sides, plane)
        if front is None or back is None or min(abs(front.volume()), abs(back.volume())) < 1e-3:
            out.append(raw)
            continue
        out += [front, back]
        changed += [front, back]
    return (out, changed) if changed else None


def plan_inset(parts, found, normal, amount: float, tag: int):
    """Partition one convex brush into a center and border, without removing volume.

    Offset the picked face's edge planes inward, extending each slice through
    the brush parallel to the face normal. Adjacent border strips share corners.
    """
    from ..core import csg
    if not math.isfinite(amount) or amount <= 0: return None
    index, side, face = found
    sides, convex, raw = parts[index]
    if not convex or len(face) < 3: return None
    n = Vector(normal).normalized()
    center = sum((Vector(p) for p in face), Vector()) / len(face)
    planes = []
    for i, point in enumerate(face):
        a, b = Vector(point), Vector(face[(i + 1) % len(face)])
        outward = (b - a).cross(n)
        if outward.length < 1e-6: continue
        outward.normalize()
        if outward.dot(center - a) > 0: outward.negate()
        plane = (tuple(outward), outward.dot(a) - amount, tag)
        if not any(_match(p, outward, plane[1]) for p in planes): planes.append(plane)
    if len(planes) < 3: return None
    inner = csg.intersect(sides, sides + planes)
    if inner is None or abs(inner.volume()) < 1e-3: return None
    # A surviving volume below a sloping face is not a valid face inset.
    if not any(_match(s, n, side[1]) for s in inner.sides): return None
    remainder, border = raw, []
    for plane in planes:
        outside, inside = csg.clip(remainder.sides, plane)
        if inside is None: return None
        if outside is not None:
            if abs(outside.volume()) < 1e-3: return None
            border.append(outside)
        remainder = inside
    changed = border + [remainder]
    original_volume = abs(raw.volume())
    # Native clipping and source-coordinate quantization introduce small volume
    # differences on rotated faces; reject loss beyond 0.01%, not roundoff.
    if not border or abs(sum(abs(p.volume()) for p in changed) - original_volume) > max(.01, original_volume * 1e-4): return None
    out = [p for _s, _c, p in parts]
    out[index:index + 1] = changed
    return out, changed


def plan_hollow(parts, thickness: float, indices=None):
    """Every brush as walls of that thickness round its inside: (all pieces, the new ones), or None when none is
    thick enough for two walls."""
    from ..core import csg
    out, changed = [], []
    for index,(sides, convex, raw) in enumerate(parts):
        if not convex or (indices is not None and index not in indices):
            out.append(raw)
            continue
        inner = [(n, d - thickness, tag) for (n, d, tag) in sides]
        if csg.intersect(inner, inner) is None:
            out.append(raw)
            continue
        walls = csg.subtract(sides, inner)
        out += walls
        changed += walls
    return (out, changed) if changed else None


def bevel_segment_limit(s1,s2,size):
    angle=math.acos(max(-1.0,min(1.0,Vector(s1[0]).normalized().dot(Vector(s2[0]).normalized()))))
    if angle<1e-6 or size<=0:return 1
    radius=size/math.tan(angle/2)
    # Source-compatible CSG clips/snaps at .01 game units. Finer planes can
    # collapse or overlap; keep adjacent arc planes safely beyond that tolerance.
    return max(1,min(16,int(angle/math.acos(max(-1.0,1-.04/max(radius,1e-8))))))


def bevel_planes(s1, s2, point, size, tag, segments=1):
    """Circular-profile planes derived from an original edge, before any clipping."""
    if not math.isfinite(size) or size <= 0:
        return None
    if not all(math.isfinite(value) for value in (*s1[0], *s2[0], *point)):
        return None
    n1, n2 = Vector(s1[0]).normalized(), Vector(s2[0]).normalized()
    dot = max(-1.0, min(1.0, n1.dot(n2)))
    angle = math.acos(dot)
    across = n2 - n1 * dot
    if across.length < 1e-6 or size <= 0 or angle < 1e-6:
        return None
    segments = max(1, min(bevel_segment_limit(s1,s2,size), int(segments)))
    radius = size / math.tan(angle / 2)
    q = Vector(point) - across.normalized() * size
    center = q - n1 * radius
    tangent = across.normalized()
    arc = [center + radius * (n1 * math.cos(angle*k/segments)
           + tangent * math.sin(angle*k/segments)) for k in range(segments+1)]
    sides = []
    for k in range(segments):
        half = angle * (k+.5) / segments
        normal = n1 * math.cos(half) + tangent * math.sin(half)
        sides.append((tuple(normal), normal.dot(arc[k]), tag))
    return sides


def plan_bevel(parts, index: int, s1, s2, point, size: float, tag: int, segments=1):
    """Clip an edge to a circular profile; size is the setback on either face.

    One segment is the original flat chamfer. Multiple chord planes approximate
    the arc tangent to the two original faces, keeping the brush convex.
    """
    from ..core import csg
    planes = bevel_planes(s1, s2, point, size, tag, segments)
    if planes is None:
        return None
    sides = list(parts[index][0]) + planes
    piece = csg.intersect(sides, sides)
    if piece is None or not any(s[2] == tag for s in piece.sides):
        return None
    if abs(piece.volume()) > abs(parts[index][2].volume()) + .01: return None
    out = [raw for _s, _c, raw in parts]
    out[index] = piece
    return out, [piece]


def selection_bevel_segments(targets, size, segments):
    """Use one segment count that every selected edge can represent safely."""
    if not math.isfinite(size) or size <= 0:
        return 1
    return max(1, min([int(segments)] + [bevel_segment_limit(item['found'][1], item['found'][2], size)
                                       for item in targets]))


def plan_selection_bevel(targets, size, segments=1):
    """Intersect all selected edge profiles against each untouched source brush.

    Unique per-edge tags both preserve materials and prove that no chosen edge
    was silently consumed by another bevel. No object changes during planning.
    """
    from .brushtools import CUTTER_TAG
    from ..core import csg
    if not targets or not math.isfinite(size) or size <= 0:
        return None
    groups = {}
    for item in targets:
        first, selected = groups.setdefault(item['obj'], (item, {}))
        index, s1, s2 = item['found']
        parts = first['parts']
        if not 0 <= index < len(parts) or not parts[index][1]:
            return None
        sides = parts[index][0]
        if not all(any(_match(side, original[0], original[1]) for side in sides) for original in (s1, s2)):
            return None
        e0, e1 = (Vector(point) for point in item['edge'])
        if (e1-e0).length < 1e-6 or not all(_inside(sides, point) and _on(s1, point) and _on(s2, point) for point in (e0, e1)):
            return None
        # The same original edge may be selected through either adjacent face,
        # or through several visible segments left by a live cutter.
        key = (index, tuple(sorted(tuple(round(float(v), 6) for v in (*side[0], side[1])) for side in (s1, s2))))
        selected.setdefault(key, item)
    actual_segments = selection_bevel_segments(targets, size, segments)
    plans = []
    for first, selected in groups.values():
        parts = first['parts']
        out = [raw for _s, _c, raw in parts]
        records = dict(first['recs'])
        by_brush = {}
        supports = {}
        for item in selected.values():
            index, s1, s2 = item['found']
            tag = max([CUTTER_TAG] + list(records)) + 1
            planes = bevel_planes(s1, s2, item['edge'][0], size, tag, actual_segments)
            if planes is None:
                return None
            records[tag] = records.get(s1[2], records[CUTTER_TAG])
            by_brush.setdefault(index, []).extend(planes)
            supports.setdefault(index, []).extend((s1, s2))
        for index, planes in by_brush.items():
            original = parts[index][2]
            sides = list(parts[index][0]) + planes
            piece = csg.intersect(sides, sides)
            if piece is None or abs(piece.volume()) < 1e-3 or abs(piece.volume()) > abs(original.volume()) + .01:
                return None
            # Every segment must still produce a face. Overlapping/overlarge
            # profiles are rejected as a group, never partially applied.
            expected = {tag for _normal, _d, tag in planes}
            if any(sum(side[2] == tag for side in piece.sides) != actual_segments for tag in expected):
                return None
            # A profile must still meet both original faces. Competing wide
            # bevels can otherwise erase the shared face while retaining volume.
            if any(not any(side[2] not in expected and _match(side, support[0], support[1])
                           for side in piece.sides) for support in supports[index]):
                return None
            out[index] = piece
        plans.append((first['obj'], out, records, parts))
    return plans


def plan_extrude(parts, face, n, d, amount: float, tag: int, offset=None):
    """A new brush on a face (its corners, wound outward), amount out from it: (all pieces, [the new one]), or
    None."""
    from ..core import csg
    if amount <= 1e-6 or len(face) < 3:
        return None
    n = Vector(n)
    sides = [(tuple(n), d + amount, tag), (tuple(-n), -d, tag)]
    direction = Vector(offset) if offset is not None else n
    pts = [Vector(p) for p in face]
    for i, a in enumerate(pts):
        m = (pts[(i + 1) % len(pts)] - a).cross(direction)
        if m.length < 1e-9:
            continue
        m.normalize()
        sides.append((tuple(m), m.dot(a), tag))
    piece = csg.intersect(sides, sides)
    if piece is None:
        return None
    return [raw for _s, _c, raw in parts] + [piece], [piece]


def plan_shift(parts, index: int, way):
    """Brush number index moved by way (game units, world), as it is: (all pieces, [the moved one]), or None."""
    from ..core import csg
    sides, convex, _raw = parts[index]
    if not convex:
        return None
    new = [(n, d + n[0] * way[0] + n[1] * way[1] + n[2] * way[2], t) for n, d, t in sides]
    piece = csg.intersect(new, new)
    if piece is None:
        return None
    out = [raw for _s, _c, raw in parts]
    out[index] = piece
    return out, [piece]


def plan_points(parts, index: int, moves):
    """Corners of brush number index moved: moves [(where it is, where it goes)] (game units). The brush becomes
    the convex hull of its corners: (all pieces, [the changed one]), or None when a corner would end up inside the
    brush or it would be flat."""
    import bmesh
    from ..core import csg
    sides, _convex, raw = parts[index]
    pts = []
    for f in raw.faces:
        for p in f:
            q = Vector(p)
            if not any((q - o).length < EPS for o in pts):
                pts.append(q)
    new, hit = [], 0
    for q in pts:
        to = next((Vector(b) for a, b in moves if (q - Vector(a)).length < EPS), None)
        hit += to is not None
        new.append(to if to is not None else q)
    if not hit or any((a - b).length < EPS for i, a in enumerate(new) for b in new[:i]):
        return None
    bm = bmesh.new()
    try:
        for q in new:
            bm.verts.new(q)
        bmesh.ops.convex_hull(bm, input=bm.verts)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.normal_update()
        planes = []
        for f in bm.faces:
            m = Vector(f.normal)
            if m.length < 0.5:
                continue
            dd = m.dot(f.verts[0].co)
            if not any(_match((p[0], p[1]), m, dd) for p in planes):
                planes.append((tuple(m), dd))
    finally:
        bm.free()
    if len(planes) < 4:
        return None
    if any(not any(_on(p, q) for p in planes) for q in new):       # (a corner inside the rest: not convex with it)
        return None

    def tag_for(m):                                    # (a new face looks like the old side facing most its way)
        return max(sides, key=lambda s: s[0][0] * m[0] + s[0][1] * m[1] + s[0][2] * m[2])[2]
    piece = csg.intersect([(m, dd, tag_for(m)) for m, dd in planes], [(m, dd, tag_for(m)) for m, dd in planes])
    if piece is None or abs(piece.volume()) < 1e-3:
        return None
    out = [r for _s, _c, r in parts]
    out[index] = piece
    return out, [piece]


def find_edge(parts, n, d, e0, e1):
    """(index, side 1, side 2) of the convex brush with the edge e0-e1 on its side (n, d), or None."""
    for i, (sides, convex, _raw) in enumerate(parts):
        if not convex or not (_inside(sides, e0) and _inside(sides, e1)):
            continue
        s1 = next((s for s in sides if _match(s, n, d)), None)
        if s1 is None:
            continue
        for s2 in sides:
            if s2 is not s1 and _on(s2, e0) and _on(s2, e1) and not _match(s2, n, d):
                return i, s1, s2
    return None


def find_piece(parts, n, d, point):
    """(index, the side, its outline) of the convex brush whose side (n, d) the point is on, or None."""
    for i, (sides, convex, raw) in enumerate(parts):
        if not convex or not _inside(sides, point):
            continue
        for side, face in zip(raw.sides, raw.faces):
            if _match(side, n, d):
                return i, side, face
    return None


def duplicate(obj, offsets, upm: float) -> list:
    """Copies of the object (its own mesh each), moved by each offset (game units, world). They are blockout
    objects like it, in its collections."""
    out = []
    for off in offsets:
        new = obj.copy()
        new.data = obj.data.copy()
        for c in (obj.users_collection or [bpy.context.collection]):
            c.objects.link(new)
        m = obj.matrix_world.copy()
        m.translation = m.translation + Vector(off) / upm
        new.matrix_world = m
        out.append(new)
    blockgrid.touch()
    return out


HIDDEN = "hl_hidden_brush"       # (on the object a hidden brush was put in: the name of the object it came from)


def hide_brush(obj, upm: float, n, d, point):
    """The brush of the object whose side (n, d) the point is on, hidden: it becomes an object of its own, hidden
    in the view (hidden faces of a mesh still show outside Edit Mode) and still built into the map (extract.py
    builds objects that carry HIDDEN). An object that is one brush is hidden as it is. Returns the hidden object,
    or None when the brush cannot be told apart."""
    parts, recs = brushes(obj, upm)
    found = find_piece(parts, n, d, point)
    if found is None and len(parts)>1: return None
    return hide_parts(obj,[found[0] if found else 0],upm)


def hide_parts(obj, indices, upm):
    """Hide solid pieces without losing their ownership or export geometry."""
    from . import blockcut
    if blockcut.protected(obj): raise ValueError('Apply Cutters before hiding edited cut geometry')
    parts,recs=blockcut.read(obj,upm)
    hidden=[raw for i,(_s,_c,raw) in enumerate(parts) if i in indices]
    left=[raw for i,(_s,_c,raw) in enumerate(parts) if i not in indices]
    if not hidden: return None
    if not left:
        obj[HIDDEN]='';obj.hide_set(True);blockgrid.touch();return obj
    new=obj.copy();new.data=obj.data.copy();new.data.use_fake_user=False;new.name=obj.name+'.hidden'
    for collection in obj.users_collection or [bpy.context.collection]: collection.objects.link(new)
    new['hl_hidden_owner']=obj
    try:
        write(new,hidden,recs,upm)
        write(obj,left,recs,upm)
    except Exception:
        mesh,src=new.data,blockcut.source(new)
        bpy.data.objects.remove(new,do_unlink=True)
        if mesh.users==0:bpy.data.meshes.remove(mesh)
        if src is not None and src != mesh and src.users==0:bpy.data.meshes.remove(src)
        raise
    world=new.matrix_world.copy();new.parent=obj;new.matrix_world=world
    new[HIDDEN]=obj.name
    new.hide_set(True);blockgrid.touch()
    return new


def show_all(context, upm: float, only=None) -> int:
    """Every hidden brush shown again, back in the object it came from when that is still there. Returns how
    many."""
    from . import blockcut
    n = 0
    for obj in list(context.view_layer.objects):
        if only is not None and obj not in only: continue
        if obj.type != "MESH" or obj.get(HIDDEN) is None:
            continue
        home = obj.get('hl_hidden_owner') if 'hl_hidden_owner' in obj else (bpy.data.objects.get(obj[HIDDEN]) if obj[HIDDEN] else None)
        if home is None or home is obj or not (blockgrid.is_blockout(home) or blockgrid.is_cutter(home)) or home.name not in context.view_layer.objects:
            # Revealing a whole object only changes visibility/metadata. A
            # protected cut result must remain reachable for Apply Cuts.
            obj.hide_set(False)
            del obj[HIDDEN]
            n += 1
            continue
        if blockcut.protected(obj) or (home is not None and blockcut.protected(home)):
            continue  # Rejoining a detached fragment would replace geometry.
        context.view_layer.update()
        blockgrid.touch()
        mine, recs = blockcut.read(home, upm)
        theirs, recs = blockcut.read(obj, upm, recs)
        write(home, [raw for _s, _c, raw in mine + theirs], recs, upm)
        n += 1
        mesh,src=obj.data,blockcut.source(obj)
        bpy.data.objects.remove(obj, do_unlink=True)
        if mesh.users==0:bpy.data.meshes.remove(mesh)
        if src is not None and src != mesh and src.users==0:bpy.data.meshes.remove(src)
    blockgrid.touch()
    return n


# ---------------------------------------------------------------- in the tool
class EditTools:
    """The tools, as part of the blockout tool's modal operator (drawbrush.HL_OT_draw_brush)."""

    def _kind(self) -> str:
        """What the tools change: the cutters in cutter mode, the blockout objects otherwise."""
        return "CUTTER" if self.sticky == "CARVE" else "SOLID"

    def _mine(self, obj) -> bool:
        uids = getattr(self, 'edit_scope_uids', ())
        if uids:
            from . import blocksession, blockworkspace
            return any(blockworkspace.in_scope(obj, blocksession.resolve_object(uid), self.sticky == 'CARVE') for uid in uids)
        if getattr(self, 'workspace_scope', ''):
            from . import blockworkspace
            return blockworkspace.in_scope(obj, bpy.data.objects.get(self.workspace_scope), self.sticky == 'CARVE')
        return blockgrid.is_cutter(obj) if self.sticky == "CARVE" else blockgrid.is_blockout(obj)

    def _brush_click(self, context, event, what: str) -> None:
        """Ctrl / Shift / Alt + right click: delete the brush under the mouse, hide it, show every hidden one.
        In cutter mode the brush is a cutter's (and cutters are not hidden)."""
        from . import blockcut
        if what == "HIDE" and self._kind() == "CUTTER":
            self.report({"WARNING"}, "Cutters cannot be hidden")
            return
        if what == "SHOW":
            n = show_all(context, self.upm)
            self.report({"INFO"}, f"{n} hidden brush{'es' if n != 1 else ''} shown again" if n
                        else "No brush is hidden")
        else:
            origin, direction = self._ray(context, event)
            dg = context.evaluated_depsgraph_get()
            hit, loc, normal, index, obj, _m = blockgrid.cast(context, dg, origin, direction, self._kind(), self._mine)
            if not hit or not self._mine(obj):
                self.report({"WARNING"}, "Point at a cutter" if self._kind() == "CUTTER"
                            else "Point at a brush of a blockout object")
                return
            name = obj.name
            if blockcut.protected(obj):
                self.report({'WARNING'}, 'Apply Cutters first to preserve edits to ' + name)
                return
            if what == "HIDE":
                m = Vector(normal).normalized()
                if hide_brush(obj, self.upm, m, (Vector(loc) * self.upm).dot(m), Vector(loc) * self.upm) is None:
                    self.report({"WARNING"}, "That brush cannot be told apart from the rest of its object")
                    return
                self.report({"INFO"}, f"A brush of {name} hidden (Alt+right click: show all)")
            else:
                parts, recs = brushes(obj, self.upm)
                n = Vector(normal).normalized()
                found = find_piece(parts, n, (Vector(loc) * self.upm).dot(n), Vector(loc) * self.upm)
                if found is None and len(parts) > 1:
                    self.report({"WARNING"}, "That brush cannot be told apart from the rest of its object")
                    return
                left = [raw for i, (_s, _c, raw) in enumerate(parts) if found is not None and i != found[0]]
                if left:
                    write(obj, left, recs, self.upm)
                else:                                      # (its only brush: the object goes)
                    was = blockcut.box(obj) if blockgrid.is_cutter(obj) else None
                    bpy.data.objects.remove(obj, do_unlink=True)
                    if was is not None:                    # (a cutter: what it cut is whole again)
                        blockcut.recut(context, self.upm, boxes=[was])
                    blockgrid.touch()
                self.report({"INFO"}, f"A brush of {name} deleted")
        self.made += 1
        try:
            bpy.ops.ed.undo_push(message={"SHOW": "Show Brushes", "HIDE": "Hide Brush", "DELETE": "Delete Brush"}[what])
        except RuntimeError:
            pass
        self._start_over()

    def _edit_reset(self) -> None:
        self.ed = None                 # (the change being made: what was clicked)
        self.hot = None                # (what the mouse is on)
        self.plan = None               # (the result as it would be now)
        self.edit_lines = []
        self.edit_text = ""
        self.amount = 0.0
        self.shift = Vector((0.0, 0.0, 0.0))
        self.bevel_segments = getattr(self, "bevel_segments", 1)
        self.coplanar = getattr(self, "coplanar", False)
        self.copies = 0                # (Duplicate: how many in between)
        self.good = None               # (Move a corner or edge: the last place it could be)

    def _edit_key(self, key: str) -> None:
        tool = TOOLS[key]
        if tool == "HOLLOW" and self.sticky == "CARVE":    # (a hollow cutter cuts nothing more than a whole one)
            return
        self.tool = "DRAW" if self.tool == tool else tool
        self.sub = "SIDE"
        self._start_over()

    def _edit_number(self, i: int) -> None:
        """1, 2, 3, 4 in a changing tool: Move's corner, edge, side, whole brush."""
        if self.tool == "MOVE" and i < len(SUBS) and self.stage == "HOVER":
            self.sub = SUBS[i]
            self._start_over()

    def _edit_wheel(self, up: bool) -> bool:
        """The wheel while a copy is being placed: more or fewer copies in between. False: not for this tool."""
        if self.tool == "BEVEL":
            self.bevel_segments = max(1, min(16, self.bevel_segments + (1 if up else -1)))
            return True
        if self.tool != "DUP" or self.stage == "HOVER":
            return False
        self.copies = max(0, min(MAX_COPIES, self.copies + (1 if up else -1)))
        return True

    def _edit_status(self) -> str:
        name = NAMES[self.tool]
        if self.tool == "MOVE":
            name = f"Move {SUB_NAMES[self.sub]} (1 corner, 2 edge, 3 side, 4 brush)"
        if self.stage == "HOVER":
            return {"MOVE": f"{name}: click " + {"SIDE": "a side of a blockout (every face of it in that plane moves)",
                                                 "EDGE": "an edge of a blockout",
                                                 "BRUSH": "a brush (all of it moves, on the grid of the face clicked)",
                                                 "CORNER": "a corner of a blockout"}[self.sub],
                    "CUT": f"{name}: click where the cut starts on a blockout's face",
                    "HOLLOW": f"{name}: click a blockout",
                    "BEVEL": f"{name}: click an edge of a blockout",
                    "DUP": f"{name}: click a blockout to copy",
                    "EXTRUDE": f"{name}: click a face of a blockout",
                    "INSET": f"{name}: click one convex brush face"}[self.tool]
        ok = "click to apply" if self.plan is not None else "nothing to do there yet"
        if self.tool == "MOVE" and self.sub != "SIDE":
            return f"{name}: {ok}   it moves on the grid of the face it was picked on   Ctrl: to what the mouse is on"
        return {"MOVE": f"{name} {self.amount:+g}: {ok}   Ctrl: to the level of what the mouse is on",
                "CUT": f"{name}: click where it ends ({ok}); it goes straight in from the face",
                "HOLLOW": f"{name}, walls {self.amount:g} thick: {ok}",
                "BEVEL": f"{name} {self.amount:g}, {self.bevel_segments} segments (wheel): {ok}",
                "DUP": f"{name}, {self.copies} in between (the wheel changes that): {ok}",
                "EXTRUDE": f"{name} {self.amount:g}: {ok}   Ctrl: to the level of what the mouse is on",
                "INSET": f"{name}, border {self.amount:g}: {ok}   Type width; Shift: off grid"}[self.tool]

    def _edit(self, context, event, click: bool, snap: bool) -> None:
        if self.stage == "HOVER":
            self._edit_hover(context, event, snap)
            if click and self.hot is not None:
                self._edit_begin(context)
        else:
            self._edit_adjust(context, event, snap)
            if click and self.plan is not None:
                self._edit_apply(context)

    def _face_frame(self, context, event, obj, index, normal, loc, snap: bool):
        """The drawing frame of the face under the mouse (as when a shape is started there), and the mouse's place
        on its grid: (a, b)."""
        from .drawbrush import frame_for
        upm = self.upm
        self.n, self.u, self.v = frame_for(normal)
        self.ou = self.ov = 0.0
        own = blockgrid.frame_of(obj, index)
        if own is not None:
            self.n, self.u, self.v = Vector(own[0]), Vector(own[1]), Vector(own[2])
            self.ou, self.ov = own[3] * upm, own[4] * upm
        self.p0 = loc
        self.d0 = (Vector(loc) * upm).dot(self.n)
        a, b = self._coords(loc, snap)
        got = self._foot_from(context, event, snap) if event.ctrl else None
        if got is not None:
            a, b = got[0], got[1]
        return a, b

    def _near(self, event, pts, loc):
        """(pixels, corner a, corner b) of the outline's edge nearest the mouse, and (pixels, corner) of its
        nearest corner (Blender units)."""
        mouse = Vector(self._mouse(event))

        def pixels(q) -> float:
            at = view3d_utils.location_3d_to_region_2d(self.region, self.rv3d, q)
            return (at - mouse).length if at is not None else 1e9
        edge = None
        for i, a in enumerate(pts):
            e = pts[(i + 1) % len(pts)] - a
            if e.length_squared < 1e-12:
                continue
            q = a + e * max(0.0, min(1.0, (Vector(loc) - a).dot(e) / e.length_squared))
            px = pixels(q)
            if edge is None or px < edge[0]:
                edge = (px, a, pts[(i + 1) % len(pts)])
        corner = min(((pixels(q), q) for q in pts), key=lambda c: c[0]) if pts else None
        return edge, corner

    def _edit_hover(self, context, event, snap: bool) -> None:
        from .drawbrush import SNAP_PIXELS
        self.marker, self.face_box, self.level_from = None, None, None
        self._edit_reset()
        origin, direction = self._ray(context, event)
        dg = context.evaluated_depsgraph_get()
        forced = getattr(self, 'workspace_pick', None)
        self.workspace_pick = None
        source_index=getattr(self,'workspace_piece',None) if forced else None
        self.workspace_piece=None
        hit, loc, normal, index, obj, matrix = forced or blockgrid.cast(context, dg, origin, direction, self._kind(), self._mine)
        if not hit or not self._mine(obj):
            if hit and obj is not None:
                self.edit_text = "not a blockout object"
            return
        upm = self.upm
        from . import blockcut
        if blockcut.protected(obj):
            self.edit_text = 'Result edited: Apply Cutters first to keep your edits'
            return
        parts, recs = brushes(obj, upm)
        pick_parts=parts
        if type(source_index) is int:
            if not 0<=source_index<len(parts):
                self.edit_text='Selected source brush changed; select it again'
                return
            # Keep full source indices and full geometry in the edit plan, but
            # never resolve a shared vertex/edge onto a neighbouring brush.
            pick_parts=[(sides,convex and i==source_index,raw) for i,(sides,convex,raw) in enumerate(parts)]
        n = Vector(normal).normalized()
        d = (Vector(loc) * upm).dot(n)
        if blockcut.source(obj) is not None and self.tool not in ('HOLLOW', 'DUP', 'CUT') and find_piece(pick_parts, n, d, Vector(loc)*upm) is None:
            self.edit_text = 'Cut-created face: edit its cutter (tap Ctrl), or Apply Cutters first'
            return
        hot = {"obj": obj, "loc": Vector(loc), "n": n, "d": d, "parts": parts, "recs": recs}
        me = obj.evaluated_get(dg).data
        pts = [matrix @ me.vertices[i].co for i in me.polygons[index].vertices] if 0 <= index < len(me.polygons) else []
        tool = self.tool
        if tool == "MOVE" and self.sub == "SIDE":
            found = find_piece(pick_parts, n, d, Vector(loc)*upm)
            if found is None: return
            hot['index'] = found[0]
            mine = [raw for i,(sides, convex, raw) in enumerate(parts)
                    if convex and any(_match(s,n,d) for s in sides)
                    and (not getattr(self,'workspace_edit','') or self.coplanar or i==found[0])]
            lines = edges(mine, upm, lambda s: _match(s, n, d))
            if not lines:
                return
        elif tool in ("HOLLOW", "DUP"):
            if tool in ('DUP','HOLLOW') and getattr(self, 'workspace_scope', ''):
                found = find_piece(pick_parts, n, d, Vector(loc) * upm)
                if found is None: return
                hot['index']=found[0]
                hot['dup_parts'] = [parts[found[0]][2]]
                lines = edges(hot['dup_parts'], upm)
            else:
                lines = edges([raw for _s, _c, raw in parts], upm)
        elif tool == "CUT":
            found = find_piece(pick_parts, n, d, Vector(loc)*upm)
            brush_index = found[0] if found is not None else next((i for i,(sides,convex,_raw) in enumerate(pick_parts)
                if convex and _inside(sides,Vector(loc)*upm)),None)
            if brush_index is None:
                self.edit_text='No editable source brush at this point'
                return
            hot['index']=brush_index
            a, b = self._face_frame(context, event, obj, index, normal, loc, snap)
            self.marker = (self.u * a + self.v * b + self.n * self.d0) / upm
            hot["a"], hot["b"] = a, b
            lines = []
        elif tool == "MOVE" and self.sub == "BRUSH":
            found = find_piece(pick_parts, n, d, Vector(loc) * upm)
            if found is None:
                return
            hot["index"] = found[0]
            hot["a"], hot["b"] = self._face_frame(context, event, obj, index, normal, loc, snap)
            lines = edges([parts[found[0]][2]], upm)
        elif tool in ("EXTRUDE", "INSET"):
            found = find_piece(pick_parts, n, d, Vector(loc) * upm)
            if found is None:
                return
            hot["found"] = found
            lines = [tuple(Vector(q) / upm) for i in range(len(found[2]))
                     for q in (found[2][i], found[2][(i + 1) % len(found[2])])]
        else:                                              # (an edge or a corner of the face, the nearest the mouse)
            edge, corner = self._near(event, pts, loc)
            saved = getattr(self, 'workspace_points', None) if forced else None
            if saved and len(saved) == 1: corner = (0, Vector(saved[0]))
            elif saved and len(saved) == 2: edge = (0, Vector(saved[0]), Vector(saved[1]))
            if tool == "MOVE" and self.sub == "CORNER":
                if corner is None or corner[0] > SNAP_PIXELS * 3:
                    self.edit_text = "nearer a corner"
                    return
                at = corner[1] * upm
                found = find_piece(pick_parts, n, d, at)
                if found is None:
                    return
                hot["index"], hot["points"] = found[0], [at]
                hot["loc"] = at/upm
                r = 5.0 / upm
                c = corner[1]
                lines = [tuple(c + self.u * r), tuple(c - self.u * r), tuple(c + self.v * r), tuple(c - self.v * r)]
            else:
                if edge is None or edge[0] > SNAP_PIXELS * 3:
                    self.edit_text = "nearer an edge"
                    return
                e0, e1 = edge[1] * upm, edge[2] * upm
                found = find_edge(pick_parts, n, d, e0, e1)
                if found is None:
                    self.edit_text = "that edge cannot be " + ("bevelled" if tool == "BEVEL" else "moved")
                    return
                hot["edge"], hot["found"] = (e0, e1), found
                hot["index"], hot["points"] = found[0], [e0, e1]
                lines = [tuple(edge[1]), tuple(edge[2])]
            if tool == "MOVE":                             # (it will move on this face's grid)
                a, b = self._face_frame(context, event, obj, index, normal, loc, snap)
                if self.sub == "CORNER":                   # (a corner goes to the grid point under the mouse)
                    g = hot["points"][0]
                    a, b = g.dot(self.u), g.dot(self.v)
                    c, r = g / upm, 5.0 / upm
                    lines = [tuple(c + self.u * r), tuple(c - self.u * r), tuple(c + self.v * r), tuple(c - self.v * r)]
                elif self.sub == "EDGE":
                    e0,e1=hot['points'];edge=e1-e0
                    at=Vector(loc)*upm
                    anchor=e0+edge*max(0,min(1,(at-e0).dot(edge)/max(edge.length_squared,1e-12)))
                    hot['loc']=anchor/upm
                    a,b=anchor.dot(self.u),anchor.dot(self.v)
                hot["a"], hot["b"] = a, b
        hot["lines"] = lines
        self.hot = hot
        self.edit_lines = lines

    def _edit_begin(self, context) -> None:
        from .drawbrush import frame_for
        self.ed = self.hot
        self.plan = None
        self.stage = "EDIT"
        self.hold_px = self.mouse_px
        self.amount = 0.0
        self.copies = 0
        tool, ed = self.tool, self.ed
        if tool in ("EXTRUDE", "INSET") or (tool == "MOVE" and self.sub == "SIDE"):
            self.n, self.u, self.v = frame_for(ed["n"])
            self.n, self.d0 = ed["n"], ed["d"]
        elif tool in ("CUT", "MOVE"):
            self.base = (self.u.copy(), self.v.copy(), self.ou, self.ov)
            self.pa, self.pb = ed["a"], ed["b"]
        elif tool == "DUP":                                # (on the picked face's grid, else level on the world's)
            if self.plane is not None:
                pl = self.plane
                self.n, self.u, self.v = pl["n"].copy(), pl["u"].copy(), pl["v"].copy()
            else:
                self.n, self.u, self.v = Vector((0, 0, 1)), Vector((1, 0, 0)), Vector((0, 1, 0))
            self.ou = self.ov = 0.0
            self.p0 = ed["loc"]
            g = ed["loc"] * self.upm
            self.d0 = g.dot(self.n)
            self.pa, self.pb = g.dot(self.u), g.dot(self.v)

    def _axis_delta(self, context, event, snap):
        from .blocktransform import AXES, constrain_vector
        from .drawbrush import _snap
        axis=AXES[self.constraint_axis]
        plane=getattr(self,'constraint_plane',False)
        if getattr(self,'constraint_value',''):
            try: value=float(self.constraint_value)
            except ValueError: return None
            if not math.isfinite(value) or abs(value)>1e6:return None
            return constrain_vector(Vector((value,value,value)),self.constraint_axis,plane)
        anchor=self.ed['loc']
        if getattr(event,"ctrl",False):
            target=self._foot_from(context,event,False)
            if target is not None:
                self.level_from=target[2]
                return constrain_vector((target[2]-anchor)*self.upm,self.constraint_axis,plane)
        origin,ray=self._ray(context,event)
        if plane:
            from mathutils.geometry import intersect_line_plane
            if abs(ray.normalized().dot(axis))<.003:return None
            point=intersect_line_plane(origin,origin+ray,anchor,axis)
            if point is None:return None
            delta=constrain_vector((point-anchor)*self.upm,self.constraint_axis,True)
            return Vector(tuple(_snap(value,self.grid,snap) for value in delta))
        w=origin-anchor; dot=ray.dot(axis); den=1-dot*dot
        if abs(den)<.003: return None
        amount=(axis.dot(w)-dot*ray.dot(w))/den*self.upm
        return axis*_snap(amount,self.grid,snap)

    def _out(self, context, event, snap: bool) -> None:
        """self.amount: how far out along the side's normal the mouse is (in when negative), on the grid."""
        from .drawbrush import MAX_HEIGHT, _snap
        ed, upm = self.ed, self.upm
        n, d = ed["n"], ed["d"]
        origin, direction = self._ray(context, event)
        w = origin - ed["loc"]
        b, dd, e = direction.dot(n), direction.dot(w), n.dot(w)
        den = 1.0 - b * b
        got = self._height_from(context, event) if event.ctrl else None
        if got is not None:
            self.amount, self.level_from = got
        elif abs(den) > 0.003:
            raw = (e - b * dd) / den * upm
            square = max(abs(c) for c in n) > 0.9999          # (square to the world: onto the world's grid)
            self.amount = (_snap(d + raw, self.grid, snap) - d) if square else _snap(raw, self.grid, snap)
            self.amount = max(-MAX_HEIGHT, min(MAX_HEIGHT, round(self.amount, 4)))

    def _across(self, context, event, snap: bool, relative: bool):
        """Where the mouse is on the face's grid, from where the change started: (the way there (game units,
        world), da, db). relative: the distance is on the grid, not the place."""
        from .drawbrush import _snap
        if getattr(self,'constraint_axis',None):
            delta=self._axis_delta(context,event,snap)
            if delta is None: return Vector((0,0,0)),0,0
            if self.tool=='CUT' and abs(delta.dot(self.n))>1e-4: return Vector((0,0,0)),0,0
            return delta,delta.dot(self.u),delta.dot(self.v)
        p = self._to_plane(context, event)
        got = self._foot_from(context, event, snap) if event.ctrl else None
        qa, qb = self.pa, self.pb
        if got is not None:
            qa, qb, self.level_from = got
            if self.tool in ('MOVE','DUP'):
                target=Vector(self.level_from)*self.upm
                qa,qb=target.dot(self.u),target.dot(self.v)
        elif p is not None:
            g = Vector(p) * self.upm
            if relative:
                qa = self.pa + _snap(g.dot(self.u) - self.pa, self.grid, snap)
                qb = self.pb + _snap(g.dot(self.v) - self.pb, self.grid, snap)
            else:
                qa, qb = self._coords(p, snap)
        da, db = qa - self.pa, qb - self.pb
        return self.u * da + self.v * db, da, db

    def _edit_adjust(self, context, event, snap: bool) -> None:
        from .brushtools import CUTTER_TAG
        from .drawbrush import SNAP_PIXELS, _snap
        ed, upm, tool = self.ed, self.upm, self.tool
        parts = ed["parts"]
        self.plan, self.level_from = None, None
        self.group_plans=None
        lines = list(ed["lines"])
        still = math.hypot(self.mouse_px[0] - self.hold_px[0], self.mouse_px[1] - self.hold_px[1]) < SNAP_PIXELS
        at = view3d_utils.region_2d_to_location_3d(self.region, self.rv3d, self._mouse(event), ed["loc"])
        far = (at - ed["loc"]).length * upm
        if tool == "MOVE" and self.sub == "SIDE":
            if getattr(self,'constraint_axis',None):
                delta=self._axis_delta(context,event,snap)
                self.amount=delta.dot(ed['n']) if delta is not None else 0
            else: self._out(context, event, snap)
            if abs(self.amount) > 1e-6:
                self.plan = plan_move(parts, ed["n"], ed["d"], self.amount,
                    None if not getattr(self,"workspace_edit","") or self.coplanar else [ed["index"]])
            self.edit_text = f"{self.amount:+g}" + ("" if self.plan is not None or abs(self.amount) < 1e-6
                                                    else "  (too far)")
        elif tool == "MOVE" and self.sub == "BRUSH":
            self.u, self.v, self.ou, self.ov = self.base[0].copy(), self.base[1].copy(), self.base[2], self.base[3]
            way, da, db = self._across(context, event, snap, relative=False)
            if way.length > 1e-6:
                self.plan = plan_shift(parts, ed["index"], way)
            self.edit_text = f"{da:+g}, {db:+g}"
        elif tool == "MOVE":
            self.u, self.v, self.ou, self.ov = self.base[0].copy(), self.base[1].copy(), self.base[2], self.base[3]
            way, da, db = self._across(context, event, snap, relative=False)
            stopped = False
            if way.length > 1e-6:
                self.plan = plan_points(parts, ed["index"], [(q, q + way) for q in ed["points"]])
                if self.plan is not None:
                    self.good = (self.plan, da, db)
                elif self.good is not None and not getattr(self,"constraint_value",""):            # (it would not be convex there: it stays where it last was)
                    self.plan, da, db = self.good
                    stopped = True
            else:
                self.good = None
            self.edit_text = f"{da:+g}, {db:+g}" + ("  (as far as it stays convex)" if stopped else
                                                    "" if self.plan is not None or way.length < 1e-6
                                                    else "  (the brush would not be convex)")
        elif tool == "EXTRUDE":
            offset=None
            if getattr(self,'constraint_axis',None):
                offset=self._axis_delta(context,event,snap)
                self.amount=offset.dot(ed['n']) if offset is not None else 0
            else: self._out(context, event, snap)
            i, side, face = ed["found"]
            self.plan = plan_extrude(parts, face, ed["n"], ed["d"], self.amount, CUTTER_TAG + 1, offset)
            self.edit_text = f"{self.amount:g}" if self.amount > 0 else "pull it outwards"
        elif tool == "CUT":
            self.u, self.v, self.ou, self.ov = self.base[0].copy(), self.base[1].copy(), self.base[2], self.base[3]
            way, _da, _db = self._across(context, event, snap, relative=False)
            first = self.u * self.pa + self.v * self.pb + self.n * self.d0
            lines = [tuple(first / upm), tuple((first + way) / upm)]
            self.amount = way.length
            if way.length > 1e-6:
                m = self.n.cross(way).normalized()
                indices=None if getattr(self,'cut_all',False) else [ed['index']]
                self.plan = plan_cut(parts, (tuple(m), m.dot(first), CUTTER_TAG), indices)
            self.edit_text = f"{way.length:g}" if way.length > 1e-6 else ""
        elif tool == "DUP":
            way, da, db = self._across(context, event, snap, relative=True)
            self.shift = way
            self.amount = way.length
            count = self.copies + 1
            offsets = [way * (k / count) for k in range(1, count + 1)]
            self.plan = offsets if way.length > 1e-6 else None
            raws = ed.get('dup_parts', [raw for _s, _c, raw in parts])
            if getattr(self,'workspace_group',None):
                chosen={(item['obj'].name,item['index']):item['parts'][item['index']][2] for item in self.workspace_group}
                raws=list(chosen.values())
                self.group_plans=plan_selection_duplicate(self.workspace_group,offsets) if self.plan else None
            lines = [q for off in offsets for q in edges(raws, upm, None, off)] if self.plan else lines
            self.edit_text = f"{da:+g}, {db:+g}" + (f"   {self.copies} in between" if self.copies else "   wheel: more")
        elif tool == "INSET":
            typed = getattr(self, 'constraint_value', '')
            try: self.amount = float(typed) if typed else round(_snap(far, self.grid, snap), 4)
            except ValueError: self.amount = 0
            self.plan = plan_inset(parts, ed['found'], ed['n'], self.amount, CUTTER_TAG + 1)
            self.edit_text = f"border {self.amount:g}" + ("" if self.plan is not None else " (choose a positive width that leaves a center)")
        elif tool == "HOLLOW":
            self.amount = max(1.0, _snap(far, self.grid, snap)) if not still else float(self.sz.wall_thickness)
            indices=[ed['index']] if getattr(self,'workspace_edit','') and 'index' in ed else None
            self.plan=plan_hollow(parts,self.amount,indices)
            self.edit_text = f"walls {self.amount:g}" + ("" if self.plan is not None else "  (too thin for that)")
        else:
            self.amount = round(_snap(far, self.grid, snap), 4)
            i, s1, s2 = ed["found"]
            group = getattr(self, 'workspace_group', None)
            if group:
                self.actual_segments = selection_bevel_segments(group, self.amount, self.bevel_segments)
                self.group_plans = plan_selection_bevel(group, self.amount, self.actual_segments)
                self.plan = ([], []) if self.group_plans else None
                lines = [point for item in group for point in item['lines']]
            else:
                self.plan = plan_bevel(parts, i, s1, s2, ed["edge"][0], self.amount, CUTTER_TAG + 1, self.bevel_segments)
                self.actual_segments=min(self.bevel_segments,bevel_segment_limit(s1,s2,self.amount))
            self.edit_text = f"{self.amount:g} | {self.actual_segments} segments" + ("" if self.plan is not None or self.amount <= 0 else "  (too far for the selected edges)")
            if self.group_plans:
                self.edit_lines=[v for _obj,raws,_recs,_parts in self.group_plans for v in edges(raws,upm)]
                return
        if tool in ('EXTRUDE','HOLLOW') and getattr(self,'workspace_group',None):
            self.group_plans=(plan_selection_extrude(self.workspace_group,self.amount,offset)
                if tool=='EXTRUDE' else plan_selection_hollow(self.workspace_group,self.amount))
            self.plan=([],[]) if self.group_plans else None
            if self.group_plans:
                self.edit_lines=[v for _obj,raws,_recs,_parts in self.group_plans for v in edges(raws,upm)]
                return
            self.edit_text+=' (not valid for every selected component)'
        if tool=='MOVE' and getattr(self,'workspace_group',None):
            delta=(self._axis_delta(context,event,snap) if getattr(self,'constraint_axis',None) else ed['n']*self.amount) if self.sub=='SIDE' else way
            if delta is None:delta=Vector((0,0,0))
            if delta.length>1e-6:
                self.group_plans=plan_selection_move(self.workspace_group,self.sub,delta,self.coplanar)
                self.plan=([],[]) if self.group_plans else None
                if self.group_plans:
                    self.selection_delta=delta.copy()
                    self.edit_lines=[v for _obj,raws,_recs,_parts in self.group_plans for v in edges(raws,upm)]
                    return
            else:self.plan=None
        if self.plan is not None and tool != "DUP":
            only = (lambda s: s[2] == CUTTER_TAG) if tool == "CUT" else None
            lines = (lines if tool == "CUT" else []) + edges(self.plan[1], upm, only)
        self.edit_lines = lines

    def _edit_apply(self, context) -> None:
        from . import blockcut
        from .brushtools import CUTTER_TAG
        from . import blockselection_result, blockworkspace
        workspace = blockworkspace.active if getattr(self,'workspace_edit','') else None
        descriptors = blockselection_result.describe(self) if workspace is not None else []
        ed, tool = self.ed, self.tool
        recs = dict(ed["recs"])
        if tool in ("BEVEL", "EXTRUDE", "INSET"):          # (the new faces look like the side they came from)
            recs[CUTTER_TAG + 1] = recs.get(ed["found"][1][2], recs[CUTTER_TAG])
        made = []
        try:
            if tool in ('MOVE','DUP','EXTRUDE','HOLLOW','BEVEL') and getattr(self,'group_plans',None):
                from .blocktransaction import GeometryTransaction
                watched=[obj for obj in context.view_layer.objects if obj is not None and
                    (blockgrid.is_blockout(obj) or blockgrid.is_cutter(obj))]
                with GeometryTransaction(watched):
                    for obj,raws,records,original in self.group_plans:
                        write(obj,raws,records,self.upm)
            elif tool == 'DUP' and getattr(self, 'workspace_scope', ''):
                from ..core.csg import Piece
                pieces = [raw for _s, _c, raw in ed['parts']]
                for off in self.plan:
                    for raw in ed.get('dup_parts', pieces[:]):
                        sides = [(n, d + Vector(n).dot(Vector(off)), tag) for n, d, tag in raw.sides]
                        faces = [[tuple(Vector(v) + Vector(off)) for v in face] for face in raw.faces]
                        pieces.append(Piece(sides, faces))
                write(ed['obj'], pieces, recs, self.upm)
            elif tool == "DUP":
                made = duplicate(ed["obj"], self.plan, self.upm)
                if blockgrid.is_cutter(ed["obj"]):         # (more cutters: what they reach is cut)
                    context.view_layer.update()
                    blockcut.recut(context, self.upm, boxes=[blockcut.box(o) for o in made])
                else:                                      # (the copies are cut by what reaches them where they are)
                    blockcut.recut(context, self.upm, objs=made)
                for o in context.selected_objects:
                    o.select_set(False)
                for o in made:
                    o.select_set(True)
                context.view_layer.objects.active = made[-1]
                self.report({"INFO"}, f"{len(made)} cop{'ies' if len(made) != 1 else 'y'} of {ed['obj'].name}")
            else:
                write(ed["obj"], self.plan[0], recs, self.upm)
                self.report({"INFO"}, f"{NAMES[tool]}: {ed['obj'].name}")
        except ValueError as ex:
            if tool == 'DUP':
                for o in made:
                    me = o.data; bpy.data.objects.remove(o, do_unlink=True)
                    if me.users == 0: bpy.data.meshes.remove(me)
            self.report({'ERROR'}, str(ex))
            if getattr(self,'workspace_edit',''):self.workspace_complete=True
            self._start_over()
            return
        except ReferenceError:                             # (the object went meanwhile)
            if getattr(self,'workspace_edit',''):self.workspace_complete=True
            self._start_over()
            return
        if workspace is not None:
            workspace.pending_selection = blockselection_result.package(
                blockselection_result.resolve(descriptors,context,workspace.accepts),context)
        self.made += 1
        if getattr(self, 'workspace_edit', ''): self.workspace_complete = True
        try:
            bpy.ops.ed.undo_push(message=NAMES[tool])
        except RuntimeError:
            pass
        self._start_over()                                 # (the tool stays on for the next change: Esc leaves it)
