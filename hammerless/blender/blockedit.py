"""Blockout: changing shapes already drawn, from inside the blockout tool (drawbrush.py).

    M  move a side      hover a side (all the object's faces in that plane light up), click, move, click
    C  cut              click two points on a face: the object is cut along that line, straight in from the face
    H  hollow           hover a shape (all of it lights up), click, move for the wall thickness, click
    B  bevel            hover an edge, click, move for its size, click (a flat cut across the corner)

The same key again, or a shape's key, goes back to drawing. Everything is on the grid; Shift is off it; Ctrl while
moving a side takes the level of what the mouse is on. Only blockout objects are changed.

All four work on the object's brushes as planes (brushtools.read_brushes), so a brush stays convex whatever is done
to it: a side is moved by moving its plane (the sides next to it keep theirs), a cut is a plane through the line
along the face's normal, a bevel one more plane across the edge, hollow the brush minus itself with every plane
moved in. plan_*() work the result out (for the preview while the mouse moves); write() puts it in the mesh.
"""
from __future__ import annotations

import math

import bpy
from bpy_extras import view3d_utils
from mathutils import Vector

from . import blockgrid

TOOLS = {"M": "MOVE", "C": "CUT", "H": "HOLLOW", "B": "BEVEL"}
NAMES = {"MOVE": "Move a side", "CUT": "Cut", "HOLLOW": "Hollow", "BEVEL": "Bevel"}
EPS = 0.05                    # (game units: planes this near are the same plane)


def _match(side, n, d) -> bool:
    nn, dd = side[0], side[1]
    return nn[0] * n[0] + nn[1] * n[1] + nn[2] * n[2] > 0.9999 and abs(dd - d) < EPS


def _on(side, p) -> bool:
    nn, dd = side[0], side[1]
    return abs(nn[0] * p[0] + nn[1] * p[1] + nn[2] * p[2] - dd) < EPS


def _inside(sides, p) -> bool:
    return all(s[0][0] * p[0] + s[0][1] * p[1] + s[0][2] * p[2] - s[1] <= EPS for s in sides)


def brushes(obj, upm: float):
    """(parts, records) of a blockout object (brushtools.read_brushes), kept until the scene next changes."""
    from .brushtools import CUTTER_TAG, _Side, read_brushes
    got = blockgrid.frames(obj)
    if got is not None and "brushes" in got:
        return got["brushes"]
    recs = {CUTTER_TAG: _Side(obj.active_material, None, False)}
    out = read_brushes(obj, upm, 0, recs)
    if got is not None:
        got["brushes"] = out
    return out


def write(obj, pieces, recs, upm: float) -> None:
    from .brushtools import write_brushes
    if obj.data.users > 1:                             # (linked duplicates: only this one is changed)
        obj.data = obj.data.copy()
    write_brushes(obj, [p for p in pieces if p is not None], recs, upm)
    blockgrid.touch()


def edges(pieces, upm: float, only=None) -> list:
    """The pieces' face outlines as point pairs (Blender units). only(side): which faces."""
    out = []
    for p in pieces:
        for side, f in zip(p.sides, p.faces):
            if only is not None and not only(side):
                continue
            for i in range(len(f)):
                out += [tuple(Vector(f[i]) / upm), tuple(Vector(f[(i + 1) % len(f)]) / upm)]
    return out


# ---------------------------------------------------------------- the results
def plan_move(parts, n, d, amount: float):
    """The side on plane (n, d) moved out by amount (in when negative), in every brush that has it:
    (all pieces, the changed ones), or None when a brush would be pushed away to nothing."""
    from ..core import csg
    out, changed = [], []
    for sides, convex, raw in parts:
        if not convex or not any(_match(s, n, d) for s in sides):
            out.append(raw)
            continue
        new = [(nn, dd + amount if _match((nn, dd), n, d) else dd, t) for nn, dd, t in sides]
        piece = csg.intersect(new, new)
        if piece is None or not any(_match(s, n, d + amount) for s in piece.sides):
            return None
        out.append(piece)
        changed.append(piece)
    return (out, changed) if changed else None


def plan_cut(parts, plane):
    """Every brush the plane passes through, in two: (all pieces, the new ones), or None when it cuts nothing."""
    from ..core import csg
    out, changed = [], []
    for sides, convex, raw in parts:
        if not convex:
            out.append(raw)
            continue
        front, back = csg.clip(sides, plane)
        if front is None or back is None or min(abs(front.volume()), abs(back.volume())) < 1e-3:
            out.append(raw)
            continue
        out += [front, back]
        changed += [front, back]
    return (out, changed) if changed else None


def plan_hollow(parts, thickness: float):
    """Every brush as walls of that thickness round its inside: (all pieces, the new ones), or None when none is
    thick enough for two walls."""
    from ..core import csg
    out, changed = [], []
    for sides, convex, raw in parts:
        if not convex:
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


