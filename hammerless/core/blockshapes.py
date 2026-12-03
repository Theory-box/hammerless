"""Blockout shapes as convex brushes (no Blender here).

A shape is built in its own box: l along its length (the way stairs climb, a wall runs), w across, h up, from
(0, 0, 0) to (length, width, height), in game units. It comes out as a list of Prism: a convex polygon in two of
those axes pushed along the third. Every piece is convex by construction, so each is one Source brush: a wall with
a door is three boxes, stairs a box per step, an arch a strip per segment (the arch is only the round top of an
opening, as long and tall as it is drawn: put it over a doorway of any size). Nothing here is cut or decomposed after
the fact.

    pieces = build("STAIRS", 128, 64, 64, Sizes())
    verts, faces = mesh(pieces)                 # (l, w, h) points, faces as index lists
    for p in pieces: planes(p.points(), p.faces())      # outward planes, for carving
"""
from __future__ import annotations

import math
from dataclasses import dataclass

SHAPES = [
    ("BLOCK", "Block", "A box"),
    ("POLYGON", "Polygon", "Any outline, a click per corner, closed on its first corner. Its lines may not cross; "
                           "an outline with dents becomes as few convex brushes as it takes"),
    ("DOORWAY", "Doorway", "A wall with a door opening (three brushes)"),
    ("WINDOW", "Window", "A wall with a window opening (four brushes)"),
    ("ARCH", "Arch", "The round top of an opening, as long and tall as you draw it, to put over a doorway of any "
                     "size (a brush per arch segment)"),
    ("STAIRS", "Stairs", "Solid stairs climbing the way you drag (a brush per step)"),
    ("RAMP", "Ramp", "A wedge climbing the way you drag (one brush)"),
    ("CYLINDER", "Cylinder", "A pillar (one brush with Cylinder Sides sides)"),
    ("ROOM", "Room", "Floor, four walls and a ceiling around the footprint (six brushes)"),
]
NAMES = {key: name for key, name, _d in SHAPES}
# (not in the tool's list any more, a Block does both; build() still makes them)
NAMES.update({"WALL": "Wall", "FLOOR": "Floor", "ARCHHOLE": "Arch"})
# what the blockout tool draws (its keys 1, 2, 3...) and, in cutter mode, what it cuts: there a doorway and a window
# are holes of the Sizes' door and window, an arch the round hole itself (ARCHHOLE) and not the solid over it
DRAWN = ("BLOCK", "POLYGON", "ARCH", "STAIRS", "RAMP", "CYLINDER", "ROOM")
# (DOORWAY and WINDOW cutters are built, drawbrush._opening, but off the list until where they go is settled)
CUTTERS = ("BLOCK", "POLYGON", "ARCH", "CYLINDER")
# shapes that run along the drag (the rest fill the dragged rectangle)
DIRECTED = ("WALL", "DOORWAY", "WINDOW", "ARCH", "ARCHHOLE", "STAIRS", "RAMP")
# of those, the ones whose width is Wall Thickness (not the rectangle's other side)
WALLS = ("WALL", "DOORWAY", "WINDOW", "ARCH", "ARCHHOLE")
NO_HEIGHT = ("FLOOR",)


@dataclass
class Sizes:
    """What the shapes are sized by (game units). The player's are Left 4 Dead 2's own: the survivor's hull is 32
    wide and 71 tall (55 crouched), walks up steps of 18 and gets onto ledges of 64 (the game's nav constants
    StepHeight and JumpCrouchHeight); the door is the game's interior door model (56 x 104)."""
    wall_thickness: float = 8.0
    floor_thickness: float = 8.0
    door_width: float = 56.0
    door_height: float = 104.0
    window_width: float = 48.0
    window_height: float = 48.0
    window_sill: float = 40.0
    arch_segments: int = 8
    arch_crown: float = 0.0             # (solid left above the top of the arch's opening)
    step_rise: float = 8.0
    cylinder_sides: int = 16
    player_width: float = 32.0
    player_height: float = 71.0
    crouch_height: float = 55.0
    step_height: float = 18.0
    jump_height: float = 64.0


