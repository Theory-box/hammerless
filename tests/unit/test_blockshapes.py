"""Blockout shapes: every piece convex, the pieces apart from each other, the sizes right."""
import itertools
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from hammerless.core import blockshapes as bs


def convex(poly) -> bool:
    signs = set()
    n = len(poly)
    for i in range(n):
        a, b, c = poly[i], poly[(i + 1) % n], poly[(i + 2) % n]
        cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
        if abs(cross) > 1e-9:
            signs.add(cross > 0)
    return len(signs) == 1


def inside(planes, p, slack=-1e-6) -> bool:
    return all(n[0] * p[0] + n[1] * p[1] + n[2] * p[2] <= d + slack for n, d in planes)


class Shapes(unittest.TestCase):
    def test_every_piece_is_convex_and_in_its_box(self):
        s = bs.Sizes()
        for key, _name, _d in bs.SHAPES:
            for L, W, H in ((128, 64, 128), (256, 8, 160), (64, 64, 16), (40, 24, 200), (3, 3, 3)):
                pieces = bs.build(key, L, W, H, s)
                self.assertTrue(pieces, (key, L, W, H))
                for p in pieces:
                    self.assertTrue(convex(p.poly), (key, L, W, H, p.poly))
                    self.assertGreater(p.volume(), 0)
                    pl = bs.planes(p.points(), p.faces())
                    self.assertEqual(len(pl), len(p.poly) + 2)
                    for q in p.points():                       # (its own corners are on or inside its planes)
                        self.assertTrue(inside(pl, q, slack=1e-6))
                    for q in p.points():
                        self.assertTrue(-1e-6 <= q[0] <= L + 1e-6 and -1e-6 <= q[1] <= W + 1e-6, (key, q))

    def test_pieces_do_not_overlap(self):
        for key, _name, _d in bs.SHAPES:
            pieces = bs.build(key, 192, 96, 128)
            for a, b in itertools.combinations(pieces, 2):
                pa = bs.planes(a.points(), a.faces())
                pb = bs.planes(b.points(), b.faces())
                ca = [sum(q[i] for q in a.points()) / len(a.points()) for i in range(3)]
                cb = [sum(q[i] for q in b.points()) / len(b.points()) for i in range(3)]
                self.assertFalse(inside(pb, ca), (key, "a piece's middle is inside another"))
                self.assertFalse(inside(pa, cb), (key, "a piece's middle is inside another"))

    def test_volumes(self):
        s = bs.Sizes()
        vol = lambda key, *size: sum(p.volume() for p in bs.build(key, *size, s))
        self.assertAlmostEqual(vol("BLOCK", 128, 64, 32), 128 * 64 * 32)
        self.assertAlmostEqual(vol("FLOOR", 128, 64, 0), 128 * 64 * s.floor_thickness)
        self.assertAlmostEqual(vol("DOORWAY", 128, 8, 128), 128 * 8 * 128 - s.door_width * s.door_height * 8)
        self.assertAlmostEqual(vol("WINDOW", 128, 8, 128), 128 * 8 * 128 - s.window_width * s.window_height * 8)
        self.assertAlmostEqual(vol("RAMP", 128, 64, 64), 128 * 64 * 64 / 2)
        self.assertAlmostEqual(vol("STAIRS", 128, 64, 64), 128 * 64 * 64 * (8 + 1) / (2 * 8))     # 8 steps of 8
        full = 128 * 8 * 64
        arch = vol("ARCH", 128, 8, 64)                        # (the box less a half ellipse: what is left round it)
        self.assertGreater(arch, full * (1 - math.pi / 4))
        self.assertLess(arch, full * 0.3)
        room = vol("ROOM", 256, 192, 128)
        outer = 256 * 192 * (128 + 2 * s.floor_thickness)
        self.assertAlmostEqual(room, outer - (256 - 16) * (192 - 16) * 128)

    def test_piece_counts(self):
        self.assertEqual(len(bs.build("DOORWAY", 128, 8, 128)), 3)
        self.assertEqual(len(bs.build("DOORWAY", 128, 8, 104)), 2)          # (no lintel: the door is the wall's height)
        self.assertEqual(len(bs.build("WINDOW", 128, 8, 128)), 4)
        self.assertEqual(len(bs.build("ARCH", 128, 8, 64)), 8)              # (a strip per segment, no wall)
        self.assertEqual(len(bs.build("RAMP", 128, 64, 64)), 1)
        self.assertEqual(len(bs.build("CYLINDER", 64, 64, 128)), 1)
        self.assertEqual(len(bs.build("ROOM", 256, 192, 128)), 6)
        self.assertEqual(len(bs.build("DOORWAY", 40, 8, 128)), 3)           # (a narrower door in a short wall)
        self.assertEqual(len(bs.build("DOORWAY", 2, 8, 128)), 1)            # (no room for one: a plain wall)

    def test_stairs_follow_the_player(self):
        s = bs.Sizes()
        self.assertEqual(bs.step_count(64, 8, 18), 8)
        self.assertEqual(bs.step_count(60, 8, 18), 8)                       # (7.5 each: under the rise asked for)
        self.assertEqual(bs.step_count(64, 30, 18), 4)                      # (never over what the player walks up)
        for H in (16, 60, 64, 100, 200):
            steps = bs.build("STAIRS", 256, 64, H, s)
            tops = sorted(p.hi for p in steps)
            rises = [tops[0]] + [b - a for a, b in zip(tops, tops[1:])]
            self.assertTrue(all(r <= s.step_height + 1e-6 for r in rises), (H, rises))
            self.assertAlmostEqual(tops[-1], H)
            edges = sorted({q[0] for p in steps for q in p.points()})
            self.assertTrue(all(abs(e - round(e)) < 1e-9 for e in edges), "treads on whole units")

    def test_arch_is_the_top_of_an_opening(self):
        """Strips from end to end of what was drawn, in order, each up to the top; the opening stands on the bottom
        corners and reaches the top less Arch Crown."""
        for length, height, seg, crown in ((128, 64, 8, 0), (56, 28, 8, 0), (57.5, 40.25, 32, 0), (9.1, 3.3, 5, 0),
                                           (128, 64, 8, 16), (200, 30, 7, 100), (3, 200, 32, 0), (64, 64, 2, 0)):
            s = bs.Sizes(arch_segments=seg, arch_crown=crown)
            pieces = bs.build("ARCH", length, 8, height, s)
            what = (length, height, seg, crown)
            self.assertTrue(pieces, what)
            for p in pieces:
                self.assertEqual(p.axis, 1, what)
                self.assertTrue(convex(p.poly), (what, p.poly))
                self.assertAlmostEqual(max(q[1] for q in p.poly), height, msg=str(what))
                self.assertGreater(max(q[0] for q in p.poly) - min(q[0] for q in p.poly), 1e-6)
            spans = sorted((min(q[0] for q in p.poly), max(q[0] for q in p.poly)) for p in pieces)
            for (a0, a1), (b0, b1) in zip(spans, spans[1:]):
                self.assertLessEqual(a1, b0 + 1e-9, (what, "strips overlap"))
                self.assertAlmostEqual(a1, b0, msg=f"{what}: a gap between strips")
            self.assertAlmostEqual(spans[0][0], 0.0)
            self.assertAlmostEqual(spans[-1][1], length)
            if length >= 2 * seg:      # (narrower than its segments, the first ones have no width and are left out)
                self.assertAlmostEqual(min(q[1] for p in pieces for q in p.poly), 0.0, msg=f"{what}: stands on its corners")
            # how high the opening gets: the lowest solid over the middle
            mid = length / 2
            over = [p for p in pieces if min(q[0] for q in p.poly) <= mid <= max(q[0] for q in p.poly)]
            left = min(min(q[1] for q in p.poly if abs(q[0] - mid) < length / 2) for p in over)
            self.assertLessEqual(left, max(height - crown, 1.0) + 1e-6, what)

    def test_reach(self):
        self.assertEqual(bs.reach(18), "step")
        self.assertEqual(bs.reach(19), "jump")
        self.assertEqual(bs.reach(64), "jump")
        self.assertEqual(bs.reach(-65), "wall")

    def test_mesh_is_one_closed_part_per_piece(self):
        pieces = bs.build("ARCH", 128, 8, 128)
        verts, faces = bs.mesh(pieces)
        self.assertEqual(len(verts), sum(2 * len(p.poly) for p in pieces))
        self.assertEqual(len(faces), sum(len(p.poly) + 2 for p in pieces))
        self.assertTrue(all(0 <= i < len(verts) for f in faces for i in f))