def plan_bevel(parts, index: int, s1, s2, point, size: float, tag: int):
    """The edge between sides s1 and s2 of brush number index cut off flat, size back from the edge on both:
    (all pieces, [the changed one]), or None."""
    from ..core import csg
    n1, n2 = Vector(s1[0]), Vector(s2[0])
    m = n1 + n2
    across = n2 - n1 * n2.dot(n1)
    if m.length < 1e-6 or across.length < 1e-6 or size <= 0:
        return None
    m.normalize()
    q = Vector(point) - across.normalized() * size      # (on side 1, size in from the edge)
    sides = list(parts[index][0]) + [(tuple(m), m.dot(q), tag)]
    piece = csg.intersect(sides, sides)
    if piece is None or not any(s[2] == tag for s in piece.sides):
        return None
    out = [raw for _s, _c, raw in parts]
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


# ---------------------------------------------------------------- in the tool
class EditTools:
    """The four tools, as part of the blockout tool's modal operator (drawbrush.HL_OT_draw_brush)."""

    def _edit_reset(self) -> None:
        self.ed = None                 # (the change being made: what was clicked)
        self.hot = None                # (what the mouse is on)
        self.plan = None               # (the result as it would be now)
        self.edit_lines = []
        self.edit_text = ""
        self.amount = 0.0

    def _edit_key(self, key: str) -> None:
        tool = TOOLS[key]
        self.tool = "DRAW" if self.tool == tool else tool
        self._start_over()

    def _edit_status(self) -> str:
        name = NAMES[self.tool]
        if self.stage == "HOVER":
            return {"MOVE": f"{name}: click a side of a blockout (every face of it in that plane moves)",
                    "CUT": f"{name}: click where the cut starts on a blockout's face",
                    "HOLLOW": f"{name}: click a blockout",
                    "BEVEL": f"{name}: click an edge of a blockout"}[self.tool]
        ok = "click to apply" if self.plan is not None else "nothing to do there yet"
        return {"MOVE": f"{name} {self.amount:+g}: {ok}   Ctrl: to the level of what the mouse is on",
                "CUT": f"{name}: click where it ends ({ok}); it goes straight in from the face",
                "HOLLOW": f"{name}, walls {self.amount:g} thick: {ok}",
                "BEVEL": f"{name} {self.amount:g}: {ok}"}[self.tool]

    def _edit(self, context, event, click: bool, snap: bool) -> None:
        if self.stage == "HOVER":
            self._edit_hover(context, event, snap)
            if click and self.hot is not None:
                self._edit_begin(context)
        else:
            self._edit_adjust(context, event, snap)
            if click and self.plan is not None:
                self._edit_apply(context)

    def _edit_hover(self, context, event, snap: bool) -> None:
        from .drawbrush import SNAP_PIXELS, frame_for
        self.marker, self.face_box, self.level_from = None, None, None
        self._edit_reset()
        origin, direction = self._ray(context, event)
        dg = context.evaluated_depsgraph_get()
        hit, loc, normal, index, obj, matrix = context.scene.ray_cast(dg, origin, direction)
        if not hit or not blockgrid.is_blockout(obj):
            if hit and obj is not None:
                self.edit_text = "not a blockout object"
            return
        upm = self.upm
        parts, recs = brushes(obj, upm)
        n = Vector(normal).normalized()
        d = (Vector(loc) * upm).dot(n)
        hot = {"obj": obj, "loc": Vector(loc), "n": n, "d": d, "parts": parts, "recs": recs}
        if self.tool == "MOVE":
            mine = [raw for sides, convex, raw in parts if convex and any(_match(s, n, d) for s in sides)]
            lines = edges(mine, upm, lambda s: _match(s, n, d))
            if not lines:
                return
        elif self.tool == "HOLLOW":
            lines = edges([raw for _s, _c, raw in parts], upm)
        elif self.tool == "CUT":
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
            self.marker = (self.u * a + self.v * b + self.n * self.d0) / upm
            hot["a"], hot["b"] = a, b
            lines = []
        else:                                              # (bevel: the edge of the face nearest the mouse)
            me = obj.evaluated_get(dg).data
            if not 0 <= index < len(me.polygons):
                return
            pts = [matrix @ me.vertices[i].co for i in me.polygons[index].vertices]
            mouse = Vector(self._mouse(event))
            best = None
            for i, a in enumerate(pts):
                e = pts[(i + 1) % len(pts)] - a
                if e.length_squared < 1e-12:
                    continue
                q = a + e * max(0.0, min(1.0, (Vector(loc) - a).dot(e) / e.length_squared))
                at = view3d_utils.location_3d_to_region_2d(self.region, self.rv3d, q)
                px = (at - mouse).length if at is not None else 1e9
                if best is None or px < best[0]:
                    best = (px, a, pts[(i + 1) % len(pts)])
            if best is None or best[0] > SNAP_PIXELS * 3:
                self.edit_text = "nearer an edge"
                return
            e0, e1 = best[1] * upm, best[2] * upm
            found = find_edge(parts, n, d, e0, e1)
            if found is None:
                self.edit_text = "that edge cannot be bevelled"
                return
            hot["edge"], hot["found"] = (e0, e1), found
            lines = [tuple(best[1]), tuple(best[2])]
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
        if self.tool == "MOVE":
            self.n, self.u, self.v = frame_for(self.ed["n"])
            self.n, self.d0 = self.ed["n"], self.ed["d"]
        elif self.tool == "CUT":
            self.base = (self.u.copy(), self.v.copy(), self.ou, self.ov)
            self.pa, self.pb = self.ed["a"], self.ed["b"]

    def _edit_adjust(self, context, event, snap: bool) -> None:
        from .brushtools import CUTTER_TAG
        from .drawbrush import MAX_HEIGHT, SNAP_PIXELS, _snap
        ed, upm = self.ed, self.upm
        parts = ed["parts"]
        self.plan, self.level_from = None, None
        lines = list(ed["lines"])
        still = math.hypot(self.mouse_px[0] - self.hold_px[0], self.mouse_px[1] - self.hold_px[1]) < SNAP_PIXELS
        at = view3d_utils.region_2d_to_location_3d(self.region, self.rv3d, self._mouse(event), ed["loc"])
        far = (at - ed["loc"]).length * upm
        if self.tool == "MOVE":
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
                square = max(abs(c) for c in n) > 0.9999      # (square to the world: onto the world's grid)
                self.amount = (_snap(d + raw, self.grid, snap) - d) if square else _snap(raw, self.grid, snap)
                self.amount = max(-MAX_HEIGHT, min(MAX_HEIGHT, round(self.amount, 4)))
            if abs(self.amount) > 1e-6:
                self.plan = plan_move(parts, n, d, self.amount)
            self.edit_text = f"{self.amount:+g}" + ("" if self.plan is not None or abs(self.amount) < 1e-6
                                                    else "  (too far)")
        elif self.tool == "CUT":
            self.u, self.v, self.ou, self.ov = self.base[0].copy(), self.base[1].copy(), self.base[2], self.base[3]
            p = self._to_plane(context, event)
            got = self._foot_from(context, event, snap) if event.ctrl else None
            qa, qb = self.pa, self.pb
            if got is not None:
                qa, qb, self.level_from = got
            elif p is not None:
                qa, qb = self._coords(p, snap)
            base = self.n * self.d0
            first = self.u * self.pa + self.v * self.pb + base
            way = self.u * (qa - self.pa) + self.v * (qb - self.pb)
            lines = [tuple(first / upm), tuple((first + way) / upm)]
            self.amount = way.length
            if way.length > 1e-6:
                m = self.n.cross(way).normalized()
                self.plan = plan_cut(parts, (tuple(m), m.dot(first), CUTTER_TAG))
            self.edit_text = f"{way.length:g}" if way.length > 1e-6 else ""
        elif self.tool == "HOLLOW":
            self.amount = max(1.0, _snap(far, self.grid, snap)) if not still else float(self.sz.wall_thickness)
            self.plan = plan_hollow(parts, self.amount)
            self.edit_text = f"walls {self.amount:g}" + ("" if self.plan is not None else "  (too thin for that)")
        else:
            self.amount = round(_snap(far, self.grid, snap), 4)
            i, s1, s2 = ed["found"]
            self.plan = plan_bevel(parts, i, s1, s2, ed["edge"][0], self.amount, CUTTER_TAG + 1)
            self.edit_text = f"{self.amount:g}" + ("" if self.plan is not None or self.amount <= 0 else "  (too far)")
        if self.plan is not None:
            only = (lambda s: s[2] == CUTTER_TAG) if self.tool == "CUT" else None
            lines = (lines if self.tool == "CUT" else []) + edges(self.plan[1], upm, only)
        self.edit_lines = lines

    def _edit_apply(self, context) -> None:
        from .brushtools import CUTTER_TAG
        ed = self.ed
        recs = dict(ed["recs"])
        if self.tool == "BEVEL":                           # (the new face looks like the side it was cut from)
            recs[CUTTER_TAG + 1] = recs.get(ed["found"][1][2], recs[CUTTER_TAG])
        try:
            write(ed["obj"], self.plan[0], recs, self.upm)
        except ReferenceError:                             # (the object went meanwhile)
            self._start_over()
            return
        self.made += 1
        self.report({"INFO"}, f"{NAMES[self.tool]}: {ed['obj'].name}")
        try:
            bpy.ops.ed.undo_push(message=NAMES[self.tool])
        except RuntimeError:
            pass
        self._start_over()
