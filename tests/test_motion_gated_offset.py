"""第三版专用轨迹：返回仍沿偏移侧运动，停止不输出。"""
import unittest
from unittest.mock import MagicMock

from handsfree_os.app import parser, read_controls, handle_key
from handsfree_os.control import Controller
from handsfree_os.vision import Pose


class MotionGatedOffsetTests(unittest.TestCase):
    def ready(self, **kwargs):
        c = Controller(**kwargs)
        c.calibrate(Pose(0, 0))
        c.toggle()
        c.step(Pose(0, 0), .01, 1, (500, 500), (1920, 1080))
        return c

    def step(self, c, pose, timestamp, pos=(500, 500)):
        return c.step(pose, .01, timestamp, pos, (1920, 1080))

    def test_left_and_right_outward_then_return_follow_offset_side(self):
        for side in (1, -1):
            with self.subTest(side=side):
                c = self.ready()
                outward = self.step(c, Pose(side * 5, 0), 1.1)
                self.assertLess(side * (outward[0] - 500), 0)
                self.assertIsNone(self.step(c, Pose(side * 5, 0), 1.2, outward))
                returned = self.step(c, Pose(side * 4, 0), 1.3, outward)
                self.assertLess(side * (returned[0] - outward[0]), 0)
                self.assertIsNone(self.step(c, Pose(side * 1, 0), 1.4, returned))
                self.assertEqual(c.filtered, (0, 0))
                self.assertEqual(c.remainder, (0, 0))

    def test_pitch_outward_and_return_follow_same_offset_side(self):
        for side in (1, -1):
            c = self.ready()
            first = self.step(c, Pose(0, side * 5), 1.1)
            returned = self.step(c, Pose(0, side * 4), 1.2, first)
            self.assertGreater(side * (returned[1] - first[1]), 0)

    def test_repeated_small_excursions_accumulate_distance(self):
        c = self.ready()
        pos, timestamp = (500, 500), 1
        for _ in range(10):
            for yaw in (3, 4, 3, 1, 0):
                timestamp += .1
                point = self.step(c, Pose(yaw, 0), timestamp, pos)
                if point is not None:
                    self.assertLessEqual(point[0], pos[0])
                    pos = point
        self.assertLess(pos[0], 400)

    def test_small_slow_turn_starts_at_two_degrees_per_second(self):
        c = self.ready()
        c.pause()
        c.toggle()
        self.step(c, Pose(3, 0), 1)
        point = self.step(c, Pose(3.25, 0), 1.1)  # 2.5deg/s，低于第二版默认启动阈值。
        self.assertLess(point[0], 500)
        self.assertIsNone(self.step(c, Pose(3.25, 0), 1.2, point))

    def test_static_pose_noise_away_from_neutral_does_not_drift(self):
        c = self.ready()
        self.step(c, Pose(4, 0), 1.1)
        for i in range(1, 101):
            jitter = .01 if i % 2 else -.01
            self.assertIsNone(self.step(c, Pose(4 + jitter, jitter), 1.1 + i * .05))
            self.assertEqual(c.filtered, (0, 0))
            self.assertEqual(c.remainder, (0, 0))

    def test_neutral_angle_is_used_not_absolute_pose(self):
        c = self.ready()
        c.calibrate(Pose(10, -10))
        c.toggle()
        self.step(c, Pose(10, -10), 2)
        point = self.step(c, Pose(15, -10), 2.1)
        self.assertLess(point[0], 500)
        self.assertEqual(point[1], 500)

    def test_filter_and_subpixel_are_cleared_on_offset_deadzone_entry(self):
        c = self.ready(smoothing=1)
        self.step(c, Pose(5, 0), 1.1)
        self.assertNotEqual(c.filtered, (0, 0))
        self.assertIsNone(self.step(c, Pose(1, 0), 1.2))
        self.assertEqual(c.filtered, (0, 0))
        self.assertEqual(c.remainder, (0, 0))
        self.assertIsNone(self.step(c, Pose(1, 0), 1.3))

    def test_velocity_opposite_to_offset_does_not_reverse_cursor(self):
        c = self.ready(smoothing=.01)
        self.step(c, Pose(5, 0), 1.1)
        point = self.step(c, Pose(4, 0), 1.2)
        self.assertLess(point[0], 500)
        self.assertAlmostEqual(c.filtered[0], -70, delta=.01)

    def test_pause_loss_and_recalibration_clear_gate(self):
        c = self.ready()
        self.step(c, Pose(5, 0), 1.1)
        handle_key(ord('m'), c, None)
        self.assertFalse(c.enabled)
        self.assertEqual(c.active, (False, False))
        c.step(None, .01, 1.2, (500, 500), (1920, 1080))
        handle_key(ord('m'), c, Pose(5, 0), .01)
        self.assertFalse(c.enabled)
        handle_key(ord('c'), c, Pose(5, 0), .01)
        handle_key(ord('m'), c, Pose(5, 0), .01)
        self.assertIsNone(self.step(c, Pose(5, 0), 2))
        self.assertIsNotNone(self.step(c, Pose(8, 0), 2.1))

    def test_stop_threshold_boundary_is_not_defeated_by_float_roundoff(self):
        c = self.ready()
        c.pause()
        c.toggle()
        self.step(c, Pose(2, 0), 1)
        self.assertIsNotNone(self.step(c, Pose(3, 0), 1.1))
        self.assertIsNone(self.step(c, Pose(3.1, 0), 1.2))  # 数学上恰为1deg/s。
        self.assertEqual(c.filtered, (0, 0))
        self.assertEqual(c.remainder, (0, 0))

    def test_offset_deadzone_never_repositions_a_cursor_on_another_monitor(self):
        c = self.ready()
        self.assertIsNone(self.step(c, Pose(1, 0), 1.1, (2500, 500)))
        self.assertEqual(c.filtered, (0, 0))


