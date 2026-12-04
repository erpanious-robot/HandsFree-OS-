"""从实际启动参数到纯控制映射的方向回归，不调用真实鼠标。"""
import unittest

from handsfree_os.app import parser
from handsfree_os.control import Controller
from handsfree_os.vision import Pose


class DirectionTests(unittest.TestCase):
    def mapped(self, argv, pose):
        args = parser().parse_args(argv)
        controller = Controller()
        controller.calibrate(Pose(0, 0))
        controller.toggle()
        controller.step(Pose(0, 0), .01, 1, (500, 500), (1920, 1080),
                        args.invert_x, args.invert_y)
        return controller.step(pose, .01, 1.1, (500, 500), (1920, 1080),
                               args.invert_x, args.invert_y)

    def test_default_horizontal_inversion_and_unchanged_vertical(self):
        args = parser().parse_args([])
        self.assertTrue(args.invert_x)
        self.assertFalse(args.invert_y)

    def test_default_matches_user_verified_explicit_invert_x(self):
        for pose in (Pose(10, 0), Pose(-10, 0), Pose(0, 10), Pose(0, -10)):
            with self.subTest(pose=pose):
                self.assertEqual(self.mapped([], pose), self.mapped(['--invert-x'], pose))

    def test_default_four_direction_mapping(self):
        self.assertLess(self.mapped([], Pose(10, 0))[0], 500)
        self.assertGreater(self.mapped([], Pose(-10, 0))[0], 500)
        self.assertGreater(self.mapped([], Pose(0, 10))[1], 500)
        self.assertLess(self.mapped([], Pose(0, -10))[1], 500)

    def test_no_invert_x_restores_original_horizontal_only(self):
        self.assertFalse(parser().parse_args(['--no-invert-x']).invert_x)
        self.assertGreater(self.mapped(['--no-invert-x'], Pose(10, 10))[0], 500)
        self.assertEqual(self.mapped([], Pose(10, 10))[1],
                         self.mapped(['--no-invert-x'], Pose(10, 10))[1])

    def test_vertical_inversion_remains_opt_in(self):
        self.assertTrue(parser().parse_args(['--invert-y']).invert_y)
        self.assertLess(self.mapped(['--invert-y'], Pose(0, 10))[1], 500)
