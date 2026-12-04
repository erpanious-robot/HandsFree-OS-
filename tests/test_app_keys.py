"""窗口事件循环回归：所有 GUI、摄像头和光标接口都替换为 mock。"""
from contextlib import ExitStack
import io
import time
import unittest
from unittest.mock import MagicMock, patch

import numpy as np
from handsfree_os.app import main
from handsfree_os.control import Controller
from handsfree_os.vision import Pose


class AppKeyTests(unittest.TestCase):
    def run_keys(self, keys, pose=Pose(3, 0), expect_enabled_at_escape=False):
        with ExitStack() as stack:
            stamp = time.monotonic()
            controller = Controller()
            controller.calibrate(Pose(0, 0))
            controller.toggle()
            controller.step(Pose(0, 0), .01, stamp - .1, (500, 500), (1920, 1080))
            camera, tracker, cursor = MagicMock(), MagicMock(), MagicMock()
            camera.read.return_value = (stamp, np.zeros((480, 640, 3), dtype=np.uint8))
            tracker.detect.return_value = (pose, [])
            cursor.position.return_value = (500, 500)
            cursor.size.return_value = (1920, 1080)
            iterator = iter(keys)

            def wait_key(_):
                key = next(iterator)
                if key == 27:
                    self.assertEqual(controller.enabled, expect_enabled_at_escape)
                return key

            stack.enter_context(patch('handsfree_os.app.Controller', return_value=controller))
            stack.enter_context(patch('handsfree_os.camera.Camera', return_value=camera))
            stack.enter_context(patch('handsfree_os.vision.Tracker', return_value=tracker))
            stack.enter_context(patch('handsfree_os.windows.Cursor', return_value=cursor))
            stack.enter_context(patch('pathlib.Path.is_file', return_value=True))
            stack.enter_context(patch('sys.platform', 'win32'))
            for method in ('namedWindow', 'createTrackbar', 'imshow', 'destroyAllWindows'):
                stack.enter_context(patch(f'cv2.{method}'))
            stack.enter_context(patch('cv2.waitKey', side_effect=wait_key))
            stack.enter_context(patch('cv2.getWindowProperty', return_value=1))
            stack.enter_context(patch('cv2.getTrackbarPos', side_effect=lambda n, _: {
                'Cursor sensitivity': 35, 'Offset DZ x0.1 deg': 20,
                'Motion start x0.1 deg/s': 20, 'Motion stop x0.1 deg/s': 10, 'Smooth ms': 120}[n]))
            stack.enter_context(patch('sys.stdout', new_callable=io.StringIO))
            stderr = stack.enter_context(patch('sys.stderr', new_callable=io.StringIO))
            self.assertEqual(main(['--seconds', '1']), 0, stderr.getvalue())
            self.assertFalse(controller.enabled)
            self.assertEqual(controller.filtered, (0, 0))
            return cursor, tracker

    def test_m_before_inference_prevents_current_frame_move(self):
        cursor, _ = self.run_keys([ord('m'), -1, 27])
        cursor.move.assert_not_called()

    def test_m_queued_during_inference_prevents_current_frame_move(self):
        cursor, _ = self.run_keys([-1, ord('m'), 27])
        cursor.move.assert_not_called()

    def test_m_on_duplicate_frame_is_not_ignored(self):
        cursor, tracker = self.run_keys([-1, -1, ord('m'), 27])
        cursor.move.assert_called_once()
        tracker.detect.assert_called_once()

    def test_m_pauses_even_when_current_face_is_lost(self):
        cursor, _ = self.run_keys([ord('m'), -1, 27], pose=None)
        cursor.move.assert_not_called()

    def test_m_can_resume_between_new_camera_frames_without_a_jump(self):
        cursor, tracker = self.run_keys([ord('m'), -1, ord('m'), 27],
                                        expect_enabled_at_escape=True)
        cursor.move.assert_not_called()
        tracker.detect.assert_called_once()

    def test_escape_before_inference_prevents_all_moves(self):
        cursor, tracker = self.run_keys([27], expect_enabled_at_escape=True)
        cursor.move.assert_not_called()
        tracker.detect.assert_not_called()
