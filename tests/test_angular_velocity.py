"""基于合成角度轨迹与真实帧时间的控制回归，不调用操作系统。"""
import unittest

from handsfree_os.app import handle_key
from handsfree_os.control import Controller
from handsfree_os.vision import Pose


class AngularVelocityTests(unittest.TestCase):
    def ready(self, **kwargs):
        c = Controller(**kwargs)
        c.calibrate(Pose(0, 0))
        c.toggle()
        self.assertIsNone(self.step(c, Pose(0, 0), 1))
        return c

    def step(self, c, pose, timestamp, position=(500, 500), age=.01):
        return c.step(pose, age, timestamp, position, (1920, 1080))

    def test_default_off_and_no_enable_without_calibration(self):
        c = Controller()
        c.toggle()
        self.assertFalse(c.enabled)
        self.assertIsNone(self.step(c, Pose(5, 0), 1))

    def test_left_and_right_motion(self):
        for yaw, sign in [(3, -1), (-3, 1)]:
            with self.subTest(yaw=yaw):
                point = self.step(self.ready(), Pose(yaw, 0), 1.1)
                self.assertGreater(sign * (point[0] - 500), 0)
                self.assertEqual(point[1], 500)

    def test_up_and_down_motion(self):
        for pitch, sign in [(3, 1), (-3, -1)]:
            with self.subTest(pitch=pitch):
                point = self.step(self.ready(), Pose(0, pitch), 1.1)
                self.assertGreater(sign * (point[1] - 500), 0)
                self.assertEqual(point[0], 500)

    def test_fixed_non_neutral_angle_never_moves(self):
        c = self.ready()
        c.pause()
        c.toggle()
        for timestamp in (1.1, 1.2, 1.3, 1.4):
            self.assertIsNone(self.step(c, Pose(25, -20), timestamp))
            self.assertEqual(c.filtered, (0, 0))

    def test_stop_clears_filter_and_fraction_without_drift(self):
        c = self.ready(smoothing=1)
        self.assertIsNotNone(self.step(c, Pose(5, 5), 1.1))
        self.assertNotEqual(c.filtered, (0, 0))
        for timestamp in (1.2, 1.3, 1.4):
            self.assertIsNone(self.step(c, Pose(5, 5), timestamp))
            self.assertEqual(c.filtered, (0, 0))
            self.assertEqual(c.remainder, (0, 0))

    def test_noise_does_not_accumulate_cursor_motion(self):
        c = self.ready()
        for i in range(1, 101):
            jitter = .05 if i % 2 else -.05
            self.assertIsNone(self.step(c, Pose(jitter, jitter), 1 + i * .02))
        self.assertEqual(c.filtered, (0, 0))

    def test_motion_recovers_after_stop(self):
        c = self.ready()
        self.assertIsNotNone(self.step(c, Pose(3, 0), 1.1))
        self.assertIsNone(self.step(c, Pose(3, 0), 1.2))
        self.assertIsNotNone(self.step(c, Pose(4, 0), 1.3))

    def test_continuous_turn_and_axis_independent_stop(self):
        c = self.ready()
        first = self.step(c, Pose(3, 2), 1.1)
        self.assertIsNotNone(first)
        second = self.step(c, Pose(3, 4), 1.2, first)
        self.assertEqual(second[0], first[0])
        self.assertGreater(second[1], first[1])
        self.assertEqual(c.filtered[0], 0)
        self.assertEqual(c.remainder[0], 0)

    def test_direction_reversal_never_carries_old_direction(self):
        c = self.ready(smoothing=1)
        first = self.step(c, Pose(5, 0), 1.1)
        second = self.step(c, Pose(-5, 0), 1.2, first)
        self.assertGreater(second[0], first[0])
        self.assertGreater(c.filtered[0], 0)

    def test_hysteresis_start_and_stop(self):
        c = self.ready()
        c.pause()
        c.toggle()
        self.step(c, Pose(3, 0), 1)
        self.assertIsNone(self.step(c, Pose(3.15, 0), 1.1))  # 1.5deg/s，尚未启动。
        self.assertIsNotNone(self.step(c, Pose(3.45, 0), 1.2))
        self.assertIsNotNone(self.step(c, Pose(3.6, 0), 1.3))  # 1.5deg/s，继续。
        self.assertIsNone(self.step(c, Pose(3.65, 0), 1.4))  # 0.5deg/s，停止。

    def test_m_pauses_even_without_face_and_clears_motion(self):
        c = self.ready()
        self.step(c, Pose(3, 0), 1.1)
        handle_key(ord('m'), c, None)
        self.assertFalse(c.enabled)
        self.assertEqual(c.filtered, (0, 0))
        self.assertIsNone(c.previous)
        self.assertIsNone(self.step(c, Pose(4, 0), 1.2))

    def test_resume_rebases_instead_of_spanning_pause(self):
        c = self.ready()
        self.step(c, Pose(3, 0), 1.1)
        c.pause()
        handle_key(ord('M'), c, Pose(30, 0), .01)
        self.assertTrue(c.enabled)
        self.assertIsNone(self.step(c, Pose(30, 0), 100))
        self.assertIsNotNone(self.step(c, Pose(32, 0), 100.1))

    def test_loss_requires_recalibration_not_only_face_recovery(self):
        c = self.ready()
        self.assertIsNone(self.step(c, None, 1.1))
        self.assertIsNone(c.neutral)
        handle_key(ord('m'), c, Pose(0, 0), .01)
        self.assertFalse(c.enabled)
        self.assertIsNone(self.step(c, Pose(3, 0), 1.2))
        handle_key(ord('c'), c, Pose(0, 0), .01)
        handle_key(ord('m'), c, Pose(0, 0), .01)
        self.assertIsNone(self.step(c, Pose(0, 0), 1.3))
        self.assertIsNotNone(self.step(c, Pose(3, 0), 1.4))

    def test_stale_or_invalid_face_cannot_enable(self):
        for pose, age in [(None, .01), (Pose(0, 0), .3), (Pose(float('nan'), 0), .01)]:
            c = self.ready()
            c.pause()
            handle_key(ord('m'), c, pose, age)
            self.assertFalse(c.enabled)

    def test_calibration_clears_all_history_and_disables(self):
        c = self.ready()
        self.step(c, Pose(3, 0), 1.1)
        handle_key(ord('c'), c, Pose(3, 0), .01)
        self.assertEqual(c.neutral, Pose(3, 0))
        self.assertFalse(c.enabled)
        self.assertIsNone(c.previous)
        self.assertEqual(c.filtered, (0, 0))

    def test_duplicate_frame_is_not_integrated_twice(self):
        c = self.ready()
        self.step(c, Pose(3, 0), 1.1)
        for _ in range(10):
            self.assertIsNone(self.step(c, Pose(3, 0), 1.1))
        self.assertEqual(c.previous, (Pose(3, 0), 1.1))

    def test_real_frame_intervals_determine_speed(self):
        """间隔影响运动门限；相同偏角且均开门时，目标速度不由角速度决定。"""
        slow, fast = self.ready(smoothing=.01), self.ready(smoothing=.01)
        self.step(slow, Pose(3, 0), 1.2)
        self.step(fast, Pose(3, 0), 1.1)
        self.assertAlmostEqual(fast.filtered[0] / slow.filtered[0], 1, delta=.01)

    def test_screen_bounds(self):
        c = self.ready()
        self.assertEqual(self.step(c, Pose(3, -3), 1.1, (1, 1)), (0, 0))
        self.assertIsNone(self.step(c, Pose(4, -4), 1.2, (0, 0)))
        c = self.ready()
        self.assertEqual(self.step(c, Pose(-3, 3), 1.1, (1918, 1078)), (1919, 1079))
        self.assertIsNone(self.step(c, Pose(-4, 4), 1.2, (1919, 1079)))

    def test_bad_timestamp_or_pose_disarms(self):
        for pose, timestamp, age in [(Pose(0, 0), .9, .01), (Pose(0, 0), 2, .01),
                                     (Pose(0, 0), 1.0001, .01), (Pose(0, 0), float('nan'), .01),
                                     (Pose(60, 0), 1.1, .01), (Pose(float('inf'), 0), 1.1, .01),
                                     (Pose(0, 0), 1.1, .3), (Pose(40, 0), 1.1, .01)]:
            with self.subTest(timestamp=timestamp, pose=pose):
                c = self.ready()
                self.assertIsNone(self.step(c, pose, timestamp, age=age))
                self.assertFalse(c.enabled)
                if pose == Pose(60, 0):
                    self.assertEqual(c.neutral, Pose(0, 0))  # 超限仅暂停，异常数据仍清校准。
                else:
                    self.assertIsNone(c.neutral)
                self.assertEqual(c.filtered, (0, 0))

    def test_parameter_validation(self):
        for kwargs in [dict(sensitivity=0), dict(offset_deadzone=-1), dict(smoothing=0), dict(sensitivity=float('nan'))]:
            with self.assertRaises(ValueError):
                Controller(**kwargs)
