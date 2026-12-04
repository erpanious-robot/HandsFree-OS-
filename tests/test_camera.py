"""摄像头和应用故障注入；所有设备、窗口及光标接口均为 mock。"""
from contextlib import ExitStack
import io
import threading
import time
import unittest
from unittest.mock import MagicMock, patch

import numpy as np

from handsfree_os.app import main
from handsfree_os.camera import Camera
from handsfree_os.control import Controller
from handsfree_os.vision import Pose
from handsfree_os.tracking import TrackingResult, TrackingStatus


class CameraFailureTests(unittest.TestCase):
    def run_camera(self, device=None, constructor_error=None):
        with patch('cv2.VideoCapture', return_value=device, side_effect=constructor_error):
            camera = Camera(0)
            camera.thread.join(timeout=2)
        self.assertFalse(camera.thread.is_alive(), '异常后采集线程必须结束')
        self.assertTrue(camera.finished.is_set())
        self.assertTrue(camera.stop.is_set())
        self.assertTrue(camera.error)
        self.assertIsNone(camera.latest)
        with self.assertRaises(RuntimeError):
            camera.read()
        with self.assertRaises(RuntimeError):
            camera.raise_if_failed()
        camera.close()
        return camera

    def test_camera_cannot_open_releases_device(self):
        device = MagicMock()
        device.isOpened.return_value = False
        camera = self.run_camera(device)
        self.assertIn('无法打开', camera.error)
        device.read.assert_not_called()
        device.release.assert_called_once()

    def test_constructor_exception_is_reported_without_thread_crash(self):
        camera = self.run_camera(constructor_error=RuntimeError('初始化失败'))
        self.assertIn('初始化失败', camera.error)

    def test_driver_setup_and_open_check_exceptions_release(self):
        for method in ('isOpened', 'set'):
            with self.subTest(method=method):
                device = MagicMock()
                getattr(device, method).side_effect = RuntimeError('驱动异常')
                camera = self.run_camera(device)
                self.assertIn('驱动异常', camera.error)
                device.release.assert_called_once()

    def test_read_exception_clears_previously_valid_frame_and_releases(self):
        device = MagicMock()
        device.read.side_effect = [(True, np.zeros((2, 2, 3))), RuntimeError('读取异常')]
        camera = self.run_camera(device)
        self.assertIn('读取异常', camera.error)
        device.release.assert_called_once()

    def test_disconnect_and_empty_frames_release(self):
        for result in [(False, None), (True, None), (True, np.empty((0, 0, 3)))]:
            with self.subTest(result=result[0]):
                device = MagicMock()
                device.read.return_value = result
                self.run_camera(device)
                device.release.assert_called_once()

    def test_release_exception_preserves_original_error_and_is_reported(self):
        device = MagicMock()
        device.read.side_effect = RuntimeError('读取异常')
        device.release.side_effect = RuntimeError('释放异常')
        camera = self.run_camera(device)
        self.assertIn('读取异常', camera.error)
        self.assertIn('释放异常', camera.error)
        device.release.assert_called_once()

    def test_blocked_driver_does_not_block_close_forever(self):
        entered, unblock = threading.Event(), threading.Event()
        device = MagicMock()

        def read():
            entered.set()
            unblock.wait(timeout=5)
            return False, None

        device.read.side_effect = read
        with patch('cv2.VideoCapture', return_value=device):
            camera = Camera(0)
            try:
                self.assertTrue(entered.wait(timeout=2))
                start = time.monotonic()
                camera.close()
                self.assertLess(time.monotonic() - start, 2)
                self.assertIn('驱动未响应', camera.error)
                with self.assertRaises(RuntimeError):
                    camera.read()
            finally:
                unblock.set()
                camera.thread.join(timeout=2)
        self.assertFalse(camera.thread.is_alive())
        device.release.assert_called_once()


class ApplicationSafetyTests(unittest.TestCase):
    def test_camera_error_disables_controller_and_never_moves_cursor(self):
        for during_inference in (False, True):
            with self.subTest(during_inference=during_inference), ExitStack() as stack:
                # 仅在隔离测试中模拟此前已开启的控制，绝不调用真实光标 API。
                controller = Controller()
                controller.calibrate(Pose(0, 0))
                controller.toggle()
                camera, cursor, tracker = MagicMock(), MagicMock(), MagicMock()
                camera.read.return_value = (time.monotonic(), np.zeros((2, 2, 3), dtype=np.uint8))
                camera.raise_if_failed.side_effect = (
                    [None, RuntimeError('摄像头断开')] if during_inference
                    else RuntimeError('摄像头初始化失败'))
                cursor.position.return_value = (100, 100)
                cursor.size.return_value = (1920, 1080)
                tracker.detect.return_value = TrackingResult(TrackingStatus.TRACKING_OK, Pose(20, 20))
                stack.enter_context(patch('handsfree_os.desktop_feedback.CursorHint'))
                stack.enter_context(patch('handsfree_os.app.Controller', return_value=controller))
                stack.enter_context(patch('handsfree_os.camera.Camera', return_value=camera))
                stack.enter_context(patch('handsfree_os.windows.Cursor', return_value=cursor))
                stack.enter_context(patch('handsfree_os.vision.Tracker', return_value=tracker))
                stack.enter_context(patch('pathlib.Path.is_file', return_value=True))
                stack.enter_context(patch('sys.platform', 'win32'))
                for method in ('namedWindow', 'createTrackbar', 'destroyAllWindows'):
                    stack.enter_context(patch(f'cv2.{method}'))
                stack.enter_context(patch('cv2.waitKey', return_value=-1))
                stack.enter_context(patch('cv2.getWindowProperty', return_value=1))
                stack.enter_context(patch('cv2.getTrackbarPos', side_effect=[35, 20, 20, 10, 120, 455, 15, 15, 8]))
                stack.enter_context(patch('sys.stdout', new_callable=io.StringIO))
                stack.enter_context(patch('sys.stderr', new_callable=io.StringIO))
                self.assertEqual(main(['--seconds', '1']), 1)
                if during_inference:
                    tracker.detect.assert_called_once()
                    self.assertEqual(camera.raise_if_failed.call_count, 2)
                cursor.move.assert_not_called()
                self.assertFalse(controller.enabled)
                self.assertIsNone(controller.neutral)
                self.assertIsNone(controller.step(Pose(20, 20), .01, .03, (100, 100), (1920, 1080)))
                camera.close.assert_called_once()
                tracker.close.assert_called_once()