class Polygon(unittest.TestCase):
    def test_convex_rule(self):
        ok = bs.convex_ok
        self.assertTrue(ok([(0, 0), (8, 0)]) and ok([(0, 0), (8, 0), (16, 0)]) and ok([(0, 0), (8, 0), (8, 8), (0, 8)]))
        self.assertTrue(ok([(0, 0), (0, 8), (8, 8)]))                          # (either way round)
        self.assertFalse(ok([(0, 0), (8, 0), (4, 0)]))                         # (doubling back)
        self.assertFalse(ok([(0, 0), (64, 0), (64, 64), (48, 32)]))            # (a dent)
        self.assertFalse(ok([(0, 0), (8, 0), (0, 8), (8, 8)]))                 # (crossing itself)
        self.assertFalse(ok([(0, 0), (8, 0), (8, 8), (8, 0)]))                 # (a point twice)
        star = [(0, 30), (18, -24), (-29, 9), (29, 9), (-18, -24)]
        self.assertFalse(ok(star))                                             # (every turn the same way, still not convex)

    def test_arch_hole_is_one_convex_brush(self):
        pieces = bs.build("ARCHHOLE", 64, 16, 32, bs.Sizes(arch_segments=8))
        self.assertEqual(len(pieces), 1)
        self.assertTrue(bs.can_close(pieces[0].poly))
        self.assertAlmostEqual(max(q[1] for q in pieces[0].poly), 32)

    def test_outline_may_dent_but_not_cross(self):
        ok = bs.simple_ok
        self.assertTrue(ok([(0, 0), (64, 0), (64, 64), (48, 32)]))             # (a dent)
        self.assertFalse(ok([(0, 0), (64, 0), (64, 64), (32, -32)]))           # (across the first line)
        self.assertFalse(ok([(0, 0), (8, 0), (4, 0)]))                         # (doubling back)
        self.assertFalse(ok([(0, 0), (8, 0), (8, 8), (4, 0)]))                 # (onto a line)
        self.assertFalse(bs.can_close([(0, 0), (8, 0), (0, 8), (8, 8)]))       # (the closing line crosses)
        self.assertTrue(bs.can_close([(0, 0), (64, 0), (64, 64), (48, 32)]))

    def test_decompose(self):
        ell = [(0, 0), (128, 0), (128, 64), (64, 64), (64, 128), (0, 128)]
        for pts in (ell, ell[::-1]):
            parts = bs.decompose(pts)
            self.assertEqual(len(parts), 2)
            self.assertTrue(all(bs.convex_ok(q) and bs._area(q) > 0 for q in parts))
            self.assertAlmostEqual(sum(bs._area(q) for q in parts), 128 * 128 - 64 * 64)
        self.assertEqual(len(bs.decompose([(0, 0), (8, 0), (8, 8), (0, 8)])), 1)
        star = [(0, 30), (-7, 10), (-29, 9), (-11, -4), (-18, -24), (0, -12), (18, -24), (11, -4), (29, 9), (7, 10)]
        parts = bs.decompose(star)
        self.assertTrue(parts and all(bs.convex_ok(q) for q in parts))
        self.assertAlmostEqual(sum(bs._area(q) for q in parts), abs(bs._area(star)), places=4)
        corners = {q for q in star}
        self.assertTrue(all(q in corners for part in parts for q in part))     # (no new corners: whole sides meet)

    def test_close_and_tidy(self):
        self.assertFalse(bs.can_close([(0, 0), (8, 0), (16, 0)]))
        self.assertTrue(bs.can_close([(0, 0), (8, 0), (16, 0), (16, 8)]))
        t = bs.tidy([(0, 0), (0, 8), (16, 8), (16, 0), (8, 0)])
        self.assertEqual(sorted(t), [(0, 0), (0, 8), (16, 0), (16, 8)])
        self.assertGreater(bs._area(t), 0)


if __name__ == "__main__":
    unittest.main()