@dataclass
class Prism:
    axis: int            # 0 l, 1 w, 2 h: the axis the polygon is pushed along
    poly: list           # [(x, y)] in the other two axes (in their l, w, h order), convex
    lo: float
    hi: float

    def points(self) -> list:
        """2n points (l, w, h): the polygon at lo, then at hi."""
        others = [k for k in range(3) if k != self.axis]
        out = []
        for level in (self.lo, self.hi):
            for x, y in self.poly:
                p = [0.0, 0.0, 0.0]
                p[self.axis], p[others[0]], p[others[1]] = level, x, y
                out.append(tuple(p))
        return out

    def faces(self) -> list:
        n = len(self.poly)
        return ([list(range(n)), list(range(n, 2 * n))]
                + [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)])

    def volume(self) -> float:
        return abs(_area(self.poly)) * abs(self.hi - self.lo)


def _area(poly) -> float:
    return 0.5 * sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
                     for i in range(len(poly)))


def _clean(poly) -> list:
    """Without repeated points; empty when it has no area."""
    out = []
    for p in poly:
        if not out or max(abs(p[0] - out[-1][0]), abs(p[1] - out[-1][1])) > 1e-6:
            out.append(p)
    if len(out) > 1 and max(abs(out[0][0] - out[-1][0]), abs(out[0][1] - out[-1][1])) <= 1e-6:
        out.pop()
    return out if len(out) >= 3 and abs(_area(out)) > 1e-6 else []


def convex_ok(pts, eps: float = 1e-4) -> bool:
    """Whether these points, in the order drawn and closed back to the first, are still a convex outline: no point
    twice, no doubling back, no corner turning the other way, no line crossing another. Points in a straight line
    are fine (tidy() drops the ones in the middle), and so is an outline with no area yet (two points, or all in a
    line): can_close() says when it is a shape."""
    n = len(pts)
    for i in range(n):
        for j in range(i + 1, n):
            if max(abs(pts[i][0] - pts[j][0]), abs(pts[i][1] - pts[j][1])) <= eps:
                return False
    if n < 3:
        return True
    for i in range(n - 2):                             # (straight on is fine, straight back is not)
        ax, ay = pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]
        bx, by = pts[i + 2][0] - pts[i + 1][0], pts[i + 2][1] - pts[i + 1][1]
        if abs(ax * by - ay * bx) <= eps and ax * bx + ay * by < 0:
            return False
    area = _area(pts)
    way = 0.0 if abs(area) <= eps else (1.0 if area > 0 else -1.0)
    for i in range(n):                                 # (every point on the inner side of every edge, or on it)
        a, b = pts[i], pts[(i + 1) % n]
        ex, ey = b[0] - a[0], b[1] - a[1]
        for q in pts:
            side = ex * (q[1] - a[1]) - ey * (q[0] - a[0])
            if (abs(side) > eps) if way == 0.0 else (way * side < -eps):
                return False
    return True


def _turn(a, b, c) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _meet(a, b, c, d, eps: float) -> bool:
    """Whether the lines a-b and c-d have a point in common (touching counts)."""
    def within(p, q, r) -> bool:                       # (r, in line with p-q, lies on it)
        return (min(p[0], q[0]) - eps <= r[0] <= max(p[0], q[0]) + eps
                and min(p[1], q[1]) - eps <= r[1] <= max(p[1], q[1]) + eps)
    d1, d2, d3, d4 = _turn(c, d, a), _turn(c, d, b), _turn(a, b, c), _turn(a, b, d)
    if ((d1 > eps and d2 < -eps) or (d1 < -eps and d2 > eps)) and ((d3 > eps and d4 < -eps) or (d3 < -eps and d4 > eps)):
        return True
    return ((abs(d1) <= eps and within(c, d, a)) or (abs(d2) <= eps and within(c, d, b))
            or (abs(d3) <= eps and within(a, b, c)) or (abs(d4) <= eps and within(a, b, d)))


