"""第四版合成姿态/追踪状态与垂直参数测试；不调用真实设备。"""
import math
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock

import numpy as np
from handsfree_os.vision import Pose, Tracker, estimate_pose, PoseOutOfRange
from handsfree_os.tracking import TrackingResult, TrackingStatus as S, pose_status
from handsfree_os.control import Controller
from handsfree_os.app import apply_tracking, handle_key, parser, read_controls


def matrix(yaw=0, pitch=0, roll=0):
    y, p, z = map(math.radians, (yaw, pitch, roll))
    ry = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
    rx = np.array([[1, 0, 0], [0, math.cos(p), -math.sin(p)], [0, math.sin(p), math.cos(p)]])
    rz = np.array([[math.cos(z), -math.sin(z), 0], [math.sin(z), math.cos(z), 0], [0, 0, 1]])
    m = np.eye(4)
    m[:3, :3] = rz @ ry @ rx
    return m


def face_result(transform):
    landmarks = [SimpleNamespace(x=.5, y=.5, z=0)] * 478
    return SimpleNamespace(face_landmarks=[landmarks], facial_transformation_matrixes=[transform])


class PoseRangeTests(unittest.TestCase):
    def test_pitch_synthetic_angles_and_controller_limits_agree(self):
        for pitch in (10, -10, 30, -30, 55, -55, 65, -65, 70, -70):
            for yaw in (0, 30, -30, 55, -55):
                with self.subTest(pitch=pitch, yaw=yaw):
                    pose = estimate_pose(matrix(yaw, pitch, 10))
                    self.assertAlmostEqual(pose.pitch, pitch)
                    self.assertAlmostEqual(pose.yaw, yaw)
                    self.assertTrue(Controller.valid_pose(pose))

    def test_outside_limits_and_euler_branch_are_never_accepted(self):
        for yaw, pitch in ((55.1, 0), (-55.1, 0), (0, 70.1), (0, -70.1),
                           (0, 90), (0, 179.9), (0, -179.9), (89, 0), (91, 0)):
            with self.subTest(yaw=yaw, pitch=pitch):
                with self.assertRaises(PoseOutOfRange):
                    estimate_pose(matrix(yaw, pitch))
                self.assertFalse(Controller.valid_pose(Pose(yaw, pitch)))

    def test_pitch_continuity_near_supported_boundary(self):
        for yaw in (-55, 0, 55):
            for sign in (-1, 1):
                values = [estimate_pose(matrix(yaw, sign * p)).pitch for p in (54.9, 55, 55.1, 64.9, 65, 69.9, 70)]
                for old, new in zip(values, values[1:]):
                    self.assertGreater(sign * (new - old), 0)
                    self.assertLess(abs(new - old), 10)

    def test_detection_status_classifies_all_four_cases(self):
        missing = SimpleNamespace(face_landmarks=[], facial_transformation_matrixes=[])
        self.assertEqual(Tracker.classify(missing).status, S.FACE_NOT_FOUND)
        self.assertEqual(Tracker.classify(face_result(matrix(pitch=65))).status, S.TRACKING_OK)
        out = Tracker.classify(face_result(matrix(pitch=75)))
        self.assertEqual(out.status, S.POSE_OUT_OF_RANGE)
        self.assertAlmostEqual(out.pose.pitch, 75)
        for transform in (np.full((4, 4), np.nan), np.zeros((4, 4)), np.diag([-1, 1, 1, 1])):
            self.assertEqual(Tracker.classify(face_result(transform)).status, S.POSE_INVALID)

    def test_unreliable_geometry_is_invalid_not_recoverable_range(self):
        result = face_result(matrix(pitch=75))
        result.face_landmarks[0][0] = SimpleNamespace(x=2, y=.5, z=0)
        self.assertEqual(Tracker.classify(result).status, S.POSE_INVALID)
        result = face_result(matrix())
        result.facial_transformation_matrixes = []
        self.assertEqual(Tracker.classify(result).status, S.POSE_INVALID)


