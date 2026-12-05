import unittest
from unittest.mock import MagicMock
from handsfree_os.app import dispatch_dwell, select_virtual_key
from handsfree_os.dwell import DwellClickController, DwellConfig, DwellClickOutput
from handsfree_os.control import Controller
from handsfree_os.tracking import TrackingResult, TrackingStatus
from handsfree_os.vision import Pose
from test_virtual_keyboard import FakeAPI
from handsfree_os.keyboard_windows import WindowsKeyboardInput

class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.dwell = DwellClickController(DwellConfig(.2, 10, 20))
        self.dwell.toggle()
        self.dwell.update(0, (20, 20), movement_enabled=True, tracking_ok=True, camera_ok=True)
        self.dwell.update(.2, (20, 20), movement_enabled=True, tracking_ok=True, camera_ok=True)
        self.controller = Controller()
        self.controller.calibrate(Pose(0, 0)); self.controller.toggle()
        self.controller.update_tracking(TrackingStatus.TRACKING_OK)
        self.camera = MagicMock(); self.cursor = MagicMock()
        self.cursor.position.return_value = (20,20); self.cursor.size.return_value = (1920,1080)
        self.result = TrackingResult(TrackingStatus.TRACKING_OK, Pose(0,0))
        self.api = FakeAPI(); self.keyboard_output = WindowsKeyboardInput(api=self.api, dry_run=False)
        self.keyboard_output.observe_target()
        self.keyboard = MagicMock(); self.keyboard.visible = True
        self.keyboard.contains.return_value = True; self.keyboard.key_at.return_value = 'A'
    def dispatch(self, mouse):
        return dispatch_dwell(self.dwell, mouse, self.camera, self.cursor, self.controller,
                              self.result, .2, .2, keyboard=self.keyboard,
                              keyboard_output=self.keyboard_output, keyboard_target=1)
    def test_keyboard_independent_of_mouse_dry_run_and_lock(self):
        mouse = DwellClickOutput(); mouse.lock('test')
        self.assertTrue(self.dispatch(mouse))
        self.assertEqual(self.api.events, [2]); self.assertEqual(mouse.count, 0)
    def test_desktop_dry_run_never_sends_key(self):
        self.keyboard.contains.return_value = False
        mouse = DwellClickOutput()
        self.assertTrue(self.dispatch(mouse))
        self.assertEqual(self.api.events, []); self.assertEqual(mouse.count, 1)
    def test_changed_target_blocks(self):
        self.api.hwnd = 2
        with self.assertRaises(RuntimeError): select_virtual_key(self.keyboard_output, 'A', 1)
        self.assertEqual(self.api.events, [])
    def test_hello_world_sequence(self):
        for key in ('H','E','L','L','O','SPACE','W','O','R','L','D'):
            self.assertTrue(select_virtual_key(self.keyboard_output, key, 1))
        self.assertEqual(self.api.events, [2]*11)

class BlockedRoutingTests(RoutingTests):
    def test_keyboard_rejection_never_falls_back_to_mouse(self):
        self.api.hwnd = 2
        click = MagicMock()
        mouse = DwellClickOutput(dry_run=False, left_click=click)
        self.assertFalse(self.dispatch(mouse))
        click.assert_not_called()

class VisualFeedbackRoutingTests(RoutingTests):
    def test_success_feedback_follows_keyboard_output_mode(self):
        mouse = DwellClickOutput()
        self.assertTrue(self.dispatch(mouse))
        self.keyboard.show_feedback.assert_called_once_with('A', 'sent')
    def test_rejected_key_shows_error(self):
        self.api.hwnd = 2
        self.assertFalse(self.dispatch(DwellClickOutput()))
        self.keyboard.show_feedback.assert_called_once_with('A', 'error')