def simple_ok(pts, closed: bool = False, eps: float = 1e-4) -> bool:
    """Whether these points, in the order drawn (closed: and back to the first), are an outline that does not
    cross or touch itself: no point twice, no doubling back, no line meeting another. Dents are fine."""
    n = len(pts)
    for i in range(n):
        for j in range(i + 1, n):
            if max(abs(pts[i][0] - pts[j][0]), abs(pts[i][1] - pts[j][1])) <= eps:
                return False
    lines = [(i, i + 1) for i in range(n - 1)] + ([(n - 1, 0)] if closed and n >= 3 else [])
    for x, (i, j) in enumerate(lines):
        for k, m in lines[x + 1:]:
            a, b, c, d = pts[i], pts[j], pts[k], pts[m]
            if j == k or m == i:                       # (one after the other: straight back is the only fault)
                p, q, r = (a, b, d) if j == k else (c, d, b)       # (q the corner they share)
                if abs(_turn(p, q, r)) <= eps and (q[0] - p[0]) * (r[0] - q[0]) + (q[1] - p[1]) * (r[1] - q[1]) < 0:
                    return False
            elif _meet(a, b, c, d, eps):
                return False
    return True


def can_close(pts, eps: float = 1e-4) -> bool:
    """An outline with an area whose lines do not cross: it can be made brushes (decompose())."""
    return len(pts) >= 3 and abs(_area(pts)) > eps and simple_ok(pts, True, eps) and decompose(pts, eps) is not None


def _convex(poly, eps: float) -> bool:
    return all(_turn(poly[i - 1], poly[i], poly[(i + 1) % len(poly)]) >= -eps for i in range(len(poly)))


def decompose(pts, eps: float = 1e-4):
    """A closed outline (its lines not crossing) as convex outlines, as few as merging triangles gives: cut into
    triangles by its ears, then every two with a common side joined while the result stays convex. The pieces meet
    only along whole sides between corners of the outline. None when it cannot be done (no area)."""
    poly = tidy(pts, eps)
    if len(poly) < 3 or abs(_area(poly)) <= eps:
        return None
    if _convex(poly, eps):
        return [poly]
    left = list(range(len(poly)))
    tris = []
    while len(left) > 3:
        for x in range(len(left)):
            i, j, k = left[x - 1], left[x], left[(x + 1) % len(left)]
            a, b, c = poly[i], poly[j], poly[k]
            if _turn(a, b, c) <= eps:
                continue
            if any(m not in (i, j, k) and _turn(a, b, poly[m]) >= -eps and _turn(b, c, poly[m]) >= -eps
                   and _turn(c, a, poly[m]) >= -eps for m in left):
                continue
            tris.append([i, j, k])
            left.pop(x)
            break
        else:
            return None
    tris.append(list(left))
    tris = [t for t in tris if abs(_turn(poly[t[0]], poly[t[1]], poly[t[2]])) > eps]
    merged = True
    while merged:
        merged = False
        for x in range(len(tris)):
            for y in range(x + 1, len(tris)):
                p, q = tris[x], tris[y]
                both = None
                for e in range(len(p)):
                    a, b = p[e], p[(e + 1) % len(p)]
                    if any(q[f] == b and q[(f + 1) % len(q)] == a for f in range(len(q))):
                        both = (a, b)
                        break
                if both is None:
                    continue
                a, b = both
                pa, qa = p.index(b), q.index(a)
                one = p[pa:] + p[:pa]                  # (b ... a)
                two = q[qa:] + q[:qa]                  # (a ... b)
                new = one + two[1:-1]
                if _convex([poly[m] for m in new], eps):
                    tris[x] = new
                    tris.pop(y)
                    merged = True
                    break
            if merged:
                break
    out = [tidy([poly[m] for m in t], eps) for t in tris]
    return [t for t in out if len(t) >= 3 and abs(_area(t)) > eps] or None


