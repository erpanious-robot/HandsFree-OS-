import ctypes
import unittest
from unittest.mock import MagicMock
from handsfree_os.keyboard_windows import WindowsKeyboardInput
from handsfree_os.virtual_keyboard import VirtualKeyboard
from test_ime_keys import CaptureAPI
from test_input_routing import RoutingTests
from handsfree_os.dwell import DwellClickOutput

class CapsTests(unittest.TestCase):
    def test_send_and_dry_run(self):
        api = CaptureAPI(); output = WindowsKeyboardInput(api=api, dry_run=False); output.observe_target()
        self.assertTrue(output.emit('CAPS', expected_target=1))
        self.assertEqual(api.calls, [[(0x14, 0), (0x14, 2)]])
        api = CaptureAPI(); output = WindowsKeyboardInput(api=api); output.observe_target()
        self.assertTrue(output.emit('CAPS', expected_target=1)); self.assertEqual(api.calls, [])
    def test_reads_system_toggle_and_refreshes_only_on_change(self):
        keyboard = VirtualKeyboard.__new__(VirtualKeyboard)
        keyboard.api = MagicMock(); keyboard.api.GetKeyState.return_value = 1
        keyboard.caps_on = False; keyboard._invalidate_key = MagicMock()
        keyboard.refresh_caps(); self.assertTrue(keyboard.caps_on)
        keyboard._invalidate_key.assert_called_once_with('CAPS')
        keyboard.api.GetKeyState.return_value = 0
        keyboard.refresh_caps(); self.assertFalse(keyboard.caps_on)

class CapsDwellTests(RoutingTests):
    def test_dwell_routes_caps(self):
        self.keyboard.key_at.return_value = 'CAPS'
        self.assertTrue(self.dispatch(DwellClickOutput()))
        self.assertEqual(self.api.events, [2])
        self.keyboard.show_feedback.assert_called_with('CAPS', 'sent')