class HybridParameterTests(unittest.TestCase):
    def test_cli_defaults_are_independent(self):
        args = parser().parse_args([])
        self.assertEqual((args.sensitivity, args.offset_deadzone, args.motion_start_threshold,
                          args.motion_stop_threshold, args.smoothing), (35, 2, 2, 1, .12))
        self.assertTrue(args.invert_x)
        self.assertFalse(args.invert_y)

    def test_all_five_controls_update_independently(self):
        ui = MagicMock()
        settings = {'Cursor sensitivity': 42, 'Offset DZ x0.1 deg': 15,
                    'Motion start x0.1 deg/s': 30, 'Motion stop x0.1 deg/s': 5, 'Smooth ms': 400, 'Y sensitivity x0.1': 455, 'Y offset DZ x0.1 deg': 15,
                    'Y motion start x0.1 deg/s': 15, 'Y motion stop x0.1 deg/s': 8}
        ui.getTrackbarPos.side_effect = lambda name, _: settings[name]
        c = Controller()
        read_controls(ui, 'test', c)
        self.assertEqual((c.sensitivity, c.offset_deadzone, c.motion_start_threshold,
                          c.motion_stop_threshold, c.smoothing), (42, 1.5, 3, .5, .4))

    def test_ui_preserves_valid_threshold_order(self):
        ui = MagicMock()
        ui.getTrackbarPos.side_effect = [35, 20, 10, 20, 120, 455, 15, 15, 8]
        c = Controller()
        read_controls(ui, 'test', c)
        self.assertEqual(c.motion_start_threshold, 1)
        self.assertEqual(c.motion_stop_threshold, .9)
        ui.setTrackbarPos.assert_called_once_with('Motion stop x0.1 deg/s', 'test', 9)

    def test_invalid_parameters_rejected(self):
        for kwargs in (dict(offset_deadzone=-1), dict(motion_start_threshold=0),
                       dict(motion_stop_threshold=2), dict(motion_stop_threshold=3),
                       dict(motion_stop_threshold=float('nan'))):
            with self.assertRaises(ValueError):
                Controller(**kwargs)