def tidy(pts, eps: float = 1e-4) -> list:
    """The outline counter-clockwise, without the points in the middle of a straight run."""
    out = list(pts)
    k = 0
    while len(out) > 3 and k < len(out):
        a, b, c = out[k - 1], out[k], out[(k + 1) % len(out)]
        if abs((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])) <= eps:
            out.pop(k)
            k = 0
        else:
            k += 1
    return out if _area(out) > 0 else out[::-1]


def _box(l0, l1, w0, w1, h0, h1) -> list:
    if l1 - l0 <= 1e-6 or w1 - w0 <= 1e-6 or h1 - h0 <= 1e-6:
        return []
    return [Prism(2, [(l0, w0), (l1, w0), (l1, w1), (l0, w1)], h0, h1)]


def _across(poly_lh, w0, w1) -> list:
    """A polygon in (l, h) pushed across the width."""
    poly = _clean(poly_lh)
    return [Prism(1, poly, w0, w1)] if poly and w1 - w0 > 1e-6 else []


def step_count(height: float, rise: float, step_height: float) -> int:
    """Steps for this height: each as near Step Rise as divides it, never over what the player walks up."""
    rise = max(1.0, min(rise, step_height))
    return max(1, math.ceil(height / rise - 1e-9))


def _opening(length: float, width: float) -> tuple:
    """(l0, l1) of an opening of this width in the middle of a wall, on whole units, a unit of wall left each side
    at least; None when the wall is too short for one."""
    width = min(width, length - 2.0)
    if width < 1.0:
        return None
    l0 = float(round((length - width) / 2.0))
    return l0, l0 + width


def build(shape: str, length: float, width: float, height: float, s: Sizes | None = None) -> list:
    """The shape's convex pieces, in its own box (see the module's notes). Sizes below one unit give nothing."""
    s = s or Sizes()
    L, W, H = float(length), float(width), float(height)
    if shape == "FLOOR":
        return _box(0, L, 0, W, -s.floor_thickness, 0)
    if shape in ("BLOCK", "WALL", "POLYGON"):          # (a polygon here is its box: its corners are the drawing's)
        return _box(0, L, 0, W, 0, H)
    if shape == "ARCHHOLE":
        # what an arch leaves open: the half ellipse standing on the box's bottom corners, reaching its top. Convex,
        # so one brush (its points are not put on whole units: that could dent it)
        n = max(2, int(s.arch_segments))
        pts = [(0.0, 0.0)] + [(L / 2.0 * (1.0 - math.cos(math.pi * k / n)), H * math.sin(math.pi * k / n))
                              for k in range(1, n)] + [(L, 0.0)]
        return _across(pts, 0, W)
    if shape == "ARCH":
        # the top of an opening: the box drawn, less a half ellipse standing on its bottom corners and reaching its
        # top (or Arch Crown below it). A strip over each segment of the curve, from the curve up to the top.
        r_h = H - min(max(0.0, s.arch_crown), max(0.0, H - 1.0))
        n = max(2, int(s.arch_segments))
        pts = []
        for k in range(n + 1):
            a = math.pi * k / n
            x = 0.0 if k == 0 else L if k == n else min(L, max(0.0, float(round(L / 2.0 * (1.0 - math.cos(a))))))
            if pts and x < pts[-1][0]:                  # (whole units, but never back past the point before)
                x = pts[-1][0]
            pts.append((x, 0.0 if k in (0, n) else min(H, r_h * math.sin(a))))
        out = []
        for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
            out += _across([(xa, ya), (xb, yb), (xb, H), (xa, H)], 0, W)
        return out or _box(0, L, 0, W, 0, H)
    if shape in ("DOORWAY", "WINDOW"):
        wide = s.window_width if shape == "WINDOW" else s.door_width
        gap = _opening(L, wide)
        if gap is None:
            return _box(0, L, 0, W, 0, H)
        l0, l1 = gap
        out = _box(0, l0, 0, W, 0, H) + _box(l1, L, 0, W, 0, H)
        if shape == "WINDOW":
            sill = min(s.window_sill, max(0.0, H - 1.0))
            top = min(sill + s.window_height, H)
            return out + _box(l0, l1, 0, W, 0, sill) + _box(l0, l1, 0, W, top, H)
        top = min(s.door_height, H)
        return out + _box(l0, l1, 0, W, top, H)
    if shape == "STAIRS":
        n = step_count(H, s.step_rise, s.step_height)
        n = max(1, min(n, int(L))) if L >= 1 else 1
        out = []
        for i in range(n):
            a = float(round(L * i / n)) if i else 0.0
            b = float(round(L * (i + 1) / n)) if i + 1 < n else L
            out += _box(a, b, 0, W, 0, H * (i + 1) / n)
        return out
    if shape == "RAMP":
        return _across([(0, 0), (L, 0), (L, H)], 0, W)
    if shape == "CYLINDER":
        n = max(3, int(s.cylinder_sides))
        poly = _clean([(L / 2 + L / 2 * math.cos(2 * math.pi * k / n), W / 2 + W / 2 * math.sin(2 * math.pi * k / n))
                       for k in range(n)])
        return [Prism(2, poly, 0, H)] if poly and H > 1e-6 else []
    if shape == "ROOM":
        t = min(s.wall_thickness, L / 2 - 0.5, W / 2 - 0.5)
        f = s.floor_thickness
        if t < 1.0:
            return _box(0, L, 0, W, 0, H)
        return (_box(0, L, 0, W, -f, 0) + _box(0, L, 0, W, H, H + f)
                + _box(0, L, 0, t, 0, H) + _box(0, L, W - t, W, 0, H)
                + _box(0, t, t, W - t, 0, H) + _box(L - t, L, t, W - t, 0, H))
    raise ValueError(f"unknown shape {shape!r}")


