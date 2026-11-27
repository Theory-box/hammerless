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
        full = 128 * 8 * 128
        arch = vol("ARCH", 128, 8, 128)                       # (less than a door's, more than a square opening's)
        self.assertLess(arch, full)
        self.assertGreater(arch, full - s.door_width * s.door_height * 8)
        room = vol("ROOM", 256, 192, 128)
        outer = 256 * 192 * (128 + 2 * s.floor_thickness)
        self.assertAlmostEqual(room, outer - (256 - 16) * (192 - 16) * 128)

    def test_piece_counts(self):
        self.assertEqual(len(bs.build("DOORWAY", 128, 8, 128)), 3)
        self.assertEqual(len(bs.build("DOORWAY", 128, 8, 104)), 2)          # (no lintel: the door is the wall's height)
        self.assertEqual(len(bs.build("WINDOW", 128, 8, 128)), 4)
        self.assertEqual(len(bs.build("ARCH", 128, 8, 128)), 2 + 8)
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

    def test_arch_with_odd_sizes_keeps_its_strips_in_order(self):
        for door, length, seg in ((56.7, 128, 32), (56.7, 57.9, 32), (3.3, 9.1, 8), (200.5, 128.25, 5), (7, 9, 32)):
            s = bs.Sizes(door_width=door, arch_segments=seg)
            pieces = bs.build("ARCH", length, 8, 160, s)
            strips = [p for p in pieces if p.axis == 1]
            for p in strips:
                self.assertTrue(convex(p.poly), (door, length, seg, p.poly))
                xs = [q[0] for q in p.poly]
                self.assertGreater(max(xs) - min(xs), 1e-6)
            spans = sorted((min(q[0] for q in p.poly), max(q[0] for q in p.poly)) for p in strips)
            for (a0, a1), (b0, b1) in zip(spans, spans[1:]):
                self.assertLessEqual(a1, b0 + 1e-9, (door, length, seg, "strips overlap"))
            boxes = [p for p in pieces if p.axis == 2]
            if len(boxes) == 2 and strips:
                left = max(q[0] for q in boxes[0].poly)
                right = min(q[0] for q in boxes[1].poly)
                lo, hi = sorted((left, right))
                self.assertGreaterEqual(spans[0][0], lo - 1e-9)
                self.assertLessEqual(spans[-1][1], hi + 1e-9)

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


if __name__ == "__main__":
    unittest.main()
