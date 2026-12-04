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