def mesh(pieces) -> tuple:
    """(points, faces) of all the pieces together: each piece its own closed part."""
    verts, faces = [], []
    for p in pieces:
        base = len(verts)
        verts += p.points()
        faces += [[base + i for i in f] for f in p.faces()]
    return verts, faces


def planes(points, faces) -> list:
    """A convex piece's faces as outward planes [((nx, ny, nz), d)], inside where n.p <= d."""
    cx = sum(p[0] for p in points) / len(points)
    cy = sum(p[1] for p in points) / len(points)
    cz = sum(p[2] for p in points) / len(points)
    out = []
    for f in faces:
        nx = ny = nz = 0.0
        for i in range(len(f)):                        # (Newell's method: the face's normal, whatever its winding)
            a, b = points[f[i]], points[f[(i + 1) % len(f)]]
            nx += (a[1] - b[1]) * (a[2] + b[2])
            ny += (a[2] - b[2]) * (a[0] + b[0])
            nz += (a[0] - b[0]) * (a[1] + b[1])
        ln = math.sqrt(nx * nx + ny * ny + nz * nz)
        if ln < 1e-9:
            continue
        nx, ny, nz = nx / ln, ny / ln, nz / ln
        d = nx * points[f[0]][0] + ny * points[f[0]][1] + nz * points[f[0]][2]
        if nx * cx + ny * cy + nz * cz > d:            # (facing the middle: turn it round)
            nx, ny, nz, d = -nx, -ny, -nz, -d
        out.append(((nx, ny, nz), d))
    return out


def reach(height: float, s: Sizes | None = None) -> str:
    """What a ledge this high is to the player: 'step' (walked up), 'jump' (jumped onto) or 'wall'."""
    s = s or Sizes()
    h = abs(height)
    return "step" if h <= s.step_height + 1e-6 else "jump" if h <= s.jump_height + 1e-6 else "wall"
