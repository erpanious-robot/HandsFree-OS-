import math
import unittest
import numpy as np
from handsfree_os.control import Controller
from handsfree_os.vision import Pose, estimate_pose


class PoseTests(unittest.TestCase):
    def test_rotation_scale_translation(self):
        for yaw, pitch in [(0, 0), (20, -15), (-30, 25)]:
            y, p = map(math.radians, (yaw, pitch))
            ry = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
            rx = np.array([[1, 0, 0], [0, math.cos(p), -math.sin(p)], [0, math.sin(p), math.cos(p)]])
            m = np.eye(4)
            m[:3, :3] = 2 * ry @ rx
            m[:3, 3] = [10, -20, 300]
            pose = estimate_pose(m)
            self.assertAlmostEqual(pose.yaw, yaw)
            self.assertAlmostEqual(pose.pitch, pitch)

    def test_bad_matrices(self):
        for matrix in [np.zeros((4, 4)), np.full((4, 4), np.nan), np.eye(3), np.diag([-1, 1, 1, 1])]:
            with self.assertRaises(ValueError):
                estimate_pose(matrix)


class ControlTests(unittest.TestCase):
    def ready(self):
        c = Controller()
        c.calibrate(Pose(10, 10))
        c.toggle()
        return c

    def step(self, c, pose=Pose(20, 20), age=.01, dt=.03, pos=(100, 100), size=(1920, 1080)):
        return c.step(pose, age, dt, pos, size)

    def test_off_by_default_and_requires_calibration(self):
        c = Controller()
        c.toggle()
        self.assertFalse(c.enabled)
        self.assertIsNone(self.step(c))

    def test_relative_deadzone_and_direction(self):
        c = self.ready()
        self.assertEqual(self.step(c, Pose(11, 9)), (100, 100))
        x, y = self.step(c)
        self.assertGreater(x, 100)
        self.assertGreater(y, 100)
        self.assertEqual(self.step(c, Pose(10, 10)), (100, 100))

    def test_smoothing_sensitivity_and_clamp(self):
        c = self.ready()
        first = self.step(c)
        second = self.step(c)
        self.assertGreater(second[0], first[0])
        self.assertEqual(self.step(c, pos=(1919, 1079)), (1919, 1079))
        c2 = self.ready()
        c2.sensitivity = 70
        self.assertGreater(self.step(c2)[0], first[0])

    def test_loss_stale_and_invalid_disable_and_forget_neutral(self):
        for pose, age, dt in [(None, .01, .03), (Pose(20, 20), .3, .03),
                              (Pose(float('nan'), 0), .01, .03), (Pose(0, 0), .01, .5)]:
            c = self.ready()
            self.assertIsNone(self.step(c, pose, age, dt))
            self.assertFalse(c.enabled)
            self.assertIsNone(c.neutral)
            c.toggle()
            self.assertIsNone(self.step(c))

    def test_recalibration_disables_and_resets(self):
        c = self.ready()
        self.step(c)
        c.calibrate(Pose(20, 20))
        self.assertFalse(c.enabled)
        self.assertEqual(c.filtered, (0, 0))

    def test_parameters(self):
        for kwargs in [dict(sensitivity=0), dict(smoothing=0), dict(deadzone=-1), dict(sensitivity=float('inf'))]:
            with self.assertRaises(ValueError):
                Controller(**kwargs)

    def test_inversion_and_toggle_stop(self):
        c = self.ready()
        x, y = c.step(Pose(20, 20), .01, .03, (100, 100), (1920, 1080), True, True)
        self.assertLess(x, 100)
        self.assertLess(y, 100)
        c.toggle()
        self.assertIsNone(self.step(c))
        self.assertEqual(c.filtered, (0, 0))


if __name__ == '__main__':
    unittest.main()