class VerticalControlTests(unittest.TestCase):
    def ready(self, **kwargs):
        c = Controller(**kwargs)
        c.calibrate(Pose(0, 0))
        c.toggle()
        c.step(Pose(0, 0), .01, 1, (500, 500), (1920, 1080))
        return c

    def step(self, c, pose, timestamp, pos=(500, 500)):
        return c.step(pose, .01, timestamp, pos, (1920, 1080))

    def test_small_up_and_down_pitch_moves(self):
        for sign in (-1, 1):
            c = self.ready()
            point = self.step(c, Pose(0, sign * 1.9), 1.1)
            self.assertGreater(sign * (point[1] - 500), 0)
            self.assertEqual(point[0], 500)

    def test_slow_pitch_triggers_below_horizontal_start_threshold(self):
        for sign in (-1, 1):
            c = self.ready()
            c.pause(); c.toggle()
            self.step(c, Pose(0, sign * 3), 1)
            point = self.step(c, Pose(0, sign * 3.18), 1.1)  # 1.8deg/s
            self.assertGreater(sign * (point[1] - 500), 0)

    def test_gradual_large_pitch_preserves_original_calibration(self):
        for sign in (-1, 1):
            c = self.ready()
            for i in range(1, 15):
                self.step(c, Pose(0, sign * i * 5), 1 + i * .1)
                self.assertEqual(c.neutral, Pose(0, 0))
                self.assertTrue(c.enabled)

    def test_out_of_range_pauses_and_manual_m_resumes_without_c(self):
        for pitch in (-75, 75):
            c = self.ready()
            self.assertIsNone(self.step(c, Pose(0, pitch), 1.1))
            self.assertEqual(c.tracking_status, S.POSE_OUT_OF_RANGE)
            self.assertFalse(c.enabled)
            self.assertEqual(c.neutral, Pose(0, 0))
            self.assertEqual(c.filtered, (0, 0))
            self.assertIsNone(self.step(c, Pose(0, 30), 1.2))
            self.assertFalse(c.enabled)  # 有效姿态不能自动恢复。
            handle_key(ord('m'), c, Pose(0, 30), .01)
            self.assertTrue(c.enabled)
            self.assertIsNone(self.step(c, Pose(0, 30), 1.3))
            self.assertIsNotNone(self.step(c, Pose(0, 31), 1.4))

    def test_true_face_loss_and_invalid_pose_require_c(self):
        for result in (TrackingResult(S.FACE_NOT_FOUND), TrackingResult(S.POSE_INVALID)):
            c = self.ready()
            apply_tracking(c, result, .01)
            self.assertIsNone(c.neutral)
            self.assertFalse(c.enabled)
            handle_key(ord('m'), c, Pose(0, 0), .01)
            self.assertFalse(c.enabled)

    def test_app_range_status_preserves_neutral_but_stale_range_does_not(self):
        c = self.ready()
        result = TrackingResult(S.POSE_OUT_OF_RANGE, Pose(0, 75))
        self.assertEqual(apply_tracking(c, result, .01), S.POSE_OUT_OF_RANGE)
        self.assertEqual(c.neutral, Pose(0, 0))
        handle_key(ord('c'), c, None, .01)
        self.assertEqual(c.neutral, Pose(0, 0))  # 超限时C不能记录无效姿态或丢弃旧校准。
        handle_key(ord('m'), c, None, .01)
        self.assertFalse(c.enabled)
        self.assertEqual(apply_tracking(c, result, .3), S.POSE_INVALID)
        self.assertIsNone(c.neutral)

    def test_discontinuous_pitch_jump_is_invalid_and_never_moves(self):
        c = self.ready()
        self.step(c, Pose(0, 30), 1.1)
        self.assertIsNone(self.step(c, Pose(0, -65), 1.2))
        self.assertEqual(c.tracking_status, S.POSE_INVALID)
        self.assertIsNone(c.neutral)

    def test_y_tuning_cannot_change_horizontal_trajectory(self):
        first, second = self.ready(), self.ready(vertical_sensitivity=130, vertical_offset_deadzone=.2,
                                                 vertical_motion_start_threshold=.5,
                                                 vertical_motion_stop_threshold=.1)
        for i, yaw in enumerate((3, 5, 4, 4, 1, -3, -5), 1):
            a = self.step(first, Pose(yaw, 0), 1 + i * .1)
            b = self.step(second, Pose(yaw, 0), 1 + i * .1)
            self.assertEqual(a, b)
            self.assertEqual(first.filtered[0], second.filtered[0])

    def test_vertical_static_noise_hard_stops_without_drift(self):
        c = self.ready()
        self.step(c, Pose(0, 4), 1.1)
        for i in range(1, 101):
            noise = .01 if i % 2 else -.01
            self.assertIsNone(self.step(c, Pose(0, 4 + noise), 1.1 + i * .05))
            self.assertEqual(c.filtered, (0, 0))
            self.assertEqual(c.remainder, (0, 0))

    def test_vertical_pause_resume_boundary_and_escape(self):
        c = self.ready()
        self.step(c, Pose(0, 3), 1.1, (500, 1078))
        self.assertTrue(handle_key(27, c))
        self.assertFalse(c.enabled)
        self.assertEqual(c.filtered, (0, 0))
        handle_key(ord('m'), c, Pose(0, 3), .01)
        self.assertIsNone(self.step(c, Pose(0, 3), 2))
        self.assertEqual(self.step(c, Pose(0, 5), 2.1, (500, 1078)), (500, 1079))


class VerticalParameterTests(unittest.TestCase):
    def test_defaults_and_initial_ratio(self):
        c = Controller(sensitivity=40)
        self.assertEqual(c.vertical_sensitivity, 52)
        self.assertEqual((c.vertical_offset_deadzone, c.vertical_motion_start_threshold,
                          c.vertical_motion_stop_threshold), (1.5, 1.5, .8))
        args = parser().parse_args(['--vertical-sensitivity', '60'])
        self.assertEqual(args.vertical_sensitivity, 60)

    def test_all_vertical_sliders_independent_from_x(self):
        ui = MagicMock()
        ui.getTrackbarPos.side_effect = [35, 20, 20, 10, 120, 600, 10, 12, 4]
        c = Controller()
        read_controls(ui, 'test', c)
        self.assertEqual((c.vertical_sensitivity, c.vertical_offset_deadzone,
                          c.vertical_motion_start_threshold, c.vertical_motion_stop_threshold), (60, 1, 1.2, .4))
        self.assertEqual((c.sensitivity, c.offset_deadzone, c.motion_start_threshold,
                          c.motion_stop_threshold), (35, 2, 2, 1))

    def test_invalid_vertical_settings_rejected(self):
        for kwargs in (dict(vertical_sensitivity=float('nan')), dict(vertical_offset_deadzone=-1),
                       dict(vertical_motion_stop_threshold=2)):
            with self.assertRaises(ValueError):
                Controller(**kwargs)
