from pathlib import Path
import threading
import unittest
from unittest.mock import MagicMock, patch
import numpy as np
from handsfree_os.camera import Camera
from handsfree_os.windows import Cursor
from handsfree_os.vision import Tracker


class AdapterTests(unittest.TestCase):
    def test_camera_disconnect_releases_device(self):
        camera = Camera.__new__(Camera)
        camera.index = 0
        camera.stop = threading.Event()
        camera.finished = threading.Event()
        camera.lock = threading.Lock()
        camera.latest = None
        camera.error = None
        device = MagicMock()
        device.isOpened.return_value = True
        device.read.return_value = (False, None)
        with patch('cv2.VideoCapture', return_value=device):
            camera._run()
        self.assertIn('读取失败', camera.error)
        device.release.assert_called_once()
        self.assertIsNone(camera.latest)

    def test_cursor_rejects_outside_screen_and_checks_failure(self):
        cursor = Cursor.__new__(Cursor)
        cursor.api = MagicMock()
        cursor.api.GetSystemMetrics.side_effect = lambda n: (1920, 1080)[n]
        with self.assertRaises(ValueError):
            cursor.move((-1, 0))
        cursor.api.SetCursorPos.assert_not_called()
        cursor.api.SetCursorPos.return_value = 0
        with self.assertRaises(OSError):
            cursor.move((100, 100))

    @unittest.skipUnless(Path('models/face_landmarker.task').is_file(), '需要本地官方模型')
    def test_real_tasks_blank_frame_has_no_pose(self):
        tracker = Tracker('models/face_landmarker.task')
        try:
            for stamp in (1, 1, 2):
                result = tracker.detect(np.zeros((480, 640, 3), dtype=np.uint8), stamp)
                self.assertIsNone(result.pose)
                self.assertEqual(result.landmarks, [])
            self.assertEqual(tracker.last_ms, 2000)
        finally:
            tracker.close()
