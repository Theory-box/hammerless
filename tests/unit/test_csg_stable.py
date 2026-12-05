"""Live-cut partition retries keep the same solid and retain real thin features."""
import copy
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from hammerless.core import csg, fastnav


def width(piece):
    vertices = [p for face in piece.faces for p in face]
    return min(max(p[k] for p in vertices)-min(p[k] for p in vertices) for k in range(3))


def floor_and_door():
    # Frozen user-scene dimensions: the door grazes .010742 units of the floor.
    offset = 11/1024
    floor = csg.box((792, -816, 8+offset), (800, -336, 16+offset))
    door = sorted(csg.box((792, -792, 16), (904, -720, 136), 100),
                  key=lambda side: -abs(side[0][2]))
    return floor, door


@unittest.skipUnless(fastnav.available(), 'needs the native library')
class TestStableSubtract(unittest.TestCase):
    def test_nearly_flush_door_keeps_floor_volume_without_thin_partitions(self):
        floor, door = floor_and_door()
        before = copy.deepcopy((floor, door))
        ordinary = csg.subtract(floor, door)
        self.assertEqual(sum(width(p) < 1 for p in ordinary), 2)
        stable = csg.subtract_stable(floor, door)
        self.assertEqual(len(stable), 3)
        self.assertTrue(all(width(p) >= 1 for p in stable))
        self.assertAlmostEqual(sum(p.volume() for p in stable), sum(p.volume() for p in ordinary), places=5)
        self.assertEqual((floor, door), before)
        tags = {side[2] for side in floor+door}
        for i, piece in enumerate(stable):
            self.assertTrue(all(side[2] in tags for side in piece.sides))
            self.assertIsNone(csg.intersect(piece.sides, door))
            for other in stable[:i]:
                self.assertIsNone(csg.intersect(piece.sides, other.sides))

    def test_real_half_unit_fin_is_never_dropped_or_thickened(self):
        whole = csg.box((0, 0, 0), (64, 64, 64))
        cutter = csg.box((.5, -8, -8), (72, 72, 72), 100)
        ordinary = csg.subtract(whole, cutter)
        stable = csg.subtract_stable(whole, cutter)
        self.assertEqual(stable, ordinary)
        self.assertEqual(len(stable), 1)
        self.assertAlmostEqual(width(stable[0]), .5)
        self.assertAlmostEqual(stable[0].volume(), .5*64*64)

    def test_angled_floor_requires_both_lateral_cuts_before_thin_cap(self):
        # Updated user scene: an angled floor grazed by another window. Picking
        # one preferred axis still peels Z before the other lateral direction.
        floor = [((-0.9237421135716325, 0.383015022700433, 0), -959.4301015691317, 7),
                 ((0, 0, -1), -8.0107421875, 9), ((0, -1, 0), 0, 1),
                 ((1, 0, 0), 1296, 2), ((0, 0, 1), 16.0107421875, 3)]
        box = csg.box((1288, 384, 16), (1312, 576, 128.0107421875), 100)
        door = [box[i] for i in (0, 5, 1, 3, 4, 2)]
        axis_first = [csg.subtract(floor, sorted(door, key=lambda s: -abs(s[0][axis])))
                      for axis in range(3)]
        self.assertEqual(min(sum(width(p) < 1 for p in ps) for ps in axis_first), 1)
        stable = csg.subtract_stable(floor, door)
        self.assertEqual(len(stable), 4)
        self.assertFalse(any(width(p) < 1 for p in stable))
        self.assertAlmostEqual(sum(p.volume() for p in stable),
                               sum(p.volume() for p in axis_first[0]), delta=.001)
        for i, piece in enumerate(stable):
            self.assertIsNone(csg.intersect(piece.sides, door))
            for other in stable[:i]:
                self.assertIsNone(csg.intersect(piece.sides, other.sides))

    def test_near_duplicate_cutter_plane_keeps_its_original_appearance_tag(self):
        floor, door = floor_and_door()
        index = next(i for i, side in enumerate(door) if side[0] == (0.0, 1.0, 0.0))
        # The native loader snaps this to the following Y plane, keeping the
        # first tag. Axis sorting raw planes must not reverse that decision.
        door.insert(index, ((1e-6, (1-1e-12)**.5, 0), -720, 777))
        stable = csg.subtract_stable(floor, door)
        self.assertFalse(any(width(p) < 1 for p in stable))
        caps = [tag for p in stable for n, d, tag in p.sides
                if abs(n[1]+1) < 1e-9 and abs(d-720) < 1e-6]
        self.assertTrue(caps)
        self.assertEqual(set(caps), {777})

    def test_healthy_result_does_not_run_any_extra_native_queries(self):
        whole = csg.box((0, 0, 0), (64, 64, 64))
        cutter = csg.box((16, 16, -8), (48, 48, 72), 100)
        with patch.object(csg, '_run', wraps=csg._run) as run:
            stable = csg.subtract_stable(whole, cutter)
        self.assertEqual(len(stable), 4)
        self.assertEqual(run.call_count, 1)

    def test_equal_volume_outside_target_is_not_an_acceptable_repartition(self):
        floor, door = floor_and_door()
        ordinary = csg.subtract(floor, door)
        volume = sum(p.volume() for p in ordinary)
        wrong = csg.intersect(csg.box((900, -816, 8), (908, -336, 8+volume/(8*480))),
                              csg.box((900, -816, 8), (908, -336, 8+volume/(8*480))))
        calls = [False]*6+[True]
        with patch.object(csg, 'subtract', side_effect=lambda *_: ordinary if calls.pop() else [wrong]):
            self.assertEqual(csg.subtract_stable(floor, door), ordinary)

    def test_equal_volume_overlap_and_gap_are_not_an_acceptable_repartition(self):
        floor, door = floor_and_door()
        ordinary = csg.subtract(floor, door)
        volume = sum(p.volume() for p in ordinary)
        z = 8+11/1024
        # Duplicating a lower-floor rectangle conserves the volume numerically
        # but leaves a gap elsewhere: reject it despite having no thin pieces.
        sides = csg.box((792, -816, z), (800, -816+volume/(2*8*(16-z)), 16))
        wrong = csg.intersect(sides, sides)
        calls = [False]*6+[True]
        with patch.object(csg, 'subtract', side_effect=lambda *_: ordinary if calls.pop() else [wrong, wrong]):
            self.assertEqual(csg.subtract_stable(floor, door), ordinary)


if __name__ == '__main__':
    unittest.main()
